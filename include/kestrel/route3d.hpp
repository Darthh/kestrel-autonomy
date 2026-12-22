#pragma once

#include <vector>

#include "kestrel/planner.hpp"
#include "kestrel/terrain.hpp"

namespace kestrel {

struct RouteLimits {
  double margin = 8.0;        // m kept from walls, roofs and the ground
  bool level = false;         // hold one height (a wing in a stack of heights): go round, never over
  double zone_margin = 10.0;  // m kept from no-fly zones, which reach to any height
};

// The lowest height (m up from the launch datum) that keeps `margin` above the ground and above
// every building whose footprint comes within `margin` of the point.
double clearHeight(const Terrain& map, const Vec2& p, double margin);

// Shortest route from start to goal (NED) through the surveyed ground and buildings, between,
// around or over them: A* on a grid of cells and height levels, where a metre of climb costs as
// much as two of level flight, then line-of-sight shortcutting. Zones and costly areas work as in
// planPath. Returns the points after `start`, ending with `goal`, or nothing if there is no way.
//
// The city is a height for each cell, so a route passes over a bridge and not under it. A start
// closer than `margin` to a building may leave it, always toward more room and never through it.
std::vector<Vec3> planRoute3d(const Vec3& start, const Vec3& goal, const Terrain& map, const RouteLimits& limits,
                              const std::vector<Zone>& zones = {}, double t = 0.0, const std::vector<Zone>& costly = {},
                              double costly_weight = 0.0);

}  // namespace kestrel
