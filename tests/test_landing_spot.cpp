#include <gtest/gtest.h>

#include <algorithm>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/landing_spot.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

Building block(double n0, double e0, double n1, double e1, double top) {
  return {{Vec2(n0, e0), Vec2(n1, e0), Vec2(n1, e1), Vec2(n0, e1)}, 0.0, top};
}

// Ground that rises to the north at `grade`, level south of the origin.
Terrain hillside(double grade) {
  std::vector<double> grid;
  for (int j = 0; j < 65; ++j)
    for (int i = 0; i < 65; ++i) grid.push_back(std::max(0, j - 32) * 10.0 * grade);
  return {0.0, 1, grid, 10.0};
}

LandingLimits battery() {
  LandingLimits l;
  l.three_sigma = 2.0;
  l.time = 30.0;
  return l;
}

const Vec3 kOver(0, 0, -40);
const auto kAnywhere = [](const Vec2&) { return true; };

RunResult fly(const std::string& name, const std::string& more, std::uint64_t seed = 1) {
  Config c = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/" + name + ".cfg");
  std::istringstream lines(more);
  for (std::string line; std::getline(lines, line);) c.set(line);
  return runScenario(Scenario::fromConfig(c), seed);
}

const Event* find(const RunResult& r, const std::string& kind) {
  const auto it = std::find_if(r.events.begin(), r.events.end(), [&](const Event& e) { return e.kind == kind; });
  return it == r.events.end() ? nullptr : &*it;
}

}  // namespace

TEST(LandingSpot, FlatOpenGroundIsBestStraightDown) {
  const Terrain flat;
  const LandingSpot below = judgeLanding(flat, {}, Vec2::Zero(), battery());
  EXPECT_TRUE(below.good);
  EXPECT_DOUBLE_EQ(below.cost, 0.0);
  const auto spots = landingSpots(flat, {}, kOver, battery(), kAnywhere);
  ASSERT_FALSE(spots.empty());
  EXPECT_GT(spots.front().cost, below.cost);  // every flight costs something
}

TEST(LandingSpot, LeavesASteepSlopeForLevelGround) {
  const Terrain hill = hillside(0.5);  // 27 degrees
  const Vec3 over(60, 0, -80);
  const LandingSpot below = judgeLanding(hill, {}, over.head<2>(), battery());
  EXPECT_NEAR(below.slope, 26.6, 0.1);
  EXPECT_FALSE(below.good);
  const auto spots = landingSpots(hill, {}, over, battery(), kAnywhere);
  ASSERT_FALSE(spots.empty());
  EXPECT_LT(spots.front().cost, below.cost);
  EXPECT_LT(spots.front().p.x(), 0.0);
  EXPECT_LT(spots.front().slope, 1.0);
}

TEST(LandingSpot, KeepsItsUncertaintyClearOfBuildings) {
  Terrain city;  // a 40 m court with walls all round, in a block 200 m wide
  city.setBuildings(std::make_shared<const Buildings>(std::vector<Building>{
      block(-100, -100, -20, 100, 20), block(20, -100, 100, 100, 20), block(-20, -100, 20, -20, 20), block(-20, 20, 20, 100, 20)}));
  LandingLimits limits = battery();
  limits.time = 10.0;  // 50 m: only the court is in reach
  const Vec3 over_roof(0, 45, -40);
  EXPECT_DOUBLE_EQ(judgeLanding(city, {}, over_roof.head<2>(), limits).room, 0.0);
  const auto spots = landingSpots(city, {}, over_roof, limits, kAnywhere);
  ASSERT_FALSE(spots.empty());
  for (const LandingSpot& s : spots) {
    EXPECT_LE(s.p.cwiseAbs().maxCoeff(), 10.0);  // 8 m and 3-sigma from each wall
    EXPECT_TRUE(s.good);
  }
  limits.three_sigma = 15.0;  // it may be anywhere within 15 m: the court is too small
  EXPECT_TRUE(landingSpots(city, {}, over_roof, limits, kAnywhere).empty());
}

TEST(LandingSpot, AvoidsWaterRoadsAndPeople) {
  const Terrain flat;
  const std::vector<CoverBox> cover{{Cover::Water, Vec2(-30, -500), Vec2(500, 500)}, {Cover::Road, Vec2(-50, -500), Vec2(-35, 500)}};
  EXPECT_EQ(coverAt(cover, Vec2(0, 0), 0.0), Cover::Water);
  EXPECT_EQ(coverAt(cover, Vec2(-32, 0), 0.0), Cover::Open);
  EXPECT_EQ(coverAt(cover, Vec2(-32, 0), 4.0), Cover::Water);  // the worse of the two within reach
  EXPECT_FALSE(judgeLanding(flat, cover, Vec2::Zero(), battery()).good);
  const auto spots = landingSpots(flat, cover, kOver, battery(), kAnywhere);
  ASSERT_FALSE(spots.empty());
  EXPECT_EQ(spots.front().cover, Cover::Open);
  EXPECT_LT(spots.front().p.x(), -50.0);
}

