#pragma once

#include <limits>
#include <vector>

#include "kestrel/nav.hpp"

namespace kestrel {

// What a vehicle knows about a neighbour from its last position beacon (estimates, not truth).
struct Neighbour {
  Vec2 p = Vec2::Zero();
  Vec2 v = Vec2::Zero();
  double sigma = 0.0;  // horizontal 1-sigma of the neighbour's own estimate, m
  bool gives_way = true;  // false while it lands or flies on the wing: it will not swerve
  // s until it reaches the end of its leg and holds there (a hover leg ends in a stop)
  double stops_in = std::numeric_limits<double>::infinity();
};

struct AvoidParams {
  double radius = 12.0;    // m kept between vehicles, on top of both 3-sigma uncertainties
  double horizon = 6.0;    // s looked ahead
  double max_speed = 15.0;  // m/s
};

// Reciprocal velocity obstacles (van den Berg et al., 2008), solved by sampling. Each vehicle
// takes half of the avoiding manoeuvre, so two vehicles running this pass on the same side
// without talking; from a neighbour that does not give way it takes all of it. A neighbour
// keeps its velocity until `stops_in`, then holds. Returns the sampled velocity closest to
// `preferred` that keeps radius + 3 sigma (own) + 3 sigma (neighbour) from every neighbour for
// `horizon` seconds; if none does, the one whose first conflict is furthest away. Deterministic.
Vec2 avoidVelocity(const Vec2& p, const Vec2& v, const Vec2& preferred, double sigma,
                   const std::vector<Neighbour>& neighbours, const AvoidParams& params);

}  // namespace kestrel
