#include <gtest/gtest.h>

#include <algorithm>
#include <set>

#include "kestrel/config.hpp"
#include "kestrel/scenario.hpp"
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
