#pragma once

#include <array>
#include <cstdint>
#include <string>
#include <vector>

#include "kestrel/nav.hpp"
#include "kestrel/perception.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

using Vec4 = Eigen::Matrix<double, 4, 1>;
using Mat4 = Eigen::Matrix<double, 4, 4>;

// Straight roads across an area every `spacing` metres, north-south and east-west, crossing at
// junctions (scenario key road_spacing). A spacing of 0 is no roads.
struct RoadGrid {
  std::array<double, 4> area{};  // north0 east0 north1 east1
  double spacing = 0.0;
  bool enabled() const { return spacing > 0.0; }
  int rows() const;  // junctions along north
  int cols() const;  // junctions along east
  Vec2 junction(int row, int col) const;
  // The nearest point on any road, and that road's direction (north or east, unit).
  Vec2 nearest(const Vec2& p, Vec2* along = nullptr) const;
  double toJunction(const Vec2& p) const;  // m to the nearest junction
};

// Ground vehicles driving at a steady speed: between random points of an area, or with roads,
// along them from junction to junction, turning at random (never straight back unless the road ends).
class GroundTraffic {
 public:
  GroundTraffic(int count, const std::array<double, 4>& area, double speed, std::uint64_t seed, double road_spacing = 0.0);
  void step(double dt);
  const std::vector<Vec2>& positions() const { return p_; }
  void place(std::size_t i, const Vec2& p) { p_[i] = p; }  // moved from outside; it drives on toward its goal from there

 private:
  Vec2 randomPoint();
  void nextJunction(std::size_t i);
  std::array<double, 4> area_;
  RoadGrid roads_;
  std::vector<std::array<int, 2>> at_, from_;  // with roads: the junction each is heading for, and the one it left
  double speed_;
  Rng rng_;
  std::vector<Vec2> p_, v_, goal_;
};

// Kalman filter for one ground vehicle: state (north, east, v_north, v_east). The velocity
// decays toward zero over kVelocityTau, so a track left unseen does not coast off in a
// straight line (vehicles turn), and its mean is kept inside the area vehicles drive in.
struct TargetTrack {
  Vec4 x = Vec4::Zero();
  Mat4 P = Mat4::Identity();
  double t = 0.0;          // time the state refers to
  double last_seen = -1e9;  // time of the last detection

  void predictTo(double now, double accel_sigma);
  void update(const Vec2& z, const Mat2& R);
  Mat2 positionCov() const { return P.topLeftCorner<2, 2>(); }
  void clampTo(const std::array<double, 4>& area);
  // Position covariance `dt` seconds from now, without changing the track.
  Mat2 positionCovAfter(double dt, double accel_sigma) const;
};

// How the vehicle tracker associates and predicts.
struct TrackerOptions {
  // gnn: global nearest neighbour, one hard pairing per frame. jpda: joint probabilistic data
  // association, every track updated by every detection in its gate, weighted by the
  // probability of each joint assignment of this frame's detections.
  std::string association = "gnn";
  double detect_prob = 0.85;       // JPDA: chance a vehicle in view is detected
  const RoadGrid* roads = nullptr;  // road-constrained prediction: tracks kept on the road they are on
};

// One camera frame for the vehicle tracks. Detections carry no identity: every track is
// predicted to `now`, and each takes the detection global nearest neighbour pairs with it inside
// a 99 % gate (nearestNeighbour in perception.hpp), or with JPDA a probability-weighted mix of
// the detections in its gate. A detection that fits no track is dropped: the vehicles are all
// cued, so it is clutter.
void updateTracks(std::vector<TargetTrack>& tracks, const std::vector<Detection>& detections, double now,
                  double accel_sigma, const TrackerOptions& options = {});
// Road-constrained prediction: a track sure where it is (position sigma under a quarter of the
// spacing) and clear of junctions (no turn possible within 2 sigma along the road) is moved onto
// its road, with a cross-road sigma of half a road's width, and its velocity turned along it.
void constrainToRoad(TargetTrack& track, const RoadGrid& roads);

// Information a look would add to a track whose position covariance is P, with a sensor of
// noise sigma: 0.5 ln(det P / det P_after), in nats.
double informationGain(const Mat2& P, double sensor_sigma);

// Sensor tasking: which track each drone flies to next. "eig" scores each (drone, track) pair
// by the expected information of a visit per second spent: the gain a detection would bring
// once the drone gets there (the track's covariance grown over the flight), times the chance
// of seeing the vehicle on a short search with a camera footprint of `footprint` metres
// radius, divided by flight plus search time; a current task gets a bonus. "nearest" picks the
// closest. Pairs are taken greedily, best first, one drone per track while tracks remain.
// Returns a track index per drone (-1 for none).
std::vector<int> assignTracks(const std::vector<Vec2>& drones, const std::vector<TargetTrack>& tracks, double speed,
                              double footprint, const std::string& method, const std::vector<int>& previous);
// Chance a visit of kLookTime seconds at `speed` finds a vehicle whose position covariance is P.
double detectionChance(const Mat2& P, double footprint, double speed);

}  // namespace kestrel
