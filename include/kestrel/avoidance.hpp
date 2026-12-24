#pragma once

#include <limits>
#include <utility>
#include <vector>

#include "kestrel/nav.hpp"

namespace kestrel {

// What a vehicle knows about a neighbour: from its last position beacon (estimates, not
// truth), or for a non-cooperative intruder from a sensor track. NED.
struct Neighbour {
  Vec3 p = Vec3::Zero();
  Vec3 v = Vec3::Zero();
  double sigma = 0.0;  // 1-sigma of the neighbour's own estimate (or of the track), m
  bool gives_way = true;  // false while it lands, flies on the wing, or never cooperates: it will not swerve
  // s until it reaches the end of its leg and holds there (a hover leg ends in a stop)
  double stops_in = std::numeric_limits<double>::infinity();
  // rad/s, clockwise from above: it is turning, for up to half a turn, and may straighten out at any
  // moment, so every such path is kept clear of. 0 = straight.
  double turn = 0.0;
  // A volume of its own to keep out of, instead of AvoidParams' radius and height (a DAA
  // well-clear volume, say), and how far ahead to look for it, s; 0 = AvoidParams'.
  double radius = 0.0, height = 0.0, lookahead = 0.0;
};

struct AvoidParams {
  double radius = 12.0;    // m kept horizontally between vehicles, on top of both 3-sigma uncertainties
  double height = 8.0;     // m kept vertically, on top of both 3-sigma uncertainties
  double horizon = 6.0;    // s looked ahead
  double max_speed = 15.0;  // m/s
  double max_climb = 3.0;   // m/s of climb or descent avoidance may add
  // s, how long the vehicle takes to settle on a new velocity (first-order lag); 0 = at once.
  // With a lag, a candidate is judged from where the vehicle will be once it has settled on it,
  // so braking hard toward a neighbour no longer looks as safe as swerving.
  double lag = 0.0;
};

// When the relative path d + w t is inside a cylinder of horizontal radius r and half height h:
// (enter, exit) in seconds from now, enter > exit if never. With a `tau` the way in is earlier,
// where the modified tau of DO-365's well clear (daa.hpp) first falls to it.
std::pair<double, double> timesInside(const Vec3& d, const Vec3& w, double r, double h, double tau = 0.0);

// Reciprocal velocity obstacles (van den Berg et al., 2008) in 3-D, solved by sampling. Each
// vehicle keeps outside a cylinder around every neighbour (radius + 3 sigma (own) + 3 sigma
// (neighbour) across, height + the same 3-sigma terms above and below), so vehicles at
// different altitudes leave each other alone. Each takes half of the avoiding manoeuvre, so
// two vehicles running this pass on the same side without talking; a climb or descent is
// shared the same way only in the sense both agree on, the higher one going up. From a
// neighbour that does not give way (one landing, or an intruder that does not cooperate) it
// takes all of it, climbing (or, at a cost, descending) as well as turning. A neighbour keeps its velocity
// until `stops_in`, then holds; one with a `turn` may also curve. Returns the sampled velocity closest to `preferred` that is
// clear of every neighbour for `horizon` seconds; if none is, the one whose first conflict is
// furthest away. Straying from `held` (the velocity it chose last time while avoiding, else the
// current one) costs too, so an escape once begun is kept. Deterministic.
Vec3 avoidVelocity(const Vec3& p, const Vec3& v, const Vec3& preferred, double sigma,
                   const std::vector<Neighbour>& neighbours, const AvoidParams& params,
                   const Vec3& held = Vec3::Constant(std::numeric_limits<double>::quiet_NaN()));

}  // namespace kestrel
