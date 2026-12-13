#include "kestrel/avoidance.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace kestrel {
namespace {

constexpr double kMinOpening = 1.0;   // m/s the gap must open at when two vehicles are already too close
constexpr double kLeftPenalty = 0.5;  // m/s-equivalent cost of passing on the left

// Seconds until the relative path d + w t first comes within r, or +inf if it never does
// within the horizon. Already inside r: 0.
double timeToConflict(const Vec2& d, const Vec2& w, double r, double horizon) {
  if (d.norm() < r) return 0.0;
  // |d + w t| = r  ->  (w.w) t^2 + 2 (d.w) t + (d.d - r^2) = 0
  const double a = w.squaredNorm(), b = 2.0 * d.dot(w), c = d.squaredNorm() - r * r;
  if (a < 1e-12) return std::numeric_limits<double>::infinity();
  const double disc = b * b - 4.0 * a * c;
  if (disc < 0.0) return std::numeric_limits<double>::infinity();
  const double t = (-b - std::sqrt(disc)) / (2.0 * a);
  return t >= 0.0 && t <= horizon ? t : std::numeric_limits<double>::infinity();
}

}  // namespace

Vec2 avoidVelocity(const Vec2& p, const Vec2& v, const Vec2& preferred, double sigma,
                   const std::vector<Neighbour>& neighbours, const AvoidParams& params) {
  // Earliest conflict for candidate velocity u, using the reciprocal relative velocity 2u - v - v_j,
  // or u - v_j against a neighbour that keeps its course; v_j drops to zero once it stops.
  const auto conflict = [&](const Vec2& u) {
    double first = std::numeric_limits<double>::infinity();
    for (const Neighbour& n : neighbours) {
      const double r = params.radius + 3.0 * (sigma + n.sigma);
      const Vec2 d = p - n.p;
      const Vec2 own = n.gives_way ? Vec2(2.0 * u - v) : u;
      const double moving = std::clamp(n.stops_in, 0.0, params.horizon);
      const Vec2 w = moving > 0.0 ? Vec2(own - n.v) : own;
      double t = timeToConflict(d, w, r, moving);
      if (!std::isfinite(t) && moving < params.horizon) {
        t = moving + timeToConflict(d + w * moving, own, r, params.horizon - moving);
      }
      // Already too close: only velocities that open the gap briskly count as conflict-free.
      if (t == 0.0 && d.norm() > 1e-6 && d.normalized().dot(w) >= kMinOpening) t = std::numeric_limits<double>::infinity();
      first = std::min(first, t);
    }
    return first;
  };

  Vec2 pref = preferred;
  if (pref.norm() > params.max_speed) pref *= params.max_speed / pref.norm();
  if (!std::isfinite(conflict(pref))) return pref;  // no conflict: fly as commanded

  Vec2 best = pref;
  double best_cost = std::numeric_limits<double>::infinity();
  constexpr int kSpeeds = 8, kHeadings = 32;
  for (int si = 0; si <= kSpeeds; ++si) {
    const double speed = params.max_speed * si / kSpeeds;
    for (int hi = 0; hi < (si == 0 ? 1 : kHeadings); ++hi) {
      const double a = 2.0 * kPi * hi / kHeadings;
      const Vec2 u(speed * std::cos(a), speed * std::sin(a));
      const double t = conflict(u);
      // Free candidates compete on closeness to the preferred velocity; unavoidable ones pay
      // heavily, more the sooner their conflict comes.
      double cost = (u - pref).norm() + (std::isfinite(t) ? 1000.0 + 100.0 / std::max(t, 0.05) : 0.0);
      // Rules of the road: between equal choices, pass on the right. Without it, two vehicles
      // meeting head-on can both swerve to the same side and keep meeting.
      if (pref.x() * u.y() - pref.y() * u.x() < 0.0) cost += kLeftPenalty;
      if (cost < best_cost) {
        best_cost = cost;
        best = u;
      }
    }
  }
  return best;
}

}  // namespace kestrel
