#pragma once

#include <array>

#include <limits>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/autonomy_api.hpp"
#include "kestrel/bt.hpp"
#include "kestrel/deep_ptr.hpp"
#include "kestrel/nav.hpp"
#include "kestrel/planner.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/trajectory.hpp"
#include "kestrel/ship.hpp"
#include "kestrel/terrain.hpp"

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
  Vec3 velocity = Vec3::Zero();  // the target's own velocity (a moving deck), fed forward
  // Start of a survey lane ending at target, which a wing follows as a line. NaN: fly at target.
  Vec3 origin = Vec3::Constant(std::numeric_limits<double>::quiet_NaN());
  Vec3 accel = Vec3::Zero();  // a trajectory's acceleration, fed forward
  double pass = -1.0;         // m/s to pass the target at, on the line from origin; below 0: fly at the target and stop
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
  double safety_blocked = 0.0;  // s the runtime safety monitor has been overriding the tree
  bool deck_valid = false;  // a deck-state broadcast from the ship arrived this tick
  DeckState deck;
  bool motor_ok = true;  // false once a rotor has failed (ESC telemetry)
  bool carrying = false;  // a slung load is on the hook
  Vec3 load_offset = Vec3::Zero();  // where it hangs relative to the vehicle, NED (cable-angle sensor)
  bool target_valid = false;  // the precision-landing camera is tracking the marker on the landing spot
  Vec2 target_offset = Vec2::Zero();    // m, from the vehicle to the spot: north, east
  Vec2 target_velocity = Vec2::Zero();  // m/s, the spot's
  bool gps_aiding = true, vo_aiding = true;
};

// Mission autonomy: a behavior tree that flies a lawnmower survey and decides when to
// abandon it, plus the cascaded position/velocity controller that turns its guidance
// into an acceleration command.
//
//   Root (reactive fallback)
//   |- EmergencyLand: EmergencyRequired (critical battery, IMU fault or motor failure) -> LandInPlace
//   |                 (with safe_landing, on the best ground the failure leaves time to reach)
//   |- ReturnToHome:  RthRequired -> FlyHome -> Land
//   `- Mission:       Takeoff -> Survey -> FlyHome -> Land
//
// RthRequired latches the first reason it sees: geofence, nav_degraded, link_lost,
// safety_blocked, battery_low.
//
// Every leg is routed around active no-fly zones (A*, re-planned when a zone appears), and
// waypoints inside a zone are skipped. Transit legs (to the survey, between rows, home) also
// weigh known GPS jammers: they go around one when the detour costs less than the jamming. With a
// surveyed city (setMap) legs are routed in 3-D, between, round or over the buildings. A VTOL airframe takes off and lands in hover and flies
// legs longer than 150 m as a fixed wing, with transitions in between.
//
// From a ship, "home" is the landing spot on its moving deck, as the ship last broadcast it
// (dead-reckoned when the link is down). Recovery holds above the deck matching its velocity,
// starts the final descent only when the predicted deck motion stays quiet for the whole
// descent (deck_window), and waves off and climbs back if the deck moves more than predicted.
// While a precision-landing camera tracks the marker on the spot (pad or deck), the hold and the
// descent steer onto the spot relative to the vehicle instead, falling back when it is lost.
class Mission {
 public:
  explicit Mission(const Scenario& scenario);
  // A copy (a sim checkpoint) takes every member over, and builds its own behavior tree on
  // first use, since the tree's callbacks capture the mission they were built for.
  Mission(const Mission&) = default;
  Mission& operator=(const Mission&) = delete;

