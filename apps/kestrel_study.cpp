// kestrel_study: fly a scenario many times in one process and report on the lot.
//
//   falsify     where does it break? Steers samples of an envelope toward flights that break the
//               scenario's expect_ lines, and writes each failure out as a scenario that reproduces it
//   sobol       which uncertain input drives a metric? Sobol indices with 95 % intervals
//   failure     how likely is a broken expect_ line? Importance sampling, for rare ones
//   experiment  every combination of factor levels on several seeds, as a table (study.hpp)
//   fly         a list of flights from standard input, for programs that choose their own: one a
//               line, tab-separated: scenario, seed, a point of the unit cube (numbers, or nothing),
//               then key=template overrides, whose placeholders that point fills. Prints a JSON array
//
//   kestrel_study falsify gps_denied_survey --vary "wind_speed={0:10}" --vary "gps_outages={20:120}-{+120:300}"
//   kestrel_study sobol gps_denied_survey -n 64 --vary "wind_speed={0:12}" --metric landing_error
//   kestrel_study failure gps_denied_survey --runs 100 --vary "wind_speed={0:15}" --vary "vo_bias_sigma={0.02:0.4}"
//   kestrel_study experiment experiments/armor_column_radio.exp --out results/radio
//
// Each {lo:hi} placeholder is one input, uniform over its range; {+lo:hi} adds to the one before
// it. Flights are scored in memory (scoring.hpp), so nothing is written per flight.
// Exit status: 0 done, 1 falsify found a failure, 2 bad input.

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#include "kestrel/batch.hpp"
#include "kestrel/json.hpp"
#include "kestrel/study.hpp"
#include "scenario_cli.hpp"

namespace fs = std::filesystem;
using namespace kestrel;

