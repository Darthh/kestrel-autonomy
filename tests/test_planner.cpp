#include <gtest/gtest.h>

#include <string>

#include "kestrel/planner.hpp"
#include "kestrel/safety.hpp"

using namespace kestrel;

namespace {

bool pathClear(const Vec2& start, const std::vector<Vec2>& path, const std::vector<Zone>& zones, double margin) {
  Vec2 from = start;
  for (const Vec2& p : path) {
    if (!segmentClear(from, p, zones, margin, 0.0)) return false;
    from = p;
  }
  return true;
}

}  // namespace

TEST(Planner, FliesStraightWhenNothingIsInTheWay) {
  const auto path = planPath(Vec2(0, 0), Vec2(300, 0), {{Vec2(150, 200), 50.0, 0.0}}, 10.0, 0.0);
  ASSERT_EQ(path.size(), 1u);
  EXPECT_EQ(path[0], Vec2(300, 0));
}

TEST(Planner, RoutesAroundZonesWithShortPaths) {
  const std::vector<Zone> zones = {{Vec2(150, 0), 60.0, 0.0}, {Vec2(260, 60), 40.0, 0.0}};
  const auto path = planPath(Vec2(0, 0), Vec2(400, 0), zones, 10.0, 0.0);
  ASSERT_FALSE(path.empty());
  std::string route;
  for (const Vec2& p : path) route += " (" + std::to_string(p.x()) + ", " + std::to_string(p.y()) + ")";
  SCOPED_TRACE("route:" + route);
  EXPECT_EQ(path.back(), Vec2(400, 0));
  EXPECT_TRUE(pathClear(Vec2(0, 0), path, zones, 9.9));
  double length = 0.0;
  Vec2 from(0, 0);
  for (const Vec2& p : path) {
    length += (p - from).norm();
    from = p;
  }
  EXPECT_LT(length, 520.0);  // straight line is 400 m; a decent detour is far less than the grid staircase
  EXPECT_LE(path.size(), 5u);  // shortcutting leaves a handful of corners
}

TEST(Planner, IgnoresZonesThatAreNotActiveYetAndEscapesFromInsideOne) {
  const std::vector<Zone> later = {{Vec2(150, 0), 60.0, 100.0}};
  EXPECT_EQ(planPath(Vec2(0, 0), Vec2(300, 0), later, 10.0, 50.0).size(), 1u);
  const auto escape = planPath(Vec2(150, 0), Vec2(300, 0), later, 10.0, 120.0);
  EXPECT_FALSE(escape.empty());
}

TEST(Planner, EscapesAZoneOutwardAndNeverCutsThroughIt) {
  // Start just inside the west edge of a big zone, goal due east beyond it. The escape must
  // leave by the nearest edge, not cross the zone to the far side.
  const std::vector<Zone> zones = {{Vec2(0, 200), 150.0, 0.0}};
  const auto path = planPath(Vec2(0, 60), Vec2(0, 450), zones, 10.0, 0.0);
  ASSERT_FALSE(path.empty());
  Vec2 from(0, 60);
  bool left_zone = false;
  for (const Vec2& p : path) {
    const Vec2 mid = 0.5 * (from + p);
    if (left_zone) EXPECT_TRUE(segmentClear(from, p, zones, 9.9, 0.0)) << "re-entered the zone";
    EXPECT_GT((mid - zones[0].center).norm(), 60.0) << "cut through the middle of the zone";
    left_zone = left_zone || !insideAnyZone(p, zones, 10.0, 0.0);
    from = p;
  }
}