  void tick(const MissionInputs& in);  // 10 Hz
  // The ground and buildings the drone knows of, for routes in 3-D. In flight, a route that the new
  // map blocks is planned again.
  void setMap(std::shared_ptr<const Terrain> map);
  // safe_landing: the ground and buildings to choose an emergency landing spot on. setMap brings what is found later.
  void setLandingMap(std::shared_ptr<const Terrain> ground) { ground_ = std::move(ground); }
  // Terrain following. From here on every height the mission flies, plans and compares is above
  // FollowSurface instead of the launch datum: inside, that surface is the ground, and flat. Heights
  // that go in and out (estimate, steering, route) are converted at the edge.
  void followTerrain(const Terrain& ground);
  Vec3 inNed(const Vec3& p) const { return follow_ ? Vec3(p.x(), p.y(), p.z() - follow_->height(p.head<2>())) : p; }
  // Uses the latest height above ground for landing. t (now) carries a landing target the
  // precision-landing camera tracks forward along its velocity from the last tick.
  Vec3 accelCommand(const NavState& nav, double t = -1.0) const;

  bool finished() const { return finished_; }
  const std::string& outcome() const { return outcome_; }  // completed | rth:<reason> | emergency_land
  const std::string& activePath() const { return path_; }
  const bt::Node& tree() const { return root(); }
  const Guidance& guidance() const { return guidance_; }
  const std::vector<Vec3>& route() const { return route_; }  // detour points still ahead, before the goal
  const Vec3& routeEnd() const { return route_end_; }
  const std::vector<Event>& events() const { return events_; }
  const std::vector<Vec3>& waypoints() const { return waypoints_; }
  bool airborne() const { return airborne_; }
  // Flying a leg in hover flight: the only time collision avoidance steers the vehicle.
  bool givesWay() const { return airborne_ && !wing_ && guidance_.mode == GuidanceMode::Goto; }
  // Swarm use: replace the remaining survey plan, and say when no more tasks will come.
  // `transit[i]` marks the leg into waypoint i as a transit leg; by default every second one
  // (0, 2, 4, ...) is, as in a list of row entries and exits.
  void setWaypoints(std::vector<Vec3> waypoints, std::vector<char> transit = {});
  // Mid-flight changes to the scenario's event lists (zones, jammers); the home pad is kept. Throws
  // std::invalid_argument, and changes nothing, for what cannot change in the air.
  void updateScenario(const Scenario& scenario);
  // gps_jammers_known = 0: the jammers that the drones have found themselves so far. Routes go round them as round known ones.
  void setFoundJammers(std::vector<Zone> jammers);
  void closeSurvey() { survey_closed_ = true; }
  // Someone else has flown the aircraft: carry on from wherever it is now, on new routes, back to the pad or the
  // last waypoint if it was already landing there. Waypoints done, a return and an emergency stand, and so does
  // the clock, which the times of zones and jammers go by.
  void resume();

  // Live control in place of the mission leg, for rotorcraft in the air. The battery, link, fence
  // and fault rules, the planner and the safety monitor stay in force.
  struct Steer {
    bool to_position = false;
    Vec3 position = Vec3::Zero();  // NED, routed like any leg
    Vec3 velocity = Vec3::Zero();  // m/s NED: flown as it is, or on the way through a position
    bool stays = false;            // stands until replaced; otherwise it must be repeated every second
  };
  void steer(const Steer& s);  // capped at the cruise speed and the climb rate
  void release();              // back to the plan
  bool steerable() const;      // on the mission leg in the air, with no return or landing under way
  bool allows(const Vec3& position) const;  // inside the fence and clear of the no-fly zones
  bool steered() const { return steered_ && steerable(); }
  std::size_t nextWaypoint() const { return next_wp_; }
  bool skipped(std::size_t waypoint) const { return skipped_[waypoint] != 0; }  // passed over: in a closed area, or by a building
  // On its way home or down, for whatever reason but a finished survey.
  bool landing() const { return land_requested_ || emergency_; }  // here, and not to be called off
  bool returning() const { return !rth_reason_.empty() || commanded_return_ || land_requested_ || emergency_; }
  bool wingMode() const { return wing_; }
  int waveOffs() const { return wave_offs_; }
  bool releaseRequested() const { return release_; }  // a skill asked to drop the slung load

  // Horizontal 1-sigma position uncertainty, m.
  static double horizontalSigma(const Mat3& pos_cov);

