#include "kestrel/simulation.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <deque>
#include <iomanip>
#include <limits>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string>

#include "kestrel/deep_ptr.hpp"
#include "kestrel/fdi.hpp"
#include "kestrel/integrity.hpp"
#include "kestrel/jamming.hpp"
#include "kestrel/landing_target.hpp"
#include "kestrel/lidar_odometry.hpp"
#include "kestrel/link_budget.hpp"
#include "kestrel/camera_flight.hpp"
#include "kestrel/mapnav.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/fmcw.hpp"
#include "kestrel/obstacle_map.hpp"
#include "kestrel/perception.hpp"
#include "kestrel/rio.hpp"
#include "kestrel/safety.hpp"
#include "kestrel/scene.hpp"
#include "kestrel/sensor_models.hpp"
#include "kestrel/telemetry_log.hpp"
#include "kestrel/gnss.hpp"
#include "kestrel/terrain.hpp"
#include "kestrel/vehicle.hpp"
#include "kestrel/yaw_estimator.hpp"

namespace kestrel {
namespace {

constexpr double kControlRate = 50.0;      // Hz
constexpr double kTickRate = 10.0;         // Hz, behavior tree and telemetry
constexpr double kSweepRate = 5.0;         // Hz, turns of the mapping lidar
constexpr double kTerrainHeightRate = 5.0;  // Hz, laser heights fused directly once the terrain lock is held
// Past this horizontal 1-sigma the local terrain plane says too little about where the vehicle
// is (it may sit on the wrong hill): fall back to the particle filter to find it again.
constexpr double kTerrainTrackMaxSigma = 20.0;  // m
constexpr int kTerrainTrackMaxRejects = 5;      // consecutive gated-out heights that mean the lock is lost
constexpr std::uint64_t kTerrainSeed = 7;  // the map is the same in every run
constexpr int kTerrainParticles = 400;
constexpr double kCameraRate = 5.0;        // Hz
constexpr double kTerrainMinHeight = 10.0;  // m above ground; matching is unreliable lower down
constexpr double kTerrainMinSpeed = 3.0;    // m/s; below this the terrain profile carries no information
constexpr double kFailedGyroSigma = 0.3;    // rad/s, assumed rate uncertainty of a failed axis
constexpr double kAvoidTau = 1.0;           // s, time constant for steering onto the avoidance velocity
constexpr double kAvoidAccel = 5.0;         // m/s^2, most acceleration avoidance may command, across and up or down
constexpr double kMapFixRate = 0.5;         // Hz, camera-to-map matches while GPS is out
constexpr double kMapMinHeight = 8.0;       // m above ground; lower, the image covers too little ground
constexpr double kFrameMinHeight = 40.0;    // m above ground; lower, a frame covers too few of the map's pixels
// Fixes a few seconds apart share the map's registration error (it varies over hundreds of
// metres), so each is weighted as if it carried more noise than one alone does.
constexpr double kMapFixInflation = 2.2;
constexpr std::uint64_t kMapSeed = 11;      // the reference map is the same in every run
constexpr double kBeaconRange = 300.0;      // m, ship-relative positioning reach around the deck
constexpr double kBeaconSigma = 0.3;        // m per axis, relative position
constexpr int kRaimReadmitEpochs = 50;      // 10 s at 5 Hz
constexpr std::uint64_t kGnssOrbitSeed = 6;  // gnss_orbits: the same orbits in every run
// Tight GNSS's receiver clock, a TCXO-class oscillator: white frequency noise on the bias and a
// random-walk drift (m/sqrt(s) and m/s/sqrt(s)). The simulator and the filter share the model.
constexpr double kClockBiasRw = 0.1;
constexpr double kClockDriftRw = 0.01;
constexpr double kPullOff = 80.0;           // m, the most that a repeater adds to the radar altimeter's range
constexpr double kShipNavSigma = 0.3;       // m per axis, the ship's own broadcast position
// A spare navigation channel takes over once the active one has refused this many more of its
// recent measurements: half of what isolates a sensor, so before a bad IMU costs a good compass.
constexpr int kChannelMargin = 6;
// The backup heading (yaw_estimator.hpp) overrules the compass once GPS velocity favours it over the
// main filter by this log-likelihood ratio. With a good compass it stayed under 9 in every scenario
// but the ones that spoof GPS or the gyro; a compass 3 degrees off passes 30.
constexpr double kBackupEvidence = 15.0;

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
// and re-admission, if there is a log. Returns whether the innovation passed its gate.
bool fuse(NavFilter& filter, const Measurement& m, SensorHealth& health, const char* name, double t,
          std::vector<Event>* log) {
  // An isolated sensor is only tested, which leaves lastNis() at some other sensor's value.
  const bool healthy = health.healthy();
  const bool applied = healthy && filter.update(m);
  const double nis = healthy ? filter.lastNis() : filter.testNis(m);
  const bool passed = healthy ? applied : nis <= nav::gate(static_cast<int>(m.z.size()));
  if (health.record(passed) && log != nullptr) {
    log->push_back({t, std::string(name) + (health.healthy() ? "_readmitted" : "_isolated"), "NIS " + fmt(nis)});
  }
  return passed;
}

// One channel of redundant navigation: its own IMU, barometer and magnetometer, the filter they
// feed (with its GPS-free twin), and how that filter gets on with every sensor. PX4 calls these
// EKF instances and ArduPilot EKF lanes. A scenario without nav_channels has just the one.
struct NavChannel {
  double last_gps = -1.0, gps_step = 0.0;
  Vec2 recovery_offset = Vec2::Zero();
  void acceptedGps(double t, const Vec3& before) {
    last_gps = t;
    gps_step = std::max(gps_step, (nav->state().p - before).head<2>().norm());
  }
  int unit = 0;  // which set of sensors: 0 is the vehicle's own, the others draw from `noise`
  Rng noise{0};
  ImuOffset turn_on;
  Vec3 ba = Vec3::Zero(), bg = Vec3::Zero();         // true biases of units above 0
  std::optional<ImuErrors> imu_errors;               // theirs too: the vehicle keeps its own IMU's
  ImuSample imu{Vec3::Zero(), Vec3::Zero()};         // the latest sample, as the filter got it
  DeepPtr<NavFilter> nav;
  DeepPtr<NavFilter> reference;  // GPS-free: the yardstick the spoofing monitor compares GPS against
  std::optional<YawEstimator> backup;  // backup_yaw: the heading without the compass
  double evidence = 0.0;               // CUSUM of how much better it explains GPS velocity than `nav` does
  double compass_off = 0.0;            // rad, the compass against `nav`, smoothed over 1 s
  bool compass_trusted = true;         // false for good once the backup has shown the compass wrong
  bool heading_known = true;           // false after a take-off without a compass, until the backup finds it
  bool heading_doubted = false;        // the backup contradicts the compass, or the heading held without one
  bool on_backup = false;
  SensorHealth gps_health, baro_health, mag_health, map_health, anomaly_health, beacon_health, airspeed_health, flow_health, gps_vel_health, radar_health, lidar_health;
  StuckDetector gyro_stuck, accel_stuck, baro_stuck{10};
  ScatterMeter accel_scatter, gyro_scatter;
  bool imu_ok = true;
  bool imu_noisy = false;  // it scatters far more than the filters were built for, and they have been told
  double vo_misfit = 3.0;  // NIS of the camera's velocity, smoothed over 2 s: 3 when the camera and this IMU agree
  int failed_gyro_axis = -1;
  Vec3 gyro_hold = Vec3::Zero();
  bool gyro_holding = false;
  FaultySensors faults{0};  // sensor_faults at work on this set
  double baro_hold = 0.0;
  bool baro_holding = false;
  Vec3 accel_sum = Vec3::Zero();
  int accel_count = 0;
  // Where the channel stood when a gyro reading first repeated, and the IMU samples since. If the axis turns
  // out to be stuck, that stretch is flown again without it.
  struct Past {
    DeepPtr<NavFilter> nav, reference;
    SensorHealth gps_health, gps_vel_health, baro_health, mag_health;
    std::vector<ImuSample> imu;
    double last_gps;
  };
  std::optional<Past> past;

  bool usable() const { return imu_ok && nav->state().p.allFinite(); }
  int rejects() const {
    return gps_health.rejects() + baro_health.rejects() + mag_health.rejects() + map_health.rejects() + anomaly_health.rejects() +
           beacon_health.rejects() + airspeed_health.rejects() + flow_health.rejects() + gps_vel_health.rejects() + radar_health.rejects() +
           lidar_health.rejects();
  }
};

// Telling a bad camera from a bad IMU (judgeCamera). In healthy flights the smoothed NIS stays under 4.5.
constexpr double kCameraSmoothing = 2.0;    // s
constexpr double kCameraMisfit = 8.0;       // smoothed NIS of its velocity (3 when all is well)
constexpr double kCameraUneasy = 5.0;       // smoothed NIS that no healthy camera and IMU reach
constexpr double kGpsMisfit = 6.0;          // mean NIS of the fixes (3 when all is well)
constexpr int kCameraFixes = 40;            // fixes heard before GPS has its say
constexpr double kCameraJumpAgo = 5.0;      // s before the doubt that a jump of its velocity still explains it
constexpr double kCameraPenalty = 20.0;     // s a camera found wrong stays out at least
constexpr double kDoubtedAccelSigma = 1.0;  // m/s^2 / sqrt(Hz), of an IMU found wrong
constexpr double kDoubtedGyroSigma = 0.1;   // rad/s / sqrt(Hz)
constexpr double kNoisyImu = 10.0;          // times the noise the filters assume: gusts, a snatching cable and wing flight reach 8
constexpr double kArbiterPatience = 30.0;   // s to wait for a turn that tells a spoofer from a bad reference
constexpr double kArbiterSettle = 10.0;     // s for GPS to set the solution right again

constexpr double kHardLanding = 3.0;  // m/s down onto the surface: the airframe breaks

// The wind the filter is tuned for. With Dryden turbulence the filter keeps its Gauss-Markov
// wind model, given the Dryden along-flow intensity and correlation time at mission height
// and cruise speed: a deliberate mismatch, as on a real vehicle.
WindSpec filterWind(const Scenario& s) {
  WindSpec w = s.wind;
  if (!w.dryden) return w;
  w.gust = drydenSigmaU(w.speed, s.altitude);
  w.gust_tau = drydenLengthU(s.altitude) / std::max(s.cruise_speed, std::max(w.speed, 1.0));
  return w;
}

// 1/m, the airframe drag a multirotor's filter allows for beside its rotors' (nav.cpp).
double bodyDrag(const Scenario& s) {
  return s.rotor_model && s.airframe == "multirotor" ? s.rotor_spec.bodyDrag() / (1.0 + s.payload_fraction) : 0.0;
}

FilterParams paramsFrom(const SensorSpec& spec, const WindSpec& wind, double imu_noise_scale, double body_drag) {
  FilterParams p;
  // Short-term rate of change of a Gauss-Markov gust: sqrt(2 sigma^2 / tau), plus a small floor.
  p.wind_rw = std::max(0.02, wind.gust * std::sqrt(2.0 / wind.gust_tau));
  p.accel_noise = spec.accel_noise * imu_noise_scale;
  p.gyro_noise = spec.gyro_noise * imu_noise_scale;
  p.accel_bias_rw = spec.accel_bias_rw * imu_noise_scale;
  p.gyro_bias_rw = spec.gyro_bias_rw * imu_noise_scale;
  p.vo_bias_sigma = spec.vo_bias_sigma;
  p.vo_bias_tau = spec.vo_bias_tau;
  p.drag_k = spec.drag_k;
  p.drag_k2 = body_drag;
  p.history = std::max(8, static_cast<int>(std::lround(spec.vo_delay * spec.imu_rate)) + 8);
  return p;
}

// The numeric telemetry columns; the CSV adds mode and behavior as text.
constexpr int kRowValues = 50;
constexpr const char* kColumns[kRowValues] = {
    "t", "px", "py", "pz", "vx", "vy", "vz", "yaw", "ex", "ey", "ez", "evx", "evy", "evz", "eyaw",
    "pxx", "pyy", "pzz", "pxy", "pxz", "pyz", "syaw", "bvo_x", "bvo_y", "bvo_z", "tbvo_x", "tbvo_y", "tbvo_z",
    "gps", "vo", "link", "battery", "scale", "tscale", "wn", "we", "twn", "twe", "gps_used", "spoof", "tan_n", "tan_e", "tan_sigma",
    "baro_ok", "mag_ok", "imu_ok", "safety", "wing", "gps_fused_at", "gps_step_m"};
bool isFlag(int column) { return (column >= 28 && column < 31) || column == 38 || (column >= 43 && column < 48); }

void writeHeader(std::ostream& out) {
  std::string header;
  for (const char* c : kColumns) header += std::string(c) + ',';
  out << header << "mode,behavior\n";
}

// The binary log's columns: the CSV's numeric ones, then the filter's whole covariance diagonal
// in error-state order (position, velocity, attitude, accel and gyro bias, VO bias, scale, wind).
std::vector<std::string> logColumns() {
  std::vector<std::string> columns(std::begin(kColumns), std::end(kColumns));
  for (int i = 0; i < kNavDim; ++i) columns.push_back("P" + std::to_string(i));
  return columns;
}

struct RowExtras {
  bool gps = true, vo = true, link = true, gps_used = true, baro_ok = true, mag_ok = true, imu_ok = true;
  bool safety = false, wing = false;
  double battery = 100.0, spoof = 0.0, gps_fused_at = -1.0, gps_step = 0.0;
  Vec2 tan = Vec2::Constant(std::numeric_limits<double>::quiet_NaN());
  double tan_sigma = std::numeric_limits<double>::quiet_NaN();
};

std::array<double, kRowValues> rowValues(double t, const TruthState& truth, const NavFilter& filter, const RowExtras& e) {
  const NavState& x = filter.state();
  const MatN& P = filter.cov();
  return {t, truth.p.x(), truth.p.y(), truth.p.z(), truth.v.x(), truth.v.y(), truth.v.z(), yawOf(truth.q.toRotationMatrix()),
          x.p.x(), x.p.y(), x.p.z(), x.v.x(), x.v.y(), x.v.z(), yawOf(x.q.toRotationMatrix()),
          P(0, 0), P(1, 1), P(2, 2), P(0, 1), P(0, 2), P(1, 2), nav::yawSigma(x, P),
          x.bvo.x(), x.bvo.y(), x.bvo.z(), truth.bvo.x(), truth.bvo.y(), truth.bvo.z(),
          double(e.gps), double(e.vo), double(e.link), e.battery,
          x.scale, truth.vo_scale, x.wind.x(), x.wind.y(), truth.wind.x(), truth.wind.y(),
          double(e.gps_used), e.spoof, e.tan.x(), e.tan.y(), e.tan_sigma,
          double(e.baro_ok), double(e.mag_ok), double(e.imu_ok), double(e.safety), double(e.wing), e.gps_fused_at, e.gps_step};
}

// snprintf, not iostream: MSVC's stream formatting takes a process-wide locale lock per
// number, which stalls the threads of a kestrel_sim --seeds batch. Same text either way.
void writeRow(std::ostream& out, double t, const TruthState& truth, const NavFilter& filter, const RowExtras& e,
              const Mission& mission) {
  const auto v = rowValues(t, truth, filter, e);
  std::string line;
  line.reserve(512);
  char buf[48];
  for (int i = 0; i < kRowValues; ++i) {
    std::snprintf(buf, sizeof buf, isFlag(i) ? "%.0f," : "%.4f,", v[static_cast<std::size_t>(i)]);
    line += buf;
  }
  line += toString(mission.guidance().mode);
  line += ',';
  line += mission.activePath();
  line += '\n';
  out.write(line.data(), static_cast<std::streamsize>(line.size()));
}


// An atlas site for map_source = atlas:<site>: the map camera's real photo and the ground's heights.
std::shared_ptr<const AtlasSite> siteFor(const Scenario& s) {
  if (s.site) return s.site;
  if (s.map_source.empty()) return nullptr;
  return std::make_shared<const AtlasSite>(loadAtlasSite(atlasFolder(s.map_source.substr(6)), s.map_camera_alt));
}

// On an atlas site the ground follows its elevation grid, sized to the survey as the ground
// station's mission planner sizes it, unless the scenario gives a surface of its own.
Terrain groundFor(const Scenario& s, const AtlasSite* site) {
  if (site == nullptr || !s.elevation_grid.empty() || s.terrain_amplitude != 0.0 || s.ship)
    return {s.terrain_amplitude, kTerrainSeed, s.elevation_grid, s.elevation_step};
  if (site->span > 0.0) {
    const int half = (site->samples - 1) / 2;
    const double step = 0.5 * site->span / half;
    return {0.0, kTerrainSeed, site->elevationGrid(step, half), step};
  }
  const auto [n0, e0, n1, e1] = s.survey;
  const double reach = std::max({200.0, std::abs(n0), std::abs(e0), std::abs(n1), std::abs(e1)});
  double step = std::min(500.0, std::ceil(reach * 1.2 / 32.0));
  while (step > 0.0 && (!std::isfinite(site->heightAt(-32 * step, -32 * step)) ||
                        !std::isfinite(site->heightAt(32 * step, 32 * step)))) --step;
  if (32 * step < reach) throw std::runtime_error("survey reaches beyond the atlas site");
  return {0.0, kTerrainSeed, site->elevationGrid(step), step};
}

Terrain terrainFor(const Scenario& s, const AtlasSite* site) {
  Terrain terrain = groundFor(s, site);
  terrain.setBuildings(s.buildings);
  return terrain;
}

std::shared_ptr<const Terrain> mapFor(const std::shared_ptr<const Terrain>& ground, const SensorSpec& made, const SensorSpec& stated,
                                      const Scenario& s, std::uint64_t seed) {
  const auto exact = [](const SensorSpec& m) { return m.terrain_map_error == 0.0 && m.terrain_map_cell == 0.0 && m.terrain_map_shift == 0.0; };
  if (exact(made) && exact(stated)) return ground;
  return std::make_shared<const Terrain>(ground->mapped(made, stated, Vec2(s.home[0], s.home[1]), seed));
}

}  // namespace

SafetyLimits safetyLimits(const Scenario& s) {
  SafetyLimits limits;
  limits.fence_radius = s.fence_radius;
  limits.fence_center = Vec2(s.home[0], s.home[1]);
  limits.zones = s.no_fly_zones;
  if (s.buildings_surveyed) limits.buildings = s.buildings;
  limits.building_margin = 0.5 * s.building_clearance;
  limits.wing_lateral = s.wingLateral();
  return limits;
}

// Everything one simulated vehicle needs; declaration order is construction order. The channel it
// inherits is the one it flies on; changing over swaps it with a spare.
struct AgentSim::State : NavChannel {
  State(const Scenario& scenario, std::uint64_t seed, std::ostream* telemetry, std::uint64_t scene_seed)
      : s(scenario), spec(scenario.sensors),
        truth_spec(scenario.sensor_mismatch ? scenario.truth_sensors : scenario.sensors),
        rng(seed), site(siteFor(scenario)),
        terrain_owner(std::make_shared<const Terrain>(terrainFor(scenario, site.get()))), terrain(*terrain_owner),
        map_owner(mapFor(terrain_owner, truth_spec, spec, scenario, scene_seed + 127)), map(*map_owner),
        vehicle(truth_spec, scenario.wind, terrain, rng, Vec2(scenario.home[0], scenario.home[1])),
        params(paramsFrom(spec, filterWind(scenario), scenario.imu_noise_scale, bodyDrag(scenario))), tan(map, kTerrainParticles, seed + 17), mission(s),
        safety(safetyLimits(s)), csv(telemetry), ground(kMapSeed, scenario.map_featureless, seed, site), map_rng(seed + 23) {
    if (!s.buildings_surveyed) {
      Terrain bare = map;
      bare.setBuildings(nullptr);
      surveyed = std::make_shared<const Terrain>(std::move(bare));
    }
    if (s.buildings || s.onboard_map) mission.setMap(surveyed);
    if (s.radar_altimeter) radar.emplace(seed + 97);
    if (s.terrain_follow) mission.followTerrain(map);
    if (s.safe_landing) mission.setLandingMap(surveyed);
    if (s.onboard_map) obstacles.emplace(Vec2(s.home[0], s.home[1]));
    map_lidar_rng = Rng(seed + 83);
    fog_rng = Rng(seed + 151);
    uwb_rng = Rng(seed + 157);
    Rng survey(seed + 158);
    for (const auto& anchor : s.uwb_anchors) surveyed_anchors.push_back(anchor + survey.normal3(s.uwb_survey_sigma));
    if (s.lidar_odometry) {
      turns.emplace(spec.lidar_sigma);
      lidar_mount = expRot(Rng(seed + 113).normal3(truth_spec.lidar_mount_error * kPi / 180.0));
    }
    ship_rng = Rng(seed + 43);
    gnss_rng = Rng(seed + 47);
    jam_rng = Rng(seed + 139);
    sat_held.fill(true);
    timing_rng = Rng(seed + 131);
    sat_rng.reserve(17);
    for (std::uint64_t p = 0; p < 17; ++p) sat_rng.emplace_back(seed + 47 + 100003ULL * p);
    sat_los_since.fill(-1.0);
    sensor_rng = Rng(seed + 61);
    load_rng = Rng(seed + 67);
    radar_rng = Rng(seed + 109);
    if (s.radar_velocity) radar_mount = expRot(radar_rng.normal3(truth_spec.radar_mount_error * kPi / 180.0));
    faults = FaultySensors(seed + 101);
    shared_faults = FaultySensors(seed + 103);
    gps_vel_rng = Rng(seed + 89);
    target_rng = Rng(seed + 71);
    if (s.mag_nav) anomaly_rng.emplace(seed + 79);
    if (scenario.gnss_pseudorange) sats = constellation(scenario.gnss_sky_seed, scenario.gnss_satellites);
    sats_held = static_cast<int>(sats.size());
    if (scenario.gnss_orbits) sat_orbits = orbits(sats, kGnssOrbitSeed);
    multipath.fill(std::numeric_limits<double>::quiet_NaN());
    map_cam.change = scenario.map_change;
    if (s.camera_flight) {
      FrameSpec frames;
      frames.mount_error = s.camera_mount_error * kPi / 180.0;
      frames.moving_roof = s.moving_roof;
      shutter.emplace(frames, std::make_shared<const PhotoGround>(loadPhotoGround(atlasFolder(s.map_source.substr(6)))), site, s.light, seed + 107);
      frames.moving_roof = {};  // Keep the true position and speed of the foreground out of odometry.
      frames.reject_moving = s.reject_moving;
      camera_nav.emplace(frames, site, params.gyro_noise);
      params.history += static_cast<int>(0.5 * spec.imu_rate / spec.vo_rate);  // a velocity is that of the time between two frames
      // How far off the ground is comes from the map, so what the map has wrong there is the camera's scale, and changes along the way.
      const double wrong = map.unsure() / s.altitude;
      params.scale_rw = std::hypot(params.scale_rw, wrong * std::sqrt(2.0 * s.cruise_speed / map.errorLength()));
    }
    // What a turn of the lidar says is half a turn old, however quick the camera is.
    if (s.lidar_odometry) params.history = std::max(params.history, static_cast<int>(every(spec.imu_rate, kSweepRate) / 2) + 8);
    vehicle.setTailsitter(scenario.airframe == "tailsitter");
    vehicle.setPayloadFraction(scenario.payload_fraction);
    vehicle.setMotors(scenario.thrust_to_weight, scenario.motor_tau);
    if (scenario.rotor_model && scenario.airframe == "multirotor") {
      vehicle.setRotorModel(scenario.rotor_spec);
      if (scenario.slung_mass > 0.0) vehicle.setSlungLoad(scenario.slung_mass, scenario.cable_length);
      if (scenario.motor_fdi) fdi.emplace(vehicle.rotorcraft()->spec(), 1.0 + scenario.payload_fraction, 1.0 / spec.imu_rate);
    }
    vehicle.setGroundEffect(scenario.ground_effect);
    vehicle.setWingSpec(scenario.wing_spec);
    vehicle.setWingAero(scenario.wing_aero);
    rotor_failed.assign(scenario.motor_failures.size(), 0);
    vehicle.setBattery({scenario.battery_start, scenario.battery_drain_hover, scenario.battery_drain_speed2,
                        scenario.battery_drain_wing, scenario.ambient_temp});
    // Drag-limited top speed, a quarter above cruise: rotorcraft from cruise_speed, wings from wing_speed.
    vehicle.setMaxSpeed(std::max(25.0, 1.25 * (scenario.airframe == "multirotor" ? scenario.cruise_speed : scenario.wing_speed)));
    vehicle.setWingLimits(scenario.wingLateral(), scenario.wing_accel);
    if (scenario.ship) {
      ship = std::make_unique<Ship>(Vec2(scenario.home[0], scenario.home[1]), scenario.ship_speed, scenario.ship_heading,
                                    scenario.sea_state, seed + 41, scenario.ship_turn_rate);
      vehicle.setShip(ship.get());
      last_deck_pos = Vec2(scenario.home[0], scenario.home[1]);
    }
    maritime_rng = Rng(seed + 137);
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
    if (s.backup_yaw) backup.emplace(params, x0, P0);
    if (blind_start) {  // nothing on the pad tells the heading
      x0.q = expQuat(Vec3(0.0, 0.0, 2.0 * kPi * gps_vel_rng.uniform())) * x0.q;
      nav::widenHeading(x0, P0, sq(kPi) / 3.0);
      heading_known = !backup;
    }
    if (s.coop_localization) params.peer_ranges = s.agents - 1;
    nav = makeFilter(s.filter, params, x0, P0);
    if (s.spoof_monitor) reference = makeFilter("eskf", params, x0, P0);
    if (s.terrain_nav && map.unsure() > 0.0) nav->enableMapError(map.unsure(), map.errorLength());
    if (s.gnss_tight) nav->enableClock(300.0, 2.0, kClockBiasRw, kClockDriftRw);  // learnt from the first epochs
    for (int unit = 1; unit < s.nav_channels; ++unit) {
      NavChannel& c = spares.emplace_back();
      c.unit = unit;
      c.faults = FaultySensors(seed + 101 + 1000000 * static_cast<std::uint64_t>(unit));
      c.noise = Rng(seed + 1000000 * static_cast<std::uint64_t>(unit));  // clear of the neighbouring drones' streams
      if (truth_spec.imuErrors()) c.imu_errors.emplace(truth_spec, c.noise);
      c.turn_on = turnOn(truth_spec, c.noise);
      c.ba = c.turn_on.accel;
      c.bg = c.turn_on.gyro;
      c.nav = nav->clone();
      if (reference) c.reference = reference->clone();
      c.backup = backup;
      c.heading_known = heading_known;
    }

    dt = 1.0 / spec.imu_rate;
    gps_every = every(spec.imu_rate, spec.gps_rate);
    baro_every = every(spec.imu_rate, spec.baro_rate);
    mag_every = every(spec.imu_rate, spec.mag_rate);
    vo_every = every(spec.imu_rate, spec.vo_rate);
    drag_every = every(spec.imu_rate, spec.drag_rate);
    range_every = every(spec.imu_rate, spec.range_rate);
    terrain_every = every(spec.imu_rate, kTerrainHeightRate);
    airspeed_every = every(spec.imu_rate, spec.airspeed_rate);
    flow_every = every(spec.imu_rate, spec.flow_rate);
    radar_every = every(spec.imu_rate, spec.radar_rate);
    lidar_every = every(spec.imu_rate, spec.lidar_rate);
    sweep_every = every(spec.imu_rate, kSweepRate);
    target_every = every(spec.imu_rate, truth_spec.target_rate);
    if (s.lidar) lidar_ranges.assign(static_cast<std::size_t>(s.lidar_beams), std::numeric_limits<double>::quiet_NaN());
    map_every = every(spec.imu_rate, kMapFixRate);
    control_every = every(spec.imu_rate, kControlRate);
    tick_every = every(spec.imu_rate, kTickRate);
    steps = std::lround(s.duration / dt);
    vo_delay_steps = static_cast<int>(std::lround(truth_spec.vo_delay / dt));
    vo_stamp_steps = static_cast<int>(std::lround(spec.vo_delay / dt));
    next_vo_step = vo_every;
    battery = vehicle.battery().usable();
    camera_every = every(spec.imu_rate, kCameraRate);
    if (s.sar_targets > 0) {
      CameraSpec cam;
      cam.half_angle = 0.5 * s.camera_fov * kPi / 180.0;
      cam.detect_prob = s.detect_prob;
      cam.false_alarms = s.false_alarm_rate;
      cam.banks = s.airframe != "multirotor";
      sar_start = placeTargets(s.sar_targets, s.survey, scene_seed * 31 + 7, terrain.buildings());
      camera = std::make_unique<SarCamera>(cam, sar_start, seed + 99);
      tracker.setDrift(Vec2(s.target_drift[0], s.target_drift[1]));
      // Illustrative thermal detector: coarser bearings, narrower field, independent
      // detector noise. Both views share the same pose error and simulated people.
      cam.half_angle *= 0.8;
      cam.bearing_sigma *= 2.0;
      thermal = std::make_unique<SarCamera>(cam, sar_start, seed + 271828);
      thermal_tracker.setDrift(Vec2(s.target_drift[0], s.target_drift[1]));
      if (s.target_walk > 0.0) {
        walkers.emplace(sar_start, s.target_walk, s.survey, scene_seed * 41 + 3);
        tracker.setWalk(s.target_walk);
        thermal_tracker.setWalk(s.target_walk);
      }
    }
    if (csv != nullptr) writeHeader(*csv);
  }

