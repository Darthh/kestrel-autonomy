#include <gtest/gtest.h>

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
