#include <gtest/gtest.h>

#include <algorithm>
#include <memory>
#include <set>

#include "kestrel/config.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/swarm.hpp"

using namespace kestrel;

namespace {

std::vector<Lane> rows(int count) {
  std::vector<Lane> lanes;
  for (int i = 0; i < count; ++i) lanes.push_back({Vec3(100, 100.0 * i, -40), Vec3(900, 100.0 * i, -40)});
  return lanes;
}

// Every agent broadcasts to every other until nothing changes.
void converge(std::vector<CbbaAgent>& agents, const std::vector<Vec2>& positions) {
  for (int round = 0; round < 20; ++round) {
    for (std::size_t i = 0; i < agents.size(); ++i) agents[i].buildBundle(positions[i], 0.0);
    for (std::size_t i = 0; i < agents.size(); ++i) {
      for (std::size_t j = 0; j < agents.size(); ++j) {
        if (i != j) agents[j].receive(agents[i].message());
      }
    }
  }
}

}  // namespace

TEST(Cbba, CommanderWeightsRowsAndUnlocksRevisitsOnlyAfterCoverage) {
  const auto cfg = Config::parse("agents=2\nsurvey=100 0 300 200\nsurvey_spacing=100\n"
                                 "survey_priority=120 175 190 200\nsurvey_passes=2\n");
  const auto lanes = surveyLanes(Scenario::fromConfig(cfg));
  ASSERT_EQ(lanes.size(), 6u);
  EXPECT_NE(lanes[2].preferred, lanes[5].preferred);
  CbbaAgent pilot(0, lanes, 10.0);
  pilot.buildBundle(Vec2::Zero(), 0);
  ASSERT_FALSE(pilot.bundle().empty());
  EXPECT_EQ(pilot.bundle().front(), 2);
  for (int j : pilot.bundle()) EXPECT_LT(j, 3);
  for (int j = 0; j < 3; ++j) pilot.markDone(j);
  EXPECT_TRUE(pilot.buildBundle(Vec2::Zero(), 100));
  EXPECT_EQ(pilot.bundle().front(), 5);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("survey_priority=0 0 10 20")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("survey_passes=3")), std::runtime_error);
}

TEST(Swarm, CommanderStopsSurveyForRecovery) {
  auto scenario = Scenario::fromConfig(Config::parse("agents=2\nsurvey_until=36\nduration=240\n"));
  SwarmWorld world(scenario, 2);
  while (world.step()) {}
  for (int i = 0; i < world.agents(); ++i) EXPECT_EQ(world.agent(i).outcome(), "rth:time_budget");
}

TEST(Cbba, AgentsConvergeToDisjointBundlesThatCoverEveryLane) {
  std::vector<CbbaAgent> agents;
  for (int i = 0; i < 3; ++i) agents.emplace_back(i, rows(9), 10.0, 4);
  converge(agents, {Vec2(0, 0), Vec2(0, 400), Vec2(0, 800)});
  std::set<int> claimed;
  for (const auto& a : agents) {
    for (const int lane : a.bundle()) EXPECT_TRUE(claimed.insert(lane).second) << "lane " << lane << " claimed twice";
  }
  EXPECT_EQ(claimed.size(), 9u);
  for (int lane = 0; lane < 9; ++lane) {  // and every agent agrees on who holds what
    EXPECT_EQ(agents[0].winner(lane), agents[1].winner(lane));
    EXPECT_EQ(agents[1].winner(lane), agents[2].winner(lane));
  }
}

TEST(Cbba, LosingALaneReleasesEverythingBidAfterIt) {
  CbbaAgent far(0, rows(4), 10.0, 4), near(1, rows(4), 10.0, 4);
  far.buildBundle(Vec2(0, 1000), 0.0);
  ASSERT_EQ(far.bundle().size(), 4u);
  const int first = far.bundle().front();
  near.buildBundle(Vec2(80, 100.0 * first), 0.0);  // much closer to the far agent's first lane
  EXPECT_TRUE(far.receive(near.message()));
  EXPECT_LT(far.bundle().size(), 4u);
  EXPECT_TRUE(std::find(far.bundle().begin(), far.bundle().end(), first) == far.bundle().end());
}

