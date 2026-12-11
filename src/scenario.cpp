#include "kestrel/scenario.hpp"

#include <cmath>
#include <set>
#include <sstream>
#include <stdexcept>
#include <utility>

namespace kestrel {
namespace {

// "60-300, 400-420" -> two windows. "none" or empty -> no windows.
std::vector<Window> parseWindows(const Config& config, const std::string& key) {
  std::vector<Window> windows;
  const std::string spec = config.text(key, "");
  if (spec.empty() || spec == "none") return windows;
  std::istringstream items(spec);
  std::string item;
  while (std::getline(items, item, ',')) {
    const auto dash = item.find('-', item.find_first_not_of(" \t") + 1);
    if (dash == std::string::npos) {
      throw std::runtime_error("config key '" + key + "': expected start-end, got '" + item + "'");
    }
    Config pair;
    pair.set("start=" + item.substr(0, dash));
    pair.set("end=" + item.substr(dash + 1));
    Window w{pair.number("start", 0.0), pair.number("end", 0.0)};
    if (w.start < 0.0 || w.end <= w.start) {
      throw std::runtime_error("config key '" + key + "': window '" + item + "' must have 0 <= start < end");
    }
    windows.push_back(w);
  }
  return windows;
}

// "250 0 70, 300 100 40@150" -> two circular zones, the second appearing at t = 150 s.
std::vector<Zone> parseZones(const Config& config, const std::string& key) {
  std::vector<Zone> zones;
  const std::string spec = config.text(key, "");
  if (spec.empty() || spec == "none") return zones;
  std::istringstream items(spec);
  std::string item;
  while (std::getline(items, item, ',')) {
    const auto at = item.find('@');
    Config parts;
    parts.set("v=" + item.substr(0, at));
    const auto v = parts.numbers("v");
    if (v.size() != 3 || v[2] <= 0.0) {
      throw std::runtime_error("config key '" + key + "': expected 'north east radius[@t]', got '" + item + "'");
    }
    Zone z;
    z.center = Vec2(v[0], v[1]);
    z.radius = v[2];
    if (at != std::string::npos) {
      Config when;
      when.set("t=" + item.substr(at + 1));
      z.active_from = when.number("t", 0.0);
    }
    zones.push_back(z);
  }
  return zones;
}

void require(bool ok, const std::string& message) {
  if (!ok) throw std::runtime_error("invalid scenario: " + message);
}

// A whole number within [lo, hi]. Checked as a double first: casting an out-of-range
// double to int is undefined behaviour.
int integer(const Config& c, const std::string& key, int fallback, int lo, int hi) {
  const double v = c.number(key, fallback);
  require(v >= lo && v <= hi && v == std::floor(v), key + " must be a whole number in [" + std::to_string(lo) + ", " + std::to_string(hi) + "]");
  return static_cast<int>(v);
}

using SensorField = double SensorSpec::*;
const std::pair<const char*, SensorField> kSensorKeys[] = {
    {"accel_noise", &SensorSpec::accel_noise},     {"gyro_noise", &SensorSpec::gyro_noise},
    {"accel_bias0", &SensorSpec::accel_bias0},     {"gyro_bias0", &SensorSpec::gyro_bias0},
    {"accel_bias_rw", &SensorSpec::accel_bias_rw}, {"gyro_bias_rw", &SensorSpec::gyro_bias_rw},
    {"gps_sigma_h", &SensorSpec::gps_sigma_h},     {"gps_sigma_v", &SensorSpec::gps_sigma_v},
    {"baro_sigma", &SensorSpec::baro_sigma},       {"mag_sigma", &SensorSpec::mag_sigma},
    {"vo_sigma", &SensorSpec::vo_sigma},           {"vo_bias_sigma", &SensorSpec::vo_bias_sigma},
    {"vo_bias_tau", &SensorSpec::vo_bias_tau},     {"vo_scale_sigma", &SensorSpec::vo_scale_sigma},
    {"vo_delay", &SensorSpec::vo_delay},           {"drag_k", &SensorSpec::drag_k},
    {"drag_sigma", &SensorSpec::drag_sigma},       {"range_sigma", &SensorSpec::range_sigma},
};

}  // namespace

bool inAny(const std::vector<Window>& windows, double t) { return windowStart(windows, t) >= 0.0; }

double windowStart(const std::vector<Window>& windows, double t) {
  for (const auto& w : windows) {
    if (w.contains(t)) return w.start;
  }
  return -1.0;
}

Scenario Scenario::fromConfig(const Config& c) {
  std::set<std::string> known = {
      "name", "seed", "description", "duration", "altitude", "cruise_speed", "survey", "survey_spacing",
      "fence_radius", "battery_start", "battery_drain_hover", "battery_drain_speed2", "battery_reserve",
      "battery_critical", "link_timeout", "nav_sigma_max", "wind_speed", "wind_from", "wind_gust", "filter",
      "drag_aiding", "spoof_monitor", "terrain_nav", "terrain_amplitude", "gps_outages", "vo_outages",
      "link_losses", "gps_glitches", "gps_glitch_offset", "gps_spoofs", "gps_spoof_rate", "gyro_stuck",
      "gyro_stuck_axis", "baro_frozen", "baro_biases", "baro_bias", "mag_disturbances", "mag_disturbance",
      "no_fly_zones", "path_planning", "safety_monitor", "airframe", "wing_speed", "home", "agents",
      "agent_failures", "comm_drop", "comm_range", "sar_targets", "camera_fov", "detect_prob", "false_alarm_rate"};
  for (const auto& [key, field] : kSensorKeys) known.insert(key);
  for (const auto& [key, value] : c.entries()) {
    if (key.rfind("expect_", 0) == 0) continue;
    if (!known.count(key)) throw std::runtime_error("unknown scenario key '" + key + "'");
  }

  Scenario s;
  s.name = c.text("name", s.name);
  s.duration = c.number("duration", s.duration);
  s.altitude = c.number("altitude", s.altitude);
  s.cruise_speed = c.number("cruise_speed", s.cruise_speed);
  if (c.has("survey")) {
    const auto v = c.numbers("survey");
    require(v.size() == 4, "survey needs four numbers: north0 east0 north1 east1");
    s.survey = {v[0], v[1], v[2], v[3]};
  }
  s.survey_spacing = c.number("survey_spacing", s.survey_spacing);
  s.fence_radius = c.number("fence_radius", s.fence_radius);
  s.battery_start = c.number("battery_start", s.battery_start);
  s.battery_drain_hover = c.number("battery_drain_hover", s.battery_drain_hover);
  s.battery_drain_speed2 = c.number("battery_drain_speed2", s.battery_drain_speed2);
  s.battery_reserve = c.number("battery_reserve", s.battery_reserve);
  s.battery_critical = c.number("battery_critical", s.battery_critical);
  s.link_timeout = c.number("link_timeout", s.link_timeout);
  s.nav_sigma_max = c.number("nav_sigma_max", s.nav_sigma_max);

  for (const auto& [key, field] : kSensorKeys) s.sensors.*field = c.number(key, s.sensors.*field);
  s.wind.speed = c.number("wind_speed", s.wind.speed);
  s.wind.from_deg = c.number("wind_from", s.wind.from_deg);
  s.wind.gust = c.number("wind_gust", s.wind.gust);
  s.filter = c.text("filter", s.filter);
  s.drag_aiding = c.number("drag_aiding", 1.0) != 0.0;
  s.spoof_monitor = c.number("spoof_monitor", 1.0) != 0.0;
  s.terrain_nav = c.number("terrain_nav", 0.0) != 0.0;
  s.terrain_amplitude = c.number("terrain_amplitude", s.terrain_amplitude);

  s.gps_outages = parseWindows(c, "gps_outages");
  s.vo_outages = parseWindows(c, "vo_outages");
  s.link_losses = parseWindows(c, "link_losses");
  s.gps_glitches = parseWindows(c, "gps_glitches");
  s.gps_glitch_offset = c.number("gps_glitch_offset", s.gps_glitch_offset);
  s.gps_spoofs = parseWindows(c, "gps_spoofs");
  s.gps_spoof_rate = c.number("gps_spoof_rate", s.gps_spoof_rate);
  s.gyro_stuck = parseWindows(c, "gyro_stuck");
  s.gyro_stuck_axis = integer(c, "gyro_stuck_axis", s.gyro_stuck_axis, 0, 2);
  s.baro_frozen = parseWindows(c, "baro_frozen");
  s.baro_biases = parseWindows(c, "baro_biases");
  s.baro_bias = c.number("baro_bias", s.baro_bias);
  s.mag_disturbances = parseWindows(c, "mag_disturbances");
  s.mag_disturbance = c.number("mag_disturbance", s.mag_disturbance);
  s.no_fly_zones = parseZones(c, "no_fly_zones");
  s.path_planning = c.number("path_planning", 1.0) != 0.0;
  s.safety_monitor = c.number("safety_monitor", 1.0) != 0.0;
  s.airframe = c.text("airframe", s.airframe);
  s.wing_speed = c.number("wing_speed", s.wing_speed);
  if (c.has("home")) {
    const auto v = c.numbers("home");
    require(v.size() == 2, "home needs two numbers: north east");
    s.home = {v[0], v[1]};
  }
  s.sar_targets = integer(c, "sar_targets", s.sar_targets, 0, 100);
  s.camera_fov = c.number("camera_fov", s.camera_fov);
  s.detect_prob = c.number("detect_prob", s.detect_prob);
  s.false_alarm_rate = c.number("false_alarm_rate", s.false_alarm_rate);
  s.agents = integer(c, "agents", s.agents, 1, 8);
  s.comm_drop = c.number("comm_drop", s.comm_drop);
  s.comm_range = c.number("comm_range", s.comm_range);
  {
    std::istringstream items(c.text("agent_failures", ""));
    std::string item;
    while (std::getline(items, item, ',')) {
      const auto at = item.find('@');
      if (item.find_first_not_of(" \t") == std::string::npos) continue;
      require(at != std::string::npos, "agent_failures entries look like agent@t");
      Config f;
      f.set("agent_failures agent=" + item.substr(0, at));
      f.set("t=" + item.substr(at + 1));
      s.agent_failures.emplace_back(integer(f, "agent_failures agent", 0, 0, 7), f.number("t", 0.0));
    }
  }

  require(s.duration > 0.0 && s.duration <= 3600.0, "duration must be in (0, 3600] s");
  require(s.altitude >= 5.0, "altitude must be at least 5 m");
  require(s.cruise_speed > 0.0 && s.cruise_speed <= 25.0, "cruise_speed must be in (0, 25] m/s");
  require(s.survey_spacing > 0.0, "survey_spacing must be positive");
  require(s.fence_radius > 0.0, "fence_radius must be positive");
  require(s.battery_start > 0.0 && s.battery_start <= 100.0, "battery_start must be in (0, 100]");
  require(s.battery_critical < s.battery_reserve, "battery_critical must be below battery_reserve");
  require(s.link_timeout > 0.0, "link_timeout must be positive");
  require(s.nav_sigma_max > 0.0, "nav_sigma_max must be positive");
  require(s.filter == "eskf" || s.filter == "ieskf" || s.filter == "ukf", "filter must be eskf, ieskf or ukf");
  require(s.gyro_stuck_axis >= 0 && s.gyro_stuck_axis <= 2, "gyro_stuck_axis must be 0, 1 or 2");
  require(s.sensors.vo_delay >= 0.0 && s.sensors.vo_delay <= 0.3, "vo_delay must be in [0, 0.3] s");
  require(s.terrain_amplitude >= 0.0 && s.terrain_amplitude <= 30.0, "terrain_amplitude must be in [0, 30] m");
  require(s.wind.speed >= 0.0 && s.wind.speed <= 15.0, "wind_speed must be in [0, 15] m/s");
  require(s.airframe == "multirotor" || s.airframe == "vtol", "airframe must be multirotor or vtol");
  require(s.agents >= 1 && s.agents <= 8, "agents must be in [1, 8]");
  require(s.sar_targets >= 0 && s.sar_targets <= 100, "sar_targets must be in [0, 100]");
  require(s.camera_fov > 10.0 && s.camera_fov < 170.0, "camera_fov must be in (10, 170) degrees");
  require(s.detect_prob > 0.0 && s.detect_prob <= 1.0, "detect_prob must be in (0, 1]");
  require(s.comm_drop >= 0.0 && s.comm_drop < 1.0, "comm_drop must be in [0, 1)");
  require(s.wing_speed >= 14.0 && s.wing_speed <= 30.0, "wing_speed must be in [14, 30] m/s");
  return s;
}

}  // namespace kestrel