TEST(LandingSpot, ReachIsBoundByTimeBatteryWindAndHeight) {
  const Terrain flat;
  LandingLimits limits = battery();
  const auto to = [&](const Vec3& from) { return landingFlight(from, {overSpot(from, Vec2(100, 0), flat, limits)}, flat, limits); };
  const LandingFlight calm = to(kOver);
  EXPECT_NEAR(calm.seconds, 15.0, 1e-9);
  EXPECT_NEAR(calm.height, 15.0, 1e-9);  // 25 m lower on the way
  EXPECT_GT(to(Vec3(0, 0, -80)).battery, calm.battery);  // more height left to come down from
  EXPECT_TRUE(inReach(calm, limits));
  limits.battery = calm.battery - 0.1;
  EXPECT_FALSE(inReach(calm, limits));
  limits.battery = 100.0;
  limits.wind = Vec2(-5, 0);
  EXPECT_NEAR(to(kOver).seconds, 25.0, 1e-9);
  limits.wind = Vec2(5, 0);
  EXPECT_NEAR(to(kOver).seconds, 15.0, 1e-9);  // a tailwind is not counted on
  limits.time = 1000.0;
  for (const LandingSpot& spot : landingSpots(flat, {}, kOver, limits, kAnywhere)) ASSERT_LE(spot.p.norm(), limits.distance);
  limits.time = 0.0;
  EXPECT_TRUE(landingSpots(flat, {}, kOver, limits, kAnywhere).empty());
  limits.time = 30.0;
  EXPECT_TRUE(landingSpots(flat, {}, kOver, limits, [](const Vec2&) { return false; }).empty());  // outside the fence
}

TEST(LandingSpot, ReachCountsTheClimb) {
  const Terrain hill = hillside(1.2);
  LandingLimits limits = battery();
  limits.time = 10.0;
  const Vec3 low(0, 0, -12);  // 50 m away the ground is 60 m higher
  const LandingFlight up = landingFlight(low, {overSpot(low, Vec2(50, 0), hill, limits)}, hill, limits);
  EXPECT_NEAR(up.seconds, 2.0 + 60.0 / kClimbRate, 1e-6);
  EXPECT_NEAR(up.height, limits.approach, 1e-6);
  EXPECT_FALSE(inReach(up, limits));
  const auto spots = landingSpots(hill, {}, low, limits, kAnywhere);
  ASSERT_FALSE(spots.empty());
  for (const LandingSpot& s : spots) EXPECT_LE(hill.height(s.p.x(), s.p.y()), 8.0 * kClimbRate + 1e-6);
  // Over a block on the way to level ground, up and down again.
  const Terrain flat;
  const Vec3 there = overSpot(low, Vec2(50, 0), flat, limits);
  EXPECT_NEAR(landingFlight(low, {there}, flat, limits).seconds, 10.0, 1e-9);
  EXPECT_NEAR(landingFlight(low, {Vec3(20, 0, -60), Vec3(30, 0, -60), there}, flat, limits).seconds, 2.0 + 2.0 * 48.0 / kClimbRate + 1.0, 1e-9);
}

TEST(LandingSpot, FollowingTheTerrainIsSlowOnASteepSlope) {
  const Terrain hill = hillside(0.6);
  LandingLimits limits = battery();
  const Vec3 up(100, 0, -100);
  const std::vector<Vec3> down{Vec3(0, 0, -40)};
  EXPECT_NEAR(landingFlight(up, down, hill, limits).seconds, 2.0 + 60.0 / kClimbRate, 1e-6);
  limits.follow = true;
  EXPECT_NEAR(landingFlight(up, down, hill, limits).seconds, 2.0 + 60.0 / kFollowRate, 0.5);
}

TEST(SafeLanding, LeavesTheRoofOnlyWithTheKeyOn) {
  const RunResult on = fly("safe_landing_city", ""), off = fly("safe_landing_city", "safe_landing = 0");
  ASSERT_TRUE(on.came_down);
  EXPECT_EQ(on.came_down->on, "open");
  EXPECT_GT(*on.came_down->room, 8.0);
  EXPECT_FALSE(off.came_down);  // the safety monitor holds it over the roof
  EXPECT_EQ(off.outcome, "timeout");
  EXPECT_EQ(find(off, "divert"), nullptr);
}

