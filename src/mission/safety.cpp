#include "kestrel/safety.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace kestrel {

std::string SafetyMonitor::violation(const Vec3& accel, const NavState& nav, double sigma_h, double height_agl,
                                     bool near_ground, double t, int turn, double* broke_at) const {
  // Backup-maneuver check: follow the command for `kCommit` seconds, then fly the backup. In
  // hover it brakes as hard as allowed until stopped; in wing flight it turns at the bank limit
  // until it has flown a full loiter circle. If every point of that path is safe, the command
  // is allowed. This only intervenes at the last moment, so the behavior tree keeps authority.
  constexpr double kCommit = 0.5, kStep = 0.1, kMaxBrakeTime = 20.0, kMaxTurnTime = 60.0;
  const double three_sigma = 3.0 * sigma_h;
  // How far a point is past each limit (> 0 means in violation).
  const auto fence_excess = [&](const Vec3& q) {
    return (q.head<2>() - limits_.fence_center).norm() + three_sigma + limits_.fence_margin - limits_.fence_radius;
  };
  const auto zone_excess = [&](const Vec3& q, double at) {
    double worst = -std::numeric_limits<double>::infinity();
    for (const Zone& z : limits_.zones) {
      if (z.activeAt(at)) worst = std::max(worst, z.keep_in || !z.ring.empty() ? z.depth(q.head<2>(), three_sigma + limits_.zone_margin)
                                                                              : z.radius + three_sigma + limits_.zone_margin - (q.head<2>() - z.center).norm());
    }
    return worst;
  };
  const double building_reach = three_sigma + limits_.building_margin;
  const auto building_excess = [&](const Vec3& q) {
    return limits_.buildings ? building_reach - limits_.buildings->clearance(q, building_reach) : 0.0;
  };
  // Mostly nothing is anywhere near, and then the path need not be flown. It stays within `reach`, rounded up: on through the
  // commitment, then to a stop or right across the circle. `drop` is the same up and down.
  const double fastest = nav.v.head<2>().norm() + accel.head<2>().norm() * kCommit;
  const double stop = sq(fastest) / (2.0 * limits_.brake_accel);
  const double circle = 2.2 * std::max(sq(fastest) / limits_.wing_lateral, 2.0 * kStep * fastest) + limits_.wing_lateral;
  const double reach = 1.0 + fastest * (kCommit + 4.0 * kStep) + (turn == 0 ? stop : circle);
  const double drop = 1.2 * (std::abs(nav.v.z()) + std::abs(accel.z()) * kCommit);
  const double room = building_reach + std::hypot(reach, drop);
  const auto zone_far = [&](const Zone& z) { return z.depth(nav.p.head<2>(), three_sigma + limits_.zone_margin) + reach < 0.0; };  // active yet or not
  if (std::isfinite(room) && fence_excess(nav.p) + reach < 0.0 && (near_ground || height_agl - drop > limits_.min_agl) &&
      std::all_of(limits_.zones.begin(), limits_.zones.end(), zone_far) &&
      (!limits_.buildings || limits_.buildings->clearance(nav.p, room) >= room))
    return "";
  // Already past a limit: allow anything that does not go deeper, so the vehicle can leave or land.
  constexpr double kTol = 1e-6;
  const double fence_allowed = std::max(0.0, fence_excess(nav.p)) + kTol;
  const double zone_allowed = std::max(0.0, zone_excess(nav.p, t)) + kTol;
  const double building_allowed = building_excess(nav.p) + kTol;
  // Wing flight: the speed changes only along the track, and the track turns at the lateral
  // acceleration, which takes about kBankLag to roll from one bank to the other.
  constexpr double kBankLag = 0.3;  // s
  const double wl = limits_.wing_lateral;
  const auto right_of_track = [](const Vec3& a, const Vec3& vel) {
    const double sp = vel.head<2>().norm();
    return sp > 0.2 ? (vel.x() * a.y() - vel.y() * a.x()) / sp : 0.0;
  };
  Vec3 p = nav.p, v = nav.v;
  double lat = std::clamp(right_of_track(accel, v), -wl, wl);  // m/s^2 to the right of the track
  double turned = 0.0;  // rad of the loiter circle flown so far
  const int steps = static_cast<int>(std::lround((kCommit + (turn == 0 ? kMaxBrakeTime : kMaxTurnTime)) / kStep));
  for (int k = 1; k <= steps; ++k) {
    const double tau = k * kStep;
    const bool commit = tau <= kCommit;
    const double speed = v.head<2>().norm();
    if (turn == 0) {
      Vec3 a = accel;
      if (!commit) {
        if (speed < 0.2 && std::abs(v.z()) < 0.2) break;  // stopped: the rest is hover
        a = Vec3::Zero();
        if (speed > 0.0) a.head<2>() = -limits_.brake_accel * v.head<2>() / speed;
        a.z() = -2.0 * v.z();
      }
      v += a * kStep;
    } else {
      if (!commit && (turned >= 2.0 * kPi || speed < 0.2)) break;  // round the circle: the rest repeats it
      const Vec2 dir = speed > 0.2 ? Vec2(v.head<2>() / speed) : Vec2(1.0, 0.0);
      const double target = commit ? std::clamp(right_of_track(accel, v), -wl, wl) : turn * wl;
      lat += (target - lat) * std::min(1.0, kStep / kBankLag);
      const double dpsi = std::clamp(lat / std::max(speed, 1.0) * kStep, -0.5, 0.5);
      if (!commit) turned += turn * dpsi;
      const double new_speed = commit ? std::max(0.0, speed + accel.head<2>().dot(dir) * kStep) : speed;
      const double c = std::cos(dpsi), s = std::sin(dpsi);
      v.head<2>() = new_speed * Vec2(c * dir.x() - s * dir.y(), s * dir.x() + c * dir.y());
      v.z() += (commit ? accel.z() : -2.0 * v.z()) * kStep;
    }
    p += v * kStep;
    std::string why;
    if (fence_excess(p) > fence_allowed) why = "fence";
    else if (zone_excess(p, t + tau) > zone_allowed) why = "no_fly_zone";
    else if (building_excess(p) > building_allowed) why = "building";
    else if (!near_ground && height_agl - (p.z() - nav.p.z()) < limits_.min_agl) why = "terrain";
    if (!why.empty()) {
      if (broke_at != nullptr) *broke_at = tau;
      return why;
    }
  }
  return "";
}

