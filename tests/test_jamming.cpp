#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "kestrel/buildings.hpp"
#include "kestrel/config.hpp"
#include "kestrel/jamming.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/scoring.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/swarm.hpp"
#include "kestrel/terrain.hpp"

using namespace kestrel;

namespace {

Satellite up(double degrees) {
  Satellite s;
  s.los = Vec3(std::cos(degrees * kPi / 180.0), 0.0, -std::sin(degrees * kPi / 180.0));
  return s;
}

std::vector<Zone> jammer(double north, double radius) {
  Zone z;
  z.center = Vec2(north, 0.0);
  z.radius = radius;
  return {z};
}

Scenario scenario(const std::string& text) { return Scenario::fromConfig(Config::parse(text)); }

// What drones would note along straight legs at 60 m, a reading every 50 m, about a jammer at (400, 300) with a circle of 250 m.
const Vec2 kThere(400.0, 300.0);
void listenAlong(std::vector<JamReading>& heard, const Vec2& from, const Vec2& to, Rng& rng) {
  const Terrain flat;
  Zone z;
  z.center = kThere;
  z.radius = 250.0;
  const int n = static_cast<int>((to - from).norm() / kJamSpacing);
  for (int k = 0; k <= n; ++k) {
    const Vec2 p = from + (to - from) * k / n;
    JamReading r;
    r.at = Vec3(p.x(), p.y(), -60.0);
    r.place_sigma = 3.0;
    r.level = 10.0 * std::log10(jammingAt(r.at, {z}, 0.0, flat)) + rng.normal(kJamFade);
    r.at.head<2>() += Vec2(rng.normal(3.0), rng.normal(3.0));
    heard.push_back(r);
  }
}
// The finder looks at all of it, and once a little before the end: it wants two looks to agree.
void tell(JammerFinder& finder, const std::vector<JamReading>& heard, const Terrain& map = Terrain()) {
  for (std::size_t i = 0; i < heard.size(); ++i) {
    finder.hear(heard[i]);
    if (i + 6 == heard.size() || i + 1 == heard.size()) finder.look(1.0, map);
  }
}

}  // namespace

TEST(Jamming, IsAsStrongAsItsCircleSays) {
  const Terrain flat;
  const auto jammers = jammer(0.0, 500.0);
  // From 98 m over the jammer: near the ground, the ground itself would already stand in the way.
  const auto place = [](double distance) { return Vec3(std::sqrt(sq(distance) - sq(98.0)), 0.0, -100.0); };
  const auto level = [&](double distance) { return jammingAt(place(distance), jammers, 0.0, flat); };
  // At the edge a satellite 45 degrees up stands 28 dB-Hz over the noise, where the receiver lets go of it. By hand:
  // 38 + 8 sin 45 = 43.657, so the noise is up by 15.657 dB, 36.786 times what it was.
  EXPECT_NEAR(jammedCn0(up(45.0), level(500.0)), kHoldCn0, 1e-9);
  EXPECT_NEAR(1.0 + level(500.0), 36.786, 0.001);
  // Twice as far away it is a quarter as strong.
  EXPECT_NEAR(level(1000.0), level(500.0) / 4.0, 1e-9);
  EXPECT_LT(jammingAt(Vec3(500, 0, -2), jammers, 0.0, flat), 0.8 * level(500.0));
  EXPECT_LT(10.0 * std::log10(1.0 + level(10000.0)), 0.4);
  // Low satellites go further out than high ones.
  const auto lost_at = [&](double degrees) {
    double d = 100.0;
    while (jammedCn0(up(degrees), level(d)) < kHoldCn0) d += 1.0;
    return d;
  };
  EXPECT_NEAR(lost_at(15.0), 770.0, 3.0);
  EXPECT_NEAR(lost_at(90.0), 380.0, 3.0);
  // It is silent before it is switched on, and two of them add up.
  std::vector<Zone> pair{jammers[0], jammers[0]};
  pair[1].active_from = 10.0;
  EXPECT_DOUBLE_EQ(jammingAt(place(500.0), pair, 5.0, flat), level(500.0));
  EXPECT_NEAR(jammingAt(place(500.0), pair, 15.0, flat), 2.0 * level(500.0), 1e-9);
}

