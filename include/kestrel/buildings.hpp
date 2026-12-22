#pragma once

#include <cstddef>
#include <utility>
#include <vector>

#include "kestrel/nav.hpp"
#include "kestrel/planner.hpp"

namespace kestrel {

// One upright part of a building, a boat or a bridge deck: a footprint between two heights.
struct Building {
  std::vector<Vec2> ring;         // north, east corners in order, not repeated
  double base = 0.0, top = 0.0;   // m up from the launch datum
};

// Buildings around a flight, on an index grid so that a query looks only at the few nearby.
class Buildings {
 public:
  explicit Buildings(std::vector<Building> list);  // throws std::invalid_argument on a bad shape

  // The highest roof over a point, or -infinity in the open.
  double roof(double north, double east) const;
  // Whether a body of this radius at p (NED) touches a wall, a roof or an underside.
  bool touches(const Vec3& p, double radius) const;
  // Distance along the unit ray to the first wall or roof, or NaN within max_range.
  double raycast(const Vec3& origin, const Vec3& dir, double max_range) const;
  // Whether a building stands between two points (NED).
  bool between(const Vec3& a, const Vec3& b) const;
  // Circles around every building within `clearance` above or below a flight level, for the planner
  // and the safety monitor: one round a compact footprint, a row of them along a long one.
  std::vector<Zone> keepOuts(double level, double clearance) const;

  std::size_t size() const { return list_.size(); }

 private:
  std::pair<int, int> cellOf(double north, double east) const;
  const std::vector<int>* at(int i, int j) const;

  std::vector<Building> list_;
  std::vector<std::vector<int>> cells_;
  Vec2 low_ = Vec2::Zero();
  int rows_ = 0, cols_ = 0;
};

}  // namespace kestrel
