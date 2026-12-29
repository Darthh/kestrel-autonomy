// Metric and rule logic on small synthetic runs, independent of the simulator.
#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <sstream>

#include "kestrel/scoring.hpp"

using namespace kestrel;

namespace {

// Ten seconds hovering over the pad at 10 Hz, with the estimate `err` off.
struct Synthetic {
  Config config;
  RunResult result;
  std::vector<FlightSample> flight;

  explicit Synthetic(const std::string& lines = "", const Vec3& err = Vec3(1, 0, 0), double var = 1.0, int n = 100)
      : config(Config::parse(lines)), flight(static_cast<std::size_t>(n)) {
    for (int i = 0; i < n; ++i) {
      FlightSample& f = flight[static_cast<std::size_t>(i)];
      f.t = i / 10.0;
      f.est_p = err;
      f.cov = Mat3::Identity() * var;
      f.battery = 100.0 - 40.0 * i / (n - 1);
    }
    result.outcome = "completed";
    result.end_time = flight.back().t;
  }
  Metrics metrics() const { return runMetrics(Scenario::fromConfig(config), result, flight); }
  std::vector<Check> checks() const { return checkFlight(config, metrics(), false); }
};

double number(const Metrics& m, const std::string& name) { return std::get<double>(m.at(name)); }
bool missing(const Metrics& m, const std::string& name) { return std::holds_alternative<std::monostate>(m.at(name)); }

}  // namespace

TEST(Scoring, NeesMatchesHandComputationAndUsesCrossCovariance) {
  EXPECT_NEAR(positionNees(Synthetic("", Vec3(2, 0, 0), 4.0).flight).front(), 1.0, 1e-12);
  Synthetic s("", Vec3(1, 1, 0));
  s.flight[0].cov(0, 1) = s.flight[0].cov(1, 0) = 0.5;  // e' P^-1 e = 2 / 1.5
  EXPECT_NEAR(positionNees(s.flight).front(), 4.0 / 3.0, 1e-12);
}

TEST(Scoring, GlitchErrorOnlyCountsTheGlitchWindow) {
  Synthetic s("gps_glitches=2-5");
  EXPECT_DOUBLE_EQ(number(s.metrics(), "max_err_glitch"), 1.0);
  s.flight[30].est_p.x() = 7.0;
  s.flight[60].est_p.x() = 9.0;
  EXPECT_DOUBLE_EQ(number(s.metrics(), "max_err_glitch"), 7.0);
  EXPECT_DOUBLE_EQ(number(s.metrics(), "max_err"), 9.0);
}

TEST(Scoring, GpsOutagesCountElapsedIntervalsAndPassExactLimits) {
  Synthetic s("expect_gps_denied_time_min=240\nexpect_gps_denied_time_max=240", Vec3(1, 0, 0), 1.0, 3001);
  for (std::size_t i = 400; i < 2800; ++i) s.flight[i].gps = false;
  for (const Check& c : s.checks()) EXPECT_TRUE(c.passed) << toString(c);
  for (FlightSample& f : s.flight) f.gps = false;
  EXPECT_DOUBLE_EQ(number(s.metrics(), "gps_denied_time"), 300.0);
  EXPECT_TRUE(missing(s.metrics(), "rmse_h_gps"));
  for (FlightSample& f : s.flight) f.gps = true;
  s.flight.back().gps = false;
  EXPECT_DOUBLE_EQ(number(s.metrics(), "gps_denied_time"), 0.0);
  s.result.end_time = 300.025;
  EXPECT_DOUBLE_EQ(number(s.metrics(), "gps_denied_time"), 0.025);
}

TEST(Scoring, ReportsPassAndFailWithTheMargin) {
  const auto checks = Synthetic("expect_outcome=completed\nexpect_rmse_max=0.5\nexpect_min_battery=50").checks();
  ASSERT_EQ(checks.size(), 3u);
  EXPECT_TRUE(checks[0].passed);
  EXPECT_FALSE(checks[1].passed);  // it is 1.0 m
  EXPECT_DOUBLE_EQ(checks[1].margin, -0.5);
  EXPECT_EQ(toString(checks[1]), "FAIL  Horizontal RMSE with GPS (m): 1.00 (limit <= 0.5)");
  EXPECT_DOUBLE_EQ(checks[2].margin, 0.2);
  EXPECT_DOUBLE_EQ(robustness(checks), -0.5);
  EXPECT_TRUE(std::isinf(robustness({})));
}

TEST(Scoring, ADivergedEstimateFailsInsteadOfHiding) {
  Synthetic s("expect_max_error_max=5");
  s.flight[50].est_p.x() = std::nan("");
  EXPECT_FALSE(s.checks().front().passed);
  EXPECT_LT(robustness(s.checks()), 0.0);
}