TEST(Cbba, ForgottenAgentsLanesGoBackToAuction) {
  std::vector<CbbaAgent> agents;
  for (int i = 0; i < 2; ++i) agents.emplace_back(i, rows(6), 10.0, 4);
  converge(agents, {Vec2(0, 0), Vec2(0, 500)});
  const std::vector<int> lost = agents[1].bundle();
  ASSERT_FALSE(lost.empty());
  agents[0].forget(1);
  agents[0].markDone(agents[0].bundle().front());
  agents[0].buildBundle(Vec2(900, 0), 0.0);
  const auto& b = agents[0].bundle();
  EXPECT_TRUE(std::any_of(lost.begin(), lost.end(), [&](int l) { return std::find(b.begin(), b.end(), l) != b.end(); }));
}

TEST(Cbba, ALaterBidOnlyWinsIfItFinishesSooner) {
  CbbaAgent holder(0, rows(1), 10.0, 4), rival(1, rows(1), 10.0, 4);
  holder.buildBundle(Vec2(0, 0), 0.0);  // claims lane 0 at t = 0: finishes about t = 90 s
  // At t = 30 s the rival is right at the lane start, but would still finish after the holder.
  rival.receive(holder.message());
  rival.buildBundle(Vec2(100, 0), 30.0);
  EXPECT_TRUE(rival.bundle().empty());
  // Much later, finishing "sooner" than a stale claim is impossible: still no theft.
  rival.buildBundle(Vec2(100, 0), 200.0);
  EXPECT_TRUE(rival.bundle().empty());
}

TEST(Cbba, DoneFlagsSpreadAndAreFinal) {
  CbbaAgent a(0, rows(3), 10.0, 4), b(1, rows(3), 10.0, 4);
  a.markDone(2);
  b.receive(a.message());
  EXPECT_TRUE(b.done(2));
  b.buildBundle(Vec2(0, 200), 0.0);
  EXPECT_TRUE(std::find(b.bundle().begin(), b.bundle().end(), 2) == b.bundle().end());
}

TEST(Cbba, ALaneInProgressIsScoredOnWhatIsLeftAndKept) {
  // Agent 0 is halfway along lane 0 (heading north to its exit at 900); agent 1 sits idle at
  // the lane's south end. Scored as if it had to restart the lane, agent 0 would lose it.
  const std::vector<Lane> lanes = rows(1);
  std::vector<CbbaAgent> agents = {CbbaAgent(0, lanes, 10.0), CbbaAgent(1, lanes, 10.0)};
  agents[0].setInProgress(0, Vec2(900, 0));
  converge(agents, {Vec2(500, 0), Vec2(100, 30)});
  EXPECT_EQ(agents[0].winner(0), 0);
  EXPECT_EQ(agents[1].winner(0), 0);
}

TEST(Cbba, AFasterAirframeWinsALaneItFinishesSooner) {
  // Lane 0 runs from (100, 0) to (900, 0). A multirotor at 10 m/s sits 100 m from it; a wing at
  // 18 m/s sits 316 m away but still finishes first (62 s against 90 s), so it wins the lane.
  const std::vector<Lane> lanes = rows(1);
  std::vector<CbbaAgent> mixed = {CbbaAgent(0, lanes, 10.0), CbbaAgent(1, lanes, 18.0)};
  converge(mixed, {Vec2(0, 0), Vec2(0, 300)});
  EXPECT_EQ(mixed[0].winner(0), 1);
  std::vector<CbbaAgent> same = {CbbaAgent(0, lanes, 10.0), CbbaAgent(1, lanes, 10.0)};
  converge(same, {Vec2(0, 0), Vec2(0, 300)});
  EXPECT_EQ(same[0].winner(0), 0);
}

