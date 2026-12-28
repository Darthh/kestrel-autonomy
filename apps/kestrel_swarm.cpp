// kestrel_swarm: fly a multi-vehicle search and write swarm.json.
//
//   kestrel_swarm scenarios/swarm_search.cfg --seed 3 --out runs/swarm/3
//
// --check scores it against the scenario's expect_ lines, prints every check and writes score.json
// too. Exit status: 0 every check passed, 1 the run failed, 2 bad input, 3 a check failed.

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

#include "scenario_cli.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/scoring.hpp"
#include "kestrel/swarm.hpp"

namespace fs = std::filesystem;
using namespace kestrel;

int main(int argc, char** argv) {
  bool validating = true;
  try {
    const auto [scenario_path, out_dir, seed, config, check] = scenarioArgs(argc, argv, true);
    const Scenario scenario = Scenario::fromConfig(config);
    if (scenario.agents < 2) throw std::runtime_error("swarm scenarios need agents >= 2");
    if (check && checkFlight(config, {}, true).empty()) throw std::runtime_error("--check: " + scenario_path + " has no expect_ lines");

    validating = false;
    fs::create_directories(out_dir);
    if (fs::is_regular_file(out_dir / "swarm.json") || fs::is_regular_file(out_dir / "summary.json"))
      discardOutput(out_dir / "score.json");
    std::ofstream out(out_dir / "swarm.json");
    if (!out) throw std::runtime_error("cannot write " + (out_dir / "swarm.json").string());
    const SwarmResult r = runSwarm(scenario, seed, &out);
    closeOutput(out, out_dir / "swarm.json");
    std::cout << scenario.name << " seed=" << seed << " lanes=" << r.lanes_done << "/" << r.lanes
              << " duplicates=" << r.duplicate_lanes << " t=" << r.end_time << "s\n";
    if (!check) return 0;
    const Metrics metrics = swarmMetrics(scenario, r);
    const std::vector<Check> checks = checkFlight(config, metrics, true);
    std::ofstream score(out_dir / "score.json");
    writeScore(score, metrics, checks, scenario.name + "/" + std::to_string(seed));
    closeOutput(score, out_dir / "score.json");
    for (const Check& c : checks) std::cout << "  " << toString(c) << "\n";
    return robustness(checks) >= 0.0 ? 0 : 3;
  } catch (const std::exception& e) {
    std::cerr << "kestrel_swarm: " << e.what() << "\n";
    return validating ? 2 : 1;
  }
}
