#include "kestrel/platform.hpp"

#include <algorithm>
#include <array>
#include <cmath>

#include "kestrel/terrain.hpp"

namespace kestrel {
namespace {

// Notional figures (aircraft bank 60 and 30 degrees, climb 50 and 8 m/s). DIS: domain 1 land, 2 air; land category 1 tank, 2 armoured fighting vehicle,
// 28 air defence; air category 1 fighter, 20 attack helicopter.
const std::array<PlatformKind, 5>& kinds() {
  static const std::array<PlatformKind, 5> k{{
      {"tank", false, 18.0, {1, 1, -1, 1, 0, 0, 0}, 0, 0.0, 0.0, 0.0, 0.0},
      {"apc", false, 20.0, {1, 1, -1, 2, 0, 0, 0}, 0, 0.0, 0.0, 0.0, 0.0},
      {"sam", false, 15.0, {1, 1, -1, 28, 0, 0, 0}, 2, 600.0, 300.0, 0.5, 10.0},
      {"jet", true, 250.0, {1, 2, -1, 1, 0, 0, 0}, 0, 0.0, 0.0, 0.0, 0.0, 60.0 * kPi / 180.0, 50.0, false},
      {"helo", true, 80.0, {1, 2, -1, 20, 0, 0, 0}, 0, 0.0, 0.0, 0.0, 0.0, 30.0 * kPi / 180.0, 8.0, true},
  }};
  return k;
}
constexpr double kMaxGrade = 0.6;     // rise over run at which a ground platform is down to kSlowest
constexpr double kSlowest = 0.25;     // share of its speed left on the steepest slopes
constexpr double kGradeLook = 5.0;    // m ahead over which the grade is measured

}  // namespace

const PlatformKind* platformKind(const std::string& name) {
  const auto& k = kinds();
  const auto it = std::find_if(k.begin(), k.end(), [&](const PlatformKind& x) { return name == x.name; });
  return it == k.end() ? nullptr : &*it;
}

void Platform::step(double dt, const Terrain& terrain) {
  if (spec().air) return fly(dt);
  p.z() = -terrain.height(p.x(), p.y());  // from the first step, so its velocity has no jump
  const Vec3 was = p;
  double go = speed * dt;
  if (next < route.size()) {
    const Vec2 to = (route[next] - p).head<2>();
    if (to.norm() > 1e-9) {
      const Vec2 ahead = p.head<2>() + kGradeLook * to.normalized();
      const double grade = std::abs(terrain.height(ahead.x(), ahead.y()) - terrain.height(p.x(), p.y())) / kGradeLook;
      go *= std::max(kSlowest, 1.0 - (1.0 - kSlowest) * grade / kMaxGrade);
    }
  }
  // Bounded, so a looped route of no length cannot spin forever.
  for (std::size_t legs = 0; go > 0.0 && next < route.size() && legs <= 2 * route.size(); ++legs) {
    const Vec3 target(route[next].x(), route[next].y(), p.z());  // distance along the ground is horizontal
    const Vec3 to = target - p;
    const double d = to.norm();
    if (d <= go) {
      p = target;
      go -= d;
      if (++next >= route.size() && loop) next = 0;  // round again
    } else {
      p += to * (go / d);
      go = 0.0;
    }
  }
  p.z() = -terrain.height(p.x(), p.y());
  v = dt > 0.0 ? Vec3((p - was) / dt) : Vec3::Zero();
  if (v.head<2>().norm() > 0.1) heading = std::atan2(v.y(), v.x());
}

void Platform::follow(const Platform& lead, double dt, const Terrain& terrain) {
  p.z() = -terrain.height(p.x(), p.y());
  const Vec3 was = p;
  const Vec2 forward(std::cos(lead.heading), std::sin(lead.heading)), right(-forward.y(), forward.x());
  const Vec2 to = lead.p.head<2>() + slot.x() * forward + slot.y() * right - p.head<2>();
  const double go = spec().max_speed * dt;
  p.head<2>() += to.norm() <= go ? to : Vec2(to * (go / to.norm()));
  p.z() = -terrain.height(p.x(), p.y());
  v = dt > 0.0 ? Vec3((p - was) / dt) : Vec3::Zero();
  heading = v.head<2>().norm() > 0.1 ? std::atan2(v.y(), v.x()) : lead.heading;
}

void Platform::fly(double dt) {
  const Vec3 was = p;
  const PlatformKind& k = spec();
  if (speed > 0.0 && dt > 0.0) {
    const double rate = kGravity * std::tan(k.max_bank) / speed;  // rad/s
    const double radius = speed / rate;
    auto last = [&] { return !loop && next + 1 >= route.size(); };
    auto target = [&] { return route[std::min(next, route.size() - 1)]; };
    if (!last() && (target() - p).head<2>().norm() <= std::max(radius, speed * dt)) {
      next = next + 1 < route.size() ? next + 1 : 0;  // fly-by; a loop wraps to its first point
    }
    const Vec3 to = target() - p;
    if (k.hovers && last() && to.head<2>().norm() <= radius) {
      // A helicopter slows onto its last point and hovers there.
      const double d = to.norm();
      p += d <= speed * dt ? to : Vec3(to * (speed * dt / d));
      if (d <= speed * dt) next = route.size();
    } else {
      const double want = std::atan2(to.y(), to.x());
      heading += std::clamp(wrapPi(want - heading), -rate * dt, rate * dt);
      p.head<2>() += speed * dt * Vec2(std::cos(heading), std::sin(heading));
      p.z() += std::clamp(to.z(), -k.max_climb * dt, k.max_climb * dt);
    }
  }
  v = dt > 0.0 ? Vec3((p - was) / dt) : Vec3::Zero();
}

}  // namespace kestrel