TEST(Planner, LeavesAMarginWithoutComingNearerToTheZone) {
  // The safety monitor lets a vehicle that is too close move only away. A circle, and an area with corners.
  for (const Zone& zone : {Zone{Vec2(0, 0), 10.0, 0.0}, areaZone({Vec2(-10, -10), Vec2(10, -10), Vec2(10, 10), Vec2(-10, 10)}, false)}) {
    for (double around = 0.0; around < 2.0 * kPi; around += 0.3) {
      const Vec2 start = 15.0 * Vec2(std::cos(around), std::sin(around));
      const auto path = planPath(start, Vec2(100, 40), {zone}, 10.0, 0.0);
      ASSERT_GT(path.size(), 1u);
      for (double f = 0.0; f < 0.99; f += 0.1) EXPECT_LT(zone.depth(start + (f + 0.1) * (path[0] - start), 0.0), zone.depth(start + f * (path[0] - start), 0.0));
      EXPECT_FALSE(insideAnyZone(path[0], {zone}, 10.0, 0.0));
      for (std::size_t i = 1; i < path.size(); ++i) EXPECT_TRUE(segmentClear(path[i - 1], path[i], {zone}, 9.9, 0.0));
    }
  }
}

TEST(Planner, ReportsAnUnreachableGoal) {
  EXPECT_TRUE(planPath(Vec2(0, 0), Vec2(300, 0), {{Vec2(300, 0), 50.0, 0.0}}, 10.0, 0.0).empty());
}

TEST(SafetyMonitor, LeavesSafeCommandsAlone) {
  SafetyLimits limits;
  limits.zones = {{Vec2(500, 0), 50.0, 0.0}};
  SafetyMonitor monitor(limits);
  NavState nav;
  nav.p = Vec3(0, 0, -40);
  nav.v = Vec3(10, 0, 0);
  const Vec3 cmd(1.0, 0.0, 0.0);
  EXPECT_EQ(monitor.filter(cmd, nav, 1.0, 40.0, false, 0.0), cmd);
  EXPECT_FALSE(monitor.overriding());
}

TEST(SafetyMonitor, BrakesAtTheLastMomentBeforeAZone) {
  SafetyLimits limits;
  limits.zones = {{Vec2(100, 0), 30.0, 0.0}};
  SafetyMonitor monitor(limits);
  NavState nav;
  nav.p = Vec3(0, 0, -40);
  nav.v = Vec3(10, 0, 0);
  // 100 m from the centre: braking now still stops well short, so no intervention yet.
  EXPECT_FALSE((monitor.filter(Vec3(1, 0, 0), nav, 1.0, 40.0, false, 0.0) - Vec3(1, 0, 0)).norm() > 0.0);
  // 55 m from the edge at 10 m/s: following the command any longer would not leave room to stop.
  nav.p.x() = 45.0;
  const Vec3 out = monitor.filter(Vec3(2, 0, 0), nav, 1.0, 40.0, false, 1.0);
  EXPECT_TRUE(monitor.overriding());
  EXPECT_EQ(monitor.reason(), "no_fly_zone");
  EXPECT_LT(out.x(), 0.0);  // braking
  EXPECT_EQ(monitor.overrides(), 1);
}

TEST(SafetyMonitor, LetsAVehicleAlreadyInsideAZoneLeaveOrLandButNotGoDeeper) {
  SafetyLimits limits;
  limits.zones = {{Vec2(0, 0), 60.0, 0.0}};  // popped up over the vehicle
  NavState nav;
  nav.p = Vec3(40, 0, -40);
  SafetyMonitor out_of_zone(limits);
  EXPECT_EQ(out_of_zone.filter(Vec3(2, 0, 0), nav, 1.0, 40.0, false, 0.0), Vec3(2, 0, 0));
  SafetyMonitor land(limits);
  EXPECT_EQ(land.filter(Vec3(0, 0, 1), nav, 1.0, 40.0, true, 0.0), Vec3(0, 0, 1));
  SafetyMonitor deeper(limits);
  deeper.filter(Vec3(-2, 0, 0), nav, 1.0, 40.0, false, 0.0);
  EXPECT_EQ(deeper.reason(), "no_fly_zone");
}

TEST(SafetyMonitor, MeasuresTheFenceFromHome) {
  SafetyLimits limits;
  limits.fence_radius = 200.0;
  limits.fence_center = Vec2(0, 105);  // a swarm pad east of the origin
  SafetyMonitor monitor(limits);
  NavState nav;
  nav.p = Vec3(0, 250, -40);  // 250 m from the origin, 145 m from home
  EXPECT_EQ(monitor.filter(Vec3(0, 1, 0), nav, 1.0, 40.0, false, 0.0), Vec3(0, 1, 0));
}

