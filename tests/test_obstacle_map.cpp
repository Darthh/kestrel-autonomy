#include <gtest/gtest.h>

#include <algorithm>

#include "kestrel/config.hpp"
#include "kestrel/obstacle_map.hpp"
#include "kestrel/scene.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {
const Vec3 kEye(0.0, 0.0, -10.0);

// A flight past two buildings the survey lacks, and how close it came to them.
struct Flight {
  std::string outcome;
  double closest = 1e9;
  bool mapped = false;
};
Flight fly(const std::string& extra, std::uint64_t seed = 1) {
  Scenario s = Scenario::fromConfig(Config::parse(
      "survey = 100 -60 240 60\nsurvey_spacing = 120\naltitude = 30\nlidar_range = 40\n"
      "scene_boxes = 150 -80 -60 170 -45 0  230 -20 -34 250 25 0\n" + extra));
  AgentSim sim(s, seed);
  Flight f;
  while (sim.step()) {
    const Vec3 p = sim.truth().p;
    for (const Box& b : s.boxes) f.closest = std::min(f.closest, (b.lower - p).cwiseMax(p - b.upper).cwiseMax(0.0).norm());
  }
  f.outcome = sim.outcome();
  const auto& events = sim.sensorEvents();
  f.mapped = std::any_of(events.begin(), events.end(), [](const Event& e) { return e.kind == "obstacle_mapped"; });
  return f;
}
}  // namespace

TEST(ObstacleMap, TwoSweepsMakeABlockAndNeighboursOfTheSameHeightJoin) {
  ObstacleMap map(Vec2::Zero());
  std::vector<ObstacleMap::Beam> wall;
  for (double e = -4.0; e <= 4.0; e += 2.0)
    for (double up = 6.0; up <= 12.0; up += 2.0) wall.push_back({Vec3(20.0, e, -up), true});
  map.add(kEye, wall);
  EXPECT_FALSE(map.changed());
  EXPECT_TRUE(map.blocks().empty());
  map.add(kEye, wall);
  ASSERT_TRUE(map.changed());
  const auto blocks = map.blocks();
  EXPECT_FALSE(map.changed());
  ASSERT_EQ(blocks.size(), 1u);
  EXPECT_DOUBLE_EQ(blocks[0].base, 5.0);
  EXPECT_DOUBLE_EQ(blocks[0].top, 13.0);
  const Buildings found(blocks);
  EXPECT_DOUBLE_EQ(found.clearance(Vec3(10.0, 0.0, -9.0), 50.0), 9.0);
  EXPECT_DOUBLE_EQ(found.clearance(Vec3(20.0, 8.0, -9.0), 50.0), 3.0);
}

TEST(ObstacleMap, WhatIsSeenThroughIsForgottenAndWhatStillEchoesStays) {
  ObstacleMap map(Vec2::Zero());
  const std::vector<ObstacleMap::Beam> echo{{Vec3(20.0, 0.0, -10.0), true}}, through{{Vec3(40.0, 0.0, -10.0), false}};
  auto both = echo;
  both.push_back(through[0]);
  for (int i = 0; i < 3; ++i) map.add(kEye, echo);
  for (int i = 0; i < 100; ++i) map.add(kEye, both);  // seen through a gap beside it
  EXPECT_EQ(map.blocks().size(), 1u);
  for (int i = 0; i < 40; ++i) map.add(kEye, through);  // it has gone
  EXPECT_TRUE(map.changed());
  EXPECT_TRUE(map.blocks().empty());
}

TEST(ObstacleMap, TheDroneGoesRoundBuildingsItsSurveyLacks) {
  EXPECT_EQ(fly("").outcome, "crashed");
  for (const char* extra : {"onboard_map = 1", "onboard_map = 1\ncruise_speed = 15", "onboard_map = 1\nlidar_range = 20",
                            "onboard_map = 1\ngps_outages = 40-300", "onboard_map = 1\ntrajectory = minsnap",
                            "onboard_map = 1\nbuildings = 0 60 4 150 -80 170 -80 170 -45 150 -45"}) {
    const Flight f = fly(extra);
    EXPECT_EQ(f.outcome, "completed") << extra;
    EXPECT_GT(f.closest, 4.0) << extra;
    EXPECT_TRUE(f.mapped) << extra;
  }
}

TEST(ObstacleMap, OpenGroundAndSurveyedBuildingsAreNotNews) {
  EXPECT_FALSE(fly("onboard_map = 1\nterrain_amplitude = 15\nterrain_follow = 1\nscene_boxes = 900 900 -10 910 910 0").mapped);
  EXPECT_FALSE(fly("onboard_map = 1\nscene_boxes = 900 900 -10 910 910 0\nbuildings = 0 60 4 150 -80 170 -80 170 -45 150 -45").mapped);
}

TEST(ObstacleMap, TheSafetyMonitorStopsAtWhatWasFoundEvenAfterAScenarioChange) {
  // Without route planning nothing but the monitor keeps the drone off the wall.
  Scenario s = Scenario::fromConfig(Config::parse(
      "survey = 100 -60 240 60\nsurvey_spacing = 120\naltitude = 30\nlidar_range = 40\nonboard_map = 1\npath_planning = 0\n"
      "scene_boxes = 150 -80 -60 170 -45 0\n"));
  AgentSim sim(s, 1);
  for (long k = 1; sim.step(); ++k) {
    if (k % 200 == 0) sim.updateScenario(s);  // as a no-fly zone drawn in flight does
  }
  EXPECT_NE(sim.outcome(), "crashed");
}

TEST(ObstacleMap, ACommandedVelocityOnTopOfAPositionStaysWithinWhatTheLidarAllows) {
  AgentSim sim(Scenario::fromConfig(Config::parse("wind_speed = 0\nwind_gust = 0\nlidar_range = 40\nonboard_map = 1")), 1);
  double fastest = 0.0;
  for (long k = 1; k < 8000 && sim.step(); ++k) {  // 40 s
    if (sim.mission().steerable()) sim.mission().steer({true, Vec3(400.0, 0.0, -30.0), Vec3(10.0, 0.0, 0.0), true});
    fastest = std::max(fastest, sim.truth().v.head<2>().norm());
  }
  EXPECT_TRUE(sim.mission().steered());
  EXPECT_LT(fastest, 11.0);  // 10 m/s to the target and 10 more on top would be 20
}

TEST(ObstacleMap, AnEstimateThatHasRunAwayMapsNothing) {
  ObstacleMap map(Vec2(50000.0, 0.0));
  const auto seen = [&](double north) {
    for (int i = 0; i < 3; ++i) map.add(Vec3(north, 0.0, -10.0), {{Vec3(north + 20.0, 0.0, -10.0), true}});
    return map.blocks().size();
  };
  EXPECT_EQ(seen(50000.0), 1u);   // home is far from the origin, and mapped all the same
  EXPECT_EQ(seen(122000.0), 1u);  // 72 km from home: still only the first
}

TEST(ObstacleMap, IsRefusedWhereItCannotWork) {
  EXPECT_THROW(Scenario::fromConfig(Config::parse("onboard_map = 1\nairframe = vtol")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("onboard_map = 1\nship = 1")), std::runtime_error);
}
