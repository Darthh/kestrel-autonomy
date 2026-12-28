#pragma once

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "kestrel/batch.hpp"
#include "kestrel/config.hpp"

namespace kestrel {

struct ScenarioArgs {
  std::string path;
  std::filesystem::path out_dir = ".";
  std::uint64_t seed = 1;
  Config config;
  bool check = false;
};

// can_check: whether the program takes --check.
inline ScenarioArgs scenarioArgs(int argc, char** argv, bool can_check = false) {
  ScenarioArgs args;
  std::vector<std::string> overrides;
  bool seed_given = false;
  for (int i = 1; i < argc; ++i) {
    const std::string arg = argv[i];
    const bool has_value = i + 1 < argc;
    if (arg == "--seed" && has_value && !seed_given) {
      args.seed = parseSeed(argv[++i]);
      seed_given = true;
    } else if (arg == "--out" && has_value) {
      args.out_dir = argv[++i];
    } else if (arg == "--set" && has_value) {
      overrides.emplace_back(argv[++i]);
    } else if (arg == "--check" && can_check) {
      args.check = true;
    } else if (!arg.empty() && arg[0] != '-' && args.path.empty()) {
      args.path = arg;
    } else {
      throw std::runtime_error(std::string("usage: ") + argv[0] + " <scenario.cfg> [--seed N] [--out DIR]" + (can_check ? " [--check]" : "") + " [--set key=value]...");
    }
  }
  if (args.path.empty()) throw std::runtime_error("missing scenario file");
  args.config = Config::load(args.path);
  for (const auto& o : overrides) args.config.set(o);
  return args;
}

// Only invalidate files of a previous run. Never remove an output directory or a device.
inline void discardOutput(const std::filesystem::path& path, const std::string& first_key = {}) {
  if (!std::filesystem::is_regular_file(path)) return;
  if (!first_key.empty()) {
    std::string key;
    std::ifstream(path) >> key;
    if (key != first_key) return;
  }
  std::filesystem::remove(path);
}

inline void closeOutput(std::ofstream& out, const std::filesystem::path& path) {
  out.close();
  if (!out) throw std::runtime_error("cannot finish writing " + path.string());
}

}  // namespace kestrel
