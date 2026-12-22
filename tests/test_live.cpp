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

TEST(LiveSession, RecallReleasesClaimsAndSurvivesReplay) {
  LiveSession live(kScenario, 4);
  EXPECT_THROW(live.recallAgent(0), std::runtime_error);
  EXPECT_THROW(live.recallAgent(3), std::runtime_error);
  live.advance(32);
  int first = live.world().laneOwner(0);
  ASSERT_GE(first, 0);
  live.recallAgent(first);
  live.advance(8);
  EXPECT_TRUE(live.world().alive(first));
  EXPECT_NE(live.world().laneOwner(0), first);
  EXPECT_NE(live.exportConfig().find("agent_returns"), std::string::npos);
  expectSameAsReplay(live, live.exportConfig(), 4);
  live.advance(260);
  EXPECT_EQ(live.world().agent(first).outcome(), "rth:operator");
  EXPECT_EQ(live.world().result().lanes_done, 5);
  live.rewind(30);
  EXPECT_EQ(live.exportConfig().find("agent_returns"), std::string::npos);
}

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

TEST(LiveSession, HistoricalExportKeepsOnlyCommandsThroughTheSelectedFrame) {
  LiveSession live(kScenario, 4);
  live.advance(1.5);
  live.addZone("gps_jammers", 300, 100, 120);
  const auto at = live.time();
  const auto expected = live.exportConfig();
  live.advance(0.5);
  live.endZone("gps_jammers", 0);
  live.setWind(9.0, 200.0);
  const auto latest = live.exportConfig();
  EXPECT_EQ(live.exportConfig(at), expected);
  EXPECT_NE(latest, expected);
  EXPECT_EQ(live.exportConfig(), latest);
}

TEST(LiveSession, TimeLimitEndsFlightWithoutCompletingSurvey) {
  LiveSession live("duration = 10\nagents = 2\n", 1);
  live.advance(2.0);
  EXPECT_NE(live.state().find("\"outcome\":\"flying\""), std::string::npos);
  live.advance(10.0);
  ASSERT_TRUE(live.finished());
  const auto final = live.state();
  EXPECT_EQ(final.find("\"flying\""), std::string::npos);
  EXPECT_NE(final.find("\"outcome\":\"timeout\""), std::string::npos);
  EXPECT_NE(final.find("\"surveyed\":null"), std::string::npos);
}

