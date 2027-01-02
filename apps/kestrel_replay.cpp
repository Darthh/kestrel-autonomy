// kestrel_replay: run the navigation filter on recorded IMU samples.
//
//   kestrel_replay data/euroc/V1_02_medium --mode denied --out runs/replay/denied
//
// The original EuRoC tests use ADIS16448 at 200 Hz. EuRoC has no GPS, barometer or
// magnetometer, so the default aiding measurements in those tests are made
// from the motion-capture ground truth plus noise. What this tests is the strapdown model,
// bias estimation and filter consistency against real inertial data and real motion.
//
// With --vo FILE (from tools/kestrel_tools/stereo_vo.py), the velocity aiding is real stereo
// visual odometry from EuRoC's cameras instead of motion capture plus noise.
//
// Modes: aided    position fixes (10 Hz), VO-style velocity, baro, mag throughout
//        denied   position fixes stop after 15 s; velocity, baro, mag continue
//        inertial after 15 s only baro and mag: free-inertial horizontal drift
//        recorded  continuous, initial pose and velocity only, optional measured body velocity
//        coast    no aiding at any time, see docs/RECORDINGS.md for the fixed window format
//
// A folder with reference.csv instead of groundtruth.csv is a real autopilot log written by
// tools/kestrel_tools/flightlog.py (PX4 ULog or ArduPilot DataFlash): imu.csv as EuRoC's, plus
// the log's own gps.csv (NED, m), baro.csv (height, m) and mag.csv (body field, any unit), all
// fused as logged. reference.csv is the autopilot's EKF (p, q, v; NED), written where truth
// goes. A log has no velocity aiding, so denied and inertial are the same there.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "kestrel/imu_model.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensors.hpp"

namespace fs = std::filesystem;
using namespace kestrel;

namespace {

struct Row {
  double t;
  std::vector<double> v;
};

std::vector<Row> readCsv(const fs::path& path, std::size_t columns) {
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot open " + path.string());
  std::vector<Row> rows;
  std::string line;
  while (std::getline(in, line)) {
    if (line.empty() || line[0] == '#') continue;
    std::stringstream ss(line);
    std::string cell;
    std::vector<double> values;
    while (std::getline(ss, cell, ',')) values.push_back(std::stod(cell));
    if (values.size() < columns + 1) throw std::runtime_error("short row in " + path.string());
    rows.push_back({values[0] * 1e-9, std::vector<double>(values.begin() + 1, values.begin() + 1 + static_cast<long>(columns))});
  }
  return rows;
}

// EuRoC's world frame has z up; Kestrel's has gravity along +z. A 180-degree turn about x
// maps one onto the other: (x, y, z) -> (x, -y, -z).
const Mat3 kWorldFlip = Vec3(1.0, -1.0, -1.0).asDiagonal();

struct Truth {
  Vec3 p, v;
  Quat q;
};

Truth truthAt(const std::vector<Row>& gt, std::size_t& cursor, double t, const Mat3& flip) {
  while (cursor + 2 < gt.size() && gt[cursor + 1].t <= t) ++cursor;
  const Row& a = gt[cursor];
  const Row& b = gt[cursor + 1];
  const double s = std::clamp((t - a.t) / (b.t - a.t), 0.0, 1.0);
  const auto vec = [&](const Row& r, int i) { return Vec3(r.v[i], r.v[i + 1], r.v[i + 2]); };
  const Quat qa(a.v[3], a.v[4], a.v[5], a.v[6]), qb(b.v[3], b.v[4], b.v[5], b.v[6]);
  Truth out;
  out.p = flip * ((1 - s) * vec(a, 0) + s * vec(b, 0));
  out.v = flip * ((1 - s) * vec(a, 7) + s * vec(b, 7));
  out.q = Quat(flip * qa.slerp(s, qb).toRotationMatrix());
  return out;
}

// A synthetic IMU with its own random stream and navigator. The recorded estimator
// never sees these biases. Paired trials draw the same variates at each step.
struct CoastControl {
  NavState state;
  Rng rng;
  ImuOffset offset, bias;