  // What a contingency policy sees, refreshed once a second: bias, battery margin over the
  // return cost (per 20 %), sigma over its limit, sigma growth over 10 s (per 5 m), share of
  // the survey left, and battery margin to finish the survey and then return (per 20 %).
  static constexpr int kContingencyFeatures = 6;
  const std::array<double, kContingencyFeatures>& contingencyFeatures() const { return features_; }
  // An outside decision (contingency = external) to stop the survey and go home.
  void requestReturn(const std::string& why);
  // Ground-station commands (kestrel_mavlink --autopilot), in any contingency mode: fly home and
  // land (outcome rth:operator), or land where it is (outcome landed).
  void commandReturn();
  void commandLand();

 private:
  bool rthRequired();
  bool geofenceAtRisk() const;
  double returnCost() const;
  double finishCost() const;
  double legCost(double length) const;  // battery % to cruise `length` metres and land
  void updateFeatures();
  bool learnedReturn();
  bool reached(const Vec3& target, double tolerance) const;
  double wingAccept() const;  // m: waypoint reached, hovering, turning onto the next leg or on the wing
  bool route_gps_ = true, route_vo_ = true;
  bool planRoute(const Vec3& goal, bool transit);  // false: no way there
  std::vector<Zone> knownJammers(bool transit) const;
  std::vector<char> activeZones() const;  // one flag each
  double zoneMargin() const;
  double mapMargin() const;  // m kept from the ground and buildings
  double sightSpeed() const;  // m/s from which it can stop within what the mapping lidar sees
  bool routeBlocked() const;  // by a building the map did not have when the route was planned
  void updateFlightMode();
  Vec3 wingCommand(const NavState& nav) const;
  bool landedFor(double seconds);
  bt::Status flyTo(const Vec3& target, double tolerance, bool entering, bool transit = true,
                   const Vec3& velocity = Vec3::Zero(), bool moving_home = false);
  bt::Status land(const Vec3& target, bool entering, bool precise = false);
  bt::Status recover(bool entering);  // land on the ship's deck
  bt::Status emergencyLand(bool entering);
  void chooseLanding();       // sets divert_ and spot_, or neither
  double divertTime() const;  // s of flight the failure leaves, 0: come straight down
  double weight() const;      // with its payload, as a multiple of the empty weight
  bt::Status runSkill();              // hand the mission leg to a plug-in skill
  bt::Status flySteered();
  // trajectory = minsnap: one minimum-snap trajectory through the rest of the survey,
  // tracked with feed-forward, when there are no zones, jammers or buildings to route around.
  bool usesTrajectory() const;
  bt::Status followTrajectory(bool entering);
  // trajectory = flythrough: along the line of each leg, at the speed its corner can be turned at.
  bool fliesThrough() const;
  void setHoverHeight();
  bool detours() const;  // a leg may bend round something, so the lines between waypoints are not the path
  Vec3 legStart(std::size_t i) const;       // of the leg that ends at waypoint i
  double passSpeed(std::size_t i) const;  // m/s
  DeckState deckNow() const;          // the last broadcast, dead-reckoned to now
  Vec3 homeNow() const;               // the pad, or the deck's landing spot
  void log(std::string kind, std::string detail = "");
  void buildTree();
  bt::Node& root() const;

