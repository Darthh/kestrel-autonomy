#pragma once

#include <cstdint>
#include <ostream>
#include <string>
#include <vector>

#include "kestrel/mission.hpp"
#include "kestrel/scenario.hpp"

namespace kestrel {

struct RunResult {
  std::string outcome;  // completed | rth:<reason> | emergency_land | timeout | diverged
  std::string filter;
  double end_time = 0.0;
  std::vector<Event> events;  // mission, sensor and integrity events, in time order
  std::vector<Vec3> waypoints;
  Vec3 final_position = Vec3::Zero();  // truth, where the run ended
};

// Closed-loop run: truth vehicle -> sensors (with faults and attacks) -> navigation filter
// (+ integrity monitors, terrain matching) -> behavior tree -> controller -> truth vehicle.
// The autonomy only ever sees the filter's estimate. Writes 10 Hz telemetry as CSV when
// `telemetry` is not null. Same scenario and seed, same run.
RunResult runScenario(const Scenario& scenario, std::uint64_t seed, std::ostream* telemetry = nullptr);

}  // namespace kestrel