  CoastControl(const NavState& initial, const SensorSpec& spec, std::uint64_t seed,
               const std::optional<ImuOffset>& fixed = std::nullopt)
      : state(initial), rng(seed), offset(turnOn(spec, rng)) {
    if (fixed) offset = *fixed;  // retain the two startup draws for pairing
    bias = offset;
  }

  void advance(const SensorSpec& spec, const Vec3& force, const Vec3& rate, double dt, const FilterParams& params) {
    if (spec.rotors_imu) {
      const auto error = sampleRotorS(spec, offset, bias.accel, bias.gyro, dt, rng);
      nav::propagate(state, force + error.accel, rate + error.gyro, dt, params);
    } else {
      bias.accel += rng.normal3(spec.accel_bias_rw * std::sqrt(dt));
      bias.gyro += rng.normal3(spec.gyro_bias_rw * std::sqrt(dt));
      const Vec3 accel = force + bias.accel + rng.normal3(spec.accel_noise);
      const Vec3 gyro = rate + bias.gyro + rng.normal3(spec.gyro_noise);
      nav::propagate(state, accel, gyro, dt, params);
    }
  }
};

// One independent IMU-only window prepared by kestrel_tools.recordings. The reference sets
// the initial conditions. Only the synthetic control sees subsequent reference motion.
void coast(const std::vector<Row>& imu, const std::vector<Row>& gt, const fs::path& dir, std::uint64_t seed,
           const std::optional<ImuOffset>& study) {
  const auto check = [](const std::vector<Row>& rows, double max_gap) {
    if (rows.size() < 2) throw std::runtime_error("short coast window");
    for (std::size_t i = 0; i < rows.size(); ++i) {
      const auto& row = rows[i];
      if (!std::isfinite(row.t) || !std::all_of(row.v.begin(), row.v.end(), [](double x) { return std::isfinite(x); }))
        throw std::runtime_error("non-finite coast sample");
      if (i && (row.t <= rows[i - 1].t || row.t - rows[i - 1].t > max_gap))
        throw std::runtime_error("invalid coast timestamps");
    }
  };
  check(imu, 0.05);
  check(gt, 0.25);
  if (imu.front().t < gt.front().t || imu.back().t > gt.back().t)
    throw std::runtime_error("reference does not cover coast window");
  std::size_t cursor = 0;
  Truth ref = truthAt(gt, cursor, imu.front().t, kWorldFlip);
  NavState initial;
  initial.p = ref.p;
  initial.v = ref.v;
  initial.q = ref.q;
  const FilterParams params;
  auto recorded = makeFilter("eskf", params, initial, defaultStartCov());
  const SensorSpec spec;
  CoastControl simulated(initial, spec, seed);
  SensorSpec rotors;
  std::vector<CoastControl> trials;
  if (study) {
    useRotorS(rotors);
    constexpr std::uint64_t kTrials = 16;
    trials.reserve(3 * kTrials);
    for (std::uint64_t i = 0; i < kTrials; ++i) {
      const auto paired_seed = seed + (i << 32);
      trials.emplace_back(initial, spec, paired_seed);
      trials.emplace_back(initial, rotors, paired_seed);
      trials.emplace_back(initial, rotors, paired_seed, study);
    }
  }
  fs::create_directories(dir);
  std::ofstream out(dir / "coast.csv");
  out << "t,px,py,ex,ey,sx,sy\n" << std::fixed << std::setprecision(9);
  const auto write = [&](double t) {
    const auto& p = recorded->state().p;
    out << t << ',' << ref.p.x() << ',' << ref.p.y() << ',' << p.x() << ',' << p.y()
        << ',' << simulated.state.p.x() << ',' << simulated.state.p.y() << '\n';
  };
  write(0);
  for (std::size_t k = 1; k < imu.size(); ++k) {
    const double dt = imu[k].t - imu[k - 1].t;
    const auto& m = imu[k - 1].v;
    recorded->predict(Vec3(m[3], m[4], m[5]), Vec3(m[0], m[1], m[2]), dt);
    // A matched-motion simulation control, using the simulator's nominal IMU model.
    // Reconstruct ideal specific force and turn rate from reference increments only.
    const Truth next = truthAt(gt, cursor, imu[k].t, kWorldFlip);
    const Vec3 force = ref.q.conjugate() * ((next.v - ref.v) / dt - gravityNed());
    const Eigen::AngleAxisd turn(ref.q.conjugate() * next.q);
    const Vec3 rate = turn.axis() * (turn.angle() / dt);
    simulated.advance(spec, force, rate, dt, params);
    for (std::size_t i = 0; i < trials.size(); ++i)
      trials[i].advance(i % 3 == 0 ? spec : rotors, force, rate, dt, params);
    ref = next;
    if (k % 20 == 0 || k + 1 == imu.size()) write(imu[k].t - imu.front().t);
  }
  if (!out.flush()) throw std::runtime_error("cannot write coast.csv");
  if (study) {
    std::ofstream scores(dir / "imu-study.csv");
    scores << "default_m,rotors_m,calibrated_m\n" << std::setprecision(12);
    for (std::size_t i = 0; i < trials.size(); ++i)
      scores << (trials[i].state.p - ref.p).head<2>().norm() << (i % 3 == 2 ? '\n' : ',');
    if (!scores.flush()) throw std::runtime_error("cannot write imu-study.csv");
  }
}

}  // namespace

