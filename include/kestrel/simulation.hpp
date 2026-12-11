#pragma once

#include <cstdint>
#include <memory>
#include <ostream>
#include <string>
#include <vector>

#include "kestrel/mission.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/perception.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/vehicle.hpp"

namespace kestrel {

struct RunResult {
  std::string outcome;  // completed | rth:<reason> | emergency_land | timeout | diverged
  std::string filter;
  double end_time = 0.0;
  std::vector<Event> events;  // mission, sensor and integrity events, in time order
  std::vector<Vec3> waypoints;
  Vec3 final_position = Vec3::Zero();  // truth, where the run ended
  int safety_overrides = 0;
  std::vector<Vec2> sar_targets;  // truth
  std::vector<Track> sar_tracks;  // confirmed tracks
};

// One simulated vehicle and its whole stack, advanced one IMU step at a time. runScenario
// drives one; the swarm runner drives several in lockstep and assigns their tasks.
class AgentSim {
 public:
  AgentSim(const Scenario& scenario, std::uint64_t seed, std::ostream* telemetry = nullptr);
  ~AgentSim();
  AgentSim(const AgentSim&) = delete;
  AgentSim& operator=(const AgentSim&) = delete;

  bool step();  // false once the run is over: mission finished, diverged or out of time
  double time() const;
  bool done() const;
  Mission& mission();
  const Mission& mission() const;
  const NavFilter& navigation() const;
  const TruthState& truth() const;
  double battery() const;
  void addEvent(Event e);
  RunResult result() const;

 private:
  struct State;
  std::unique_ptr<State> st_;
};

// Closed-loop run: truth vehicle -> sensors (with faults and attacks) -> navigation filter
// (+ integrity monitors, terrain matching) -> behavior tree -> controller -> truth vehicle.
// The autonomy only ever sees the filter's estimate. Writes 10 Hz telemetry as CSV when
// `telemetry` is not null. Same scenario and seed, same run.
RunResult runScenario(const Scenario& scenario, std::uint64_t seed, std::ostream* telemetry = nullptr);

}  // namespace kestrel
