#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <string>
#include <vector>

#include "kestrel/avoidance.hpp"
#include "kestrel/config.hpp"
#include "kestrel/daa.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/swarm.hpp"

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

// Head-on at 100 m/s from 10 km under DO-365: modified tau (r^2 - DMOD^2) / (100 r) reaches 35 s at
// r = (3500 + sqrt(3500^2 + 4 * 1219.2^2)) / 2 = 3882.8 m, 61.17 s from now, and the aircraft is
// DMOD past the drone, clear again, after 11219.2 m.
TEST(Daa, TimesInsideAreWorkedByHand) {
  const WellClear wc = do365Alerter()[kWarning - 1];
  const auto [enter, leave] = timesInside(Vec3(10000.0, 0.0, 0.0), Vec3(-100.0, 0.0, 0.0), wc.horizontal, wc.vertical, wc.tau);
  EXPECT_NEAR(enter, 61.172, 1e-3);
  EXPECT_NEAR(leave, 112.192, 1e-3);
  // Coming down at 5 m/s from 500 m up it is within 137.16 m from 72.57 s on, later than the horizontal test.
  EXPECT_NEAR(timesInside(Vec3(10000.0, 0.0, -500.0), Vec3(-100.0, 0.0, 5.0), wc.horizontal, wc.vertical, wc.tau).first, 72.568, 1e-3);
}

// On any straight encounter, the closed form and the published well-clear violation agree at every moment.
TEST(Daa, TimesInsideMatchTheWellClearDefinition) {
  Rng rng(3);
  int inside = 0;
  for (int n = 0; n < 2000; ++n) {
    WellClear wc;
    wc.horizontal = 200.0 + 1000.0 * rng.uniform();
    wc.vertical = 30.0 + 200.0 * rng.uniform();
    wc.tau = n % 3 == 0 ? 0.0 : 40.0 * rng.uniform();
    const Vec3 d(8000.0 * rng.uniform() - 4000.0, 8000.0 * rng.uniform() - 4000.0, 600.0 * rng.uniform() - 300.0);
    Vec3 w(120.0 * rng.uniform() - 60.0, 120.0 * rng.uniform() - 60.0, 8.0 * rng.uniform() - 4.0);
    if (n % 2 == 0) w.head<2>() = -w.head<2>().norm() * (d.head<2>() + Vec2(300.0, 0.0)).normalized();  // half of them come close
    const auto [enter, leave] = timesInside(d, w, wc.horizontal, wc.vertical, wc.tau);
    for (double t = 0.0; t < 120.0; t += 1.7) {
      if (std::min(std::abs(t - enter), std::abs(t - leave)) < 1e-6) continue;
      const bool in = enter <= t && t <= leave;
      ASSERT_EQ(losesWellClear(d + w * t, w, wc), in) << "encounter " << n << " at " << t << " s";
      inside += in;
    }
  }
  EXPECT_GT(inside, 1000);
}

// DO-365, head-on at 100 m/s: well clear is lost at 3882.8 m (above), so corrective comes at
// 3882.8 + 55 * 100 = 9382.8 m and warning at 3882.8 + 25 * 100 = 6382.8 m. An aircraft 500 ft above,
// what the preventive alert is for (DO-365B 2.2.4.3.5.1), never goes beyond it; one 750 ft above raises none.
TEST(Daa, AlertLevelsComeAtThePublishedTimes) {
  const Alerter do365 = do365Alerter();
  const auto level = [&](double north, double up, double closing) {
    return alertLevel(Vec3(north, 0.0, -up), Vec3(-closing, 0.0, 0.0), do365);
  };
  EXPECT_EQ(level(9390.0, 0.0, 100.0), kNoAlert);
  EXPECT_EQ(level(9375.0, 0.0, 100.0), kCorrective);
  EXPECT_EQ(level(6390.0, 0.0, 100.0), kCorrective);
  EXPECT_EQ(level(6375.0, 0.0, 100.0), kWarning);
  EXPECT_EQ(level(0.0, 0.0, 100.0), kWarning);
  EXPECT_EQ(level(-1300.0, 0.0, 100.0), kNoAlert);  // past, and opening
  for (const double north : {9375.0, 6375.0, 0.0}) {
    EXPECT_EQ(level(north, 152.4, 100.0), kPreventive);
    EXPECT_EQ(level(north, 228.6, 100.0), kNoAlert);
  }
}

namespace {

// F3442's volume with DO-365's times and its 450 to 700 ft step for the preventive level.
const Alerter kSmall{{609.6, 118.5, 0.0, 55.0}, {609.6, 76.2, 0.0, 55.0}, {609.6, 76.2, 0.0, 25.0}};
constexpr double kDeg = kPi / 180.0;

void expectBands(const std::vector<Band>& got, const std::vector<Band>& want, double scale, double tolerance) {
  ASSERT_EQ(got.size(), want.size());
  for (std::size_t k = 0; k < got.size(); ++k) {
    EXPECT_NEAR(got[k].lo * scale, want[k].lo, tolerance) << "band " << k;
    EXPECT_NEAR(got[k].hi * scale, want[k].hi, tolerance) << "band " << k;
    EXPECT_EQ(got[k].level, want[k].level) << "band " << k;
  }
}

}  // namespace

