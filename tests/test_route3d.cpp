#include <gtest/gtest.h>

#include <chrono>
#include <cmath>
#include <memory>

#include "kestrel/route3d.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

Building block(double n0, double e0, double n1, double e1, double base, double top) {
  return {{Vec2(n0, e0), Vec2(n1, e0), Vec2(n1, e1), Vec2(n0, e1)}, base, top};
}

Terrain city(std::vector<Building> list) {
  Terrain t;
  t.setBuildings(std::make_shared<const Buildings>(std::move(list)));
  return t;
}

double length(const Vec3& start, const std::vector<Vec3>& route) {
  double sum = 0.0;
  Vec3 at = start;
  for (const Vec3& p : route) {
    sum += (p - at).norm();
    at = p;
  }
  return sum;
}

// The closest the whole route comes to a building.
double closest(const Terrain& t, const Vec3& start, const std::vector<Vec3>& route) {
  double best = 100.0;
  Vec3 at = start;
  for (const Vec3& p : route) {
    for (int k = 0; k <= 200; ++k) best = std::min(best, t.buildings()->clearance(at + (p - at) * (k / 200.0), 100.0));
    at = p;
  }
  return best;
}

double highest(const std::vector<Vec3>& route) {
  double up = 0.0;
  for (const Vec3& p : route) up = std::max(up, -static_cast<double>(p.z()));
  return up;
}

// Four by four blocks of 80 m with streets of 24 m between them, `top` m tall.
std::vector<Building> downtown(double top) {
  std::vector<Building> list;
  for (int i = 0; i < 4; ++i)
    for (int j = 0; j < 4; ++j) list.push_back(block(40 + 104 * i, -196 + 104 * j, 120 + 104 * i, -116 + 104 * j, 0, top));
  return list;
}

const RouteLimits kLimits;

}  // namespace

TEST(Route3d, GoesRoundATowerAndOverALongLowBlock) {
  const Vec3 a(0, 0, -30), b(300, 0, -30);
  const Terrain tower = city({block(140, -20, 180, 20, 0, 150)});
  const auto around = planRoute3d(a, b, tower, kLimits);
  ASSERT_GE(around.size(), 2u);
  EXPECT_EQ(around.back(), b);
  EXPECT_NEAR(highest(around), 30.0, 1e-6);  // no climb
  EXPECT_LT(length(a, around), 320.0);
  EXPECT_GT(closest(tower, a, around), 4.0);

  const Terrain wall = city({block(140, -400, 180, 400, 0, 35)});
  const auto over = planRoute3d(a, b, wall, kLimits);
  ASSERT_GE(over.size(), 2u);
  EXPECT_GE(highest(over), 43.0 - 1e-6);
  EXPECT_LT(length(a, over), 330.0);
  EXPECT_GT(closest(wall, a, over), 4.0);

  // A wing that must hold its height goes the long way round, or nowhere.
  RouteLimits level;
  level.level = true;
  const auto wing = planRoute3d(a, b, city({block(140, -100, 180, 100, 0, 35)}), level);
  ASSERT_GE(wing.size(), 2u);
  EXPECT_NEAR(highest(wing), 30.0, 1e-6);
  EXPECT_TRUE(planRoute3d(a, b, city({block(140, -900, 180, 900, 0, 35)}), level).empty());

  EXPECT_EQ(planRoute3d(a, b, city({block(140, 60, 180, 90, 0, 150)}), kLimits), std::vector<Vec3>{b});  // nothing in the way
}

TEST(Route3d, FliesTheStreetsBetweenTowersAndRisesWhenThePositionIsUncertain) {
  const Terrain tall = city(downtown(120));
  const Vec3 a(0, -156, -30), b(480, 156, -30);
  const auto streets = planRoute3d(a, b, tall, kLimits);
  ASSERT_GE(streets.size(), 3u);
  EXPECT_NEAR(highest(streets), 30.0, 1e-6);
  EXPECT_GT(closest(tall, a, streets), 4.0);
  RouteLimits unsure;
  unsure.margin = 20.0;  // too wide for a 24 m street
  const auto above = planRoute3d(a, b, tall, unsure);
  ASSERT_FALSE(above.empty());
  EXPECT_GT(closest(tall, a, above), 14.0);
}