  bool step();

  Scenario s;
  SensorSpec spec;        // filter assumptions
  SensorSpec truth_spec;  // simulated measurement parameters (equals spec unless sensor_mismatch)
  Rng rng;
  std::shared_ptr<const AtlasSite> site;
  // The noise to state for a height of the map read `ahead` metres from under the drone, when `heights` a second are read there.
  // The filter learns how far the map is off in height below it. It does not learn how much that differs further on, or where
  // the drone really is, nor that the whole map lies to one side, nor what is between its posts. It meets each of those again
  // and again on its way.
  double mapNoise(const TerrainPlane& plane, double heights, double ahead) const {
    if (&map == &terrain) return 0.0;
    const double step = nav->state().v.head<2>().norm() / heights;
    const double away = sq(ahead) + nav->cov().topLeftCorner<2, 2>().trace();  // m^2
    const double elsewhere = map.unsure() * std::sqrt(1.0 - std::exp(-2.0 * away / sq(map.errorLength())));
    const double between = plane.between > 0.0 ? repeatedErrorSigma(plane.between, map.cell(), step) : 0.0;
    return std::hypot(repeatedErrorSigma(std::hypot(plane.shifted, elsewhere), map.errorLength(), step), between);
  }

  // Shared and never changed, so a copied State (a checkpoint) keeps its vehicle and terrain
  // navigator pointing at a surface that outlives either copy.
  std::shared_ptr<const Terrain> terrain_owner;
  const Terrain& terrain;
  std::shared_ptr<const Terrain> map_owner;  // and what the drone has of it: the same, or a worse one
  const Terrain& map;
  std::shared_ptr<const Terrain> surveyed = map_owner;  // the same without the buildings that nobody told the drone of
  Vehicle vehicle;
  FilterParams params;
  std::vector<NavChannel> spares;  // channels not flown on, kept up to date
  SpoofMonitor spoof;
  double fix_sigma = spec.gps_sigma_h;  // m, of the last GPS fix, per axis
  FaultySensors shared_faults{0};  // sensor_faults on what the sets share: GPS, camera and altimeter
  // The camera as far as the IMU and GPS bear it out. While they disagree it is left out, and GPS says which of the
  // two is wrong.
  enum class CameraState { Trusted, Doubted, Isolated } camera_state = CameraState::Trusted;
  double camera_since = 0.0;            // s, when it got into that state
  double gps_misfit = 0.0;              // mean NIS of the fixes since the camera is doubted, of the last 40 at most
  int refused_before = 0;               // sensors that were isolated by then
  int passing = 0;                      // times it was doubted without GPS and fitted again
  double camera_jump = -1e9;            // s, when its velocity over the ground last changed faster than a vehicle can
  StuckDetector camera_stuck{10};
  std::optional<Vec3> camera_was;       // m/s, that velocity one frame before
  bool camera_for_good = false;         // isolated by the arbiter: it fits the IMU, so nothing would show it is right again
  int gps_heard = 0;                    // and their number
  GpsArbiter arbiter;
  bool gps_vouched = true;              // false once the reference has had to start again from a GPS nobody could check
  double restart_reference = -1.0;      // s, when the reference starts again from the solution GPS has set right
  double spoof_suspected = -1.0;        // s, when GPS and the reference first parted, until it is clear why
  bool gps_checked = true;  // the spoofing test runs, and could see a false GPS before it leads the vehicle far off (checkGps)
  TerrainNav tan;
  Mission mission;
  SafetyMonitor safety;
  std::ostream* csv;
  std::ostream* environment = nullptr;
  std::ostream* gnss_log = nullptr;  // scoring only: per-satellite visibility
  std::ostream* lidar_log = nullptr; // scoring/analysis: per-firing LiDAR returns
  std::ostream* klog = nullptr;  // binary telemetry log
  SensorTap tap;
  DeepPtr<NavFilter> external;
  double external_stamp = -1.0;
  const NavFilter& solution() const { return external ? *external : *nav; }
  std::vector<FlightSample>* samples = nullptr;
  std::size_t logged_mission = 0, logged_sensor = 0;  // events already in the log

  void logRecord(double t) {
    LogRecord r;
    r.step = static_cast<std::uint32_t>(k);
    const auto v = rowValues(t, vehicle.truth(), solution(), row);
    r.values.assign(v.begin(), v.end());
    for (int i = 0; i < kNavDim; ++i) r.values.push_back(solution().cov()(i, i));
    r.mode = toString(mission.guidance().mode);
    r.behavior = mission.activePath();
    const auto& said = mission.events();
    r.events.assign(said.begin() + static_cast<std::ptrdiff_t>(logged_mission), said.end());
    r.events.insert(r.events.end(), events.begin() + static_cast<std::ptrdiff_t>(logged_sensor), events.end());
    logged_mission = said.size();
    logged_sensor = events.size();
    writeLogRecord(*klog, r);
  }
  DeepPtr<SarCamera> camera, thermal;
  TargetTracker tracker, thermal_tracker;
  std::vector<Vec2> sar_start;  // where the people were at t = 0; they drift with target_drift
  std::optional<Walkers> walkers;  // or wander on foot (target_walk)
  long camera_every = 1;
  GroundTexture ground;
  Rng map_rng;  // its own stream, so switching map navigation on leaves the rest of the run alike
  MapCameraSpec map_cam;
  std::optional<Rng> anomaly_rng;
  Edge anomaly_tracking{false};
  long map_every = 1;
  bool terrain_tracking = false;  // laser heights go straight into the filter
  int terrain_rejects = 0;
  bool map_active = false;
  bool map_matching = true;  // the last match was accepted
  DeepPtr<Ship> ship;
  Rng ship_rng{0};
  Rng maritime_rng{0};
  Vec2 last_deck_pos = Vec2::Zero();
  int deck_broadcast_drops = 0, deck_glare_misses = 0, deck_fixes_refused = 0;
  bool beacon_in_range = false;
  std::vector<Satellite> sats;  // pseudorange GNSS: the sky, fixed for the flight
  Rng jam_rng{0};               // gnss_jamming: what the jamming adds to the noise, and how the receiver measures it
  double jamming = 0.0;         // by the truth, as a multiple of the receiver's usual noise
  double jamming_db = 0.0;      // the rise of the noise as the receiver measures it, smoothed
  bool jamming_noticed = false;
  std::array<bool, 17> sat_held{};  // per PRN: the receiver follows it
  double jammed_rate_var = 0.0;     // (m/s)^2, what jamming adds to the velocity of the latest fix
  int sats_held = 0;            // of those in view
  double jam_fade = 0.0;        // dB: how the antenna happens to look at the jammer
  Vec3 jam_place = Vec3::Zero();  // where the drone believed it was, smoothed like jamming_db
  std::optional<Vec2> jam_last;   // the place of its latest reading
  JammerFinder jam_finder;        // gps_jammers_known = 0
  std::vector<JamReading> jam_readings;  // not passed on yet
  double jam_looked = -1e9;       // s
  std::optional<Zone> jam_told;   // the circle that the mission knows of
  Rng gnss_rng{0};              // its own stream, so pseudorange GNSS leaves the rest of the run alike
  std::vector<Rng> sat_rng;     // per-PRN streams for gnss_scene_visibility so blocking one leaves others untouched
  std::array<double, 17> sat_los_since{};  // s, when each PRN regained direct LOS (< 0: blocked)
  Rng timing_rng{0};            // clock/jitter/delay/drop/duplicate stream (unused unless timing_model)
  long next_vo_step = 1;
  std::deque<double> seen_vo_times;
  PacketCounts vo_packets;
  int raim_excluded = -1;       // the satellite RAIM is holding out
  int raim_clean = 0;           // epochs in a row that satellite has agreed with the others
  bool raim_refusing = false;
  std::vector<Orbit> sat_orbits;  // gnss_orbits: where the sky moves
  std::array<double, 17> multipath{};  // per PRN, m (NaN until the satellite is first seen)
  Vec2 rx_clock{40.0, 0.3};       // tight GNSS's receiver clock: bias m, drift m/s
  double last_gnss_t = -1.0;      // the previous receiver epoch
  double last_touchdown = -1.0;
  Rng gps_vel_rng{0};  // GPS velocity, and the heading a start without a compass guesses: their own stream
  bool blind_start = inAny(s.mag_outages, 0.0);
  Rng sensor_rng{0};  // airspeed, flow and lidar: their own stream, so turning them on leaves the rest of the run alike
  long airspeed_every = 1, flow_every = 1, lidar_every = 1;
  Rng radar_rng{0};  // radar_velocity: its own stream too
  Mat3 radar_mount = Mat3::Identity();
  long radar_every = 1;
  std::vector<double> lidar_ranges;  // latest range per beam, NaN = no return
  std::optional<ObstacleMap> obstacles;       // onboard_map: what its lidar has added to the survey
  std::shared_ptr<const Buildings> believed;  // both together, once there is something to add
  std::vector<Vec3> surveyed_anchors;
  Rng map_lidar_rng{0}, fog_rng{0}, uwb_rng{0};
  UwbCounts uwb;
  bool fuseRange(const Vec3& anchor, const Mat3& anchor_cov, double range, double sigma) {
    const auto apply = [&](NavFilter& filter) { return filter.update(rangeMeasurement(anchor, anchor_cov, range, sigma, filter.state().p)); };
    for (NavChannel& c : spares) apply(*c.nav);
    return apply(*nav);
  }

