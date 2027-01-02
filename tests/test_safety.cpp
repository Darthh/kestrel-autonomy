#include <gtest/gtest.h>

#include <memory>

#include "kestrel/rng.hpp"
#include "kestrel/safety.hpp"

using namespace kestrel;

namespace {

// A wing cruising north at 20 m/s toward an 800 m fence; its loiter circle is 58 m in radius.
NavState cruisingNorthAt(double north) {
  NavState nav;
  nav.p = Vec3(north, 0, -60);
  nav.v = Vec3(20, 0, 0);
  return nav;
}

}  // namespace

TEST(SafetyMonitor, TurnsAWingAwayFromTheFenceInsteadOfBraking) {
  SafetyMonitor monitor{SafetyLimits{}};
  monitor.setWingMode(true);
  // Room for a full loiter circle either way: hold straight on.
  EXPECT_EQ(monitor.filter(Vec3::Zero(), cruisingNorthAt(600), 1.0, 60.0, false, 0.0), Vec3::Zero());
  EXPECT_FALSE(monitor.overriding());
  // 60 m short: neither circle fits any more, so it banks at the limit without slowing down.
  const Vec3 out = monitor.filter(Vec3::Zero(), cruisingNorthAt(740), 1.0, 60.0, false, 1.0);
  EXPECT_TRUE(monitor.overriding());
  EXPECT_EQ(monitor.reason(), "fence");
  EXPECT_NEAR(out.x(), 0.0, 1e-9);
  EXPECT_NEAR(std::abs(out.y()), SafetyLimits{}.wing_lateral, 1e-9);
}

TEST(SafetyMonitor, TurnsAWingTheWayThatStaysClearLonger) {
  SafetyLimits limits;
  limits.zones = {{Vec2(785, 20), 10.0, 0.0}};  // ahead and to the right, inside the right-hand circle
  SafetyMonitor monitor(limits);
  monitor.setWingMode(true);
  const Vec3 out = monitor.filter(Vec3::Zero(), cruisingNorthAt(740), 1.0, 60.0, false, 0.0);
  EXPECT_TRUE(monitor.overriding());
  EXPECT_LT(out.y(), 0.0);  // left, to the west, away from the zone
}

TEST(SafetyMonitor, AnswersTheSameWhetherOrNotItFliesTheWholeManoeuvre) {
  // It does not fly the manoeuvre when nothing is near. A zone on top of the drone that never opens makes it do so all the same.
  Zone never{Vec2::Zero(), 1.0, 1e9};
  Rng rng(5);
  const auto any = [&](double low, double high) { return low + (high - low) * rng.uniform(); };
  int stopped = 0, left_alone = 0;
  for (int k = 0; k < 20000; ++k) {
    SafetyLimits limits;
    limits.fence_radius = any(50, 900);
    if (k % 2 == 0) limits.zones = {{Vec2(any(-400, 400), any(-400, 400)), any(10, 80), any(-5, 20)}};
    if (k % 5 == 0) limits.zones.push_back(areaZone({{-300, -300}, {any(200, 400), -250}, {300, 300}, {-250, any(200, 400)}}, true));
    if (k % 3 == 0) {
      const double n = any(-200, 200), e = any(-200, 200);
      limits.buildings = std::make_shared<const Buildings>(std::vector<Building>{{{{n, e}, {n + 20, e}, {n + 20, e + 30}, {n, e + 30}}, 0.0, any(20, 90)}});
    }
    limits.brake_accel = any(1, 6), limits.wing_lateral = any(2, 9);
    NavState nav;
    nav.p = Vec3(any(-300, 300), any(-300, 300), -any(10, 100));
    const double speed = any(0, 1) * (k % 4 == 0 ? 2.0 : 35.0);
    nav.v = Vec3(speed * std::cos(k), speed * std::sin(k), any(-5, 5));
    const Vec3 accel(any(-8, 8), any(-8, 8), any(-4, 4));
    SafetyLimits near = limits;
    never.center = nav.p.head<2>();
    near.zones.push_back(never);
    SafetyMonitor quick(limits), whole(near);
    const bool wing = k % 7 < 4;
    quick.setWingMode(wing), whole.setWingMode(wing);
    const double sigma = any(0, 5), agl = any(5, 80);
    const bool ground = k % 11 == 0;
    ASSERT_EQ(quick.filter(accel, nav, sigma, agl, ground, 0.0), whole.filter(accel, nav, sigma, agl, ground, 0.0)) << k;
    ASSERT_EQ(quick.reason(), whole.reason()) << k;
    ++(quick.overriding() ? stopped : left_alone);
  }
  EXPECT_GT(stopped, 2000);
  EXPECT_GT(left_alone, 2000);
}
