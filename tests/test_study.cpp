// Studies: the estimators on functions whose answers are known in closed form, then the simulator.
#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <set>

#include "kestrel/batch.hpp"
#include "kestrel/study.hpp"

using namespace kestrel;

namespace {

std::vector<double> valuesOf(const std::vector<Point>& points, double (*f)(const Point&)) {
  std::vector<double> y;
  std::transform(points.begin(), points.end(), std::back_inserter(y), f);
  return y;
}

constexpr double kA = 7.0, kB = 0.1;
double ishigami(const Point& u) {
  const double x = kPi * (2 * u[0] - 1), y = kPi * (2 * u[1] - 1), z = kPi * (2 * u[2] - 1);
  return std::sin(x) + kA * sq(std::sin(y)) + kB * std::pow(z, 4) * std::sin(x);
}

Config nominal(const std::string& extra = "") {
  Config config = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/nominal.cfg");
  if (!extra.empty()) config.set(extra);
  return config;
}

}  // namespace

TEST(Study, IshigamiIndicesMatchTheAnalyticValues) {
  const double v1 = 0.5 * sq(1 + kB * std::pow(kPi, 4) / 5), v2 = kA * kA / 8, v13 = kB * kB * std::pow(kPi, 8) * (1.0 / 18 - 1.0 / 50), var = v1 + v2 + v13;
  const double s1[] = {v1 / var, v2 / var, 0.0}, st[] = {(v1 + v13) / var, v2 / var, v13 / var};  // 0.314 0.442 0, 0.558 0.442 0.244
  Rng rng(3);
  const auto y = valuesOf(saltelliPoints(3, 20000, rng), ishigami);
  const Sobol s = sobolIndices(y, 3, 100, rng);
  for (std::size_t i = 0; i < 3; ++i) {
    EXPECT_NEAR(s.s1[i], s1[i], 0.03);
    EXPECT_NEAR(s.st[i], st[i], 0.03);
    EXPECT_TRUE(s.s1_ci[i].first <= s1[i] + 0.01 && s1[i] - 0.01 <= s.s1_ci[i].second) << i;
    EXPECT_TRUE(s.st_ci[i].first <= st[i] + 0.01 && st[i] - 0.01 <= s.st_ci[i].second) << i;
  }
}

TEST(Study, AnAdditiveModelHasEqualFirstOrderAndTotalIndicesAndMissingRowsAreDropped) {
  Rng rng(5);
  auto y = valuesOf(saltelliPoints(4, 20000, rng), [](const Point& u) { return 4 * u[0] + 2 * u[1] + u[2]; });
  y[0] = y[7] = std::nan("");  // runs whose metric was missing
  const Sobol s = sobolIndices(y, 4, 50, rng);
  EXPECT_EQ(s.rows, 19998u);
  const double share[] = {16.0 / 21, 4.0 / 21, 1.0 / 21, 0.0};
  for (std::size_t i = 0; i < 4; ++i) {
    EXPECT_NEAR(s.s1[i], share[i], 0.03);
    EXPECT_NEAR(s.st[i], s.s1[i], 0.03);
  }
  EXPECT_THROW(sobolIndices(std::vector<double>(12, std::nan("")), 4, 50, rng), std::runtime_error);
  for (double& v : y) v += 1000.0;  // a constant changes nothing, however large beside the spread
  const Sobol far = sobolIndices(y, 4, 50, rng);
  for (std::size_t i = 0; i < 4; ++i) EXPECT_NEAR(far.s1[i], s.s1[i], 1e-6);
}

// It fails when every input is in the top 4.64 % of its range: P = 0.0464^3 = 1e-4 exactly.
TEST(Study, CrossEntropyFindsAOneInTenThousandFailureFarCheaperThanMonteCarlo) {
  const auto corner = [](const std::vector<Point>& u) {
    return valuesOf(u, [](const Point& x) { return 1.0 - std::cbrt(1e-4) - *std::min_element(x.begin(), x.end()); });
  };
  int covered = 0;
  double total = 0.0;
  constexpr int kTries = 40;
  for (std::uint64_t seed = 0; seed < kTries; ++seed) {
    Rng rng(seed);
    const FailureOdds f = failureProbability(corner, 3, 400, 8, rng);
    EXPECT_TRUE(f.reached);
    EXPECT_LT(f.runs, f.mc_equivalent / 10) << "importance sampling should cost far fewer runs than plain Monte Carlo";
    covered += f.low <= 1e-4 && 1e-4 <= f.high ? 1 : 0;
    total += f.p / kTries;
  }
  EXPECT_NEAR(total, 1e-4, 0.1e-4);  // unbiased
  EXPECT_GE(covered, 34);            // of 40 95 % intervals
}