TEST(SafeLanding, AFailedImuDivertsOnlyFromGroundThatWillNotDo) {
  const std::string fault = "battery_start = 100\ngyro_stuck_axis = 2\ngyro_stuck = ";
  const RunResult open = fly("nominal", "safe_landing = 1\n" + fault + "150-600");
  EXPECT_NE(find(open, "land_in_place"), nullptr);
  EXPECT_EQ(find(open, "divert"), nullptr);
  const RunResult steep = fly("terrain_follow", "safe_landing = 1\n" + fault + "66-600");
  ASSERT_NE(find(steep, "divert"), nullptr);
  ASSERT_NE(find(steep, "divert_arrived"), nullptr);
  EXPECT_LE(find(steep, "divert_arrived")->t - find(steep, "divert")->t, 10.2);
  EXPECT_LT(steep.came_down->slope_deg, 10.0);
}

TEST(SafeLanding, ComesStraightDownWithoutThrustToSpare) {
  const RunResult weak = fly("motor_failure_quad_weak", "safe_landing = 1\nground_cover = water -1000 -1000 1000 1000, road 0 0 1 1");
  ASSERT_NE(find(weak, "land_in_place"), nullptr);
  EXPECT_NE(find(weak, "land_in_place")->detail.find("too little thrust"), std::string::npos);
  EXPECT_EQ(find(weak, "divert"), nullptr);
}

TEST(SafeLanding, ASecondFailureOnTheWayEndsTheDiversion) {
  // The gyro trips the detector at 149.9 s over a pond, and the rotor that it cannot do without fails at 150 s.
  const RunResult r = fly("motor_failure_quad_weak", "safe_landing = 1\ngyro_stuck = 149.4-600\nground_cover = water 380 -5 425 35");
  ASSERT_NE(find(r, "divert"), nullptr);
  ASSERT_NE(find(r, "divert_stopped"), nullptr);
  EXPECT_LT(find(r, "divert_stopped")->t, 150.2);
}

TEST(SafeLanding, LandsOnAPadBetweenBuildings) {
  // Critical on the final descent to a pad that is closer to a wall than it would choose itself.
  const RunResult r = fly("nominal", "safe_landing = 1\nbuildings = 0 10 4 9 -20 30 -20 30 20 9 20\nbattery_start = 6.4\ncontingency = external\nwaypoints = 0 30 40");
  ASSERT_NE(find(r, "emergency"), nullptr);
  ASSERT_TRUE(r.came_down);
  EXPECT_EQ(r.came_down->on, "open");
  EXPECT_LT(r.final_position.head<2>().norm(), 5.0);
}

TEST(SafeLanding, LeavesABuildingThatOnlyItsLidarFound) {
  // The gyro sticks 14 m over a block that the survey lacks, 330 to 370 m north.
  const RunResult r = fly("unmapped_buildings", "safe_landing = 1\naltitude = 50\ngyro_stuck_axis = 2\ngyro_stuck = 82-600");
  ASSERT_NE(find(r, "divert"), nullptr);
  ASSERT_NE(find(r, "divert_arrived"), nullptr);
  EXPECT_LE(find(r, "divert_arrived")->t - find(r, "divert")->t, 10.2);
  EXPECT_EQ(r.outcome, "emergency_land");
  EXPECT_LT(r.final_position.x(), 330.0 - 8.0);
}

TEST(SafeLanding, DoesNotKnowBuildingsThatNobodySurveyed) {
  // Low on battery among blocks that its lidar, with 15 m of reach, has not seen yet: it takes one of their roofs for open ground.
  const std::string unknown = "onboard_map = 1\naltitude = 60\nlidar_range = 15\nbattery_start = 13.9\nbuildings_surveyed = ";
  const RunResult known = fly("safe_landing_city", unknown + "1"), r = fly("safe_landing_city", unknown + "0");
  ASSERT_NE(find(r, "divert"), nullptr);
  ASSERT_NE(find(known, "divert"), nullptr);
  EXPECT_NE(find(r, "divert")->detail, find(known, "divert")->detail);
  if (const Event* seen = find(r, "obstacle_mapped")) {
    EXPECT_LT(find(r, "divert")->t, seen->t);
  }
}

TEST(SafeLanding, StaysOutOfNoFlyZones) {
  const RunResult r = fly("safe_landing_city", "no_fly_zones = 250 40 35");  // the park is closed
  ASSERT_NE(find(r, "emergency"), nullptr);
  EXPECT_GT((r.final_position.head<2>() - Vec2(250, 40)).norm(), 35.0);
}

TEST(SafeLanding, RejectsBadKeys) {
  for (const auto* cfg : {"safe_landing=1\nairframe=vtol", "safe_landing=1\nship=1", "ground_cover=lava 0 0 1 1", "ground_cover=water 0 0 1", "ground_cover=road 0 0 0 5"})
    EXPECT_THROW(Scenario::fromConfig(Config::parse(cfg)), std::runtime_error) << cfg;
}