TEST(SwarmWorld, EachAirframeBidsAtItsOwnSpeedAndWingsFlyAboveRotors) {
  // One lane, east of the pads (agents 0, 1, 2 launch at -30, 0 and 30 m east). The multirotor
  // on the east pad is nearest; the tail-sitter on the west pad is faster on the wing.
  auto owner = [](const char* airframes) {
    Config c;
    for (const char* kv : {"agents=3", "duration=5", "survey=100 600 500 600", airframes}) c.set(kv);
    SwarmWorld world(Scenario::fromConfig(c), 1);
    while (world.step()) {
    }
    return std::make_pair(world.laneOwner(0), world.agent(0).scenario().altitude - world.agent(1).scenario().altitude);
  };
  EXPECT_EQ(owner("airframes=multirotor multirotor multirotor"), std::make_pair(2, 0.0));
  EXPECT_EQ(owner("airframes=tailsitter multirotor multirotor"), std::make_pair(0, 20.0));
  EXPECT_EQ(owner("airframes=tailsitter vtol tailsitter").second, -20.0);
}

TEST(SwarmWorld, AnIdleMultirotorHoldsAsARelaySoTheFarDronesClaimsGetThrough) {
  // Pads at -30, 0 and 30 m east; lane 0 at -50 m, lane 1 at 600 m, radio range 400 m. Agent 2
  // flies out to lane 1 and out of range; agent 1 has no lane. Ten seconds of silence later the
  // others presume agent 2 lost and re-auction its lane.
  struct Outcome {
    int owner = -1;  // who holds lane 1 at the end
    std::vector<SwarmEvent> relays;
    double east[3] = {0, 0, 0};
  };
  auto run = [](const char* hold) {
    Config c;
    for (const char* kv : {"agents=3", "duration=85", "comm_relay=1", "comm_range=400", "survey=100 -50 300 600",
                           "survey_spacing=650", hold}) {
      c.set(kv);
    }
    SwarmWorld world(Scenario::fromConfig(c), 1);
    while (world.step()) {
    }
    Outcome o;
    o.owner = world.laneOwner(1);
    for (const SwarmEvent& e : world.events()) {
      if (e.kind == "relay") o.relays.push_back(e);
    }
    for (int i = 0; i < 3; ++i) o.east[i] = world.agent(i).truth().p.y();
    return o;
  };
  const Outcome off = run("relay_hold=0");
  EXPECT_TRUE(off.relays.empty());
  EXPECT_EQ(off.owner, 1);  // agent 2 still flies it too: two drones on one lane
  const Outcome on = run("relay_hold=1");
  ASSERT_EQ(on.relays.size(), 1u);
  EXPECT_EQ(on.relays[0].agent, 1);
  EXPECT_NE(on.relays[0].detail.find("agent 2"), std::string::npos);
  EXPECT_EQ(on.owner, 2);  // its claims got through the relay: only agent 2 holds the lane
  EXPECT_LT(on.east[0], on.east[1]);  // the relay sits between the others and agent 2
  EXPECT_LT(on.east[1], on.east[2]);
  Config no_relay;
  no_relay.set("relay_hold=1");
  EXPECT_THROW(Scenario::fromConfig(no_relay), std::runtime_error);  // needs comm_relay
}

TEST(SwarmWorld, APlannedRelayIsInPlaceBeforeTheRadioSplits) {
  // The setup above: agent 2's route takes it out of range at about 55 s. Predicting that from
  // the routes, agent 1 sets out long before, so nobody is ever presumed lost. Without a relay,
  // all three are.
  auto events = [](const char* hold) {
    Config c;
    for (const char* kv : {"agents=3", "duration=85", "comm_relay=1", "comm_range=400", "survey=100 -50 300 600",
                           "survey_spacing=650", hold}) {
      c.set(kv);
    }
    SwarmWorld world(Scenario::fromConfig(c), 1);
    while (world.step()) {
    }
    std::vector<SwarmEvent> out;
    for (const SwarmEvent& e : world.events()) {
      if (e.kind == "relay" || e.kind == "agent_presumed_lost") out.push_back(e);
    }
    return out;
  };
  EXPECT_EQ(events("relay_hold=0").size(), 4u);
  const std::vector<SwarmEvent> planned = events("relay_hold=1");
  ASSERT_EQ(planned.size(), 1u);
  EXPECT_EQ(planned[0].kind, "relay");
  EXPECT_LT(planned[0].t, 30.0);
}

