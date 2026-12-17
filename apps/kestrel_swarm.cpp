// kestrel_swarm: fly a multi-vehicle search and write swarm.json.
//
//   kestrel_swarm scenarios/swarm_search.cfg --seed 3 --out runs/swarm/3

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/swarm.hpp"

namespace fs = std::filesystem;
using namespace kestrel;

int main(int argc, char** argv) {
  bool validating = true;
  try {
    std::string scenario_path;
    fs::path out_dir = ".";
    std::uint64_t seed = 1;
    std::vector<std::string> overrides;
    for (int i = 1; i < argc; ++i) {
      const std::string arg = argv[i];
      const bool has_value = i + 1 < argc;
      if (arg == "--seed" && has_value) {
        seed = std::stoull(argv[++i]);
      } else if (arg == "--out" && has_value) {
        out_dir = argv[++i];
      } else if (arg == "--set" && has_value) {
        overrides.emplace_back(argv[++i]);
      } else if (!arg.empty() && arg[0] != '-' && scenario_path.empty()) {
        scenario_path = arg;
      } else {
        throw std::runtime_error("usage: kestrel_swarm <scenario.cfg> [--seed N] [--out DIR] [--set key=value]...");
      }
    }
    if (scenario_path.empty()) throw std::runtime_error("missing scenario file");
    Config config = Config::load(scenario_path);
    for (const auto& o : overrides) config.set(o);
    const Scenario scenario = Scenario::fromConfig(config);
    if (scenario.agents < 2) throw std::runtime_error("swarm scenarios need agents >= 2");

    validating = false;
    fs::create_directories(out_dir);
    std::ofstream out(out_dir / "swarm.json");
    if (!out) throw std::runtime_error("cannot write " + (out_dir / "swarm.json").string());
    const SwarmResult r = runSwarm(scenario, seed, &out);
    std::cout << scenario.name << " seed=" << seed << " lanes=" << r.lanes_done << "/" << r.lanes
              << " duplicates=" << r.duplicate_lanes << " t=" << r.end_time << "s\n";
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "kestrel_swarm: " << e.what() << "\n";
    return validating ? 2 : 1;
  }
}