// A helicopter hovers 1219.2 m north, twice the 609.6 m radius, and the drone flies north at 30 m/s.
TEST(Daa, BandsSayWhatLeadsIntoEachLevel) {
  const std::vector<Traffic> hover{{Vec3(1219.2, 0.0, 0.0), Vec3::Zero()}};
  const Vec3 north(30.0, 0.0, 0.0);
  // Headings within asin(1/2) = 30 deg of it lead in. The way in is 750 m, 25 s, at 23.5 deg by the law of cosines.
  expectBands(guidanceBands(Control::Heading, 0.0, 2.0 * kPi, north, hover, kSmall),
              {{0.0, 23.5, kWarning}, {23.5, 30.0, kCorrective}, {30.0, 330.0, kNoAlert}, {330.0, 336.5, kCorrective}, {336.5, 360.0, kWarning}},
              1.0 / kDeg, 1.0);
  // The edge is 609.6 m ahead: 55 s away at 11.1 m/s, 25 s at 24.4 m/s.
  expectBands(guidanceBands(Control::Speed, 0.0, 30.0, north, hover, kSmall),
              {{0.0, 11.08, kNoAlert}, {11.08, 24.38, kCorrective}, {24.38, 30.0, kWarning}}, 1.0, 0.5);
  // It gets there in 20.3 s: 76.2 m up by then takes 3.75 m/s, and 118.5 m takes 5.83 m/s.
  expectBands(guidanceBands(Control::Climb, -8.0, 8.0, north, hover, kSmall),
              {{-8.0, -5.83, kNoAlert}, {-5.83, -3.75, kPreventive}, {-3.75, 3.75, kWarning}, {3.75, 5.83, kPreventive}, {5.83, 8.0, kNoAlert}},
              1.0, 0.27);
  // A second one, west, closes the headings round 270 deg as well.
  std::vector<Traffic> two = hover;
  two.push_back({Vec3(0.0, -1219.2, 0.0), Vec3::Zero()});
  int closed = 0;
  for (const Band& b : guidanceBands(Control::Heading, 0.0, 2.0 * kPi, north, two, kSmall)) closed += b.level == kWarning;
  EXPECT_EQ(closed, 3);  // 0 to 23.5, 246.5 to 293.5 and 336.5 to 360
}

// Already inside the volume of a helicopter hovering 300 m north, every heading conflicts. At 10 m/s
// straight away from it takes 30.96 s to get out; 2 s more is 329.6 m, 29 deg either side of south.
TEST(Daa, WhenEveryHeadingConflictsTheSoonestWayOutIsGreen) {
  const std::vector<Traffic> hover{{Vec3(300.0, 0.0, 0.0), Vec3::Zero()}};
  const Vec3 own(10.0, 0.0, 0.0);
  expectBands(guidanceBands(Control::Heading, 0.0, 2.0 * kPi, own, hover, kSmall),
              {{0.0, 151.0, kWarning}, {151.0, 209.0, kRecovery}, {209.0, 360.0, kWarning}}, 1.0 / kDeg, 1.0);
}

// An aircraft 800 m north comes at 40 m/s: no 10 m/s heading escapes its 609.6 m. Flying straight at
// it is the soonest way out (28.2 s) but through it: recovery starts at 61 deg, where it passes 500 ft
// off, and ends at 84 deg, 2 s later. From 500 m no heading passes 500 ft off: 125 m is the most, at
// 104 deg, and the headings that pass within a tenth of 500 ft of that are the way out.
TEST(Daa, RecoveryKeepsOffANearMidAirCollision) {
  const Vec3 own(10.0, 0.0, 0.0), south(-40.0, 0.0, 0.0);
  expectBands(guidanceBands(Control::Heading, 0.0, 2.0 * kPi, own, {{Vec3(800.0, 0.0, 0.0), south}}, kSmall),
              {{0.0, 61.0, kWarning}, {61.0, 84.0, kRecovery}, {84.0, 276.0, kWarning}, {276.0, 299.0, kRecovery}, {299.0, 360.0, kWarning}},
              1.0 / kDeg, 1.0);
  for (const Band& b : guidanceBands(Control::Heading, 0.0, 2.0 * kPi, own, {{Vec3(500.0, 0.0, 0.0), south}}, kSmall)) {
    const double off = std::abs(std::remainder(0.5 * (b.lo + b.hi), 2.0 * kPi)) / kDeg;
    if (b.level == kRecovery) {
      EXPECT_GT(off, 91.0);
      EXPECT_LT(off, 117.0);
    }
  }
}

