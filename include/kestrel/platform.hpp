#pragma once

// Platforms besides Kestrel's own drones, as constructive military simulations such as AFSIM
// model a battlefield: tanks, armoured vehicles, air-defence launchers and aircraft, each on a
// side, driving or flying a route (scenario key `platforms`). In a swarm (swarm.cpp) the drones,
// which fly for blue, track the non-blue ground platforms, treat aircraft as non-cooperative
// traffic, and red air-defence platforms engage them; kestrel_dis puts every platform on the DIS
// network with its own entity type and force. Performance figures are notional, not any real
// system's.

#include <array>
#include <cstdint>
#include <string>
#include <vector>

#include "kestrel/math.hpp"

namespace kestrel {

class Terrain;

// One kind of platform: notional performance, and its SISO-REF-010 DIS entity type. The built-in
// kinds below; a scenario derives its own types from them (key platform_types).
struct PlatformKind {
  std::string name;
  bool air = false;
  double max_speed = 0.0;  // m/s
  // kind, domain, country, category, subcategory, specific, extra; country -1: by side (blue 225
  // United States, red and neutral 0 other).
  std::array<int, 7> dis{1, 1, -1, 0, 0, 0, 0};
  // Air defence: an unarmed kind has no missiles.
  int missiles = 0;
  double radar_range = 0.0;    // m, slant range at which it engages a drone in line of sight
  double missile_speed = 0.0;  // m/s, averaged over the flight
  double pk = 0.0;             // chance one missile downs its drone
  double reload = 0.0;         // s between launches
};

// tank | apc | sam (ground), jet | helo (air); nullptr for any other name.
const PlatformKind* platformKind(const std::string& name);

struct Platform {
  std::string kind, side;   // kind: its type's name; side: blue | red | neutral
  PlatformKind type;        // its performance, a built-in kind or the scenario's own type
  double speed = 0.0;       // m/s along the route, at most the kind's max_speed
  std::vector<Vec3> route;  // NED; on the ground the terrain sets the height
  // State, advanced by step().
  Vec3 p = Vec3::Zero(), v = Vec3::Zero();
  double heading = 0.0;  // rad from north, of its last horizontal movement
  std::size_t next = 1;  // route point it is heading for; past the last, it holds there
  int missiles = 0;
  double ready = 0.0;  // s, when it can launch again

  const PlatformKind& spec() const { return type; }
  bool tracked() const { return !spec().air && side != "blue"; }  // a ground vehicle the drones track
  // Drives or flies toward the next route point. A ground platform keeps to the terrain and slows
  // on slopes: full speed on the flat, down to a quarter at a 60 % grade or steeper.
  // shortcut: aircraft turn instantly at route points; add a turn rate before flying fast jets on tight routes.
  void step(double dt, const Terrain& terrain);
};

}  // namespace kestrel