TEST(SafetyMonitor, ClimbsAwayFromTerrain) {
  SafetyMonitor monitor(SafetyLimits{});
  NavState nav;
  nav.p = Vec3(0, 0, -20);
  nav.v = Vec3(5, 0, 3);  // descending at 3 m/s, 9 m above ground
  const Vec3 out = monitor.filter(Vec3(0, 0, 1), nav, 1.0, 9.0, false, 0.0);
  EXPECT_EQ(monitor.reason(), "terrain");
  EXPECT_LT(out.z(), 0.0);  // NED: negative z is up
  // The same descent is allowed while landing.
  SafetyMonitor landing(SafetyLimits{});
  landing.filter(Vec3(0, 0, 1), nav, 1.0, 9.0, true, 0.0);
  EXPECT_FALSE(landing.overriding());
}

TEST(Planner, ReachesGoalsJustOutsideTheMargin) {
  const std::vector<Zone> zone = {{Vec2(0, 0), 50.0, 0.0}};
  for (const double north : {60.5, 63.0, 66.0}) {
    const auto path = planPath(Vec2(-200, 0), Vec2(north, 0), zone, 10.0, 0.0, 10.0);
    ASSERT_FALSE(path.empty()) << "goal " << north << " m from the centre";
    EXPECT_EQ(path.back(), Vec2(north, 0));
  }
  // Start inside the margin, goal just outside it in the same grid cell.
  const auto escape = planPath(Vec2(58, 0), Vec2(61, 0), zone, 10.0, 0.0, 10.0);
  ASSERT_EQ(escape.size(), 1u);
  EXPECT_EQ(escape.front(), Vec2(61, 0));
}

TEST(Planner, GoesAroundAJammerOnlyWhenTheDetourIsWorthIt) {
  const std::vector<Zone> jammer = {{Vec2(200, 0), 60.0}};
  const auto jammed = [&](const std::vector<Vec2>& path, double weight) {
    Vec2 at(0, 0);
    double inside = 0.0;
    for (const Vec2& p : path) {
      inside += costlyLength(at, p, jammer, 0.0);
      at = p;
    }
    (void)weight;
    return inside;
  };
  // Worth it: each metre inside costs four, and going around adds far less than that.
  const auto around = planPath(Vec2(0, 0), Vec2(400, 0), {}, 10.0, 0.0, 10.0, jammer, 3.0);
  ASSERT_FALSE(around.empty());
  EXPECT_LT(jammed(around, 3.0), 1.0);
  // Not worth it: a jammer that costs almost nothing extra is flown straight through.
  const auto through = planPath(Vec2(0, 0), Vec2(400, 0), {}, 10.0, 0.0, 10.0, jammer, 0.01);
  ASSERT_FALSE(through.empty());
  EXPECT_GT(jammed(through, 0.01), 100.0);
  // A jammer that is not active yet costs nothing.
  const std::vector<Zone> later = {{Vec2(200, 0), 60.0, 100.0}};
  EXPECT_EQ(planPath(Vec2(0, 0), Vec2(400, 0), {}, 10.0, 0.0, 10.0, later, 3.0).size(), 1u);
}

TEST(SafetyMonitor, ChecksTheWholeStopAtFullRotorSpeed) {
  SafetyLimits limits;
  limits.fence_radius = 640.0;
  SafetyMonitor monitor(limits);
  NavState nav;
  nav.v = Vec3(70, 0, 0);
  monitor.filter(Vec3::Zero(), nav, 0.0, 20.0, false, 0.0);
  EXPECT_TRUE(monitor.overriding());
  EXPECT_EQ(monitor.reason(), "fence");
}

TEST(SafetyMonitor, ShortClearancesDoNotResetATerrainHold) {
  SafetyMonitor monitor(SafetyLimits{});
  NavState nav;
  for (int t = 0; t <= 16; t++) {
    monitor.filter(Vec3::Zero(), nav, 0.0, t % 2 == 0 ? 7.0 : 9.0, false, t);
  }
  EXPECT_GT(monitor.blockedFor(16.0), 15.0);
  monitor.filter(Vec3::Zero(), nav, 0.0, 10.0, false, 17.0);
  monitor.filter(Vec3::Zero(), nav, 0.0, 7.0, false, 22.0);
  EXPECT_EQ(monitor.blockedFor(22.0), 0.0);
}

