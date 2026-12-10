#pragma once

#include <array>
#include <string>
#include <vector>

#include "kestrel/config.hpp"

namespace kestrel {

struct Window {
  double start = 0.0;
  double end = 0.0;
  bool contains(double t) const { return t >= start && t < end; }
};

bool inAny(const std::vector<Window>& windows, double t);

// Everything a run needs besides the random seed. Distances in metres, NED,
// relative to the home pad at the origin.
struct Scenario {
  std::string name = "unnamed";
  double duration = 600.0;      // s, hard stop
  double altitude = 40.0;       // m above home
  double cruise_speed = 10.0;   // m/s
  std::array<double, 4> survey{100.0, -150.0, 400.0, 150.0};  // north0 east0 north1 east1
  double survey_spacing = 60.0;  // m between lawnmower rows
  double fence_radius = 800.0;   // m, circle around home

  double battery_start = 100.0;           // %
  double battery_drain_hover = 0.10;      // %/s
  double battery_drain_speed2 = 0.0005;   // %/s per (m/s)^2
  double battery_reserve = 12.0;          // % left after a return home
  double battery_critical = 6.0;          // % -> land where you are

  double link_timeout = 3.0;    // s without a C2 heartbeat
  double nav_sigma_max = 25.0;  // m, horizontal 1-sigma before navigation counts as degraded

  std::vector<Window> gps_outages;
  std::vector<Window> vo_outages;
  std::vector<Window> link_losses;
  std::vector<Window> gps_glitches;  // GPS reports a position offset north by gps_glitch_offset
  double gps_glitch_offset = 80.0;

  // Throws std::runtime_error on unknown keys or invalid values. Keys starting with
  // `expect_` are test expectations for the Python harness and are ignored here.
  static Scenario fromConfig(const Config& config);
};

}  // namespace kestrel