int main(int argc, char** argv) {
  try {
    fs::path dir, out_dir = ".";
    std::string mode = "aided", filter = "eskf";
    std::uint64_t seed = 1;
    double noise_scale = 1.0;
    fs::path vo_file;
    std::optional<ImuOffset> study;
    std::string calibration;
    for (int i = 1; i < argc; ++i) {
      const std::string arg = argv[i];
      const bool has = i + 1 < argc;
      if (arg == "--mode" && has) mode = argv[++i];
      else if (arg == "--out" && has) out_dir = argv[++i];
      else if (arg == "--seed" && has) seed = std::stoull(argv[++i]);
      else if (arg == "--filter" && has) filter = argv[++i];
      else if (arg == "--imu-noise-scale" && has) noise_scale = std::stod(argv[++i]);
      else if (arg == "--vo" && has) vo_file = argv[++i];
      else if (arg == "--calibration" && has) calibration = argv[++i];
      else if (arg == "--imu-study" && has) {
        std::istringstream values(argv[++i]);
        auto& offset = study.emplace();
        for (auto* body : {&offset.gyro, &offset.accel}) {
          for (int j = 0; j < 3; ++j)
            if (!(values >> (*body)[j]) || !std::isfinite((*body)[j]))
              throw std::runtime_error("--imu-study needs six finite gyro and accel offsets");
        }
        if (!(values >> std::ws).eof()) throw std::runtime_error("extra --imu-study parameters");
      }
      else if (dir.empty() && !arg.empty() && arg[0] != '-') dir = arg;
      else throw std::runtime_error("usage: kestrel_replay <sequence dir> [--mode aided|denied|inertial|coast|recorded] [--calibration values] "
                                    "[--filter eskf|ieskf|ukf|iekf] [--seed N] [--imu-noise-scale K] "
                                    "[--imu-study \"gx gy gz ax ay az\"] [--vo FILE] [--out DIR]");
    }
    if (!(noise_scale > 0.0)) throw std::runtime_error("--imu-noise-scale must be positive");
    const bool recorded = mode == "recorded";
    if (!calibration.empty() && !recorded) throw std::runtime_error("--calibration needs recorded mode");
    if (mode == "coast") {
      if (!vo_file.empty() || filter != "eskf" || noise_scale != 1.0)
        throw std::runtime_error("coast requires the default ESKF without aiding");
      coast(readCsv(dir / "imu.csv", 6), readCsv(dir / "groundtruth.csv", 10), out_dir, seed, study);
      return 0;
    }
    if (study) throw std::runtime_error("--imu-study requires --mode coast");
    if (!recorded && mode != "aided" && mode != "denied" && mode != "inertial") throw std::runtime_error("unknown mode " + mode);
    const bool log = !recorded && fs::exists(dir / "reference.csv");  // a real autopilot log, not EuRoC
    const Mat3 flip = log ? Mat3::Identity() : kWorldFlip;
    const auto imu = readCsv(dir / "imu.csv", 6);
    const auto gt = log ? readCsv(dir / "reference.csv", 10) : readCsv(dir / "groundtruth.csv", recorded ? 10 : 16);
    const auto gps = log ? readCsv(dir / "gps.csv", 3) : std::vector<Row>{};
    const auto baro = log ? readCsv(dir / "baro.csv", 1) : std::vector<Row>{};
    const auto mag = log ? readCsv(dir / "mag.csv", 3) : std::vector<Row>{};
    if (imu.size() < 2 || gt.size() < 2) throw std::runtime_error("too few IMU or reference samples");
    std::size_t next_gps = 0, next_baro = 0, next_mag = 0;
    // A log's own sensors, at an unknown grade: Kestrel's simulated GPS, a hobby baro and a
    // magnetometer near motors.
    constexpr double kLogGpsSigmaH = 1.5, kLogGpsSigmaV = 3.0, kLogBaroSigma = 0.5, kLogMagSigma = 0.05;
    auto vo = vo_file.empty() ? std::vector<Row>{} : readCsv(vo_file, 4);  // t, body velocity, inliers
    constexpr double kRealVoSigma = 0.15;  // m/s per axis; stereo_vo.py measures about 0.13 RMS against motion capture
    std::size_t next_vo = 0;

    // ADIS16448 figures from EuRoC's sensor.yaml, as per-sample (200 Hz) standard deviations.
    // A log's IMU is unknown: Kestrel's default MEMS figures, rescaled to the log's sample rate
    // (the defaults are per sample at 200 Hz) so the noise density stays the same.
    FilterParams params;
    Vec3 gyro_bias = Vec3::Zero();
    if (recorded) {
      for (const auto* stream : {&imu, &gt, static_cast<const std::vector<Row>*>(&vo)}) {
        for (std::size_t i = 0; i < stream->size(); ++i) {
          const auto& r = (*stream)[i];
          if (!std::isfinite(r.t) || (i && r.t <= (*stream)[i - 1].t) ||
              !std::all_of(r.v.begin(), r.v.end(), [](double v) { return std::isfinite(v); }))
            throw std::runtime_error("invalid or unordered recorded samples");
        }
      }
    }
    if (log || recorded) {
      std::vector<double> dts;
      for (std::size_t k = 1; k < imu.size(); ++k) dts.push_back(imu[k].t - imu[k - 1].t);
      std::nth_element(dts.begin(), dts.begin() + static_cast<long>(dts.size() / 2), dts.end());
      const double per_sample = std::sqrt(1.0 / (200.0 * dts[dts.size() / 2]));
      if (!calibration.empty()) {
        double hz, a, g, arw, grw, bias, ppm;
        std::istringstream values(calibration);
        if (!(values >> hz >> a >> g >> arw >> grw >> bias >> ppm >> gyro_bias.x() >> gyro_bias.y() >> gyro_bias.z()) ||
            !(values >> std::ws).eof() || !(hz > 0 && hz <= 1e6 && a > 0 && g > 0 && (arw == -1 || arw >= 0) &&
            (grw == -1 || grw >= 0) && std::abs(ppm) < 1e6) || !std::isfinite(bias) || !gyro_bias.allFinite())
          throw std::runtime_error("invalid sensor calibration");
        params.accel_noise = a * std::sqrt(200.0 / hz);
        params.gyro_noise = g * std::sqrt(200.0 / hz);
        if (arw >= 0) params.accel_bias_rw = arw;
        if (grw >= 0) params.gyro_bias_rw = grw;
        for (auto& r : vo) r.t = (r.t - bias) / (1.0 + ppm * 1e-6);
      }
      params.gyro_noise *= per_sample;
      params.accel_noise *= per_sample;
    } else {
      params.gyro_noise = 1.6968e-4 * std::sqrt(200.0);
      params.accel_noise = 2.0e-3 * std::sqrt(200.0);
      params.gyro_bias_rw = 1.9393e-5;
      params.accel_bias_rw = 3.0e-3;
    }
    // Datasheet noise leaves out scale-factor, misalignment, vibration and temperature
    // effects; the scale inflates all four IMU terms together to stand in for them.
    params.gyro_noise *= noise_scale;
    params.accel_noise *= noise_scale;
    params.gyro_bias_rw *= noise_scale;
    params.accel_bias_rw *= noise_scale;
    params.vo_bias_sigma = 0.01;
    constexpr double kFixSigma = 0.10, kVelSigma = 0.05, kBaroSigma = 0.10, kMagSigma = 0.02;
    constexpr double kAidingEnds = 15.0;  // s after start, for denied and inertial

    std::size_t start = 0;
    while (start < imu.size() && imu[start].t < gt.front().t) ++start;
    if (start + 1 >= imu.size() || imu[start + 1].t > gt.back().t)
      throw std::runtime_error("no replay interval shared by IMU and reference");
    std::size_t cursor = 0;
    const double t0 = imu[start].t;
    const Truth init = truthAt(gt, cursor, t0, flip);
    NavState x0;
    x0.p = init.p;
    x0.v = init.v;
    x0.q = init.q;
    x0.bg = gyro_bias;
    if (recorded && !vo_file.empty() && (vo.empty() || vo.back().t < t0 || vo.front().t > std::min(gt.back().t, imu.back().t)))
      throw std::runtime_error("no recorded VO in the replay interval");
    VecN sd;
    sd << 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.02, 0.02, 0.02, 0.2, 0.2, 0.2, 0.03, 0.03, 0.03, 0.01, 0.01, 0.01, 1e-3, 1e-3, 1e-3;
    if (log) sd.head<9>() << 1.0, 1.0, 1.0, 0.3, 0.3, 0.3, 0.05, 0.05, 0.05;  // the autopilot's own estimate is not truth
    MatN P0 = MatN::Zero();
    P0.diagonal() = sd.cwiseAbs2();
    auto nav = makeFilter(filter, params, x0, P0);
    Rng rng(seed);

    fs::create_directories(out_dir);
    std::ofstream out(out_dir / "telemetry.csv");
    out << "t,px,py,pz,vx,vy,vz,yaw,ex,ey,ez,evx,evy,evz,eyaw,pxx,pyy,pzz,pxy,pxz,pyz,syaw,aided\n" << std::fixed << std::setprecision(5);

    std::optional<double> baro_offset, declination;
    int fused[3] = {0, 0, 0}, offered[3] = {0, 0, 0};  // a log's GPS, baro, mag: passed the gate / tried
    const auto fuse = [&](int sensor, const Measurement& m) {
      ++offered[sensor];
      fused[sensor] += nav->update(m) ? 1 : 0;
    };
    long step = 0;
    for (std::size_t k = start; k + 1 < imu.size() && imu[k + 1].t <= gt.back().t; ++k, ++step) {
      const double dt = imu[k + 1].t - imu[k].t;
      if (recorded && dt > 0.05) throw std::runtime_error("gap in continuous IMU recording");
      if (dt <= 0.0 || dt > (log ? 0.1 : 0.05)) continue;  // dropped samples: skip the gap rather than integrate across it
      nav->predict(Vec3(imu[k].v[3], imu[k].v[4], imu[k].v[5]), Vec3(imu[k].v[0], imu[k].v[1], imu[k].v[2]), dt);
      const double t = imu[k + 1].t - t0;
      const Truth truth = truthAt(gt, cursor, imu[k + 1].t, flip);
      const bool position_aided = !recorded && (mode == "aided" || t < kAidingEnds);
      const bool velocity_aided = mode != "inertial" || t < kAidingEnds;
      if (log) {
        // The log's sensors, each fused once the IMU clock passes its timestamp.
        const double now = imu[k + 1].t;
        for (; next_gps < gps.size() && gps[next_gps].t <= now; ++next_gps) {
          const Row& r = gps[next_gps];
          if (position_aided && r.t >= t0) fuse(0, gpsMeasurement(Vec3(r.v[0], r.v[1], r.v[2]), kLogGpsSigmaH, kLogGpsSigmaV));
        }
        for (; next_baro < baro.size() && baro[next_baro].t <= now; ++next_baro) {
          if (baro[next_baro].t < t0) continue;
          // Baro height has its own datum: tie it to the reference height at its first sample.
          if (!baro_offset) baro_offset = -truth.p.z() - baro[next_baro].v[0];
          fuse(1, baroMeasurement(baro[next_baro].v[0] + *baro_offset, kLogBaroSigma));
        }
        for (; next_mag < mag.size() && mag[next_mag].t <= now; ++next_mag) {
          if (mag[next_mag].t < t0) continue;
          // Heading from the field turned into the world by the current attitude estimate: the
          // field's azimuth there is the yaw error, less the declination, taken once from the
          // reference attitude at the first sample.
          const Vec3 field(mag[next_mag].v[0], mag[next_mag].v[1], mag[next_mag].v[2]);
          if (!declination) {
            const Vec3 w = truth.q.toRotationMatrix() * field;
            declination = std::atan2(w.y(), w.x());
          }
          const Mat3 R = nav->state().q.toRotationMatrix();
          const Vec3 w = R * field;
          fuse(2, magMeasurement(wrapPi(yawOf(R) - (std::atan2(w.y(), w.x()) - *declination)), kLogMagSigma));
        }
      } else {
        if (step % 20 == 0 && position_aided) {
          nav->update(gpsMeasurement(truth.p + rng.normal3(kFixSigma), kFixSigma, kFixSigma));
        }
        if (!vo.empty()) {
          // Real VO, stamped at the middle of each frame interval: fuse it once the IMU clock
          // passes that time, as a delayed measurement.
          while (next_vo < vo.size() && vo[next_vo].t <= imu[k + 1].t) {
            const Row& r = vo[next_vo++];
            if (r.t < t0 || (recorded && r.v[3] <= 0)) continue;
            const int delay = static_cast<int>(std::lround((imu[k + 1].t - r.t) / dt));
            if (velocity_aided) nav->update(voMeasurement(Vec3(r.v[0], r.v[1], r.v[2]), kRealVoSigma, delay));
          }
        } else if (!recorded && step % 10 == 5 && velocity_aided) {
          nav->update(voMeasurement(truth.q.toRotationMatrix().transpose() * truth.v + rng.normal3(kVelSigma), kVelSigma, 0));
        }
        if (!recorded && step % 8 == 3) nav->update(baroMeasurement(-truth.p.z() + rng.normal(kBaroSigma), kBaroSigma));
        if (!recorded && step % 20 == 7) nav->update(magMeasurement(wrapPi(yawOf(truth.q.toRotationMatrix()) + rng.normal(kMagSigma)), kMagSigma));
      }

      if (step % 20 == 0 || (recorded && (k + 2 == imu.size() || imu[k + 2].t > gt.back().t))) {
        const NavState& x = nav->state();
        const MatN& P = nav->cov();
        const auto v3 = [&out](const Vec3& v) { out << v.x() << ',' << v.y() << ',' << v.z() << ','; };
        out << t << ',';
        v3(truth.p);
        v3(truth.v);
        out << yawOf(truth.q.toRotationMatrix()) << ',';
        v3(x.p);
        v3(x.v);
        out << yawOf(x.q.toRotationMatrix()) << ',' << P(0, 0) << ',' << P(1, 1) << ',' << P(2, 2) << ',' << P(0, 1) << ','
            << P(0, 2) << ',' << P(1, 2) << ',' << nav::yawSigma(x, P) << ',' << (position_aided ? 1 : 0) << '\n';
      }
      if (!nav->state().p.allFinite()) throw std::runtime_error("filter diverged");
    }
    if (!out.flush()) throw std::runtime_error("cannot write telemetry.csv");
    std::cout << dir.filename().string() << " mode=" << mode << " filter=" << nav->name() << " samples=" << step;
    if (log) {
      const char* names[3] = {"gps", "baro", "mag"};
      for (int i = 0; i < 3; ++i) std::cout << ' ' << names[i] << '=' << fused[i] << '/' << offered[i];
    }
    std::cout << "\n";
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "kestrel_replay: " << e.what() << "\n";
    return 2;
  }
}