TEST(Planner, LongRoutesKeepClearOfSmallAndLargeZones) {
  const Vec2 start(0, 0), goal(15600, 0);
  const std::vector<Zone> zones = {{Vec2(6000, 0), 1200.0}, {Vec2(14000, 0), 40.0}};
  const auto path = planPath(start, goal, zones, 10.0, 0.0);
  ASSERT_FALSE(path.empty());
  EXPECT_EQ(path.back(), goal);
  EXPECT_TRUE(pathClear(start, path, zones, 10.0));
}

TEST(Planner, AreasWithCornersAndAreasToStayInside) {
  const Zone block = areaZone({Vec2(100, -50), Vec2(200, -50), Vec2(200, 50), Vec2(100, 50)}, false);
  EXPECT_DOUBLE_EQ(block.depth(Vec2(150, 0)), 50.0);
  EXPECT_DOUBLE_EQ(block.depth(Vec2(80, 0)), -20.0);
  EXPECT_TRUE(block.covers(Vec2(110, 0), 0.0));
  EXPECT_FALSE(segmentClear(Vec2(0, 0), Vec2(300, 0), {block}, 5.0, 0.0));   // through it, both ends clear
  EXPECT_FALSE(segmentClear(Vec2(0, 54), Vec2(300, 54), {block}, 5.0, 0.0)); // past it, 4 m off
  EXPECT_TRUE(segmentClear(Vec2(0, 56), Vec2(300, 56), {block}, 5.0, 0.0));
  const auto round = planPath(Vec2(0, 0), Vec2(300, 0), {block}, 10.0, 0.0);
  ASSERT_GE(round.size(), 2u);
  EXPECT_TRUE(pathClear(Vec2(0, 0), round, {block}, 10.0));

  // An L to stay inside: the way from one arm to the other goes by the corner, not across.
  const Zone yard = areaZone({Vec2(0, 0), Vec2(300, 0), Vec2(300, 100), Vec2(100, 100), Vec2(100, 300), Vec2(0, 300)}, true);
  EXPECT_DOUBLE_EQ(yard.depth(Vec2(50, 50)), -50.0);
  EXPECT_DOUBLE_EQ(yard.depth(Vec2(200, 200)), 100.0);
  const Vec2 from(250, 50), to(50, 250);
  EXPECT_FALSE(segmentClear(from, to, {yard}, 5.0, 0.0));
  const auto inside = planPath(from, to, {yard}, 10.0, 0.0);
  ASSERT_GE(inside.size(), 2u);
  EXPECT_TRUE(pathClear(from, inside, {yard}, 10.0));
  EXPECT_TRUE(planPath(from, Vec2(200, 200), {yard}, 10.0, 0.0).empty());

  Zone disc{Vec2(0, 0), 100.0};
  disc.keep_in = true;
  EXPECT_DOUBLE_EQ(disc.depth(Vec2(0, 130)), 30.0);
  EXPECT_TRUE(segmentClear(Vec2(-80, 0), Vec2(80, 0), {disc}, 10.0, 0.0));
  EXPECT_FALSE(segmentClear(Vec2(-80, 0), Vec2(95, 0), {disc}, 10.0, 0.0));
}

TEST(SafetyMonitor, NewLimitsTakeEffectInFlight) {
  SafetyLimits limits;
  limits.fence_radius = 800.0;
  SafetyMonitor monitor(limits);
  NavState nav;
  nav.p = Vec3(150, 0, -30);
  nav.v = Vec3(8, 0, 0);
  EXPECT_EQ(monitor.filter(Vec3::Zero(), nav, 0.5, 30.0, false, 0.0), Vec3::Zero());
  limits.fence_radius = 160.0;
  monitor.setLimits(limits);
  EXPECT_LT(monitor.filter(Vec3::Zero(), nav, 0.5, 30.0, false, 0.1).x(), -1.0);
  EXPECT_EQ(monitor.reason(), "fence");
}
