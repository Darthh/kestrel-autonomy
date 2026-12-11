#pragma once

#include <vector>

#include "kestrel/nav.hpp"

namespace kestrel {

// Circular no-fly zone (north, east, radius) that becomes active at `active_from` seconds.
struct Zone {
  Vec2 center = Vec2::Zero();
  double radius = 0.0;
  double active_from = 0.0;
  bool activeAt(double t) const { return t >= active_from; }
};

// True if `p` is within `margin` of a zone active at time t.
bool insideAnyZone(const Vec2& p, const std::vector<Zone>& zones, double margin, double t);
// True if the segment a-b keeps at least `margin` from every zone active at time t.
bool segmentClear(const Vec2& a, const Vec2& b, const std::vector<Zone>& zones, double margin, double t);

// Shortest path around the zones: A* over an 8-connected grid (cell metres), then
// line-of-sight shortcutting. Returns the waypoints after `start`, ending with `goal`, or
// an empty vector if the goal is unreachable. A start inside a zone may leave it.
std::vector<Vec2> planPath(const Vec2& start, const Vec2& goal, const std::vector<Zone>& zones, double margin,
                           double t, double cell = 10.0);

}  // namespace kestrel
