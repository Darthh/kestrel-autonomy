#pragma once
#include <vector>
#include "kestrel/terrain.hpp"

namespace kestrel {

struct Box {
  Vec3 lower, upper;  // NED metres
};

struct Hit {
  double distance;
  int object;  // -1 miss, 0 terrain, 1..N objects in declaration order
};

// Slab clipping for unit-length rays, or a swept segment expanded by a body radius.
Hit traceBoxes(const std::vector<Box>& boxes, const Vec3& origin, const Vec3& direction,
               double length, double radius = 0.0);
Hit traceScene(const Terrain& terrain, const std::vector<Box>& boxes, const Vec3& origin,
               const Vec3& direction, double length);

}  // namespace kestrel