TEST(SwarmWorld, ARelayAnnouncesItselfSoNoSecondDroneFliesOutForTheSameTeammate) {
  // swarm_ddil_relay: agent 2 fails out of range at 250 s. One multirotor holds as its relay
  // and gives it up 10 s later. Before relays announced that, a second drone with no lanes
  // left flew out for agent 2 at about 320 s.
  SwarmWorld world(Scenario::fromConfig(Config::load(std::string(KESTREL_SCENARIO_DIR) + "/swarm_ddil_relay.cfg")), 1);
  while (world.step()) {
  }
  std::vector<SwarmEvent> relays;
  for (const SwarmEvent& e : world.events()) {
    if (e.kind == "relay") relays.push_back(e);
  }
  ASSERT_EQ(relays.size(), 1u);
  EXPECT_NE(relays[0].detail.find("agent 2"), std::string::npos);
}

TEST(SwarmWorld, ALaneThatStartsInAClosedAreaIsNotSearched) {
  // Its end inside the closed area is skipped, and the drone flies to the other one from wherever it is.
  Config c;
  for (const char* kv : {"agents=2", "duration=300", "survey=100 -100 400 100", "survey_spacing=100", "no_fly_zones=100 0 30"}) c.set(kv);
  SwarmWorld world(Scenario::fromConfig(c), 1);
  while (world.step()) {
  }
  ASSERT_EQ(world.lanes().size(), 3u);
  for (int lane = 0; lane < 3; ++lane) {
    const bool closed = world.lanes()[static_cast<std::size_t>(lane)].a.y() == 0.0;
    EXPECT_EQ(world.laneDoneBy(lane) < 0, closed) << lane;
  }
  EXPECT_EQ(std::count_if(world.events().begin(), world.events().end(), [](const SwarmEvent& e) { return e.kind == "lane_blocked"; }), 1);
  for (int i = 0; i < 2; ++i) EXPECT_EQ(world.agent(i).outcome(), "completed");  // nobody waits for it
}

TEST(SwarmWorld, ADroneOnItsWayHomeTakesNoMoreWork) {
  const auto run = [](const char* scenario, std::initializer_list<const char*> changes, int seed) {
    Config c = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/" + scenario);
    for (const char* kv : changes) c.set(kv);
    auto world = std::make_unique<SwarmWorld>(Scenario::fromConfig(c), seed);
    while (world->step()) {
    }
    return world;
  };
  // Lanes: a jammer sends drones home for their navigation.
  const auto search = run("swarm_contested_solo.cfg", {}, 5);
  int returned = 0;
  for (int i = 0; i < search->agents(); ++i) {
    const std::vector<Event> events = search->agent(i).result().events;
    const auto home = std::find_if(events.begin(), events.end(), [](const Event& e) { return e.kind == "rth"; });
    if (home == events.end()) continue;
    ++returned;
    for (const auto& a : search->result().assignments) EXPECT_FALSE(a.agent == i && a.t > home->t && !a.lanes.empty()) << i << " at " << a.t;
  }
  EXPECT_GT(returned, 0);
  // Vehicles to follow, and holding as a relay: recalled by the operator.
  const auto track = run("track_vehicles.cfg", {"agents=3", "ground_targets=2", "agent_returns=0@60", "duration=200"}, 2);
  for (const SwarmEvent& e : track->events()) EXPECT_FALSE(e.kind == "tasked" && e.agent == 0 && e.t > 61.0) << e.t;
  const auto relay = run("swarm_ddil_relay.cfg", {"agent_returns=0@75", "duration=250"}, 1);
  std::set<int> relays;
  for (const SwarmEvent& e : relay->events()) {
    if (e.kind == "relay") relays.insert(e.agent);
  }
  EXPECT_EQ(relays, std::set<int>{1});  // the other one goes
}

