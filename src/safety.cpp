#include "kestrel/safety.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace kestrel {

std::string SafetyMonitor::violation(const Vec3& accel, const NavState& nav, double sigma_h, double height_agl,
                                     bool near_ground, double t) const {
  // Backup-maneuver check: follow the command for `kCommit` seconds, then brake as hard as
  // allowed until stopped. If every point of that path is safe, the command is allowed.
  // This only intervenes at the last moment, so the behavior tree keeps authority.
  constexpr double kCommit = 0.5, kStep = 0.1, kMaxBrakeTime = 20.0;
  const double three_sigma = 3.0 * sigma_h;
  // How far a point is past each limit (> 0 means in violation).
  const auto fence_excess = [&](const Vec3& q) {
    return (q.head<2>() - limits_.fence_center).norm() + three_sigma + limits_.fence_margin - limits_.fence_radius;
  };
  const auto zone_excess = [&](const Vec3& q, double at) {
    double worst = -std::numeric_limits<double>::infinity();
    for (const Zone& z : limits_.zones) {
      if (z.activeAt(at)) worst = std::max(worst, z.radius + three_sigma + limits_.zone_margin - (q.head<2>() - z.center).norm());
    }
    return worst;
  };
  // Already past a limit: allow anything that does not go deeper, so the vehicle can leave or land.
  constexpr double kTol = 1e-6;
  const double fence_allowed = std::max(0.0, fence_excess(nav.p)) + kTol;
  const double zone_allowed = std::max(0.0, zone_excess(nav.p, t)) + kTol;
  Vec3 p = nav.p, v = nav.v;
  const int steps = static_cast<int>(std::lround((kCommit + kMaxBrakeTime) / kStep));
  for (int k = 1; k <= steps; ++k) {
    const double tau = k * kStep;
    Vec3 a = accel;
    if (tau > kCommit) {
      const double speed = v.head<2>().norm();
      if (speed < 0.2 && std::abs(v.z()) < 0.2) break;  // stopped: the rest is hover
      a.head<2>() = speed > 0.0 ? Vec2(-limits_.brake_accel * v.head<2>() / speed) : Vec2::Zero();
      a.z() = -2.0 * v.z();
    }
    v += a * kStep;
    p += v * kStep;
    if (fence_excess(p) > fence_allowed) return "fence";
    if (zone_excess(p, t + tau) > zone_allowed) return "no_fly_zone";
    if (!near_ground && height_agl - (p.z() - nav.p.z()) < limits_.min_agl) return "terrain";
  }
  return "";
}

Vec3 SafetyMonitor::filter(const Vec3& accel_cmd, const NavState& nav, double sigma_h, double height_agl,
                           bool near_ground, double t) {
  const std::string reason = violation(accel_cmd, nav, sigma_h, height_agl, near_ground, t);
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
  // Brake horizontally; hold altitude, or climb if the problem is the ground.
  Vec3 safe = Vec3::Zero();
  safe.head<2>() = -2.0 * nav.v.head<2>();
  const double n = safe.head<2>().norm();
  if (n > limits_.brake_accel) safe.head<2>() *= limits_.brake_accel / n;
  safe.z() = reason == "terrain" ? -3.0 : std::clamp(-2.0 * nav.v.z(), -3.0, 3.0);
  return safe;
}

}  // namespace kestrel
