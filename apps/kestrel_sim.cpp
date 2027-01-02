// kestrel_sim: run one scenario and write telemetry.csv, events.csv and summary.json.
//
//   kestrel_sim scenarios/link_loss.cfg --seed 7 --out runs/link_loss/7 --set link_timeout=5
//
// Monte Carlo batch: --seeds runs every listed seed (1-20, or 1,4,9) on a thread pool and
// writes each to <out>/<seed>/. Every seed matches its single-seed run bit for bit.
//
//   kestrel_sim scenarios/link_loss.cfg --seeds 1-20 --threads 8 --out runs/link_loss
//
// --plugin loads a skill from a shared library first (kestrel/autonomy_api.hpp); the scenario then names it
// with `skill`. It runs as part of this program, so load only code you trust.
//
// --log also writes telemetry.klog, a binary log of the run that kestrel_logdiff compares.
//
// --sensors also writes sensors/, every raw IMU sample, camera frame and lidar turn in the layout of the EuRoC
// recordings, for other navigation programs, and the true path beside it as truth.tum (sensor_recorder.hpp).
//
// --lidar-log also writes lidar_scan.csv, every firing of the mapping lidar with the true distance, for scoring. A flight
// with a dense lidar takes hundreds of megabytes. It needs lidar_motion_comp = 1.
//
// --check scores each run against the scenario's expect_ lines, prints every check and writes
// score.json beside the telemetry (with --seeds, also <out>/ensemble.json for the checks on all
// seeds together). Exit status: 0 every check passed, 1 a run failed, 2 bad input, 3 a check failed.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#include "kestrel/batch.hpp"
#include "kestrel/config.hpp"
#include "kestrel/json.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/scoring.hpp"
#include "kestrel/sensor_recorder.hpp"
#include "kestrel/simulation.hpp"
#include "plugin.hpp"
#include "scenario_cli.hpp"

namespace fs = std::filesystem;
using namespace kestrel;