TEST(Study, FailureOddsStayAProbabilityWhenNothingOrEverythingFails) {
  const auto always = [](double score) { return [score](const std::vector<Point>& u) { return std::vector<double>(u.size(), score); }; };
  for (std::uint64_t seed = 0; seed < 20; ++seed) {
    Rng rng(seed);
    const FailureOdds none = failureProbability(always(1.0), 2, 100, 4, rng), all = failureProbability(always(-1.0), 2, 100, 4, rng);
    EXPECT_TRUE(none.p == 0.0 && none.low == 0.0 && none.high >= 0.029 && none.high <= 1.0) << none.high;  // 3 in 100 at best
    EXPECT_TRUE(all.p > 0.5 && all.p <= 1.0 && all.high <= 1.0) << all.p;
  }
}

TEST(Study, MonteCarloIntervalBracketsTheTruthAndIsSaneWithNoFailures) {
  Rng rng(2);
  const Odds some = monteCarlo([](const std::vector<Point>& u) { return valuesOf(u, [](const Point& x) { return x[0] - 0.2; }); }, 1, 2000, rng);
  EXPECT_TRUE(some.low < 0.2 && 0.2 < some.high);
  EXPECT_NEAR(some.p, 0.2, 0.03);
  const Odds none = monteCarlo([](const std::vector<Point>& u) { return std::vector<double>(u.size(), 1.0); }, 2, 100, rng);
  EXPECT_TRUE(none.p == 0.0 && none.low == 0.0 && none.high > 0.0 && none.high < 0.05);
}

TEST(Study, QuantilesInterpolateAndKeepInfinity) {
  EXPECT_DOUBLE_EQ(quantile({3, 1, 2, 4}, 0.5), 2.5);
  EXPECT_DOUBLE_EQ(quantile({3, 1, 2, 4}, 1.0), 4.0);
  const double inf = std::numeric_limits<double>::infinity();
  EXPECT_EQ(quantile({-inf, 1, 2}, 0.1), -inf);  // a crash among the flights, not a NaN
}

TEST(Study, TemplatesFillOrderedWindowsAndRejectBadSpecs) {
  const std::vector<Knob> knobs{Knob::parse("wind_speed = {0:10}"), Knob::parse("gps_outages={0:100}-{+10:20}")};
  EXPECT_EQ(factorNames(knobs), (std::vector<std::string>{"wind_speed", "gps_outages[0]", "gps_outages[1]"}));
  EXPECT_EQ(overridesAt(knobs, {0.5, 0.5, 0.0}), (std::vector<std::string>{"wind_speed=5", "gps_outages=50-60"}));
  EXPECT_EQ(overridesAt({Knob::parse("gps_jammers={0:600} {-300:300} {50:200}")}, {0.0, 0.5, 1.0}).front(), "gps_jammers=0 0 200");
  for (const char* bad : {"wind_speed=7", "wind_speed={5:1}", "gps_outages={+1:2}", "={0:1}", "wind_speed"}) EXPECT_THROW(Knob::parse(bad), std::runtime_error) << bad;
}

TEST(Study, OnlyARefusedScenarioIsAnInvalidSample) {
  const Flight refused = flyAndScore(nominal(), {"wind_speed=fast"}, 1);
  EXPECT_TRUE(refused.refused && refused.robustness > 0.0 && !refused.passed());
  const Flight typo = flyAndScore(nominal(), {"expect_typo=1"}, 1);
  EXPECT_TRUE(typo.refused);
  EXPECT_NE(typo.error.find("expect_typo"), std::string::npos);
}