TEST(LiveSession, AnAirDefenseDownsEachDroneSixSecondsAfterLaunch) {
  LiveSession live(kScenario, 4);
  live.advance(20.0);
  live.addZone("air_defenses", 300, 0, 500);  // covers the whole survey
  live.advance(120.0);
  const auto& events = live.world().events();
  int downed = 0;
  for (int i = 0; i < live.world().agents(); ++i) {
    if (!live.world().shotDown(i)) continue;
    ++downed;
    double launch = -1.0, impact = -1.0;
    for (const auto& ev : events) {
      if (ev.agent != i) continue;
      if (ev.kind == "missile_inbound") launch = ev.t;
      if (ev.kind == "shot_down") impact = ev.t;
    }
    ASSERT_GE(launch, 20.0) << "drone " << i;
    EXPECT_NEAR(impact - launch, 6.0, 0.01) << "drone " << i;
    EXPECT_FALSE(live.world().alive(i));
  }
  EXPECT_GT(downed, 0);
  EXPECT_NE(live.state().find("\"shot_down\""), std::string::npos);
  expectSameAsReplay(live, live.exportConfig(), 4);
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

TEST(LiveSession, RewindRestoresTheNearestCheckpointAndBranchesFromIt) {
  LiveSession live(kScenario, 4);
  live.advance(40.0);
  live.addZone("gps_jammers", 300, 100, 120);
  live.advance(60.0);  // checkpoints at 30, 60 and 90 s (then 120)
  live.setWind(9.0, 200.0);
  live.outage("vo_outages", 20.0);
  live.advance(50.0);
  EXPECT_EQ(live.checkpoints(), 4u);
  EXPECT_DOUBLE_EQ(live.rewind(95.0), 90.0);  // replays 5 s, not 95
  EXPECT_DOUBLE_EQ(live.time(), 95.0);
  EXPECT_EQ(live.exportConfig().find("wind_changes = 9"), std::string::npos);
  expectSameAsReplay(live, live.exportConfig(), 4);  // bit for bit what a replay from 0 reaches
  live.failAgent(1);  // a new branch from here
  live.advance(40.0);
  EXPECT_FALSE(live.world().alive(1));
  expectSameAsReplay(live, live.exportConfig(), 4);
  EXPECT_DOUBLE_EQ(live.rewind(10.0), 0.0);  // before the first checkpoint: from the start
  expectSameAsReplay(live, live.exportConfig(), 4);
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

TEST(LiveSession, ReportsEachVehiclesTreeAndTheMissionLimits) {
  LiveSession live(std::string(kScenario) + "nav_sigma_max = 18\n", 2);
  live.advance(30.0);
  const std::string tree = live.tree(1);
  EXPECT_EQ(tree.rfind("{\"name\":\"Root\",\"kind\":\"fallback\",\"status\":\"running\"", 0), 0u) << tree;
  EXPECT_NE(tree.find("\"name\":\"ReturnToHome\""), std::string::npos) << tree;
  EXPECT_THROW(live.tree(3), std::runtime_error);
  EXPECT_NE(live.layers().find("\"nav_sigma_max\":18.00"), std::string::npos) << live.layers();
  EXPECT_NE(live.layers().find("\"airframe\":\"multirotor\""), std::string::npos) << live.layers();
  EXPECT_NE(live.layers().find("\"comm_range\":"), std::string::npos) << live.layers();
  EXPECT_NE(live.state().find("\"goal\":["), std::string::npos) << "a flying drone reports where guidance is taking it";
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

TEST(LiveSession, MixedPadsAndPayloadSurviveEventReplay) {
  LiveSession s(std::string(kScenario) + "airframes=multirotor vtol tailsitter\npayload_fraction=0.15\n", 3);
  s.advance(20);
  s.setWind(3, 210);
  s.advance(2);
  const auto text = s.state();
  EXPECT_NE(text.find("\"airframe\":\"tailsitter\""), std::string::npos);
  EXPECT_NE(text.find("\"velocity\":["), std::string::npos);
  EXPECT_NE(text.find("\"gyro\":["), std::string::npos);
  EXPECT_NE(text.find("\"accel\":["), std::string::npos);
  EXPECT_GT(s.world().agent(0).status().accel.norm(), 0.0);
  EXPECT_EQ(s.world().agent(1).scenario().airframe, "vtol");
  EXPECT_NE(s.layers().find("\"airframes\":[\"multirotor\",\"vtol\",\"tailsitter\"]"), std::string::npos);
  expectSameAsReplay(s, s.exportConfig(), 3);
  EXPECT_THROW(LiveSession("agents=2\nairframes=vtol\n", 1), std::runtime_error);
  EXPECT_THROW(LiveSession("payload_fraction=-1\n", 1), std::runtime_error);
}

TEST(LiveSession, RecordedElevationGridUsesLocalAxesAndClampsAtEdges) {
  std::vector<double> grid;
  std::string cfg = "elevation_step=10\nelevation_grid=";
  for (int j = -32; j <= 32; ++j) {
    for (int i = -32; i <= 32; ++i) {
      grid.push_back(j + 2 * i);
      cfg += " " + std::to_string(j + 2 * i);
    }
  }
  Terrain map(0, 7, grid, 10);
  EXPECT_DOUBLE_EQ(map.height(5, 5), 1.5);
  EXPECT_DOUBLE_EQ(map.height(1000, -500), -32);
  LiveSession s(cfg, 4);
  s.advance(5);
  expectSameAsReplay(s, s.exportConfig(), 4);
  EXPECT_THROW(LiveSession("elevation_grid=0 1\n", 1), std::runtime_error);
  EXPECT_THROW(LiveSession(cfg + "\nship=1\n", 1), std::runtime_error);
}

TEST(LiveSession, RescueAircraftSeeOneSceneThroughSeparateDetectors) {
  LiveSession live("agents=3\nsurvey=100 -150 400 150\nsurvey_spacing=40\nsar_targets=10\n", 1);
  live.advance(80);
  const auto first = live.world().agent(0).result();
  ASSERT_EQ(first.sar_targets.size(), 10u);
  for (int i = 1; i < 3; ++i) EXPECT_EQ(first.sar_targets, live.world().agent(i).result().sar_targets);
  const auto json = live.state();
  EXPECT_NE(json.find("\"sensor\":\"optical\""), std::string::npos);
  EXPECT_NE(json.find("\"sensor\":\"thermal\""), std::string::npos);
  EXPECT_NE(json.find("\"cov\":["), std::string::npos);
  EXPECT_EQ(json.find("sar_targets"), std::string::npos);
  EXPECT_NE(live.layers().find("\"rescue_drift\":["), std::string::npos);
}

TEST(LiveSession, MaritimeSkillExposesDeckAndNoPhantomLanes) {
  LiveSession session("ship=1\nskill=orbit\nskill_args=400 200 80 120\nsar_targets=2\n", 2);
  session.advance(30);
  const std::string text = session.state();
  EXPECT_NE(text.find("\"deck\":{"), std::string::npos);
  EXPECT_NE(text.find("\"observations\":["), std::string::npos);
  EXPECT_NE(text.find("\"lanes\":[]"), std::string::npos);
  EXPECT_NE(session.layers().find("\"lanes\":[]"), std::string::npos);
}