namespace {

constexpr const char* kUsage =
    "usage: kestrel_sim <scenario.cfg> [--seed N | --seeds A-B|A,B,... [--threads K]] [--out DIR] [--log] [--sensors] [--lidar-log] [--check] [--profile FILE] [--plugin FILE] [--set key=value]...\n";

std::string csvField(std::string s) {
  for (char& c : s) {
    if (c == ',' || c == '\n') c = ';';
  }
  return s;
}

std::ofstream openOut(const fs::path& path) {
  std::ofstream out(path);
  if (!out) throw std::runtime_error("cannot write " + path.string());
  return out;
}

// FNV-1a over sorted parsed assignments. Whitespace around values and comments are ignored.
// This distinguishes experiment inputs across platforms and is not an authenticity check.
std::string fingerprint(const Config& config) {
  std::uint64_t hash = 14695981039346656037ULL;
  for (const auto& [key, value] : config.entries()) {
    for (const unsigned char byte : key + "=" + value + "\n") {
      hash ^= byte;
      hash *= 1099511628211ULL;
    }
  }
  std::ostringstream out;
  out << "fnv1a64:" << std::hex << std::setfill('0') << std::setw(16) << hash;
  return out.str();
}

struct Inputs {
  std::string profile, config;
  bool sensors = false;  // write what the sensors measured as well
  bool lidar_log = false;  // and every firing of the lidar
};

// One run, written to out_dir as telemetry.csv, events.csv and summary.json (and telemetry.klog).
RunResult writeRun(const Scenario& scenario, std::uint64_t seed, const fs::path& out_dir, bool write_log,
                   const Inputs& inputs, std::vector<FlightSample>* samples) {
  // Thousands of files that may have taken hours: neither mixed with those of another flight nor deleted unasked.
  if (fs::exists(out_dir / "sensors"))
    throw std::runtime_error((out_dir / "sensors").string() + " holds the recording of another flight: remove it, or choose another --out");
  fs::create_directories(out_dir);
  if (fs::is_regular_file(out_dir / "summary.json")) {
    if (!write_log) discardOutput(out_dir / "telemetry.klog");
    if (!scenario.scene_vision && !scenario.wind.weather.enabled) discardOutput(out_dir / "environment.csv");
    if (!scenario.gnss_scene_visibility) discardOutput(out_dir / "gnss_visibility.csv");
    if (!inputs.lidar_log) discardOutput(out_dir / "lidar_scan.csv");
    if (!inputs.sensors) discardOutput(out_dir / "truth.tum");
    discardOutput(out_dir / "camera.csv");
  }
  if (fs::is_regular_file(out_dir / "summary.json") || fs::is_regular_file(out_dir / "swarm.json"))
    discardOutput(out_dir / "score.json");
  std::ofstream telemetry = openOut(out_dir / "telemetry.csv");
  std::ofstream klog;
  if (write_log) {
    klog.open(out_dir / "telemetry.klog", std::ios::binary);
    if (!klog) throw std::runtime_error("cannot write " + (out_dir / "telemetry.klog").string());
  }
  std::ofstream environment;
  if (scenario.scene_vision || scenario.wind.weather.enabled)
    environment = openOut(out_dir / "environment.csv");
  std::ofstream gnss_log;
  if (scenario.gnss_scene_visibility) gnss_log = openOut(out_dir / "gnss_visibility.csv");
  std::ofstream lidar_log;
  if (inputs.lidar_log) lidar_log = openOut(out_dir / "lidar_scan.csv");
  AgentSim agent(scenario, seed, &telemetry, write_log ? &klog : nullptr);
  agent.setEnvironmentLog(environment.is_open() ? &environment : nullptr);
  agent.setGnssLog(gnss_log.is_open() ? &gnss_log : nullptr);
  agent.setLidarLog(lidar_log.is_open() ? &lidar_log : nullptr);
  agent.recordSamples(samples);
  std::ofstream truth;
  std::optional<SensorRecorder> recorder;
  if (inputs.sensors) {
    truth = openOut(out_dir / "truth.tum");
    recorder.emplace(agent, out_dir / "sensors", truth);
  }
  while (agent.step()) {
  }
  const RunResult result = agent.result();

  closeOutput(telemetry, out_dir / "telemetry.csv");
  if (write_log) closeOutput(klog, out_dir / "telemetry.klog");
  if (environment.is_open()) closeOutput(environment, out_dir / "environment.csv");
  if (gnss_log.is_open()) closeOutput(gnss_log, out_dir / "gnss_visibility.csv");
  if (lidar_log.is_open()) closeOutput(lidar_log, out_dir / "lidar_scan.csv");
  if (recorder) {
    recorder->close();
    closeOutput(truth, out_dir / "truth.tum");
  }
  std::ofstream events = openOut(out_dir / "events.csv");
  events << "t,kind,detail\n";
  for (const auto& e : result.events) events << e.t << ',' << e.kind << ',' << csvField(e.detail) << '\n';

  closeOutput(events, out_dir / "events.csv");
  if (!result.camera.empty()) {
    std::ofstream camera = openOut(out_dir / "camera.csv");
    camera << "t,tracks,used,vx,vy,vz,sx,sy,sz,tvx,tvy,tvz,water,turn,map_tried,map_en,map_ee,moving_used,flow_rejected\n";
    for (const CameraLook& look : result.camera) {
      const Vec3 none = Vec3::Constant(std::numeric_limits<double>::quiet_NaN());
      const Vec3 v = look.v.value_or(none), sigma = look.v ? look.sigma : none;
      const Vec2 map = look.map_error.value_or(none.head<2>());
      camera << look.t << ',' << look.tracks << ',' << look.used;
      for (const Vec3& row : {v, sigma, look.true_v}) camera << ',' << row.x() << ',' << row.y() << ',' << row.z();
      camera << ',' << look.water << ',' << look.turn << ',' << look.map_tried << ',' << map.x() << ',' << map.y() << ',' << look.moving_used << ',' << look.moving_rejected << '\n';
    }
    closeOutput(camera, out_dir / "camera.csv");
  }
  std::ofstream summary = openOut(out_dir / "summary.json");
  summary << "{\n  \"scenario\": " << jsonString(scenario.name) << ",\n  \"filter\": " << jsonString(result.filter)
          << ",\n  \"terrain_amplitude\": " << scenario.terrain_amplitude << ",\n  \"seed\": " << seed
          << ",\n  \"scored\": " << (samples ? "true" : "false")
          << ",\n  \"outcome\": " << jsonString(result.outcome) << ",\n  \"end_time\": " << result.end_time
          << ",\n  \"fence_radius\": " << scenario.fence_radius << ",\n  \"altitude\": " << scenario.altitude
          << ",\n  \"airframe\": " << jsonString(scenario.airframe) << ",\n  \"safety_overrides\": " << result.safety_overrides
          << ",\n  \"no_fly_zones\": [";
  for (std::size_t i = 0; i < scenario.no_fly_zones.size(); ++i) {
    const Zone& z = scenario.no_fly_zones[i];
    summary << (i ? ", " : "") << "[" << z.center.x() << ", " << z.center.y() << ", " << z.radius << ", " << z.active_from << ", ";
    if (std::isfinite(z.active_until)) summary << z.active_until;
    else summary << "null";
    summary << "]";
  }
  summary << "],\n  \"sar_targets\": [";
  for (std::size_t i = 0; i < result.sar_targets.size(); ++i) {
    summary << (i ? ", " : "") << "[" << result.sar_targets[i].x() << ", " << result.sar_targets[i].y() << "]";
  }
  summary << "],\n  \"sar_tracks\": [";
  for (std::size_t i = 0; i < result.sar_tracks.size(); ++i) {
    const Track& tr = result.sar_tracks[i];
    summary << (i ? ", " : "") << "[" << tr.x.x() << ", " << tr.x.y() << ", " << std::sqrt(tr.P.trace()) << ", "
            << tr.confirmed_at << "]";
  }
  summary << "],\n  \"waypoints\": [";
  for (std::size_t i = 0; i < result.waypoints.size(); ++i) {
    summary << (i ? ", " : "") << "[" << result.waypoints[i].x() << ", " << result.waypoints[i].y() << "]";
  }
  summary << "],\n  \"landing_error\": ";
  if (result.landing_error) summary << *result.landing_error;
  else summary << "null";
  if (result.came_down) {
    summary << ",\n  \"came_down\": {\"on\": " << jsonString(result.came_down->on) << ", \"room\": ";
    if (result.came_down->room) summary << *result.came_down->room;
    else summary << "null";
    summary << ", \"slope_deg\": " << result.came_down->slope_deg << "}";
  }
  if (result.ship) {
    const Touchdown& td = result.touchdown;
    summary << ",\n  \"ship\": {\"touched_down\": " << (td.t >= 0.0 ? "true" : "false") << ", \"on_deck\": "
            << (td.on_deck ? "true" : "false") << ", \"deck_offset\": " << td.deck_offset << ", \"rel_speed\": "
            << td.rel_speed << ", \"tilt_deg\": " << td.tilt * 180.0 / 3.14159265358979323846
            << ", \"wave_offs\": " << result.wave_offs
            << ", \"deck_relative_error\": " << result.deck_relative_error
            << ", \"broadcast_drops\": " << result.deck_broadcast_drops
            << ", \"glare_misses\": " << result.deck_glare_misses
            << ", \"fixes_refused\": " << result.deck_fixes_refused
            << ", \"battery_on_return\": " << result.battery_on_return << "}";
  }
  if (result.load.mass > 0.0) {
    const SlungLoad& l = result.load;
    summary << ",\n  \"payload\": {\"released\": " << (result.release_swing >= 0.0 ? "true" : "false") << ", \"landed\": "
            << (l.landed ? "true" : "false") << ", \"landed_at\": [" << l.landed_at.x() << ", " << l.landed_at.y()
            << "], \"max_swing_deg\": " << result.max_swing * 180.0 / 3.14159265358979323846
            << ", \"release_swing_deg\": " << result.release_swing * 180.0 / 3.14159265358979323846 << "}";
  }
  if (!scenario.uwb_anchors.empty()) {
    const auto& u = result.uwb;
    summary << ",\n  \"uwb\": {\"attempted\": " << u.attempted << ", \"dropped\": " << u.dropped
            << ", \"blocked\": " << u.blocked << ", \"fused\": " << u.fused << "}";
  }
  if (result.jammer) {
    const FoundJammer& j = *result.jammer;
    summary << ",\n  \"jammer\": {\"at\": [" << j.at.x() << ", " << j.at.y() << "], \"sigma\": " << j.sigma << ", \"radius\": " << j.radius << "}";
  }
  if (scenario.timing_model) {
    const PacketCounts& p = result.vo_packets;
    summary << ",\n  \"vo_packets\": {\"delivered\": " << p.delivered << ", \"dropped\": " << p.dropped
            << ", \"duplicated\": " << p.duplicated << ", \"late\": " << p.late << ", \"expired\": " << p.expired << "}";
  }
  summary << ",\n  \"profile\": {\"id\": " << jsonString(scenario.profile_id)
          << ", \"status\": " << jsonString(scenario.profile_status) << ", \"source\": " << jsonString(scenario.profile_source)
          << ", \"schema\": 1, \"fingerprint\": " << (inputs.profile.empty() ? "null" : jsonString(inputs.profile))
          << "},\n  \"config_fingerprint\": " << jsonString(inputs.config) << ",\n  \"launch_density\": " << atmosphere(scenario.wind.weather, 0).density;
  summary << "\n}\n";
  closeOutput(summary, out_dir / "summary.json");
  return result;
}

struct Flown {
  std::string text;  // what to print about it
  std::vector<double> nees;
  bool passed = true;
};

Flown fly(const Scenario& scenario, const Config& config, std::uint64_t seed, const fs::path& out_dir, bool write_log,
          bool check, const Inputs& inputs) {
  std::vector<FlightSample> samples;
  const RunResult result = writeRun(scenario, seed, out_dir, write_log, inputs, check ? &samples : nullptr);
  Flown flown;
  std::ostringstream out;
  out << scenario.name << " seed=" << seed << " filter=" << result.filter << " outcome=" << result.outcome << " t=" << result.end_time
      << "s\n";
  if (check) {
    const Metrics metrics = runMetrics(scenario, result, samples);
    const std::vector<Check> checks = checkFlight(config, metrics, false);
    std::ofstream score = openOut(out_dir / "score.json");
    writeScore(score, metrics, checks, inputs.config + "/" + std::to_string(seed));
    closeOutput(score, out_dir / "score.json");
    for (const Check& c : checks) out << "  " << toString(c) << "\n";
    flown.nees = positionNees(samples);
    flown.passed = robustness(checks) >= 0.0;
  }
  flown.text = out.str();
  return flown;
}

}  // namespace