TEST(Study, TheSearchFindsAFailureThatItsWrittenScenarioReproduces) {
  const Config config = nominal();
  const std::vector<Knob> knobs{Knob::parse("gps_outages={0:500}-{+20:300}")};
  const auto tried = searchFailures(config, knobs, {1}, 3, 8, 0, 4);
  ASSERT_EQ(tried.size(), 24u);
  EXPECT_TRUE(std::is_sorted(tried.begin(), tried.end(), [](const Candidate& a, const Candidate& b) { return a.robustness < b.robustness; }));
  const auto found = distinctFailures(tried, 1);
  ASSERT_EQ(found.size(), 1u) << "an outage covering the landing breaks nominal's landing limit";
  EXPECT_FALSE(found[0].failed.empty());
  const Config replay = Config::parse(failureScenario("landing = none\n# old\n\n", found[0], "worst"));
  EXPECT_EQ(replay.text("name", ""), "worst");
  Config again = nominal("gps_outages=" + replay.text("gps_outages", ""));
  EXPECT_DOUBLE_EQ(flyAndScore(again, {}, static_cast<std::uint64_t>(replay.number("seed", 0))).robustness, found[0].robustness);
  const auto one = searchFailures(config, knobs, {1}, 1, 4, 7, 1), four = searchFailures(config, knobs, {1}, 1, 4, 7, 4);
  for (std::size_t i = 0; i < one.size(); ++i) EXPECT_TRUE(one[i].overrides == four[i].overrides && one[i].robustness == four[i].robustness);
}

TEST(Study, NearDuplicatesOfAFailureAreSkipped) {
  const std::vector<Candidate> tried{{{0.5, 0.5}, {}, -3, 1, {}}, {{0.55, 0.45}, {}, -2, 1, {}}, {{0.5, 0.9}, {}, -1, 1, {}}, {{0.0, 0.0}, {}, 1, 1, {}}};
  const auto kept = distinctFailures(tried, 5);
  ASSERT_EQ(kept.size(), 2u);
  EXPECT_DOUBLE_EQ(kept[1].robustness, -1.0);
  EXPECT_EQ(distinctFailures(tried, 1).size(), 1u);
}

TEST(Study, AnExperimentFileParsesIntoAFullFactorial) {
  const Experiment e = Experiment::parse("scenario = armor_column   # in scenarios/\nseeds = 1-3, 7\n\nfactor comm_drop = 0 | 0.2 | 0.4\nfactor agents = 3 | 4\nmeasures = custody, shot_down\n");
  EXPECT_EQ(e.seeds, (std::vector<std::uint64_t>{1, 2, 3, 7}));
  EXPECT_EQ(e.measures, (std::vector<std::string>{"custody", "shot_down"}));
  const auto points = e.points();
  ASSERT_EQ(points.size(), 6u);
  EXPECT_EQ(points.front(), (std::vector<std::string>{"0", "3"}));
  EXPECT_EQ(points.back(), (std::vector<std::string>{"0.4", "4"}));
  EXPECT_EQ(std::set<std::vector<std::string>>(points.begin(), points.end()).size(), 6u);
  // A level may hold commas and spaces, as platforms lines do.
  const std::string column = "tank red 3 0 0, apc red 3 10 0";
  EXPECT_EQ(Experiment::parse("scenario = nominal\nfactor platforms = " + column + " | none\nmeasures = max_err").factors[0].second, (std::vector<std::string>{column, "none"}));
}

TEST(Study, ABadExperimentFileIsRefused) {
  const std::string good = "scenario = nominal\nmeasures = max_err\n";
  EXPECT_NO_THROW(Experiment::parse(good));
  for (const std::string bad : {"colour = red", "factor a = 1 | 2\nfactor a = 3", "factor a = 1 | | 2", "factor a b = 1", "seeds = 3-1", "seeds = 1, 1", "seeds = one", "seeds"})
    EXPECT_THROW(Experiment::parse(good + bad), std::runtime_error) << bad;
  EXPECT_THROW(Experiment::parse("scenario = nominal"), std::runtime_error);
  EXPECT_THROW(Experiment::parse("measures = max_err"), std::runtime_error);
}

