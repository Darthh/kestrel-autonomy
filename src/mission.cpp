#include "kestrel/mission.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace kestrel {
namespace {

constexpr double kPosGain = 0.5;        // 1/s, position error -> velocity setpoint
constexpr double kVelGain = 1.8;        // 1/s, velocity error -> acceleration
constexpr double kMaxAccelH = 4.0;      // m/s^2
constexpr double kMaxAccelV = 3.0;      // m/s^2
constexpr double kClimbRate = 3.0;      // m/s
constexpr double kLandFast = 1.5;       // m/s descent above kLandFastAbove
constexpr double kLandSlow = 0.5;       // m/s final descent
constexpr double kLandFastAbove = 6.0;  // m
constexpr double kAcceptRadius = 4.0;   // m, waypoint reached
constexpr double kFenceBuffer = 5.0;    // m, kept clear of the fence on top of 3-sigma and braking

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

Mission::Mission(const Scenario& scenario) : s_(scenario) {
  // Lawnmower rows run north-south at fixed east offsets, alternating direction.
  const auto [n0, e0, n1, e1] = s_.survey;
  const double z = -s_.altitude;
  const int rows = static_cast<int>(std::floor(std::abs(e1 - e0) / s_.survey_spacing + 1e-9)) + 1;
  const double step = e1 >= e0 ? s_.survey_spacing : -s_.survey_spacing;
  for (int r = 0; r < rows; ++r) {
    const double e = e0 + r * step;
    const bool forward = r % 2 == 0;
    waypoints_.emplace_back(forward ? n0 : n1, e, z);
    waypoints_.emplace_back(forward ? n1 : n0, e, z);
  }

  using bt::Action;
  using bt::Condition;
  using bt::Status;
  const Vec3 above_home(home_.x(), home_.y(), z);

  auto emergency_required = std::make_unique<Condition>("EmergencyRequired", [this] {
    if (!emergency_ && airborne_ && !in_.imu_ok) {
      emergency_ = true;
      log("emergency", "imu_fault: a gyro or accelerometer axis is stuck");
    } else if (!emergency_ && airborne_ && in_.battery < s_.battery_critical) {
      emergency_ = true;
      log("emergency", "battery_critical: " + fmt(in_.battery) + "%");
    }
    return emergency_;
  });
  auto takeoff = std::make_unique<Action>("Takeoff", [this, above_home](bool entering) {
    const Status s = flyTo(above_home, 2.0, entering);
    if (s == Status::Success) {
      airborne_ = true;
      log("takeoff_complete");
    }
    return s;
  });
  auto survey = std::make_unique<Action>("Survey", [this](bool) {
    while (next_wp_ < waypoints_.size() && reached(waypoints_[next_wp_], kAcceptRadius)) {
      ++next_wp_;
      log("waypoint", std::to_string(next_wp_) + "/" + std::to_string(waypoints_.size()));
    }
    if (next_wp_ == waypoints_.size()) {
      if (!survey_done_) log("survey_complete");
      survey_done_ = true;
      return Status::Success;
    }
    guidance_ = {GuidanceMode::Goto, waypoints_[next_wp_]};
    return Status::Running;
  });
  auto fly_home = [this, above_home] {
    return std::make_unique<Action>("FlyHome", [this, above_home](bool e) { return flyTo(above_home, kAcceptRadius, e); });
  };
  auto land_home = [this] {
    return std::make_unique<Action>("Land", [this](bool e) { return land(home_, e); });
  };

  root_ = bt::composite<bt::Fallback>(
      "Root",
      bt::composite<bt::Sequence>(
          "EmergencyLand", std::move(emergency_required),
          std::make_unique<Action>("LandInPlace", [this](bool e) { return land(in_.nav.p, e); })),
      bt::composite<bt::Sequence>(
          "ReturnToHome", std::make_unique<Condition>("RthRequired", [this] { return rthRequired(); }),
          fly_home(), land_home()),
      bt::composite<bt::Sequence>("Mission", std::move(takeoff), std::move(survey), fly_home(), land_home()));
}

void Mission::tick(const MissionInputs& in) {
  in_ = in;
  if (in.link_ok) last_link_ = in.t;
  if (finished_) return;

  const bt::Status status = root_->tick();
  if (status == bt::Status::Success || status == bt::Status::Failure) {
    finished_ = true;
    if (status == bt::Status::Failure) {
      outcome_ = "failed";
    } else if (emergency_) {
      outcome_ = "emergency_land";
    } else if (survey_done_) {
      outcome_ = "completed";
    } else {
      outcome_ = "rth:" + rth_reason_;
    }
    log("finished", outcome_);
    return;
  }
  const std::string previous = path_;
  path_ = bt::activePath(*root_);
  if (path_ != previous) log("behavior", path_);
}

Vec3 Mission::accelCommand(const NavState& nav) const {
  if (guidance_.mode == GuidanceMode::Idle) return Vec3::Zero();
  Vec3 v_des = kPosGain * (guidance_.target - nav.p);
  limitHorizontal(v_des, s_.cruise_speed);
  if (guidance_.mode == GuidanceMode::Land) {
    v_des.z() = in_.height_agl > kLandFastAbove ? kLandFast : kLandSlow;  // NED: +z is down
  }
  v_des.z() = std::clamp(v_des.z(), -kClimbRate, kLandFast);
  Vec3 a = kVelGain * (v_des - nav.v);
  limitHorizontal(a, kMaxAccelH);
  a.z() = std::clamp(a.z(), -kMaxAccelV, kMaxAccelV);
  return a;
}

bool Mission::rthRequired() {
  if (!rth_reason_.empty()) return true;
  if (!airborne_ || survey_done_) return false;

  const double sigma = horizontalSigma(in_.pos_cov);
  std::string reason;
  std::string detail;
  if (geofenceAtRisk()) {
    reason = "geofence";
    detail = fmt((in_.nav.p - home_).head<2>().norm()) + " m from home, sigma " + fmt(sigma) + " m";
  } else if (sigma > s_.nav_sigma_max) {
    reason = "nav_degraded";
    detail = "horizontal sigma " + fmt(sigma) + " m";
  } else if (in_.t - last_link_ > s_.link_timeout) {
    reason = "link_lost";
    detail = "no heartbeat for " + fmt(in_.t - last_link_) + " s";
  } else if (in_.battery < s_.battery_reserve + returnCost()) {
    reason = "battery_low";
    detail = fmt(in_.battery) + "% left, return needs " + fmt(returnCost()) + "%";
  }
  if (reason.empty()) return false;
  rth_reason_ = reason;
  log("rth", reason + ": " + detail);
  return true;
}

bool Mission::geofenceAtRisk() const {
  // Turn back while the 3-sigma position bound plus braking distance is still inside the fence.
  const double dist = (in_.nav.p - home_).head<2>().norm();
  const double speed = in_.nav.v.head<2>().norm();
  const double braking = speed * speed / (2.0 * kMaxAccelH);
  return dist + 3.0 * horizontalSigma(in_.pos_cov) + braking + kFenceBuffer >= s_.fence_radius;
}

double Mission::returnCost() const {
  // Cruise home, descend at about 1 m/s on average, plus 15 s margin, all at the cruise drain rate.
  const double dist = (in_.nav.p - home_).head<2>().norm();
  const double seconds = dist / s_.cruise_speed + s_.altitude / 1.0 + 15.0;
  return seconds * (s_.battery_drain_hover + s_.battery_drain_speed2 * sq(s_.cruise_speed));
}

bool Mission::reached(const Vec3& target, double tolerance) const {
  const Vec3 e = target - in_.nav.p;
  return e.head<2>().norm() < tolerance && std::abs(e.z()) < 2.0;
}

bool Mission::landedFor(double seconds) {
  const bool still = in_.height_agl < 0.6 && std::abs(in_.nav.v.z()) < 0.3;
  if (!still) {
    still_since_ = -1.0;
    return false;
  }
  if (still_since_ < 0.0) still_since_ = in_.t;
  return in_.t - still_since_ >= seconds;
}

bt::Status Mission::flyTo(const Vec3& target, double tolerance, bool entering) {
  if (entering) guidance_ = {GuidanceMode::Goto, target};
  return reached(target, tolerance) ? bt::Status::Success : bt::Status::Running;
}

bt::Status Mission::land(const Vec3& target, bool entering) {
  if (entering) {
    guidance_ = {GuidanceMode::Land, target};
    still_since_ = -1.0;
  }
  if (!landedFor(1.0)) return bt::Status::Running;
  guidance_ = {GuidanceMode::Idle, in_.nav.p};
  airborne_ = false;
  log("landed", fmt((in_.nav.p - home_).head<2>().norm()) + " m from home (estimated)");
  return bt::Status::Success;
}

void Mission::log(std::string kind, std::string detail) {
  events_.push_back({in_.t, std::move(kind), std::move(detail)});
}

}  // namespace kestrel
