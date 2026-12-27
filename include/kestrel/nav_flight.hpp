#pragma once

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/mapnav.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"

namespace kestrel {

// KestrelNav: one drone that finds its way over a real place without GPS, by its cameras, a radar altimeter and maps, and whose aids the
// page switches on and off while it flies. The simulation is AgentSim's; this adds the switches, the goals and what the page draws.
class NavFlight {
 public:
  // The scenario's keys, and the photo and ground that the drone carries as its map. Throws std::runtime_error on a bad scenario.
  NavFlight(const std::string& config, std::shared_ptr<const AtlasSite> site, std::uint64_t seed);

  bool advance(double seconds);  // false once it is over
  // Switch an aid (gps, vo, flow, terrain, map), the repeater on the ground (spoof) or the altimeter's check of its echoes (check)
  // on or off from now on. False for another name.
  bool use(const std::string& name, bool on);
  // Fly to a place, `height` m above the launch point, round whatever the lidar has found. False where it may not go.
  bool go(const Vec2& place, double height);
  void resume();  // back to the route
  const AgentSim& sim() const { return sim_; }

  // Everything the page draws as JSON, with the messages from number `line` on. What the lidar has found is left out.
  std::string state(std::size_t line) const;
  // What the lidar has found: how many blocks, then for each its base, top, number of corners and their north and east.
  const std::vector<double>& blocks();

 private:
  bool on(const std::string& name) const;
  static Scenario read(const std::string& config, std::shared_ptr<const AtlasSite> site);
  AgentSim sim_;
  std::vector<double> blocks_;
  const Buildings* shown_ = nullptr;  // the ones in blocks_
};

}  // namespace kestrel
