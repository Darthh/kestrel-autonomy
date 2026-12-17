#include <gtest/gtest.h>

#include <cmath>
#include <stdexcept>
#include <string>

#include "kestrel/avoidance.hpp"
#include "kestrel/config.hpp"
#include "kestrel/daa.hpp"
#include "kestrel/scenario.hpp"

using namespace kestrel;

TEST(Daa, RadarSeesOnlyItsForwardSector) {
  const RadarSpec spec;
  Rng rng(1);
  for (int k = 0; k < 100; ++k) {
    EXPECT_FALSE(radarLook(spec, Vec3(-300.0, 0.0, 0.0), 0.0, rng));           // behind
    EXPECT_FALSE(radarLook(spec, Vec3(300.0, 0.0, 0.0), kPi, rng));            // heading south, target north
    EXPECT_FALSE(radarLook(spec, Vec3(300.0, 0.0, -150.0), 0.0, rng));         // 27 deg up
    EXPECT_FALSE(radarLook(spec, Vec3(0.0, -300.0, 0.0), kPi / 2.0, rng));     // heading east, target west
  }
  int seen = 0;
  for (int k = 0; k < 100; ++k) seen += radarLook(spec, Vec3(0.0, 300.0, -20.0), kPi / 2.0, rng).has_value();
  EXPECT_GT(seen, 95);  // dead ahead at 300 m, 4 deg up
}

TEST(Daa, DetectionFallsWithRange) {
  const RadarSpec spec;
  EXPECT_NEAR(radarDetectProb(spec, spec.range), 0.5, 1e-9);
  EXPECT_GT(radarDetectProb(spec, 0.5 * spec.range), 0.95);
  EXPECT_LT(radarDetectProb(spec, 2.0 * spec.range), 0.01);
  EXPECT_GT(radarDetectProb(spec, 1.0), 0.999);
}

TEST(Daa, CrossRangeErrorGrowsWithRange) {
  RadarSpec spec;
  spec.range = 1e5;  // always detected
  Rng rng(7);
  for (const double r : {400.0, 1600.0}) {
    double across = 0.0, along = 0.0;
    constexpr int kLooks = 4000;
    Mat3 cov = Mat3::Zero();
    for (int k = 0; k < kLooks; ++k) {
      const auto d = radarLook(spec, Vec3(r, 0.0, 0.0), 0.0, rng);
      ASSERT_TRUE(d);
      along += sq(d->rel.x() - r);
      across += sq(d->rel.y());
      cov = d->cov;
    }
    // Range error stays 5 m; the error across grows as range times the azimuth error.
    EXPECT_NEAR(std::sqrt(along / kLooks), spec.range_sigma, 0.5);
    EXPECT_NEAR(std::sqrt(across / kLooks), r * spec.azimuth_sigma, 0.1 * r * spec.azimuth_sigma);
    EXPECT_NEAR(std::sqrt(cov(1, 1)), r * spec.azimuth_sigma, 1e-9);
    EXPECT_NEAR(std::sqrt(cov(2, 2)), r * spec.elevation_sigma, 1e-9);
  }
}

TEST(Daa, WellClearFollowsDaidalus) {
  const WellClear f3442;  // 609.6 m, 76.2 m, no tau
  WellClear do365;
  do365.horizontal = 1219.2;
  do365.vertical = 137.2;
  do365.tau = 35.0;
  const Vec3 closing(-40.0, 0.0, 0.0);
  EXPECT_TRUE(losesWellClear(Vec3(500.0, 0.0, 0.0), closing, f3442));
  EXPECT_FALSE(losesWellClear(Vec3(800.0, 0.0, 0.0), closing, f3442));     // outside, and no time term
  EXPECT_FALSE(losesWellClear(Vec3(500.0, 0.0, -100.0), closing, f3442));  // 100 m above
  // DO-365: 2 km out, closing at 40 m/s: modified tau (1219^2 - 2000^2) / (2000 * -40) = 31 s, within 35 s.
  EXPECT_TRUE(losesWellClear(Vec3(2000.0, 0.0, 0.0), closing, do365));
  EXPECT_FALSE(losesWellClear(Vec3(2000.0, 0.0, 0.0), -closing, do365));   // opening
  EXPECT_FALSE(losesWellClear(Vec3(2000.0, 1300.0, 0.0), closing, do365));  // will miss by more than DMOD
}

// A drone hovering in an intruder's path keeps out of a well-clear volume it is given, by
// turning or climbing, not just out of the small avoidance cylinder.
TEST(Daa, AvoidanceKeepsAWellClearVolume) {
  WellClear wc;
  wc.horizontal = 200.0;
  wc.vertical = 50.0;
  for (const bool keep : {false, true}) {
    Vec3 p = Vec3::Zero(), v = Vec3::Zero(), q(1500.0, 0.0, 0.0);
    const Vec3 w(-30.0, 0.0, 0.0);
    bool lost = false;
    for (double t = 0.0; t < 100.0; t += 0.1) {
      Neighbour intruder{q, w, 5.0, false};
      if (keep) {
        intruder.radius = wc.horizontal;
        intruder.height = wc.vertical;
        intruder.lookahead = wc.lookahead;
      }
      v = avoidVelocity(p, v, Vec3::Zero(), 1.0, {intruder}, AvoidParams{});
      p += v * 0.1;
      q += w * 0.1;
      lost = lost || losesWellClear(q - p, w - v, wc);
    }
    EXPECT_EQ(lost, !keep);
  }
}

TEST(Daa, ScenarioKeysAreValidated) {
  const std::string intruder = "agents = 3\nintruder = 0 0 40 30 0 0\n";
  const Scenario s = Scenario::fromConfig(Config::parse(intruder + "daa_sensor = radar\ndaa_fov = 60 10\nwell_clear = 609.6 76.2 35\n"));
  EXPECT_EQ(s.daa_sensor, "radar");
  EXPECT_EQ(s.daa_fov[0], 60.0);
  EXPECT_EQ(s.well_clear.size(), 3u);
  EXPECT_THROW(Scenario::fromConfig(Config::parse(intruder + "daa_sensor = lidar\n")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse(intruder + "daa_fov = 60 10\n")), std::runtime_error);  // needs radar
  EXPECT_THROW(Scenario::fromConfig(Config::parse(intruder + "daa_sensor = radar\ndaa_fov = 200 10\n")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse(intruder + "well_clear = 600\n")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("agents = 3\nwell_clear = 600 70\n")), std::runtime_error);  // no intruder
}
