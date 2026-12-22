#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <string>

#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

struct Flight {
  std::string outcome;
  int overrides = 0;
  double low = 1e9, high = -1e9, typical = 0.0;  // m above the ground, on the survey
  double wall = 1e9;                             // m to the nearest building
};

Flight fly(const std::string& text, std::uint64_t seed = 1) {
  AgentSim sim(Scenario::fromConfig(Config::parse("survey = 60 -150 440 150\nsurvey_spacing = 60\naltitude = 40\nduration = 1200\n" + text)), seed);
  Flight f;
  long n = 0;
  while (sim.step()) {
    const Vec3 p = sim.truth().p;
    if (const Buildings* b = sim.terrain().buildings()) f.wall = std::min(f.wall, b->clearance(p, 100.0));
    if (sim.mission().activePath().find("Survey") == std::string::npos) continue;
    const double agl = -p.z() - sim.terrain().height(p.x(), p.y());
    f.low = std::min(f.low, agl);
    f.high = std::max(f.high, agl);
    f.typical += agl;
    ++n;
  }
  f.typical /= std::max(1L, n);
  f.outcome = sim.outcome();
  f.overrides = sim.result().safety_overrides;
  return f;
}

}  // namespace

TEST(TerrainFollowing, TheSurfaceClearsTheGroundAndIsNeverTooSteep) {
  const Terrain hills(12.0, 7);
  const FollowSurface surface(hills, Vec2(100.0, 0.0), 600.0, 0.2);
  int touching = 0;
  for (int k = 0; k < 20000; ++k) {
    const Vec2 p(-480.0 + 1160.0 * std::fmod(k * 0.618034, 1.0), -580.0 + 1160.0 * std::fmod(k * 0.754878, 1.0));
    const double above = surface.height(p) - hills.height(p.x(), p.y());
    EXPECT_GT(above, -0.5);  // between the corners of a cell
    EXPECT_LT(surface.slope(p).norm(), 0.2 * std::sqrt(2.0) + 1e-9);
    touching += above < 0.5 ? 1 : 0;
  }
  EXPECT_GT(touching, 6000);  // it lies on the ground where that is gentle
  EXPECT_TRUE(std::isfinite(surface.height(Vec2(1e5, -1e5))));
}

TEST(TerrainFollowing, ASurveyHoldsItsHeightAboveHills) {
  const Flight level = fly("terrain_amplitude = 30");
  EXPECT_LT(level.low, 8.0);  // held above the launch point, it scrapes the hilltops
  EXPECT_GT(level.overrides, 0);
  for (std::uint64_t seed = 1; seed <= 3; ++seed) {
    const Flight f = fly("terrain_amplitude = 30\nterrain_follow = 1", seed);
    EXPECT_EQ(f.outcome, "completed");
    EXPECT_EQ(f.overrides, 0);
    EXPECT_GT(f.low, 35.0);
    EXPECT_LT(f.high, 56.0);  // it slows down where the hills are steep
    EXPECT_NEAR(f.typical, 41.0, 2.0);
  }
  const Flight gentle = fly("terrain_amplitude = 12\nterrain_follow = 1");
  EXPECT_GT(gentle.low, 37.0);
  EXPECT_LT(gentle.high, 50.0);
  EXPECT_NEAR(gentle.typical, 41.0, 1.5);
}

TEST(TerrainFollowing, WingsFollowToo) {
  for (const char* wing : {"airframe = tailsitter\nwing_speed = 25", "airframe = vtol\nwing_speed = 20"}) {
    const Flight f = fly(std::string("fence_radius = 1500\nterrain_amplitude = 20\nterrain_follow = 1\naltitude = 60\n") + wing);
    EXPECT_EQ(f.outcome, "completed") << wing;
    EXPECT_EQ(f.overrides, 0) << wing;
    EXPECT_GT(f.low, 48.0) << wing;
    EXPECT_LT(f.typical, 72.0) << wing;
  }
}

TEST(TerrainFollowing, ItStillGoesRoundAndOverBuildings) {
  const Flight f = fly("terrain_amplitude = 20\nterrain_follow = 1\n"
                       "buildings = -20 45 4 200 -40 240 -40 240 20 200 20 -20 90 4 300 60 330 60 330 100 300 100");
  EXPECT_EQ(f.outcome, "completed");
  EXPECT_GT(f.wall, 5.0);
  EXPECT_GT(f.low, 36.0);
}

TEST(TerrainFollowing, HeightsGoInAndComeOutAboveTheLaunchPoint) {
  AgentSim sim(Scenario::fromConfig(Config::parse("survey = 60 -150 440 150\naltitude = 40\nduration = 600\nterrain_amplitude = 20\nterrain_follow = 1")), 2);
  while (!sim.mission().airborne()) ASSERT_TRUE(sim.step());
  // Steered to a place given above the launch point, it goes to exactly there.
  const Vec3 there(120.0, -60.0, -75.0);
  sim.mission().steer({true, there, Vec3::Zero(), true});
  const double until = sim.time() + 60.0;
  while (sim.time() < until) ASSERT_TRUE(sim.step());
  EXPECT_LT((sim.navigation().state().p - there).norm(), 2.0);
  EXPECT_LT((sim.mission().inNed(sim.mission().guidance().target) - there).norm(), 1e-6);
}

TEST(TerrainFollowing, TheFenceStaysOverTheMappedGround) {
  Config plan = Config::parse("altitude = 40\nfence_radius = 800\nterrain_amplitude = 20\nterrain_follow = 1");
  AgentSim sim(Scenario::fromConfig(plan), 1);
  const auto with = [&plan](const char* line) {
    Config next = plan;
    next.set(line);
    return Scenario::fromConfig(next);
  };
  EXPECT_THROW(sim.updateScenario(with("fence_radius = 2000")), std::invalid_argument);
  EXPECT_THROW(sim.updateScenario(with("terrain_follow = 0")), std::invalid_argument);
  EXPECT_EQ(sim.scenario().fence_radius, 800.0);
  EXPECT_TRUE(sim.scenario().terrain_follow);
  sim.updateScenario(with("fence_radius = 600"));
  sim.updateScenario(with("fence_radius = 800"));  // back to where the ground is known
  EXPECT_EQ(sim.scenario().fence_radius, 800.0);
}

TEST(TerrainFollowing, PeopleOnHillsAreFoundWhereTheyStand) {
  const Terrain hills(25.0, 3);
  CameraSpec cam;
  cam.detect_prob = 1.0;
  cam.false_alarms = 0.0;
  cam.bearing_sigma = 1e-6;
  NavState x;
  x.p = Vec3(200.0, 80.0, -hills.height(200.0, 80.0) - 50.0);
  const Vec2 person(228.0, 95.0);
  SarCamera camera(cam, {person}, 1);
  const auto seen = camera.observe(x.p, x.q, x, MatN::Identity() * 1e-12, nullptr, &hills);
  ASSERT_EQ(seen.size(), 1u);
  EXPECT_LT((seen[0].position - person).norm(), 0.5);
}
