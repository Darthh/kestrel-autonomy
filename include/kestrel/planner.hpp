#pragma once

#include <limits>
#include <optional>
#include <vector>

#include "kestrel/nav.hpp"

namespace kestrel {

// Circle (north, east, radius) active from `active_from` until `active_until` seconds: a
// no-fly zone, or the footprint of a jammer or spoofer. A no-fly zone can have corners instead,
// and can close everything outside itself, as a geofence does.
struct Zone {
  Vec2 center = Vec2::Zero();
  double radius = 0.0;
  double active_from = 0.0;
  double active_until = std::numeric_limits<double>::infinity();
  std::vector<Vec2> ring;  // corners in order; center and radius then only bound them
  bool keep_in = false;    // closed outside the circle or ring rather than inside
  bool activeAt(double t) const { return t >= active_from && t < active_until; }
  // Metres a point is inside the closed side widened by `margin`; negative: metres outside it.
  double depth(const Vec2& p, double margin = 0.0) const;
  bool covers(const Vec2& p, double t) const { return activeAt(t) && depth(p) > 0.0; }
};

// A zone with these corners.
Zone areaZone(std::vector<Vec2> ring, bool keep_in);

// True if `p` is inside any of the zones at time t (no margin).
bool coveredByAny(const Vec2& p, const std::vector<Zone>& zones, double t);

// How far `p` is inside the deepest zone active at time t, widened by `margin`; <= 0 outside them all.
double zoneDepth(const Vec2& p, const std::vector<Zone>& zones, double margin, double t);
// From within the margin of a zone, the point straight out of it to go to first: a slanting way out comes nearer to
// the zone before it leaves, and the safety monitor stops the vehicle there for good. Nothing from a clear start, or
// where zones overlap and that point is in another's margin.
std::optional<Vec2> straightOut(const Vec2& start, const std::vector<Zone>& zones, double margin, double t);

// True if `p` is within `margin` of a zone active at time t.
bool insideAnyZone(const Vec2& p, const std::vector<Zone>& zones, double margin, double t);
// True if the segment a-b keeps at least `margin` from every zone active at time t.
bool segmentClear(const Vec2& a, const Vec2& b, const std::vector<Zone>& zones, double margin, double t);

// Shortest path around the zones: A* over an 8-connected grid (cell metres), then
// line-of-sight shortcutting. Returns the waypoints after `start`, ending with `goal`, or
// an empty vector if the goal is unreachable. A start inside a zone may leave it.
// `costly` zones (known jammers) are allowed but each metre inside one costs 1 + costly_weight
// metres, so a route avoids them when the detour is cheaper.
std::vector<Vec2> planPath(const Vec2& start, const Vec2& goal, const std::vector<Zone>& zones, double margin,
                           double t, double cell = 10.0, const std::vector<Zone>& costly = {},
                           double costly_weight = 0.0);

// Metres of the segment a-b inside the costly zones at time t (sampled every 2 m).
double costlyLength(const Vec2& a, const Vec2& b, const std::vector<Zone>& costly, double t);

// Planner-side uncertainty-aware route evaluation (uses only information available to the planner).
struct RouteScoreInputs {
  double nav_sigma_m = 0.0;     // predicted horizontal position uncertainty (m)
  double texture = 1.0;         // 0..1 expected visual texture along route
  double sky_visibility = 1.0;  // 0..1 expected direct sky visibility along route
  double energy_pct = 0.0;      // estimated battery cost (%)
  double battery_budget = 100.0;
  bool gps_healthy = true;
  bool vo_healthy = true;
};

struct RouteChoice {
  int index = -1;
  double cost = std::numeric_limits<double>::infinity();
  bool feasible = false;
};

// Score candidate routes by length, predicted position uncertainty (weighted up when sensors are
// degraded or texture/sky cues are weak) and energy. Routes exceeding battery_budget are infeasible.
RouteChoice selectRoute(const std::vector<std::vector<Vec2>>& candidates, const std::vector<RouteScoreInputs>& inputs,
                        double sigma_weight = 20.0, double energy_weight = 5.0);

}  // namespace kestrel
