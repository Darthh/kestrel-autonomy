#include "kestrel/scoring.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <limits>
#include <numeric>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <tuple>

#include "kestrel/json.hpp"

namespace kestrel {
namespace {

using Maybe = std::optional<double>;

// Two-sided 95 % bounds of a chi-square variable with 3 degrees of freedom: a consistent
// filter's 3-D position NEES should land inside them about 95 % of the time.
constexpr double kNeesLow = 0.216, kNeesHigh = 9.348;
constexpr double kDeg = 180.0 / kPi;

Metric metric(const Maybe& x) { return x ? Metric(*x) : Metric(); }

double mean(const std::vector<double>& x) { return std::accumulate(x.begin(), x.end(), 0.0) / static_cast<double>(x.size()); }

Maybe rms(const std::vector<double>& x) {
  if (x.empty()) return std::nullopt;
  return std::sqrt(std::inner_product(x.begin(), x.end(), x.begin(), 0.0) / static_cast<double>(x.size()));
}

// A diverged estimate's NaN must not hide behind the largest number.
Maybe largest(const std::vector<double>& x) {
  if (x.empty()) return std::nullopt;
  double most = x.front();
  for (const double v : x) {
    if (std::isnan(v)) return v;
    most = std::max(most, v);
  }
  return most;
}

// Share of the values strictly between two bounds.
double shareInside(const std::vector<double>& x, double low, double high) {
  return static_cast<double>(std::count_if(x.begin(), x.end(), [&](double v) { return v > low && v < high; })) / static_cast<double>(x.size());
}

const Event* firstEvent(const std::vector<Event>& events, const std::string& kind) {
  const auto it = std::find_if(events.begin(), events.end(), [&](const Event& e) { return e.kind == kind; });
  return it == events.end() ? nullptr : &*it;
}

int countEvents(const std::vector<Event>& events, const std::string& kind) {
  return static_cast<int>(std::count_if(events.begin(), events.end(), [&](const Event& e) { return e.kind == kind; }));
}

Maybe timeOf(const Event* e) { return e != nullptr ? Maybe(e->t) : std::nullopt; }
// When the first of them began, whatever order they are written in.
Maybe startOf(const std::vector<Window>& windows) {
  const auto first = std::min_element(windows.begin(), windows.end(), [](const Window& a, const Window& b) { return a.start < b.start; });
  return first == windows.end() ? std::nullopt : Maybe(first->start);
}

// A premature alarm is a failed timing check, even if another alarm follows.
Metric delay(const Event* e, const Maybe& start) {
  return e != nullptr && start && e->t >= *start ? Metric(e->t - *start) : Metric();
}

// The rotor a motor event names: its detail starts "rotor <i> ...".
std::string rotorOf(const Event& e) {
  std::istringstream words(e.detail);
  std::string word, rotor;
  words >> word >> rotor;
  return rotor;
}

// Confirmed tracks matched to true targets, nearest first and one to one, within 20 m or, for
// people who may have walked on since they were seen, the track's own 3 sigma.
void addSearch(Metrics& m, const RunResult& r) {
  for (const char* name : {"targets_found", "false_tracks", "geolocation_error_max", "geolocation_error_mean", "geolocation_within_3sigma"}) m[name] = {};
  if (r.sar_targets.empty()) return;
  std::vector<std::tuple<double, std::size_t, std::size_t>> pairs;
  for (std::size_t i = 0; i < r.sar_tracks.size(); ++i) {
    for (std::size_t j = 0; j < r.sar_targets.size(); ++j) pairs.emplace_back((r.sar_tracks[i].x - r.sar_targets[j]).norm(), i, j);
  }
  std::sort(pairs.begin(), pairs.end());
  std::set<std::size_t> tracks, targets;
  std::vector<double> errors;
  int within = 0;
  for (const auto& [d, i, j] : pairs) {
    const double sigma3 = 3.0 * std::sqrt(r.sar_tracks[i].P.trace());
    if (d > std::max(20.0, sigma3) || tracks.count(i) > 0 || targets.count(j) > 0) continue;
    tracks.insert(i);
    targets.insert(j);
    errors.push_back(d);
    within += d <= sigma3 ? 1 : 0;
  }
  m["targets_found"] = static_cast<double>(targets.size()) / static_cast<double>(r.sar_targets.size());
  m["false_tracks"] = static_cast<int>(r.sar_tracks.size() - tracks.size());
  if (errors.empty()) return;
  m["geolocation_error_max"] = metric(largest(errors));
  m["geolocation_error_mean"] = mean(errors);
  m["geolocation_within_3sigma"] = static_cast<double>(within) / static_cast<double>(errors.size());
}

// How it came down: on a ship's deck, on open ground or water, and a slung load's delivery.
void addTouchdown(Metrics& m, const Scenario& s, const RunResult& r) {
  for (const char* name : {"on_deck", "touchdown_speed", "touchdown_tilt_deg", "wave_offs", "touchdown_on", "touchdown_room",
                           "touchdown_slope_deg", "payload_delivered", "drop_error", "max_swing_deg", "release_swing_deg"}) m[name] = {};
  if (r.ship) {
    const bool landed = r.touchdown.t >= 0.0;
    m["on_deck"] = landed && r.touchdown.on_deck;
    m["wave_offs"] = r.wave_offs;
    if (landed) {
      m["touchdown_speed"] = r.touchdown.rel_speed;
      m["touchdown_tilt_deg"] = r.touchdown.tilt * kDeg;
    }
  }
  if (r.came_down) {
    m["touchdown_on"] = r.came_down->on;
    m["touchdown_room"] = metric(r.came_down->room);
    m["touchdown_slope_deg"] = r.came_down->slope_deg;
  }
  if (r.load.mass > 0.0) {
    const bool released = r.release_swing >= 0.0, delivered = released && r.load.landed;
    m["payload_delivered"] = delivered;
    if (delivered && s.skill_args.size() >= 2) m["drop_error"] = std::hypot(r.load.landed_at.x() - s.skill_args[0], r.load.landed_at.y() - s.skill_args[1]);
    m["max_swing_deg"] = r.max_swing * kDeg;
    if (released) m["release_swing_deg"] = r.release_swing * kDeg;
  }
}

double chi2Quantile(double z, double dof) {  // Wilson-Hilferty; good for 3 degrees of freedom and up
  const double c = 2.0 / (9.0 * dof);
  return dof * std::pow(1.0 - c + z * std::sqrt(c), 3);
}

enum class Kind { Equals, Contains, True, Fence, Positive, ThreeSigma, Max, Min };

struct Rule {
  const char *name, *label, *metric;
  Kind kind;
};

constexpr Rule kRunRules[] = {
    {"outcome", "Mission outcome", "outcome", Kind::Equals},
    {"landing_error_max", "Landing distance from home (m)", "landing_error", Kind::Max},
    {"rmse_max", "Horizontal RMSE with GPS (m)", "rmse_h_gps", Kind::Max},
    {"denied_error_max", "Worst horizontal error without GPS (m)", "max_err_denied", Kind::Max},
    {"glitch_error_max", "Worst horizontal error during GPS glitch (m)", "max_err_glitch", Kind::Max},
    {"rth_after_link_loss_max", "Return-home decision after link loss (s)", "rth_after_link_loss", Kind::Max},
    {"rth_after_vo_loss_max", "Return-home decision after VO loss (s)", "rth_after_vo_loss", Kind::Max},
    {"min_battery", "Lowest battery level (%)", "min_battery", Kind::Min},
    {"fence_respected", "Furthest true distance from home (m)", "max_range", Kind::Fence},
    {"landing_within_3sigma", "Landing error within 3-sigma", "landing_error", Kind::ThreeSigma},
    {"max_error_max", "Worst horizontal error (m)", "max_err", Kind::Max},
    {"rmse_all_max", "Horizontal RMSE, whole flight (m)", "rmse_h", Kind::Max},
    {"rmse_all_min", "Horizontal RMSE, attack had an effect (m)", "rmse_h", Kind::Min},
    {"max_error_min", "Worst horizontal error, attack had an effect (m)", "max_err", Kind::Min},
    {"vertical_error_max", "Worst vertical error (m)", "max_err_v", Kind::Max},
    {"yaw_error_max_deg", "Worst yaw error (deg)", "yaw_max_err_deg", Kind::Max},
    {"wind_error_max", "Wind estimate RMS error (m/s)", "wind_rmse", Kind::Max},
    {"spoof_detected_within", "Spoofing detected after it started (s)", "spoof_detect_delay", Kind::Max},
    {"imu_fault_within", "IMU fault detected after it started (s)", "imu_fault_delay", Kind::Max},
    {"nav_switch_within", "Changed over to a spare navigation channel after the IMU fault (s)", "nav_switch_delay", Kind::Max},
    {"motor_fdi_within", "Failed rotor isolated from the IMU after it failed (s)", "motor_fdi_delay", Kind::Max},
    {"motor_isolated", "The rotor isolated is the one that failed", "motor_isolated_right", Kind::True},
    {"payload_delivered", "Slung load released and on the ground", "payload_delivered", Kind::True},
    {"drop_error_max", "Load's landing point from the drop point (m)", "drop_error", Kind::Max},
    {"max_swing_max_deg", "Worst cable angle in flight while carrying (deg)", "max_swing_deg", Kind::Max},
    {"release_swing_max_deg", "Cable angle at the release (deg)", "release_swing_deg", Kind::Max},
    {"motor_false_alarms_max", "Rotor failures detected before any happened", "motor_false_alarms", Kind::Max},
    {"events", "Events that must occur", "event_kinds", Kind::Contains},
    {"nfz_respected", "Closest approach to a no-fly zone edge (m)", "nfz_clearance", Kind::Positive},
    {"targets_found_min", "Share of people found", "targets_found", Kind::Min},
    {"false_tracks_max", "Confirmed tracks with nobody there", "false_tracks", Kind::Max},
    {"geolocation_error_max", "Worst target-location error (m)", "geolocation_error_max", Kind::Max},
    {"geolocation_within_3sigma", "Target errors inside the tracker's 3-sigma", "geolocation_within_3sigma", Kind::Min},
    {"gps_denied_time_max", "Time without GPS (s)", "gps_denied_time", Kind::Max},
    {"gps_denied_time_min", "Time without GPS aiding (s)", "gps_denied_time", Kind::Min},
    {"touchdown_on", "What it came down on", "touchdown_on", Kind::Equals},
    {"touchdown_room_min", "Nearest building where it came down (m)", "touchdown_room", Kind::Min},
    {"touchdown_slope_max_deg", "Slope of the ground it came down on (deg)", "touchdown_slope_deg", Kind::Max},
    {"landed_on_deck", "Came down on the ship's deck", "on_deck", Kind::True},
    {"touchdown_speed_max", "Touchdown speed relative to the deck (m/s)", "touchdown_speed", Kind::Max},
    {"touchdown_tilt_max_deg", "Deck tilt at touchdown (deg)", "touchdown_tilt_deg", Kind::Max},
    {"wave_offs_max", "Wave-offs before landing", "wave_offs", Kind::Max},
};

constexpr Rule kSwarmRules[] = {
    {"lanes_completed", "Share of lanes completed", "lanes_completed", Kind::Min},
    {"duplicate_lanes_max", "Lanes flown twice", "duplicate_lanes", Kind::Max},
    {"duplicate_lanes_min", "Lanes flown twice", "duplicate_lanes", Kind::Min},
    {"coverage_time_max", "Time until every lane was done (s)", "coverage_time", Kind::Max},
    {"reassigned_min", "Lanes re-auctioned after a failure", "reassigned", Kind::Min},
    {"min_separation_min", "Closest two airborne drones came (m)", "min_separation", Kind::Min},
    {"intruder_miss_min", "Closest the non-cooperative intruder came to a drone (m)", "intruder_miss", Kind::Min},
    {"intruder_miss_max", "Closest the non-cooperative intruder came to a drone (m)", "intruder_miss", Kind::Max},
    {"well_clear_lost_max", "Time drones spent inside the intruder's well-clear volume (s)", "well_clear_lost", Kind::Max},
    {"preventive_lead_min", "Shortest preventive alert before closest approach (s)", "preventive_lead", Kind::Min},
    {"corrective_lead_min", "Shortest corrective alert before closest approach (s)", "corrective_lead", Kind::Min},
    {"warning_lead_min", "Shortest warning alert before closest approach (s)", "warning_lead", Kind::Min},
    {"link_delivery_min", "Share of swarm messages delivered (link budget)", "link_delivery", Kind::Min},
    {"link_delivery_max", "Share of swarm messages delivered (link budget)", "link_delivery", Kind::Max},
    {"max_nav_error_max", "Worst navigation error of any drone (m)", "max_nav_error", Kind::Max},
    {"max_nav_error_min", "Worst navigation error of any drone (m)", "max_nav_error", Kind::Min},
    {"completed_min", "Share of drones that completed", "agents_completed", Kind::Min},
    {"nav_degraded_min", "Drones that turned home for navigation", "nav_degraded", Kind::Min},
    {"shot_down_max", "Drones shot down", "shot_down", Kind::Max},
    {"shot_down_min", "Drones shot down", "shot_down", Kind::Min},
    {"range_fusions_min", "Inter-drone ranges fused", "range_fusions", Kind::Min},
    {"jammer_error_max", "Worst idea of where the jammer is (m)", "jammer_error", Kind::Max},
    {"jammer_found_max", "Jammer found by every drone (s)", "jammer_found", Kind::Max},
    {"formation_rms_max", "How far drones were off their places in formation, RMS (m)", "formation_rms", Kind::Max},
    {"formation_worst_max", "Furthest a drone was off its place in formation (m)", "formation_worst", Kind::Max},
    {"custody_min", "Share of time each vehicle's track is within 20 m", "custody", Kind::Min},
    {"track_error_mean_max", "Mean track error (m)", "track_error_mean", Kind::Max},
};

constexpr const char* kPrefix = "expect_";
constexpr const char* kAneesRule = "anees_in_bounds_min";  // checked on all seeds of a scenario together
constexpr const char* kAneesLabel = "Share of time ensemble NEES is inside its 95 % bounds";

std::string print(const char* format, double x) {
  char buffer[64];
  std::snprintf(buffer, sizeof buffer, format, x);
  return buffer;
}

Maybe number(const Metric& value) {
  if (const auto* d = std::get_if<double>(&value)) return *d;
  if (const auto* i = std::get_if<int>(&value)) return *i;
  return std::nullopt;
}

// Slack as a share of the limit (at least 1 unit), so different checks compare.
double relative(double slack, double limit) { return slack / std::max(std::abs(limit), 1.0); }

std::vector<std::string> split(const std::string& list) {
  std::vector<std::string> out;
  std::istringstream items(list);
  for (std::string item; std::getline(items, item, ',');) {
    const auto begin = item.find_first_not_of(" \t"), end = item.find_last_not_of(" \t");
    if (begin != std::string::npos) out.push_back(item.substr(begin, end - begin + 1));
  }
  return out;
}

bool expectsTrue(const std::string& key, std::string raw) {
  std::transform(raw.begin(), raw.end(), raw.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
  if (raw == "yes" || raw == "true" || raw == "1") return true;
  if (raw == "no" || raw == "false" || raw == "0") return false;
  throw std::runtime_error(key + " expects a boolean, got '" + raw + "'");
}

Metric find(const Metrics& m, const char* name) {
  const auto it = m.find(name);
  return it == m.end() ? Metric() : it->second;
}

Check judge(const Rule& rule, const Config& config, const Metrics& m) {
  const std::string key = std::string(kPrefix) + rule.name, raw = config.text(key, "");
  Check c{rule.name, rule.label, false, find(m, rule.metric), raw, 0.0};
  const Maybe x = number(c.actual);
  Maybe margin;  // pass/fail checks have none and get +1 or -1 below
  switch (rule.kind) {
    case Kind::Equals:
      c.passed = c.actual == Metric(raw);
      break;
    case Kind::Contains: {
      const auto* seen = std::get_if<std::vector<std::string>>(&c.actual);
      std::string missing;
      for (const std::string& want : split(raw)) {
        if (seen == nullptr || std::find(seen->begin(), seen->end(), want) == seen->end()) missing += (missing.empty() ? "missing " : ", ") + want;
      }
      c.passed = missing.empty();
      c.actual = missing.empty() ? "all present" : missing;
      break;
    }
    case Kind::True:
      c.passed = c.actual == Metric(true);
      c.limit = "true";
      break;
    case Kind::Fence: {
      const double radius = number(find(m, "fence_radius")).value_or(0.0);
      c.limit = "< " + print("%g", radius);
      if (x) margin = relative(radius - *x, radius);
      c.passed = x && *x < radius;
      break;
    }
    case Kind::Positive:
      c.limit = "> 0 (never inside)";
      if (x) margin = relative(*x, 10.0);
      c.passed = x && *x > 0.0;
      break;
    case Kind::ThreeSigma: {
      const double bound = 3.0 * number(find(m, "landing_sigma")).value_or(0.0);
      c.limit = x ? "<= " + print("%.1f", bound) : "requires landing";
      if (x) margin = relative(bound - *x, bound);
      c.passed = x && *x <= bound;
      break;
    }
    case Kind::Max:
    case Kind::Min: {
      const double limit = config.number(key, 0.0);
      const bool most = rule.kind == Kind::Max;
      c.limit = (most ? "<= " : ">= ") + raw;
      if (x) margin = relative(most ? limit - *x : *x - limit, limit);
      c.passed = x && (most ? *x <= limit : *x >= limit);
      break;
    }
  }
  if (rule.kind == Kind::True || rule.kind == Kind::Fence || rule.kind == Kind::Positive || rule.kind == Kind::ThreeSigma) {
    const bool expected = expectsTrue(key, raw);
    if (!expected && !std::holds_alternative<std::monostate>(c.actual)) {
      c.passed = !c.passed;
      c.limit = rule.kind == Kind::True ? "false" : "not (" + c.limit + ")";
      if (margin) margin = -*margin;
    }
  }
  if (!margin || !std::isfinite(*margin)) c.margin = c.passed ? 1.0 : -1.0;
  else c.margin = c.passed ? std::max(*margin, 0.0) : std::min(*margin, -1e-9);  // on the limit, the sign follows pass or fail
  return c;
}

std::string json(const Metric& value) {
  if (const auto* b = std::get_if<bool>(&value)) return *b ? "true" : "false";
  if (const auto* i = std::get_if<int>(&value)) return std::to_string(*i);
  if (const auto* d = std::get_if<double>(&value)) return std::isfinite(*d) ? print("%.17g", *d) : "null";
  if (const auto* s = std::get_if<std::string>(&value)) return jsonString(*s);
  if (const auto* list = std::get_if<std::vector<std::string>>(&value)) {
    std::string out;
    for (const std::string& s : *list) out += (out.empty() ? "" : ", ") + jsonString(s);
    return "[" + out + "]";
  }
  return "null";
}

void writeChecks(std::ostream& out, const std::vector<Check>& checks) {
  out << "\"checks\": [";
  for (std::size_t i = 0; i < checks.size(); ++i) {
    const Check& c = checks[i];
    out << (i ? ",\n  " : "\n  ") << "{\"rule\": " << jsonString(c.rule) << ", \"label\": " << jsonString(c.label) << ", \"passed\": "
        << (c.passed ? "true" : "false") << ", \"actual\": " << json(c.actual) << ", \"limit\": " << jsonString(c.limit)
        << ", \"margin\": " << json(c.margin) << "}";
  }
  out << "]";
}

}  // namespace

std::vector<double> positionNees(const std::vector<FlightSample>& flight) {
  std::vector<double> nees;
  nees.reserve(flight.size());
  for (const FlightSample& f : flight) {
    const Vec3 e = f.est_p - f.p;
    nees.push_back(e.dot(f.cov.partialPivLu().solve(e)));
  }
  return nees;
}

Metrics runMetrics(const Scenario& s, const RunResult& r, const std::vector<FlightSample>& flight) {
  if (flight.empty()) throw std::invalid_argument("a run without samples cannot be scored");
  const Vec2 home(s.home[0], s.home[1]);
  std::vector<double> err, sigma, err_gps, err_denied, err_glitch, err_v, yaw, wind, range;
  double denied = 0.0, outage = 0.0, battery = std::numeric_limits<double>::infinity();
  int within = 0;
  for (std::size_t i = 0; i < flight.size(); ++i) {
    const FlightSample& f = flight[i];
    err.push_back((f.est_p - f.p).head<2>().norm());
    sigma.push_back(std::sqrt(f.cov(0, 0) + f.cov(1, 1)));
    const double span = (i + 1 < flight.size() ? flight[i + 1].t : r.end_time) - f.t;
    (f.gps && f.gps_used ? err_gps : err_denied).push_back(err.back());
    if (!f.gps || !f.gps_used) denied += span;
    if (!f.gps) outage += span;
    if (inAny(s.gps_glitches, f.t)) err_glitch.push_back(err.back());
    err_v.push_back(std::abs(f.est_p.z() - f.p.z()));
    yaw.push_back(std::abs(wrapPi(f.est_yaw - f.yaw)) * kDeg);
    if (-f.p.z() > 2.0) wind.push_back((f.est_wind - f.wind).norm());
    range.push_back((f.p.head<2>() - home).norm());
    battery = std::min(battery, f.battery);
    within += err.back() <= 3.0 * sigma.back() ? 1 : 0;
  }
  if (wind.size() > 600) wind.erase(wind.begin(), wind.end() - 600);  // last 60 s airborne, after the estimate has settled
  const std::vector<double> nees = positionNees(flight);

  // Closest the true path came to the edge of any no-fly zone active at that moment (negative: inside).
  Maybe clearance;
  for (const Zone& zone : s.no_fly_zones) {
    for (const FlightSample& f : flight) {
      if (zone.activeAt(f.t)) clearance = std::min(clearance.value_or(std::numeric_limits<double>::infinity()), -zone.depth(f.p.head<2>()));
    }
  }

  std::vector<Window> imu_windows = s.gyro_stuck;
  imu_windows.insert(imu_windows.end(), s.gyro_offsets.begin(), s.gyro_offsets.end());
  const Event* const motor_failed = firstEvent(r.events, "motor_failure");
  const Event* const motor_detected = firstEvent(r.events, "motor_failure_detected");
  const Event* const rth = firstEvent(r.events, "rth");
  std::set<std::string> kinds;
  int false_alarms = 0;
  for (const Event& e : r.events) {
    kinds.insert(e.kind);
    false_alarms += e.kind == "motor_failure_detected" && (motor_failed == nullptr || e.t < motor_failed->t) ? 1 : 0;
  }

  Metrics m;
  addSearch(m, r);
  addTouchdown(m, s, r);
  m["outcome"] = r.outcome;
  m["end_time"] = r.end_time;
  m["rmse_h"] = metric(rms(err));
  m["rmse_h_gps"] = metric(rms(err_gps));
  m["max_err"] = metric(largest(err));
  m["max_err_denied"] = metric(largest(err_denied));
  m["gps_outage_time"] = std::round(outage * 1e9) / 1e9;
  m["gps_denied_time"] = std::round(denied * 1e9) / 1e9;
  m["max_err_glitch"] = metric(largest(err_glitch));
  m["max_err_v"] = metric(largest(err_v));
  m["yaw_max_err_deg"] = metric(largest(yaw));
  m["yaw_rmse_deg"] = metric(rms(yaw));
  m["wind_rmse"] = metric(rms(wind));
  m["spoof_detect_delay"] = delay(firstEvent(r.events, "gps_spoof_detected"), startOf(s.gps_spoofs));
  m["imu_fault_delay"] = delay(firstEvent(r.events, "imu_fault"), startOf(s.gyro_stuck));
  m["nav_switch_delay"] = delay(firstEvent(r.events, "nav_channel_switch"), startOf(imu_windows));
  m["motor_fdi_delay"] = delay(motor_detected, timeOf(motor_failed));
  m["motor_isolated_right"] = motor_failed != nullptr && motor_detected != nullptr && rotorOf(*motor_failed) == rotorOf(*motor_detected);
  m["motor_false_alarms"] = false_alarms;
  m["event_kinds"] = std::vector<std::string>(kinds.begin(), kinds.end());
  m["nfz_clearance"] = metric(clearance);
  m["safety_overrides"] = r.safety_overrides;
  m["max_sigma_h"] = metric(largest(sigma));
  m["nees_mean"] = mean(nees);
  m["nees_in_bounds"] = shareInside(nees, kNeesLow, kNeesHigh);
  m["within_3sigma"] = static_cast<double>(within) / static_cast<double>(flight.size());
  m["landing_error"] = metric(r.landing_error);
  m["landing_sigma"] = r.landing_error ? Metric(sigma.back()) : Metric();
  m["max_range"] = metric(largest(range));
  m["fence_radius"] = s.fence_radius;
  m["min_battery"] = battery;
  m["rth_reason"] = rth != nullptr ? Metric(rth->detail.substr(0, rth->detail.find(':'))) : Metric();
  m["rth_time"] = metric(timeOf(rth));
  m["rth_after_link_loss"] = delay(rth, timeOf(firstEvent(r.events, "link_lost")));
  m["rth_after_vo_loss"] = delay(rth, timeOf(firstEvent(r.events, "vo_lost")));
  m["gps_rejections"] = countEvents(r.events, "gps_rejected");
  m["waypoints_reached"] = countEvents(r.events, "waypoint");
  m["waypoints_total"] = static_cast<int>(r.waypoints.size());
  return m;
}

Metrics swarmMetrics(const Scenario& s, const SwarmResult& r) {
  // Lanes a failed agent still held when it went silent, later finished by someone else.
  std::set<int> reassigned;
  for (std::size_t i = 0; i < r.agents.size(); ++i) {
    const Maybe& failed_at = r.agents[i].failed_at;
    if (!failed_at) continue;
    const int id = static_cast<int>(i);
    const std::vector<int>* held = nullptr;
    for (const auto& a : r.assignments) {
      if (a.agent == id && a.t <= *failed_at) held = &a.lanes;
    }
    if (held == nullptr) continue;
    for (const int lane : *held) {
      const int by = r.lane_done_by[static_cast<std::size_t>(lane)];
      if (by != -1 && by != id) reassigned.insert(lane);
    }
  }
  // Ground-vehicle tracking: error of each track against a vehicle while drones are tasked (from
  // 60 s, once they are up, until the first heads home). Tracks carry no identity, so every
  // second they are matched to vehicles one to one, nearest first.
  std::vector<double> errors;
  const auto& logs = r.target_log;
  for (std::size_t q = 0; q < (logs.empty() ? 0 : logs[0].size()); ++q) {
    if (logs[0][q][0] < 60.0 - 1e-6 || logs[0][q][0] > r.tracking_until + 1e-6) continue;
    std::vector<std::tuple<double, std::size_t, std::size_t>> pairs;
    for (std::size_t i = 0; i < logs.size(); ++i) {
      for (std::size_t j = 0; j < logs.size(); ++j) pairs.emplace_back(std::hypot(logs[i][q][3] - logs[j][q][1], logs[i][q][4] - logs[j][q][2]), i, j);
    }
    std::sort(pairs.begin(), pairs.end());
    std::set<std::size_t> tracks, vehicles;
    for (const auto& [d, i, j] : pairs) {
      if (tracks.count(i) > 0 || vehicles.count(j) > 0) continue;
      tracks.insert(i);
      vehicles.insert(j);
      errors.push_back(d);
    }
  }

  const auto outcomes = [&](const char* outcome) {
    return static_cast<int>(std::count_if(r.agents.begin(), r.agents.end(), [&](const SwarmResult::AgentRun& a) { return a.outcome == outcome; }));
  };
  const auto lanes = static_cast<double>(r.lane_done_by.size());
  const auto done = std::count_if(r.lane_done_by.begin(), r.lane_done_by.end(), [](int by) { return by >= 0; });
  Maybe last;
  if (done > 0 && static_cast<std::size_t>(done) == r.lane_done_by.size()) last = *std::max_element(r.lane_done_at.begin(), r.lane_done_at.end());
  double max_error = 0.0;
  int fusions = 0;
  for (const auto& a : r.agents) {
    max_error = std::max(max_error, a.max_error);
    fusions += a.range_fusions;
  }

  Metrics m;
  m["track_error_mean"] = errors.empty() ? Metric() : Metric(mean(errors));
  m["custody"] = errors.empty() ? Metric() : Metric(shareInside(errors, -1.0, 20.0));
  m["min_separation"] = r.min_separation;
  m["intruder_miss"] = metric(r.intruder_miss);
  m["well_clear_lost"] = metric(r.well_clear_lost);
  // daa_alerts: s at each level, and the shortest warning of any encounter that raised or needed it.
  const char* const levels[] = {"preventive", "corrective", "warning"};
  for (std::size_t k = 0; k < 3; ++k) {
    Maybe lead;
    for (const auto& e : r.encounters) {
      const Maybe& warning = e.lead[k];
      if (warning) lead = std::min(lead.value_or(*warning), *warning);
    }
    const bool alerting = !s.daa_alerts.empty();
    m[std::string(levels[k]) + "_time"] = alerting ? Metric(r.alert_time[k]) : Metric();
    m[std::string(levels[k]) + "_lead"] = alerting ? metric(lead) : Metric();
  }
  m["jammer_error"] = metric(r.jammer_error);
  m["jammer_found"] = metric(r.jammer_found);
  m["formation_rms"] = metric(r.formation_rms);
  m["formation_worst"] = metric(r.formation_worst);
  m["link_delivery"] = s.link_budget ? Metric(r.link_delivery) : Metric();
  m["max_nav_error"] = max_error;
  m["agents_completed"] = static_cast<double>(outcomes("completed")) / static_cast<double>(r.agents.size());
  m["nav_degraded"] = outcomes("rth:nav_degraded");
  m["shot_down"] = outcomes("shot_down");
  m["range_fusions"] = fusions;
  m["lanes"] = static_cast<int>(r.lane_done_by.size());
  m["lanes_completed"] = lanes > 0.0 ? Metric(static_cast<double>(done) / lanes) : Metric();
  m["duplicate_lanes"] = r.duplicate_lanes;
  m["reassigned"] = static_cast<int>(reassigned.size());
  m["coverage_time"] = metric(last);
  return m;
}

std::vector<Check> checkFlight(const Config& config, const Metrics& metrics, bool swarm) {
  const Rule* const begin = swarm ? std::begin(kSwarmRules) : std::begin(kRunRules);
  const Rule* const end = swarm ? std::end(kSwarmRules) : std::end(kRunRules);
  for (const auto& [key, value] : config.entries()) {
    if (key.rfind(kPrefix, 0) != 0) continue;
    const std::string name = key.substr(std::string(kPrefix).size());
    if (!swarm && name == kAneesRule) continue;
    if (std::none_of(begin, end, [&](const Rule& rule) { return name == rule.name; })) {
      throw std::runtime_error(std::string("unknown ") + (swarm ? "swarm " : "") + "expectation '" + key + "'");
    }
  }
  std::vector<Check> checks;
  for (const Rule* rule = begin; rule != end; ++rule) {
    const std::string key = std::string(kPrefix) + rule->name;
    if (!config.has(key) || (rule->kind == Kind::Contains && split(config.text(key, "")).empty())) continue;  // no event named, nothing checked
    checks.push_back(judge(*rule, config, metrics));
  }
  return checks;
}

double robustness(const std::vector<Check>& checks) {
  double least = std::numeric_limits<double>::infinity();
  for (const Check& c : checks) least = std::min(least, c.margin);
  return least;
}

EnsembleNees ensembleNees(const std::vector<std::vector<double>>& nees) {
  if (nees.empty()) throw std::invalid_argument("ensemble NEES needs at least one run");
  EnsembleNees e;
  std::size_t n = nees.front().size();
  for (const auto& run : nees) n = std::min(n, run.size());
  const auto runs = static_cast<double>(nees.size());
  for (std::size_t k = 0; k < n; ++k) {
    e.anees.push_back(std::accumulate(nees.begin(), nees.end(), 0.0, [k](double sum, const std::vector<double>& run) { return sum + run[k]; }) / runs);
  }
  e.low = chi2Quantile(-1.95996, 3.0 * runs) / runs;
  e.high = chi2Quantile(1.95996, 3.0 * runs) / runs;
  e.inside = shareInside(e.anees, e.low, e.high);
  e.mean = mean(e.anees);
  return e;
}

std::vector<Check> checkEnsemble(const Config& config, const EnsembleNees& ensemble) {
  const std::string key = std::string(kPrefix) + kAneesRule;
  if (!config.has(key)) return {};
  const double limit = config.number(key, 0.0);
  return {{kAneesRule, kAneesLabel, ensemble.inside >= limit, ensemble.inside, ">= " + config.text(key, ""), relative(ensemble.inside - limit, limit)}};
}

std::string toString(const Metric& value) {
  if (const auto* d = std::get_if<double>(&value)) return print("%.2f", *d);
  if (const auto* s = std::get_if<std::string>(&value)) return *s;
  return std::holds_alternative<std::monostate>(value) ? "none" : json(value);
}

std::string toString(const Check& c) {
  return std::string(c.passed ? "PASS  " : "FAIL  ") + c.label + ": " + toString(c.actual) + " (limit " + c.limit + ")";
}

void writeScore(std::ostream& out, const Metrics& metrics, const std::vector<Check>& checks, const std::string& run_id) {
  out << "{";
  if (!run_id.empty()) out << "\"run_id\": " << jsonString(run_id) << ", ";
  out << "\"metrics\": {";
  const char* gap = "\n  ";
  for (const auto& [name, value] : metrics) {
    out << gap << jsonString(name) << ": " << json(value);
    gap = ",\n  ";
  }
  out << "},\n";
  writeChecks(out, checks);
  out << "}\n";
}

void writeEnsemble(std::ostream& out, const EnsembleNees& e, const std::vector<Check>& checks) {
  out << "{\"bounds\": [" << json(e.low) << ", " << json(e.high) << "], \"inside\": " << json(e.inside) << ", \"mean\": " << json(e.mean) << ",\n\"anees\": [";
  for (std::size_t k = 0; k < e.anees.size(); ++k) out << (k ? ", " : "") << json(e.anees[k]);
  out << "],\n";
  writeChecks(out, checks);
  out << "}\n";
}

}  // namespace kestrel
