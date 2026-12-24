#pragma once

#include <array>

#include "kestrel/deep_ptr.hpp"
#include "kestrel/nav_filter.hpp"

namespace kestrel {

// Which way the drone points, without a compass: from the IMU and GPS velocity alone. The IMU feels
// an acceleration in the body frame and GPS sees it in the world frame, and the angle between the
// two is the heading. Several filters start at headings all round the circle, each is weighted by how
// well it explains the GPS velocity, and the wrong ones lose once the drone has accelerated. This is
// a Gaussian-sum filter (Alspach and Sorenson 1972), the idea behind PX4's EKF-GSF. Its members are
// Kestrel's own ESKF, so tilt and IMU biases are estimated along with the heading.
class YawEstimator {
 public:
  static constexpr Scalar kFound = 5.0 * kPi / 180.0;  // the heading counts as found once its 1-sigma is below this

  // Starts from x0 and P0 with their heading thrown away: only the tilt has to be known.
  YawEstimator(const FilterParams& params, const NavState& x0, const MatN& P0);

  void predict(const Vec3& accel, const Vec3& gyro, Scalar dt);
  // Returns how well the bank foresaw it: nav::logLikelihood, averaged over the members by weight.
  Scalar update(const Measurement& gps_velocity);

  // The likeliest member's whole solution. Its covariance also covers how far the other members'
  // headings lie from its own, so it is honest while they still disagree.
  struct Solution {
    NavState x;
    MatN P;
    Scalar sigma = 0;  // rad, 1-sigma of the heading
  };
  Solution solution() const;

 private:
  static constexpr std::size_t kMembers = 5;
  static constexpr Scalar kSpacing = 2.0 * kPi / kMembers;
  static constexpr Scalar kPatience = 10.0;  // s

  void spread();  // headings evenly round the circle and equally likely, the rest as the likeliest has it
  std::size_t likeliest() const;

  std::array<DeepPtr<NavFilter>, kMembers> bank_;
  std::array<Scalar, kMembers> log_weight_{};
  Scalar age_ = 0;  // s since the last look at whether the heading is found
};

namespace nav {
// Heading as a turn about the vertical, which is defined at any attitude, a tail-sitter's nose-up
// hover included: that of a relative to b, and a filter's 1-sigma of its own.
Scalar headingBetween(const Quat& a, const Quat& b);
Scalar headingSigma(const NavState& x, const MatN& cov);
void widenHeading(const NavState& x, MatN& cov, Scalar variance);
// How well a filter foresees a GPS velocity, up to a constant.
Scalar logLikelihood(const NavFilter& f, const Measurement& gps_velocity);
}  // namespace nav

}  // namespace kestrel