Vec3 SafetyMonitor::filter(const Vec3& accel_cmd, const NavState& nav, double sigma_h, double height_agl,
                           bool near_ground, double t) {
  // Level turn at the bank limit, +1 right, -1 left.
  const auto turn_cmd = [&](int dir) {
    const double speed = nav.v.head<2>().norm();
    Vec3 a = Vec3::Zero();
    if (speed > 0.2) a.head<2>() = dir * limits_.wing_lateral * Vec2(-nav.v.y(), nav.v.x()) / speed;
    return a;
  };
  std::string reason;
  if (!wing_) {
    reason = violation(accel_cmd, nav, sigma_h, height_agl, near_ground, t, 0, nullptr);
  } else {
    // Safe if either loiter circle is; otherwise turn the way that, started now, stays clear
    // longer, and keep turning that way until released.
    const std::string right = violation(accel_cmd, nav, sigma_h, height_agl, near_ground, t, 1, nullptr);
    const std::string left = right.empty() ? "" : violation(accel_cmd, nav, sigma_h, height_agl, near_ground, t, -1, nullptr);
    if (!right.empty() && !left.empty()) {
      if (!overriding_) {
        double right_at = std::numeric_limits<double>::infinity(), left_at = right_at;
        violation(turn_cmd(1), nav, sigma_h, height_agl, near_ground, t, 1, &right_at);
        violation(turn_cmd(-1), nav, sigma_h, height_agl, near_ground, t, -1, &left_at);
        turn_ = left_at > right_at ? -1 : 1;
      }
      reason = turn_ > 0 ? right : left;
    }
  }
  if (reason.empty()) {
    overriding_ = false;
    return accel_cmd;
  }
  if (!overriding_) {
    ++overrides_;
    // A short release between corrective climbs is still the same terrain obstruction.
    if (reason != "terrain" || reason_ != reason || t - last_override_ > 5.0) since_ = t;
  }
  last_override_ = t;
  overriding_ = true;
  reason_ = reason;
  // Brake horizontally (in wing flight: turn away); hold altitude, or climb if the problem is the ground.
  Vec3 safe = Vec3::Zero();
  if (wing_) {
    safe = turn_cmd(turn_);
  } else {
    safe.head<2>() = -2.0 * nav.v.head<2>();
    const double n = safe.head<2>().norm();
    if (n > limits_.brake_accel) safe.head<2>() *= limits_.brake_accel / n;
  }
  safe.z() = reason == "terrain" ? -3.0 : std::clamp(-2.0 * nav.v.z(), -3.0, 3.0);
  return safe;
}

}  // namespace kestrel
