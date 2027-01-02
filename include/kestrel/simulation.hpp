#pragma once

#include <cstdint>
#include <memory>
#include <functional>
#include <optional>
#include <ostream>
#include <string>
#include <vector>

#include "kestrel/avoidance.hpp"
#include "kestrel/jamming.hpp"
#include "kestrel/landing_target.hpp"
#include "kestrel/mission.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/perception.hpp"
#include "kestrel/safety.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/vehicle.hpp"
#include "kestrel/visual_odometry.hpp"

namespace kestrel {

// What a drone came down on, from the truth.
struct CameDown {
  std::string on;              // open | road | people | water (from ground_cover) | building
  std::optional<double> room;  // m to the nearest building, at most 200; none in a scenario without buildings
  double slope_deg = 0.0;
};

// One camera frame of camera_flight, and what came of it, beside the truth.
struct UwbCounts {
  int attempted = 0, dropped = 0, blocked = 0, fused = 0;
};

struct CameraLook {
  int moving_used = 0, moving_rejected = 0;
  double t = 0.0;
  int tracks = 0, used = 0;                 // corners followed from the frame before, and those that fit one motion
  std::optional<Vec3> v;                    // m/s, body frame, the velocity they gave
  Vec3 sigma = Vec3::Zero(), true_v = Vec3::Zero();
  double water = 0.0;                       // share of the picture
  double turn = 0.0;                        // rad/s, the airframe's
  bool map_tried = false;
  std::optional<Vec2> map_error;            // m, north and east, when the map gave a fix
};

// Counts for the optional timing_model packet stream (VO).
struct PacketCounts {
  int delivered = 0, dropped = 0, duplicated = 0, late = 0, expired = 0;
};

struct RunResult {
  std::string outcome;  // completed | rth:<reason> | emergency_land | timeout | diverged
  std::string filter;
  double end_time = 0.0;
  std::vector<Event> events;  // mission, sensor and integrity events, in time order
  std::vector<Vec3> waypoints;
  Vec3 final_position = Vec3::Zero();  // truth, where the run ended
  std::optional<double> landing_error;  // horizontal distance to home after a confirmed landing
  std::optional<CameDown> came_down;    // none while it is still in the air, or from a ship
  int safety_overrides = 0;
  std::vector<Vec2> sar_targets;  // truth
  std::vector<Track> sar_tracks;  // confirmed optical tracks
  std::vector<Track> sar_thermal_tracks;  // independent detector with the same navigation estimate
  bool ship = false;
  Touchdown touchdown;            // the last touchdown (ship scenarios report it)
  int wave_offs = 0;
  double deck_relative_error = -1.0;  // m, believed vs true deck-relative horizontal offset (< 0: not a ship run)
  int deck_broadcast_drops = 0, deck_glare_misses = 0, deck_fixes_refused = 0;
  double battery_on_return = -1.0;    // %, usable battery at end of run (< 0: unset)
  SlungLoad load;              // a slung load's final state (mass 0: none)
  double max_swing = 0.0;      // rad, worst cable angle in flight while carrying
  double release_swing = -1.0; // rad, at the release; < 0: never released
  UwbCounts uwb;
  std::vector<CameraLook> camera;  // camera_flight: every frame
  PacketCounts vo_packets;         // populated when timing_model is enabled
  std::optional<FoundJammer> jammer;  // gps_jammers_known = 0: where the drone believes the jammer to be, at the end
};

// One 10 Hz sample of a flight, truth beside estimate: what a run is scored from (scoring.hpp).
struct FlightSample {
  double t = 0.0;
  Vec3 p = Vec3::Zero(), est_p = Vec3::Zero();
  Mat3 cov = Mat3::Identity();  // of est_p
  double yaw = 0.0, est_yaw = 0.0;
  Vec2 wind = Vec2::Zero(), est_wind = Vec2::Zero();
  double battery = 100.0;
  bool gps = true, gps_used = true;
};

// When each aid last corrected the estimate, s (< 0: never), and why the map camera's last picture did not.
struct Aids {
  double gps = -1.0, uwb = -1.0;
  double vo = -1.0, flow = -1.0, terrain = -1.0, terrain_tried = -1.0, map = -1.0;
  std::string map_reason;
};

// What a ground station shows for one vehicle, besides its state.
struct AgentStatus {
  bool gps = true, vo = true, link = true, gps_used = true, safety = false, avoiding = false, wing = false;
  double spoof = 0.0;  // spoofing CUSUM statistic
  bool gps_checked = true;  // false while a spoofed GPS could lead the vehicle far off unnoticed
  Vec3 accel = Vec3::Zero(), gyro = Vec3::Zero();  // most recent simulated IMU sample
  bool imu_ok = true, mag_ok = true, baro_ok = true;
  TargetSighting target;  // the precision-landing camera's latest sighting
  double target_t = -1.0;  // s, when it was taken (< 0: none yet)
  Aids aids;
  double height = 0.0;  // m above the ground, by the altimeter
  double jamming_db = 0.0;  // gnss_jamming: how far the receiver's noise is above its usual level, as it measures it
  int satellites = -1;      // and how many satellites it follows (< 0: not modelled)
};

// One echo of the spinning lidar.
struct LidarReturn {
  Vec3 p = Vec3::Zero();  // m, in the lidar's frame (forward, right, down) when the beam was fired
  double t = 0.0;         // s, from the end of the turn: never above zero
  int ring = 0;           // 0 is the lowest beam
};

// What the sensors measured, before any filter has seen it: for a recorder (sensor_recorder.hpp) or for another
// navigation program (ros2/). Never the truth. Times are seconds of the flight.
struct SensorTap {
  std::function<void(double, const ImuSample&)> imu;                 // the middle of the interval that the sample is the mean of
  std::function<void(double, const Vec3&)> velocity;                // camera velocity in body coordinates at device time
  std::function<void(double, const GreyImage&)> frame;               // camera_flight: when the middle row is exposed
  std::function<void(double, const std::vector<LidarReturn>&)> turn;  // onboard_map or lidar_odometry: the end of the turn
};

class RadarAltimeter;
class CameraNav;

// The limits a scenario sets for the safety monitor.
SafetyLimits safetyLimits(const Scenario& s);

// One simulated vehicle and its whole stack, advanced one IMU step at a time. runScenario
// drives one; the swarm runner drives several in lockstep and assigns their tasks.
class AgentSim {
 public:
  // telemetry: 10 Hz CSV; log: the same rows as a binary log (telemetry_log.hpp).
  // A rescue fleet shares one scene but each aircraft keeps its own sensor noise streams.
  AgentSim(const Scenario& scenario, std::uint64_t seed, std::ostream* telemetry = nullptr, std::ostream* log = nullptr,
           std::optional<std::uint64_t> scene_seed = std::nullopt);
  ~AgentSim();
  // A deep copy of the whole run at this step (a checkpoint): stepped on, it flies exactly as
  // the original would. Throws std::logic_error if a plug-in skill cannot be copied.
  AgentSim(const AgentSim& other);
  AgentSim& operator=(const AgentSim&) = delete;

