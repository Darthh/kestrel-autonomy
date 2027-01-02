#include "kestrel/study.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <iterator>
#include <limits>
#include <numeric>
#include <regex>
#include <sstream>
#include <stdexcept>
#include <tuple>

#include "kestrel/batch.hpp"

namespace kestrel {
namespace {

constexpr double kInf = std::numeric_limits<double>::infinity();
constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();
constexpr double kZ95 = 1.96;

std::string print(const char* format, double x) {
  char buffer[64];
  std::snprintf(buffer, sizeof buffer, format, x);
  return buffer;
}

double mean(const std::vector<double>& x) { return std::accumulate(x.begin(), x.end(), 0.0) / static_cast<double>(x.size()); }

// Population variance times n / (n - ddof).
double variance(const std::vector<double>& x, double ddof = 0.0) {
  const double m = mean(x);
  return std::accumulate(x.begin(), x.end(), 0.0, [m](double sum, double v) { return sum + sq(v - m); }) / (static_cast<double>(x.size()) - ddof);
}

std::size_t pick(Rng& rng, std::size_t n) { return std::min(n - 1, static_cast<std::size_t>(rng.uniform() * static_cast<double>(n))); }

std::string trim(const std::string& s) {
  const auto begin = s.find_first_not_of(" \t\r"), end = s.find_last_not_of(" \t\r");
  return begin == std::string::npos ? "" : s.substr(begin, end - begin + 1);
}

std::vector<std::string> split(const std::string& s, char at) {
  std::vector<std::string> out{""};
  for (const char c : s) {
    if (c == at) out.emplace_back();
    else out.back() += c;
  }
  std::transform(out.begin(), out.end(), out.begin(), trim);
  return out;
}

std::string joined(const std::vector<std::string>& items, const char* gap) {
  std::string out;
  for (const std::string& s : items) out += (&s == &items.front() ? "" : gap) + s;
  return out;
}

// Standard normal -> uniform: the inputs are uniform, the sampler works in normal space.
double toUnit(double z) { return 0.5 * (1.0 + std::erf(z / std::sqrt(2.0))); }

}  // namespace

Flight flyAndScore(Config config, const std::vector<std::string>& overrides, std::uint64_t seed) {
  Flight f;
  try {
    for (const std::string& o : overrides) config.set(o);
    const Scenario scenario = Scenario::fromConfig(config);
    const bool swarm = scenario.agents > 1;
    checkFlight(config, {}, swarm);  // refuses bad expectations
    try {
      if (swarm) {
        f.metrics = swarmMetrics(scenario, runSwarm(scenario, seed));
      } else {
        std::vector<FlightSample> samples;
        RunResult result = runScenario(scenario, seed, nullptr, nullptr, nullptr, &samples);
        f.metrics = runMetrics(scenario, result, samples);
        f.events = std::move(result.events);
      }
      f.checks = checkFlight(config, f.metrics, swarm);
      f.robustness = robustness(f.checks);
    } catch (const std::exception& e) {
      f.error = std::string("the simulator failed: ") + e.what();
      f.robustness = -kInf;
    }
  } catch (const std::exception& e) {
    f.refused = true;
    f.error = std::string("invalid: ") + e.what();
    f.robustness = kInf;
  }
  return f;
}

double measureOf(const Metrics& m, const std::string& name) {
  const auto it = m.find(name);
  if (it == m.end()) {
    std::string known;
    for (const auto& [key, value] : m) known += (known.empty() ? "" : ", ") + key;
    throw std::runtime_error("unknown measure '" + name + "'; a flight of this scenario has " + known);
  }
  if (const auto* d = std::get_if<double>(&it->second)) return std::isfinite(*d) ? *d : kNaN;
  if (const auto* i = std::get_if<int>(&it->second)) return *i;
  if (const auto* b = std::get_if<bool>(&it->second)) return *b ? 1.0 : 0.0;
  return kNaN;
}

Knob Knob::parse(const std::string& spec) {
  static const std::regex placeholder(R"(\{(\+?)(-?[0-9.]+):(-?[0-9.]+)\})");
  const auto eq = spec.find('=');
  Knob k;
  k.key = trim(spec.substr(0, eq));
  const std::string value = eq == std::string::npos ? "" : trim(spec.substr(eq + 1));
  std::string rest = value;
  for (std::smatch m; std::regex_search(rest, m, placeholder); rest = m.suffix()) {
    k.text.push_back(m.prefix());
    k.ranges.push_back({m[1].length() > 0, std::stod(m[2]), std::stod(m[3])});
  }
  k.text.push_back(rest);
  const bool backwards = std::any_of(k.ranges.begin(), k.ranges.end(), [](const Range& r) { return r.hi < r.lo; });
  if (k.key.empty() || k.ranges.empty() || backwards || k.ranges.front().relative)
    throw std::runtime_error("--vary '" + spec + "': expected key=template with {lo:hi} placeholders");
  return k;
}

std::vector<std::string> overridesAt(const std::vector<Knob>& knobs, const Point& unit) {
  std::vector<std::string> out;
  std::size_t at = 0;
  for (const Knob& k : knobs) {
    std::string value = k.key + "=" + k.text.front();
    double last = 0.0;
    for (std::size_t i = 0; i < k.ranges.size(); ++i) {
      const Knob::Range& r = k.ranges[i];
      last = (r.relative ? last : 0.0) + r.lo + unit.at(at++) * (r.hi - r.lo);
      value += print("%.4g", last) + k.text[i + 1];
    }
    out.push_back(std::move(value));
  }
  return out;
}

std::vector<std::string> factorNames(const std::vector<Knob>& knobs) {
  std::vector<std::string> out;
  for (const Knob& k : knobs) {
    for (std::size_t i = 0; i < k.ranges.size(); ++i) out.push_back(k.ranges.size() == 1 ? k.key : k.key + "[" + std::to_string(i) + "]");
  }
  return out;
}

std::vector<Candidate> searchFailures(const Config& scenario, const std::vector<Knob>& knobs, const std::vector<std::uint64_t>& seeds,
                                      int iterations, int population, std::uint64_t rng_seed, unsigned threads) {
  constexpr double kElite = 0.25, kLeastSpread = 0.03;
  const std::size_t dims = factorNames(knobs).size(), size = static_cast<std::size_t>(population);
  Rng rng(rng_seed);
  Point centre(dims, 0.5), spread(dims, 0.3);
  std::vector<Candidate> tried;
  const auto worse = [](const Candidate& a, const Candidate& b) { return a.robustness < b.robustness; };
  for (int it = 0; it < iterations; ++it) {
    std::vector<Candidate> batch(size);
    for (Candidate& c : batch) {
      for (std::size_t d = 0; d < dims; ++d) c.unit.push_back(std::clamp(centre[d] + rng.normal(spread[d]), 0.0, 1.0));
      c.overrides = overridesAt(knobs, c.unit);
    }
    std::vector<Flight> flights(size * seeds.size());
    parallelFor(flights.size(), threads, [&](std::size_t i) {
      flights[i] = flyAndScore(scenario, batch[i / seeds.size()].overrides, seeds[i % seeds.size()]);
    });
    for (std::size_t i = 0; i < size; ++i) {
      const auto first = flights.begin() + static_cast<std::ptrdiff_t>(i * seeds.size());
      const auto worst = std::min_element(first, first + static_cast<std::ptrdiff_t>(seeds.size()),
                                          [](const Flight& a, const Flight& b) { return a.robustness < b.robustness; });
      Candidate& c = batch[i];
      c.robustness = worst->robustness;
      c.seed = seeds[static_cast<std::size_t>(worst - first)];
      if (!worst->error.empty()) c.failed.push_back(worst->error);
      for (const Check& check : worst->checks) {
        if (!check.passed) c.failed.push_back(toString(check));
      }
    }
    std::stable_sort(batch.begin(), batch.end(), worse);
    const auto valid = static_cast<std::size_t>(std::count_if(batch.begin(), batch.end(), [](const Candidate& c) { return c.robustness < kInf; }));
    const std::size_t best = std::min(valid, std::max<std::size_t>(2, static_cast<std::size_t>(kElite * population)));
    if (best >= 2) {
      for (std::size_t d = 0; d < dims; ++d) {
        std::vector<double> x(best);
        for (std::size_t i = 0; i < best; ++i) x[i] = batch[i].unit[d];
        centre[d] = mean(x);
        spread[d] = std::max(std::sqrt(variance(x)), kLeastSpread);
      }
    }
    tried.insert(tried.end(), std::make_move_iterator(batch.begin()), std::make_move_iterator(batch.end()));
  }
  std::stable_sort(tried.begin(), tried.end(), worse);
  return tried;
}

std::vector<Candidate> distinctFailures(const std::vector<Candidate>& worst_first, std::size_t keep, double spacing) {
  std::vector<Candidate> out;
  for (const Candidate& c : worst_first) {
    if (c.robustness >= 0.0 || out.size() >= keep) break;
    const bool distinct = std::all_of(out.begin(), out.end(), [&](const Candidate& o) {
      double apart = 0.0;
      for (std::size_t d = 0; d < c.unit.size(); ++d) apart = std::max(apart, std::abs(c.unit[d] - o.unit[d]));
      return apart > spacing;
    });
    if (distinct) out.push_back(c);
  }
  return out;
}

std::string failureScenario(const std::string& base, const Candidate& c, const std::string& name) {
  std::ostringstream out;
  out << base.substr(0, base.find_last_not_of(" \t\r\n") + 1) << "\n\n# Found by kestrel_study falsify: robustness " << print("%.3f", c.robustness)
      << " on seed " << c.seed << ".\n";
  for (const std::string& failure : c.failed) {
    std::istringstream lines(failure);
    for (std::string line; std::getline(lines, line);) out << "#   " << line << "\n";
  }
  out << "name = " << name << "\nseed = " << c.seed << "\n";
  for (const std::string& o : c.overrides) {
    const auto eq = o.find('=');
    out << o.substr(0, eq) << " = " << o.substr(eq + 1) << "\n";
  }
  return out.str();
}

double quantile(std::vector<double> x, double q) {
  std::sort(x.begin(), x.end());
  const double at = q * static_cast<double>(x.size() - 1);
  const auto i = static_cast<std::size_t>(at);
  if (i + 1 >= x.size() || !std::isfinite(x[i])) return x[i];
  return x[i] + (at - std::floor(at)) * (x[i + 1] - x[i]);
}

std::vector<Point> saltelliPoints(std::size_t dims, std::size_t n, Rng& rng) {
  std::vector<Point> out(2 * n, Point(dims));
  for (Point& p : out) std::generate(p.begin(), p.end(), [&] { return rng.uniform(); });
  for (std::size_t d = 0; d < dims; ++d) {
    for (std::size_t i = 0; i < n; ++i) {
      out.push_back(out[i]);
      out.back()[d] = out[n + i][d];
    }
  }
  return out;
}

Sobol sobolIndices(const std::vector<double>& y, std::size_t dims, int resamples, Rng& rng) {
  const std::size_t n = y.size() / (dims + 2);
  std::vector<std::size_t> rows;
  for (std::size_t i = 0; i < n; ++i) {
    bool complete = true;
    for (std::size_t block = 0; block < dims + 2; ++block) complete = complete && std::isfinite(y[block * n + i]);
    if (complete) rows.push_back(i);
  }
  if (rows.size() < 2) throw std::runtime_error("fewer than two complete Saltelli rows: the metric is missing on most runs");

  const auto estimate = [&](const std::vector<std::size_t>& index) {
    std::vector<double> both, s1(dims, 0.0), st(dims, 0.0);
    both.reserve(2 * index.size());
    double mean = 0.0;
    for (const std::size_t i : index) {
      both.push_back(y[i]);
      both.push_back(y[n + i]);
      mean += (y[i] + y[n + i]) / (2.0 * static_cast<double>(index.size()));
    }
    for (const std::size_t i : index) {
      for (std::size_t d = 0; d < dims; ++d) {
        const double ab = y[(d + 2) * n + i];
        s1[d] += (y[n + i] - mean) * (ab - y[i]);  // centred, or the error grows with the mean
        st[d] += 0.5 * sq(y[i] - ab);
      }
    }
    const double scale = variance(both) * static_cast<double>(index.size());
    for (std::size_t d = 0; d < dims; ++d) {
      s1[d] = scale > 0.0 ? s1[d] / scale : 0.0;
      st[d] = scale > 0.0 ? st[d] / scale : 0.0;
    }
    return std::make_pair(s1, st);
  };

  Sobol out;
  out.rows = rows.size();
  std::tie(out.s1, out.st) = estimate(rows);
  std::vector<std::vector<double>> s1(dims), st(dims);
  std::vector<std::size_t> drawn(rows.size());
  for (int b = 0; b < resamples; ++b) {
    for (std::size_t& i : drawn) i = rows[pick(rng, rows.size())];
    const auto [first, total] = estimate(drawn);
    for (std::size_t d = 0; d < dims; ++d) {
      s1[d].push_back(first[d]);
      st[d].push_back(total[d]);
    }
  }
  for (std::size_t d = 0; d < dims; ++d) {
    out.s1_ci.emplace_back(quantile(s1[d], 0.025), quantile(s1[d], 0.975));
    out.st_ci.emplace_back(quantile(st[d], 0.025), quantile(st[d], 0.975));
  }
  return out;
}

FailureOdds failureProbability(const Model& score, std::size_t dims, int n, int max_levels, Rng& rng) {
  constexpr double kRho = 0.1, kSmooth = 0.7, kLeastSigma = 0.5;
  Point centre(dims, 0.0), sigma(dims, 1.0);
  struct Stage {
    std::vector<Point> z;
    std::vector<double> score, log_w;
  };
  const auto fly = [&] {
    Stage s;
    std::vector<Point> units;
    for (int i = 0; i < n; ++i) {
      Point z(dims), u(dims);
      double log_w = 0.0;
      for (std::size_t d = 0; d < dims; ++d) {
        const double e = rng.normal();
        z[d] = centre[d] + sigma[d] * e;
        u[d] = toUnit(z[d]);
        log_w += -0.5 * sq(z[d]) + 0.5 * sq(e) + std::log(sigma[d]);
      }
      s.z.push_back(std::move(z));
      s.log_w.push_back(log_w);
      units.push_back(std::move(u));
    }
    s.score = score(units);
    return s;
  };

  // Stops adapting after three levels without a new lowest threshold: then the rarity is in
  // something the proposal cannot steer (on the simulator, the noise of the run itself).
  // Smoothing, a wide sigma floor and one refit once failures are reached keep the proposal from
  // collapsing onto a corner of the failure region.
  FailureOdds out;
  std::vector<double>& levels = out.levels;
  const auto stalled = [&] {
    return levels.size() > 3 && *std::min_element(levels.end() - 3, levels.end()) >= *std::min_element(levels.begin(), levels.end() - 3);
  };
  for (bool refit = true; static_cast<int>(levels.size()) < max_levels && (!out.reached || refit) && !stalled();) {
    if (out.reached) refit = false;
    const Stage s = fly();
    out.runs += n;
    const double gamma = std::max(quantile(s.score, kRho), 0.0);
    levels.push_back(gamma);
    out.reached = out.reached || gamma == 0.0;
    double top = -kInf, total = 0.0;  // normalised in logs: far proposals underflow
    for (std::size_t i = 0; i < s.z.size(); ++i) {
      if (s.score[i] <= gamma) top = std::max(top, s.log_w[i]);
    }
    Point fit(dims, 0.0), square(dims, 0.0);
    for (std::size_t i = 0; i < s.z.size(); ++i) {
      if (!(s.score[i] <= gamma)) continue;
      const double w = std::exp(s.log_w[i] - top);
      total += w;
      for (std::size_t d = 0; d < dims; ++d) {
        fit[d] += w * s.z[i][d];
        square[d] += w * sq(s.z[i][d]);
      }
    }
    for (std::size_t d = 0; d < dims; ++d) {
      const double m = fit[d] / total;
      centre[d] = kSmooth * m + (1.0 - kSmooth) * centre[d];
      sigma[d] = std::max(kSmooth * std::sqrt(std::max(square[d] / total - m * m, 0.0)) + (1.0 - kSmooth) * sigma[d], kLeastSigma);
    }
  }

  const Stage s = fly();
  out.runs += n;
  std::vector<double> hits;
  double sum = 0.0, squares = 0.0;
  for (std::size_t i = 0; i < s.z.size(); ++i) {
    const double w = std::exp(s.log_w[i]);
    sum += w;
    squares += w * w;
    out.failures += s.score[i] < 0.0 ? 1 : 0;
    hits.push_back(s.score[i] < 0.0 ? w : 0.0);
  }
  out.p = std::min(mean(hits), 1.0);  // the weights add up to n only on average
  const double se = std::sqrt(variance(hits, 1.0) / n);
  out.ess = sum * sum / squares;
  out.low = std::max(out.p - kZ95 * se, 0.0);
  // With no failure seen there is no spread to go by, only how rare one must be not to show: (1 - high)^ess = 0.05.
  out.high = out.failures > 0 ? std::min(out.p + kZ95 * se, 1.0) : 1.0 - std::pow(0.05, 1.0 / out.ess);
  out.mc_equivalent = se > 0.0 ? out.p * (1.0 - out.p) / (se * se) : kInf;
  std::transform(centre.begin(), centre.end(), std::back_inserter(out.centre), toUnit);
  return out;
}

Odds monteCarlo(const Model& score, std::size_t dims, int n, Rng& rng) {
  std::vector<Point> units(static_cast<std::size_t>(n), Point(dims));
  for (Point& u : units) std::generate(u.begin(), u.end(), [&] { return rng.uniform(); });
  const std::vector<double> y = score(units);
  const double p = static_cast<double>(std::count_if(y.begin(), y.end(), [](double s) { return s < 0.0; })) / n;
  const double z2 = kZ95 * kZ95 / n, centre = (p + z2 / 2.0) / (1.0 + z2), half = std::sqrt(z2 * (p * (1.0 - p) + z2 / 4.0)) / (1.0 + z2);
  return {p, std::max(centre - half, 0.0), std::min(centre + half, 1.0)};
}

Experiment Experiment::parse(const std::string& text) {
  Experiment e;
  std::istringstream lines(text);
  int number = 0;
  for (std::string raw; std::getline(lines, raw);) {
    const std::string where = "line " + std::to_string(++number) + ": ", line = trim(raw.substr(0, raw.find('#')));
    if (line.empty()) continue;
    const auto eq = line.find('=');
    const std::string key = trim(line.substr(0, eq)), value = eq == std::string::npos ? "" : trim(line.substr(eq + 1));
    if (value.empty()) throw std::runtime_error(where + "expected key = value, got '" + line + "'");
    if (key == "scenario") {
      e.scenario = value;
    } else if (key == "seeds") {
      std::string list = value;
      list.erase(std::remove(list.begin(), list.end(), ' '), list.end());
      e.seeds = parseSeeds(list);
    } else if (key.rfind("factor ", 0) == 0) {
      const std::string name = trim(key.substr(7));
      const std::vector<std::string> levels = split(value, '|');
      const bool known = std::any_of(e.factors.begin(), e.factors.end(), [&](const auto& f) { return f.first == name; });
      if (name.empty() || name.find(' ') != std::string::npos || known || std::find(levels.begin(), levels.end(), "") != levels.end())
        throw std::runtime_error(where + "a factor needs a new scenario key and levels separated by |, got '" + line + "'");
      e.factors.emplace_back(name, levels);
    } else if (key == "measures") {
      e.measures = split(value, ',');
      e.measures.erase(std::remove(e.measures.begin(), e.measures.end(), ""), e.measures.end());
    } else {
      throw std::runtime_error(where + "unknown key '" + key + "' (scenario, seeds, factor <key>, measures)");
    }
  }
  if (e.scenario.empty() || e.measures.empty()) throw std::runtime_error("an experiment needs a scenario and measures");
  return e;
}

std::vector<std::vector<std::string>> Experiment::points() const {
  std::vector<std::vector<std::string>> out{{}};
  for (const auto& [key, levels] : factors) {
    std::vector<std::vector<std::string>> longer;
    for (const auto& point : out) {
      for (const std::string& level : levels) {
        longer.push_back(point);
        longer.back().push_back(level);
      }
    }
    out = std::move(longer);
  }
  return out;
}

std::vector<ExperimentRow> runExperiment(const Experiment& e, const Config& scenario, unsigned threads) {
  std::vector<ExperimentRow> rows;
  for (const auto& levels : e.points()) {
    for (const std::uint64_t seed : e.seeds) rows.push_back({levels, seed, {}, std::vector<double>(e.measures.size(), kNaN)});
  }
  parallelFor(rows.size(), threads, [&](std::size_t i) {
    ExperimentRow& row = rows[i];
    std::vector<std::string> overrides(e.factors.size());
    for (std::size_t k = 0; k < overrides.size(); ++k) overrides[k] = e.factors[k].first + "=" + row.levels[k];
    const Flight f = flyAndScore(scenario, overrides, row.seed);
    if (f.refused) throw std::runtime_error(joined(overrides, ", ") + ": " + f.error);
    if (!f.error.empty() || !f.checks.empty()) row.passed = f.passed();
    if (!f.error.empty()) return;
    std::transform(e.measures.begin(), e.measures.end(), row.measures.begin(), [&](const std::string& name) { return measureOf(f.metrics, name); });
  });
  return rows;
}

std::string experimentCsv(const Experiment& e, const std::vector<ExperimentRow>& rows) {
  const auto quoted = [](const std::string& s) { return s.find_first_of(",\"") == std::string::npos ? s : "\"" + std::regex_replace(s, std::regex("\""), "\"\"") + "\""; };
  std::string out;
  for (const auto& [key, levels] : e.factors) out += quoted(key) + ",";
  out += "seed,passed," + joined(e.measures, ",") + "\n";
  for (const ExperimentRow& r : rows) {
    for (const std::string& level : r.levels) out += quoted(level) + ",";
    out += std::to_string(r.seed) + (r.passed == true ? ",1" : r.passed == false ? ",0" : ",");
    for (const double x : r.measures) out += "," + (std::isfinite(x) ? print("%.17g", x) : std::string());
    out += '\n';
  }
  return out;
}

std::string experimentTable(const Experiment& e, const std::string& name, const std::vector<ExperimentRow>& rows) {
  const std::size_t seeds = e.seeds.size(), points = rows.size() / seeds;
  std::vector<std::string> head;
  head.reserve(e.factors.size() + 1 + e.measures.size());
  for (const auto& [key, levels] : e.factors) head.push_back(key);
  head.emplace_back("passed");
  head.insert(head.end(), e.measures.begin(), e.measures.end());
  std::ostringstream out;
  out << "# Experiment on `" << name << "`\n\n" << points << " design points x " << seeds
      << " seeds. Each cell: mean over seeds [bootstrap 95 % interval].\n\n| " << joined(head, " | ") << " |\n|";
  for (std::size_t i = 0; i < head.size(); ++i) out << "---|";
  out << "\n";
  for (std::size_t p = 0; p < points; ++p) {
    const auto first = rows.begin() + static_cast<std::ptrdiff_t>(p * seeds), last = first + static_cast<std::ptrdiff_t>(seeds);
    std::vector<std::string> cells = first->levels;
    const auto judged = std::count_if(first, last, [](const ExperimentRow& r) { return r.passed.has_value(); });
    cells.push_back(judged == 0 ? "n/a" : std::to_string(std::count_if(first, last, [](const ExperimentRow& r) { return r.passed == true; })) + "/" + std::to_string(judged));
    for (std::size_t m = 0; m < e.measures.size(); ++m) {
      std::vector<double> x;
      for (auto r = first; r != last; ++r) {
        if (std::isfinite(r->measures[m])) x.push_back(r->measures[m]);
      }
      const auto [centre, low, high] = meanInterval(x);
      cells.push_back(x.empty() ? "n/a" : print("%.3g", centre) + " [" + print("%.3g", low) + ", " + print("%.3g", high) + "]" +
                                              (x.size() == seeds ? "" : " (" + std::to_string(x.size()) + " seeds)"));
    }
    out << "| " << joined(cells, " | ") << " |\n";
  }
  return out.str();
}

std::array<double, 3> meanInterval(const std::vector<double>& x) {
  if (x.empty()) return {kNaN, kNaN, kNaN};
  Rng rng(0);
  std::vector<double> means(2000);
  for (double& m : means) {
    for (std::size_t i = 0; i < x.size(); ++i) m += x[pick(rng, x.size())] / static_cast<double>(x.size());
  }
  return {mean(x), quantile(means, 0.025), quantile(means, 0.975)};
}

}  // namespace kestrel