  void rangeAnchors(double t) {
    const Vec3& rx = vehicle.truth().p;
    for (std::size_t i = 0; i < s.uwb_anchors.size(); ++i) {
      ++uwb.attempted;
      const Vec3& anchor = s.uwb_anchors[i];
      const Vec3 delta = anchor - rx;
      const double d = delta.norm();
      const double range_noise = uwb_rng.normal(s.uwb_sigma);
      const bool missed = uwb_rng.uniform() < s.uwb_drop_prob;
      if (missed || d < 0.05 || d > 100.0 || (s.uwb_failed == static_cast<int>(i + 1) && t >= s.uwb_fail_at)) {
        ++uwb.dropped;
        continue;
      }
      const bool blocked = traceScene(terrain, s.boxes, rx, delta / d, d - 0.01).object >= 0;
      if (blocked) ++uwb.blocked;
      const double measured = d + range_noise + (blocked ? s.uwb_nlos_bias : 0.0);
      if (measured > 0 && fuseRange(surveyed_anchors[i], sq(s.uwb_survey_sigma) * Mat3::Identity(), measured, s.uwb_sigma)) {
        ++uwb.fused;
        aids.uwb = t;
      }
    }
  }
  bool lostEcho(double range) {
    const Weather& w = s.wind.weather;
    if (w.visibility >= Weather{}.visibility && w.rain == 0.0) return false;
    return fog_rng.uniform() < lidarDropoutProb(range, w.visibility, w.rain);
  }
  std::optional<LidarOdometry> turns;  // lidar_odometry
  Mat3 lidar_mount = Mat3::Identity();
  int plain_turns = 0;                 // of late that did not show every direction; below 0, that did
  bool lidar_plain = false;
  Vec3 turn_path = Vec3::Zero();       // the way the drone thinks it has come since the last turn
  Vec3 half_turn_v = Vec3::Zero();     // and how it flew half way
  Quat half_turn_q = Quat::Identity();
  long sweep_every = 1, sweeps = 0;
  bool has_prev_sweep = false;
  Vec3 prev_sweep_p = Vec3::Zero(), prev_sweep_ep = Vec3::Zero();
  Quat prev_sweep_q = Quat::Identity(), prev_sweep_eq = Quat::Identity();
  void turnLidar(double t);
  void matchTurn(LidarOdometry& matcher, const LidarTurn& turn, double period, double t);
  void mapObstacles(ObstacleMap& found, const std::vector<ObstacleMap::Beam>& sweep, double t);
  void applyLimits() {
    SafetyLimits limits = safetyLimits(s);
    if (believed) limits.buildings = believed;
    safety.setLimits(limits);
  }
  Rng target_rng{0};  // the precision-landing camera's own stream
  long target_every = 1;
  TargetEstimator target_est;
  std::deque<std::pair<double, TargetFix>> target_queue;  // (deliver at, fix taken target_latency earlier)
  bool target_tracking = false;
  TargetSighting last_sight;
  double last_sight_t = -1.0;

  // Lowest the ground ahead comes below the vehicle along any lidar beam (by the estimated attitude).
  double lidarFloor() const {
    double floor = std::numeric_limits<double>::infinity();
    const Mat3 R = nav->state().q.toRotationMatrix();
    for (int i = 0; i < s.lidar_beams; ++i) {
      const double r = lidar_ranges[static_cast<std::size_t>(i)];
      if (std::isfinite(r)) floor = std::min(floor, r * (R * lidarBeam(i, s.lidar_beams)).z());
    }
    return floor;
  }

  double dt = 0.005;
  long gps_every = 1, baro_every = 1, mag_every = 1, vo_every = 1, drag_every = 1, range_every = 1, terrain_every = 1;
  long control_every = 1, tick_every = 1, steps = 0;
  int vo_delay_steps = 0;  // how late a frame comes
  int vo_stamp_steps = 0;  // how late the filter takes it to be

  long k = 0;
  bool over = false;
  std::string outcome;
  std::vector<Event> events;
  Vec3 accel_cmd = Vec3::Zero();
  double battery = 100.0;
  Edge gps_edge, vo_edge, link_edge, texture_edge, video_edge;
  Camera camera_model;
  DeepPtr<NavFilter> vio;
  int vio_updates = 0;
  bool camera_valid = true;
  std::optional<PhotoCamera> shutter;  // camera_flight: takes the frames, at the true pose
  std::optional<CameraNav> camera_nav; // and what the drone makes of them
  double sight_t = -1.0;               // s, of the last velocity from them
  std::vector<CameraLook> looks;
  Vec3 look_p = Vec3::Zero();  // truth at the frame before, for the true mean velocity
  Quat look_q = Quat::Identity();
  double contrast = 1.0;
  double quality() const {
    const auto& x = vehicle.truth();
    const double h = std::max(0.5, -x.p.z() - terrain.height(x.p.x(), x.p.y()));
    double mean = 0.0, square = 0.0;
    for (int i = -3; i <= 3; ++i) {
      for (int j = -3; j <= 3; ++j) {
        const double pixel = ground.seen(x.p.x() + i * h / 6, x.p.y() + j * h / 6, 0.0);
        mean += pixel;
        square += pixel * pixel;
      }
    }
    const double sd = std::sqrt(std::max(0.0, square / 49 - sq(mean / 49)));
    return std::min(1.0, sd / 0.06) * s.light * transmission(s.wind.weather, h);
  }
  bool gps_trusted = true, gps_accepting = true, safety_was_active = false;
  Vec3 last_accel = Vec3::Zero(), last_gyro = Vec3::Zero();
  double height_agl = 0.0;  // smoothed altimeter
  std::optional<RadarAltimeter> radar;  // radar_altimeter: in place of the laser
  double radar_doubt = 0.0;             // the share of late looks with an echo that is not the ground's
  bool radar_lied_to = false;
  Aids aids;
  // Metres to what is straight below by the altimeter. NaN when the radar believes none of its echoes.
  double groundRange() {
    Vec3 range(radar ? radar->last().height : vehicle.laserRange(), 0.0, 0.0);
    const bool heard = shared_faults.apply(s.sensor_faults, SensorFault::Sensor::Range, static_cast<double>(k + 1) * dt, range, 1);
    return heard ? static_cast<double>(range.x()) : std::numeric_limits<double>::quiet_NaN();
  }
  void lookDown(RadarAltimeter& altimeter, double t) {
    const double start = windowStart(s.altimeter_spoofs, t);
    const auto late = start >= 0.0 ? std::optional(std::min(kPullOff, s.altimeter_spoof_rate * (t - start))) : std::nullopt;
    const auto& look = altimeter.look(vehicle.rangeBelow(), vehicle.truth().v, late, s.altimeter_check);
    // Beside an echo that is the ground's. A single one that it doubts may be the ground's after all, seen from a hover.
    const auto believed_ones = std::count_if(look.echoes.begin(), look.echoes.end(), [](const auto& e) { return e.real >= 0.5; });
    const bool odd = s.altimeter_check && believed_ones > 0 && static_cast<std::size_t>(believed_ones) < look.echoes.size();
    radar_doubt += 0.1 * ((odd ? 1.0 : 0.0) - radar_doubt);
    const bool lied_to = radar_doubt > (radar_lied_to ? 0.2 : 0.6);
    if (lied_to != radar_lied_to) {
      events.push_back({t, lied_to ? "altimeter_spoofed" : "altimeter_clear", lied_to ? "an echo that is not the ground's; it is left out" : ""});
    }
    radar_lied_to = lied_to;
  }
  std::deque<std::pair<long, Measurement>> vo_queue;  // (deliver at step, measurement)
  RowExtras row;
  std::vector<Neighbour> neighbours;
  bool avoiding = false;
  Vec3 avoid_held = Vec3::Zero();  // the velocity avoidance chose last, kept while it goes on avoiding
  double spoof_entry = -1.0;  // when the vehicle entered a spoofer's footprint
  int wind_index = -1;        // last wind change applied
  std::vector<char> rotor_failed;  // per motor_failures entry: applied yet
  bool motor_ok = true;
  Rng load_rng{0};          // the cable-angle sensor's own stream
  Vec3 load_offset = Vec3::Zero(), load_rate = Vec3::Zero();  // measured, NED: load relative to the airframe
  double max_swing = 0.0, release_swing = -1.0;  // rad, truth
  // A cable-angle sensor at the hook: where the load hangs and how fast it moves relative to the
  // airframe, modelled as the truth plus white noise.
  void senseLoad() {
    const SlungLoad& l = vehicle.slungLoad();
    load_offset = l.p - vehicle.truth().p + load_rng.normal3(0.05);
    load_rate = l.v - vehicle.truth().v + load_rng.normal3(0.1);
  }
  std::optional<MotorFdi> fdi;  // motor_fdi: no ESC telemetry, failures isolated from the IMU

  // The satellites in view at t: the fixed sky, or the orbits' (gnss_orbits); in a canyon only
  // the gnss_canyon_keep highest.
  std::vector<Satellite> skyNow(double t) const {
    std::vector<Satellite> sky = s.gnss_orbits ? skyAt(sat_orbits, t) : sats;
    if (inAny(s.gnss_canyons, t) && static_cast<int>(sky.size()) > s.gnss_canyon_keep) {
      std::stable_sort(sky.begin(), sky.end(), [](const Satellite& a, const Satellite& b) { return a.los.z() < b.los.z(); });
      sky.resize(static_cast<std::size_t>(s.gnss_canyon_keep));
    }
    return sky;
  }

  double truthRangeSigma() const { return s.sensor_mismatch && s.truth_gnss_range_sigma > 0.0 ? s.truth_gnss_range_sigma : s.gnss_range_sigma; }
  double truthRateSigma() const { return s.sensor_mismatch && s.truth_gnss_rate_sigma > 0.0 ? s.truth_gnss_rate_sigma : s.gnss_rate_sigma; }
  double truthMultipath() const { return s.sensor_mismatch && s.truth_gnss_multipath >= 0.0 ? s.truth_gnss_multipath : s.gnss_multipath; }

  double multipathSigma(const Satellite& sat, double zenith = -1.0) const {
    return (zenith >= 0.0 ? zenith : s.gnss_multipath) / std::sin(elevation(sat));
  }

  // Multipath on a satellite's range: first-order Gauss-Markov, gnss_multipath_tau, with a
  // 1-sigma that grows at low elevation. `gap`: seconds since the previous epoch.
  double multipathError(const Satellite& sat, double gap, Rng& stream, double zenith) {
    if (zenith <= 0.0) return 0.0;
    double& m = multipath[static_cast<std::size_t>(sat.prn)];
    const double sigma = multipathSigma(sat, zenith);
    const double phi = std::exp(-gap / s.gnss_multipath_tau);
    m = std::isnan(m) ? stream.normal(sigma) : phi * m + stream.normal(sigma * std::sqrt(1.0 - phi * phi));
    return m;
  }

  struct SatObs {
    Satellite sat;
    bool blocked = false;
    bool nlos = false;
    bool reacquiring = false;
    bool used = true;
    double ray_dist = std::numeric_limits<double>::quiet_NaN();
    double excess = 0.0;
  };

