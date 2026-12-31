#include <gtest/gtest.h>

#include <cmath>
#include <memory>

#include "kestrel/buildings.hpp"
#include "kestrel/link_budget.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensor_models.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/terrain.hpp"

using namespace kestrel;

namespace {

Building block(double n0, double e0, double n1, double e1, double base, double top) {
  return {{Vec2(n0, e0), Vec2(n1, e0), Vec2(n1, e1), Vec2(n0, e1)}, base, top};
}

// An L: 40 m x 40 m with its north-east quarter missing.
Building ell(double top) {
  return {{Vec2(0, 0), Vec2(40, 0), Vec2(40, 20), Vec2(20, 20), Vec2(20, 40), Vec2(0, 40)}, 0.0, top};
}

RunResult fly(const std::string& extra, std::uint64_t seed = 1) {
  return runScenario(Scenario::fromConfig(Config::parse("survey = 60 -60 240 60\nsurvey_spacing = 60\naltitude = 30\nwind_speed = 0\nwind_gust = 0\n" + extra)), seed);
}

}  // namespace

TEST(Buildings, RoofsAndWallsFollowTheRealFootprint) {
  const Buildings b({ell(12.0), block(100, 100, 120, 130, 0, 30)});
  EXPECT_DOUBLE_EQ(b.roof(10, 10), 12.0);
  EXPECT_DOUBLE_EQ(b.roof(110, 115), 30.0);
  EXPECT_TRUE(std::isinf(b.roof(30, 30)));  // the missing quarter is open ground
  EXPECT_TRUE(b.touches(Vec3(10, 10, -12.2), 0.3));
  EXPECT_FALSE(b.touches(Vec3(10, 10, -12.4), 0.3));
  EXPECT_TRUE(b.touches(Vec3(30, 20.2, -5), 0.3));
  EXPECT_FALSE(b.touches(Vec3(30, 20.4, -5), 0.3));
  EXPECT_THROW(Buildings({block(0, 0, 10, 10, 5, 5)}), std::invalid_argument);
}

TEST(Buildings, RaysStopAtTheFirstWallOrRoof) {
  const Buildings b({ell(12.0), block(100, -10, 120, 10, 0, 30), block(300, -10, 320, 10, 20, 24)});
  const Vec3 north = Vec3::UnitX(), down = Vec3::UnitZ();
  EXPECT_NEAR(b.raycast(Vec3(-50, 5, -5), north, 500), 50.0, 1e-9);
  EXPECT_NEAR(b.raycast(Vec3(45, 5, -20), north, 500), 55.0, 1e-9);        // over the first, into the second
  EXPECT_NEAR(b.raycast(Vec3(10, 10, -40), down, 500), 28.0, 1e-9);        // down onto a roof
  EXPECT_TRUE(std::isnan(b.raycast(Vec3(130, 0, -10), north, 500)));       // under the raised deck
  EXPECT_NEAR(b.raycast(Vec3(130, 0, -22), north, 500), 170.0, 1e-9);
  EXPECT_TRUE(std::isnan(b.raycast(Vec3(-50, 5, -5), north, 49)));
  // Every direction, against a fine march through the same shapes.
  for (int k = 0; k < 360; ++k) {
    const double a = k * kPi / 180.0;
    const Vec3 from(60, 45, -14), dir = Vec3(std::cos(a), std::sin(a), 0.06).normalized();
    double marched = std::numeric_limits<double>::quiet_NaN();
    for (double s = 0; s < 400 && std::isnan(marched); s += 0.02)
      if (b.touches(from + s * dir, 1e-9)) marched = s;
    const double hit = b.raycast(from, dir, 400);
    ASSERT_EQ(std::isnan(hit), std::isnan(marched)) << k;
    if (!std::isnan(hit)) EXPECT_NEAR(hit, marched, 0.03) << k;
  }
  // A town at once says what its buildings say one by one, so what it passes over unasked was never in reach.
  Rng rng(3);
  const auto any = [&](double low, double high) { return low + (high - low) * rng.uniform(); };
  std::vector<Building> town;
  std::vector<Buildings> alone;
  for (int k = 0; k < 40; ++k) {
    Building one = ell(any(5, 40));
    const double turn = any(0, 6.0), n0 = any(-200, 200), e0 = any(-200, 200);
    for (Vec2& c : one.ring) c = Vec2(n0 + std::cos(turn) * c.x() - std::sin(turn) * c.y(), e0 + std::sin(turn) * c.x() + std::cos(turn) * c.y());
    town.push_back(one);
    alone.emplace_back(std::vector<Building>{one});
  }
  const Buildings all(town);
  constexpr double kFar = 1e9;
  for (int k = 0; k < 2000; ++k) {
    const Vec3 from(any(-250, 250), any(-250, 250), -any(0, 45));
    // Along the axes too, where a slab of a box is parallel to the ray.
    const Vec3 dir = k % 4 == 0 ? Vec3(Vec3::Unit(k / 4 % 3)) : Vec3(any(-1, 1), any(-1, 1), any(-0.5, 0.5)).normalized();
    double hit = kFar, roof = -kFar, near = kFar;
    for (const Buildings& b : alone) {
      if (const double s = b.raycast(from, dir, 300); !std::isnan(s)) hit = std::min(hit, s);
      roof = std::max(roof, b.roofWithin(from.head<2>(), 15));
      near = std::min(near, b.clearance(from, 15));
    }
    const double s = all.raycast(from, dir, 300);
    ASSERT_EQ(std::isnan(s) ? kFar : s, hit) << k;
    ASSERT_EQ(std::max(all.roofWithin(from.head<2>(), 15), -kFar), roof) << k;
    ASSERT_EQ(std::min(all.clearance(from, 15), kFar), near) << k;
  }
}

