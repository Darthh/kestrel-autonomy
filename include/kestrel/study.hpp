#pragma once

#include <array>
#include <cstdint>
#include <functional>
#include <string>
#include <utility>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/scoring.hpp"

namespace kestrel {

// Studies: the same scenario flown many times in one process, each flight scored in memory.
// The estimators take any function of the unit cube, so they are tested on ones whose answers are known.

// --- One flight ------------------------------------------------------------------------------

// What a flight showed, for one drone or a swarm.
struct Flight {
  Metrics metrics;
  std::vector<Check> checks;
  std::vector<Event> events;  // one drone's; a swarm has none here
  double robustness = 0.0;    // smallest margin; +inf if refused, -inf if the simulator failed
  bool refused = false;       // the scenario was invalid, so nothing flew
  std::string error;          // why it was refused or failed
  bool passed() const { return error.empty() && robustness >= 0.0; }
};
Flight flyAndScore(Config config, const std::vector<std::string>& overrides, std::uint64_t seed);

// A metric as a number, NaN when the flight has no sample of it. Throws on a name no flight has.
double measureOf(const Metrics& metrics, const std::string& name);

// --- The envelope ----------------------------------------------------------------------------

using Point = std::vector<double>;  // in [0, 1]^dims

// A scenario key and a template whose {lo:hi} placeholders are sampled: "gps_outages={20:120}-{+120:300}".
// {+lo:hi} adds to the value of the placeholder before it, so windows stay ordered.
struct Knob {
  struct Range {
    bool relative = false;
    double lo = 0.0, hi = 0.0;
  };
  std::string key;
  std::vector<std::string> text;  // around the placeholders: one more than there are ranges
  std::vector<Range> ranges;
  static Knob parse(const std::string& spec);  // throws std::runtime_error
};

// One point of the unit cube, all knobs' placeholders in order, as key=value overrides.
std::vector<std::string> overridesAt(const std::vector<Knob>& knobs, const Point& unit);
std::vector<std::string> factorNames(const std::vector<Knob>& knobs);  // key, or key[i] for several placeholders

// --- Search for failures ---------------------------------------------------------------------

struct Candidate {
  Point unit;
  std::vector<std::string> overrides;
  double robustness = 0.0;  // on its worst seed
  std::uint64_t seed = 0;
  std::vector<std::string> failed;
};

// Cross-entropy search for the least robust flights. Returns every candidate, worst first.
std::vector<Candidate> searchFailures(const Config& scenario, const std::vector<Knob>& knobs, const std::vector<std::uint64_t>& seeds,
                                      int iterations, int population, std::uint64_t rng_seed, unsigned threads);
// The worst failures, skipping any within `spacing` (in the unit cube) of one already kept.
std::vector<Candidate> distinctFailures(const std::vector<Candidate>& worst_first, std::size_t keep, double spacing = 0.1);
// The base scenario's text with the failing values appended (later assignments win).
std::string failureScenario(const std::string& base, const Candidate& c, const std::string& name);

// --- Sensitivity and rare failures -----------------------------------------------------------

using Model = std::function<std::vector<double>(const std::vector<Point>&)>;  // one output per point

// The value at quantile q (0 to 1), interpolating between samples.
double quantile(std::vector<double> x, double q);

// The n * (dims + 2) points Saltelli's scheme evaluates: A, B, then A with column i from B.
std::vector<Point> saltelliPoints(std::size_t dims, std::size_t n, Rng& rng);

// Global sensitivity: first-order S1 (the share of the output's variance an input causes on its
// own) and total ST (including every interaction it takes part in), with bootstrap 95 % intervals.
struct Sobol {
  std::vector<double> s1, st;                           // one per input
  std::vector<std::pair<double, double>> s1_ci, st_ci;
  std::size_t rows = 0;  // base samples used (rows with any missing output are dropped)
};
// From the outputs at saltelliPoints. First order: Saltelli et al. (2010); total: Jansen (1999).
Sobol sobolIndices(const std::vector<double>& y, std::size_t dims, int resamples, Rng& rng);

struct FailureOdds {
  double p = 0.0, low = 0.0, high = 0.0;  // failure probability and its 95 % interval
  int runs = 0;                // every evaluation the estimate cost, adaptive levels included
  int failures = 0;            // in the final importance-sampling stage
  std::vector<double> levels;  // each cross-entropy level's threshold
  bool reached = false;        // false: the proposal never got there; p stays unbiased but its interval is shaky
  double ess = 0.0;            // effective sample size of the final stage
  double mc_equivalent = 0.0;  // plain Monte Carlo runs for the same standard error
  Point centre;                // of the final proposal: where failures live
};
// P(score(u) < 0) for u uniform on [0, 1]^dims, by the multilevel cross-entropy method (Rubinstein
// & Kroese) with a Gaussian proposal in standard-normal space, n runs a level, then one
// importance-sampling stage of n runs whose weights are exact likelihood ratios.
FailureOdds failureProbability(const Model& score, std::size_t dims, int n, int max_levels, Rng& rng);

struct Odds {
  double p = 0.0, low = 0.0, high = 0.0;
};
Odds monteCarlo(const Model& score, std::size_t dims, int n, Rng& rng);  // Wilson 95 % interval

// --- Designed experiments --------------------------------------------------------------------

// Every combination of factor levels on several seeds. The file has key = value lines:
//   scenario = armor_column            a name in the scenarios folder, or a .cfg path beside the file
//   seeds = 1-10                       ranges and numbers, separated by commas
//   factor comm_drop = 0 | 0.2 | 0.4   a scenario key and its levels
//   measures = custody, shot_down      metric names
struct Experiment {
  std::string scenario;
  std::vector<std::uint64_t> seeds{1};
  std::vector<std::pair<std::string, std::vector<std::string>>> factors;
  std::vector<std::string> measures;
  static Experiment parse(const std::string& text);  // throws std::runtime_error
  std::vector<std::vector<std::string>> points() const;  // the full factorial, as levels in factor order
};

struct ExperimentRow {
  std::vector<std::string> levels;
  std::uint64_t seed = 0;
  std::optional<bool> passed;    // nothing for a flight that landed on a scenario without expect_ lines
  std::vector<double> measures;  // NaN: no sample, or the simulator failed
};
// Throws std::runtime_error if a design point is refused or a measure is unknown: the design itself is wrong.
std::vector<ExperimentRow> runExperiment(const Experiment& e, const Config& scenario, unsigned threads);
std::string experimentCsv(const Experiment& e, const std::vector<ExperimentRow>& rows);
std::string experimentTable(const Experiment& e, const std::string& name, const std::vector<ExperimentRow>& rows);  // Markdown

// Mean, and the bootstrap 95 % interval of the mean (percentile method; the same every time). NaN without values.
std::array<double, 3> meanInterval(const std::vector<double>& x);

}  // namespace kestrel