TEST(Scoring, UnknownOrUnreadableExpectationsAreErrorsBeforeAFlight) {
  EXPECT_THROW(checkFlight(Config::parse("expect_typo=1"), {}, false), std::runtime_error);
  EXPECT_THROW(checkFlight(Config::parse("expect_custody_min=1"), {}, false), std::runtime_error);  // a swarm's
  EXPECT_THROW(checkFlight(Config::parse("expect_rmse_max=wide"), {}, false), std::runtime_error);
  EXPECT_THROW(checkFlight(Config::parse("expect_fence_respected=typo"), {}, false), std::runtime_error);
}

TEST(Scoring, AMetricWithoutSamplesFailsItsCheck) {
  const auto checks = checkFlight(Config::parse("expect_custody_min=0.8\nexpect_shot_down_max=0"), {{"custody", {}}}, true);
  ASSERT_EQ(checks.size(), 2u);
  EXPECT_FALSE(checks[0].passed || checks[1].passed);
  EXPECT_LT(robustness(checks), 0.0);
}

TEST(Scoring, AnEarlyAlarmFailsTheTimingRule) {
  const struct { const char *rule, *trigger, *alarm; } cases[] = {
      {"imu_fault_within", "gyro_stuck", "imu_fault"},
      {"nav_switch_within", "gyro_offsets", "nav_channel_switch"},
      {"spoof_detected_within", "gps_spoofs", "gps_spoof_detected"},
      {"rth_after_link_loss_max", "link_losses", "rth"},
      {"rth_after_vo_loss_max", "vo_outages", "rth"},
  };
  for (const auto& c : cases) {
    Synthetic s(std::string("expect_") + c.rule + "=0.6\n" + c.trigger + "=5-10");
    s.result.events = {{4.9, c.alarm, ""}, {5.0, "link_lost", ""}, {5.0, "vo_lost", ""}};
    EXPECT_FALSE(s.checks().front().passed) << c.rule;
    s.result.events[0].t = 5.0;
    EXPECT_TRUE(s.checks().front().passed) << c.rule;
  }
}

TEST(Scoring, FenceIsRelativeToHomeAndZonesExpireAtTheEnd) {
  Synthetic s("home=0 600\nfence_radius=500\nexpect_fence_respected=yes\nexpect_nfz_respected=true\nno_fly_zones=0 700 10@0");
  for (std::size_t i = 0; i < s.flight.size(); ++i) s.flight[i].p.y() = i < 50 ? 600 : 700;
  Scenario scenario = Scenario::fromConfig(s.config);
  Metrics m = runMetrics(scenario, s.result, s.flight);
  EXPECT_DOUBLE_EQ(number(m, "max_range"), 100.0);
  EXPECT_DOUBLE_EQ(number(m, "nfz_clearance"), -10.0);
  EXPECT_FALSE(checkFlight(s.config, m, false).back().passed);
  scenario.no_fly_zones[0].active_until = 5.0;
  m = runMetrics(scenario, s.result, s.flight);
  EXPECT_DOUBLE_EQ(number(m, "nfz_clearance"), 90.0);
  for (const Check& c : checkFlight(s.config, m, false)) EXPECT_TRUE(c.passed) << toString(c);
}

TEST(Scoring, BooleanLimitsCanExpectANegativeResult) {
  const Metrics m{{"max_range", 20.0}, {"fence_radius", 10.0}, {"on_deck", false}, {"nfz_clearance", -1.0}, {"landing_sigma", 1.0}, {"landing_error", 4.0}};
  for (const std::string value : {"no", "false", "0"}) {
    const auto checks = checkFlight(Config::parse("expect_fence_respected=" + value + "\nexpect_landed_on_deck=" + value + "\nexpect_nfz_respected=" +
                                                  value + "\nexpect_landing_within_3sigma=" + value), m, false);
    ASSERT_EQ(checks.size(), 4u);
    for (const Check& c : checks) EXPECT_TRUE(c.passed && c.margin >= 0.0) << toString(c);
  }
}

TEST(Scoring, LandingChecksNeedALanding) {
  Synthetic s("expect_landing_within_3sigma=false\nexpect_landing_error_max=3");
  for (const Check& c : s.checks()) EXPECT_FALSE(c.passed) << toString(c);
  s.result.landing_error = 0.0;  // a valid distance
  EXPECT_DOUBLE_EQ(number(s.metrics(), "landing_error"), 0.0);
  EXPECT_NEAR(number(s.metrics(), "landing_sigma"), std::sqrt(2.0), 1e-12);
}

TEST(Scoring, EventsThatMustOccurAreNamedWhenMissing) {
  Synthetic s("expect_events=landed, rth");
  s.result.events = {{1.0, "landed", ""}};
  EXPECT_EQ(toString(s.checks().front()), "FAIL  Events that must occur: missing rth (limit landed, rth)");
  s.result.events.push_back({2.0, "rth", "battery_low: 20 %"});
  EXPECT_TRUE(s.checks().front().passed);
  EXPECT_EQ(std::get<std::string>(s.metrics().at("rth_reason")), "battery_low");
  EXPECT_TRUE(Synthetic("expect_events=").checks().empty());  // names none: nothing to pass
}

