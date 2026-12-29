#pragma once

#include <array>
#include <vector>

#include "kestrel/math.hpp"

namespace kestrel {

// A minimum-snap trajectory (Mellinger and Kumar, 2011) through waypoints: one 7th-order
// polynomial per leg. With only positions fixed at the waypoints, the snap-optimal path is
// continuous up to its 6th derivative there, which makes it one linear solve, not a QP.
// It starts from the given velocity and ends at rest. Corners sharper than 45 degrees are
// taken from rest (velocity, acceleration and jerk zero there), since flying through one at
// speed swings as wide as the turn radius; gentler corners are flown through. Leg times come
// from a trapezoidal speed profile at `speed` and `accel`, and the whole is then slowed
// uniformly, never sped up, until its peak speed and acceleration are within 10 % of those.
// Long legs are cut into pieces of up to 50 m so that the trajectory can hold its cruise.
class MinSnapTrajectory {
 public:
  struct Sample {
    Vec3 p = Vec3::Zero();
    Vec3 v = Vec3::Zero();
    Vec3 a = Vec3::Zero();
  };

  MinSnapTrajectory() = default;
  static constexpr double kShortestLeg = 0.5;  // m
  // `points[0]` is the start. A point nearer than kShortestLeg to the one before is passed with that one, and
  // two at least must be left.
  MinSnapTrajectory(const std::vector<Vec3>& points, const Vec3& start_velocity, double speed, double accel);

  bool empty() const { return legs_.empty(); }
  double duration() const { return empty() ? 0.0 : start_.back() * scale_; }
  // When it passes points[i].
  double timeAt(std::size_t i) const { return start_[index_[i]] * scale_; }
  Sample at(double t) const;

 private:
  using Coeffs = Eigen::Matrix<double, 8, 3>;  // per leg, in normalised time tau in [0, 1]
  std::vector<Coeffs> legs_;
  std::vector<double> T_;      // piece durations, s, before scaling
  std::vector<std::size_t> index_;  // the piece boundary each input point is
  std::vector<double> start_;  // time each leg starts, plus the end
  double scale_ = 1.0;         // time stretch applied after the solve
  Sample raw(double t) const;  // unscaled
  void solve(const std::vector<Vec3>& points, const Vec3& start_velocity, const std::vector<char>& stop);
  void solve(const std::vector<Vec3>& points, const Vec3& start_velocity, int from, int to);  // between two stops
};

// Uniform cubic B-spline ground-truth generator (OpenVINS simulator style) with analytic
// position, velocity, acceleration and jerk for isolating estimator math from control noise.
class CubicBSpline3 {
 public:
  struct Sample {
    Vec3 p = Vec3::Zero(), v = Vec3::Zero(), a = Vec3::Zero(), j = Vec3::Zero();
  };
  CubicBSpline3(std::vector<Vec3> control_points, double knot_dt);
  double duration() const { return knot_dt_ * static_cast<double>(pts_.size() - 3); }
  Sample at(double t) const;

 private:
  std::vector<Vec3> pts_;
  double knot_dt_ = 1.0;
};

}  // namespace kestrel
