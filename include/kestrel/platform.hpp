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
  // Aircraft: bank limit (turn rate g tan(bank) / speed), climb rate, and whether it can hover.
  double max_bank = 0.0;   // rad
  double max_climb = 0.0;  // m/s
  bool hovers = false;
};

// tank | apc | sam (ground), jet | helo (air); nullptr for any other name.
const PlatformKind* platformKind(const std::string& name);

struct Platform {
  std::string kind, side;   // kind: its type's name; side: blue | red | neutral
  PlatformKind type;        // its performance, a built-in kind or the scenario's own type
  double speed = 0.0;       // m/s along the route, at most the kind's max_speed
  std::vector<Vec3> route;  // NED; on the ground the terrain sets the height
  bool loop = false;        // back to the first point after the last, for patrols
  // State, advanced by step().
  Vec3 p = Vec3::Zero(), v = Vec3::Zero();
  double heading = 0.0;  // rad from north, of its last horizontal movement
  std::size_t next = 1;  // route point it is heading for; past the last, it holds there (or orbits it, in the air)
  int missiles = 0;
  double ready = 0.0;  // s, when it can launch again
  // A unit member's leader (an index into the scenario's platforms, -1 for none) and its place in
  // the formation: m forward of and to the right of the leader, turning with the leader's heading.
  int leader = -1;
  Vec2 slot = Vec2::Zero();

  const PlatformKind& spec() const { return type; }
  bool tracked() const { return !spec().air && side != "blue"; }  // a ground vehicle the drones track
  // Drives or flies toward the next route point. A ground platform keeps to the terrain and slows
  // on slopes: full speed on the flat, down to a quarter at a 60 % grade or steeper, and turns on
  // the spot at route points. An aircraft flies at constant speed, turning no faster than its bank
  // allows and climbing no faster than its climb rate; it passes a route point once inside its
  // turn radius (fly-by), and at the end of a route a helicopter hovers on the last point while an
  // aeroplane circles it.
  void step(double dt, const Terrain& terrain);
  // A unit member drives toward its place beside `lead`, which has already stepped, at up to its
  // kind's top speed so it can close up, and faces the leader's way once there.
  // shortcut: members hold rigid slots, so a column cuts corners instead of following the leader's track; add a breadcrumb trail if columns must stay on roads.
  void follow(const Platform& lead, double dt, const Terrain& terrain);

 private:
  void fly(double dt);
};

}  // namespace kestrel