TEST(Scoring, PeopleAreMatchedToTracksOneToOne) {
  Synthetic s;
  s.result.sar_targets = {Vec2(0, 0), Vec2(100, 0)};
  Track near, far;
  near.x = Vec2(3, 0);
  far.x = Vec2(12, 0);  // nobody is left for it: the first person already has a nearer track
  s.result.sar_tracks = {far, near};
  const Metrics m = s.metrics();
  EXPECT_DOUBLE_EQ(number(m, "targets_found"), 0.5);
  EXPECT_EQ(std::get<int>(m.at("false_tracks")), 1);
  EXPECT_DOUBLE_EQ(number(m, "geolocation_error_max"), 3.0);
}

TEST(Scoring, CustodyMatchesTracksToVehiclesWithoutIdentity) {
  // Track 0 sits on vehicle 1 and track 1 on vehicle 0: swapped labels, both in custody.
  // A third track 50 m off its nearest vehicle is not.
  SwarmResult r;
  r.lane_done_by = {0};
  r.lane_done_at = {1.0};
  r.agents = {{"completed", std::nullopt, 0.0, 0}};
  r.tracking_until = 100.0;
  const auto log = [](double vehicle, double n, double e) {
    return std::vector<std::array<double, 6>>{{60.0, vehicle, 0, n, e, 1.0}, {61.0, vehicle, 0, n, e, 1.0}, {101.0, vehicle, 0, 9e3, 9e3, 1.0}};
  };
  r.target_log = {log(0, 300, 1), log(300, 1, 0), log(600, 650, 0)};
  const Metrics m = swarmMetrics(Scenario{}, r);
  EXPECT_NEAR(number(m, "custody"), 2.0 / 3.0, 1e-12);
  EXPECT_NEAR(number(m, "track_error_mean"), 52.0 / 3.0, 1e-12);
}

TEST(Scoring, LanesOfAFailedDroneCountAsReassignedOnceAnotherFliesThem) {
  SwarmResult r;
  r.lane_done_by = {0, 1, 1, -1};
  r.lane_done_at = {10.0, 20.0, 30.0, -1.0};
  r.agents = {{"failed", 15.0, 0.0, 0}, {"completed", std::nullopt, 0.0, 0}};
  r.assignments = {{1.0, 0, {1}}, {5.0, 0, {0, 2, 3}}, {6.0, 1, {1}}, {16.0, 0, {}}};
  Metrics m = swarmMetrics(Scenario{}, r);
  EXPECT_EQ(std::get<int>(m.at("reassigned")), 1);  // lane 2; lane 3 is still unfinished
  EXPECT_TRUE(missing(m, "coverage_time"));
  r.lane_done_by[3] = 1;
  r.lane_done_at[3] = 40.0;
  EXPECT_DOUBLE_EQ(number(swarmMetrics(Scenario{}, r), "coverage_time"), 40.0);
}

TEST(Scoring, EnsembleNeesAveragesSeedsAndChecksItsBounds) {
  const EnsembleNees e = ensembleNees({{1.0, 3.0, 100.0}, {5.0, 3.0}});
  ASSERT_EQ(e.anees.size(), 2u);  // as long as the shortest flight
  EXPECT_DOUBLE_EQ(e.anees[0], 3.0);
  EXPECT_NEAR(e.low, 1.237 / 2, 0.02);  // chi-square with 6 degrees of freedom: 1.237 to 14.449
  EXPECT_NEAR(e.high, 14.449 / 2, 0.02);
  EXPECT_DOUBLE_EQ(e.inside, 1.0);
  const Config config = Config::parse("expect_anees_in_bounds_min=0.9");
  EXPECT_TRUE(checkEnsemble(config, e).front().passed);
  EXPECT_TRUE(checkFlight(config, {}, false).empty());  // not a check of one flight
  EXPECT_FALSE(checkEnsemble(config, ensembleNees({{50.0}, {50.0}})).front().passed);
}

TEST(Scoring, TheScoreFileIsJsonWithNullForWhatIsMissing) {
  std::ostringstream out;
  writeScore(out, {{"a", 1.5}, {"b", {}}, {"c", std::nan("")}, {"d", std::vector<std::string>{"x", "y"}}, {"e", true}, {"f", 2}}, {});
  EXPECT_EQ(out.str(), "{\"metrics\": {\n  \"a\": 1.5,\n  \"b\": null,\n  \"c\": null,\n  \"d\": [\"x\", \"y\"],\n  \"e\": true,\n  \"f\": 2},\n\"checks\": []}\n");
}

TEST(Scoring, SamplesDoNotChangeAFlight) {
  const Scenario s = Scenario::fromConfig(Config::parse("duration=20"));
  std::ostringstream with, without;
  std::vector<FlightSample> samples;
  runScenario(s, 3, &with, nullptr, nullptr, &samples);
  runScenario(s, 3, &without);
  EXPECT_EQ(with.str(), without.str());
  const std::string rows = with.str();
  EXPECT_EQ(static_cast<std::ptrdiff_t>(samples.size()), std::count(rows.begin(), rows.end(), '\n') - 1);
}