  // Shared physical visibility (terrain, buildings, boxes), reacquisition and NLOS delay model.
  // The default is a random excess distance. Optional geometry requires two clear legs.
  std::vector<SatObs> observeSky(const Vec3& rx_pos, double t) {
    const std::vector<Satellite> raw = s.gnss_orbits ? skyAt(sat_orbits, t) : sats;
    std::vector<SatObs> out;
    out.reserve(raw.size());
    for (const Satellite& sat : raw) {
      SatObs o;
      o.sat = sat;
      const Vec3 los = sat.los.cast<double>();
      double dist = std::numeric_limits<double>::quiet_NaN();
      const bool clear_env = gnssLineOfSight(terrain, rx_pos, los, 2000.0, &dist);
      bool blocked = !clear_env;
      if (!s.boxes.empty()) {
        const Hit hit = traceBoxes(s.boxes, rx_pos, los, 2000.0, 0.0);
        if (hit.object > 0 && (!std::isfinite(dist) || hit.distance < dist)) {
          dist = hit.distance;
          blocked = true;
        }
      }
      o.blocked = blocked;
      o.ray_dist = dist;
      const auto prn = static_cast<std::size_t>(sat.prn);
      if (blocked) {
        sat_los_since[prn] = -1.0;
        if (s.gnss_specular && s.buildings) {
          const auto clear = [&](const Vec3& p, const Vec3& dir, double length) {
            return length > 0 && traceScene(terrain, s.boxes, p, dir, length).object < 0;
          };
          const double excess = specularReflectionDelay(*s.buildings, rx_pos, los, 300.0, clear);
          o.nlos = std::isfinite(excess);
          if (o.nlos) o.excess = excess;
        } else if (s.gnss_reflection_prob > 0.0 && sat_rng[prn].uniform() < s.gnss_reflection_prob) {
          o.nlos = true;
          o.excess = s.gnss_reflection_bias > 0.0
                         ? -s.gnss_reflection_bias * std::log(std::max(1e-12, 1.0 - sat_rng[prn].uniform()))
                         : 0.0;
        }
        o.used = o.nlos;
      } else {
        if (sat_los_since[prn] < 0.0) sat_los_since[prn] = t;
        o.reacquiring = s.gnss_reacquire > 0.0 && (t - sat_los_since[prn] < s.gnss_reacquire);
        o.used = !o.reacquiring;
      }
      out.push_back(o);
    }
    if (inAny(s.gnss_canyons, t)) {
      std::vector<std::size_t> order;
      for (std::size_t i = 0; i < out.size(); ++i)
        if (out[i].used) order.push_back(i);
      if (static_cast<int>(order.size()) > s.gnss_canyon_keep) {
        std::stable_sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) { return out[a].sat.los.z() < out[b].sat.los.z(); });
        for (std::size_t i = static_cast<std::size_t>(s.gnss_canyon_keep); i < order.size(); ++i) out[order[i]].used = false;
      }
    }
    if (gnss_log != nullptr) {
      for (const SatObs& o : out) {
        const double el_deg = elevation(o.sat) * 180.0 / kPi;
        double az_deg = std::atan2(o.sat.los.y(), o.sat.los.x()) * 180.0 / kPi;
        if (az_deg < 0.0) az_deg += 360.0;
        *gnss_log << t << ',' << o.sat.prn << ',' << el_deg << ',' << az_deg << ','
                  << o.blocked << ',' << !o.blocked << ',' << o.nlos << ',' << o.reacquiring << ','
                  << o.used << ',' << o.ray_dist << ',' << o.excess << '\n';
      }
    }
    return out;
  }

  // gnss_jamming: what the receiver hears now, and which satellites it can still follow.
  void listen(double t) {
    constexpr double kNoticed = 3.0, kOver = 1.5, kMeter = 0.5;  // dB; the last is the error of one reading
    const double phi = std::exp(-vehicle.truth().v.norm() / spec.gps_rate / kJamFadeLength);
    jam_fade = phi * jam_fade + jam_rng.normal(kJamFade * std::sqrt(1.0 - phi * phi));
    jamming = std::pow(10.0, jam_fade / 10.0) * jammingAt(vehicle.truth().p, s.gps_jammers, t, terrain);
    for (const Satellite& sat : s.gnss_orbits ? skyAt(sat_orbits, t) : sats) {
      bool& held = sat_held[static_cast<std::size_t>(sat.prn)];
      held = jammedCn0(sat, jamming) >= (held ? kHoldCn0 : kAcquireCn0);
    }
    const std::vector<Satellite> sky = skyNow(t);
    sats_held = static_cast<int>(std::count_if(sky.begin(), sky.end(), [&](const Satellite& sat) { return holds(sat); }));
    constexpr double kNew = 0.2;
    jamming_db += kNew * (10.0 * std::log10(1.0 + jamming) + jam_rng.normal(kMeter) - jamming_db);
    jam_place += kNew * (nav->state().p - jam_place);
    if (jamming_noticed ? jamming_db < kOver : jamming_db > kNoticed) {
      jamming_noticed = !jamming_noticed;
      events.push_back({t, jamming_noticed ? "gps_jamming" : "gps_jamming_over",
                        jamming_noticed ? "noise " + fmt(jamming_db) + " dB over the usual, " + std::to_string(sats_held) + " satellites" : ""});
    }
    if (!s.gps_jammers_known) findJammer(t, kMeter * std::sqrt(kNew / (2.0 - kNew)));
  }
  // Notes how loud the jamming is every so often, and works out from all that it and the others noted where the jammer stands.
  void findJammer(double t, double meter) {
    constexpr double kFaint = 2.0, kMoved = 30.0;        // dB, m
    constexpr double kLookEvery = 5.0, kThenEvery = 20.0;  // s, until it is found and after
    if (jamming_db > kFaint && mission.airborne() && (!jam_last || (jam_place.head<2>() - *jam_last).norm() > kJamSpacing)) {
      const double usual = std::pow(10.0, -jamming_db / 10.0);  // the receiver's own noise, as a share of all that it hears
      JamReading r;
      r.at = jam_place;
      r.place_sigma = Mission::horizontalSigma(nav->cov().block<3, 3>(0, 0));
      r.level = jamming_db + 10.0 * std::log10(1.0 - usual);
      r.sigma = std::hypot(kJamFade, meter / (1.0 - usual));
      jam_last = jam_place.head<2>();
      jam_finder.hear(r);
      jam_readings.push_back(r);
    }
    if (t - jam_looked < (jam_told ? kThenEvery : kLookEvery)) return;
    jam_looked = t;
    jam_finder.look(t, *surveyed);
    const auto& found = jam_finder.found();
    if (!found && jam_told) {
      jam_told.reset();
      mission.setFoundJammers({});
      events.push_back({t, "jammer_lost", "what is heard no longer fits one place"});
    } else if (found && (!jam_told || (found->at - jam_told->center).norm() + std::abs(found->radius + found->sigma - jam_told->radius) > kMoved)) {
      if (!jam_told) events.push_back({t, "jammer_found", fmt(found->at.x()) + " m north; " + fmt(found->at.y()) + " m east; to within " + fmt(found->sigma) + " m; its circle " + fmt(found->radius) + " m"});
      jam_told.emplace();
      jam_told->center = found->at;
      jam_told->radius = found->radius + found->sigma;
      mission.setFoundJammers({*jam_told});
    }
  }
  bool holds(const Satellite& sat) const { return sat_held[static_cast<std::size_t>(sat.prn)]; }
  // What the jamming adds to the variance of a satellite's range or rate. The receiver knows it: it measures each C/N0.
  double jammedVar(const Satellite& sat, double (*noise)(double)) const {
    return jamming > 0.0 ? sq(noise(jammedCn0(sat, jamming))) - sq(noise(openSkyCn0(sat))) : 0.0;
  }
  double jammedError(const Satellite& sat, double (*noise)(double)) {
    return jamming > 0.0 ? jam_rng.normal(std::sqrt(jammedVar(sat, noise))) : 0.0;
  }

  double satFault(const Satellite& sat, double t) const {
    const double fault_start = windowStart(s.sat_faults, t);
    return sat.prn == s.sat_fault_prn && fault_start >= 0.0 ? s.sat_fault_bias + s.sat_fault_rate * (t - fault_start) : 0.0;
  }

  // One receiver epoch: pseudoranges to every satellite in view from the apparent position, a
  // clock that drifts, the scheduled satellite fault, then least squares with RAIM.
  GnssSolution gnssEpoch(const Vec3& apparent, double t) {
    const double gap = last_gnss_t < 0.0 ? 1.0 / spec.gps_rate : t - last_gnss_t;
    last_gnss_t = t;
    const double range_sigma_true = truthRangeSigma();
    const double mp_true = truthMultipath();
    std::vector<Satellite> sky;
    std::vector<double> rho;
    const double clock = 40.0 + 0.3 * t;
    double var = sq(s.gnss_range_sigma);
    if (s.gnss_scene_visibility) {
      const std::vector<SatObs> obs = observeSky(vehicle.truth().p, t);
      for (const SatObs& o : obs) {
        if (!o.used || !holds(o.sat)) continue;
        Rng& stream = sat_rng[static_cast<std::size_t>(o.sat.prn)];
        double r = -o.sat.los.dot(apparent) + clock + stream.normal(range_sigma_true) + o.excess + satFault(o.sat, t) + jammedError(o.sat, rangeNoise);
        if (mp_true > 0.0) r += multipathError(o.sat, gap, stream, mp_true);
        sky.push_back(o.sat);
        rho.push_back(r);
      }
      if (s.gnss_multipath > 0.0 && !sky.empty()) {
        for (const Satellite& sat : sky) var += sq(multipathSigma(sat)) / static_cast<double>(sky.size());
      }
    } else {
      sky = skyNow(t);
      sky.erase(std::remove_if(sky.begin(), sky.end(), [&](const Satellite& sat) { return !holds(sat); }), sky.end());
      for (const Satellite& sat : sky) {
        double r = -sat.los.dot(apparent) + clock + gnss_rng.normal(range_sigma_true);
        r += satFault(sat, t) + jammedError(sat, rangeNoise);
        if (mp_true > 0.0) r += multipathError(sat, gap, gnss_rng, mp_true);
        if (s.gnss_multipath > 0.0) var += sq(multipathSigma(sat)) / static_cast<double>(sky.size());  // one weight for all: the mean variance
        rho.push_back(r);
      }
    }
    jammed_rate_var = 0.0;
    for (const Satellite& sat : sky) {
      var += jammedVar(sat, rangeNoise) / static_cast<double>(sky.size());
      jammed_rate_var += jammedVar(sat, rateNoise) / static_cast<double>(sky.size());
    }
    const GnssSolution sol = solveGnss(sky, rho, s.gnss_multipath > 0.0 || jamming > 0.0 ? std::sqrt(var) : s.gnss_range_sigma, s.raim, raim_excluded);
    raimEvents(sol.ok, sol.excluded_prn, sol.held_out_nis, t,
               sol.used < 4 ? std::to_string(sol.used) + " satellites in view; GPS not used" : "fault not attributable; GPS not used");
    return sol;
  }

  // Tight GNSS: the same ranges, and range rates, straight into the navigation filter, whose
  // RAIM tests them against its prediction.
  void tightEpoch(const Vec3& apparent, double t) {
    const double gap = last_gnss_t < 0.0 ? 1.0 / spec.gps_rate : t - last_gnss_t;
    last_gnss_t = t;
    rx_clock.x() += rx_clock.y() * gap + gnss_rng.normal(kClockBiasRw * std::sqrt(gap));
    rx_clock.y() += gnss_rng.normal(kClockDriftRw * std::sqrt(gap));
    const double range_sigma_true = truthRangeSigma();
    const double rate_sigma_true = truthRateSigma();
    const double mp_true = truthMultipath();
    GnssEpoch e;
    const Vec3 v = vehicle.truth().v;
    // Multipath is not a filter state: fused as white noise, its correlated error would be
    // averaged as if independent every epoch. Widening its variance by the AR(1) sum of
    // correlations, (1 + phi) / (1 - phi), keeps what the filter learns over a correlation time honest.
    const double phi = std::exp(-1.0 / (spec.gps_rate * s.gnss_multipath_tau));
    const double widen = std::sqrt((1.0 + phi) / (1.0 - phi));
    const auto push = [&](const Satellite& sat, Rng& stream, double excess) {
      if (e.count == GnssEpoch::kMaxSats) return;
      const auto i = static_cast<std::size_t>(e.count++);
      e.prn[i] = sat.prn;
      e.los[i] = sat.los;
      e.range[i] = -sat.los.dot(apparent) + rx_clock.x() + stream.normal(range_sigma_true) + excess + satFault(sat, t) +
                   multipathError(sat, gap, stream, mp_true) + jammedError(sat, rangeNoise);
      e.range_sigma[i] = std::hypot(s.gnss_range_sigma, s.gnss_multipath > 0.0 ? widen * multipathSigma(sat) : 0.0);
      e.rate[i] = -sat.los.dot(v) + rx_clock.y() + stream.normal(rate_sigma_true) + jammedError(sat, rateNoise);
      e.rate_sigma[i] = s.gnss_rate_sigma;
      if (jamming > 0.0) {
        e.range_sigma[i] = std::sqrt(sq(e.range_sigma[i]) + jammedVar(sat, rangeNoise));
        e.rate_sigma[i] = std::sqrt(sq(e.rate_sigma[i]) + jammedVar(sat, rateNoise));
      }
    };
    if (s.gnss_scene_visibility) {
      for (const SatObs& o : observeSky(vehicle.truth().p, t)) {
        if (o.used && holds(o.sat)) push(o.sat, sat_rng[static_cast<std::size_t>(o.sat.prn)], o.excess);
      }
    } else {
      for (const Satellite& sat : skyNow(t)) {
        if (holds(sat)) push(sat, gnss_rng, 0.0);
      }
    }
    const auto apply = [&](NavChannel& channel) {
      const Vec3 before = channel.nav->state().p;
      const GnssCheck result = channel.nav->updateGnss(e, s.raim ? raim_excluded : -1, s.raim);
      if (result.ok && result.used > 0) channel.acceptedGps(t, before);
      return result;
    };
    for (NavChannel& spare : spares) apply(spare);
    const GnssCheck c = apply(*this);
    raimEvents(c.ok && c.used > 0, c.excluded_prn, c.held_out_nis, t, "fault not attributable; GNSS not used");
  }

  void raimEvents(bool ok, int excluded_prn, double held_out_nis, double t, const std::string& alarm) {
    // An excluded satellite stays out until it has agreed with the others (3 sigma) for 10 s;
    // a snapshot test alone flips a slowly drifting satellite in and out near its threshold.
    if (ok && excluded_prn >= 0 && excluded_prn == raim_excluded) {
      raim_clean = held_out_nis < 9.0 ? raim_clean + 1 : 0;
      if (raim_clean >= kRaimReadmitEpochs) {
        events.push_back({t, "raim_restored", "PRN " + std::to_string(raim_excluded) + " agrees with the others again"});
        raim_excluded = -1;
      }
    } else if (ok && excluded_prn >= 0) {
      events.push_back({t, "raim_excluded", "PRN " + std::to_string(excluded_prn)});
      raim_excluded = excluded_prn;
      raim_clean = 0;
    }
    if (!ok != raim_refusing) {
      raim_refusing = !ok;
      events.push_back({t, raim_refusing ? "raim_alarm" : "raim_clear", raim_refusing ? alarm : ""});
    }
  }

  // The C2 antennas: one on a 2 m mast at the home pad, unless the scenario places its own.
  std::vector<Vec3> groundAntennas() const {
    if (!s.antennas.empty()) return s.antennas;
    return {Vec3(s.home[0], s.home[1], -terrain.height(s.home[0], s.home[1]) - 2.0)};
  }

  // Mean SNR of the C2 link through the ground antenna that hears best, up to the vehicle or down from it.
  double groundSnrDb(bool down, double t) const {
    const Terrain* hills = s.radio_terrain ? &terrain : nullptr;
    const Vec3& p = vehicle.truth().p;
    double best = -std::numeric_limits<double>::infinity();
    for (const Vec3& antenna : groundAntennas()) {
      best = std::max(best, linkSnrDb(s.link, down ? p : antenna, down ? antenna : p, hills, s.comm_jammers, t, kGroundGainDb));
    }
    return best;
  }

  bool usingGps(double t) const {
    return gps_trusted && gps_health.healthy() && last_gps >= 0.0 && t - last_gps < static_cast<double>(gps_every) * dt - 1e-8;
  }

  bool gpsJammed(double t) const {
    return inAny(s.gps_outages, t) || (s.timing_model && inAny(s.correlated_outages, t)) ||
           (s.gnss_jamming ? sats_held < (s.gnss_tight ? 1 : 4) : coveredByAny(vehicle.truth().p.head<2>(), s.gps_jammers, t));
  }
  double deviceTime(double t) const { return t + s.device_clock_bias + s.device_clock_drift * t; }

  // Calls f(channel, its event log) for the channel flown on, then for each spare, which has no log.
  template <class F>
  void eachChannel(F f) {
    f(static_cast<NavChannel&>(*this), &events);
    for (NavChannel& c : spares) f(c, static_cast<std::vector<Event>*>(nullptr));
  }

  // A channel's IMU sample for this step, with the scenario's faults; `own` is the vehicle's own IMU's.
  void senseImu(NavChannel& c, const ImuSample& own, double t) {
    c.imu = c.unit == 0 ? own : measureImu(truth_spec, c.turn_on, vehicle.idealImu(), c.ba, c.bg, dt, c.noise);
    if (c.imu_errors) c.imu = c.imu_errors->apply(c.imu, vehicle.rotorThrust(), dt);
    if (c.unit < s.faulty_channels) {
      c.faults.apply(s.sensor_faults, SensorFault::Sensor::Accel, t, c.imu.accel);
      c.faults.apply(s.sensor_faults, SensorFault::Sensor::Gyro, t, c.imu.gyro);
    }
    if (c.unit < s.faulty_channels && inAny(s.gyro_offsets, t)) c.imu.gyro(s.gyro_stuck_axis) += s.gyro_offset;
    if (c.unit < s.faulty_channels && inAny(s.gyro_stuck, t)) {
      if (!c.gyro_holding) c.gyro_hold = c.imu.gyro;
      c.gyro_holding = true;
      c.imu.gyro(s.gyro_stuck_axis) = c.gyro_hold(s.gyro_stuck_axis);
    } else {
      c.gyro_holding = false;
    }
  }

  // A frozen rate turns the attitude, and with it bends every velocity, tilt and position found through that
  // attitude. So go back to before it froze, stop believing the axis, and take the same IMU samples again.
  void flyAgainWithout(int axis, NavChannel& c, NavChannel::Past past) {
    c.nav = std::move(past.nav);
    c.reference = std::move(past.reference);
    // The sensors are judged as they were then too: what was refused since was the gyro's fault.
    c.gps_health = past.gps_health;
    c.last_gps = past.last_gps;
    c.gps_step = 0.0;
    c.recovery_offset.setZero();
    c.gps_vel_health = past.gps_vel_health;
    c.baro_health = past.baro_health;
    c.mag_health = past.mag_health;
    for (NavFilter* filter : {c.nav.get(), c.reference.get()}) {
      if (!filter) continue;
      filter->degradeGyroAxis(axis, kFailedGyroSigma);
      for (ImuSample sample : past.imu) {
        sample.gyro(axis) = 0.0;
        filter->predict(sample.accel, sample.gyro, dt);
      }
    }
  }

  // The filters trust the IMU as far as its data sheet goes. If they are not told that it has become far noisier, they
  // stay sure of a solution that wanders, and take a healthy GPS for a spoofed one.
  void checkScatter(NavChannel& c, double t) {
    // Touching the ground is no noise. The simple vehicle models jerk as no real vehicle does.
    if (vehicle.rotorcraft() == nullptr || !mission.airborne() || height_agl < 2.0 || vehicle.onGround()) return;
    const FilterParams least;  // a scenario may have an IMU without noise, and vibration is not news
    c.accel_scatter.update(c.imu.accel, kNoisyImu * std::max({params.accel_noise, least.accel_noise, spec.vib_accel}));
    c.gyro_scatter.update(c.imu.gyro, kNoisyImu * std::max({params.gyro_noise, least.gyro_noise, spec.vib_gyro}));
    const bool noisy = c.accel_scatter.noisy() || c.gyro_scatter.noisy();
    if (noisy != c.imu_noisy) {
      events.push_back({t, noisy ? "imu_noisy" : "imu_quiet", (spares.empty() ? "" : "IMU " + std::to_string(c.unit + 1) + ": ") +
                                                                  (c.gyro_scatter.noisy() ? "gyro" : noisy ? "accelerometer" : "back to the noise it should have")});
    }
    if (noisy || c.imu_noisy) {
      for (NavFilter* filter : {c.nav.get(), c.reference.get()}) {
        if (filter != nullptr) filter->setImuScatter(noisy ? c.accel_scatter.sigma().maxCoeff() : 0.0, noisy ? c.gyro_scatter.sigma() : Vec3::Zero());
      }
    }
    c.imu_noisy = noisy;
  }

  void checkImu(NavChannel& c, double t) {
    checkScatter(c, t);
    const bool stuck = c.imu_ok && (c.gyro_stuck.update(c.imu.gyro) || c.accel_stuck.update(c.imu.accel));
    if (!c.imu_ok || !c.gyro_stuck.repeating()) {
      c.past.reset();
    } else if (!stuck) {
      if (!c.past) c.past = NavChannel::Past{c.nav, c.reference, c.gps_health, c.gps_vel_health, c.baro_health, c.mag_health, {}, c.last_gps};
      c.past->imu.push_back(c.imu);
    }
    if (stuck) {
      c.imu_ok = false;
      c.failed_gyro_axis = c.gyro_stuck.stuckAxis();
      events.push_back({t, "imu_fault", (spares.empty() ? "" : "IMU " + std::to_string(c.unit + 1) + " ") +
                                            (c.failed_gyro_axis >= 0 ? "gyro axis " + std::to_string(c.failed_gyro_axis) + " stuck for 0.5 s"
                                                                     : std::string("accelerometer axis stuck for 0.5 s"))});
      if (c.failed_gyro_axis >= 0 && c.past) {  // it repeated for 0.5 s, so there is a past
        flyAgainWithout(c.failed_gyro_axis, c, std::move(*c.past));
        c.past.reset();
      } else {
        for (NavFilter* filter : {c.nav.get(), c.reference.get()}) {
          if (filter != nullptr) filter->degradeImu(kDoubtedAccelSigma, spec.gyro_noise);
        }
        // Give every aiding sensor a fresh hearing: their recent rejections were the IMU's fault, not theirs.
        c.gps_health.clear();
        c.gps_vel_health.clear();
        c.baro_health.clear();
        c.mag_health.clear();
      }
    }
    if (c.failed_gyro_axis >= 0) c.imu.gyro(c.failed_gyro_axis) = 0.0;  // unknown rate: assume none, noise covers it
  }

  // The IMU of the channel flown on is wrong in a way no single axis explains: lean on the other sensors and land.
  void distrustImu(NavChannel& c, double t, const std::string& why) {
    c.imu_ok = false;
    c.vo_misfit = 3.0;
    events.push_back({t, "imu_fault", (spares.empty() ? "" : "IMU " + std::to_string(c.unit + 1) + ": ") + why});
    for (NavFilter* filter : {c.nav.get(), c.reference.get()}) {
      if (filter != nullptr) filter->degradeImu(kDoubtedAccelSigma, kDoubtedGyroSigma);
    }
    c.gps_health.clear();
    c.gps_vel_health.clear();
    c.baro_health.clear();
    c.mag_health.clear();
  }

  int refusing() const { return !gps_health.healthy() + !mag_health.healthy() + !baro_health.healthy(); }
  // The camera has contradicted the IMU, and now something else does too: two against one.
  bool imuAlone() const { return refusing() > refused_before || (gps_heard >= 15 && gps_misfit > kGpsMisfit); }
  // From here on GPS is judged without the camera, which may have bent the motion estimate already.
  void hearGpsAlone() {
    refused_before = refusing();
    gps_misfit = 0.0;
    gps_heard = 0;
    eachChannel([](NavChannel& c, std::vector<Event>*) { c.nav->doubtMotion(3.0, 1.0); });
  }
  // GPS and the compass can both be wrong at once, each for a reason of its own. The camera then still fits the
  // IMU; with a gyro that drifts it does not.
  bool imuWithoutBacking() const { return imu_ok && vo_misfit > kCameraUneasy; }
  void blameImu(double t) {
    camera_state = CameraState::Trusted;
    camera_for_good = false;
    camera_since = t;
    distrustImu(*this, t, "it disagrees with the camera and with another sensor");
  }

  // The camera is broken, and the GPS-free reference has followed it. So the reference starts again, and if GPS was
  // dropped because it parted from it, that was no reason. Nobody can check that GPS any more, and it says so.
  void withoutCameraWitness(double t) {
    restart_reference = t + kArbiterSettle;
    if (gps_trusted) return;
    gps_trusted = true;
    gps_checked = gps_vouched = false;
    events.push_back({t, "gps_trusted_again", "the camera that contradicted it is broken; nothing is left to check it by"});
    eachChannel([](NavChannel& c, std::vector<Event>*) {
      c.nav->doubtMotion(300.0, 5.0);
      c.gps_health.clear();
      c.gps_vel_health.clear();
    });
  }

  // After each camera velocity: whether it still fits the IMU, and if not, which of the two is wrong. The other
  // channels' IMUs settle it at once; with one IMU, how well GPS fits without the camera does.
  void judgeCamera(double t) {
    const auto to = [&](CameraState state, const char* event, const std::string& detail) {
      camera_state = state;
      camera_since = t;
      events.push_back({t, event, detail});
    };
    if (camera_stuck.repeating() && !camera_for_good) {
      if (camera_stuck.stuckAxis() < 0) return;
      camera_for_good = true;
      to(CameraState::Isolated, "vo_isolated", "the same velocity over and over");
      hearGpsAlone();
      withoutCameraWitness(t);
      return;
    }
    const auto agrees = [](const NavChannel& c) { return c.usable() && c.vo_misfit < 0.6 * kCameraMisfit; };
    if (camera_state == CameraState::Trusted) {
      if (std::any_of(spares.begin(), spares.end(), agrees) || (!spares.empty() && agrees(*this))) {
        eachChannel([&](NavChannel& c, std::vector<Event>*) {
          if (c.usable() && c.vo_misfit > kCameraMisfit) distrustImu(c, t, "it disagrees with the camera, and the other IMUs do not");
        });
      } else if (imu_ok && vo_misfit > kCameraMisfit) {
        to(CameraState::Doubted, "camera_doubted", "it disagrees with the IMU, NIS " + fmt(vo_misfit));
        hearGpsAlone();
      } else if (imuWithoutBacking() && !gps_health.healthy() && !mag_health.healthy()) {
        distrustImu(*this, t, "it disagrees with GPS and with the compass");
      } else if (!imu_ok && (!gps_health.healthy() || !baro_health.healthy())) {
        // A drifting camera got the IMU blamed, and now takes the solution away from GPS or the barometer.
        camera_for_good = true;
        to(CameraState::Isolated, "vo_isolated", std::string(gps_health.healthy() ? "the barometer" : "GPS") + " disagrees with it, and the IMU was not the only one at fault");
        hearGpsAlone();
        gps_health.clear();
        baro_health.clear();
      }
    } else if (camera_state == CameraState::Doubted) {
      if (imuAlone()) {
        blameImu(t);
      } else if (gps_heard >= kCameraFixes) {
        to(CameraState::Isolated, "vo_isolated", "without it GPS fits the IMU");
        restart_reference = t + kArbiterSettle;  // it has followed the camera until now
      } else if (gps_heard == 0 && t - camera_jump < kCameraJumpAgo) {
        // No GPS to ask. But an IMU that is wrong pulls away gradually, and no vehicle changes speed in one frame.
        camera_for_good = true;
        to(CameraState::Isolated, "vo_isolated", "its velocity jumped as no vehicle's can");
        withoutCameraWitness(t);
      } else if (gps_heard == 0 && passing < 3 && t - camera_since > 2.0 * kCameraSmoothing && vo_misfit < 0.6 * kCameraMisfit) {
        ++passing;
        to(CameraState::Trusted, "camera_trusted", "it fits the IMU again");
      } else if (t - camera_since > 2.0 * kCameraFixes / spec.gps_rate) {
        to(CameraState::Trusted, "camera_trusted", "there is no GPS to judge it by");
        distrustImu(*this, t, "it disagrees with the camera, and there is no GPS to say which is wrong");
      }
    } else if (imu_ok && imuAlone()) {
      blameImu(t);
    } else if (!camera_for_good && t - camera_since > kCameraPenalty && vo_misfit < 0.6 * kCameraMisfit) {
      to(CameraState::Trusted, "vo_readmitted", "NIS " + fmt(vo_misfit));
    }
  }

  // GPS and the GPS-free reference have parted. A spoofed GPS is dropped; a reference led astray by the camera or
  // the compass is set right by GPS instead.
  void judgeGps(double t) {
    if (imuWithoutBacking() && !mag_health.healthy()) {  // the compass contradicts the gyro that the reference turns by
      spoof_suspected = -1.0;
      distrustImu(*this, t, "it disagrees with the compass and with GPS");
      restart_reference = t + kArbiterSettle;
      return;
    }
    const bool waited = t - spoof_suspected > kArbiterPatience;
    const GpsArbiter::Cause cause = t - aids.vo > 1.0 ? GpsArbiter::Cause::Gps : arbiter.judge(fix_sigma, waited);
    if (cause == GpsArbiter::Cause::Unclear && !waited) return;
    spoof_suspected = -1.0;
    if (cause == GpsArbiter::Cause::Camera || cause == GpsArbiter::Cause::Heading) {
      const bool camera_wrong = cause == GpsArbiter::Cause::Camera;
      if (camera_wrong) {
        camera_state = CameraState::Isolated;
        camera_for_good = true;
        hearGpsAlone();
        events.push_back({t, "vo_isolated", "its bias or scale explains how GPS and the camera part"});
      } else {
        events.push_back({t, "compass_isolated", "a wrong heading explains how GPS and the reference part"});
      }
      eachChannel([&](NavChannel& c, std::vector<Event>*) {
        if (!camera_wrong) {
          c.compass_trusted = false;
          c.nav->doubtHeading(0.5);
        }
        c.nav->doubtMotion(10.0, 2.0);
        c.gps_health.clear();
        c.gps_vel_health.clear();
      });
      restart_reference = t + kArbiterSettle;
      return;
    }
    gps_trusted = false;
    events.push_back({t, "gps_spoof_detected", "CUSUM " + fmt(spoof.statistic()) + "; switching to the GPS-free solution"});
    eachChannel([](NavChannel& c, std::vector<Event>*) { c.nav->reset(c.reference->state(), c.reference->cov()); });
  }

  bool compassUsed(const NavChannel& c, double t) const {
    return c.compass_trusted && c.mag_health.healthy() && !inAny(s.mag_outages, t);
  }

  // With GPS the filter is sure of itself, whoever sends the signal. Says so when the spoofing test could not see a
  // false GPS before that is further off than the navigation error that sends the vehicle home (3 sigma of
  // nav_sigma_max), as after a while without the camera, or when there is no test at all. Only reported: an honest
  // GPS is still the best there is.
  void checkGps(double t) {
    const double unseen = spoofTestRuns() ? spoof.blindSpot(fix_sigma, reference->cov().topLeftCorner<2, 2>())
                                          : std::numeric_limits<double>::infinity();
    const double limit = 3.0 * s.nav_sigma_max;
    if (spoof_suspected >= 0.0) {
      if (gps_checked) events.push_back({t, "gps_unchecked", "GPS and the GPS-free solution have parted, and it is not clear yet which is wrong"});
      gps_checked = false;
      return;
    }
    if (gps_checked ? unseen <= limit : unseen >= 0.8 * limit || !gps_vouched) return;
    gps_checked = !gps_checked;
    events.push_back({t, gps_checked ? "gps_checked" : "gps_unchecked",
                      std::isfinite(unseen) ? "spoofing could move the position " + fmt(unseen) + " m unnoticed" : "the spoofing test is not running"});
  }
  // It needs position fixes, which tightly coupled GNSS does not make, and a reference that knows its heading.
  bool spoofTestRuns() const { return reference && !s.gnss_tight && heading_known && !heading_doubted; }

  // The backup heading at work, after each GPS velocity. `fix` is the position that came with it.
  void useBackupYaw(NavChannel& c, const Measurement& fix, double t, std::vector<Event>* log) {
    if (!c.backup) return;
    const YawEstimator::Solution b = c.backup->solution();
    // A broken IMU misleads the backup as well.
    const bool converged = c.imu_ok && b.sigma < YawEstimator::kFound, compass = compassUsed(c, t);
    // A heading that differs from the backup's does not say which of the two is wrong: a drifting gyro
    // misleads the backup too. How well each explains the GPS velocity does. A false GPS upsets the
    // filter but not the compass, so it is the compass that has to disagree, as long as there is one.
    const double off = nav::headingBetween(c.nav->state().q, b.x.q) + (compass ? c.compass_off : 0.0);
    const double sigma = compass ? 0.5 * spec.mag_sigma : nav::headingSigma(c.nav->state(), c.nav->cov());
    c.heading_doubted = c.compass_trusted && converged && std::abs(off) > 3.0 * std::hypot(b.sigma, sigma);
    const bool wrong = c.heading_doubted && c.evidence > kBackupEvidence;
    if (wrong || (!c.heading_known && c.imu_ok)) {
      // The whole solution, not just its heading: the wrong one has bent the velocity, position and
      // biases as well. The GPS-free twin starts again with it, or its drift would be blamed on GPS.
      c.nav->reset(b.x, b.P);
      c.nav->update(fix);  // the backup never sees a position: after a GPS outage its own is far off
      if (c.reference) c.reference->reset(c.nav->state(), c.nav->cov());
      if (log != nullptr) spoof = SpoofMonitor();
      c.gps_health.clear();
      c.gps_vel_health.clear();
      c.baro_health.clear();
      if (!wrong) c.mag_health.clear();  // a late compass was refused for contradicting a guess
      c.evidence = 0.0;
      // One handover a flight: under a false GPS more of them would keep restarting the twin that finds it out.
      c.heading_known = c.heading_known || converged;
      c.compass_trusted = !wrong && (compass || !c.heading_known);
    } else if (converged && !compass) {
      // Both come from the same IMU and GPS, so the backup's heading replaces a worse one and never
      // adds to it: noise that brings the filter's variance down to the backup's, not below.
      const auto aid = [&](NavFilter& f) {
        const double own = sq(nav::headingSigma(f.state(), f.cov())), theirs = sq(b.sigma);
        if (own <= theirs) return;
        const double noise = std::sqrt(own * theirs / (own - theirs));
        const Mat3 R = b.x.q.toRotationMatrix();
        f.update(vehicle.tailsitter() ? mag3Measurement(R.transpose() * magneticFieldNed(), noise * magneticFieldNed().x())
                                      : magMeasurement(yawOf(R), noise));
      };
      aid(*c.nav);
      if (c.reference) aid(*c.reference);
    }
    const bool on = (c.on_backup || converged) && !compassUsed(c, t);
    if (log != nullptr && (wrong || (on && !c.on_backup))) {
      log->push_back({t, "yaw_backup", (!wrong ? "no usable compass" : (compass ? "compass" : "heading") + (" off by " + fmt(off * 180.0 / kPi)) + " deg") +
                                           "; heading from GPS velocity, 1-sigma " + fmt(b.sigma * 180.0 / kPi) + " deg"});
    }
    c.on_backup = on;
  }

  // Changes over to the best spare when the channel flown on has lost its IMU, or keeps refusing
  // measurements the spare accepts. A fault in what they share (GPS spoofing, a magnetic field)
  // makes them all refuse alike, and changes nothing.
  void chooseChannel(double t) {
    const auto rank = [](const NavChannel& c) { return std::make_tuple(!c.usable(), c.imu_noisy, c.rejects()); };
    const auto best = std::min_element(spares.begin(), spares.end(), [&](const auto& a, const auto& b) { return rank(a) < rank(b); });
    if (best == spares.end() || !best->usable()) return;
    const bool quieter = imu_noisy && !best->imu_noisy;
    if (usable() && !quieter && rejects() - best->rejects() < kChannelMargin) return;
    events.push_back({t, "nav_channel_switch", std::to_string(unit + 1) + " to " + std::to_string(best->unit + 1) +
                                                   (quieter && usable() ? ": its IMU is noisy" : usable() ? ": it refused " + std::to_string(rejects()) + " recent measurements against " +
                                                                   std::to_string(best->rejects())
                                                             : ": its IMU failed")});
    std::swap(static_cast<NavChannel&>(*this), *best);
  }
};

