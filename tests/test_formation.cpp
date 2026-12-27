#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <set>
#include <vector>

#include "kestrel/formation.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/swarm.hpp"

using namespace kestrel;

namespace {

FormationSpec spec(const std::string& shape) { return {shape, 25.0, 6.0, {Vec2(0, 0), Vec2(400, 0), Vec2(400, 300)}}; }

// Drones that fly exactly what they are told, over a radio that loses `drop` of the messages. Drone `lost` stops at 40 s.
struct Team {
  explicit Team(const FormationSpec& s, int n, double drop_, int lost_ = -1) : drop(drop_), lost(lost_) {
    for (int i = 0; i < n; ++i) {
      pilots.emplace_back(i, n, s);
      at.push_back(Vec2(-30.0, 30.0 * (i - 0.5 * (n - 1))));
    }
  }
  bool flying(int i) const { return i != lost || t < 40.0; }
  void step() {
    for (std::size_t i = 0; i < pilots.size(); ++i) {
      if (!flying(static_cast<int>(i))) continue;
      at[i] += 0.2 * pilots[i].fly(t, 0.2, at[i], true);
      for (std::size_t j = 0; j < pilots.size(); ++j) {
        if (j != i && rng.uniform() >= drop) pilots[j].hear(pilots[i].message(t));
      }
    }
    t += 0.2;
  }
  std::vector<FormationPilot> pilots;
  std::vector<Vec2> at;
  Rng rng{3};
  double drop, t = 0.0;
  int lost;
};

}  // namespace

TEST(Formation, EveryShapeKeepsItsSpacingAboutItsMiddle) {
  for (const char* shape : {"wedge", "line", "column", "circle"}) {
    for (int count = 2; count <= 7; ++count) {
      Vec2 middle = Vec2::Zero();
      double closest = 1e9;
      for (int i = 0; i < count; ++i) {
        middle += formationSlot(spec(shape), i, count);
        for (int j = 0; j < i; ++j) closest = std::min<double>(closest, (formationSlot(spec(shape), i, count) - formationSlot(spec(shape), j, count)).norm());
      }
      EXPECT_LT(middle.norm(), 1e-9) << shape;
      EXPECT_NEAR(closest, 25.0, 1e-9) << shape << " of " << count;
    }
  }
}

TEST(Formation, FliesTheRouteTogetherOverABadRadio) {
  Team team(spec("wedge"), 5, 0.4);
  while (team.t < 300.0 && !team.pilots[0].finished()) {
    team.step();
    if (team.t < 30.0) continue;
    double least = 1e9, most = 0.0;
    for (const FormationPilot& p : team.pilots) least = std::min(least, p.progress()), most = std::max(most, p.progress());
    EXPECT_LT(most - least, 5.0) << team.t;
  }
  EXPECT_LT(team.t, 180.0);  // 700 m at 6 m/s, and the corner
  for (std::size_t i = 0; i < 5; ++i) EXPECT_LT((team.at[i] - team.pilots[i].place()).norm(), 3.0);
}

TEST(Formation, TheLastDroneFillsTheGapOfALostOne) {
  Team team(spec("line"), 5, 0.2, 1);
  while (team.t < 60.0) team.step();
  std::set<int> places;
  for (int i : {0, 2, 3, 4}) {
    EXPECT_EQ(team.pilots[static_cast<std::size_t>(i)].count(), 4);
    places.insert(team.pilots[static_cast<std::size_t>(i)].slot());
  }
  EXPECT_EQ(places, (std::set<int>{0, 1, 2, 3}));
  EXPECT_EQ(team.pilots[4].slot(), 1);  // the others stay where they are
  EXPECT_EQ(team.pilots[2].slot(), 2);
}

TEST(Swarm, ADroneThatComesHomeForAPackFliesOnUntilTheSurveyIsDone) {
  const std::string area = "agents = 2\nsurvey = 50 -300 650 300\nsurvey_spacing = 100\nbattery_start = 45\nduration = 2400\nseed = 1\n";
  const SwarmResult without = runSwarm(Scenario::fromConfig(Config::parse(area)), 1);
  EXPECT_LT(without.lanes_done, without.lanes);
  SwarmWorld with(Scenario::fromConfig(Config::parse(area + "battery_swap = 30\n")), 1);
  while (with.step()) {
  }
  EXPECT_EQ(with.result().lanes_done, with.result().lanes);
  EXPECT_EQ(with.result().duplicate_lanes, 0);
  int swaps = 0, launches = 0;
  for (const SwarmEvent& e : with.events()) swaps += e.kind == "battery_swap", launches += e.kind == "relaunch";
  EXPECT_GE(launches, 1);
  EXPECT_GE(swaps, launches);
}

TEST(Swarm, ASensorFaultHitsOnlyItsOwnDrone) {
  const Scenario s = Scenario::fromConfig(Config::parse("agents = 2\nsurvey = 50 -100 250 100\nsensor_faults = 1:accel.x bias 30-600 1\nduration = 400\n"));
  const SwarmResult r = runSwarm(s, 1);
  EXPECT_EQ(r.agents[0].outcome, "completed");
  EXPECT_EQ(r.agents[1].outcome, "emergency_land");
  EXPECT_EQ(r.lanes_done, r.lanes);  // the other one flies its lanes
  EXPECT_THROW(Scenario::fromConfig(Config::parse("agents = 2\nsensor_faults = 2:gps out 1-2\n")), std::runtime_error);
}
