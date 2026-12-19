#include "kestrel/platform.hpp"

#include <algorithm>
#include <array>
#include <cmath>

#include "kestrel/terrain.hpp"

namespace kestrel {
namespace {

// Notional figures. DIS: domain 1 land, 2 air; land category 1 tank, 2 armoured fighting vehicle,
// 28 air defence; air category 1 fighter, 20 attack helicopter.
const std::array<PlatformKind, 5>& kinds() {
  static const std::array<PlatformKind, 5> k{{
      {"tank", false, 18.0, {1, 1, -1, 1, 0, 0, 0}, 0, 0.0, 0.0, 0.0, 0.0},
      {"apc", false, 20.0, {1, 1, -1, 2, 0, 0, 0}, 0, 0.0, 0.0, 0.0, 0.0},
      {"sam", false, 15.0, {1, 1, -1, 28, 0, 0, 0}, 2, 600.0, 300.0, 0.5, 10.0},
      {"jet", true, 250.0, {1, 2, -1, 1, 0, 0, 0}, 0, 0.0, 0.0, 0.0, 0.0},
      {"helo", true, 80.0, {1, 2, -1, 20, 0, 0, 0}, 0, 0.0, 0.0, 0.0, 0.0},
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
  const bool air = spec().air;
  if (!air) p.z() = -terrain.height(p.x(), p.y());  // from the first step, so its velocity has no jump
  const Vec3 was = p;
  double go = speed * dt;
  if (!air && next < route.size()) {
    const Vec2 to = (route[next] - p).head<2>();
    if (to.norm() > 1e-9) {
      const Vec2 ahead = p.head<2>() + kGradeLook * to.normalized();
      const double grade = std::abs(terrain.height(ahead.x(), ahead.y()) - terrain.height(p.x(), p.y())) / kGradeLook;
      go *= std::max(kSlowest, 1.0 - (1.0 - kSlowest) * grade / kMaxGrade);
    }
  }
  while (go > 0.0 && next < route.size()) {
    Vec3 target = route[next];
    if (!air) target.z() = p.z();  // distance along the ground is horizontal
    const Vec3 to = target - p;
    const double d = to.norm();
    if (d <= go) {
      p = target;
      go -= d;
      ++next;
    } else {
      p += to * (go / d);
      go = 0.0;
    }
  }
  if (!air) p.z() = -terrain.height(p.x(), p.y());
  v = dt > 0.0 ? Vec3((p - was) / dt) : Vec3::Zero();
  if (v.head<2>().norm() > 0.1) heading = std::atan2(v.y(), v.x());
}

}  // namespace kestrel