TEST(Jamming, AHillStandsInTheWay) {
  // A ridge 60 m high runs east half way between them.
  std::vector<double> grid(65 * 65, 0.0);
  for (int j = 0; j < 65; ++j) {
    for (int i = 0; i < 65; ++i) grid[static_cast<std::size_t>(j * 65 + i)] = std::abs(j - 37) <= 1 ? 60.0 : 0.0;  // 5 cells north
  }
  const Terrain ridge(0.0, 1, grid, 50.0), flat;
  const auto jammers = jammer(500.0, 400.0);
  const auto db = [&](const Terrain& ground, double height) { return 10.0 * std::log10(1.0 + jammingAt(Vec3(0.0, 0.0, -height), jammers, 0.0, ground)); };
  EXPECT_LT(db(ridge, 30.0), db(flat, 30.0) - 9.0);  // hidden behind it
  EXPECT_NEAR(db(ridge, 200.0), db(flat, 200.0), 1e-9);  // and in full view from above
}

TEST(Jamming, NoiseIsThatOfATextbookReceiver) {
  // By hand at 28 dB-Hz: 293.05 m sqrt(2.5 x 0.5 / (2 x 630.96) (1 + 2 / (0.02 x 630.96 x 1.5))) = 9.70 m,
  EXPECT_NEAR(rangeNoise(28.0), 9.70, 0.02);
  EXPECT_NEAR(rangeNoise(44.0), 1.47, 0.01);
  // and 0.19029 m / (2 pi 0.02 s) sqrt(20 / 630.96 (1 + 1 / 12.62)) = 0.280 m/s.
  EXPECT_NEAR(rateNoise(28.0), 0.280, 0.001);
}

TEST(Jamming, TheFixGetsRoughBeforeItIsGone) {
  // Straight at the jammer and past it, 50 m up.
  const std::string text =
      "duration = 400\naltitude = 50\nwaypoints = 0 0 50, 1600 0 50, 0 0 50\nhome = 0 0\nfence_radius = 3000\nmission_end = land\n"
      "gnss_pseudorange = 1\ngps_jammers = 800 0 300\new_routing = 0\n";
  AgentSim agent(scenario(text + "gnss_jamming = 1\n"), 3);
  int most = 0, steps = 0, last = -1;
  double worst_db = 0.0, first_loss = 0.0, no_fix = 0.0, noticed = -1.0;
  while (agent.step() && agent.time() < 200.0) {
    const AgentStatus s = agent.status();
    most = std::max(most, s.satellites);
    if (last >= 0 && s.satellites < last) ++steps;
    const double d = (agent.truth().p.head<2>() - Vec2(800.0, 0.0)).norm();
    if (s.satellites < 8 && first_loss == 0.0) first_loss = d;
    if (s.satellites < 4 && no_fix == 0.0) no_fix = d;
    last = s.satellites;
    worst_db = std::max(worst_db, s.jamming_db);
    if (noticed < 0.0) {
      for (const Event& e : agent.sensorEvents()) {
        if (e.kind == "gps_jamming") noticed = d;
      }
    }
  }
  EXPECT_EQ(most, 8);
  EXPECT_GE(steps, 4);              // one after the other
  EXPECT_GT(first_loss, no_fix + 50.0);
  EXPECT_NEAR(no_fix, 300.0, 120.0);  // about where the circle says
  EXPECT_GT(noticed, 700.0);          // and the receiver reports the noise at once, 800 m away
  EXPECT_GT(worst_db, 25.0);
}