TEST(Buildings, BlockRadioLasersAndTheViewOfPeople) {
  Terrain ground;
  ground.setBuildings(std::make_shared<const Buildings>(std::vector<Building>{block(100, -40, 120, 40, 0, 25)}));
  const Vec3 mast(0, 0, -5), low(300, 0, -20), high(300, 0, -120);
  EXPECT_FALSE(radioClear(ground, mast, low));
  EXPECT_TRUE(radioClear(ground, mast, high));
  EXPECT_TRUE(radioClear(ground, mast, Vec3(300, 200, -20)));
  EXPECT_GT(diffractionLossDb(ground, mast, low, 0.125), 15.0);
  EXPECT_NEAR(raycastTerrain(ground, Vec3(110, 0, -60), Vec3::UnitZ(), 100), 35.0, 1e-6);
  EXPECT_NEAR(raycastTerrain(ground, Vec3(200, 0, -60), Vec3::UnitZ(), 100), 60.0, 1e-3);
  EXPECT_DOUBLE_EQ(ground.surface(110, 0), 25.0);
  EXPECT_DOUBLE_EQ(ground.height(110, 0), 0.0);

  CameraSpec cam;
  cam.detect_prob = 1.0;
  cam.false_alarms = 0.0;
  const Vec3 eye(85, 0, -40);
  NavState x;
  x.p = eye;
  const MatN P = MatN::Identity() * 1e-4;
  SarCamera open(cam, {Vec2(80, 0), Vec2(118, 0)}, 1), walled(cam, {Vec2(80, 0), Vec2(121, 0)}, 1);
  EXPECT_EQ(open.observe(eye, Quat::Identity(), x, P).size(), 1u + (std::atan2(33.0, 40.0) < cam.half_angle ? 1u : 0u));
  EXPECT_EQ(walled.observe(eye, Quat::Identity(), x, P, nullptr, &ground).size(), 1u);  // hidden behind the block
  for (const Vec2& p : placeTargets(200, {90, -50, 130, 50}, 3, ground.buildings())) EXPECT_TRUE(std::isinf(ground.buildings()->roof(p.x(), p.y())));
}

TEST(Buildings, ClearanceIsTheDistanceToTheNearestWallRoofOrDeck) {
  const Buildings b({block(0, 0, 200, 20, 0, 50), block(400, 0, 420, 20, 60, 62)});
  EXPECT_DOUBLE_EQ(b.clearance(Vec3(100, 32, -10), 30), 12.0);
  EXPECT_DOUBLE_EQ(b.clearance(Vec3(100, 10, -57), 30), 7.0);
  EXPECT_NEAR(b.clearance(Vec3(100, 23, -54), 30), 5.0, 1e-9);  // off the edge of the roof
  EXPECT_DOUBLE_EQ(b.clearance(Vec3(100, 10, -10), 30), 0.0);   // inside
  EXPECT_DOUBLE_EQ(b.clearance(Vec3(410, 10, -50), 30), 10.0);  // under the deck
  EXPECT_DOUBLE_EQ(b.clearance(Vec3(300, 10, -10), 30), 30.0);  // none within reach
  EXPECT_DOUBLE_EQ(b.roofWithin(Vec2(100, 30), 11), 50.0);
  EXPECT_TRUE(std::isinf(b.roofWithin(Vec2(100, 30), 9)));
}

TEST(Buildings, ADroneRoutesRoundATowerAndOneFlyingIntoItCrashes) {
  // A 60 m tower stands across the way to the survey.
  const std::string tower = "buildings = 0 60 4  25 -5  45 -5  45 -30  25 -30\n";
  const auto clear = fly(tower);
  EXPECT_EQ(clear.outcome, "completed");
  const auto blind = fly(tower + "path_planning = 0\nsafety_monitor = 0\n");
  EXPECT_EQ(blind.outcome, "crashed");
  // The same flight without it is untouched by the feature.
  EXPECT_EQ(fly("").outcome, "completed");
  EXPECT_EQ(fly("").end_time, fly("antennas = 0 0 2\nbuilding_clearance = 8\n").end_time);
}

TEST(Buildings, ALowBlockCutsTheLinkOnlyWhereItStandsInTheWay) {
  const std::string wall = "radio_terrain = 1\nbuildings = 0 14 4  20 -200  30 -200  30 200  20 200\n";
  EXPECT_EQ(fly(wall).outcome, "rth:link_lost");                            // a 2 m antenna behind a 14 m block
  EXPECT_EQ(fly(wall + "antennas = 0 0 2 30 0 20\n").outcome, "completed");  // a second one on the roof sees over it
}

TEST(Buildings, MalformedBuildingsAreRefused) {
  for (const char* bad : {"buildings = 0 10", "buildings = 0 10 2 0 0 1 1", "buildings = 0 10 4 0 0 1 0 1 1", "buildings = 10 0 3 0 0 1 0 1 1",
                          "buildings = 0 10 3 0 0 1 0 1e9 1", "buildings = 0 10 3.5 0 0 1 0 1 1", "antennas = 0 0"})
    EXPECT_THROW(Scenario::fromConfig(Config::parse(bad)), std::runtime_error) << bad;
  // One wider than 2 km would fill the index.
  EXPECT_THROW(Scenario::fromConfig(Config::parse("buildings = 0 10 3 0 0 3000 0 0 3000")), std::runtime_error);
}