// One turn of the mapping lidar: 60 columns of 13 beams unless the scenario has more, from 30 degrees below the level to 30 above,
// set off a little further each time so that the gaps fill in.
void AgentSim::State::turnLidar(double t) {
  const int rings = s.lidar_rings;
  // The map needs few; to lay turns over one another a pillar has to show more than two.
  const int columns = s.lidar_columns > 0 ? s.lidar_columns : turns ? 180 : 60;
  const double step = 60.0 / (rings - 1) * kPi / 180.0;
  constexpr double kGround = 3.0;  // m: lower than this over the ground is the ground
  const TruthState& truth = vehicle.truth();
  const NavState& x = nav->state();
  const double sweep_period = static_cast<double>(sweep_every) * dt;
  const double slack = 3.0 * Mission::horizontalSigma(nav->cov().block<3, 3>(0, 0)) + ObstacleMap::kCell;
  const double offset = std::fmod(0.618034 * static_cast<double>(sweeps++), 1.0);
  const int total = columns * rings;
  LidarTurn turn{rings, {}};
  std::vector<ObstacleMap::Beam> sweep;
  sweep.reserve(static_cast<std::size_t>(total));
  std::vector<LidarReturn> returns;
  int firing = 0;
  for (int i = 0; i < columns; ++i) {
    const double az = 2.0 * kPi * (i + offset) / columns;
    for (int j = 0; j < rings; ++j, ++firing) {
      const double u = (s.lidar_motion_comp && has_prev_sweep) ? static_cast<double>(firing) / static_cast<double>(total) : 1.0;
      const Vec3 p_fire = (1.0 - u) * prev_sweep_p + u * truth.p;
      const Quat q_fire = u < 1.0 ? prev_sweep_q.slerp(u, truth.q) : truth.q;
      const Vec3 ep_fire = (1.0 - u) * prev_sweep_ep + u * x.p;
      const Quat eq_fire = u < 1.0 ? prev_sweep_eq.slerp(u, x.q) : x.q;
      const double el = (j - 0.5 * (rings - 1)) * step;
      const Vec3 dir(std::cos(el) * std::cos(az), std::cos(el) * std::sin(az), -std::sin(el));
      const Hit hit = traceScene(terrain, s.boxes, p_fire, q_fire.toRotationMatrix() * (lidar_mount * dir), truth_spec.lidar_range);
      const bool lost = hit.object >= 0 && lostEcho(hit.distance);
      const bool echo = hit.object >= 0 && !lost;
      const double range = echo ? hit.distance + map_lidar_rng.normal(truth_spec.lidar_sigma) : std::numeric_limits<double>::quiet_NaN();
      const Vec3 end = ep_fire + (echo ? range : spec.lidar_range) * (eq_fire.toRotationMatrix() * dir);
      // The ground and the surveyed buildings are on the map already.
      const bool known = echo && (-end.z() < map.height(end.x(), end.y()) + kGround + 2.0 * map.unsure() ||
                                  (s.buildings && s.buildings_surveyed && s.buildings->touches(end, slack)));
      if (!lost) sweep.push_back({end, echo && !known});  // An attenuated ray cannot clear a mapped obstacle.
      if (tap.turn && echo) returns.push_back({range * dir, (u - 1.0) * sweep_period, j});
      if (turns) turn.echoes.emplace_back(x.q.toRotationMatrix().transpose() * (range * (eq_fire.toRotationMatrix() * dir) - (1.0 - u) * turn_path));  // NaN without an echo
      if (lidar_log != nullptr)
        *lidar_log << t << ',' << j << ',' << (u - 1.0) * sweep_period << ',' << range << ',' << echo << ','
                   << end.x() << ',' << end.y() << ',' << end.z() << ',' << (hit.object >= 0 ? hit.distance : -1.0) << ',' << lost << '\n';
    }
  }
  if (tap.turn) tap.turn(t, returns);
  if (turns) matchTurn(*turns, turn, sweep_period, t);
  prev_sweep_p = truth.p;
  prev_sweep_q = truth.q;
  prev_sweep_ep = x.p;
  prev_sweep_eq = x.q;
  turn_path.setZero();
  has_prev_sweep = true;
  if (obstacles) mapObstacles(*obstacles, sweep, t);
}

// Lays the turn over the last ones, and tells the filters how fast the drone must have flown for it to fit.
void AgentSim::State::matchTurn(LidarOdometry& matcher, const LidarTurn& turn, double period, double t) {
  const Mat3 was = has_prev_sweep ? prev_sweep_eq.toRotationMatrix() : nav->state().q.toRotationMatrix();
  const auto motion = matcher.add(turn, was.transpose() * nav->state().q.toRotationMatrix(), was.transpose() * turn_path);
  // Said once a second of turns agrees, so that a turn in a doorway makes no event.
  const bool plain = !motion || motion->unseen > 0;
  plain_turns = plain ? std::max(plain_turns, 0) + 1 : std::min(plain_turns, 0) - 1;
  if (plain != lidar_plain && std::abs(plain_turns) >= static_cast<int>(kSweepRate)) {
    lidar_plain = plain;
    events.push_back({t, plain ? "lidar_plain" : "lidar_clear",
                      !plain ? "" : motion ? "nothing here shows motion in " + std::to_string(motion->unseen) + " of 3 directions" : "too few echoes match"});
  }
  if (!motion || motion->unseen == 3) return;
  // Between two turns the IMU knows better than any average how the drone sped up and tilted. So the lidar only says how far
  // off the way was that the drone thinks it came, and that corrects the velocity half way, at the attitude it had there.
  const Mat3 to_half = half_turn_q.toRotationMatrix().transpose();
  const Vec3 v = to_half * (half_turn_v + (was * motion->path - turn_path) / period);
  const Mat3 cov = to_half * was * motion->cov * was.transpose() * to_half.transpose() / sq(period) +
                   crookedMountNoise(v, spec.lidar_mount_error * kPi / 180.0, 1.0 / period);
  const Measurement m = bodyVelocityMeasurement(v, cov, static_cast<int>(sweep_every - sweep_every / 2));
  eachChannel([&](NavChannel& c, std::vector<Event>* log) {
    fuse(*c.nav, m, c.lidar_health, "lidar", t, log);
    if (c.reference && c.lidar_health.healthy()) c.reference->update(m);
  });
}

void AgentSim::State::mapObstacles(ObstacleMap& found, const std::vector<ObstacleMap::Beam>& sweep, double t) {
  found.add(nav->state().p, sweep);
  if (!found.changed()) return;
  if (!believed) events.push_back({t, "obstacle_mapped", "the lidar sees something the survey lacks"});
  std::vector<Building> all = s.buildings && s.buildings_surveyed ? s.buildings->list() : std::vector<Building>{};
  const std::vector<Building> blocks = found.blocks();
  all.insert(all.end(), blocks.begin(), blocks.end());
  believed = std::make_shared<const Buildings>(std::move(all));
  Terrain known = map;
  known.setBuildings(believed);
  mission.setMap(std::make_shared<const Terrain>(std::move(known)));
  applyLimits();
}

