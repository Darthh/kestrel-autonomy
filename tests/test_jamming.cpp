#include <gtest/gtest.h>

#include <cmath>
#include <string>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/jamming.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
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
