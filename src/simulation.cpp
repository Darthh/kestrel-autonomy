#include "kestrel/simulation.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <iomanip>

#include "kestrel/eskf.hpp"

namespace kestrel {
namespace {

constexpr double kControlRate = 50.0;  // Hz
constexpr double kTickRate = 10.0;     // Hz, behavior tree and telemetry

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

void writeHeader(std::ostream& out) {
  out << "t,px,py,pz,vx,vy,vz,yaw,ex,ey,ez,evx,evy,evz,eyaw,"
         "pxx,pyy,pzz,pxy,pxz,pyz,syaw,bvo_x,bvo_y,bvo_z,tbvo_x,tbvo_y,tbvo_z,"
         "gps,vo,link,battery,mode,behavior\n";
  out << std::fixed << std::setprecision(4);
}

void writeRow(std::ostream& out, double t, const TruthState& truth, const Eskf& eskf, bool gps, bool vo,
              bool link, double battery, const Mission& mission) {
  const auto v3 = [&out](const Vec3& v) { out << v.x() << ',' << v.y() << ',' << v.z() << ','; };
  const NavState& x = eskf.state();
  const Eskf::MatN& P = eskf.cov();
  out << t << ',';
  v3(truth.p);
  v3(truth.v);
  out << yawOf(truth.q.toRotationMatrix()) << ',';
  v3(x.p);
  v3(x.v);
  out << yawOf(x.q.toRotationMatrix()) << ',';
  out << P(0, 0) << ',' << P(1, 1) << ',' << P(2, 2) << ',' << P(0, 1) << ',' << P(0, 2) << ',' << P(1, 2) << ',';
  out << eskf.yawSigma() << ',';
  v3(x.bvo);
  v3(truth.bvo);
  out << gps << ',' << vo << ',' << link << ',' << battery << ',' << toString(mission.guidance().mode) << ','
      << mission.activePath() << '\n';
}

EskfParams paramsFrom(const SensorSpec& spec) {
  EskfParams p;
  p.accel_noise = spec.accel_noise;
  p.gyro_noise = spec.gyro_noise;
  p.accel_bias_rw = spec.accel_bias_rw;
  p.gyro_bias_rw = spec.gyro_bias_rw;
  p.vo_bias_sigma = spec.vo_bias_sigma;
  p.vo_bias_tau = spec.vo_bias_tau;
  return p;
}

}  // namespace

RunResult runScenario(const Scenario& s, std::uint64_t seed, std::ostream* csv, const SensorSpec& spec) {
  Rng rng(seed);
  Vehicle vehicle(spec, rng);

  // The filter starts from a perturbed truth, with a covariance matching the perturbation.
  Eskf::VecN sd;
  sd << 1.0, 1.0, 0.5, 0.05, 0.05, 0.05, 0.01, 0.01, 0.05, Vec3::Constant(spec.accel_bias0),
      Vec3::Constant(spec.gyro_bias0), Vec3::Constant(spec.vo_bias_sigma);
  NavState x0;
  x0.p = vehicle.truth().p + Vec3(rng.normal(sd(0)), rng.normal(sd(1)), rng.normal(sd(2)));
  x0.v = vehicle.truth().v + rng.normal3(sd(3));
  x0.q = vehicle.truth().q * expQuat(Vec3(rng.normal(sd(6)), rng.normal(sd(7)), rng.normal(sd(8))));
  Eskf::MatN P0 = Eskf::MatN::Zero();
  P0.diagonal() = sd.cwiseAbs2();
  Eskf eskf(paramsFrom(spec), x0, P0);

  Mission mission(s);
  RunResult result;
  result.waypoints = mission.waypoints();
  std::vector<Event> sensor_events;

  const double dt = 1.0 / spec.imu_rate;
  const long gps_every = every(spec.imu_rate, spec.gps_rate);
  const long baro_every = every(spec.imu_rate, spec.baro_rate);
  const long mag_every = every(spec.imu_rate, spec.mag_rate);
  const long vo_every = every(spec.imu_rate, spec.vo_rate);
  const long control_every = every(spec.imu_rate, kControlRate);
  const long tick_every = every(spec.imu_rate, kTickRate);
  const long steps = std::lround(s.duration / dt);

  Vec3 accel_cmd = Vec3::Zero();
  double battery = s.battery_start;
  Edge gps_edge, vo_edge, link_edge;
  bool gps_accepting = true;
  if (csv != nullptr) writeHeader(*csv);

  long k = 0;
  for (; k <= steps; ++k) {
    const double t = static_cast<double>(k) * dt;
    if (k % tick_every == 0) {
      const bool gps_ok = !inAny(s.gps_outages, t);
      const bool vo_ok = !inAny(s.vo_outages, t);
      const bool link_ok = !inAny(s.link_losses, t);
      gps_edge.update(gps_ok, t, "gps_lost", "gps_restored", sensor_events);
      vo_edge.update(vo_ok, t, "vo_lost", "vo_restored", sensor_events);
      link_edge.update(link_ok, t, "link_lost", "link_restored", sensor_events);
      mission.tick({t, eskf.state(), eskf.cov().block<3, 3>(0, 0), link_ok, battery});
      if (csv != nullptr) writeRow(*csv, t, vehicle.truth(), eskf, gps_ok, vo_ok, link_ok, battery, mission);
      if (mission.finished()) break;
    }
    if (k % control_every == 0) accel_cmd = mission.accelCommand(eskf.state());

    const ImuSample imu = vehicle.step(accel_cmd, dt);
    if (!vehicle.onGround()) {
      const double drain = s.battery_drain_hover + s.battery_drain_speed2 * vehicle.truth().v.squaredNorm();
      battery = std::max(0.0, battery - drain * dt);
    }
    eskf.predict(imu.accel, imu.gyro, dt);

    // Aiding measurements are taken at the end of this IMU interval.
    const long n = k + 1;
    const double tn = static_cast<double>(n) * dt;
    if (n % gps_every == 0 && !inAny(s.gps_outages, tn)) {
      Vec3 z = vehicle.gpsPosition();
      if (inAny(s.gps_glitches, tn)) z.x() += s.gps_glitch_offset;
      const bool accepted = eskf.updateGpsPosition(z, spec.gps_sigma_h, spec.gps_sigma_v);
      if (accepted != gps_accepting) {
        sensor_events.push_back({tn, accepted ? "gps_accepted" : "gps_rejected", "NIS " + fmt(eskf.lastNis())});
        gps_accepting = accepted;
      }
    }
    if (n % baro_every == 0) eskf.updateBaroAltitude(vehicle.baroAltitude(), spec.baro_sigma);
    if (n % mag_every == 0) eskf.updateMagYaw(vehicle.magYaw(), spec.mag_sigma);
    if (n % vo_every == 0 && !inAny(s.vo_outages, tn)) eskf.updateVoVelocity(vehicle.voVelocity(), spec.vo_sigma);

    if (!eskf.state().p.allFinite() || !eskf.cov().allFinite()) {
      result.outcome = "diverged";
      break;
    }
  }

  result.end_time = static_cast<double>(std::min(k, steps)) * dt;
  if (result.outcome.empty()) result.outcome = mission.outcome();
  result.final_position = vehicle.truth().p;
  result.events = mission.events();
  result.events.insert(result.events.end(), sensor_events.begin(), sensor_events.end());
  std::stable_sort(result.events.begin(), result.events.end(),
                   [](const Event& a, const Event& b) { return a.t < b.t; });
  return result;
}

}  // namespace kestrel
