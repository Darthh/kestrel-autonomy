#include "kestrel/scenario.hpp"

#include <set>
#include <sstream>
#include <stdexcept>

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

void require(bool ok, const std::string& message) {
  if (!ok) throw std::runtime_error("invalid scenario: " + message);
}

}  // namespace

bool inAny(const std::vector<Window>& windows, double t) {
  for (const auto& w : windows) {
    if (w.contains(t)) return true;
  }
  return false;
}

Scenario Scenario::fromConfig(const Config& c) {
  static const std::set<std::string> known = {
      "name", "seed", "duration", "altitude", "cruise_speed", "survey", "survey_spacing",
      "fence_radius", "battery_start", "battery_drain_hover", "battery_drain_speed2",
      "battery_reserve", "battery_critical", "link_timeout", "nav_sigma_max", "gps_outages",
      "vo_outages", "link_losses", "gps_glitches", "gps_glitch_offset", "description"};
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
  s.gps_outages = parseWindows(c, "gps_outages");
  s.vo_outages = parseWindows(c, "vo_outages");
  s.link_losses = parseWindows(c, "link_losses");
  s.gps_glitches = parseWindows(c, "gps_glitches");
  s.gps_glitch_offset = c.number("gps_glitch_offset", s.gps_glitch_offset);

  require(s.duration > 0.0 && s.duration <= 3600.0, "duration must be in (0, 3600] s");
  require(s.altitude >= 5.0, "altitude must be at least 5 m");
  require(s.cruise_speed > 0.0 && s.cruise_speed <= 25.0, "cruise_speed must be in (0, 25] m/s");
  require(s.survey_spacing > 0.0, "survey_spacing must be positive");
  require(s.fence_radius > 0.0, "fence_radius must be positive");
  require(s.battery_start > 0.0 && s.battery_start <= 100.0, "battery_start must be in (0, 100]");
  require(s.battery_critical < s.battery_reserve, "battery_critical must be below battery_reserve");
  require(s.link_timeout > 0.0, "link_timeout must be positive");
  require(s.nav_sigma_max > 0.0, "nav_sigma_max must be positive");
  return s;
}

}  // namespace kestrel
