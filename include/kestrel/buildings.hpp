#pragma once

#include <cstddef>
#include <utility>
#include <vector>

#include "kestrel/nav.hpp"

namespace kestrel {

// One upright part of a building, a boat or a bridge deck: a footprint between two heights.
struct Building {
  std::vector<Vec2> ring;         // north, east corners in order, not repeated
  double base = 0.0, top = 0.0;   // m up from the launch datum
};

// Metres from a point to a footprint, 0 inside it.
double footprintDistance(const Building& building, const Vec2& p);

// Buildings around a flight, on an index grid so that a query looks only at the few nearby.
class Buildings {
 public:
  explicit Buildings(std::vector<Building> list);  // throws std::invalid_argument on a bad shape

  // The highest roof over a point, or -infinity in the open.
  double roof(double north, double east) const;
  // The highest roof with a footprint closer than `radius` to a point, or -infinity.
  double roofWithin(const Vec2& p, double radius) const;
  // Distance from p (NED) to the closest wall, roof or underside, 0 inside; `radius` if none is closer.
  double clearance(const Vec3& p, double radius) const;
  // Distance over the ground from a point to the nearest footprint at any height, 0 inside; `radius` if none is closer.
  double room(const Vec2& p, double radius) const;
  // Whether a body of this radius at p touches a building.
  bool touches(const Vec3& p, double radius) const { return clearance(p, radius) < radius; }
  // Distance along the unit ray to the first wall or roof, or NaN within max_range.
  double raycast(const Vec3& origin, const Vec3& dir, double max_range) const;
  // Whether a building stands between two points (NED).
  bool between(const Vec3& a, const Vec3& b) const;

  const std::vector<Building>& list() const { return list_; }

 private:
  std::pair<int, int> cellOf(double north, double east) const;
  const std::vector<int>* at(int i, int j) const;
  template <class F>
  void eachWithin(const Vec2& p, double radius, F visit) const;  // may visit one twice

  struct Box {
    Vec2 low, high;  // round a footprint, a hair wider
  };

  std::vector<Building> list_;
  std::vector<Box> boxes_;  // of each, side by side: most queries need no more to pass a building over
  std::vector<std::vector<int>> cells_;
  Vec2 low_ = Vec2::Zero();
  int rows_ = 0, cols_ = 0;
};

}  // namespace kestrel
