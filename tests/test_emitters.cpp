// An air defence's search radar, and drones finding it by listening.
#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

#include "kestrel/emitters.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/swarm.hpp"

using namespace kestrel;

namespace {

Scenario parse(const std::vector<std::string>& more) {
  Config c = Config::parse(
      "agents = 3\nmission_type = track\nsurvey = 700 -500 1800 500\nfence_radius = 2500\nduration = 400\naltitude = 100\ncomm_range = 2500\n"
      "threats = emitters\ncamera = gimbal\ncamera_fov = 20\nsam_radar = 900 4\nplatforms = tank red 0 1500 -50, sam red 0 1600 -50\n",
      "test");
  for (const std::string& line : more) c.set(line);
  return Scenario::fromConfig(c);
}

int count(const SwarmWorld& w, const std::string& kind) {
  int n = 0;
  for (const SwarmEvent& e : w.events()) n += e.kind == kind ? 1 : 0;
  return n;
}

}  // namespace

TEST(Emitters, ALookSeesLessWithRangeAndInClutter) {
  const Vec3 radar(0.0, 0.0, -4.0);
  EXPECT_NEAR(searchLookProb(900.0, radar, {std::sqrt(sq(900.0) - sq(96.0)), 0.0, -100.0}), 0.5, 1e-9);
  EXPECT_GT(searchLookProb(900.0, radar, {450.0, 0.0, -100.0}), 0.95);
  EXPECT_LT(searchLookProb(900.0, radar, {1800.0, 0.0, -200.0}), 0.01);
  // At 700 m, 100 m up is 8 degrees above the horizon and 20 m up is 1.3: down in the clutter.
  EXPECT_GT(searchLookProb(900.0, radar, {700.0, 0.0, -100.0}), 2.0 * searchLookProb(900.0, radar, {700.0, 0.0, -20.0}));
  EXPECT_EQ(searchLookProb(900.0, radar, {700.0, 0.0, -2.0}), 0.0);
}

TEST(Emitters, ATrackTakesTwoHitsInThreeAndEndsAfterThreeMisses) {
  LookTrack k;
  k.look(true);
  EXPECT_FALSE(k.held);
  k.look(false);
  k.look(false);
  k.look(true);  // the first hit is too long ago
  EXPECT_FALSE(k.held);
  k.look(false);
  k.look(true);
  EXPECT_TRUE(k.held);
  k.look(false);
  k.look(false);
  EXPECT_TRUE(k.held);
  k.look(false);
  EXPECT_FALSE(k.held);
}

// Three ways to approach a radar that drives, 400 runs each. The error must fall well under the first
// guess and agree with the sigma the track claims: two degrees of freedom average 2.
TEST(Emitters, BearingsLocateARadarAndSayHowWell) {
  struct Case { const char* name; double apart, sideways, better; };
  for (const Case& c : {Case{"two drones 200 m apart, crossing", 200.0, 5.0, 0.2}, Case{"one drone, crossing", 0.0, 5.0, 0.3}, Case{"one drone, straight at it", 0.0, 0.0, 0.5}}) {
    Rng rng(7);
    const double noise = 3.0 * kPi / 180.0;
    double nees = 0.0, error = 0.0, first = 0.0;
    constexpr int kRuns = 400;
    for (int run = 0; run < kRuns; ++run) {
      const double power = rng.normal(kPowerSigma);
      const Vec2 v(rng.normal(2.0), rng.normal(2.0));
      Vec2 radar(1700.0, 0.0);
      EmitterTrack e;
      for (int k = 0; k <= 25; ++k, radar += 4.0 * v) {
        for (const double side : {-0.5, 0.5}) {
          if (side > 0.0 && c.apart == 0.0) continue;
          const Vec2 from(40.0 * k, side * c.apart + 4.0 * c.sideways * k), d = radar - from;
          e.hear({from, std::atan2(d.y(), d.x()) + rng.normal(noise), noise, d.norm() * std::exp(power + rng.normal(kSweepSigma))}, 4.0 * k);
          if (k == 0 && side < 0.0) first += (e.position() - radar).norm() / kRuns;
        }
      }
      const Vec2 off = e.position() - (radar - 4.0 * v);
      nees += off.dot(e.positionCov().inverse() * off) / kRuns;
      error += off.norm() / kRuns;
    }
    EXPECT_GT(first, 300.0) << c.name;
    EXPECT_LT(error, c.better * first) << c.name;
    EXPECT_GT(nees, 1.3) << c.name;
    EXPECT_LT(nees, 2.7) << c.name;
  }
}

TEST(Emitters, ATrackProvedWrongStartsAgainInsteadOfForgetting) {
  EmitterTrack e;
  const double noise = 1.0 * kPi / 180.0;
  for (int k = 0; k <= 50; ++k) {
    const Vec2 from(0.0, 10.0 * k), d = Vec2(500.0, 250.0) - from;
    e.hear({from, std::atan2(d.y(), d.x()), noise, d.norm()}, 1.0 * k);
  }
  EXPECT_LT((e.position() - Vec2(500.0, 250.0)).norm(), 100.0);
  e.hear({Vec2::Zero(), -0.75 * kPi, noise, 400.0}, 51.0);  // it is behind instead
  ASSERT_TRUE(e.heard());
  EXPECT_LT(e.position().x(), -100.0);
  EXPECT_LT(e.position().y(), -100.0);
  EXPECT_TRUE(std::isfinite(e.sigma()));
}

TEST(Emitters, DronesHearARadarBeforeItSeesThemAndKeepOut) {
  const Scenario s = parse({});
  SwarmWorld w(s, 3);
  double nearest = 1e9;
  while (w.step()) {
    for (int i = 0; i < w.agents(); ++i) nearest = std::min(nearest, (w.agent(i).truth().p.head<2>() - Vec2(1600.0, -50.0)).norm());
  }
  EXPECT_EQ(count(w, "radar_heard"), 1);  // the others learn of it by radio
  EXPECT_EQ(count(w, "missile_inbound"), 0);
  EXPECT_GT(nearest, 600.0);
  EXPECT_LT(nearest, 1200.0);  // they went to look all the same
}

TEST(Emitters, ASilentRadarIsNeitherHeardNorAbleToFire) {
  const Scenario silent = parse({"sam_cue=50"});  // no drone comes this close to the ground
  SwarmWorld w(silent, 3);
  while (w.step()) {
  }
  EXPECT_EQ(count(w, "radar_heard"), 0);
  EXPECT_EQ(count(w, "radar_track"), 0);
  EXPECT_EQ(count(w, "missile_inbound"), 0);
}

TEST(Emitters, RefusesWhatMakesNoSense) {
  for (const char* bad : {"sam_radar=900", "sam_radar=0 4", "sam_radar=900 0.1", "sam_blink=10", "sam_blink=10 0", "sam_cue=-1", "esm_sigma=0", "esm_range=0",
                          "threats=heard", "platforms=tank red 0 1500 -50"}) {
    EXPECT_THROW(parse({bad}), std::runtime_error) << bad;
  }
  EXPECT_THROW(parse({"sam_blink=10 20", "sam_cue=500"}), std::runtime_error);
}