TEST(CooperativeLocalization, RepeatedRangesToOneAnchorDoNotCollapseTheCovariance) {
  // Sixty ranges to one anchor whose estimate is 0.4 m off along the line of sight: an error
  // every range repeats. Fused as independent, the drone's variance along the line collapses
  // and that 0.4 m sits many sigma out; fused by covariance intersection it stays consistent.
  auto fuse = [](bool intersect) {
    Config c;
    AgentSim agent(Scenario::fromConfig(c), 1);
    const Vec3 truth = agent.truth().p;
    const Vec3 anchor = truth + Vec3(100.0, 0.0, 0.0);
    const Mat3 anchor_cov = Mat3::Identity() * 0.09;  // 0.3 m
    const double sigma = 0.3;
    for (int k = 0; k < 60; ++k) {
      const double s = intersect ? intersectedRangeSigma(agent.navigation().state().p, agent.navigation().cov().block<3, 3>(0, 0),
                                                         anchor + Vec3(0.4, 0.0, 0.0), anchor_cov, sigma)
                                 : sigma;
      if (s > 0.0) agent.fuseRange(anchor + Vec3(0.4, 0.0, 0.0), anchor_cov, 100.0, s);
    }
    const double var = agent.navigation().cov()(0, 0);  // along the line of sight (north)
    const double err = agent.navigation().state().p.x() - truth.x();
    return std::make_pair(var, sq(err) / var);
  };
  const auto naive = fuse(false), intersected = fuse(true);
  EXPECT_LT(naive.first, 0.01);   // 60 "independent" ranges: about 0.18 / 60
  EXPECT_GT(naive.second, 9.0);   // the shared 0.4 m error is beyond 3 sigma: overconfident
  EXPECT_GE(intersected.first, 0.18 - 1e-6);  // never below one range: 0.3^2 + 0.3^2
  EXPECT_LT(intersected.second, 9.0);
}

TEST(Cbba, ALateOrRelayedOldCopyOfClaimsDoesNotUndoNewerOnes) {
  CbbaAgent a(0, rows(3), 10.0, 4), b(1, rows(3), 10.0, 4);
  a.buildBundle(Vec2(0, 0), 0.0);
  CbbaAgent::Message old_claims = a.message();
  old_claims.stamp = 1.0;
  ASSERT_FALSE(a.bundle().empty());
  const int lane = a.bundle().front();
  // Later, a lets every lane go (as after losing them) and says so.
  CbbaAgent::Message released = old_claims;
  std::fill(released.winner.begin(), released.winner.end(), -1);
  released.stamp = 2.0;
  b.receive(released);
  EXPECT_EQ(b.winner(lane), -1);
  // The older message, delayed or relayed, arrives afterwards: it must not bring the claim back.
  b.receive(old_claims);
  EXPECT_EQ(b.winner(lane), -1);
  // But a done flag in an old message still counts: lanes only ever become done.
  old_claims.done[static_cast<std::size_t>(lane)] = 1;
  b.receive(old_claims);
  EXPECT_TRUE(b.done(lane));
}

TEST(Cbba, IgnoresAMessageThatDoesNotFitItsAuction) {
  CbbaAgent a(0, rows(3), 10.0, 4);
  CbbaAgent::Message m;
  m.from = 1;
  m.winner = {1};  // one lane where the auction has three
  m.bid = {5.0};
  m.done = {1};
  EXPECT_FALSE(a.receive(m));
  EXPECT_FALSE(a.done(0));
}

TEST(SwarmWorld, ASlowLinkMakesNoHealthyDroneLost) {
  Config c;
  for (const char* kv : {"agents=3", "duration=60", "survey=100 -100 300 100", "survey_spacing=100", "comm_latency=8"}) c.set(kv);
  SwarmWorld world(Scenario::fromConfig(c), 3);
  while (world.step()) {
  }
  EXPECT_EQ(std::count_if(world.events().begin(), world.events().end(), [](const SwarmEvent& e) { return e.kind == "agent_presumed_lost"; }), 0);
}

