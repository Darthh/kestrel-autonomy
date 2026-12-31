#pragma once

#include <cstdint>
#include <unordered_map>
#include <vector>

#include "kestrel/buildings.hpp"

namespace kestrel {

// What the drone's own lidar has found: an occupancy grid of cubic cells, placed by the drone's
// estimate of where it is, so what it plans around lies where it would fly into it. Only cells that
// have returned an echo are kept. A space nobody has looked into counts as free: the drone flies on
// and plans again when it sees more.
class ObstacleMap {
 public:
  static constexpr double kCell = 2.0;  // m
  // m from home, all it maps. An estimate that has run away must not put a wall in another county:
  // Buildings refuses a town that stretches that far.
  static constexpr double kReach = 20000.0;

  explicit ObstacleMap(const Vec2& home) : home_(home) {}

  struct Beam {
    Vec3 end;   // NED: where it hit, or as far as it reaches
    bool echo;  // something the survey does not explain was there
  };
  // One sweep from `origin`. An echo is evidence for its cell. A beam that passes through a cell
  // is evidence against it, unless another beam of the sweep had an echo there.
  void add(const Vec3& origin, const std::vector<Beam>& sweep);
  // Whether the occupied cells differ from those of the last blocks().
  bool changed() const { return changed_; }
  // The occupied cells as upright blocks, for the route planner and the safety monitor: one for
  // each unbroken run up a column, joined with its neighbours of the same height.
  std::vector<Building> blocks();

 private:
  Vec2 home_;
  std::unordered_map<std::uint64_t, int> score_;
  // A bit for every cell that ever had an echo, by its hash. Nearly all that a beam passes through is empty air,
  // and this says so without a search. A bit may be shared, or left over: then the search decides.
  std::vector<std::uint64_t> maybe_ = std::vector<std::uint64_t>(1024);
  bool changed_ = false;
};

}  // namespace kestrel
