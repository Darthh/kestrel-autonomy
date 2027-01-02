#include "kestrel/mission.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <stdexcept>
#include <utility>

#include "kestrel/landing_spot.hpp"
#include "kestrel/route3d.hpp"

namespace kestrel {
namespace {

constexpr double kPosGain = 0.5;        // 1/s, position error -> velocity setpoint
constexpr double kVelGain = 1.8;        // 1/s, velocity error -> acceleration
constexpr double kMaxAccelH = 4.0;      // m/s^2
constexpr double kMaxAccelV = 3.0;      // m/s^2
constexpr double kFollowSlope = 0.6;    // the steepest ground followed, 31 degrees
constexpr double kAcceptRadius = 4.0;   // m, waypoint reached
// trajectory = flythrough
constexpr double kCornerCut = 0.3;      // m a corner's speed lets the turn pass inside it, were it perfectly timed
constexpr double kTurnAhead = 1.0;      // s of travel before a corner that the turn starts
constexpr double kLineLead = 0.3;       // s, about the lag of the motors and the attitude
constexpr double kLineGain = 1.2;       // 1/s, distance off the line -> speed back onto it
constexpr double kFenceBuffer = 15.0;   // m, kept clear of the fence on top of 3-sigma and braking
constexpr double kRouteAccept = 6.0;    // m, detour point passed
constexpr double kCityAccept = 4.0;     // m, the same among buildings, where a cut corner may be a real one
constexpr double kCityBrake = 2.0;      // m/s^2, planned braking there: half of what the safety monitor assumes
constexpr double kSteerTimeout = 1.0;   // s without a repeat before live control is lost
constexpr double kSteerLeash = 3.0;     // m a velocity's reference may run ahead
constexpr double kHeld = 2.0;           // s of safety overrides among buildings before planning again
constexpr double kRecheck = 1.0;        // s at least between plans for obstacles that turn up on the map
constexpr double kMarginGrowth = 3.0;   // m: a route planned with this much less margin than is now needed is stale
constexpr double kZoneMargin = 10.0;    // m kept from no-fly zones, on top of 3-sigma
constexpr double kSafetyBlockedLimit = 15.0;  // s of safety overrides before giving up and going home
constexpr double kWingAccept = 35.0;    // m, waypoint reached in wing flight
constexpr double kWingMinLeg = 150.0;   // m, legs longer than this are flown as a fixed wing
constexpr double kBackTransition = 160.0;  // m from the landing point to start slowing to hover
// Wing and hover meet at this speed whatever the cruise: a faster aircraft accelerates the rest
// of the way on the wing, and slows on the wing before pitching up to hover. (Above about 20 m/s
// in hover, rotor drag and attitude chase each other and the airframe spins.)
constexpr double kTransitionSpeed = 18.0;  // m/s
// m: a wing turning wider follows lanes as lines and teardrops onto waypoints. Tighter turns
// stay within a turn of the lane while chasing its end, as the V-BAT always has.
constexpr double kWideTurn = 300.0;
// A VTOL cruising above kHoverClimbMax climbs in hover only to kWingClimbFrom and the rest on
// the wing, and comes home on the wing down to that height before slowing to hover.
constexpr double kHoverClimbMax = 500.0;  // m
constexpr double kWingClimbFrom = 150.0;  // m
constexpr double kLevelBand = 30.0;       // m from the goal height that counts as level
// Emergency landing with safe_landing: s that each failure leaves for reaching better ground.
constexpr double kDivertBattery = 30.0;
constexpr double kDivertMotor = 20.0;
constexpr double kDivertImu = 10.0;      // attitude is no longer certain, so only to get off a roof, water or a steep slope
constexpr double kSpareThrust = 1.3;     // times the weight: with less thrust left, a failed rotor means straight down
constexpr double kEmptyBattery = 1.0;    // %, not planned with
constexpr double kDivertFloor = 5.0;     // m above the ground: lower than this it comes straight down
constexpr double kApproach = 12.0;       // m above the spot, where the final descent starts
constexpr double kSpotAccept = 2.0;      // m
constexpr double kCoast = 1.5;           // s of travel before it has turned round or stopped
constexpr int kSpotTries = 6;            // routes planned before giving up
// Ship recovery
constexpr double kDeckHold = 10.0;      // m above the deck to hold while waiting for a quiet spell
constexpr double kDeckFast = 2.0;       // m/s descent (relative to the deck) above kDeckSlowBelow
constexpr double kDeckSlow = 1.0;       // m/s final descent
constexpr double kDeckSlowBelow = 2.5;  // m
constexpr double kDescentTime = 7.0;    // s from the hold to touchdown, with margin
constexpr double kMaxRoll = 5.0 * kPi / 180.0, kMaxPitch = 2.5 * kPi / 180.0, kMaxHeaveRate = 1.0;  // a quiet deck
constexpr double kWaveOffMargin = 1.5;  // wave off when the deck is predicted to exceed a limit by this factor
constexpr double kWaveOffBelow = 1.5;   // m: below this, committed

void limitHorizontal(Vec3& v, double max_norm) {
  const double n = std::hypot(v.x(), v.y());
  if (n > max_norm) {
    v.x() *= max_norm / n;
    v.y() *= max_norm / n;
  }
}

std::string fmt(double x) {
  char buf[32];
  std::snprintf(buf, sizeof buf, "%.1f", x);
  return buf;
}

}  // namespace

const char* toString(GuidanceMode mode) {
  switch (mode) {
    case GuidanceMode::Idle: return "idle";
    case GuidanceMode::Goto: return "goto";
    case GuidanceMode::Land: return "land";
  }
  return "unknown";
}

double Mission::horizontalSigma(const Mat3& pos_cov) { return std::sqrt(pos_cov(0, 0) + pos_cov(1, 1)); }

Mission::Mission(const Scenario& scenario)
    : s_(scenario), home_(scenario.home[0], scenario.home[1], 0.0), zones_(scenario.no_fly_zones),
      vtol_(scenario.airframe == "vtol" || scenario.airframe == "tailsitter"),
      external_tasks_(scenario.agents > 1 || scenario.mission_type == "track"), ship_(scenario.ship) {
  if (!s_.gps_jammers_known) s_.gps_jammers.clear();
  // Lawnmower rows run north-south at fixed east offsets, alternating direction.
  const std::vector<Lane> lanes = surveyLanes(s_);
  for (std::size_t r = 0; r < lanes.size(); ++r) {
    const bool forward = r % 2 == 0;
    waypoints_.push_back(forward ? lanes[r].a : lanes[r].b);
    waypoints_.push_back(forward ? lanes[r].b : lanes[r].a);
  }
  if (external_tasks_) waypoints_.clear();  // a task allocator assigns lanes later
  if (!s_.skill.empty()) {
    skill_ = api::makeSkill(s_.skill, s_.skill_args);
    waypoints_.clear();  // the skill decides where to fly
  }
  std::vector<char> transit;  // empty: every second leg, as between lanes
  if (!s_.waypoints.empty()) {
    waypoints_ = s_.waypoints;
    transit.assign(waypoints_.size(), 1);  // legs between points, not lanes to follow as lines
  }
  setWaypoints(waypoints_, transit);

  setHoverHeight();
  buildTree();
}

void Mission::setHoverHeight() {
  // Stagger transition heights too. The first wing in an all-wing fleet
  // uses the solo transition height. In a mixed fleet reserve it for rotors.
  const bool rotors = std::find(s_.airframes.begin(), s_.airframes.end(), "multirotor") != s_.airframes.end();
  const double offset = std::max(0.0, s_.wing_band - (rotors ? 0.0 : Scenario::kWingBand));
  hover_height_ = vtol_ && (s_.altitude > kHoverClimbMax || s_.wing_band > 0.0)
                      ? std::min(s_.altitude, kWingClimbFrom + offset)
                      : s_.altitude;
}

bt::Node& Mission::root() const {
  if (!tree_.root) {
    // A copy: build this mission's own tree (the callbacks capture `this`), then carry on from
    // the original's progress. Only tree_, which is mutable, changes.
    const_cast<Mission*>(this)->buildTree();
    std::size_t next = 0;
    tree_.root->restoreState(tree_.saved, next);
    tree_.saved.clear();
  }
  return *tree_.root;
}

void Mission::buildTree() {
  using bt::Action;
  using bt::Condition;
  using bt::Status;

  auto emergency_required = std::make_unique<Condition>("EmergencyRequired", [this] {
    if (!emergency_ && flying_ && !in_.imu_ok) {
      emergency_ = true;
      log("emergency", "imu_fault: a gyro or accelerometer axis is stuck");
    } else if (!emergency_ && flying_ && !in_.motor_ok) {
      emergency_ = true;
      log("emergency", "motor_failure: a rotor has lost thrust");
    } else if (!emergency_ && flying_ && in_.battery < s_.battery_critical) {
      emergency_ = true;
      log("emergency", "battery_critical: " + fmt(in_.battery) + "%");
    }
    return emergency_ || (flying_ && land_requested_);
  });
  auto takeoff = std::make_unique<Action>("Takeoff", [this](bool entering) {
    if (airborne_) return Status::Success;  // after resume()
    flying_ = true;  // from the first tick of the climb, faults and contingencies count
    const Status s = flyTo(Vec3(home_.x(), home_.y(), -hover_height_), 2.0, entering);
    if (s == Status::Success) {
      airborne_ = true;
      log("takeoff_complete");
    }
    return s;
  });
  auto survey = std::make_unique<Action>(s_.skill.empty() ? "Survey" : "Skill", [this](bool entering) {
    if (steered_) return flySteered();
    if (skill_) return runSkill();
    if (usesTrajectory()) return followTrajectory(entering);
    while (next_wp_ < waypoints_.size()) {
      const Vec3& next = waypoints_[next_wp_];
      const bool in_zone = insideAnyZone(next.head<2>(), zones_, zoneMargin(), in_.t);
      // A wing holds its height, so it cannot pass over what stands at the end of a lane.
      if (in_zone || (map_ && vtol_ && -next.z() < clearHeight(*map_, next.head<2>(), mapMargin()))) {
        skipped_[next_wp_++] = 1;
        log("waypoint_skipped", std::to_string(next_wp_) + (in_zone ? " is inside a no-fly zone" : " is too close to a building or the ground"));
        continue;
      }
      if (flyTo(waypoints_[next_wp_], wingAccept(), false, transit_[next_wp_] != 0) != Status::Success) {
        // Lanes are lines for a wing to follow: along a lane, and on the way to one, lined up on
        // its extension so that a wide-turning wing does not start the lane with a loop.
        if (route_.empty() && !transit_[next_wp_] && next_wp_ > 0) {
          guidance_.origin = waypoints_[next_wp_ - 1];
        } else if (route_.empty() && next_wp_ + 1 < waypoints_.size() && !transit_[next_wp_ + 1]) {
          guidance_.origin = 2.0 * waypoints_[next_wp_] - waypoints_[next_wp_ + 1];
        }
        if (fliesThrough()) {
          guidance_.origin = legStart(next_wp_);
          guidance_.pass = passSpeed(next_wp_);
        }
        break;
      }
      ++next_wp_;
      log("waypoint", std::to_string(next_wp_) + "/" + std::to_string(waypoints_.size()));
    }
    if (next_wp_ == waypoints_.size() && external_tasks_ && !survey_closed_) {  // hold for tasks
      // A wing cannot hover where it is: wait over home instead of flying on at the last target.
      if (vtol_) flyTo(homeNow() + Vec3(0.0, 0.0, -s_.altitude), kAcceptRadius, false);
      return Status::Running;
    }
    if (next_wp_ == waypoints_.size() && s_.mission_end != "rtl") {
      if (s_.mission_end == "land") {
        if (!survey_done_) log("survey_complete");
        survey_done_ = true;
        land_requested_ = true;  // LandInPlace takes over on the next tick
      } else if (!holding_) {
        holding_ = true;  // hover at the last waypoint; battery and navigation rules stay in force
        log("holding", "at the last waypoint");
      }
      return Status::Running;
    }
    if (next_wp_ == waypoints_.size()) {
      if (!survey_done_) log("survey_complete");
      survey_done_ = true;
      return Status::Success;
    }
    return Status::Running;
  });
  auto fly_home = [this](std::size_t slot) {
    return std::make_unique<Action>("FlyHome", [this, slot](bool e) {
      double& height = fly_home_height_[slot];
      // A return during takeoff must not finish climbing to survey altitude first.
      // Latch the return height once so noise cannot move the goal on every tick.
      if (!ship_ && !wing_ && (in_.nav.p - home_).head<2>().norm() < kAcceptRadius) return Status::Success;
      if (e) {
        height = airborne_ ? hover_height_ : std::clamp(-in_.nav.p.z(), 0.0, hover_height_);
        // Keep the height gained clearing a hill until the rotor is back at the pad.
        if (!vtol_ && rth_reason_ == "safety_blocked") height = std::max(height, -in_.nav.p.z());
      }
      if (!ship_) return flyTo(home_ - Vec3(0.0, 0.0, height), kAcceptRadius, e);
      const DeckState d = deckNow();  // head for where the deck is, matching its speed on arrival
      return flyTo(Vec3(d.position.x(), d.position.y(), -height), 3.0 * kAcceptRadius, e, true,
                   Vec3(d.velocity.x(), d.velocity.y(), 0.0), true);
    });
  };
  auto land_home = [this] {
    return std::make_unique<Action>("Land", [this](bool e) { return ship_ ? recover(e) : land(home_, e, true); });
  };

  tree_.root = bt::composite<bt::Fallback>(
      "Root",
      bt::composite<bt::Sequence>(
          "EmergencyLand", std::move(emergency_required),
          std::make_unique<Action>("LandInPlace", [this](bool e) { return emergencyLand(e); })),
      bt::composite<bt::Sequence>(
          "ReturnToHome", std::make_unique<Condition>("RthRequired", [this] { return rthRequired(); }),
          fly_home(0), land_home()),
      bt::composite<bt::Sequence>("Mission", std::move(takeoff), std::move(survey), fly_home(1), land_home()));
}

void Mission::followTerrain(const Terrain& ground) {
  // A rotorcraft slows down where it is steep (slopeSpeed). A wing cannot, so it takes half the climb it
  // could make at its speed, which leaves the rest for correcting its height.
  const double slope = vtol_ ? std::min(0.5 * std::max(5.0, 0.15 * s_.wing_speed) / s_.wing_speed, kFollowSlope) : kFollowSlope;
  follow_ = std::make_shared<const FollowSurface>(ground, home_.head<2>(), s_.fence_radius, slope);
  if (map_) map_ = follow_->flattened(map_->buildings());
}

void Mission::setMap(std::shared_ptr<const Terrain> map) {
  map_changed_ = map_ != nullptr;  // the first one is what every route is planned on
  if (ground_) ground_ = map;
  map_ = follow_ ? follow_->flattened(map->buildings()) : std::move(map);
}

double Mission::sightSpeed() const {
  if (!s_.onboard_map) return s_.cruise_speed;
  // Stopping takes v^2 / 2a, after a second and a half to see an obstacle twice and act on it.
  constexpr double kReact = 1.5;  // s
  const double room = std::max(0.0, s_.sensors.lidar_range - mapMargin()), lag = kReact * kMaxAccelH;
  return std::clamp(std::sqrt(lag * lag + 2.0 * kMaxAccelH * room) - lag, 1.0, s_.cruise_speed);
}

double Mission::slopeSpeed(const Vec2& p, const Vec2& along) const {
  const double grade = std::abs(follow_->slope(p).dot(along));
  return std::min(s_.cruise_speed, kFollowRate / std::max(grade, 1e-6));
}

void Mission::toFollowed(NavState& nav) const {
  if (!follow_) return;
  nav.v.z() += follow_->slope(nav.p.head<2>()).dot(nav.v.head<2>());
  nav.p = fromNed(nav.p);
}

void Mission::tick(const MissionInputs& in) {
  in_ = in;
  toFollowed(in_.nav);
  if (in.link_ok) last_link_ = in.t;
  if (in.deck_valid) {
    deck_ = in.deck;
    deck_known_ = true;
    predictor_.add(in.deck);
  }
  if (finished_) return;
  updateFeatures();
  updateFlightMode();

  const bt::Status status = root().tick();
  if (status == bt::Status::Success || status == bt::Status::Failure) {
    finished_ = true;
    if (status == bt::Status::Failure) {
      outcome_ = "failed";
    } else if (emergency_) {
      outcome_ = "emergency_land";
    } else if (survey_done_) {
      outcome_ = "completed";
    } else if (land_requested_) {
      outcome_ = "landed";
    } else {
      outcome_ = "rth:" + rth_reason_;
    }
    log("finished", outcome_);
    return;
  }
  const std::string previous = path_;
  path_ = bt::activePath(root());
  if (path_ != previous) log("behavior", path_);
}

Vec3 Mission::accelCommand(const NavState& estimate, double t) const {
  if (guidance_.mode == GuidanceMode::Idle) return Vec3::Zero();
  NavState nav = estimate;
  toFollowed(nav);
  if (wing_ || transitioning_ || back_transition_) return wingCommand(nav);
  Vec3 target = guidance_.target;
  // A moving spot travels half a metre between 10 Hz ticks at 5 m/s, which the position loop would lag behind.
  if (in_.target_valid && t > in_.t) target.head<2>() += guidance_.velocity.head<2>() * (t - in_.t);
  Vec3 v_des = kPosGain * (target - nav.p);
  // Leave 20% of the horizontal acceleration budget for tracking errors while braking.
  const double distance = (target - nav.p).head<2>().norm();
  Vec3 brake = Vec3::Zero();
  Vec2 line = Vec2::Zero();  // the direction of the leg flown along
  if (const Vec2 leg = (target - guidance_.origin).head<2>(); guidance_.pass >= 0.0 && leg.norm() > 1.0) {
    // Along the line, as fast as the corner at its end allows, and back onto it.
    const Vec2 u = line = leg.normalized(), to = target.head<2>() - nav.p.head<2>() - kLineLead * nav.v.head<2>();
    const double left = to.dot(u);
    double speed = std::sqrt(sq(guidance_.pass) + 1.6 * kMaxAccelH * std::max(0.0, left));
    const bool stops = guidance_.pass == 0.0 || left <= 0.0;
    if (stops) speed = std::min(speed, kPosGain * left);  // settles on the point, or goes back to it
    else if (speed < s_.cruise_speed) brake.head<2>() = -0.8 * kMaxAccelH * u;
    v_des.head<2>() = std::min(speed, s_.cruise_speed) * u + kLineGain * (to - left * u);
    limitHorizontal(v_des, sightSpeed());
  } else {
    limitHorizontal(v_des, std::min(sightSpeed(), std::sqrt((map_ ? 2.0 * kCityBrake : 1.6 * kMaxAccelH) * distance)));
  }
  if (const double speed = v_des.head<2>().norm(); follow_ && speed > 0.1) {
    // Slow enough for the slope here, and braking gently for a steeper one ahead.
    const Vec2 along = v_des.head<2>() / speed;
    double limit = speed;
    for (const double ahead : {0.0, 8.0, 16.0, 24.0})
      limit = std::min(limit, std::sqrt(sq(slopeSpeed(nav.p.head<2>() + ahead * along, along)) + 2.0 * ahead));
    limitHorizontal(v_des, limit);
  }
  const double climb = target.z() - nav.p.z();
  if (map_ && guidance_.mode == GuidanceMode::Goto && std::abs(climb) > 1.0) {
    // Keep to the straight line of a climbing leg, which is what was found clear.
    v_des.z() = std::clamp(v_des.z(), -kClimbRate, kClimbRate);
    limitHorizontal(v_des, distance * std::abs(v_des.z() / climb));
  }
  v_des.head<2>() += guidance_.velocity.head<2>();
  if (s_.onboard_map) limitHorizontal(v_des, sightSpeed());
  if (steered_ && guidance_.mode == GuidanceMode::Goto) v_des.z() += guidance_.velocity.z();
  if (guidance_.mode == GuidanceMode::Land && ship_) {
    // Descend relative to the heaving deck, so touchdown speed does not depend on the waves.
    v_des.z() = guidance_.velocity.z() + (in_.height_agl > kDeckSlowBelow ? kDeckFast : kDeckSlow);
  } else if (guidance_.mode == GuidanceMode::Land) {
    v_des.z() = in_.height_agl > kLandFastAbove ? kLandFast : kLandSlow;  // NED: +z is down
  }
  v_des.z() = std::clamp(v_des.z(), -kClimbRate, ship_ ? kDeckFast + 1.0 : (map_ || divert_ != Divert::No) && guidance_.mode == GuidanceMode::Goto ? kClimbRate : kLandFast);
  Vec3 a = kVelGain * (v_des - nav.v) + guidance_.accel + brake;
  // Unload the rotors while settling on the pad so ground effect cannot hold the aircraft just above it.
  if (guidance_.mode == GuidanceMode::Land && !ship_ && still_since_ >= 0.0 && (s_.rotor_model || s_.ground_effect))
    a.z() = kMaxAccelV;
  if (line != Vec2::Zero()) {
    // Getting onto the line comes before gaining speed along it, or a turn swings wide.
    const double along = a.head<2>().dot(line);
    Vec2 across = a.head<2>() - along * line;
    if (const double n = across.norm(); n > kMaxAccelH) across *= kMaxAccelH / n;
    const double left = std::sqrt(std::max(0.0, sq(kMaxAccelH) - across.squaredNorm()));
    a.head<2>() = across + std::clamp(along, -left, left) * line;
  }
  limitHorizontal(a, kMaxAccelH);
  a.z() = std::clamp(a.z(), -kMaxAccelV, kMaxAccelV);
  return a;
}

bool Mission::rthRequired() {
  if (!rth_reason_.empty()) return true;
  if (!flying_ || survey_done_) return false;

  const double sigma = horizontalSigma(in_.pos_cov);
  std::string reason;
  std::string detail;
  if (commanded_return_) {
    reason = "operator";
    detail = "return commanded by the ground station";
  } else if (geofenceAtRisk()) {
    reason = "geofence";
    detail = fmt((in_.nav.p - home_).head<2>().norm()) + " m from home, sigma " + fmt(sigma) + " m";
  } else if (s_.contingency == "rules" && sigma > s_.nav_sigma_max) {
    reason = "nav_degraded";
    detail = "horizontal sigma " + fmt(sigma) + " m";
  } else if (in_.t - last_link_ > s_.link_timeout) {
    reason = "link_lost";
    detail = "no heartbeat for " + fmt(in_.t - last_link_) + " s";
  } else if (in_.safety_blocked > kSafetyBlockedLimit) {
    reason = "safety_blocked";
    detail = "safety monitor held the vehicle for " + fmt(in_.safety_blocked) + " s";
  } else if (s_.survey_until > 0.0 && in_.t >= s_.survey_until) {
    reason = "time_budget";
    detail = "planned end of work window";
  } else if (s_.contingency == "shielded" && in_.battery < s_.battery_reserve + returnCost()) {
    // The learned policy flies inside a safety envelope: the battery rule is a hard floor.
    reason = "battery_low";
    detail = fmt(in_.battery) + "% left, return needs " + fmt(returnCost()) + "% (safety floor)";
  } else if (s_.contingency != "rules") {
    // Battery and navigation calls belong to the learned policy or an outside caller.
    if ((s_.contingency == "learned" || s_.contingency == "shielded") && learnedReturn()) {
      reason = "learned";
      detail = "policy score above zero; battery " + fmt(in_.battery) + "%, sigma " + fmt(sigma) + " m";
    } else if (!requested_.empty()) {
      reason = "external";
      detail = requested_;
    }
  } else if (in_.battery < s_.battery_reserve + returnCost()) {
    reason = "battery_low";
    detail = fmt(in_.battery) + "% left, return needs " + fmt(returnCost()) + "%";
  }
  if (reason.empty()) return false;
  rth_reason_ = reason;
  log("rth", reason + ": " + detail);
  return true;
}

void Mission::requestReturn(const std::string& why) { requested_ = why.empty() ? "requested" : why; }

void Mission::commandReturn() {
  commanded_return_ = true;
  log("command", "return");
}

void Mission::commandLand() {
  land_requested_ = true;
  log("command", "land");
}

double Mission::finishCost() const {
  // Fly the rest of the survey, then home, at the cruise drain rate.
  double length = 0.0;
  Vec3 at = in_.nav.p;
  for (std::size_t i = next_wp_; i < waypoints_.size(); ++i) {
    length += (waypoints_[i] - at).head<2>().norm();
    at = waypoints_[i];
  }
  length += (at - homeNow()).head<2>().norm();
  return legCost(length);
}

double Mission::legCost(double length) const {
  // Cruise `length` metres, then descend at about 1 m/s on average, plus 15 s margin. A VTOL
  // with a known wing burn rate flies it on the wing and only the descent from its hover height
  // in hover.
  if (vtol_ && s_.battery_drain_wing >= 0.0) {
    return length / s_.wing_speed * s_.battery_drain_wing + (hover_height_ / 1.0 + 15.0) * s_.battery_drain_hover;
  }
  const double seconds = length / sightSpeed() + hover_height_ / 1.0 + 15.0;
  return seconds * (s_.battery_drain_hover + s_.battery_drain_speed2 * sq(sightSpeed()));
}

void Mission::updateFeatures() {
  if (in_.t < next_feature_t_) return;
  next_feature_t_ = std::floor(in_.t) + 1.0;
  const double sigma = horizontalSigma(in_.pos_cov);
  sigma_ring_[sigma_count_++ % sigma_ring_.size()] = sigma;
  // Ten seconds ago (the oldest slot), or the first sample until ten seconds have passed.
  const double ago = sigma_ring_[sigma_count_ > 10 ? sigma_count_ % sigma_ring_.size() : 0];
  const double left = waypoints_.empty() ? 0.0 : 1.0 - static_cast<double>(next_wp_) / static_cast<double>(waypoints_.size());
  features_ = {1.0,
               (in_.battery - s_.battery_reserve - returnCost()) / 20.0,
               sigma / s_.nav_sigma_max,
               (sigma - ago) / 5.0,
               left,
               (in_.battery - s_.battery_reserve - finishCost()) / 20.0};
}

bool Mission::learnedReturn() {
  double score = 0.0;
  for (int i = 0; i < kContingencyFeatures; ++i) score += s_.contingency_weights[static_cast<std::size_t>(i)] * features_[static_cast<std::size_t>(i)];
  return score > 0.0;
}

bool Mission::geofenceAtRisk() const {
  // Turn back while the 3-sigma position bound plus the stopping distance is still inside the
  // fence: braking for a hover, one turn radius for a wing, which turns away instead of stopping.
  const double dist = (in_.nav.p - home_).head<2>().norm();
  const double speed = in_.nav.v.head<2>().norm();
  const double braking = speed * speed / (wing_ ? s_.wingLateral() : 2.0 * kMaxAccelH);
  return dist + 3.0 * horizontalSigma(in_.pos_cov) + braking + kFenceBuffer >= s_.fence_radius;
}

double Mission::returnCost() const {
  const Vec2 from = in_.nav.p.head<2>(), way = homeNow().head<2>() - from;
  double length = way.norm();
  if (follow_ && !vtol_ && length > 1.0) {  // count steep ground as longer by as much as it takes longer
    constexpr int kSamples = 32;
    double slower = 0.0;
    for (int k = 0; k < kSamples; ++k) slower += s_.cruise_speed / slopeSpeed(from + way * ((k + 0.5) / kSamples), way / length) / kSamples;
    length *= slower;
  }
  return legCost(length);
}

double Mission::wingAccept() const {
  // In wing flight, half a second of travel: a jet coming out of a 3 km turn cannot thread a 35 m gate.
  if (wing_) return std::max(kWingAccept, 0.5 * in_.nav.v.head<2>().norm());
  if (!fliesThrough() || next_wp_ >= waypoints_.size()) return kAcceptRadius;
  const double leg = (waypoints_[next_wp_] - legStart(next_wp_)).head<2>().norm();
  return std::max(kAcceptRadius, std::min(kTurnAhead * passSpeed(next_wp_), 0.5 * leg));
}

bool Mission::reached(const Vec3& target, double tolerance) const {
  const Vec3 e = target - in_.nav.p;
  return e.head<2>().norm() < tolerance && std::abs(e.z()) < 2.0;
}

bool Mission::landedFor(double seconds) {
  const double surface_vz = ship_ ? -deckNow().heave_rate : 0.0;  // a deck moves up and down
  const bool still = in_.height_agl < 0.6 && std::abs(in_.nav.v.z() - surface_vz) < 0.3;
  if (!still) {
    still_since_ = -1.0;
    return false;
  }
  if (still_since_ < 0.0) still_since_ = in_.t;
  return in_.t - still_since_ >= seconds;
}

bt::Status Mission::flyTo(const Vec3& target, double tolerance, bool entering, bool transit, const Vec3& velocity,
                          bool moving_home) {
  // Track the deck continuously, but only rebuild its detour after significant displacement
  // or if the moving endpoint would take the last leg through a restricted area.
  bool new_goal = !(target == route_goal_);
  if (moving_home && routing_to_deck_) {
    const Vec3& from = route_.empty() ? in_.nav.p : route_.back();
    new_goal = (target - route_goal_).head<2>().norm() > kRouteAccept ||
               (segmentClear(from.head<2>(), route_goal_.head<2>(), zones_, zoneMargin(), in_.t) &&
                !segmentClear(from.head<2>(), target.head<2>(), zones_, zoneMargin(), in_.t));
  }
  routing_to_deck_ = moving_home;
  const bool others = activeZones() != zones_planned_;
  const bool tighter = map_ && mapMargin() > route_margin_ + kMarginGrowth;  // the position has become less certain
  // Held by the safety monitor on the way: plan again from here rather than push on.
  const bool held = map_ && in_.safety_blocked > kHeld && in_.t - route_t_ > kHeld;
  // Something new on the map stands in the way. Looked at once a second: a drone that starts out too
  // close to a wall is blocked by it until it has left.
  bool blocked = false;
  if (map_changed_ && in_.t - route_t_ > kRecheck) {
    map_changed_ = false;
    blocked = routeBlocked();
  }
  const bool changed = s_.nav_aware_routing == 2 && !s_.map_featureless.empty() && in_.t - route_t_ > kRecheck &&
                       (route_gps_ != in_.gps_aiding || route_vo_ != in_.vo_aiding);
  if (entering || new_goal || others || zones_moved_ || tighter || held || blocked || changed) {
    if (!new_goal && !entering && blocked) log("replan", "an obstacle the survey lacks is in the way");
    if (!new_goal && !entering && others) {
      const auto on = activeZones();
      log("replan", std::to_string(std::count(on.begin(), on.end(), 1)) + " zones and known jammers now active");
    }
    planRoute(target, transit);
  }
  while (!route_.empty() && reached(route_.front(), wing_ ? wingAccept() : map_ ? kCityAccept : kRouteAccept)) route_.erase(route_.begin());
  if (!map_) route_end_ = target;  // a moving deck, between plans
  guidance_ = {GuidanceMode::Goto, route_.empty() ? route_end_ : route_.front(), route_.empty() ? velocity : Vec3::Zero()};
  return reached(route_end_, tolerance) ? bt::Status::Success : bt::Status::Running;
}

bool Mission::usesTrajectory() const {
  return s_.trajectory == "minsnap" && !vtol_ && !external_tasks_ && !detours();
}

bool Mission::fliesThrough() const {
  return s_.trajectory == "flythrough" && !detours();
}

bool Mission::detours() const {
  return map_ || !zones_.empty() || !s_.gps_jammers.empty() || (s_.nav_aware_routing && !s_.map_featureless.empty());
}

Vec3 Mission::legStart(std::size_t i) const { return i > 0 ? waypoints_[i - 1] : plan_start_; }

double Mission::passSpeed(std::size_t i) const {
  // From the last corner in sight back to this one: each slow enough to turn at, and to brake for the next.
  double speed = 0.0;
  for (std::size_t k = std::min(i + 8, waypoints_.size()); k-- > i;) {
    const bool last = k + 1 == waypoints_.size();
    if (last && (s_.mission_end != "rtl" || ship_)) continue;  // stops there
    const Vec3 climb = waypoints_[k] - legStart(k);
    const Vec2 in = climb.head<2>(), out = ((last ? home_ : waypoints_[k + 1]) - waypoints_[k]).head<2>();
    const double shorter = std::min(in.norm(), out.norm());
    if (shorter < 1.0 || std::abs(climb.z()) > 2.0) {  // straight up, or not sure to be at its height by then
      speed = 0.0;
      continue;
    }
    // A turn at acceleration a that changes the velocity by dv passes dv^2 / 8a inside the corner, and
    // takes dv / a, which has to fit the shorter leg.
    const double dv = std::max(1e-3, static_cast<double>((out.normalized() - in.normalized()).norm()));  // per m/s of speed
    const double corner = std::min(std::sqrt(8.0 * kMaxAccelH * kCornerCut) / dv, std::sqrt(kMaxAccelH * shorter / dv));
    speed = std::min({s_.cruise_speed, corner, std::sqrt(sq(speed) + 1.6 * kMaxAccelH * out.norm())});
  }
  return speed;
}

bt::Status Mission::followTrajectory(bool entering) {
  constexpr double kLeash = 6.0;  // m: the reference waits for a vehicle further behind than this
  constexpr double kLead = 0.05;  // s: half a tick ahead, so the 50 Hz loop chases it evenly
  while (next_wp_ < waypoints_.size() && (waypoints_[next_wp_] - in_.nav.p).norm() < 1.0) ++next_wp_;
  if (next_wp_ == waypoints_.size()) {
    if (!survey_done_) log("survey_complete");
    survey_done_ = true;
    return bt::Status::Success;
  }
  // Left for a while, round a jammer or steered by hand, the vehicle is no longer where the old trajectory has it.
  if (entering || traj_.empty() || traj_first_ > next_wp_ || in_.t - traj_last_ > 0.5) {
    std::vector<Vec3> points{in_.nav.p};
    points.insert(points.end(), waypoints_.begin() + static_cast<std::ptrdiff_t>(next_wp_), waypoints_.end());
    traj_ = MinSnapTrajectory(points, in_.nav.v, s_.cruise_speed, 0.75 * kMaxAccelH);  // the rest is for feedback
    traj_first_ = next_wp_;
    traj_t_ = 0.0;
    traj_last_ = in_.t;
    log("trajectory", std::to_string(points.size() - 1) + " legs, " + fmt(traj_.duration()) + " s");
  }
  const double dt = in_.t - traj_last_;
  traj_last_ = in_.t;
  if ((traj_.at(traj_t_).p - in_.nav.p).norm() < kLeash) traj_t_ += dt;
  const MinSnapTrajectory::Sample ref = traj_.at(traj_t_ + kLead);
  guidance_ = {GuidanceMode::Goto, ref.p, ref.v};
  guidance_.accel = ref.a;
  while (next_wp_ < waypoints_.size() && traj_t_ >= traj_.timeAt(next_wp_ - traj_first_ + 1)) {
    ++next_wp_;
    log("waypoint", std::to_string(next_wp_) + "/" + std::to_string(waypoints_.size()));
  }
  if (next_wp_ == waypoints_.size() && reached(waypoints_.back(), kAcceptRadius)) {
    if (!survey_done_) log("survey_complete");
    survey_done_ = true;
    return bt::Status::Success;
  }
  return bt::Status::Running;
}

void Mission::setWaypoints(std::vector<Vec3> waypoints, std::vector<char> transit) {
  // Replaced in the air, the plan starts here, or on the leg being flown if that one stays.
  const bool same = next_wp_ < waypoints_.size() && !waypoints.empty() && waypoints.front() == waypoints_[next_wp_];
  plan_start_ = !airborne_ ? Vec3(home_.x(), home_.y(), -s_.altitude) : same ? legStart(next_wp_) : in_.nav.p;
  waypoints_ = std::move(waypoints);
  if (transit.size() != waypoints_.size()) {
    transit.assign(waypoints_.size(), 0);
    for (std::size_t i = 0; i < transit.size(); i += 2) transit[i] = 1;
  }
  transit_ = std::move(transit);
  skipped_.assign(waypoints_.size(), 0);
  next_wp_ = 0;
  holding_ = false;
}

void Mission::updateScenario(const Scenario& scenario) {
  if (scenario.terrain_follow != s_.terrain_follow) throw std::invalid_argument("heights cannot change between home and the ground in the air");
  if (follow_ && scenario.fence_radius > follow_->reach()) throw std::invalid_argument("the fence cannot grow past the ground mapped for terrain_follow");
  const auto home = s_.home;
  const bool other_height = scenario.altitude != s_.altitude;
  std::vector<Zone> found = std::move(s_.gps_jammers);
  s_ = scenario;
  if (!s_.gps_jammers_known) s_.gps_jammers = std::move(found);
  s_.home = home;
  if (other_height) setHoverHeight();
  const auto same = [](const Zone& a, const Zone& b) {
    return a.center == b.center && a.radius == b.radius && a.active_from == b.active_from && a.active_until == b.active_until &&
           a.ring == b.ring && a.keep_in == b.keep_in;
  };
  // A zone that moved (a known air defence driving) invalidates the route even if none appeared.
  if (!std::equal(zones_.begin(), zones_.end(), scenario.no_fly_zones.begin(), scenario.no_fly_zones.end(), same)) zones_moved_ = true;
  zones_ = scenario.no_fly_zones;
}

void Mission::setFoundJammers(std::vector<Zone> jammers) {
  s_.gps_jammers = std::move(jammers);
  zones_moved_ = true;
}

std::vector<char> Mission::activeZones() const {
  std::vector<char> on;
  on.reserve(zones_.size() + s_.gps_jammers.size());
  for (const auto& z : zones_) on.push_back(z.activeAt(in_.t) ? 1 : 0);
  for (const auto& j : s_.gps_jammers) on.push_back(j.activeAt(in_.t) ? 1 : 0);
  return on;
}

std::vector<Zone> Mission::knownJammers(bool transit) const {
  std::vector<Zone> out;
  if (!transit || !s_.ew_routing) return out;
  for (Zone j : s_.gps_jammers) {
    // Keep the GPS receiver clear of the jammer's edge by 3 sigma, as for no-fly zones: a drone
    // that drifted inside one must fly out by its uncertainty, not just past where it thinks the edge is.
    j.radius += zoneMargin();
    out.push_back(j);
  }
  return out;
}

double Mission::zoneMargin() const { return kZoneMargin + 3.0 * horizontalSigma(in_.pos_cov); }

double Mission::mapMargin() const {
  // A wing also needs room to swing wide of a corner before it is on the next leg.
  const double swing = vtol_ ? 0.5 * sq(std::min(s_.wing_speed, 40.0)) / s_.wingLateral() : 0.0;
  return s_.building_clearance + 3.0 * horizontalSigma(in_.pos_cov) + swing;
}

bool Mission::routeBlocked() const {
  if (!map_ || !map_->buildings()) return false;
  const double keep = route_margin_ - 1.0;  // the planner measures every 2 m, to 0.1 m
  Vec3 from = in_.nav.p;
  for (std::size_t i = 0; i <= route_.size(); ++i) {
    const Vec3& to = i < route_.size() ? route_[i] : route_end_;
    const int n = std::max(1, static_cast<int>(std::ceil((to - from).norm() / 2.0)));
    for (int k = 0; k <= n; ++k) {
      if (map_->buildings()->clearance(from + (to - from) * (static_cast<double>(k) / n), keep) < keep) return true;
    }
    from = to;
  }
  return false;
}

bool Mission::planRoute(const Vec3& goal, bool transit) {
  route_.clear();
  route_goal_ = route_end_ = goal;
  circling_since_ = -1.0;
  zones_planned_ = activeZones();
  zones_moved_ = false;
  if (!s_.path_planning) return true;
  const auto baseline = knownJammers(transit);
  std::vector<Zone> costly = baseline;
  if (s_.nav_aware_routing) {
    for (const Zone& z : s_.map_featureless) costly.push_back(z);
  }
  const bool adaptive = s_.nav_aware_routing == 2 && !s_.map_featureless.empty();
  if (adaptive) {
    route_t_ = in_.t;
    route_gps_ = in_.gps_aiding;
    route_vo_ = in_.vo_aiding;
  }
  // Both candidates have passed the same clearance checks.
  const auto choose = [&](auto& detour, const auto& shorter) {
    std::vector<std::vector<Vec2>> paths;
    std::vector<RouteScoreInputs> scores;
    for (const auto* route : {&shorter, &std::as_const(detour)}) {
      auto& path = paths.emplace_back();
      path.push_back(in_.nav.p.head<2>());
      double distance = 0.0, bare = 0.0, shadow = 0.0;
      for (const auto& p : *route) {
        const Vec2 q = p.template head<2>();
        const Vec2& prev = path.back();
        const double length = (q - prev).norm();
        distance += length;
        bare += costlyLength(prev, q, s_.map_featureless, in_.t);
        const Vec2 mid = 0.5 * (q + prev);
        if (map_) {
          const Vec3 rx(mid.x(), mid.y(), route_end_.z());
          for (const Vec3& dir : {Vec3(0.8, 0, -0.6), Vec3(-0.8, 0, -0.6), Vec3(0, 0.8, -0.6), Vec3(0, -0.8, -0.6)})
            if (!gnssLineOfSight(*map_, rx, dir)) shadow += length * 0.25;
        }
        path.push_back(q);
      }
      const double span = std::max(1.0, distance);
      const double sigma = horizontalSigma(in_.pos_cov);
      // shortcut: approximate drift from exposure time and uncertainty, refit rates after field replay.
      const double exposure = bare * (in_.gps_aiding ? 0.09 : 0.32) + shadow * (in_.vo_aiding ? 0.04 : 0.24);
      const double predicted = sigma + exposure * (1.0 + std::min(sigma, 5.0) / 5.0) / sightSpeed();
      const double home = (goal - home_).head<2>().norm();
      scores.push_back({predicted, 1.0 - bare / span, 1.0 - shadow / span, legCost(distance + home), in_.battery - s_.battery_reserve,
                        in_.gps_aiding, in_.vo_aiding});
    }
    const RouteChoice pick = selectRoute(paths, scores);
    if (pick.index != 1 && !shorter.empty()) detour = shorter;
    if (!pick.feasible && !detour.empty() && (goal - home_).head<2>().norm() > 1.0 && rth_reason_.empty()) {
      rth_reason_ = "battery_low";
      log("rth", "battery_low: neither route leaves the return reserve");
    }
    log("route_choice", !pick.feasible ? "reserve" : pick.index == 0 ? "shorter" : "detour");
  };
  if (map_) {
    RouteLimits limits;
    limits.margin = route_margin_ = mapMargin();
    route_t_ = in_.t;
    limits.level = vtol_;
    limits.zone_margin = zoneMargin();
    const Vec2 to_home = goal.head<2>() - home_.head<2>();
    // A survey point inside a building, or too close over a hill, is flown above instead.
    if (!vtol_ && !skill_ && to_home.norm() > 1.0) route_end_.z() = std::min(goal.z(), -clearHeight(*map_, goal.head<2>(), limits.margin));
    route_ = planRoute3d(in_.nav.p, route_end_, *map_, limits, zones_, in_.t, costly, s_.jam_cost);
    if (adaptive) choose(route_, planRoute3d(in_.nav.p, route_end_, *map_, limits, zones_, in_.t, baseline, s_.jam_cost));
    if (route_.empty()) {
      log("no_route", "goal unreachable around the buildings and no-fly zones; flying direct under the safety monitor");
      return false;
    }
    route_.pop_back();  // the goal itself
    if (!route_.empty()) log("route", std::to_string(route_.size()) + " detour points around buildings, no-fly zones and known jammers");
    return true;
  }
  if (std::count(zones_planned_.begin(), zones_planned_.end(), 1) == 0 && !s_.nav_aware_routing) return true;
  auto path = planPath(in_.nav.p.head<2>(), goal.head<2>(), zones_, zoneMargin(), in_.t, 10.0, costly, s_.jam_cost);
  if (adaptive) choose(path, planPath(in_.nav.p.head<2>(), goal.head<2>(), zones_, zoneMargin(), in_.t, 10.0, baseline, s_.jam_cost));
  if (path.empty()) {
    log("no_route", "goal unreachable around the no-fly zones; flying direct under the safety monitor");
    return false;
  }
  for (std::size_t i = 0; i + 1 < path.size(); ++i) route_.emplace_back(path[i].x(), path[i].y(), goal.z());
  if (!route_.empty()) log("route", std::to_string(route_.size()) + " detour points around no-fly zones and known jammers");
  return true;
}

void Mission::updateFlightMode() {
  if (!vtol_ || !airborne_) return;
  const double speed = in_.nav.v.head<2>().norm();
  const bool landing = guidance_.mode == GuidanceMode::Land;
  const bool has_goal = std::isfinite(route_goal_.x());
  const Vec3 home = homeNow();
  const Vec3 goal = routing_to_deck_ ? home : route_goal_;
  const double to_goal = has_goal ? (goal - in_.nav.p).head<2>().norm() : 0.0;
  const bool goal_is_home = has_goal && (goal - home).head<2>().norm() < 2.0;
  // Slow to hover only on the way down to land: a high-flying wing waiting over home for tasks,
  // or still descending from its cruise, keeps flying on the wing, circling home.
  const bool level = has_goal && std::abs(route_goal_.z() + hover_height_) < 1.0 &&
                     std::abs(route_goal_.z() - in_.nav.p.z()) < kLevelBand;
  // The home leg needs hysteresis beyond the back-transition threshold.
  if (!wing_ && !transitioning_ && !back_transition_ && !landing && guidance_.mode == GuidanceMode::Goto &&
      to_goal > (goal_is_home ? kBackTransition + 20.0 : kWingMinLeg)) {
    transitioning_ = true;
    log("transition_started", "accelerating to wing flight");
  }
  const double switch_speed = std::min(s_.wing_speed, kTransitionSpeed);
  if (transitioning_ && speed >= 0.85 * switch_speed) {
    transitioning_ = false;
    wing_ = true;
    log("transition_to_wing", fmt(speed) + " m/s");
  }
  const double slowing_room = std::max(0.0, sq(speed) - sq(switch_speed)) / (2.0 * s_.wing_accel);
  slowing_ = wing_ && goal_is_home && level && to_goal < kBackTransition + slowing_room + 2.0 * speed;
  if ((wing_ || transitioning_) && (landing || (goal_is_home && level && to_goal < kBackTransition)) &&
      (!wing_ || speed <= switch_speed + 1.0 || landing)) {
    slowing_ = false;
    wing_ = false;
    transitioning_ = false;
    back_transition_ = true;
    log("back_transition_started", "slowing to hover");
  }
  if (back_transition_ && speed < 3.0) {
    back_transition_ = false;
    log("transition_to_hover");
  }
}

Vec3 Mission::wingCommand(const NavState& nav) const {
  // Transition: accelerate toward the target in hover attitude. Back-transition: decelerate.
  // Wing flight: L1-style pursuit (lateral acceleration 2 V^2 sin(eta) / L1, bank-limited)
  // with along-track speed and altitude hold.
  const Vec3& target = guidance_.target;
  const Vec2 v = nav.v.head<2>();
  const double speed = v.norm();
  const Vec2 to = (target - nav.p).head<2>();
  Vec3 a = Vec3::Zero();
  if (back_transition_) {
    if (speed > 0.1) a.head<2>() = -2.5 * v / speed;
  } else if (transitioning_ || speed < 5.0) {
    if (to.norm() > 1.0) a.head<2>() = 3.0 * to.normalized();
  } else {
    const Vec2 dir = v / speed, left(-dir.y(), dir.x());
    const double max_lateral = s_.wingLateral(), radius = speed * speed / max_lateral;
    Vec2 aim = to;
    bool on_line = false;  // chasing a point down the lane rather than the waypoint itself
    const bool wide = radius >= kWideTurn;
    if (wide && guidance_.origin.allFinite()) {
      // A survey lane is a line to follow: chase a point one look-ahead down the lane from the
      // nearest point on it. Chasing only the far end, a wide-turning wing wanders off the lane.
      const Vec2 start = guidance_.origin.head<2>(), leg = (target - guidance_.origin).head<2>();
      const double length = leg.norm();
      if (length > 1.0) {
        const Vec2 u = leg / length;
        const double along = (nav.p.head<2>() - start).dot(u) + std::max(radius, 60.0);
        aim = start + std::clamp(along, 0.0, length) * u - nav.p.head<2>();
        on_line = along < length;
      }
    }
    const double eta = std::atan2(dir.x() * aim.y() - dir.y() * aim.x(), dir.dot(aim));
    double a_lat = 2.0 * speed * speed * std::sin(eta) / std::max(aim.norm(), 30.0);
    const bool behind = std::abs(eta) > 0.5 * kPi;
    const double side = behind && turn_dir_ != 0 ? turn_dir_ : (eta >= 0.0 ? 1.0 : -1.0);
    const double off = (aim - radius * side * left).norm();  // waypoint from the tightest turn's centre
    // A waypoint inside the tightest turn circle, ahead or behind, is never reached, only orbited:
    // fly on until it is well outside, then turn (a teardrop). This matters once the turn radius
    // reaches half the lane spacing, as it does for jets. Without the margin the choice flips at
    // the circle's edge every tick and settles into a wide orbit.
    // A lane reassigned mid-turn can also strand a smaller wing. If the entire
    // waypoint gate stays inside the turn for one revolution, use the same exit.
    const bool circling = !wide && guidance_.origin.allFinite() && off + kWingAccept < radius;
    if (!circling) circling_since_ = -1.0;
    else if (circling_since_ < 0.0) circling_since_ = in_.t;
    const bool stuck = circling && in_.t - circling_since_ >= 2.0 * kPi * radius / speed;
    opening_ = !on_line && ((wide && off < radius) || stuck ||
                           (opening_ && (wide || guidance_.origin.allFinite()) && off < 1.15 * radius));
    if (opening_) {
      a_lat = 0.0;
    } else if (behind) {
      // Target behind: hardest turn, and keep turning the same way. Directly behind, eta flips
      // between +pi and -pi tick to tick, and so would the bank, rocking the airframe.
      if (turn_dir_ == 0) turn_dir_ = eta >= 0.0 ? 1 : -1;
      a_lat = turn_dir_ * max_lateral;
    } else {
      turn_dir_ = 0;
    }
    a_lat = std::clamp(a_lat, -max_lateral, max_lateral);
    const double cruise = slowing_ ? std::min(s_.wing_speed, kTransitionSpeed) : s_.wing_speed;
    const double a_long = std::clamp(cruise - speed, -s_.wing_accel, s_.wing_accel);
    a.head<2>() = a_long * dir + a_lat * Vec2(-dir.y(), dir.x());
  }
  // Climb and descend at about 1 in 7 on the wing, at least 5 m/s. Use hover rates in transition.
  const double climb = transitioning_ || back_transition_ ? kClimbRate : std::max(5.0, 0.15 * s_.wing_speed);
  // A fast descent also needs room to level off before reaching hover height.
  constexpr double max_vertical = 2.0;
  const double dz = target.z() - nav.p.z();
  const double rate = std::min(climb, std::sqrt(1.6 * max_vertical * std::abs(dz)));
  a.z() = std::clamp(1.5 * (std::clamp(0.5 * dz, -rate, rate) - nav.v.z()), -max_vertical, max_vertical);
  return a;
}

bt::Status Mission::land(const Vec3& target, bool entering, bool precise) {
  if (entering) {
    guidance_ = {GuidanceMode::Land, target};
    still_since_ = -1.0;
  }
  // On the pad's marker while the camera tracks it, so the vehicle's own position error drops out.
  // The pad's tracked velocity is fed forward too: it is the vehicle's own velocity error, seen from outside.
  if (precise) {
    guidance_.target.head<2>() = in_.target_valid ? Vec2(in_.nav.p.head<2>() + in_.target_offset) : Vec2(target.head<2>());
    guidance_.velocity.head<2>() = in_.target_valid ? in_.target_velocity : Vec2::Zero();
  }
  if (!landedFor(1.0)) return bt::Status::Running;
  guidance_ = {GuidanceMode::Idle, in_.nav.p};
  airborne_ = false;
  flying_ = false;
  log("landed", fmt((in_.nav.p - homeNow()).head<2>().norm()) + " m from home (estimated)");
  return bt::Status::Success;
}

double Mission::divertTime() const {
  // The rotor opposite a dead one idles to balance it, so the thrust of two is gone.
  if (!in_.motor_ok && s_.thrust_to_weight * (s_.rotors - 2) / s_.rotors < kSpareThrust * weight()) return 0.0;
  return !in_.imu_ok ? kDivertImu : !in_.motor_ok ? kDivertMotor : kDivertBattery;
}

double Mission::weight() const { return 1.0 + s_.payload_fraction + (in_.carrying ? s_.slung_mass / s_.rotor_spec.mass : 0.0); }

void Mission::chooseLanding() {
  const Vec3 here = inNed(in_.nav.p);
  LandingLimits limits;
  limits.three_sigma = 3.0 * horizontalSigma(in_.pos_cov);
  limits.clearance = s_.building_clearance;
  limits.speed = sightSpeed();
  limits.follow = follow_ != nullptr;
  limits.wind = in_.nav.wind;
  limits.approach = std::max(kApproach, mapMargin());
  limits.time = divertTime();
  limits.battery = in_.battery - kEmptyBattery;
  const double load = std::pow(weight(), 1.5);
  limits.drain_hover = load * s_.battery_drain_hover;
  limits.drain_cruise = limits.drain_hover + load * s_.battery_drain_speed2 * sq(s_.cruise_speed);

  const auto describe = [](const LandingSpot& s) {
    return "slope " + fmt(s.slope) + " deg, clear of buildings for " + fmt(s.room) + " m, cover " + toString(s.cover);
  };
  LandingSpot below = judgeLanding(*ground_, s_.ground_cover, here.head<2>(), limits);
  // The pad is where a normal flight lands, whatever stands around it.
  const auto pad = [&](LandingSpot spot) {
    spot.good = true;
    spot.cost = spot.flight.seconds;
    return spot;
  };
  const bool on_pad = (here - home_).head<2>().norm() < kAcceptRadius;
  if (on_pad) below = pad(below);
  if (insideAnyZone(here.head<2>(), zones_, 0.0, in_.t)) {
    below.good = false;
    below.cost += 1000.0;
  }
  const auto stay = [&](const std::string& why) { log("land_in_place", why + "; below: " + describe(below)); };
  if (on_pad && below.good) return stay("on the pad");
  if (in_.height_agl < kDivertFloor && below.room > 0.0) return stay("already low");
  if (limits.time <= 0.0) return stay("too little thrust left to divert");
  if (!in_.imu_ok && below.good) return stay("no diversion on a failed IMU while the ground below will do");

  // The way there counts from where it can turn: a spot behind a moving drone is further off than it looks.
  Vec3 from = here;
  from.head<2>() += kCoast * in_.nav.v.head<2>();
  std::vector<LandingSpot> spots = landingSpots(*ground_, s_.ground_cover, from, limits, [this](const Vec2& p) { return allows(Vec3(p.x(), p.y(), 0.0)); });
  LandingSpot home = judgeLanding(*ground_, s_.ground_cover, home_.head<2>(), limits);
  home.flight = landingFlight(from, {overSpot(from, home.p, *ground_, limits)}, *ground_, limits);
  if (inReach(home.flight, limits) && home.room >= 0.5 * s_.building_clearance + limits.three_sigma && allows(home_)) {
    home = pad(home);
    spots.insert(std::find_if(spots.begin(), spots.end(), [&](const LandingSpot& s) { return s.cost >= home.cost; }), home);
  }
  const auto map = map_;
  if (!map_ && !follow_) map_ = ground_;  // route over the hills too
  std::vector<Vec2> tried;
  for (const LandingSpot& spot : spots) {
    if (spot.cost >= below.cost || tried.size() >= static_cast<std::size_t>(kSpotTries)) break;
    if (std::any_of(tried.begin(), tried.end(), [&](const Vec2& p) { return (p - spot.p).norm() < 20.0; })) continue;
    tried.push_back(spot.p);
    spot_ = fromNed(overSpot(from, spot.p, *ground_, limits));
    const std::size_t logged = events_.size();
    const bool way = planRoute(spot_, false);
    std::vector<Vec3> legs;
    legs.reserve(route_.size() + 1);
    for (const Vec3& p : route_) legs.push_back(inNed(p));
    legs.push_back(inNed(route_end_));
    const LandingFlight flight = landingFlight(from, legs, *ground_, limits);
    if (!way || !inReach(flight, limits)) {
      events_.resize(logged);  // a route that is not flown is no event
      continue;
    }
    divert_ = Divert::Across;
    divert_from_ = in_.t;
    approach_ = limits.approach;
    log("divert", fmt(flight.length) + " m to " + fmt(spot.p.x()) + " m north " + fmt(spot.p.y()) + " m east in about " + fmt(flight.seconds) + " of " +
                      fmt(limits.time) + " s: " + describe(spot) + "; below: " + describe(below));
    return;
  }
  map_ = map;
  route_.clear();
  stay("nothing better within " + fmt(limits.time) + " s and " + fmt(std::max(0.0, limits.battery)) + "% of battery");
}

bt::Status Mission::emergencyLand(bool entering) {
  if (entering) {
    divert_ = Divert::No;
    if (ground_ && emergency_) chooseLanding();
  }
  if (divert_ == Divert::No) return land(in_.nav.p, entering);
  // A second failure on the way leaves less time than the first. Going down may take no longer than landing would.
  const Vec3 above = fromNed(Vec3(spot_.x(), spot_.y(), -ground_->height(spot_.x(), spot_.y()) - approach_));
  const double limit = divert_ == Divert::Across ? divertTime() : (above.z() - descend_from_) / kLandFast;
  if (in_.t - divert_from_ <= limit && in_.height_agl > kDivertFloor && flyTo(spot_, kSpotAccept, false, false) != bt::Status::Success)
    return bt::Status::Running;
  const double off = (spot_ - in_.nav.p).head<2>().norm();
  const bool there = off < kAcceptRadius;
  if (divert_ == Divert::Across) {
    log(there ? "divert_arrived" : "divert_stopped", "after " + fmt(in_.t - divert_from_) + " s, " + fmt(off) + " m from the spot");
    if (there && in_.height_agl > kDivertFloor && above.z() > in_.nav.p.z()) {
      divert_ = Divert::Down;
      divert_from_ = in_.t;
      descend_from_ = in_.nav.p.z();
      spot_ = above;
      return bt::Status::Running;
    }
  }
  divert_ = Divert::No;
  route_.clear();
  return land(there ? spot_ : in_.nav.p, true);
}

void Mission::steer(const Steer& s) {
  steer_ = s;
  steer_.position = fromNed(s.position);
  limitHorizontal(steer_.velocity, sightSpeed());
  steer_.velocity.z() = std::clamp<double>(steer_.velocity.z(), -kClimbRate, kLandFast);
  if (!steered_) {
    steered_ = true;
    steer_at_ = in_.nav.p;
    log("steered", s.stays ? "to a commanded position" : "by a companion computer or ground station");
  }
  steer_new_ = true;
}

bool Mission::steerable() const {
  return !vtol_ && airborne_ && !survey_done_ && rth_reason_.empty() && !land_requested_ && !emergency_ && !finished_;
}

bool Mission::allows(const Vec3& position) const {
  return !insideAnyZone(position.head<2>(), zones_, zoneMargin(), in_.t) &&
         (position - home_).head<2>().norm() + 3.0 * horizontalSigma(in_.pos_cov) + kFenceBuffer < s_.fence_radius;
}

void Mission::resume() {
  if (finished_) return;
  if (next_wp_ > 0 && next_wp_ == waypoints_.size() && s_.mission_end != "rtl" && !emergency_) {
    --next_wp_;  // the plan ends at the last waypoint, not where the aircraft was left
    land_requested_ = survey_done_ = false;  // and until then a low battery still brings it home
  }
  route_goal_ = Vec3::Constant(std::numeric_limits<double>::quiet_NaN());
  root().reset();
}

void Mission::release() {
  if (!steered_) return;
  steered_ = false;
  route_goal_ = Vec3::Constant(std::numeric_limits<double>::quiet_NaN());  // plan the next leg from here
  log("released", "back to the plan");
}

bt::Status Mission::flySteered() {
  if (steer_new_) steer_t_ = in_.t;
  steer_new_ = false;
  if (!steer_.stays && in_.t - steer_t_ > kSteerTimeout) {
    log("steer_lost", "no command for " + fmt(in_.t - steer_t_) + " s; holding here");
    steer_ = {true, in_.nav.p, Vec3::Zero(), true};
  }
  if (steer_.to_position) {
    steer_at_ = in_.nav.p;
    flyTo(steer_.position, kAcceptRadius, false, true, steer_.velocity);
    return bt::Status::Running;
  }
  // Move a reference at the commanded velocity, so that wind and lag do not add up.
  steer_at_ += steer_.velocity * 0.1;
  const Vec3 ahead = steer_at_ - in_.nav.p;
  if (ahead.norm() > kSteerLeash) steer_at_ = in_.nav.p + ahead * (kSteerLeash / ahead.norm());
  route_.clear();
  route_goal_ = Vec3::Constant(std::numeric_limits<double>::quiet_NaN());
  guidance_ = {GuidanceMode::Goto, steer_at_, steer_.velocity};
  return bt::Status::Running;
}

bt::Status Mission::runSkill() {
  api::VehicleView view;
  view.t = in_.t;
  view.position = in_.nav.p;
  view.velocity = in_.nav.v;
  view.sigma_h = horizontalSigma(in_.pos_cov);
  view.battery = in_.battery;
  view.altitude = s_.altitude;
  view.carrying = in_.carrying;
  view.load_offset = in_.load_offset;
  const api::Request r = skill_->tick(view);
  if (r.release && in_.carrying && !release_) {
    release_ = true;
    log("payload_release", s_.skill);
  }
  if (r.status != skill_status_) {
    skill_status_ = r.status;
    log("skill", s_.skill + ": " + r.status);
  }
  switch (r.kind) {
    case api::Request::Kind::Done:
      if (!survey_done_) log("survey_complete", s_.skill);
      survey_done_ = true;
      return bt::Status::Success;
    case api::Request::Kind::Goto:
      // A request from outside code is checked like any input crossing a trust boundary.
      if (r.target.allFinite() && r.velocity.allFinite() && r.target.z() < 0.0) {
        if (r.route) {
          flyTo(r.target, kAcceptRadius, false, true, r.velocity);
        } else {
          guidance_ = {GuidanceMode::Goto, r.target, r.velocity};
        }
        return bt::Status::Running;
      }
      log("skill_request_refused", "non-finite or below-ground target");
      break;
    case api::Request::Kind::Hold:
      break;
  }
  guidance_ = {GuidanceMode::Goto, Vec3(in_.nav.p.x(), in_.nav.p.y(), -s_.altitude)};
  return bt::Status::Running;
}

DeckState Mission::deckNow() const {
  if (!deck_known_) {
    DeckState d;
    d.position = home_.head<2>();
    return d;
  }
  DeckState d = deck_;
  d.position += d.velocity * (in_.t - deck_.t);
  if (in_.t - deck_.t > 2.0) d.heave = d.heave_rate = d.roll = d.pitch = 0.0;  // stale: assume the mean
  return d;
}

Vec3 Mission::homeNow() const {
  if (!ship_) return home_;
  const DeckState d = deckNow();
  return {d.position.x(), d.position.y(), 0.0};
}

bt::Status Mission::recover(bool entering) {
  DeckState d = deckNow();
  if (in_.target_valid) {  // the camera sees the spot: steer onto it relative to the vehicle
    d.position = in_.nav.p.head<2>() + in_.target_offset;
    d.velocity = in_.target_velocity;
  }
  const Vec3 spot(d.position.x(), d.position.y(), -d.heave);
  const Vec3 deck_velocity(d.velocity.x(), d.velocity.y(), -d.heave_rate);
  if (entering) {
    descending_ = deck_waiting_ = false;
    still_since_ = -1.0;
  }
  const auto quiet = [](const DeckPredictor::Motion& m, double factor) {
    return m.roll <= factor * kMaxRoll && m.pitch <= factor * kMaxPitch && m.heave_rate <= factor * kMaxHeaveRate;
  };
  route_.clear();
  route_goal_ = Vec3(spot.x(), spot.y(), -kDeckHold);  // home, and close: no wing transition
  if (!descending_) {
    guidance_ = {GuidanceMode::Goto, route_goal_, Vec3(d.velocity.x(), d.velocity.y(), 0.0)};
    const bool holding = (in_.nav.p - guidance_.target).head<2>().norm() < 2.0 &&
                         std::abs(in_.nav.p.z() - guidance_.target.z()) < 1.5 && (in_.nav.v.head<2>() - d.velocity).norm() < 1.0;
    if (!holding) return bt::Status::Running;
    if (s_.deck_window) {
      if (!predictor_.ready()) return bt::Status::Running;
      const DeckPredictor::Motion m = predictor_.worstAhead(in_.t, kDescentTime);
      if (!quiet(m, 1.0)) {
        if (!deck_waiting_) log("deck_wait", "predicted roll " + fmt(m.roll * 180.0 / kPi) + " deg, heave rate " + fmt(m.heave_rate) + " m/s");
        deck_waiting_ = true;
        return bt::Status::Running;
      }
      log("deck_window_open", "quiet for the next " + fmt(kDescentTime) + " s");
    }
    descending_ = true;
    deck_waiting_ = false;
    still_since_ = -1.0;
    return bt::Status::Running;
  }
  guidance_ = {GuidanceMode::Land, spot, deck_velocity};
  if (s_.deck_window && in_.height_agl > kWaveOffBelow) {
    const double left = (in_.height_agl - kDeckSlowBelow) / kDeckFast + kDeckSlowBelow / kDeckSlow;
    if (!quiet(predictor_.worstAhead(in_.t, std::max(left, 1.0)), kWaveOffMargin)) {
      ++wave_offs_;
      log("wave_off", "deck moving more than predicted, " + fmt(in_.height_agl) + " m above it");
      descending_ = false;
      return bt::Status::Running;
    }
  }
  if (!landedFor(1.0)) return bt::Status::Running;
  guidance_ = {GuidanceMode::Idle, in_.nav.p};
  airborne_ = false;
  flying_ = false;
  log("landed", "on deck, " + fmt((in_.nav.p - spot).head<2>().norm()) + " m from the landing spot (estimated)");
  return bt::Status::Success;
}

void Mission::log(std::string kind, std::string detail) {
  events_.push_back({in_.t, std::move(kind), std::move(detail)});
}

}  // namespace kestrel