TEST(Daa, AlertsAreLoggedAndScoredWithoutChangingTheFlight) {
  // An aircraft crosses two drones' survey at their height, seen from 1 km all round.
  const std::string cfg = "agents = 2\nduration = 70\nintruder = 1500 30 40 -30 0 10\n";
  const std::string alerts = "daa_alerts = 200 60 0 20, 200 40 0 20, 200 40 0 8\n";
  const auto fly = [](const std::string& text) {
    SwarmWorld world(Scenario::fromConfig(Config::parse(text)), 1);
    while (world.step()) {
    }
    return world;
  };
  const SwarmWorld plain = fly(cfg), alerted = fly(cfg + alerts), unavoided = fly(cfg + alerts + "collision_avoidance = 0\n");
  for (int i = 0; i < 2; ++i) EXPECT_EQ(plain.agent(i).truth().p, alerted.agent(i).truth().p);
  EXPECT_TRUE(plain.result().encounters.empty());
  for (const SwarmWorld* world : {&alerted, &unavoided}) {
    const SwarmResult r = world->result();
    std::vector<std::string> kinds;
    for (const SwarmEvent& e : world->events()) {
      if (e.agent == 0 && e.kind.rfind("alert_", 0) == 0) kinds.push_back(e.kind);
      if (e.kind == "alert_corrective") EXPECT_NE(e.detail.find("intruder: well clear lost in"), std::string::npos) << e.detail;
    }
    EXPECT_EQ(kinds, (std::vector<std::string>{"alert_corrective", "alert_warning", "alert_clear"}));
    ASSERT_EQ(r.encounters.size(), 2u);
    for (const SwarmResult::Encounter& e : r.encounters) {
      EXPECT_EQ(e.aircraft, "intruder");
      for (const auto& lead : e.lead) ASSERT_TRUE(lead.has_value());
      // Raised 20 and 8 s before the 200 m volume, which it takes 5 to 7 s more to cross to the drone.
      EXPECT_GT(*e.lead[kCorrective - 1], 20.0);
      EXPECT_GT(*e.lead[kWarning - 1], 8.0);
      EXPECT_LT(*e.lead[kWarning - 1], *e.lead[kCorrective - 1]);
      EXPECT_EQ(*e.lead[kPreventive - 1], *e.lead[kCorrective - 1]);  // none came before the corrective one
    }
    EXPECT_GT(r.alert_time[kCorrective - 1], 0.0);
    EXPECT_GT(r.alert_time[kWarning - 1], 0.0);
  }
}

TEST(Daa, AlertsAloneSendNoBeacons) {
  // With avoidance off no drone sends beacons. Alerts must not start them: on a radio this slow
  // they would take turns from the lane claims, and other lanes would be flown.
  const std::string cfg = "agents = 3\nduration = 120\ncollision_avoidance = 0\ncomm_drop = 0.3\ncomm_latency = 0.3\n"
                          "comm_bandwidth = 4\ncomm_relay = 1\nintruder = 1500 30 40 -30 0 10\n";
  SwarmWorld plain(Scenario::fromConfig(Config::parse(cfg)), 1), alerted(Scenario::fromConfig(Config::parse(cfg + "daa_alerts = do365\n")), 1);
  while (plain.step()) {
  }
  while (alerted.step()) {
  }
  EXPECT_GT(alerted.result().alert_time[kWarning - 1], 0.0);
  for (int i = 0; i < 3; ++i) EXPECT_EQ(plain.agent(i).truth().p, alerted.agent(i).truth().p);
}

TEST(Daa, AlertKeysAreValidated) {
  const std::string intruder = "agents = 3\nintruder = 0 0 40 30 0 0\n";
  const auto parse = [&](const std::string& alerts) { return Scenario::fromConfig(Config::parse(intruder + "daa_alerts = " + alerts + "\n")); };
  const Alerter do365 = parse("do365").daa_alerts;
  ASSERT_EQ(do365.size(), 3u);
  EXPECT_NEAR(do365[0].vertical, 700.0 * 0.3048, 1e-9);
  EXPECT_NEAR(do365[1].horizontal, 4000.0 * 0.3048, 1e-9);
  EXPECT_NEAR(do365[2].vertical, 450.0 * 0.3048, 1e-9);
  EXPECT_EQ(do365[2].lookahead, 25.0);
  EXPECT_EQ(parse("609.6 118.5 0 55, 609.6 76.2 0 55, 609.6 76.2 0 25").daa_alerts[0].vertical, 118.5);
  EXPECT_TRUE(Scenario::fromConfig(Config::parse(intruder)).daa_alerts.empty());
  EXPECT_THROW(parse("do366"), std::runtime_error);
  EXPECT_THROW(parse("600 100 0 55, 600 70 0 25"), std::runtime_error);                   // two levels
  EXPECT_THROW(parse("600 100 0 55, 600 70 0 55, 600 70 0"), std::runtime_error);         // no alert time
  EXPECT_THROW(parse("600 100 0 55, 600 70 0 55, 600 70 0 25 9"), std::runtime_error);    // too many
  EXPECT_THROW(parse("600 70 0 55, 600 100 0 55, 600 70 0 25"), std::runtime_error);      // corrective taller than preventive
  EXPECT_THROW(parse("600 100 0 25, 600 70 0 55, 600 70 0 25"), std::runtime_error);      // corrective earlier than preventive
  EXPECT_THROW(Scenario::fromConfig(Config::parse("agents = 3\ndaa_alerts = do365\n")), std::runtime_error);  // no aircraft
}
