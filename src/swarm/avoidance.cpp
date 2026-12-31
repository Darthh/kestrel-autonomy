#include "kestrel/avoidance.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <utility>

namespace kestrel {
namespace {

constexpr double kMinOpening = 1.0;   // m/s the gap must open at when two vehicles are already too close
constexpr double kLeftPenalty = 0.5;  // m/s-equivalent cost of passing on the left
constexpr double kStick = 1.0;        // cost per m/s of change from the held velocity: once begun, an escape is kept
constexpr double kDescendPenalty = 2.0;  // m/s-equivalent: rather climb than descend, the ground is below
constexpr double kSenseTie = 2.0;     // m: closer in altitude than this, neither knows which one is higher
constexpr double kInf = std::numeric_limits<double>::infinity();

}  // namespace

std::pair<double, double> timesInside(const Vec3& d, const Vec3& w, double r, double h, double tau) {
  // Horizontal: |d + w t| = r  ->  (w.w) t^2 + 2 (d.w) t + (d.d - r^2) = 0
  const Vec2 dh = d.head<2>(), wh = w.head<2>();
  const double a = wh.squaredNorm(), b = 2.0 * dh.dot(wh), c = dh.squaredNorm() - r * r;
  double h0 = -kInf, h1 = kInf;
  if (a < 1e-12) {
    if (c >= 0.0) return {kInf, -kInf};
  } else {
    const double disc = b * b - 4.0 * a * c;
    if (disc < 0.0) return {kInf, -kInf};
    // Modified tau (r^2 - |d|^2) / (d.w) falls to tau before the cylinder's edge, at the first root of
    // (w.w) t^2 + (2 d.w + tau w.w) t + (d.d + tau d.w - r^2) = 0; with no tau that is the edge.
    h0 = (-b - tau * a - std::sqrt(disc + sq(tau * a))) / (2.0 * a);
    h1 = (-b + std::sqrt(disc)) / (2.0 * a);
  }
  // Vertical: |d_z + w_z t| = h
  double z0 = -kInf, z1 = kInf;
  if (std::abs(w.z()) < 1e-12) {
    if (std::abs(d.z()) >= h) return {kInf, -kInf};
  } else {
    z0 = std::min((-h - d.z()) / w.z(), (h - d.z()) / w.z());
    z1 = std::max((-h - d.z()) / w.z(), (h - d.z()) / w.z());
  }
  return {std::max(h0, z0), std::min(h1, z1)};
}

namespace {

// Seconds until the relative path first enters the cylinder, or +inf if it does not within the
// horizon. Already inside: 0.
double timeToConflict(const Vec3& d, const Vec3& w, double r, double h, double horizon) {
  const auto [enter, exit] = timesInside(d, w, r, h);
  if (enter > exit || exit < 0.0 || enter > horizon) return kInf;
  return std::max(enter, 0.0);
}

// The same against a neighbour at velocity `v` that turns at `turn` rad/s and may straighten out at any
// moment, after half a turn at the latest: d is our position relative to it, u our velocity. The arc is
// taken as chords, and from the start of each the straight line on from there is tried too: often enough
// that those lines, `horizon` seconds out, leave no gap between them wider than the volume.
double timeToTurning(Vec3 d, const Vec3& u, Vec3 v, double turn, double r, double h, double horizon) {
  const double until = std::min(horizon, kPi / std::abs(turn));
  double first = kInf, t = 0.0;
  while (t < std::min(until, first)) {
    first = std::min(first, t + timeToConflict(d, u - v, r, h, horizon - t));
    const double dt = std::min(until - t, std::clamp(2.0 * r / (std::abs(turn) * std::max(v.norm(), 1.0) * (horizon - t)), 0.1, 1.0));
    const double a = turn * dt, s = std::sin(a), c = std::cos(a);
    Vec3 mean = v;  // over the chord
    mean.head<2>() = Vec2(s * v.x() - (1.0 - c) * v.y(), (1.0 - c) * v.x() + s * v.y()) / a;
    first = std::min(first, t + timeToConflict(d, u - mean, r, h, dt));
    d += (u - mean) * dt;
    v.head<2>() = Vec2(c * v.x() - s * v.y(), s * v.x() + c * v.y());
    t += dt;
  }
  return first;
}

}  // namespace

Vec3 avoidVelocity(const Vec3& p, const Vec3& v, const Vec3& preferred, double sigma,
                   const std::vector<Neighbour>& all, const AvoidParams& params, const Vec3& held) {
  const Vec3 keep = held.allFinite() ? held : v;
  // In a large fleet most are too far off for any velocity considered here to meet them.
  std::vector<Neighbour> neighbours;
  neighbours.reserve(all.size());
  const double own_speed = v.norm();
  for (const Neighbour& n : all) {
    const double top = 2.0 * params.max_speed + own_speed + n.v.norm();
    const double ahead = std::max(n.lookahead, params.horizon * std::max(1.0, n.v.norm() / params.max_speed)) + params.lag;
    const double r = std::max(n.radius, params.radius) + 3.0 * (sigma + n.sigma);
    if ((p - n.p).head<2>().norm() <= r + top * ahead) neighbours.push_back(n);
  }
  // Only against a neighbour that does not give way: between drones that share the avoiding,
  // each choosing afresh from the same picture is what keeps their choices mirrored.
  const double stick = std::any_of(all.begin(), all.end(), [](const Neighbour& n) { return !n.gives_way; }) ? kStick : 0.0;
  // Earliest conflict for candidate velocity u, using the reciprocal relative velocity 2u - v - v_j,
  // or u - v_j against a neighbour that keeps its course; v_j drops to zero once it stops.
  // Any conflict within `enough` seconds rules u out, so the search need not go on to find the first.
  const auto conflict = [&](const Vec3& u, double enough = 0.0) {
    double first = kInf;
    for (const Neighbour& n : neighbours) {
      const double margin = 3.0 * (sigma + n.sigma);
      const double r = (n.radius > 0.0 ? n.radius : params.radius) + margin;
      const double h = (n.height > 0.0 ? n.height : params.height) + margin;
      const Vec3 d0 = p - n.p;
      Vec3 d = d0;
      Vec3 own = u;
      if (n.gives_way) {
        own = 2.0 * u - v;
        // A climb or descent counts only away from the neighbour (NED: the lower one, larger z,
        // goes down), which it, running the same rule, mirrors; otherwise both might climb.
        if (std::abs(d.z()) < kSenseTie || (u.z() - v.z()) * d.z() <= 0.0) own.z() = v.z();
      }
      // Look further ahead for a fast neighbour (an intruder): as far as the horizon at our own top speed.
      const double horizon = n.lookahead > 0.0 ? n.lookahead : params.horizon * std::max(1.0, n.v.norm() / params.max_speed);
      const double moving = std::clamp(n.stops_in, 0.0, horizon);
      const Vec3 w = moving > 0.0 ? Vec3(own - n.v) : own;
      // shortcut: the settling drift (v - own) * lag is taken at once, not spread over the first lag seconds.
      if (params.lag > 0.0) d += (v - own) * params.lag;
      double t = timeToConflict(d, w, r, h, moving);
      if (!std::isfinite(t) && moving < horizon) {
        t = moving + timeToConflict(d + w * moving, own, r, h, horizon - moving);
      }
      if (n.turn != 0.0 && t > 0.0) t = std::min(t, timeToTurning(d, own, n.v, n.turn, r, h, moving));
      // Already too close: only velocities that open the gap briskly, across or up and down, count as conflict-free.
      if (t == 0.0) {
        const double across = d0.head<2>().norm() > 1e-6 ? d0.head<2>().normalized().dot(w.head<2>()) : 0.0;
        const double apart = std::abs(d0.z()) > 1e-6 ? std::copysign(1.0, d0.z()) * w.z() : 0.0;
        if (std::max(across, apart) >= kMinOpening) t = kInf;
      }
      first = std::min(first, t);
      if (first < enough) return first;
    }
    return first;
  };

  Vec3 pref = preferred;
  if (pref.head<2>().norm() > params.max_speed) pref.head<2>() *= params.max_speed / pref.head<2>().norm();
  if (!std::isfinite(conflict(pref))) return pref;  // no conflict: fly as commanded

  Vec3 best = pref;
  double best_cost = kInf;
  constexpr int kSpeeds = 8, kHeadings = 32;
  static const auto ways = [] {  // cosine and sine of each heading
    std::array<std::pair<double, double>, kHeadings> out;
    for (int hi = 0; hi < kHeadings; ++hi) {
      const double a = 2.0 * kPi * hi / kHeadings;
      out[static_cast<std::size_t>(hi)] = {std::cos(a), std::sin(a)};
    }
    return out;
  }();
  // Vertical options are absolute: the preferred one, or a full climb or descent. Relative to
  // the preferred one, the altitude hold pulling back would cancel most of the climb.
  // Never under a neighbour's own well-clear volume: it is taller than a small drone flies above the ground.
  const bool descend = std::none_of(neighbours.begin(), neighbours.end(), [](const Neighbour& n) { return n.height > 0.0; });
  for (const double vz : {pref.z(), -params.max_climb, descend ? params.max_climb : pref.z()}) {
    for (int si = 0; si <= kSpeeds; ++si) {
      const double speed = params.max_speed * si / kSpeeds;
      for (int hi = 0; hi < (si == 0 ? 1 : kHeadings); ++hi) {
        const auto& [north, east] = ways[static_cast<std::size_t>(hi)];
        const Vec3 u(speed * north, speed * east, vz);
        // Free candidates compete on closeness to the preferred velocity; unavoidable ones pay
        // heavily, more the sooner their conflict comes.
        // Straying from the held velocity costs too, or against a noisy track the choice flips
        // between escapes (up, down, left, right) every frame and the vehicle commits to none.
        const double strays = (u - pref).norm() + stick * (u - keep).norm();
        const auto costAt = [&](double t) {
          double cost = strays + (std::isfinite(t) ? 1000.0 + 100.0 / std::max(t, 0.05) : 0.0);
          // Rules of the road: between equal choices, pass on the right. Without it, two vehicles
          // meeting head-on can both swerve to the same side and keep meeting.
          if (pref.x() * u.y() - pref.y() * u.x() < 0.0) cost += kLeftPenalty;
          if (u.z() > pref.z() + 1e-9) cost += kDescendPenalty;  // NED: larger z is lower
          return cost;
        };
        if (costAt(kInf) >= best_cost) continue;  // it could not win even without a conflict
        const double cost = costAt(conflict(u, best_cost < 1000.0 ? kInf : 0.0));
        if (cost < best_cost) {
          best_cost = cost;
          best = u;
        }
      }
    }
  }
  return best;
}

}  // namespace kestrel
