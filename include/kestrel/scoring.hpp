#pragma once

#include <map>
#include <ostream>
#include <string>
#include <variant>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/swarm.hpp"

namespace kestrel {

// Scores a flight: metrics first, then one pass/fail check for every `expect_<rule> = <limit>`
// line of its scenario. Everything is computed from the run in memory, not from its files.

// A metric's value. Nothing: the flight has no sample of it (it never landed, say).
using Metric = std::variant<std::monostate, bool, int, double, std::string, std::vector<std::string>>;
using Metrics = std::map<std::string, Metric>;

// Normalized estimation error squared, e' P^-1 e, of the 3-D position at each sample.
std::vector<double> positionNees(const std::vector<FlightSample>& flight);

Metrics runMetrics(const Scenario& scenario, const RunResult& result, const std::vector<FlightSample>& flight);
Metrics swarmMetrics(const Scenario& scenario, const SwarmResult& result);

struct Check {
  std::string rule, label;
  bool passed = false;
  Metric actual;
  std::string limit;
  double margin = 0.0;  // how far inside the limit, as a share of it (at least 1 unit): negative means failed
};

// Checks a scenario's expectations against its metrics, in the order of the rule tables. Throws
// std::runtime_error on an unknown expect_ key or a limit that cannot be read, so calling it
// with no metrics checks the file before a flight. Rules that need every seed are left out.
std::vector<Check> checkFlight(const Config& config, const Metrics& metrics, bool swarm);

// The smallest margin: below zero, at least one check failed. Infinite without checks.
double robustness(const std::vector<Check>& checks);

// Average NEES across N runs of one scenario at each time step (Bar-Shalom's ANEES test). One
// run's samples are correlated in time, so a single run says little about consistency; averaged
// over N independent runs, N * ANEES is chi-square with 3N degrees of freedom.
struct EnsembleNees {
  std::vector<double> anees;
  double low = 0.0, high = 0.0;  // two-sided 95 % bounds
  double inside = 0.0;           // share of time between them
  double mean = 0.0;
};
EnsembleNees ensembleNees(const std::vector<std::vector<double>>& nees);
std::vector<Check> checkEnsemble(const Config& config, const EnsembleNees& ensemble);

std::string toString(const Metric& value);
std::string toString(const Check& check);  // "PASS  Lowest battery level (%): 61.20 (limit >= 20)"

// {"metrics": {...}, "checks": [...]}, for tools that read a run's score.
void writeScore(std::ostream& out, const Metrics& metrics, const std::vector<Check>& checks, const std::string& run_id = {});
void writeEnsemble(std::ostream& out, const EnsembleNees& ensemble, const std::vector<Check>& checks);

}  // namespace kestrel