TEST(Jamming, RoughensTheSpeedThatGpsMeasuresToo) {
  // Round a jammer at 320 m without a camera, so the speed comes from GPS.
  const std::string text =
      "duration = 200\naltitude = 50\nwaypoints = 480 0 50, 800 320 50, 1120 0 50\nhome = 0 0\nfence_radius = 3000\nmission_end = land\n"
      "gnss_pseudorange = 1\ngps_jammers = 800 0 250\new_routing = 0\ngps_velocity = 1\nvo_outages = 5-1000\n";
  AgentSim agent(scenario(text + "gnss_jamming = 1\n"), 3);
  double near = 0.0, far = 0.0;
  int n = 0, m = 0;
  while (agent.step() && agent.time() < 190.0) {
    const double d = (agent.truth().p.head<2>() - Vec2(800.0, 0.0)).norm();
    const double e = (agent.navigation().state().v - agent.truth().v).head<2>().squaredNorm();
    if (d < 380.0) near += e, ++n;
    if (d > 550.0 && agent.time() > 20.0) far += e, ++m;
  }
  ASSERT_GT(std::min(n, m), 1000);
  near = std::sqrt(near / n);
  far = std::sqrt(far / m);
  std::printf("speed off by %.3f m/s near the jammer, %.3f m/s far from it\n", near, far);
  EXPECT_LT(far, 0.08);
  EXPECT_GT(near, 0.1);  // 0.065 with a perfect receiver, which only the turns there account for
}

TEST(Jamming, ChangesNothingUnlessAskedTo) {
  const std::string text = "duration = 60\ngnss_pseudorange = 1\n";
  AgentSim plain(scenario(text), 4), quiet(scenario(text + "gnss_jamming = 1\n"), 4);
  while (plain.step() && quiet.step()) {
  }
  EXPECT_EQ(plain.truth().p, quiet.truth().p);  // no jammer, no difference
  EXPECT_EQ(plain.navigation().state().p, quiet.navigation().state().p);
  EXPECT_EQ(plain.status().satellites, -1);
  EXPECT_THROW(scenario("gnss_jamming = 1\n"), std::exception);  // it needs satellites to lose
}

TEST(JammerFinder, OneStraightLineIsNotEnough) {
  // Along a straight line a jammer to the left sounds like one to the right.
  Rng rng(2);
  JammerFinder finder;
  std::vector<JamReading> one, two;
  listenAlong(one, Vec2(-500, 0), Vec2(1300, 0), rng);
  tell(finder, one);
  EXPECT_GT(finder.readings(), 30);
  EXPECT_FALSE(finder.found());
  // A second drone on another line settles it.
  listenAlong(two, Vec2(-500, 700), Vec2(1300, 700), rng);
  tell(finder, two);
  ASSERT_TRUE(finder.found());
  EXPECT_LT((finder.found()->at - kThere).norm(), 60.0);
  EXPECT_NEAR(finder.found()->radius, 250.0, 60.0);
}

TEST(JammerFinder, KnowsHowSureItIs) {
  struct Tries {
    int named = 0, outside = 0;
    double squares = 0.0, spread = 0.0;
  };
  constexpr int kTries = 120;
  const auto fly = [&](const std::vector<std::pair<Vec2, Vec2>>& legs) {
    Tries out;
    for (int k = 0; k < kTries; ++k) {
      Rng rng(100 + static_cast<std::uint64_t>(k));
      JammerFinder finder;
      std::vector<JamReading> heard;
      for (const auto& [from, to] : legs) listenAlong(heard, from, to, rng);
      tell(finder, heard);
      if (!finder.found()) continue;
      ++out.named;
      const double off = (finder.found()->at - kThere).norm();
      out.squares += sq(off);
      out.spread += finder.found()->sigma;
      out.outside += off > 3.5 * finder.found()->sigma;
    }
    std::printf("found %d of %d, %.0f m off (rms), said %.0f m along the worst direction\n", out.named, kTries,
                std::sqrt(out.squares / std::max(out.named, 1)), out.spread / std::max(out.named, 1));
    return out;
  };
  // A survey over it: always found, and as exactly as it says.
  const Tries over = fly({{Vec2(0, 0), Vec2(800, 0)}, {Vec2(800, 150), Vec2(0, 150)}, {Vec2(0, 300), Vec2(800, 300)}, {Vec2(800, 450), Vec2(0, 450)}});
  EXPECT_EQ(over.named, kTries);
  EXPECT_LT(std::sqrt(over.squares / over.named), 25.0);
  EXPECT_LT(std::sqrt(over.squares / over.named), 1.6 * over.spread / over.named);
  EXPECT_GT(std::sqrt(over.squares / over.named), 0.7 * over.spread / over.named);
  EXPECT_LE(over.outside, kTries / 40);
  // Half way round it, at about the same distance, it could also be a strong one far away. It mostly keeps that to itself.
  const Tries round = fly({{Vec2(-200, -100), Vec2(900, -100)}, {Vec2(900, -100), Vec2(900, 600)}});
  EXPECT_LT(round.named, kTries / 2);
  EXPECT_LE(round.outside, 2);
}