TEST(Route3d, LeavesATightSpotAndNeverPassesThroughAWall) {
  const Terrain t = city({block(20, -60, 60, 60, 0, 60)});
  // 3 m from the wall: closer than the margin allows, but free to back away.
  const Vec3 a(17, 0, -20), b(100, 0, -20);
  const auto out = planRoute3d(a, b, t, kLimits);
  ASSERT_FALSE(out.empty());
  EXPECT_GT(closest(t, a, out), 1.0);
  // A deck 40 m up is passed over, not under; a no-fly zone reaches every height.
  const Terrain deck = city({block(40, -500, 60, 500, 40, 43)});
  EXPECT_GE(highest(planRoute3d(Vec3(0, 0, -20), b, deck, kLimits)), 51.0 - 1e-6);
  EXPECT_TRUE(planRoute3d(Vec3(0, 0, -20), b, deck, kLimits, {Zone{Vec2(100, 0), 20.0}}).empty());
  const std::vector<Zone> beside{Zone{Vec2(50, 60), 55.0}};
  for (const Vec3& p : planRoute3d(Vec3(-30, 60, -20), Vec3(130, 60, -20), deck, kLimits, beside)) EXPECT_FALSE(insideAnyZone(p.head<2>(), beside, 9.9, 0.0));
}

TEST(Route3d, LeavesAClosedAreaStraightOutUnlessABuildingStandsThere) {
  // 5 m from the edge of the closed area, within its margin of 10 m, and bound for the far side.
  const std::vector<Zone> closed{Zone{Vec2(0, 0), 20.0}};
  const Vec3 a(-25, 0, -30), b(100, 10, -30);
  const auto out = planRoute3d(a, b, city({block(300, 300, 320, 320, 0, 20)}), kLimits, closed);
  ASSERT_GE(out.size(), 2u);
  EXPECT_LT((out.front() - Vec3(-36, 0, -30)).norm(), 0.1);
  const Terrain wall = city({block(-45, -30, -35, 30, 0, 60)});
  const auto along = planRoute3d(a, b, wall, kLimits, closed);
  ASSERT_GE(along.size(), 2u);
  EXPECT_GT(closest(wall, a, along), 4.0);
}

TEST(Route3d, ClimbsOverHillsToo) {
  std::vector<double> grid(65 * 65);
  for (int i = 0; i < 65; ++i)
    for (int j = 0; j < 65; ++j) grid[static_cast<std::size_t>(i * 65 + j)] = 60.0 * std::exp(-sq((i - 32) * 10.0 - 150.0) / 2000.0);
  Terrain hill(0.0, 1, grid, 10.0);
  hill.setBuildings(std::make_shared<const Buildings>(std::vector<Building>{}));
  const Vec3 a(0, 0, -30), b(300, 0, -30);
  const auto over = planRoute3d(a, b, hill, kLimits);
  EXPECT_GE(highest(over), 65.0);
  EXPECT_NEAR(clearHeight(hill, Vec2(150, 0), 8.0), 68.0, 1.0);
}

namespace {
// Flies a scenario among 60 m blocks and reports how close it came to one.
struct Flight {
  std::string outcome;
  double closest = 100.0, time = 0.0;
  int overrides = 0;
};
Flight fly(const std::string& extra, std::uint64_t seed) {
  std::string text = "survey = 60 -150 440 150\nsurvey_spacing = 104\naltitude = 30\nduration = 900\nbuildings =";
  for (const Building& b : downtown(60)) {
    text += " 0 60 4";
    for (const Vec2& p : b.ring) text += " " + std::to_string(p.x()) + " " + std::to_string(p.y());
  }
  AgentSim sim(Scenario::fromConfig(Config::parse(text + "\n" + extra)), seed);
  Flight f;
  while (sim.step()) f.closest = std::min(f.closest, sim.terrain().buildings()->clearance(sim.truth().p, 100.0));
  f.outcome = sim.outcome();
  f.time = sim.time();
  return f;
}
}  // namespace

TEST(Route3d, AQuadSurveysAmongBlocksTallerThanItFlies) {
  for (std::uint64_t seed = 1; seed <= 6; ++seed) {
    const Flight f = fly("", seed);
    EXPECT_EQ(f.outcome, "completed") << seed;
    EXPECT_GT(f.closest, 3.0) << seed;
  }
}
