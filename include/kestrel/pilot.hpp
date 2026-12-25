#pragma once

#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "kestrel/mission.hpp"
#include "kestrel/safety.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/terrain.hpp"

namespace kestrel {

// The mission logic, 3-D routes and safety monitor the simulator flies, for a vehicle that
// navigates and controls itself. It takes the vehicle's own estimate and gives back the velocity
// to fly; Companion (companion.hpp) carries both over MAVLink.
class Pilot {
 public:
  struct Estimate {
    Vec3 p = Vec3::Zero(), v = Vec3::Zero();  // NED about the pad, m and m/s
    double sigma = 0.0;                       // m, horizontal 1-sigma of the position, over both axes
    double battery = 0.0;                     // %
    std::optional<double> above;              // m over the ground, from a rangefinder; the surveyed map otherwise
  };
  struct Order {
    Vec3 velocity = Vec3::Zero();  // m/s, NED, past the safety monitor
    Vec3 target = Vec3::Zero();
    bool land = false, finished = false;
    std::vector<Event> events;  // since the last order
  };

  // `plan` is a scenario's text. Throws std::invalid_argument for one a real aircraft should not fly.
  explicit Pilot(const std::string& plan);
  Order tick(double t, const Estimate& e);  // throws if the estimate is not finite or time goes back
  void resume() { safety_.resume(), mission_.resume(); }  // before the next tick, if someone else has flown since the last

  const std::vector<Vec3>& waypoints() const { return mission_.waypoints(); }
  double altitude() const { return s_.altitude; }
  double fence() const { return s_.fence_radius; }
  double speed() const { return s_.cruise_speed; }

 private:
  Scenario s_;
  std::shared_ptr<Terrain> map_;
  Mission mission_;
  SafetyMonitor safety_;
  double next_tick_ = -1e9, last_ = -1e9;
  std::size_t told_ = 0;
};

}  // namespace kestrel