TEST(JammerFinder, ReckonsWithHillsThatMuffleTheJammer) {
  // Hills 25 m high. A drone that thinks of open country puts the jammer 100 m off here, and is sure of it to 20 m.
  const Terrain hills(25.0, 7);
  Zone z;
  z.center = kThere;
  z.radius = 250.0;
  double squares = 0.0, spread = 0.0;
  constexpr int kTries = 20;
  for (int k = 0; k < kTries; ++k) {
    Rng rng(300 + static_cast<std::uint64_t>(k));
    JammerFinder finder;
    std::vector<JamReading> heard;
    for (int lane = 0; lane < 5; ++lane) {
      for (int i = 0; i <= 18; ++i) {
        JamReading r;
        r.at = Vec3(50.0 * i, 150.0 * lane, -50.0);
        r.place_sigma = 3.0;
        r.level = 10.0 * std::log10(jammingAt(r.at, {z}, 0.0, hills)) + rng.normal(kJamFade);
        heard.push_back(r);
      }
    }
    tell(finder, heard, hills);
    ASSERT_TRUE(finder.found());
    squares += (finder.found()->at - kThere).squaredNorm() / kTries;
    spread += finder.found()->sigma / kTries;
  }
  std::printf("among hills %.0f m off (rms), said %.0f m along the worst direction\n", std::sqrt(squares), spread);
  EXPECT_LT(std::sqrt(squares), 25.0);
  EXPECT_LT(std::sqrt(squares), 2.0 * spread);
}

TEST(JammerFinder, ReckonsWithBuildingsToo) {
  // Blocks 38 m high on one side. A drone that knows of none puts the jammer over 100 m off.
  std::vector<Building> blocks;
  for (int n = 0; n < 5; ++n) {
    for (int e = 0; e < 7; ++e) {
      const double x = -20.0 + 80.0 * n, y = 80.0 * e;
      blocks.push_back({{Vec2(x, y), Vec2(x + 40, y), Vec2(x + 40, y + 40), Vec2(x, y + 40)}, 0.0, 38.0});
    }
  }
  Terrain town;
  town.setBuildings(std::make_shared<const Buildings>(std::move(blocks)));
  Zone z;
  z.center = kThere;
  z.radius = 250.0;
  double squares = 0.0;
  constexpr int kTries = 3;
  for (int k = 0; k < kTries; ++k) {
    Rng rng(500 + static_cast<std::uint64_t>(k));
    JammerFinder finder;
    for (int lane = 0; lane < 7; ++lane) {
      for (int i = 0; i <= 18; ++i) {
        JamReading r;
        r.at = Vec3(50.0 * i, 110.0 * lane, -50.0);
        r.place_sigma = 3.0;
        r.level = 10.0 * std::log10(jammingAt(r.at, {z}, 0.0, town)) + rng.normal(kJamFade);
        finder.hear(r);
      }
      if (lane > 3) finder.look(lane, town);
    }
    ASSERT_TRUE(finder.found());
    const double off = (finder.found()->at - kThere).norm();
    EXPECT_LT(off, 3.0 * finder.found()->sigma);
    squares += off * off / kTries;
  }
  std::printf("beside a town %.0f m off (rms)\n", std::sqrt(squares));
  EXPECT_LT(std::sqrt(squares), 25.0);
}