int main(int argc, char** argv) {
  bool validating = true;
  try {
    std::string scenario_path, profile;
    fs::path out_dir = ".";
    std::uint64_t seed = 0;
    bool seed_given = false;
    std::vector<std::string> overrides;
    std::vector<std::uint64_t> seeds;
    bool write_log = false, sensors = false, lidar_log = false, check = false;
    unsigned threads = std::max(1u, std::thread::hardware_concurrency());
    for (int i = 1; i < argc; ++i) {
      const std::string arg = argv[i];
      const bool has_value = i + 1 < argc;
      if (arg == "-h" || arg == "--help") {
        std::cout << kUsage;
        return 0;
      } else if (arg == "--seed" && has_value) {
        if (seed_given || !seeds.empty()) throw std::runtime_error("choose --seed or --seeds once");
        seed = parseSeed(argv[++i]);
        seed_given = true;
      } else if (arg == "--seeds" && has_value) {
        if (seed_given || !seeds.empty()) throw std::runtime_error("choose --seed or --seeds once");
        seeds = parseSeeds(argv[++i]);
      } else if (arg == "--threads" && has_value) {
        const std::string value = argv[++i];
        const auto end = value.data() + value.size();
        const auto result = std::from_chars(value.data(), end, threads);
        if (result.ec != std::errc{} || result.ptr != end || threads == 0)
          throw std::runtime_error("--threads needs a positive integer");
      } else if (arg == "--log") {
        write_log = true;
      } else if (arg == "--sensors") {
        sensors = true;
      } else if (arg == "--lidar-log") {
        lidar_log = true;
      } else if (arg == "--check") {
        check = true;
      } else if (arg == "--out" && has_value) {
        out_dir = argv[++i];
      } else if (arg == "--profile" && has_value) {
        profile = argv[++i];
      } else if (arg == "--plugin" && has_value) {
        loadPlugin(argv[++i]);
      } else if (arg == "--set" && has_value) {
        overrides.emplace_back(argv[++i]);
      } else if (!arg.empty() && arg[0] != '-' && scenario_path.empty()) {
        scenario_path = arg;
      } else {
        throw std::runtime_error("unexpected argument '" + arg + "'\n" + kUsage);
      }
    }
    if (scenario_path.empty()) throw std::runtime_error(std::string("missing scenario file\n") + kUsage);

    Config config = Config::load(scenario_path);
    Inputs inputs;
    if (!profile.empty()) {
      const Config model = Config::load(profile);
      inputs.profile = fingerprint(model);
      for (const auto& [key, value] : model.entries()) config.set(key + "=" + value);
    }
    for (const auto& o : overrides) config.set(o);
    if (!seed_given) {
      const double s = config.number("seed", 1.0);
      if (!(s >= 0.0 && s < 9.0e15 && std::trunc(s) == s)) throw std::runtime_error("seed must be a non-negative integer");
      seed = static_cast<std::uint64_t>(s);
    }
    inputs.config = fingerprint(config);
    inputs.sensors = sensors;
    inputs.lidar_log = lidar_log;
    const Scenario scenario = Scenario::fromConfig(config);
    if (lidar_log && !scenario.lidar_motion_comp) throw std::runtime_error("--lidar-log needs lidar_motion_comp = 1");
    if (scenario.agents > 1) throw std::runtime_error("this scenario has several agents: run it with kestrel_swarm");

    const std::vector<Check> on_all_seeds = checkEnsemble(config, {});
    if (check && checkFlight(config, {}, false).empty() && on_all_seeds.empty())
      throw std::runtime_error("--check: " + scenario_path + " has no expect_ lines");

    validating = false;
    if (seeds.empty()) {
      const Flown flown = fly(scenario, config, seed, out_dir, write_log, check, inputs);
      std::cout << flown.text;
      if (check && !on_all_seeds.empty()) std::cout << "  not checked: " << on_all_seeds.front().label << " (needs --seeds)\n";
      return flown.passed ? 0 : 3;
    } else {
      std::vector<Flown> flown(seeds.size());
      fs::create_directories(out_dir);  // once, so the threads only create their own folders
      discardOutput(out_dir / "ensemble.json", "{\"bounds\":");
      parallelFor(seeds.size(), threads, [&](std::size_t i) {
        flown[i] = fly(scenario, config, seeds[i], out_dir / std::to_string(seeds[i]), write_log, check, inputs);
      });
      for (const Flown& f : flown) std::cout << f.text;
      if (!check) return 0;
      const auto passed = static_cast<std::size_t>(std::count_if(flown.begin(), flown.end(), [](const Flown& f) { return f.passed; }));
      std::vector<std::vector<double>> nees;
      nees.reserve(flown.size());
      for (Flown& f : flown) nees.push_back(std::move(f.nees));
      const EnsembleNees ensemble = ensembleNees(nees);
      const std::vector<Check> checks = checkEnsemble(config, ensemble);
      std::ofstream out = openOut(out_dir / "ensemble.json");
      writeEnsemble(out, ensemble, checks);
      closeOutput(out, out_dir / "ensemble.json");
      std::cout << passed << " of " << seeds.size() << " seeds passed every check\n";
      for (const Check& c : checks) std::cout << "  " << toString(c) << "\n";
      return passed == seeds.size() && robustness(checks) >= 0.0 ? 0 : 3;
    }
  } catch (const std::exception& e) {
    std::cerr << "kestrel_sim: " << e.what() << "\n";
    return validating ? 2 : 1;  // distinguish bad input from a simulator failure
  }
}