  Scenario s_;
  Vec3 home_ = Vec3::Zero();
  std::vector<Vec3> waypoints_;
  std::vector<char> skipped_;  // for each waypoint
  std::vector<char> transit_;
  std::size_t next_wp_ = 0;
  Vec3 plan_start_ = Vec3::Zero();  // where the leg to the first waypoint starts
  // The tree's callbacks capture `this`, so a copy keeps only the original's progress until
  // root() builds its own tree and restores it.
  struct Tree {
    std::unique_ptr<bt::Node> root;
    std::vector<bt::NodeState> saved;
    Tree() = default;
    Tree(const Tree& other) : saved(other.saved) {
      if (other.root) other.root->saveState(saved);
    }
    Tree(Tree&&) = default;
    Tree& operator=(const Tree&) = delete;
    Tree& operator=(Tree&&) = default;
    ~Tree() = default;
  };
  mutable Tree tree_;
  std::array<double, 2> fly_home_height_{};  // return height latched by each FlyHome node
  std::vector<Zone> zones_;
  std::vector<Vec3> route_;  // detour points to the current goal
  Vec3 route_goal_ = Vec3::Constant(std::numeric_limits<double>::quiet_NaN());
  Vec3 route_end_ = Vec3::Zero();  // where it is flown to: the goal, or above what stands there
  double route_margin_ = 0.0;      // mapMargin() when the route was planned
  double route_t_ = 0.0;           // and the time
  bool map_changed_ = false;       // since the route was last checked against it
  bool routing_to_deck_ = false;
  std::vector<char> zones_planned_;  // which were active when the route was planned
  bool zones_moved_ = false;  // a zone changed since (updateScenario): replan quietly
  bool vtol_ = false, wing_ = false, transitioning_ = false, back_transition_ = false;
  double hover_height_ = 0.0;  // m: takeoff and landing height; a high-flying VTOL climbs the rest on the wing
  mutable int turn_dir_ = 0;  // direction chosen for a turn toward a target behind
  mutable double circling_since_ = -1.0;
  mutable bool opening_ = false;  // wing flight: flying on to open the distance to a waypoint inside the turn
  bool slowing_ = false;      // wing flight: slowing to transition speed before pitching up to hover

  MissionInputs in_;
  Guidance guidance_;
  double last_link_ = 0.0;
  double still_since_ = -1.0;
  bool airborne_ = false;  // reached survey altitude
  bool flying_ = false;    // left the pad (climbing or airborne) and not yet landed
  bool survey_done_ = false;
  bool external_tasks_ = false;  // waypoints come from a task allocator
  bool survey_closed_ = false;
  bool emergency_ = false;
  std::string rth_reason_;
  bool finished_ = false;
  std::string outcome_ = "timeout";
  std::string path_;
  std::vector<Event> events_;
  std::array<double, kContingencyFeatures> features_{};
  std::array<double, 11> sigma_ring_{};  // the last 11 seconds of horizontal sigma, one per second
  std::size_t sigma_count_ = 0;
  double next_feature_t_ = 0.0;
  std::string requested_;  // pending outside return request
  bool commanded_return_ = false;
  bool land_requested_ = false;  // by a ground station, or mission_end = land after the last waypoint
  bool holding_ = false;         // mission_end = hold, at the last waypoint
  DeepPtr<api::Skill> skill_;
  Vec3 fromNed(const Vec3& p) const { return follow_ ? Vec3(p.x(), p.y(), p.z() + follow_->height(p.head<2>())) : p; }
  void toFollowed(NavState& nav) const;
  double slopeSpeed(const Vec2& p, const Vec2& along) const;  // m/s that a rotorcraft can climb or descend this ground at
  std::shared_ptr<const FollowSurface> follow_;  // or none: heights are above the launch datum
  std::shared_ptr<const Terrain> map_;
  std::string skill_status_;
  std::shared_ptr<const Terrain> ground_;  // to choose a landing spot on, or none
  enum class Divert { No, Across, Down } divert_ = Divert::No;  // to above the chosen spot, then down to the approach height
  Vec3 spot_ = Vec3::Zero();               // where that takes it
  double divert_from_ = 0.0;               // since when
  double approach_ = 0.0;                  // m above the spot, where the final descent starts
  double descend_from_ = 0.0;              // the height (down) that going down to it began at
  bool ship_ = false;
  DeckPredictor predictor_;
  DeckState deck_;
  bool deck_known_ = false;
  bool descending_ = false;   // recovery: in the final descent rather than holding above the deck
  bool deck_waiting_ = false;
  int wave_offs_ = 0;
  bool release_ = false;
  Steer steer_;
  bool steered_ = false, steer_new_ = false;
  double steer_t_ = 0.0;            // when the last one arrived
  Vec3 steer_at_ = Vec3::Zero();    // where a velocity has carried the reference
  MinSnapTrajectory traj_;
  std::size_t traj_first_ = 0;  // the waypoint the trajectory's second point is
  double traj_t_ = 0.0;         // s along it
  double traj_last_ = 0.0;      // mission time of the last update
};

}  // namespace kestrel