TEST(SwarmWorld, LateRateLimitedRelayedMessagesStillReachTheAuction) {
  // Exercises the delayed-delivery queue (run under the sanitizers in CI): packets wait, are
  // delivered out of order and relayed, and every drone still ends up holding lanes.
  Config c;
  for (const char* kv : {"agents=3", "duration=40", "comm_latency=1.5", "comm_bandwidth=5", "comm_relay=1",
                         "comm_drop=0.3", "survey=100 -300 500 300", "survey_spacing=100"}) {
    c.set(kv);
  }
  SwarmWorld world(Scenario::fromConfig(c), 3);
  while (world.step()) {
  }
  std::set<int> owners;
  for (std::size_t lane = 0; lane < world.lanes().size(); ++lane) owners.insert(world.laneOwner(static_cast<int>(lane)));
  owners.erase(-1);
  EXPECT_EQ(owners.size(), 3u);
}

TEST(LargeFleet, SharesTheRowsInPiecesAndKeepsApart) {
  const Scenario s = Scenario::fromConfig(Config::parse(
      "agents = 24\nsurvey = 100 -200 400 200\nsurvey_spacing = 50\nlane_length = 100\nfence_radius = 1500\ncomm_range = 3000\nduration = 300\naltitude = 20"));
  SwarmWorld world(s, 1);
  ASSERT_EQ(world.lanes().size(), 27u);  // nine rows of 300 m
  for (const Lane& lane : world.lanes()) EXPECT_NEAR((lane.b - lane.a).norm(), 100.0, 1e-9);
  // Launch pads stand in rows of ten, not in a line of 700 m.
  for (int i = 0; i < 24; ++i) {
    EXPECT_LE(std::abs(world.agent(i).scenario().home[1]), 135.0);
    EXPECT_LE(world.agent(i).scenario().home[0], 0.0);
    for (int j = 0; j < i; ++j) EXPECT_GE(std::hypot(world.agent(i).scenario().home[0] - world.agent(j).scenario().home[0],
                                                     world.agent(i).scenario().home[1] - world.agent(j).scenario().home[1]), 29.9);
  }
  double apart = 1e9;
  long k = 0;
  while (world.step()) {
    if (++k % 20) continue;
    for (int i = 0; i < 24; ++i) {
      for (int j = 0; j < i; ++j) {
        if (world.agent(i).mission().airborne() && world.agent(j).mission().airborne())
          apart = std::min(apart, (world.agent(i).truth().p - world.agent(j).truth().p).norm());
      }
    }
  }
  EXPECT_GT(apart, 8.0);
  std::set<int> workers;
  for (std::size_t lane = 0; lane < world.lanes().size(); ++lane) {
    EXPECT_GE(world.laneDoneBy(static_cast<int>(lane)), 0) << lane;
    workers.insert(world.laneDoneBy(static_cast<int>(lane)));
  }
  EXPECT_GT(workers.size(), 8u);
  for (int i = 0; i < 24; ++i) EXPECT_EQ(world.agent(i).outcome(), "completed") << i;
}

TEST(LargeFleet, HasItsLimits) {
  const auto read = [](const std::string& text) { return Scenario::fromConfig(Config::parse(text)); };
  EXPECT_EQ(read("agents = 100\nagent_failures = 99@50").agents, 100);
  EXPECT_ANY_THROW(read("agents = 101"));
  EXPECT_ANY_THROW(read("agents = 9\nairframe = tailsitter"));  // too few heights for so many wings
  EXPECT_EQ(read("agents = 8\nairframe = tailsitter").agents, 8);
  EXPECT_ANY_THROW(read("agents = 1\nlane_length = 100"));
  EXPECT_ANY_THROW(read("agents = 4\nlane_length = 10"));
}
