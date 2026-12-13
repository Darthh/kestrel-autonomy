#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/swarm.hpp"

namespace kestrel {

// A running world an operator can watch and change: the engine behind the live ground
// station (compiled to WebAssembly) and its native tests.
//
// Every command becomes a timed item of an ordinary scenario key (a jammer becomes a
// gps_jammers circle starting now, a killed drone an agent_failures entry), and the world is
// handed the re-parsed scenario. So exportConfig() is a scenario file that kestrel_swarm
// replays to the same state, and rewind() simply rebuilds the run from the start with the
// commands made before the target time.
class LiveSession {
 public:
  LiveSession(std::string config_text, std::uint64_t seed);  // throws std::runtime_error on a bad scenario
  ~LiveSession();

  void advance(double seconds);  // simulated seconds; stops early once the run is over
  double time() const;
  bool finished() const;
  const SwarmWorld& world() const { return *world_; }

  std::string state() const;        // JSON: vehicles, lanes, tracks, new events
  std::string layers() const;       // JSON: zones, jammers, fence, survey (changes only with commands)
  std::string exportConfig() const; // the session as a scenario file
  std::string tree(int agent) const; // JSON: that vehicle's behavior tree with each node's last status

  // Commands, effective from the next step.
  void addZone(const std::string& key, double north, double east, double radius);  // gps_jammers, gps_spoofers, comm_jammers, no_fly_zones, air_defenses
  void endZone(const std::string& key, int index);  // switch the index-th zone added under key off now
  void failAgent(int agent);
  void outage(const std::string& key, double seconds);  // gps_outages, vo_outages or link_losses, from now
  void setWind(double speed, double from_deg);
  void rewind(double target);

 private:
  struct Command {
    double t;
    std::string key, item;
    double until = -1.0;  // zones switched off later
  };
  Config config(double before) const;  // base plus commands made before `before`
  void apply();                        // re-parse and hand the scenario to the world
  void push(const std::string& key, std::string item);
  // When a command takes effect: half a step after the next step starts. The step about to run
  // takes its measurements at the end of its interval, so a command stamped exactly at its
  // start would share that instant with the measurements the previous step already took,
  // and a replay that knows the command from the beginning would treat them differently.
  double stamp() const;

  std::string base_;
  std::uint64_t seed_;
  std::vector<Command> commands_;
  std::unique_ptr<SwarmWorld> world_;
  mutable std::vector<std::size_t> sent_world_;  // events already reported, per source
  mutable std::vector<std::array<std::size_t, 2>> sent_agent_;  // mission and sensor events, per vehicle
};

}  // namespace kestrel
