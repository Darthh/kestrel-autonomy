#include <gtest/gtest.h>

#include <string>

#include "kestrel/live.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

const char* kScenario =
    "name = live_test\n"
    "agents = 3\n"
    "comm_drop = 0.2\n"
    "survey = 100 -200 500 200\n"
    "survey_spacing = 100\n"
    "duration = 300\n";

// Steps a fresh world from `config` until it reaches the session's time.
void expectSameAsReplay(const LiveSession& live, const std::string& config, std::uint64_t seed) {
  SwarmWorld replay(Scenario::fromConfig(Config::parse(config)), seed);
  while (replay.nextTime() < live.time() - 1e-9 && replay.step()) {
  }
  ASSERT_DOUBLE_EQ(replay.nextTime(), live.time());
  for (int i = 0; i < replay.agents(); ++i) {
    EXPECT_EQ(replay.alive(i), live.world().alive(i)) << "drone " << i;
    EXPECT_EQ(replay.agent(i).truth().p, live.world().agent(i).truth().p) << "drone " << i;
    EXPECT_EQ(replay.agent(i).navigation().state().p, live.world().agent(i).navigation().state().p) << "drone " << i;
  }
}

}  // namespace

TEST(LiveSession, AnExportedSessionReplaysBitForBit) {
  LiveSession live(kScenario, 4);
  live.advance(30.0);
  live.addZone("gps_jammers", 300, 100, 120);
  live.advance(25.0);
  live.addZone("no_fly_zones", 250, -100, 40);
  live.outage("vo_outages", 30.0);
  live.advance(20.0);
  live.failAgent(1);
  live.setWind(9.0, 200.0);
  live.advance(30.0);
  live.endZone("gps_jammers", 0);
  live.advance(40.0);
  const std::string exported = live.exportConfig();
  EXPECT_NE(exported.find("gps_jammers = 300.0 100.0 120.0@30.00"), std::string::npos) << exported;
  EXPECT_NE(exported.find("agent_failures = 1@75.00"), std::string::npos) << exported;
  EXPECT_FALSE(live.world().alive(1));
  expectSameAsReplay(live, exported, 4);
}

TEST(LiveSession, RewindDropsLaterCommandsAndReplaysTheRest) {
  LiveSession live(kScenario, 9);
  live.advance(20.0);
  live.addZone("comm_jammers", 300, 0, 200);
  live.advance(30.0);
  live.failAgent(2);
  live.advance(30.0);
  live.rewind(40.0);  // before the failure, after the jammer
  EXPECT_DOUBLE_EQ(live.time(), 40.0);
  EXPECT_TRUE(live.world().alive(2));
  EXPECT_EQ(live.exportConfig().find("agent_failures = 2"), std::string::npos);
  live.advance(15.0);
  expectSameAsReplay(live, live.exportConfig(), 9);
}

TEST(LiveSession, ABadCommandIsRefusedAndChangesNothing) {
  LiveSession live(kScenario, 1);
  live.advance(10.0);
  const std::string before = live.exportConfig();
  EXPECT_THROW(live.addZone("gps_jammers", 0, 0, -5), std::runtime_error);
  EXPECT_THROW(live.addZone("not_a_key", 0, 0, 5), std::runtime_error);
  EXPECT_THROW(live.failAgent(7), std::runtime_error);
  EXPECT_THROW(live.setWind(40.0, 0.0), std::runtime_error);  // wind_changes caps speed at 15 m/s
  EXPECT_EQ(live.exportConfig(), before);
  EXPECT_NE(live.state().find("\"agents\":["), std::string::npos);
  EXPECT_NE(live.layers().find("\"lanes\":["), std::string::npos);
}


TEST(LiveSession, StreamsEveryVehicleEventOnce) {
  // Polled after every step. The GPS fix taken at the end of the step to 20 s is rejected
  // (glitch), and the wind changes at the start of the next step: two events at the same
  // instant from different steps. The second must still arrive, and no event twice.
  LiveSession live(std::string(kScenario) + "gps_glitches = 19.99-30\ngps_glitch_offset = 80\nwind_changes = 5 90@20\n", 4);
  std::string streamed;
  while (!live.finished() && live.time() < 25.0) {
    live.advance(0.005);
    streamed += live.state();
  }
  const auto count = [](const std::string& text, const std::string& what) {
    std::size_t n = 0;
    for (auto at = text.find(what); at != std::string::npos; at = text.find(what, at + 1)) ++n;
    return n;
  };
  for (int i = 0; i < live.world().agents(); ++i) {
    const AgentSim& a = live.world().agent(i);
    std::size_t expected = 0;
    for (const auto* list : {&a.mission().events(), &a.sensorEvents()}) {
      for (const Event& ev : *list) expected += ev.kind != "waypoint" && ev.kind != "avoidance_clear";
    }
    ASSERT_GT(expected, 0u);
    for (const SwarmEvent& ev : live.world().events()) expected += ev.agent == i && ev.kind != "lane_lost";  // same format
    EXPECT_EQ(count(streamed, "," + std::to_string(i) + ",\""), expected) << "drone " << i;
  }
}