namespace {

constexpr const char* kUsage =
    "usage: kestrel_study falsify <scenario> --vary KEY=TEMPLATE... [--seeds 1-3] [--iterations 6] [--population 16] [--keep 3] [--out DIR] [--log FILE]\n"
    "       kestrel_study sobol <scenario> --vary KEY=TEMPLATE... [--metric NAME]... [-n 64]\n"
    "       kestrel_study failure <scenario> --vary KEY=TEMPLATE... [--runs 100] [--levels 8] [--mc-runs N]\n"
    "       kestrel_study experiment <file.exp> [--out DIR]\n"
    "       kestrel_study fly < flights\n"
    "all take [--threads K] [--scenarios DIR]; all but experiment take [--rng-seed N] [--set key=value]...\n"
    "<scenario> is a .cfg file, or a name in the scenarios folder\n";

struct Args {
  std::string study, subject;
  std::vector<Knob> knobs;
  std::vector<std::string> metrics, overrides;
  std::vector<std::uint64_t> seeds{1};
  int iterations = 6, population = 16, keep = 3, n = 64, runs = 100, levels = 8, mc_runs = 0;
  std::uint64_t rng_seed = 0;
  unsigned threads = std::max(1u, std::thread::hardware_concurrency());
  fs::path out, log, scenarios = "scenarios";
};

int positive(const std::string& option, const std::string& text) {
  int value = 0;
  const auto end = text.data() + text.size();
  const auto result = std::from_chars(text.data(), end, value);
  if (result.ec != std::errc{} || result.ptr != end || value < 1) throw std::runtime_error(option + " needs a positive integer");
  return value;
}

Args parse(int argc, char** argv) {
  Args a;
  for (int i = 1; i < argc; ++i) {
    const std::string arg = argv[i];
    if (arg.empty() || arg[0] != '-') {
      if (!a.subject.empty()) throw std::runtime_error("unexpected argument '" + arg + "'\n" + kUsage);
      (a.study.empty() ? a.study : a.subject) = arg;
      continue;
    }
    if (i + 1 >= argc) throw std::runtime_error("unexpected argument '" + arg + "'\n" + kUsage);
    const std::string value = argv[++i];
    if (arg == "--vary") a.knobs.push_back(Knob::parse(value));
    else if (arg == "--metric") a.metrics.push_back(value);
    else if (arg == "--set") a.overrides.push_back(value);
    else if (arg == "--seeds") a.seeds = parseSeeds(value);
    else if (arg == "--iterations") a.iterations = positive(arg, value);
    else if (arg == "--population") a.population = positive(arg, value);
    else if (arg == "--keep") a.keep = positive(arg, value);
    else if (arg == "-n") a.n = positive(arg, value);
    else if (arg == "--runs") a.runs = positive(arg, value);
    else if (arg == "--levels") a.levels = positive(arg, value);
    else if (arg == "--mc-runs") a.mc_runs = positive(arg, value);
    else if (arg == "--threads") a.threads = static_cast<unsigned>(positive(arg, value));
    else if (arg == "--rng-seed") a.rng_seed = parseSeed(value);
    else if (arg == "--out") a.out = value;
    else if (arg == "--log") a.log = value;
    else if (arg == "--scenarios") a.scenarios = value;
    else throw std::runtime_error("unexpected argument '" + arg + "'\n" + kUsage);
  }
  if (a.subject.empty() != (a.study == "fly")) throw std::runtime_error(kUsage);
  return a;
}

std::string readText(const fs::path& path) {
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot open " + path.string());
  std::ostringstream text;
  text << in.rdbuf();
  return text.str();
}

void writeText(const fs::path& path, const std::string& text) {
  std::ofstream out(path);
  out << text;
  closeOutput(out, path);
}

// A name in the scenarios folder, or any .cfg file.
fs::path scenarioPath(const Args& a, const std::string& name) {
  return fs::path(name).extension() == ".cfg" ? fs::path(name) : a.scenarios / (name + ".cfg");
}

Config scenarioConfig(const Args& a) {
  Config config = Config::load(scenarioPath(a, a.subject).string());
  for (const std::string& o : a.overrides) config.set(o);
  return config;
}

void needChecks(const Args& a, const Config& config) {
  const Scenario scenario = Scenario::fromConfig(config);
  if (checkFlight(config, {}, scenario.agents > 1).empty()) throw std::runtime_error(a.subject + " has no expect_ lines to break");
}

std::string jsonList(const std::vector<std::string>& items) {
  std::string out;
  for (const std::string& s : items) out += (out.empty() ? "" : ", ") + jsonString(s);
  return "[" + out + "]";
}

std::string jsonNumber(double x) {
  char buffer[32];
  std::snprintf(buffer, sizeof buffer, "%.17g", x);
  return std::isfinite(x) ? buffer : "null";
}

// Every flight of a search, worst first, as a JSON array. A null robustness: refused, or the simulator failed.
std::string searchLog(const std::vector<Candidate>& tried) {
  std::string out;
  for (const Candidate& c : tried) {
    std::string unit;
    for (const double u : c.unit) unit += (unit.empty() ? "" : ", ") + jsonNumber(u);
    out += (out.empty() ? "[" : ",\n ") + std::string("{\"unit\": [") + unit + "], \"overrides\": " + jsonList(c.overrides) + ", \"robustness\": " + jsonNumber(c.robustness) +
           ", \"refused\": " + (std::isinf(c.robustness) && c.robustness > 0.0 ? "true" : "false") + ", \"seed\": " + std::to_string(c.seed) + ", \"failed\": " + jsonList(c.failed) + "}";
  }
  return out + "]\n";
}

int falsify(const Args& a) {
  const Config config = scenarioConfig(a);
  needChecks(a, config);
  const std::vector<Candidate> tried = searchFailures(config, a.knobs, a.seeds, a.iterations, a.population, a.rng_seed, a.threads);
  if (!a.log.empty()) writeText(a.log, searchLog(tried));
  std::printf("%zu flights; least robust first:\n", tried.size() * a.seeds.size());
  for (std::size_t i = 0; i < std::min<std::size_t>(5, tried.size()); ++i) {
    std::printf("  %+.3f seed %s ", tried[i].robustness, std::to_string(tried[i].seed).c_str());
    for (const std::string& o : tried[i].overrides) std::printf(" %s", o.c_str());
    std::printf("\n");
  }
  if (std::isinf(tried.front().robustness) && tried.front().robustness > 0.0)
    throw std::runtime_error("the simulator refused every candidate: " + tried.front().failed.front());
  const std::vector<Candidate> failures = distinctFailures(tried, static_cast<std::size_t>(a.keep));
  if (failures.empty()) {
    std::printf("no failure found inside the envelope\n");
    return 0;
  }
  const fs::path base = scenarioPath(a, a.subject), out = a.out.empty() ? fs::path("runs") / "falsified" : a.out;
  std::string text = readText(base);
  for (const std::string& o : a.overrides) text += "\n" + o;
  fs::create_directories(out);
  for (std::size_t i = 0; i < failures.size(); ++i) {
    const std::string name = base.stem().string() + "_falsified_" + std::to_string(i + 1);
    writeText(out / (name + ".cfg"), failureScenario(text, failures[i], name));
    std::printf("wrote %s", (out / (name + ".cfg")).string().c_str());
    for (const std::string& f : failures[i].failed) std::printf("%s%s", &f == &failures[i].failed.front() ? " - " : "; ", f.c_str());
    std::printf("\n");
  }
  return 1;
}

// Flies the scenario once per point. The point's last coordinate picks the seed: the run's
// noise, as one more uniform input. The others fill the knobs.
std::vector<Flight> flyPoints(const Args& a, const Config& config, const std::vector<Point>& points) {
  std::vector<Flight> flights(points.size());
  parallelFor(points.size(), a.threads, [&](std::size_t i) {
    const std::uint64_t seed = 1 + static_cast<std::uint64_t>(points[i].back() * 999999.0);
    flights[i] = flyAndScore(config, overridesAt(a.knobs, points[i]), seed);
    flights[i].events.clear();  // nothing here reads them
    if (flights[i].refused) throw std::runtime_error("the --vary ranges produce an invalid scenario: " + flights[i].error);
  });
  return flights;
}

double output(const Flight& f, const std::string& name) {
  if (name == "robustness") return f.robustness;
  if (!f.error.empty()) return std::numeric_limits<double>::quiet_NaN();
  return measureOf(f.metrics, name);
}

int sobol(const Args& a) {
  const Config config = scenarioConfig(a);
  std::vector<std::string> names = factorNames(a.knobs);
  names.emplace_back("seed (noise)");
  const std::vector<std::string> outputs = a.metrics.empty() ? std::vector<std::string>{"landing_error"} : a.metrics;
  Rng rng(a.rng_seed);
  const std::vector<Flight> flights = flyPoints(a, config, saltelliPoints(names.size(), static_cast<std::size_t>(a.n), rng));
  std::printf("%s: %zu runs, n = %d\n", a.subject.c_str(), flights.size(), a.n);
  for (const std::string& name : outputs) {
    std::vector<double> y(flights.size());
    std::transform(flights.begin(), flights.end(), y.begin(), [&](const Flight& f) { return output(f, name); });
    const Sobol s = sobolIndices(y, names.size(), 500, rng);
    double sum = 0.0, squares = 0.0, count = 0.0;
    for (const double v : y) {
      if (!std::isfinite(v)) continue;
      sum += v;
      squares += v * v;
      count += 1.0;
    }
    const double mean = sum / count;
    std::printf("\n%s: mean %.3g, sd %.3g, %zu/%d complete rows\n", name.c_str(), mean, std::sqrt(std::max(squares / count - mean * mean, 0.0)), s.rows, a.n);
    std::printf("  %-24s %6s %15s %6s %15s\n", "input", "S1", "95% CI", "ST", "95% CI");
    for (std::size_t d = 0; d < names.size(); ++d) {
      std::printf("  %-24s %6.2f [%5.2f, %5.2f] %6.2f [%5.2f, %5.2f]\n", names[d].c_str(), s.s1[d], s.s1_ci[d].first, s.s1_ci[d].second,
                  s.st[d], s.st_ci[d].first, s.st_ci[d].second);
    }
  }
  return 0;
}

int failure(const Args& a) {
  const Config config = scenarioConfig(a);
  needChecks(a, config);
  const std::vector<std::string> names = factorNames(a.knobs);
  // The seed is not importance-sampled: it is hash-like, so every run draws it from its own
  // (uniform) distribution under both the nominal and the proposal, and it cancels in the weights.
  Rng rng(a.rng_seed), seeds(a.rng_seed + 2), plain(a.rng_seed + 1);
  const Model score = [&](const std::vector<Point>& units) {
    std::vector<Point> points = units;
    for (Point& p : points) p.push_back(seeds.uniform());
    std::vector<double> y;
    for (const Flight& f : flyPoints(a, config, points)) y.push_back(f.robustness);
    return y;
  };
  const FailureOdds f = failureProbability(score, names.size(), a.runs, a.levels, rng);
  std::printf("%s: P(an expect_* limit breaks) = %.3g, 95%% CI [%.3g, %.3g]\n", a.subject.c_str(), f.p, f.low, f.high);
  std::printf("  %d runs (%zu cross-entropy levels + %d final), %d failures in the final stage, effective sample size %.0f\n", f.runs,
              f.levels.size(), a.runs, f.failures, f.ess);
  std::printf("  level thresholds (robustness):");
  for (const double g : f.levels) std::printf(" %.3f", g);
  std::printf("\n  plain Monte Carlo would need about %.0f runs for the same standard error\n", f.mc_equivalent);
  if (!f.reached) {
    std::printf("  WARNING: the proposal never reached the failure region. The estimate is still unbiased, but its interval comes from few"
                " failures: compare it with plain Monte Carlo (--mc-runs).\n");
  }
  std::printf("  failures concentrate at (unit range):");
  for (std::size_t d = 0; d < names.size(); ++d) std::printf("%s %s %.2f", d > 0 ? "," : "", names[d].c_str(), f.centre[d]);
  std::printf("\n");
  if (a.mc_runs > 0) {
    const Odds mc = monteCarlo(score, names.size(), a.mc_runs, plain);
    std::printf("  plain Monte Carlo, %d runs: %.3g, 95%% CI [%.3g, %.3g]\n", a.mc_runs, mc.p, mc.low, mc.high);
  }
  return 0;
}

int experiment(const Args& a) {
  const Experiment e = Experiment::parse(readText(a.subject));
  // A .cfg path is taken from beside the experiment file.
  const fs::path path = fs::path(e.scenario).extension() == ".cfg" ? fs::path(a.subject).parent_path() / e.scenario : scenarioPath(a, e.scenario);
  const std::vector<ExperimentRow> rows = runExperiment(e, Config::load(path.string()), a.threads);
  const fs::path out = a.out.empty() ? fs::path("experiment-results") : a.out;
  const std::string table = experimentTable(e, path.stem().string(), rows);
  fs::create_directories(out);
  writeText(out / "experiment.csv", experimentCsv(e, rows));
  writeText(out / "experiment.md", table);
  std::cout << table;
  return 0;
}

int fly(const Args& a) {
  struct Job {
    std::string scenario;
    std::uint64_t seed = 0;
    std::vector<std::string> overrides;
    Flight flight;
  };
  std::vector<Job> jobs;
  for (std::string line; std::getline(std::cin, line);) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    std::vector<std::string> fields;
    std::istringstream in(line);
    for (std::string field; std::getline(in, field, '\t');) fields.push_back(field);
    if (fields.size() < 2) throw std::runtime_error("fly: expected scenario, seed, point and overrides between tabs, got '" + line + "'");
    Job job;
    job.scenario = fs::u8path(fields[0]).string();  // standard input is UTF-8, Windows file names are not
    job.seed = parseSeed(fields[1]);
    std::istringstream numbers(fields.size() > 2 ? fields[2] : "");
    for (std::size_t i = 3; i < fields.size(); ++i) {
      if (fields[i].find('{') == std::string::npos) {
        job.overrides.push_back(fields[i]);
        continue;
      }
      const Knob knob = Knob::parse(fields[i]);
      Point unit(knob.ranges.size());
      for (double& u : unit) {
        if (!(numbers >> u)) throw std::runtime_error("fly: the point has fewer numbers than the templates have placeholders");
      }
      job.overrides.push_back(overridesAt({knob}, unit).front());
    }
    jobs.push_back(std::move(job));
  }
  parallelFor(jobs.size(), a.threads, [&](std::size_t i) {
    jobs[i].flight = flyAndScore(Config::load(scenarioPath(a, jobs[i].scenario).string()), jobs[i].overrides, jobs[i].seed);
  });
  std::cout << "[";
  for (const Job& job : jobs) {
    const Flight& f = job.flight;
    std::cout << (&job == &jobs.front() ? "" : ",\n") << "{\"overrides\": " << jsonList(job.overrides) << ", \"refused\": " << (f.refused ? "true" : "false")
              << ", \"error\": " << jsonString(f.error) << ", \"events\": [";
    for (const Event& e : f.events) {
      std::cout << (&e == &f.events.front() ? "" : ", ") << "{\"t\": " << jsonNumber(e.t) << ", \"kind\": " << jsonString(e.kind) << ", \"detail\": " << jsonString(e.detail) << "}";
    }
    std::cout << "], \"score\": ";
    writeScore(std::cout, f.metrics, f.checks);
    std::cout << "}";
  }
  std::cout << "]\n";
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  try {
    if (argc < 2 || std::string(argv[1]) == "-h" || std::string(argv[1]) == "--help") {
      std::cout << kUsage;
      return argc < 2 ? 2 : 0;
    }
    const Args a = parse(argc, argv);
    if (a.study == "experiment") return experiment(a);
    if (a.study == "fly") return fly(a);
    if (a.study != "falsify" && a.study != "sobol" && a.study != "failure") throw std::runtime_error("no study '" + a.study + "'\n" + kUsage);
    if (a.knobs.empty()) throw std::runtime_error("say what may vary: --vary \"wind_speed={0:10}\"");
    return a.study == "falsify" ? falsify(a) : a.study == "sobol" ? sobol(a) : failure(a);
  } catch (const std::exception& e) {
    std::cerr << "kestrel_study: " << e.what() << "\n";
    return 2;
  }
}