TEST(JammerFinder, DoesNotForgetWhatItHeardNearby) {
  // Five drones survey the place, and then fly home and back again far away, where they hear it only faintly.
  Rng rng(9);
  JammerFinder finder;
  std::vector<JamReading> near, far;
  for (int k = 0; k < 5; ++k) listenAlong(near, Vec2(0, 150.0 * k), Vec2(800, 150.0 * k), rng);
  tell(finder, near);
  ASSERT_TRUE(finder.found());
  const double before = finder.found()->sigma;
  for (int k = 0; k < 20; ++k) listenAlong(far, Vec2(-1500, -1000 + 5.0 * k), Vec2(-500, -1000 + 5.0 * k), rng);
  tell(finder, far);
  EXPECT_LE(finder.readings(), 120);
  ASSERT_TRUE(finder.found());
  EXPECT_LT(finder.found()->sigma, 1.5 * before);
  EXPECT_LT((finder.found()->at - kThere).norm(), 40.0);
}

TEST(JammerFinder, ADroneGoesRoundTheJammerThatItFound) {
  // Nobody tells it of the jammer between the survey and its home. It hears it over the survey, and flies home round it.
  const std::string text =
      "duration = 800\naltitude = 60\nsurvey = 500 -400 900 400\nsurvey_spacing = 200\nfence_radius = 3000\ngnss_pseudorange = 1\n"
      "gnss_jamming = 1\ngps_jammers = 300 133 130\n";
  const auto nearest = [&](const std::string& more) {
    AgentSim agent(scenario(text + more), 3);
    double least = 1e9;
    bool back = false;
    while (agent.step()) {
      back = back || agent.truth().p.x() > 850.0;
      if (back) least = std::min(least, (agent.truth().p.head<2>() - Vec2(300, 133)).norm());
    }
    EXPECT_EQ(agent.outcome(), "completed");
    if (!more.empty() && more.find("known") != std::string::npos) {
      EXPECT_TRUE(agent.foundJammer().has_value());
      if (agent.foundJammer()) {
        EXPECT_LT((agent.foundJammer()->at - Vec2(300, 133)).norm(), 3.0 * agent.foundJammer()->sigma + 10.0);
      }
    }
    return least;
  };
  EXPECT_LT(nearest("ew_routing = 0\n"), 130.0);       // the straight way home leads through it
  EXPECT_GT(nearest("gps_jammers_known = 0\n"), 130.0);
  EXPECT_THROW(scenario("gnss_pseudorange = 1\ngps_jammers_known = 0\n"), std::exception);
}

TEST(JammerFinder, AFlightInWhichSomeoneDoesNotKnowFailsItsPassMark) {
  Config config = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/swarm_find_jammer.cfg");
  const auto marks = [&](const std::string& duration) {
    config.set("duration=" + duration);
    const Scenario s = Scenario::fromConfig(config);
    std::vector<Check> out;
    for (const Check& c : checkFlight(config, swarmMetrics(s, runSwarm(s, 1)), true)) {
      if (c.rule.find("jammer") != std::string::npos) out.push_back(c);
    }
    return out;
  };
  const auto early = marks("40"), later = marks("160");
  ASSERT_EQ(early.size(), 2U);
  ASSERT_EQ(later.size(), 2U);
  for (const Check& c : early) EXPECT_FALSE(c.passed) << c.rule;  // nobody knows yet: no figure, and so no pass
  for (const Check& c : later) EXPECT_TRUE(c.passed) << toString(c);
}

TEST(JammerFinder, IsHonestAllTheWayAndNotJustInTheEnd) {
  // Among hills several places can explain what was heard so far. In this flight all three drones once held a place 392 m
  // off to be right to 7 m, for minutes, and knew better in the end.
  Config config = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/swarm_find_jammer.cfg");
  config.set("duration=330");
  SwarmWorld world(Scenario::fromConfig(config), 1);
  int named = 0;
  for (double next = 0.0; world.step();) {
    if (world.time() < next) continue;
    next += 5.0;
    for (int i = 0; i < world.agents(); ++i) {
      const auto& found = world.agent(i).foundJammer();
      if (!found) continue;
      ++named;
      EXPECT_LT((found->at - Vec2(650.0, 120.0)).norm(), 3.5 * found->sigma) << "drone " << i << " at " << world.time() << " s";
    }
  }
  EXPECT_GT(named, 100);
}
