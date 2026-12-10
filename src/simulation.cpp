#include "kestrel/simulation.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <deque>
#include <iomanip>
#include <limits>
#include <memory>

#include "kestrel/integrity.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/terrain.hpp"
#include "kestrel/vehicle.hpp"

namespace kestrel {
namespace {

constexpr double kControlRate = 50.0;      // Hz
constexpr double kTickRate = 10.0;         // Hz, behavior tree and telemetry
constexpr double kTerrainFixRate = 1.0;    // Hz, terrain-matching fixes into the filter
constexpr std::uint64_t kTerrainSeed = 7;  // the map is the same in every run
constexpr int kTerrainParticles = 400;
constexpr double kTerrainMinHeight = 10.0;  // m above ground; matching is unreliable lower down
constexpr double kTerrainMinSpeed = 3.0;    // m/s; below this the terrain profile carries no information
constexpr double kFailedGyroSigma = 0.3;    // rad/s, assumed rate uncertainty of a failed axis

long every(double imu_rate, double rate) { return std::max(1L, std::lround(imu_rate / rate)); }

std::string fmt(double x) {
  char buf[32];
  std::snprintf(buf, sizeof buf, "%.1f", x);
  return buf;
}

// Logs an event whenever a boolean signal changes.
struct Edge {
  bool value = true;
  void update(bool now, double t, const char* lost, const char* restored, std::vector<Event>& events) {
    if (now != value) events.push_back({t, now ? restored : lost, ""});
    value = now;
  }
};

// Applies a measurement if the sensor is healthy; otherwise only tests it. Logs isolation
// and re-admission. Returns whether the innovation passed its gate.
bool fuse(NavFilter& filter, const Measurement& m, SensorHealth& health, const char* name, double t,
          std::vector<Event>& events) {
  const bool passed = health.healthy() ? filter.update(m) : filter.testNis(m) <= nav::gate(static_cast<int>(m.z.size()));
  if (health.record(passed)) {
    events.push_back({t, std::string(name) + (health.healthy() ? "_readmitted" : "_isolated"), "NIS " + fmt(filter.lastNis())});
  }
  return passed;
}

FilterParams paramsFrom(const SensorSpec& spec, const WindSpec& wind) {
  FilterParams p;
  // Short-term rate of change of a Gauss-Markov gust: sqrt(2 sigma^2 / tau), plus a small floor.
  p.wind_rw = std::max(0.02, wind.gust * std::sqrt(2.0 / wind.gust_tau));
  p.accel_noise = spec.accel_noise;
  p.gyro_noise = spec.gyro_noise;
  p.accel_bias_rw = spec.accel_bias_rw;
  p.gyro_bias_rw = spec.gyro_bias_rw;
  p.vo_bias_sigma = spec.vo_bias_sigma;
  p.vo_bias_tau = spec.vo_bias_tau;
  p.drag_k = spec.drag_k;
  p.history = std::max(8, static_cast<int>(std::lround(spec.vo_delay * spec.imu_rate)) + 8);
  return p;
}

void writeHeader(std::ostream& out) {
  out << "t,px,py,pz,vx,vy,vz,yaw,ex,ey,ez,evx,evy,evz,eyaw,"
         "pxx,pyy,pzz,pxy,pxz,pyz,syaw,bvo_x,bvo_y,bvo_z,tbvo_x,tbvo_y,tbvo_z,"
         "gps,vo,link,battery,scale,tscale,wn,we,twn,twe,gps_used,spoof,tan_n,tan_e,tan_sigma,"
         "baro_ok,mag_ok,imu_ok,mode,behavior\n";
  out << std::fixed << std::setprecision(4);
}

struct RowExtras {
  bool gps = true, vo = true, link = true, gps_used = true, baro_ok = true, mag_ok = true, imu_ok = true;
  double battery = 100.0, spoof = 0.0;
  Vec2 tan = Vec2::Constant(std::numeric_limits<double>::quiet_NaN());
  double tan_sigma = std::numeric_limits<double>::quiet_NaN();
};

void writeRow(std::ostream& out, double t, const TruthState& truth, const NavFilter& filter, const RowExtras& e,
              const Mission& mission) {
  const auto v3 = [&out](const Vec3& v) { out << v.x() << ',' << v.y() << ',' << v.z() << ','; };
  const NavState& x = filter.state();
  const MatN& P = filter.cov();
  out << t << ',';
  v3(truth.p);
  v3(truth.v);
  out << yawOf(truth.q.toRotationMatrix()) << ',';
  v3(x.p);
  v3(x.v);
  out << yawOf(x.q.toRotationMatrix()) << ',';
  out << P(0, 0) << ',' << P(1, 1) << ',' << P(2, 2) << ',' << P(0, 1) << ',' << P(0, 2) << ',' << P(1, 2) << ',';
  out << nav::yawSigma(x, P) << ',';
  v3(x.bvo);
  v3(truth.bvo);
  out << e.gps << ',' << e.vo << ',' << e.link << ',' << e.battery << ',';
  out << x.scale << ',' << truth.vo_scale << ',' << x.wind.x() << ',' << x.wind.y() << ',' << truth.wind.x() << ','
      << truth.wind.y() << ',';
  out << e.gps_used << ',' << e.spoof << ',' << e.tan.x() << ',' << e.tan.y() << ',' << e.tan_sigma << ',';
  out << e.baro_ok << ',' << e.mag_ok << ',' << e.imu_ok << ',';
  out << toString(mission.guidance().mode) << ',' << mission.activePath() << '\n';
}

}  // namespace

RunResult runScenario(const Scenario& s, std::uint64_t seed, std::ostream* csv) {
  const SensorSpec& spec = s.sensors;
  Rng rng(seed);
  const Terrain terrain(s.terrain_amplitude, kTerrainSeed);
  Vehicle vehicle(spec, s.wind, terrain, rng);
  const FilterParams params = paramsFrom(spec, s.wind);

  // The filters start from a perturbed truth, with a covariance matching the perturbation.
  VecN sd;
  sd << 1.0, 1.0, 0.5, 0.05, 0.05, 0.05, 0.01, 0.01, 0.05, Vec3::Constant(spec.accel_bias0),
      Vec3::Constant(spec.gyro_bias0), Vec3::Constant(spec.vo_bias_sigma), spec.vo_scale_sigma, 5.0, 5.0;
  NavState x0;
  x0.p = vehicle.truth().p + Vec3(rng.normal(sd(0)), rng.normal(sd(1)), rng.normal(sd(2)));
  x0.v = vehicle.truth().v + rng.normal3(sd(3));
  x0.q = vehicle.truth().q * expQuat(Vec3(rng.normal(sd(6)), rng.normal(sd(7)), rng.normal(sd(8))));
  MatN P0 = MatN::Zero();
  P0.diagonal() = sd.cwiseAbs2();
  std::unique_ptr<NavFilter> nav = makeFilter(s.filter, params, x0, P0);
  // Independent GPS-free solution: the yardstick the spoofing monitor compares GPS against.
  std::unique_ptr<NavFilter> reference = s.spoof_monitor ? makeFilter("eskf", params, x0, P0) : nullptr;

  SpoofMonitor spoof;
  SensorHealth gps_health, baro_health, mag_health;
  StuckDetector gyro_stuck, accel_stuck;
  TerrainNav tan(terrain, kTerrainParticles, seed + 17);
  Mission mission(s);

  RunResult result;
  result.filter = nav->name();
  result.waypoints = mission.waypoints();
  std::vector<Event> events;

  const double dt = 1.0 / spec.imu_rate;
  const long gps_every = every(spec.imu_rate, spec.gps_rate);
  const long baro_every = every(spec.imu_rate, spec.baro_rate);
  const long mag_every = every(spec.imu_rate, spec.mag_rate);
  const long vo_every = every(spec.imu_rate, spec.vo_rate);
  const long drag_every = every(spec.imu_rate, spec.drag_rate);
  const long range_every = every(spec.imu_rate, spec.range_rate);
  const long fix_every = every(spec.imu_rate, kTerrainFixRate);
  const long control_every = every(spec.imu_rate, kControlRate);
  const long tick_every = every(spec.imu_rate, kTickRate);
  const long steps = std::lround(s.duration / dt);
  const int vo_delay_steps = static_cast<int>(std::lround(spec.vo_delay / dt));

  Vec3 accel_cmd = Vec3::Zero();
  double battery = s.battery_start;
  Edge gps_edge, vo_edge, link_edge;
  bool gps_trusted = true, gps_accepting = true, imu_ok = true;
  int failed_gyro_axis = -1;
  double height_agl = 0.0;  // smoothed laser altimeter
  std::deque<std::pair<long, Vec3>> vo_queue;  // (deliver at step, measurement)
  Vec3 accel_sum = Vec3::Zero();
  int accel_count = 0;
  Vec3 gyro_hold = Vec3::Zero();
  bool gyro_holding = false;
  double baro_hold = 0.0;
  bool baro_holding = false;
  RowExtras row;
  if (csv != nullptr) writeHeader(*csv);

  long k = 0;
  for (; k <= steps; ++k) {
    const double t = static_cast<double>(k) * dt;
    if (k % tick_every == 0) {
      row.gps = !inAny(s.gps_outages, t);
      row.vo = !inAny(s.vo_outages, t);
      row.link = !inAny(s.link_losses, t);
      row.battery = battery;
      row.gps_used = row.gps && gps_trusted && gps_health.healthy();
      row.baro_ok = baro_health.healthy();
      row.mag_ok = mag_health.healthy();
      row.imu_ok = imu_ok;
      row.spoof = spoof.statistic();
      row.tan = tan.active() ? tan.mean() : Vec2::Constant(std::numeric_limits<double>::quiet_NaN());
      row.tan_sigma = tan.active() ? std::sqrt(tan.covariance().trace()) : std::numeric_limits<double>::quiet_NaN();
      gps_edge.update(row.gps, t, "gps_lost", "gps_restored", events);
      vo_edge.update(row.vo, t, "vo_lost", "vo_restored", events);
      link_edge.update(row.link, t, "link_lost", "link_restored", events);
      mission.tick({t, nav->state(), nav->cov().block<3, 3>(0, 0), row.link, battery, imu_ok, height_agl});
      if (csv != nullptr) writeRow(*csv, t, vehicle.truth(), *nav, row, mission);
      if (mission.finished()) break;
    }
    if (k % control_every == 0) accel_cmd = mission.accelCommand(nav->state());

    ImuSample imu = vehicle.step(accel_cmd, dt);
    if (inAny(s.gyro_stuck, t)) {
      if (!gyro_holding) gyro_hold = imu.gyro;
      gyro_holding = true;
      imu.gyro(s.gyro_stuck_axis) = gyro_hold(s.gyro_stuck_axis);
    } else {
      gyro_holding = false;
    }
    if (imu_ok && (gyro_stuck.update(imu.gyro) || accel_stuck.update(imu.accel))) {
      imu_ok = false;
      failed_gyro_axis = gyro_stuck.stuckAxis();
      events.push_back({t, "imu_fault", failed_gyro_axis >= 0 ? "gyro axis " + std::to_string(failed_gyro_axis) + " stuck for 0.5 s"
                                                               : std::string("accelerometer axis stuck for 0.5 s")});
      // Stop believing the failed axis, widen attitude uncertainty, and give every aiding
      // sensor a fresh hearing: their recent rejections were the IMU's fault, not theirs.
      if (failed_gyro_axis >= 0) {
        nav->degradeGyroAxis(failed_gyro_axis, kFailedGyroSigma);
        if (reference) reference->degradeGyroAxis(failed_gyro_axis, kFailedGyroSigma);
      }
      gps_health.clear();
      baro_health.clear();
      mag_health.clear();
    }
    if (failed_gyro_axis >= 0) imu.gyro(failed_gyro_axis) = 0.0;  // unknown rate: assume none, noise covers it
    if (!vehicle.onGround()) {
      const double drain = s.battery_drain_hover + s.battery_drain_speed2 * vehicle.truth().v.squaredNorm();
      battery = std::max(0.0, battery - drain * dt);
    }
    nav->predict(imu.accel, imu.gyro, dt);
    if (reference) reference->predict(imu.accel, imu.gyro, dt);
    accel_sum += imu.accel;
    ++accel_count;

    // Aiding measurements are taken at the end of this IMU interval.
    const long n = k + 1;
    const double tn = static_cast<double>(n) * dt;
    const bool gps_available = !inAny(s.gps_outages, tn);

    if (n % gps_every == 0 && gps_available) {
      Vec3 z = vehicle.gpsPosition();
      if (inAny(s.gps_glitches, tn)) z.x() += s.gps_glitch_offset;
      const double spoof_start = windowStart(s.gps_spoofs, tn);
      if (spoof_start >= 0.0) z.y() += s.gps_spoof_rate * (tn - spoof_start);
      if (gps_trusted) {
        const bool passed = fuse(*nav, gpsMeasurement(z, spec.gps_sigma_h, spec.gps_sigma_v), gps_health, "gps", tn, events);
        if (passed != gps_accepting) {
          events.push_back({tn, passed ? "gps_accepted" : "gps_rejected", "NIS " + fmt(nav->lastNis())});
          gps_accepting = passed;
        }
        // The gate already stops jumps; the spoofing test judges the fixes the gate let through.
        if (passed && gps_health.healthy() && reference &&
            spoof.update(z.head<2>(), spec.gps_sigma_h, reference->state().p.head<2>(), reference->cov().topLeftCorner<2, 2>())) {
          gps_trusted = false;
          events.push_back({tn, "gps_spoof_detected", "CUSUM " + fmt(spoof.statistic()) + "; switching to the GPS-free solution"});
          nav->reset(reference->state(), reference->cov());
        }
      }
    }
    if (n % baro_every == 0) {
      double altitude = vehicle.baroAltitude();
      if (inAny(s.baro_frozen, tn)) {
        if (!baro_holding) baro_hold = altitude;
        baro_holding = true;
        altitude = baro_hold;
      } else {
        baro_holding = false;
      }
      if (inAny(s.baro_biases, tn)) altitude += s.baro_bias;
      const Measurement m = baroMeasurement(altitude, spec.baro_sigma);
      fuse(*nav, m, baro_health, "baro", tn, events);
      if (reference && baro_health.healthy()) reference->update(m);
    }
    if (n % mag_every == 0) {
      double yaw = vehicle.magYaw();
      if (inAny(s.mag_disturbances, tn)) yaw = wrapPi(yaw + s.mag_disturbance);
      const Measurement m = magMeasurement(yaw, spec.mag_sigma);
      fuse(*nav, m, mag_health, "mag", tn, events);
      if (reference && mag_health.healthy()) reference->update(m);
    }
    if (n % vo_every == 0 && !inAny(s.vo_outages, tn)) vo_queue.emplace_back(n + vo_delay_steps, vehicle.voVelocity());
    while (!vo_queue.empty() && vo_queue.front().first <= n) {
      const Measurement m = voMeasurement(vo_queue.front().second, spec.vo_sigma, vo_delay_steps);
      nav->update(m);
      if (reference) reference->update(m);
      vo_queue.pop_front();
    }
    if (n % drag_every == 0) {
      const Vec3 mean_accel = accel_sum / static_cast<double>(std::max(1, accel_count));
      accel_sum.setZero();
      accel_count = 0;
      if (s.drag_aiding && !vehicle.onGround() && -nav->state().p.z() > 2.0) {
        const Measurement m = dragMeasurement(mean_accel.head<2>(), spec.drag_sigma);
        nav->update(m);
        if (reference) reference->update(m);
      }
    }
    if (n % range_every == 0) height_agl += 0.3 * (vehicle.laserRange() - height_agl);
    if (s.terrain_nav && n % range_every == 0 && height_agl > kTerrainMinHeight) {
      const bool gps_usable = gps_available && gps_trusted && gps_health.healthy();
      if (!gps_usable && !tan.active()) {
        tan.start(nav->state().p.head<2>(), nav->cov().topLeftCorner<2, 2>());
        events.push_back({tn, "terrain_nav_started", ""});
      } else if (gps_usable && tan.active()) {
        tan.stop();
        events.push_back({tn, "terrain_nav_stopped", ""});
      }
      if (tan.active()) {
        const double period = static_cast<double>(range_every) * dt;
        const Vec2 displacement = nav->state().v.head<2>() * period;
        // Particle spread grows with distance flown (velocity error), not with time, so a
        // hovering vehicle does not smear its particles along a terrain contour.
        tan.predict(displacement, 0.05 + 0.3 * displacement.norm());
        // A single height reading fits a whole contour line; only a moving vehicle sees a
        // terrain profile that pins down where it is.
        if (displacement.norm() > kTerrainMinSpeed * period) {
          const double terrain_height = -nav->state().p.z() - vehicle.laserRange();
          tan.update(terrain_height, std::sqrt(sq(spec.range_sigma) + nav->cov()(2, 2) + 0.25));
          // The particle filter moves with the navigation filter's velocity, so its fix is not
          // independent of the filter: inflate it rather than trust it at face value.
          if (n % fix_every == 0 && tan.converged()) {
            nav->update(positionFixMeasurement(tan.mean(), 3.0 * tan.covariance() + Mat2::Identity() * 4.0));
          }
        }
      }
    }

    if (!nav->state().p.allFinite() || !nav->cov().allFinite()) {
      result.outcome = "diverged";
      break;
    }
  }

  result.end_time = static_cast<double>(std::min(k, steps)) * dt;
  if (result.outcome.empty()) result.outcome = mission.outcome();
  result.final_position = vehicle.truth().p;
  result.events = mission.events();
  result.events.insert(result.events.end(), events.begin(), events.end());
  std::stable_sort(result.events.begin(), result.events.end(), [](const Event& a, const Event& b) { return a.t < b.t; });
  return result;
}

}  // namespace kestrel