  // Renderer only. The navigation filter receives just the resulting body velocity.
  using Camera = std::function<std::optional<Vec3>(double, const TruthState&, double)>;
  void setCamera(Camera camera);
  void enableVio();
  const NavFilter* vio() const;
  int vioUpdates() const;
  void setEnvironmentLog(std::ostream* output);
  void setGnssLog(std::ostream* output);  // scoring only: per-satellite visibility rows
  void setLidarLog(std::ostream* output); // scoring/analysis: per-firing ring, rel_time, range, valid
  // Start at t=0 and refresh at least twice a second. Guidance never falls back to the built-in estimator.
  void externalEstimate(double stamp, const NavState& estimate, double sigma, bool healthy);
  void setSensorTap(SensorTap tap);       // changes nothing about the flight; a copy of the run has none
  void recordSamples(std::vector<FlightSample>* samples);  // appended to at 10 Hz, as the telemetry is
  bool step();  // false once the run is over: mission finished, diverged or out of time
  void launchAt(double t);  // before the first step: the scenario's clock already reads t
  double time() const;
  bool done() const;
  Mission& mission();
  const Mission& mission() const;
  const NavFilter& navigation() const;
  const TruthState& truth() const;
  const Terrain& terrain() const;
  double battery() const;
  DeckState deck() const;
  const std::vector<Event>& sensorEvents() const;  // the vehicle's own events, beside mission().events()
  std::string outcome() const;
  RunResult result() const;

  // Mid-flight changes to the scenario's event lists (windows, zones, jammers, wind); the
  // home pad is kept. Used by the live ground station.
  void updateScenario(const Scenario& scenario);
  const Scenario& scenario() const;
  bool fuseVisualFix(const Vec2& position, double sigma);
  // A measured range to a neighbour at its estimated position. Fused if it passes the gate.
  bool fuseRange(const Vec3& anchor, const Mat3& anchor_cov, double range, double sigma);
  // gps_jammers_known = 0: how loud this vehicle has heard the jamming since the last call, for the others; and what one of them heard.
  std::vector<JamReading> takeJamReadings();
  void hearJamming(const JamReading& reading);
  const std::optional<FoundJammer>& foundJammer() const;
  // The latest position beacons heard from other vehicles, for collision avoidance.
  void setNeighbours(std::vector<Neighbour> neighbours);
  // Where the other rotor-borne vehicles are (truth), for their downwash on this one.
  void setRotorWakes(const std::vector<Vec3>& others);
  AgentStatus status() const;
  const CameraNav* cameraNav() const;  // none without camera_flight
  const RadarAltimeter* radar() const;  // none without radar_altimeter
  const Buildings* mapped() const;      // onboard_map: the buildings it flies by, or none until its lidar has found something

 private:
  struct State;
  std::unique_ptr<State> st_;
};

// Closed-loop run: truth vehicle -> sensors (with faults and attacks) -> navigation filter
// (+ integrity monitors, terrain matching) -> behavior tree -> controller -> truth vehicle.
// The autonomy only ever sees the filter's estimate. Writes 10 Hz telemetry as CSV when
// `telemetry` is not null, and a binary log (telemetry_log.hpp) when `log` is not null. Same
// scenario and seed, same run.
RunResult runScenario(const Scenario& scenario, std::uint64_t seed, std::ostream* telemetry = nullptr,
                      std::ostream* log = nullptr, std::ostream* environment = nullptr,
                      std::vector<FlightSample>* samples = nullptr);

}  // namespace kestrel
