#pragma once

#include <cstdint>
#include <optional>
#include <unordered_map>
#include <vector>

#include "kestrel/nav.hpp"

namespace kestrel {

// One turn of a spinning lidar: `rows` beams, one above the other, fired in `echoes.size() / rows` columns
// round the drone. Column by column, in the body frame at the end of the turn; NaN where nothing came back.
struct LidarTurn {
  int rows = 1;
  std::vector<Vec3> echoes;
};

// How a drone moved between two turns of its spinning lidar, found by laying each turn's echoes over
// those of the last few seconds. The idea is that of FAST-LIO2 and VoxelMap (planes in cubic cells,
// matched point to plane); no code of either is used.
//
// A turn can be too plain to show every direction: along a bare tunnel, or over a flat field, nothing
// changes as the drone flies. Range noise tilts the planes a little, which then seems to show something.
// So a direction counts as seen only if the planes facing it say far more than their own noise would, and a
// path counts as known only if both its ends were seen: the first wall after a blind stretch sets right
// all that went wrong on the way, which is not how far the drone flew since the last turn.
class LidarOdometry {
 public:
  struct Motion {
    Vec3 path = Vec3::Zero();  // m, since the last turn, in the body frame of then
    Mat3 cov = Mat3::Zero();   // m^2, about kUnseen^2 along a direction that the two turns do not show
    int unseen = 0;            // how many of the three directions they do not show
    int matched = 0;           // echoes that lay on a known plane
  };

  explicit LidarOdometry(double range_sigma) : sigma_(range_sigma) {}

  // `turned` and `moved` are what the drone thinks happened since the last turn: its rotation, and its path in the body frame of then. Along a direction
  // that is not shown, the path is `moved`.
  // Nothing on the first turns, or when too little fits, after which it starts afresh.
  std::optional<Motion> add(const LidarTurn& turn, const Mat3& turned, const Vec3& moved);

  static constexpr double kUnseen = 20.0;  // m

 private:
  struct Cell {
    int n = 0, last_turn = 0;
    Vec3 mean = Vec3::Zero();
    Mat3 scatter = Mat3::Zero();  // sum of outer products about the mean
    bool plane = false;
    Vec3 normal = Vec3::UnitZ();
    double off = 0.0;             // m^2, variance of its echoes off the plane
    double tilt = 0.0;            // rad^2, variance of the normal, per axis
  };
  // An echo, and which way the surface around it faces. Next to the corner of a shelf its front and its side
  // share a cell, and an echo of the one laid on the other would look like motion.
  struct Echo {
    Vec3 at = Vec3::Zero(), facing = Vec3::Zero();  // body frame; facing is zero if its neighbours do not tell
  };
  static std::vector<Echo> look(const LidarTurn& turn);
  bool lies(const Echo& echo, const Cell& cell) const;  // the same way as the plane of the cell
  void insert(const std::vector<Echo>& echoes);

  double sigma_;
  std::unordered_map<std::uint64_t, Cell> cells_;
  Mat3 R_ = Mat3::Identity();  // the pose at the last turn, from where it began
  Vec3 p_ = Vec3::Zero();
  Mat3 p_cov_ = sq(kUnseen) * Mat3::Identity();  // m^2, how well the last turn was matched
  int turn_ = 0;
};

}  // namespace kestrel