TEST(Study, TheBootstrapIntervalBracketsTheMean) {
  Rng rng(1);
  std::vector<double> x;
  for (int i = 0; i < 40; ++i) x.push_back(10.0 + rng.normal(2.0));
  const auto [mean, low, high] = meanInterval(x);
  EXPECT_TRUE(low < mean && mean < high);
  EXPECT_NEAR(high - low, 2 * 1.96 * 2.0 / std::sqrt(40.0), 0.4);  // about the normal-theory width
  EXPECT_EQ(meanInterval({5.0, 5.0}), (std::array<double, 3>{5.0, 5.0, 5.0}));
  EXPECT_TRUE(std::isnan(meanInterval({})[0]));
}

TEST(Study, TablesCountPassesAndSkipMissingSamples) {
  const Experiment e = Experiment::parse("scenario = nominal\nseeds = 1-3\nfactor platforms = none | a, b\nmeasures = max_err, landing_error");
  const double none = std::nan("");
  const std::vector<ExperimentRow> rows{{{"none"}, 1, true, {1.0, 0.5}}, {{"none"}, 2, true, {2.0, none}}, {{"none"}, 3, false, {none, none}},
                                        {{"a, b"}, 1, false, {none, none}}, {{"a, b"}, 2, false, {none, none}}, {{"a, b"}, 3, false, {none, none}}};
  const std::string table = experimentTable(e, "nominal", rows), csv = experimentCsv(e, rows);
  EXPECT_NE(table.find("| platforms | passed | max_err | landing_error |"), std::string::npos);
  EXPECT_NE(table.find("| none | 2/3 | 1.5 ["), std::string::npos) << table;
  EXPECT_NE(table.find("(1 seeds)"), std::string::npos);
  EXPECT_NE(table.find("| a, b | 0/3 | n/a | n/a |"), std::string::npos);
  EXPECT_EQ(csv.substr(0, csv.find('\n', 50)), "platforms,seed,passed,max_err,landing_error\nnone,1,1,1,0.5");
  EXPECT_NE(csv.find("\"a, b\",3,0,,\n"), std::string::npos);
}

TEST(Study, AnExperimentWithoutExpectationsCountsNoPasses) {
  Config bare;
  bare.set("duration=5");
  const Experiment e = Experiment::parse("scenario = bare\nseeds = 1-2\nfactor wind_speed = 0 | 5\nmeasures = max_err");
  const auto rows = runExperiment(e, bare, 2);
  for (const ExperimentRow& r : rows) EXPECT_FALSE(r.passed.has_value());
  EXPECT_NE(experimentTable(e, "bare", rows).find("| 0 | n/a | "), std::string::npos);
  EXPECT_NE(experimentCsv(e, rows).find("\n0,1,,"), std::string::npos);
}

TEST(Study, ASmallExperimentFliesEveryPointOnEverySeed) {
  const Config config = nominal("duration=40");
  Experiment e = Experiment::parse("scenario = nominal\nseeds = 1-2\nfactor wind_speed = 0 | 10\nmeasures = max_err, landing_error");
  const auto rows = runExperiment(e, config, 4);
  ASSERT_EQ(rows.size(), 4u);
  for (const ExperimentRow& r : rows) EXPECT_TRUE(r.measures[0] > 0.0 && std::isnan(r.measures[1]) && r.passed == false);  // cut short in the air
  EXPECT_DOUBLE_EQ(rows[2].measures[0], std::get<double>(flyAndScore(config, {"wind_speed=10"}, 1).metrics.at("max_err")));
  e.measures = {"max_errr"};
  EXPECT_THROW(runExperiment(e, config, 4), std::runtime_error);
  e.factors[0].second = {"fast"};
  EXPECT_THROW(runExperiment(e, config, 4), std::runtime_error);
}

TEST(Study, ASwarmIsScoredToo) {
  Config config = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/swarm_search.cfg");
  const Flight f = flyAndScore(config, {"duration=30"}, 1);
  EXPECT_FALSE(f.refused);
  EXPECT_TRUE(f.metrics.count("lanes_completed") == 1 && !f.checks.empty() && f.robustness < 0.0);
}