bool AgentSim::State::step() {
  if (over) return false;
  if (k > steps) {
    over = true;
    return false;
  }
  {
    const double t = static_cast<double>(k) * dt;
    if (external && t - external_stamp > 0.5 + 1e-9) {
      outcome = "external_timeout";
      over = true;
      return false;
    }
    {
      int w = -1;
      for (std::size_t i = 0; i < s.wind_changes.size(); ++i) {
        if (s.wind_changes[i].t <= t) w = static_cast<int>(i);
      }
      if (w != wind_index && w >= 0) {
        const auto& c = s.wind_changes[static_cast<std::size_t>(w)];
        vehicle.setMeanWind(c.speed, c.from_deg);
        events.push_back({t, "wind_change", fmt(c.speed) + " m/s from " + fmt(c.from_deg) + " deg"});
      }
      wind_index = w;
    }
    for (std::size_t i = 0; i < s.motor_failures.size(); ++i) {
      const auto& [rotor, at] = s.motor_failures[i];
      if (rotor_failed[i] || t < at) continue;
      rotor_failed[i] = 1;
      vehicle.failRotor(rotor, s.motor_fail_efficiency, !fdi);
      if (!fdi) motor_ok = false;  // the ESCs report it
      events.push_back({t, "motor_failure", "rotor " + std::to_string(rotor) + " keeps " + fmt(100.0 * s.motor_fail_efficiency) + " % thrust" +
                                                (fdi ? "; not reported" : vehicle.rotorcraft()->yawLost() ? "; heading given up" : "")});
    }
    if (k % tick_every == 0) {
      row.gps = !gpsJammed(t);
      row.vo = camera_valid && !inAny(s.vo_outages, t) && !(s.timing_model && inAny(s.correlated_outages, t));
      if (s.link_budget) {
        row.link = !inAny(s.link_losses, t) && groundSnrDb(false, t) >= kSnrDecodeDb;
        if (s.link.video_mbps > 0.0) {
          const bool video = row.link && groundSnrDb(true, t) >= videoSnrDb(s.link);
          video_edge.update(video, t, "video_lost", "video_restored", events);
        }
      } else {
        const auto hears = [&](const Vec3& antenna) { return radioClear(terrain, antenna, vehicle.truth().p); };
        const auto antennas = groundAntennas();
        row.link = !inAny(s.link_losses, t) && (!s.radio_terrain || std::any_of(antennas.begin(), antennas.end(), hears));
      }
      row.battery = battery;
      row.gps_used = !external && row.gps && usingGps(t);
      row.gps_fused_at = external ? -1.0 : last_gps;
      row.gps_step = external ? 0.0 : gps_step;
      gps_step = 0.0;
      for (NavChannel& spare : spares) spare.gps_step = 0.0;
      row.baro_ok = baro_health.healthy();
      row.mag_ok = compassUsed(*this, t);
      row.imu_ok = imu_ok;
      row.safety = safety.overriding();
      row.wing = mission.wingMode();
      row.spoof = spoof.statistic();
      row.tan = tan.active() ? tan.mean() : Vec2::Constant(std::numeric_limits<double>::quiet_NaN());
      row.tan_sigma = tan.active() ? std::sqrt(tan.covariance().trace()) : std::numeric_limits<double>::quiet_NaN();
      gps_edge.update(row.gps, t, "gps_lost", "gps_restored", events);
      vo_edge.update(row.vo, t, "vo_lost", "vo_restored", events);
      link_edge.update(row.link, t, "link_lost", "link_restored", events);
      MissionInputs in{t, solution().state(), solution().cov().block<3, 3>(0, 0), row.link, battery, imu_ok, height_agl,
                       safety.blockedFor(t), false, {}, motor_ok};
      if (vehicle.slungLoad().attached) {
        in.carrying = true;
        in.load_offset = load_offset;
      }
      if (ship && row.link) {  // the ship broadcasts its deck state over the data link
        if (s.deck_broadcast_drop > 0.0 && maritime_rng.uniform() < s.deck_broadcast_drop) {
          ++deck_broadcast_drops;
        } else {
          in.deck = ship->at(t);
          in.deck.position += Vec2(ship_rng.normal(kShipNavSigma), ship_rng.normal(kShipNavSigma));
          last_deck_pos = in.deck.position;
          in.deck_valid = true;
        }
      }
      if (!s.landing_target.empty()) {
        in.target_valid = target_est.valid(t);
        in.target_offset = target_est.offset();
        in.target_velocity = target_est.velocity();
        if (in.target_valid != target_tracking) events.push_back({t, in.target_valid ? "landing_target_acquired" : "landing_target_lost", ""});
        target_tracking = in.target_valid;
      }
      in.gps_aiding = row.gps_used;
      in.vo_aiding = row.vo && aids.vo >= 0.0 && t - aids.vo < 1.0;
      mission.tick(in);
      vehicle.setWingMode(mission.wingMode());
      if (mission.releaseRequested() && vehicle.slungLoad().attached) {
        release_swing = vehicle.slungLoad().swing(vehicle.truth().p);
        vehicle.releaseLoad();
        const Vec3& lp = vehicle.slungLoad().p;
        events.push_back({t, "payload_released", "swing " + fmt(release_swing * 180.0 / kPi) + " deg, load " +
                                                     fmt(-lp.z() - terrain.height(lp.x(), lp.y())) + " m above the ground"});
      }
      if (csv != nullptr) writeRow(*csv, t, vehicle.truth(), solution(), row, mission);
      if (klog != nullptr) logRecord(t);
      if (samples != nullptr) {
        const TruthState& x = vehicle.truth();
        const NavState& e = solution().state();
        samples->push_back({t, x.p, e.p, solution().cov().block<3, 3>(0, 0), yawOf(x.q.toRotationMatrix()), yawOf(e.q.toRotationMatrix()),
                            x.wind.head<2>(), e.wind, row.battery, row.gps, row.gps_used});
      }
      if (environment != nullptr) {
        const auto air = vehicle.air();
        const auto& x = vehicle.truth();
        const double speed = (x.v - x.wind).norm();
        *environment << t << ',' << air.density << ',' << air.pressure << ',' << speed << ','
                     << 0.5 * air.density * speed * speed << ',' << vehicle.requiredLift() << ','
                     << vehicle.wingAssist() << ',' << row.battery << ',' << contrast << ','
                     << (s.scene_vision && contrast < 0.35) << '\n';
      }
      if (mission.finished()) {
        over = true;
        return false;
      }
    }
    if (k % control_every == 0) {
      NavState control = solution().state();
      if (!external && s.gps_blend_s > 0.0) {
        // The safety monitor and collision checks always see the full correction immediately.
        control.p.head<2>() += recovery_offset;
        const double decay = std::exp(-static_cast<double>(control_every) * dt / s.gps_blend_s);
        recovery_offset *= decay;
        for (auto& spare : spares) spare.recovery_offset *= decay;
      }
      accel_cmd = mission.accelCommand(control, t);
      if (vehicle.slungLoad().attached) {
        senseLoad();
        // Swing damping: move the hook the way the load is moving relative to it, which adds
        // 2 zeta omega of damping to the pendulum (omega = sqrt(g / L)), while the cable is taut.
        if (s.swing_damping > 0.0 && mission.airborne() && load_offset.norm() > 0.95 * s.cable_length) {
          accel_cmd.head<2>() += 2.0 * s.swing_damping * std::sqrt(kGravity / s.cable_length) * load_rate.head<2>();
        }
        if (mission.airborne()) max_swing = std::max(max_swing, vehicle.slungLoad().swing(vehicle.truth().p));
      }
      // Collision avoidance shapes the command first; the safety monitor still has the last word.
      bool avoiding_now = false;
      if (s.collision_avoidance && !neighbours.empty() && mission.givesWay()) {
        const NavState& x = solution().state();
        AvoidParams ap;
        ap.radius = s.avoid_radius * (avoiding ? 1.3 : 1.0);  // hysteresis: release only once clearly clear
        if (s.avoid_predict) ap.lag = kAvoidTau;
        // Never slower than the aircraft flies: a VTOL must reach wing speed to transition.
        ap.max_speed = std::max(ap.max_speed, 1.2 * (s.airframe == "multirotor" ? s.cruise_speed : s.wing_speed));
        const Vec3 preferred = x.v + accel_cmd * kAvoidTau;
        const Vec3 safe = avoidVelocity(x.p, x.v, preferred, Mission::horizontalSigma(nav->cov().block<3, 3>(0, 0)), neighbours, ap,
                                        avoiding ? avoid_held : x.v);
        avoid_held = safe;
        if ((safe - preferred).norm() > 0.05) {
          Vec3 a = (safe - x.v) / kAvoidTau;
          if (a.head<2>().norm() > kAvoidAccel) a.head<2>() *= kAvoidAccel / a.head<2>().norm();
          a.z() = std::clamp(a.z(), -kAvoidAccel, kAvoidAccel);
          accel_cmd = a;
          avoiding_now = true;
        }
      }
      if (avoiding_now != avoiding) events.push_back({t, avoiding_now ? "avoiding" : "avoidance_clear", ""});
      avoiding = avoiding_now;
      // The safety monitor brakes in hover and turns away in wing flight.
      if (s.safety_monitor) {
        safety.setWingMode(mission.wingMode());
        const bool near_ground = !mission.airborne() || mission.guidance().mode == GuidanceMode::Land;
        // The lidar fan sees rising ground ahead before the altimeter under the vehicle does.
        const double agl = s.lidar ? std::min(height_agl, lidarFloor()) : height_agl;
        accel_cmd = safety.filter(accel_cmd, solution().state(), Mission::horizontalSigma(solution().cov().block<3, 3>(0, 0)),
                                  agl, near_ground, t);
        if (safety.overriding() != safety_was_active) {
          events.push_back({t, safety.overriding() ? "safety_override" : "safety_released", safety.reason()});
          safety_was_active = safety.overriding();
        }
      }
    }

    const Quat q_before = vehicle.truth().q;
    const Vec3 last_position = vehicle.truth().p;
    // A drone tilts by its own idea of north, so a heading error turns its thrust as well.
    // shortcut: only after a start without a compass, elsewhere the few degrees are left out; needed
    // everywhere to study control with a large heading error.
    const Vec3 thrust = (external || blind_start) ? Vec3(expRot(Vec3(0.0, 0.0, nav::headingBetween(vehicle.truth().q, solution().state().q))) * accel_cmd) : accel_cmd;
    const ImuSample own_imu = vehicle.step(thrust, dt);
    if (!s.boxes.empty()) {
      const Vec3 delta = vehicle.truth().p - last_position;
      const auto hit = traceBoxes(s.boxes, last_position, delta.normalized(), delta.norm(), s.rotor_spec.arm);
      if (hit.object > 0) {
        outcome = "crashed";
        events.push_back({t + dt, "crashed", "contact with scene object " + std::to_string(hit.object)});
        over = true;
        return false;
      }
    }
    if (terrain.buildings() && terrain.buildings()->touches(vehicle.truth().p, s.rotor_spec.arm)) {
      const Vec3& p = vehicle.truth().p;
      outcome = "crashed";
      events.push_back({t + dt, "crashed", "hit a building at " + fmt(p.x()) + " m north, " + fmt(p.y()) + " m east"});
      over = true;
      return false;
    }
    if (vehicle.touchdown().t != last_touchdown) {
      const Touchdown& td = vehicle.touchdown();
      last_touchdown = td.t;
      if (mission.airborne() && mission.guidance().mode != GuidanceMode::Land) {
        outcome = "crashed";
        events.push_back({t, "crashed", "unexpected surface contact during flight"});
        over = true;
        return false;
      }
      if (td.rel_speed > kHardLanding) {
        outcome = "crashed";
        events.push_back({t, "crashed", "hard landing at " + fmt(td.rel_speed) + " m/s"});
        over = true;
        return false;
      }
      if (ship) {
        events.push_back({t, td.on_deck ? "touchdown" : "touchdown_in_sea",
                          fmt(td.deck_offset) + " m from the spot, " + fmt(td.rel_speed) +
                              " m/s, deck tilt " + fmt(td.tilt * 180.0 / kPi) + " deg"});
      }
    }
    senseImu(*this, own_imu, t);
    if (tap.imu) tap.imu(t + 0.5 * dt, imu);
    last_accel = imu.accel;
    last_gyro = imu.gyro;
    if (camera_nav) camera_nav->turn(imu.gyro - nav->state().bg, dt);
    // Armed only in flight clear of the ground, where contact and ground effect break the model.
    if (fdi && fdi->update(imu.gyro, imu.accel, vehicle.rotorcraft()->modelThrust(), mission.airborne() && height_agl > 2.0)) {
      vehicle.reportRotor(fdi->isolated(), 0.0);
      motor_ok = false;
      events.push_back({t, "motor_failure_detected", "rotor " + std::to_string(fdi->isolated()) + " isolated from the IMU, treated as dead" +
                                                         (vehicle.rotorcraft()->yawLost() ? "; heading given up" : "")});
    }
    checkImu(*this, t);
    for (NavChannel& c : spares) {
      senseImu(c, own_imu, t);
      checkImu(c, t);
    }
    battery = vehicle.battery().usable();
    if (vio) vio->predict(imu.accel, imu.gyro, dt);
    eachChannel([&](NavChannel& c, std::vector<Event>*) {
      c.nav->predict(c.imu.accel, c.imu.gyro, dt);
      if (c.reference) c.reference->predict(c.imu.accel, c.imu.gyro, dt);
      if (c.backup) c.backup->predict(c.imu.accel, c.imu.gyro, dt);
      c.accel_sum += c.imu.accel;
      ++c.accel_count;
    });

    // Aiding measurements are taken at the end of this IMU interval.
    const long n = k + 1;
    const double tn = static_cast<double>(n) * dt;
    if (s.gnss_jamming && n % gps_every == 0) listen(tn);
    const bool gps_available = !gpsJammed(tn);

    if (n % gps_every == 0 && gps_available) {
      const double previous_fix = last_gps;
      const Vec2 prior = nav->state().p.head<2>();
      // Glitches and spoofing move the position the receiver computes: the reported fix, or in
      // pseudorange mode the point every range is consistent with (so RAIM cannot see it).
      Vec3 z = s.gnss_pseudorange ? Vec3(vehicle.truth().p) : vehicle.gpsPosition();
      if (inAny(s.gps_glitches, tn)) z.x() += s.gps_glitch_offset;
      const double spoof_start = windowStart(s.gps_spoofs, tn);
      if (spoof_start >= 0.0) z.y() += s.gps_spoof_rate * (tn - spoof_start);
      // A spoofer on the ground walks the fix of any receiver inside its footprint.
      if (coveredByAny(vehicle.truth().p.head<2>(), s.gps_spoofers, tn)) {
        if (spoof_entry < 0.0) spoof_entry = tn;
        z.y() += s.gps_spoof_rate * (tn - spoof_entry);
      } else {
        spoof_entry = -1.0;
      }
      bool have_fix = shared_faults.apply(s.sensor_faults, SensorFault::Sensor::Gps, tn, z);
      Measurement gps = gpsMeasurement(z, spec.gps_sigma_h, spec.gps_sigma_v);
      if (s.timing_model) {
        gps.capture_time = tn;
        gps.device_time = deviceTime(tn);
        gps.arrival_time = tn;
      }
      if (!have_fix) {
        // the receiver says nothing
      } else if (s.gnss_tight) {
        have_fix = false;  // no fix: the ranges go straight into the filter
        if (gps_trusted) tightEpoch(z, tn);
      } else if (s.gnss_pseudorange) {
        const GnssSolution sol = gnssEpoch(z, tn);
        have_fix = sol.ok;
        z = sol.position;
        gps = gpsMeasurement(z, sol.cov);
        if (have_fix) fix_sigma = std::sqrt(0.5 * sol.cov.topLeftCorner<2, 2>().trace());
      }
      if (gps_trusted && have_fix) {
        const auto apply = [&](NavChannel& c, std::vector<Event>* log) {
          const Vec3 before = c.nav->state().p;
          const bool active = c.gps_health.healthy();
          const bool ok = fuse(*c.nav, gps, c.gps_health, "gps", tn, log);
          if (active && ok) c.acceptedGps(tn, before);
          return ok;
        };
        const bool passed = apply(*this, &events);
        for (NavChannel& c : spares) apply(c, nullptr);
        if (passed != gps_accepting) {
          events.push_back({tn, passed ? "gps_accepted" : "gps_rejected", "NIS " + fmt(nav->lastNis())});
          gps_accepting = passed;
        }
        // The gate already stops jumps; the spoofing test judges the fixes the gate let through.
        // Without the camera the reference drifts in its own way, and the arbiter would take that for a fault.
        if (tn - aids.vo > 1.0) arbiter.clear();
        else if (reference) arbiter.add(tn, z.head<2>(), reference->state().p.head<2>(), yawOf(reference->state().q.toRotationMatrix()));
        if (camera_state != CameraState::Trusted) {
          gps_heard = std::min(gps_heard + 1, kCameraFixes);
          gps_misfit += (std::min(50.0, static_cast<double>(nav->lastNis())) - gps_misfit) / gps_heard;
        }
        if (camera_state != CameraState::Doubted && ((passed && gps_health.healthy()) || spoof_suspected >= 0.0) && imu_ok && spoofTestRuns() && restart_reference < 0.0 &&
            spoof.update(z.head<2>(), fix_sigma, reference->state().p.head<2>(), reference->cov().topLeftCorner<2, 2>())) {
          if (spoof_suspected < 0.0) spoof_suspected = tn;
          judgeGps(tn);
        }
        if (restart_reference >= 0.0 && tn >= restart_reference) {
          restart_reference = -1.0;
          gps_vouched = gps_vouched && gps_checked;  // it starts from what GPS said, so it cannot clear that GPS later
          eachChannel([](NavChannel& c, std::vector<Event>*) { if (c.reference) c.reference->reset(c.nav->state(), c.nav->cov()); });
          spoof = SpoofMonitor();
          arbiter.clear();
        }
      }
      if (gps_trusted) checkGps(tn);
      if (last_gps == tn && previous_fix >= 0.0 && tn - previous_fix > 1.5 * static_cast<double>(gps_every) * dt) {
        const Vec2 correction = nav->state().p.head<2>() - prior;
        if (s.gps_blend_s > 0.0) recovery_offset -= correction;
        events.push_back({tn, "gps_fusion_resumed", fmt(correction.norm()) + " m horizontal correction"});
      }
      if (s.gps_velocity && gps_trusted && have_fix) {
        Vec3 v = vehicle.truth().v + gps_vel_rng.normal3(truth_spec.gps_vel_sigma);
        // A false position that walks east reports that speed as well, once for each spoofer that walks it.
        v.y() += s.gps_spoof_rate * ((spoof_start >= 0.0) + (spoof_entry >= 0.0));
        if (jammed_rate_var > 0.0) v += jam_rng.normal3(std::sqrt(jammed_rate_var));
        const Measurement m = gpsVelocityMeasurement(v, std::sqrt(sq(spec.gps_vel_sigma) + jammed_rate_var));
        eachChannel([&](NavChannel& c, std::vector<Event>* log) {
          if (c.backup) c.evidence = std::max(0.0, c.evidence - nav::logLikelihood(*c.nav, m) + c.backup->update(m));
          fuse(*c.nav, m, c.gps_vel_health, "gps_velocity", tn, log);
          useBackupYaw(c, gps, tn, log);
        });
      }
    }
    if (n % baro_every == 0) {
      eachChannel([&](NavChannel& c, std::vector<Event>* log) {
        double altitude = c.unit == 0 ? vehicle.baroAltitude() : -vehicle.truth().p.z() + c.noise.normal(truth_spec.baro_sigma);
        const bool faulty = c.unit < s.faulty_channels;
        if (faulty && inAny(s.baro_frozen, tn)) {
          if (!c.baro_holding) c.baro_hold = altitude;
          c.baro_holding = true;
          altitude = c.baro_hold;
        } else {
          c.baro_holding = false;
        }
        if (faulty && inAny(s.baro_biases, tn)) altitude += s.baro_bias;
        if (faulty) {
          Vec3 reading(altitude, 0.0, 0.0);
          if (!c.faults.apply(s.sensor_faults, SensorFault::Sensor::Baro, tn, reading, 1)) return;
          altitude = reading.x();
        }
        const Measurement m = baroMeasurement(altitude, spec.baro_sigma);
        if (c.baro_stuck.update(Vec3::Constant(altitude))) {
          // A frozen reading passes the gate while it drags the height along with it, so it is not even tested.
          if (c.baro_health.record(false) && log != nullptr) log->push_back({tn, "baro_isolated", "the same reading over and over"});
        } else {
          fuse(*c.nav, m, c.baro_health, "baro", tn, log);
          if (c.reference && c.baro_health.healthy()) c.reference->update(m);
        }
      });
    }
    if (n % mag_every == 0 && !inAny(s.mag_outages, tn)) {
      const double disturbance = inAny(s.mag_disturbances, tn) ? s.mag_disturbance : 0.0;
      eachChannel([&](NavChannel& c, std::vector<Event>* log) {
        Rng* noise = c.unit == 0 ? nullptr : &c.noise;
        Measurement m;
        // A fault turns the heading the compass gives; a tail-sitter's field vector turns with it.
        Vec3 heading(vehicle.tailsitter() ? 0.0 : vehicle.magYaw(noise) + disturbance, 0.0, 0.0);
        if (c.unit < s.faulty_channels && !c.faults.apply(s.sensor_faults, SensorFault::Sensor::Mag, tn, heading, 1)) return;
        if (vehicle.tailsitter()) {
          // A yaw angle is undefined nose-up; the field vector is not.
          m = mag3Measurement(vehicle.magField(disturbance + heading.x(), noise), spec.mag_sigma);
        } else {
          m = magMeasurement(wrapPi(heading.x()), spec.mag_sigma);
        }
        if (!c.compass_trusted) return;
        if (c.backup) {
          const Mat3 R = c.nav->state().q.toRotationMatrix();
          const auto offset = [&] {  // the compass's heading against the filter's
            if (!vehicle.tailsitter()) return wrapPi(m.z(0) - yawOf(R));
            const Vec3 field = R * Vec3(m.z);
            return -std::atan2(field.y(), field.x());
          };
          c.compass_off += (offset() - c.compass_off) / spec.mag_rate;
        }
        fuse(*c.nav, m, c.mag_health, "mag", tn, log);
        if (c.reference && c.mag_health.healthy()) c.reference->update(m);
      });
    }
    if (anomaly_rng && n % every(spec.imu_rate, 2.0) == 0) {
      const auto& field = s.mag_truth_grid.empty() ? s.mag_grid : s.mag_truth_grid;
      const auto sample = anomalyAt(field, s.mag_step, vehicle.truth().p.head<2>());
      bool used = false;
      if (sample && !inAny(s.mag_disturbances, tn) && compassUsed(*this, tn)) {
        const double reading = sample->x() + s.mag_bias_nt + anomaly_rng->normal(s.mag_noise_nt);
        // Each filter linearizes at its own position. Only the scalar reading comes from truth.
        const auto measure = [&](const NavFilter& filter) -> std::optional<Measurement> {
          const auto& p = filter.state().p;
          if (std::abs(-p.z() - s.mag_height) > 5.0 ||
              filter.cov().topLeftCorner<2, 2>().trace() > sq(0.5 * s.mag_step)) return std::nullopt;
          return anomalyMeasurement(reading, s.mag_noise_nt, s.mag_grid, s.mag_step, p.head<2>());
        };
        eachChannel([&](NavChannel& c, std::vector<Event>* log) {
          if (const auto m = measure(*c.nav)) {
            const bool healthy = c.anomaly_health.healthy();
            const bool passed = fuse(*c.nav, *m, c.anomaly_health, "mag_nav", tn, log);
            if (log != nullptr) used = passed && healthy;
          }
          if (c.reference && c.anomaly_health.healthy()) {
            if (const auto m = measure(*c.reference)) c.reference->update(*m);
          }
        });
      }
      anomaly_tracking.update(used, tn, "mag_nav_lost", "mag_nav_tracking", events);
    }
    if (s.scene_vision && (n % vo_every == 0 || (s.optical_flow && n % flow_every == 0))) {
      contrast = quality();
      texture_edge.update(contrast >= 0.35, tn, "texture_lost", "texture_restored", events);
    }
    const bool vo_due = s.timing_model ? n >= next_vo_step : (n % vo_every == 0);
    const bool vo_blocked = inAny(s.vo_outages, tn) || (s.timing_model && inAny(s.correlated_outages, tn));
    if (vo_due && s.timing_model) {
      const long jitter_steps = s.sample_jitter > 0.0 ? std::lround(timing_rng.normal(s.sample_jitter) / dt) : 0L;
      next_vo_step = n + std::max(1L, vo_every + jitter_steps);
    }
    if (vo_due && !vo_blocked) {
      std::optional<Measurement> seen;
      if (camera_nav) {
        const Vec3 rate = logRot(q_before.toRotationMatrix().transpose() * vehicle.truth().q.toRotationMatrix()) / dt;
        const double position_sigma = std::sqrt(nav->cov().topLeftCorner<2, 2>().trace() / 2);
        const GreyImage picture = shutter->shoot(tn, vehicle.truth(), rate, terrain);
        if (tap.frame) tap.frame(tn, picture);
        if (const auto& v = camera_nav->look(tn, picture, nav->state(), position_sigma, map)) {
          seen = voMeasurement(v->v, 1.0, vo_stamp_steps + static_cast<int>(vo_every / 2));
          seen->R = v->cov;
        }
        const TruthState& x = vehicle.truth();
        CameraLook& look = looks.emplace_back();
        look.t = tn;
        look.tracks = static_cast<int>(camera_nav->tracks().size());
        look.moving_rejected = camera_nav->movingRejected();
        for (const auto& track : camera_nav->tracks()) {
          look.used += track.used;
          if (track.used && shutter->movingAt(track.to)) ++look.moving_used;
        }
        if (looks.size() > 1) look.true_v = look_q.slerp(0.5, x.q).toRotationMatrix().transpose() * (x.p - look_p) / (static_cast<double>(vo_every) * dt);
        if (seen) {
          look.v = seen->z;
          look.sigma = Mat3(seen->R).diagonal().cwiseSqrt();
        }
        look.water = shutter->water();
        look.turn = rate.norm();
        look_p = x.p;
        look_q = x.q;
      } else if (const auto z = camera_model ? camera_model(tn, vehicle.truth(), contrast) : vehicle.voVelocity()) {
        seen = voMeasurement(*z, spec.vo_sigma, vo_stamp_steps);
      }
      if (seen) {
        Vec3 z = seen->z;
        if (shared_faults.apply(s.sensor_faults, SensorFault::Sensor::Vo, tn, z)) seen->z = z;
        else seen.reset();
      }
      if (seen && s.timing_model) {
        if (s.calib_change_t >= 0.0 && tn >= s.calib_change_t) {
          seen->z = s.calib_vo_scale * seen->z;
          seen->z.x() += s.calib_vo_bias;
        }
        seen->capture_time = tn;
        const long half = camera_nav ? vo_every / 2 : 0;  // frames give the velocity halfway between two
        seen->device_time = deviceTime(tn - static_cast<double>(half) * dt);
        if (s.vo_drop_prob > 0.0 && timing_rng.uniform() < s.vo_drop_prob) {
          ++vo_packets.dropped;
          seen.reset();
        }
      }
      camera_valid = seen && seen->z.allFinite() && contrast >= 0.35;
      if (camera_valid) {
        if (s.timing_model) {
          const double extra = s.cpu_delay > 0.0 ? -s.cpu_delay * std::log(std::max(1e-12, 1.0 - timing_rng.uniform())) : 0.0;
          const long deliver = n + vo_delay_steps + std::max(0L, std::lround(extra / dt));
          vo_queue.emplace_back(deliver, *seen);
          if (s.vo_dup_prob > 0.0 && timing_rng.uniform() < s.vo_dup_prob)
            vo_queue.emplace_back(deliver + std::max(1L, vo_every / 2), *seen);
        } else {
          vo_queue.emplace_back(n + vo_delay_steps, *seen);
        }
        sight_t = tn;
      }
      if (camera_nav) camera_valid = tn - sight_t < 0.5;  // a frame now and then gives nothing
    }
    const auto deliverVo = [&](Measurement m) {
      if (s.timing_model) {
        m.arrival_time = tn;
        if (std::find(seen_vo_times.begin(), seen_vo_times.end(), m.device_time) != seen_vo_times.end()) {
          ++vo_packets.duplicated;
          return;
        }
        seen_vo_times.push_back(m.device_time);
        if (seen_vo_times.size() > 32) seen_vo_times.pop_front();
        m.delay_steps = std::max(0, static_cast<int>(std::lround((m.arrival_time - m.device_time) / dt)));
        if (m.delay_steps > vo_delay_steps) ++vo_packets.late;
        if (m.delay_steps > nav->params().history) {
          ++vo_packets.expired;
          return;
        }
        ++vo_packets.delivered;
      }
      if (tap.velocity) tap.velocity(tn - m.delay_steps * dt, Vec3(m.z));
      const Vec3 over_ground = nav->state().q.toRotationMatrix() * Vec3(m.z);
      if (camera_was && (over_ground - *camera_was).norm() > 0.5 + 7.0 * spec.vo_sigma) camera_jump = tn;
      camera_was = over_ground;
      camera_stuck.update(Vec3(m.z));
      const bool used = camera_state == CameraState::Trusted;
      eachChannel([&](NavChannel& c, std::vector<Event>*) {
        const bool passed = used && c.nav->update(m);
        if (passed && &c == this) aids.vo = tn;
        double nis = used ? c.nav->lastNis() : c.nav->testNis(m);
        if (used && c.reference) {  // no GPS in it: a false GPS bends the other filter, and would put the blame on the camera
          c.reference->update(m);
          nis = c.reference->lastNis();
        }
        c.vo_misfit += (std::min(50.0, nis) - c.vo_misfit) / (kCameraSmoothing * spec.vo_rate);
      });
      judgeCamera(tn);
      // The image displacement spans two exposures. Fuse at its midpoint.
      if (vio) {
        Measurement late = m;
        late.delay_steps += static_cast<int>(vo_every / 2);
        if (vio->update(late)) ++vio_updates;
      }
    };
    if (s.timing_model) {
      std::vector<std::pair<long, Measurement>> ready;
      for (auto it = vo_queue.begin(); it != vo_queue.end();) {
        if (it->first <= n) {
          ready.push_back(*it);
          it = vo_queue.erase(it);
        } else {
          ++it;
        }
      }
      std::stable_sort(ready.begin(), ready.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
      for (const auto& [_, m] : ready) deliverVo(m);
    } else {
      while (!vo_queue.empty() && vo_queue.front().first <= n) {
        deliverVo(vo_queue.front().second);
        vo_queue.pop_front();
      }
    }
    if (n % drag_every == 0) {
      // The drag model is a multirotor's (rotor disc normal to body z); a tail-sitter's is not.
      // A slung load's cable pulls sideways too, which the rotor-drag model would read as wind.
      const bool fits = s.drag_aiding && !vehicle.tailsitter() && !vehicle.onGround() && !vehicle.wingMode() && height_agl > 2.0 &&
                        !vehicle.slungLoad().attached;
      const double rotor_speed = vehicle.rotorcraft() != nullptr ? vehicle.rotorcraft()->rotorSpeed() : 1.0;
      eachChannel([&](NavChannel& c, std::vector<Event>*) {
        const int count = std::max(1, c.accel_count);
        const Vec3 mean_accel = c.accel_sum / static_cast<double>(count);
        c.accel_sum.setZero();
        c.accel_count = 0;
        if (!fits) return;
        const double scatter = c.imu_noisy ? c.accel_scatter.sigma().maxCoeff() / std::sqrt(count) : 0.0;
        const Measurement m = dragMeasurement(mean_accel.head<2>(), std::hypot(spec.drag_sigma, scatter), rotor_speed);
        c.nav->update(m);
        if (c.reference) c.reference->update(m);
      });
    }
    if (!s.uwb_anchors.empty() && n % gps_every == 0) rangeAnchors(tn);
    if (n % range_every == 0) {
      if (radar) lookDown(*radar, tn);
      if (const double range = groundRange(); std::isfinite(range)) height_agl += 0.3 * (range - height_agl);
      else height_agl = -nav->state().p.z() - map.height(nav->state().p.x(), nav->state().p.y());  // by the map, until it can see again
    }
    if (camera && n % camera_every == 0 && height_agl > 10.0) {
      const Vec2 drift(s.target_drift[0], s.target_drift[1]);
      if (drift.squaredNorm() > 0.0 || walkers) {
        std::vector<Vec2> now = walkers ? walkers->at(tn, terrain.buildings()) : sar_start;
        for (Vec2& p : now) p += drift * tn;
        thermal->setTargets(now);
        camera->setTargets(std::move(now));
      }
      const int before = tracker.confirmed();
      tracker.update(camera->observe(vehicle.truth().p, vehicle.truth().q, nav->state(), nav->cov(), nullptr, &terrain, &map), tn);
      thermal_tracker.update(thermal->observe(vehicle.truth().p, vehicle.truth().q, nav->state(), nav->cov(), nullptr, &terrain, &map), tn);
      if (tracker.confirmed() > before) {
        events.push_back({tn, "target_confirmed", std::to_string(tracker.confirmed()) + " confirmed so far"});
      }
    }
    if (s.terrain_nav && n % range_every == 0 && height_agl > kTerrainMinHeight) {
      const bool gps_usable = gps_available && (n < gps_every || usingGps(tn));
      const auto reacquire = [&](const char* why) {
        terrain_tracking = false;
        tan.start(nav->state().p.head<2>(), nav->cov().topLeftCorner<2, 2>());
        events.push_back({tn, "terrain_track_lost", why});
      };
      if (!gps_usable && !tan.active() && !terrain_tracking) {
        tan.start(nav->state().p.head<2>(), nav->cov().topLeftCorner<2, 2>());
        events.push_back({tn, "terrain_nav_started", ""});
      } else if (gps_usable && (tan.active() || terrain_tracking)) {
        tan.stop();
        terrain_tracking = false;
        events.push_back({tn, "terrain_nav_stopped", ""});
      }
      const double period = static_cast<double>(range_every) * dt;
      const Vec2 displacement = nav->state().v.head<2>() * period;
      // A single height reading fits a whole contour line; only a moving vehicle sees a
      // terrain profile that pins down where it is.
      const bool moving = displacement.norm() > kTerrainMinSpeed * period;
      if (tan.active()) {
        // Acquisition. Particle spread grows with distance flown (velocity error), not with time,
        // so a hovering vehicle does not smear its particles along a terrain contour.
        tan.predict(displacement, 0.05 + 0.3 * displacement.norm());
        if (const double range = moving ? groundRange() : 0.0; moving && std::isfinite(range)) {
          const double terrain_height = -nav->state().p.z() - range;
          tan.update(terrain_height, std::sqrt(sq(spec.range_sigma) + nav->cov()(2, 2) + 0.25));
          aids.terrain_tried = tn;
          if (tan.converged()) {
            // Hand over with one fix. The particles moved with the filter's velocity, so it is not
            // independent of the filter: inflate it. From here on the laser feeds the filter directly.
            const Measurement m = positionFixMeasurement(tan.mean(), 3.0 * tan.covariance() + Mat2::Identity() * 4.0);
            eachChannel([&](NavChannel& c, std::vector<Event>*) { c.nav->update(m); });
            tan.stop();
            terrain_tracking = true;
            terrain_rejects = 0;
            events.push_back({tn, "terrain_tracking", ""});
          }
        }
      } else if (terrain_tracking && moving && n % terrain_every == 0) {
        // Tracking: the measured height against the terrain plane over the estimate's 1-sigma
        // area. Each reading enters the filter once, so nothing is double counted.
        const double sigma_h = std::sqrt(0.5 * nav->cov().topLeftCorner<2, 2>().trace());
        if (sigma_h > kTerrainTrackMaxSigma) {
          reacquire("horizontal uncertainty too large for the local terrain slope");
        } else if (const double range = groundRange(); std::isfinite(range)) {
          const Vec3& p = nav->state().p;
          const TerrainPlane plane = map.planeAt(p.x(), p.y(), std::max(2.0, sigma_h));
          const double straight_down = kTerrainHeightRate + (s.lidar ? spec.lidar_rate / s.lidar_beams : 0.0);  // one lidar beam looks there too
          const Measurement m = terrainHeightMeasurement(range, std::hypot(std::hypot(spec.range_sigma, plane.misfit), mapNoise(plane, straight_down, 0.0)),
                                                         plane.c, plane.dn, plane.de);
          for (NavChannel& c : spares) c.nav->update(m);
          if (nav->update(m)) {
            terrain_rejects = 0;
            aids.terrain = tn;
          } else if (++terrain_rejects >= kTerrainTrackMaxRejects) {
            reacquire("terrain heights no longer fit the map");
          }
        }
      }
    }
    if (ship && s.deck_beacon && n % camera_every == 0) {
      // Ship-relative positioning (radio or optical beacons on the deck): where the vehicle is
      // relative to the landing spot, added to the ship's own position. It needs no GPS.
      const DeckState d = ship->at(tn);
      const Vec2 rel = vehicle.truth().p.head<2>() - d.position;
      const bool in_range = rel.norm() < kBeaconRange;
      if (in_range != beacon_in_range) events.push_back({tn, in_range ? "deck_beacon_acquired" : "deck_beacon_lost", ""});
      beacon_in_range = in_range;
      if (in_range) {
        if (s.deck_glare_prob > 0.0 && maritime_rng.uniform() < s.deck_glare_prob) {
          ++deck_glare_misses;  // never award a fix from an occluded observation
        } else {
          const Vec2 z = d.position + Vec2(ship_rng.normal(kShipNavSigma), ship_rng.normal(kShipNavSigma)) + rel +
                         Vec2(ship_rng.normal(kBeaconSigma), ship_rng.normal(kBeaconSigma));
          // Re-acquiring after a long dead-reckoned leg, one fix would pull the estimate tens of
          // metres in a single linearised step, and the attitude correction riding on it can be
          // badly wrong. Each fix may shrink the uncertainty at most fourfold; a few fixes converge.
          const double prior_var = 0.5 * nav->cov().topLeftCorner<2, 2>().trace();
          const Mat2 R = Mat2::Identity() * (sq(kShipNavSigma) + sq(kBeaconSigma) + prior_var / 16.0);
          const Measurement m = positionFixMeasurement(z, R);
          eachChannel([&](NavChannel& c, std::vector<Event>* log) {
            const bool passed = fuse(*c.nav, m, c.beacon_health, "deck_beacon", tn, log);
            if (log != nullptr && !passed) ++deck_fixes_refused;
          });
        }
      }
    }
    if (!s.landing_target.empty()) {
      // Precision landing: the camera looks for the marker on the landing spot, the deck's or the pad's.
      target_est.predict(nav->state().v.head<2>(), dt);
      if (n % target_every == 0) {
        Vec3 spot(s.home[0], s.home[1], -terrain.height(s.home[0], s.home[1]));
        if (ship) {
          const DeckState d = ship->at(tn);
          spot << d.position.x(), d.position.y(), -d.heave;
        }
        // The camera looks out of the belly of a multirotor, and out of a tail-sitter's tail.
        const Vec3 axis = vehicle.tailsitter() ? Vec3(-1.0, 0.0, 0.0) : Vec3(0.0, 0.0, 1.0);
        if (const auto sight = sightTarget(vehicle.truth(), spot, axis, s.landing_target == "apriltag", truth_spec, target_rng)) {
          last_sight = *sight;
          last_sight_t = tn;
          if (const auto fix = targetFix(*sight, nav->state().q, height_agl, spec)) target_queue.emplace_back(tn + truth_spec.target_latency, *fix);
        }
      }
      while (!target_queue.empty() && target_queue.front().first <= tn + 1e-9) {
        target_est.update(target_queue.front().second, spec.target_latency, nav->state().v.head<2>(), tn);
        target_queue.pop_front();
      }
    }
    if (s.map_nav && n % map_every == 0 && height_agl > (camera_nav ? kFrameMinHeight : kMapMinHeight) && !(camera_nav && inAny(s.vo_outages, tn))) {
      const bool gps_usable = gps_available && (n < gps_every || usingGps(tn));
      if (gps_usable == map_active) {
        map_active = !gps_usable;
        events.push_back({tn, map_active ? "map_nav_started" : "map_nav_stopped", ""});
      }
      if (map_active) {
        // The gimbal keeps the image north-up by the estimated attitude, so it is turned by the
        // heading error (about the vertical, which is defined at any attitude).
        const TruthState& x = vehicle.truth();
        const double heading_error = logRot(x.q.toRotationMatrix() * nav->state().q.toRotationMatrix().transpose()).z();
        const double true_height = -x.p.z() - terrain.height(x.p.x(), x.p.y());
        MapImage img;
        if (camera_nav) {
          img = camera_nav->overhead(nav->state(), map, kOverheadCell);
        } else {
          img = renderMapImage(ground, map_cam, x.p.head<2>(), true_height, heading_error, map_rng);
          img.gsd *= height_agl / true_height;  // the matcher scales the image by the measured height
        }
        const MapFix fix = matchMap(ground, img, nav->state().p.head<2>(), nav->cov().topLeftCorner<2, 2>(), camera_nav ? kOtherCapture : MapMatchSpec{});
        if (camera_nav && !looks.empty()) {
          looks.back().map_tried = true;
          if (fix.ok) looks.back().map_error = fix.position - x.p.head<2>();
        }
        if (fix.ok != map_matching) {
          events.push_back({tn, fix.ok ? "map_match_regained" : "map_match_lost", fix.ok ? "" : fix.reason});
          map_matching = fix.ok;
        }
        aids.map_reason = fix.reason;
        if (fix.ok) {
          const Measurement m = positionFixMeasurement(fix.position, kMapFixInflation * fix.cov);
          eachChannel([&](NavChannel& c, std::vector<Event>* log) {
            const bool healthy = c.map_health.healthy();
            if (!fuse(*c.nav, m, c.map_health, "map", tn, log) || log == nullptr) return;
            if (healthy) aids.map = tn;
          });
        }
      }
    }
    if (s.airspeed && n % airspeed_every == 0 && vehicle.wingMode()) {
      // A pitot reads only in wing flight; in hover the speed is too low and the rotor wash swamps it.
      double tas = pitotAirspeed(vehicle.truth(), truth_spec.airspeed_sigma, sensor_rng);
      if (inAny(s.airspeed_faults, tn)) tas *= s.airspeed_fault_scale;
      const Measurement m = airspeedMeasurement(tas, spec.airspeed_sigma);
      eachChannel([&](NavChannel& c, std::vector<Event>* log) {
        fuse(*c.nav, m, c.airspeed_health, "airspeed", tn, log);
        if (c.reference && c.airspeed_health.healthy()) c.reference->update(m);
      });
    }
    if (s.optical_flow && n % flow_every == 0) {
      const Vec3 rate = logRot(q_before.toRotationMatrix().transpose() * vehicle.truth().q.toRotationMatrix()) / dt;
      FlowSample f = opticalFlow(vehicle.truth(), rate, terrain, truth_spec, sensor_rng);
      if (radar) {  // which gives the flow its scale, with whatever it has wrong
        f.range *= groundRange() / vehicle.rangeBelow();
        f.valid = f.range >= truth_spec.flow_min_range;
      }
      if (f.valid && contrast >= 0.35) {
        // De-rotated with the gyro, as PX4 does; the filter's gyro bias is part of the model.
        eachChannel([&](NavChannel& c, std::vector<Event>* log) {
          const Measurement m = flowMeasurement(f, c.imu.gyro, spec);
          const bool healthy = c.flow_health.healthy();
          if (fuse(*c.nav, m, c.flow_health, "flow", tn, log) && healthy && log != nullptr) aids.flow = tn;
          if (c.reference && c.flow_health.healthy()) c.reference->update(m);
        });
      }
    }
    if (s.radar_velocity && n % radar_every == 0) {
      const auto scan = radarScan(vehicle.truth(), terrain, s.boxes, radar_mount, truth_spec, radar_rng);
      if (const auto m = radarVelocity(scan, nav->state().v.norm(), spec, static_cast<std::uint64_t>(n))) {
        eachChannel([&](NavChannel& c, std::vector<Event>* log) {
          fuse(*c.nav, *m, c.radar_health, "radar", tn, log);
          if (c.reference && c.radar_health.healthy()) c.reference->update(*m);
        });
      }
    }
    if (turns) {
      turn_path += nav->state().v * dt;
      if (n % sweep_every == sweep_every / 2) {
        half_turn_v = nav->state().v;
        half_turn_q = nav->state().q;
      }
    }
    if ((obstacles || turns) && n % sweep_every == 0) turnLidar(tn);
    if (s.lidar && n % lidar_every == 0) {
      const int beam = static_cast<int>((n / lidar_every) % s.lidar_beams);
      const auto& truth = vehicle.truth();
      const auto hit = traceBoxes(s.boxes, truth.p, truth.q * lidarBeam(beam, s.lidar_beams), truth_spec.lidar_range);
      const double ground_range = lidarRange(truth, terrain, beam, s.lidar_beams, truth_spec, sensor_rng);
      const bool obstacle = hit.object > 0 && (!std::isfinite(ground_range) || hit.distance < ground_range);
      double range = obstacle ? hit.distance + sensor_rng.normal(truth_spec.lidar_sigma) : ground_range;
      if (std::isfinite(range) && lostEcho(range)) range = std::numeric_limits<double>::quiet_NaN();
      lidar_ranges[static_cast<std::size_t>(beam)] = range;
      // While tracking terrain, each beam is one more terrain height, at the point it hit.
      if (!obstacle && terrain_tracking && std::isfinite(range) && nav->state().v.head<2>().norm() > kTerrainMinSpeed) {
        eachChannel([&](NavChannel& c, std::vector<Event>*) {
          const NavState& x = c.nav->state();
          const Vec3 d = range * (x.q.toRotationMatrix() * lidarBeam(beam, s.lidar_beams));
          const double sigma_h = std::sqrt(0.5 * c.nav->cov().topLeftCorner<2, 2>().trace());
          TerrainPlane plane = map.planeAt(x.p.x() + d.x(), x.p.y() + d.y(), std::max(2.0, sigma_h));
          plane.shifted = mapNoise(plane, kTerrainHeightRate + spec.lidar_rate, d.head<2>().norm());  // every beam passes over the same ground
          if (const auto m = lidarMeasurement(range, lidarBeam(beam, s.lidar_beams), plane, spec.lidar_sigma, x)) c.nav->update(*m);
        });
      }
    }

    chooseChannel(tn);
    // x - x is 0 for every finite x and for no other, and a sum of 441 of them is quicker than allFinite().
    if (!nav->state().p.allFinite() || !((nav->cov() - nav->cov()).sum() == 0.0)) {
      outcome = "diverged";
      over = true;
      return false;
    }
  }
  ++k;
  return true;
}

AgentSim::AgentSim(const Scenario& scenario, std::uint64_t seed, std::ostream* telemetry, std::ostream* log,
                   std::optional<std::uint64_t> scene_seed)
    : st_(std::make_unique<State>(scenario, seed, telemetry, scene_seed.value_or(seed))) {
  st_->klog = log;
  if (log != nullptr) writeLogHeader(*log, logColumns());
}
AgentSim::AgentSim(const AgentSim& other) : st_(std::make_unique<State>(*other.st_)) {
  if (st_->camera_model) throw std::logic_error("external camera does not support checkpoints");
  // Every member is copied (filters and plug-in skills through clone()). The copy draws from
  // its own Rng, rides its own ship and writes no telemetry.
  st_->vehicle.rebind(st_->rng, st_->ship.get());
  st_->csv = nullptr;
  st_->klog = nullptr;
  st_->samples = nullptr;
  st_->environment = nullptr;
  st_->gnss_log = nullptr;
  st_->lidar_log = nullptr;
  st_->tap = {};
}

AgentSim::~AgentSim() = default;

void AgentSim::setEnvironmentLog(std::ostream* output) {
  st_->environment = output;
  if (output != nullptr)
    *output << "t,density_kg_m3,pressure_pa,airspeed_mps,dynamic_pressure_pa,required_lift_mps2,"
               "rotor_assist_mps2,charge_pct,texture_quality,texture_rejected\n";
}

void AgentSim::setGnssLog(std::ostream* output) {
  st_->gnss_log = output;
  if (output != nullptr)
    *output << "t,prn,el_deg,az_deg,blocked,visible,nlos,reacquiring,used,ray_dist_m,excess_m\n";
}

void AgentSim::setLidarLog(std::ostream* output) {
  st_->lidar_log = output;
  if (output != nullptr) *output << "t,ring,rel_time_s,range_m,valid,wx,wy,wz,target_m,weather_lost\n";
}

void AgentSim::setSensorTap(SensorTap tap) { st_->tap = std::move(tap); }

void AgentSim::recordSamples(std::vector<FlightSample>* samples) { st_->samples = samples; }

void AgentSim::setCamera(Camera camera) {
  st_->camera_model = std::move(camera);
  st_->vio.reset();
  st_->vio_updates = 0;
}

void AgentSim::enableVio() {
  if (!st_->camera_model || time() != 0.0) throw std::logic_error("VIO needs a camera at launch");
  if (!st_->spares.empty()) throw std::logic_error("VIO follows one IMU: nav_channels must be 1");
  auto params = st_->params;
  params.history += static_cast<int>(st_->vo_every);
  // Calibrated metric stereo. Synthetic velocity bias and scale walks do not apply.
  params.vo_bias_sigma = 0;
  params.scale_rw = 0;
  MatN cov = defaultStartCov();
  cov.diagonal().segment<4>(idx::BVO).setConstant(1e-12);
  st_->vio = makeFilter("eskf", params, NavState{}, cov);
}

const CameraNav* AgentSim::cameraNav() const { return st_->camera_nav ? &*st_->camera_nav : nullptr; }
const NavFilter* AgentSim::vio() const { return st_->vio.get(); }
int AgentSim::vioUpdates() const { return st_->vio_updates; }

bool AgentSim::step() { return st_->step(); }
void AgentSim::launchAt(double t) { st_->k = std::lround(t / st_->dt); }
double AgentSim::time() const { return static_cast<double>(st_->k) * st_->dt; }
bool AgentSim::done() const { return st_->over; }
Mission& AgentSim::mission() { return st_->mission; }
const Mission& AgentSim::mission() const { return st_->mission; }
const NavFilter& AgentSim::navigation() const { return st_->solution(); }
void AgentSim::externalEstimate(double stamp, const NavState& x, double sigma, bool healthy) {
  if (!std::isfinite(stamp) || stamp < 0 || stamp <= st_->external_stamp || stamp > time() + 1e-9 ||
      time() - stamp > 0.5 || (!st_->external && time() != 0))
    throw std::invalid_argument("external estimates must start at launch and be fresh and ordered");
  if (!healthy) {
    if (!st_->external) throw std::invalid_argument("need a healthy initial estimate");
    return;  // An unhealthy update does not renew the deadline.
  }
  if (!x.p.allFinite() || !x.v.allFinite() || !x.q.coeffs().allFinite() || std::abs(x.q.norm() - 1.0) > 1e-5 ||
      !(sigma > 0 && sigma <= 1e5)) throw std::invalid_argument("invalid external estimate");
  if (!st_->external) st_->external = st_->nav->clone();
  st_->external_stamp = stamp;
  st_->external->reset(x, sq(sigma) * MatN::Identity());
}
const TruthState& AgentSim::truth() const { return st_->vehicle.truth(); }
const Terrain& AgentSim::terrain() const { return st_->terrain; }
double AgentSim::battery() const { return st_->battery; }
DeckState AgentSim::deck() const { return st_->ship ? st_->ship->at(time()) : DeckState{}; }
const std::vector<Event>& AgentSim::sensorEvents() const { return st_->events; }
std::string AgentSim::outcome() const { return st_->outcome.empty() ? st_->mission.outcome() : st_->outcome; }
const Scenario& AgentSim::scenario() const { return st_->s; }

void AgentSim::updateScenario(const Scenario& scenario) {
  Scenario next = scenario;
  next.home = st_->s.home;
  st_->mission.updateScenario(next);  // first: it may refuse, and then nothing has changed
  st_->s = std::move(next);
  st_->applyLimits();
}

std::vector<JamReading> AgentSim::takeJamReadings() { return std::exchange(st_->jam_readings, {}); }
void AgentSim::hearJamming(const JamReading& reading) { st_->jam_finder.hear(reading); }
const std::optional<FoundJammer>& AgentSim::foundJammer() const { return st_->jam_finder.found(); }

bool AgentSim::fuseVisualFix(const Vec2& position, double sigma) {
  if (!position.allFinite() || !(sigma >= 0.1 && sigma <= 1000.0))
    throw std::invalid_argument("invalid visual fix or uncertainty");
  const auto fix = positionFixMeasurement(position, Mat2::Identity() * (sigma * sigma));
  bool passed = false;
  st_->eachChannel([&](NavChannel& c, std::vector<Event>* log) {
    if (c.reference) c.reference->update(fix);
    const bool ok = c.nav->update(fix);
    if (log != nullptr) passed = ok;
  });
  return passed;
}

bool AgentSim::fuseRange(const Vec3& anchor, const Mat3& anchor_cov, double range, double sigma) {
  return st_->fuseRange(anchor, anchor_cov, range, sigma);
}

void AgentSim::setNeighbours(std::vector<Neighbour> neighbours) { st_->neighbours = std::move(neighbours); }
void AgentSim::setRotorWakes(const std::vector<Vec3>& others) { st_->vehicle.setWakes(others); }

AgentStatus AgentSim::status() const {
  const auto& r = st_->row;
  AgentStatus a;
  a.gps = r.gps;
  if (st_->s.gnss_jamming) {
    a.jamming_db = st_->jamming_db;
    a.satellites = st_->sats_held;
  }
  a.vo = r.vo;
  a.link = r.link;
  a.gps_used = !st_->external && a.gps && st_->usingGps(time());
  a.safety = st_->safety.overriding();
  a.avoiding = st_->avoiding;
  a.wing = st_->mission.wingMode();
  a.spoof = r.spoof;
  a.gps_checked = st_->gps_checked;
  a.accel = st_->last_accel;
  a.gyro = st_->last_gyro;
  a.imu_ok = st_->imu_ok;
  a.baro_ok = r.baro_ok;
  a.mag_ok = r.mag_ok;
  a.target = st_->last_sight;
  a.target_t = st_->last_sight_t;
  a.aids = st_->aids;
  a.aids.gps = st_->external ? -1.0 : st_->last_gps;
  a.height = st_->height_agl;
  return a;
}
const RadarAltimeter* AgentSim::radar() const { return st_->radar ? &*st_->radar : nullptr; }
const Buildings* AgentSim::mapped() const { return st_->believed.get(); }

RunResult AgentSim::result() const {
  RunResult result;
  result.filter = st_->nav->name();
  result.waypoints = st_->mission.waypoints();
  result.end_time = static_cast<double>(std::min(st_->k, st_->steps)) * st_->dt;
  result.outcome = outcome();
  result.final_position = st_->vehicle.truth().p;
  result.safety_overrides = st_->safety.overrides();
  if (st_->camera) {
    result.sar_targets = st_->walkers ? Walkers(*st_->walkers).at(result.end_time, st_->terrain.buildings()) : st_->sar_start;  // at the end
    for (Vec2& p : result.sar_targets) p += Vec2(st_->s.target_drift[0], st_->s.target_drift[1]) * result.end_time;
    for (const Track& tr : st_->tracker.tracksAt(result.end_time)) {
      if (tr.confirmed_at >= 0.0) result.sar_tracks.push_back(tr);
    }
    for (const Track& tr : st_->thermal_tracker.tracksAt(result.end_time)) {
      if (tr.confirmed_at >= 0.0) result.sar_thermal_tracks.push_back(tr);
    }
  }
  result.camera = st_->looks;
  result.uwb = st_->uwb;
  result.vo_packets = st_->vo_packets;
  result.jammer = st_->jam_finder.found();
  result.ship = st_->s.ship;
  result.touchdown = st_->vehicle.touchdown();
  // The mission may call it landed, and stop the rotors, a few centimetres up: a last hop in the ground effect.
  const Vec3& rest = result.final_position;
  const bool settled = st_->mission.finished() && -rest.z() - st_->terrain.height(rest.x(), rest.y()) < 1.0;
  if (st_->mission.finished() && result.outcome != "failed" && (st_->vehicle.onGround() || (settled && !result.ship)) && result.touchdown.t >= 0.0) {
    result.landing_error = result.ship ? result.touchdown.deck_offset
                                     : std::hypot(result.final_position.x() - st_->s.home[0], result.final_position.y() - st_->s.home[1]);
  }
  if (!result.ship) {
    // What it really came down on. A crash into a building ends the flight at its wall or roof.
    const Vec2 at = result.final_position.head<2>();
    const Buildings* buildings = st_->terrain.buildings();
    const bool hit = buildings != nullptr && buildings->touches(result.final_position, 2.0 * st_->s.rotor_spec.arm);
    if (hit || settled || (st_->vehicle.onGround() && result.touchdown.t >= 0.0)) {
      const TerrainPlane ground = st_->terrain.planeAt(at.x(), at.y(), 1.0);
      result.came_down = CameDown{hit ? "building" : toString(coverAt(st_->s.ground_cover, at, 0.0)), std::nullopt,
                                  std::atan(std::hypot(ground.dn, ground.de)) * 180.0 / kPi};
      if (buildings != nullptr) result.came_down->room = hit ? 0.0 : buildings->room(at, 200.0);
    }
  }
  result.wave_offs = st_->mission.waveOffs();
  result.deck_broadcast_drops = st_->deck_broadcast_drops;
  result.deck_glare_misses = st_->deck_glare_misses;
  result.deck_fixes_refused = st_->deck_fixes_refused;
  result.battery_on_return = st_->battery;
  if (st_->ship) {
    const Vec2 true_rel = st_->vehicle.truth().p.head<2>() - st_->ship->at(result.end_time).position;
    const Vec2 est_rel = st_->nav->state().p.head<2>() - st_->last_deck_pos;
    result.deck_relative_error = (est_rel - true_rel).norm();
  }
  result.load = st_->vehicle.slungLoad();
  result.max_swing = st_->max_swing;
  result.release_swing = st_->release_swing;
  result.events = st_->mission.events();
  result.events.insert(result.events.end(), st_->events.begin(), st_->events.end());
  std::stable_sort(result.events.begin(), result.events.end(), [](const Event& a, const Event& b) { return a.t < b.t; });
  return result;
}

RunResult runScenario(const Scenario& s, std::uint64_t seed, std::ostream* csv, std::ostream* log, std::ostream* environment,
                      std::vector<FlightSample>* samples) {
  AgentSim agent(s, seed, csv, log);
  agent.setEnvironmentLog(environment);
  agent.recordSamples(samples);
  while (agent.step()) {
  }
  return agent.result();
}

}  // namespace kestrel
