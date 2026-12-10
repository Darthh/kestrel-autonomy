#pragma once

#include <memory>
#include <string>
#include <vector>

#include "kestrel/bt.hpp"
#include "kestrel/nav.hpp"
#include "kestrel/scenario.hpp"

namespace kestrel {

struct Event {
  double t = 0.0;
  std::string kind;
  std::string detail;
};

enum class GuidanceMode { Idle, Goto, Land };
const char* toString(GuidanceMode mode);

struct Guidance {
  GuidanceMode mode = GuidanceMode::Idle;
  Vec3 target = Vec3::Zero();
};

// What the autonomy can see on a tick. It never sees the truth.
struct MissionInputs {
  double t = 0.0;
  NavState nav;
  Mat3 pos_cov = Mat3::Identity();
  bool link_ok = true;
  double battery = 100.0;  // %
  bool imu_ok = true;      // false once the IMU fault detector trips
  double height_agl = 0.0;  // m, smoothed laser altimeter (height above the ground below)
};

// Mission autonomy: a behavior tree that flies a lawnmower survey and decides when to
// abandon it, plus the cascaded position/velocity controller that turns its guidance
// into an acceleration command.
//
//   Root (reactive fallback)
//   |- EmergencyLand: EmergencyRequired (critical battery or IMU fault) -> LandInPlace
//   |- ReturnToHome:  RthRequired -> FlyHome -> Land
//   `- Mission:       Takeoff -> Survey -> FlyHome -> Land
//
// RthRequired latches the first reason it sees: geofence, nav_degraded, link_lost,
// battery_low.
class Mission {
 public:
  explicit Mission(const Scenario& scenario);
  Mission(const Mission&) = delete;  // tree callbacks capture `this`, so no copies or moves
  Mission& operator=(const Mission&) = delete;

  void tick(const MissionInputs& in);  // 10 Hz
  Vec3 accelCommand(const NavState& nav) const;  // uses the latest height above ground for landing

  bool finished() const { return finished_; }
  const std::string& outcome() const { return outcome_; }  // completed | rth:<reason> | emergency_land
  const std::string& activePath() const { return path_; }
  const Guidance& guidance() const { return guidance_; }
  const std::vector<Event>& events() const { return events_; }
  const std::vector<Vec3>& waypoints() const { return waypoints_; }

  // Horizontal 1-sigma position uncertainty, m.
  static double horizontalSigma(const Mat3& pos_cov);

 private:
  bool rthRequired();
  bool geofenceAtRisk() const;
  double returnCost() const;
  bool reached(const Vec3& target, double tolerance) const;
  bool landedFor(double seconds);
  bt::Status flyTo(const Vec3& target, double tolerance, bool entering);
  bt::Status land(const Vec3& target, bool entering);
  void log(std::string kind, std::string detail = "");

  Scenario s_;
  Vec3 home_ = Vec3::Zero();
  std::vector<Vec3> waypoints_;
  std::size_t next_wp_ = 0;
  std::unique_ptr<bt::Node> root_;

  MissionInputs in_;
  Guidance guidance_;
  double last_link_ = 0.0;
  double still_since_ = -1.0;
  bool airborne_ = false;
  bool survey_done_ = false;
  bool emergency_ = false;
  std::string rth_reason_;
  bool finished_ = false;
  std::string outcome_ = "timeout";
  std::string path_;
  std::vector<Event> events_;
};

}  // namespace kestrel
