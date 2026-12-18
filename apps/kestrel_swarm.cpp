// kestrel_swarm: fly a multi-vehicle search and write swarm.json.
//
//   kestrel_swarm scenarios/swarm_search.cfg --seed 3 --out runs/swarm/3

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

#include "scenario_cli.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/swarm.hpp"

namespace fs = std::filesystem;
using namespace kestrel;

int main(int argc, char** argv) {
  bool validating = true;
  try {
    const auto [scenario_path, out_dir, seed, config] = scenarioArgs(argc, argv);
    const Scenario scenario = Scenario::fromConfig(config);
    if (scenario.agents < 2) throw std::runtime_error("swarm scenarios need agents >= 2");

    validating = false;
    fs::create_directories(out_dir);
    std::ofstream out(out_dir / "swarm.json");
    if (!out) throw std::runtime_error("cannot write " + (out_dir / "swarm.json").string());
    const SwarmResult r = runSwarm(scenario, seed, &out);
    closeOutput(out, out_dir / "swarm.json");
    std::cout << scenario.name << " seed=" << seed << " lanes=" << r.lanes_done << "/" << r.lanes
              << " duplicates=" << r.duplicate_lanes << " t=" << r.end_time << "s\n";
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "kestrel_swarm: " << e.what() << "\n";
    return validating ? 2 : 1;
  }
}
