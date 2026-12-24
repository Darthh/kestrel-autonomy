#pragma once

#include <array>

#include "kestrel/nav.hpp"

namespace kestrel {

using Vec5 = Eigen::Matrix<double, 5, 1>;
using Mat5 = Eigen::Matrix<double, 5, 5>;

// Track of an aircraft that may turn: an interacting multiple model filter (Blom and Bar-Shalom,
// 1988) over two motions, straight flight and a coordinated turn whose rate it estimates. State:
// north, east, their velocities and the turn rate (rad/s, clockwise from above, as heading goes).
// Both models follow every look and the likelihood of each look says which one is flying it, so
// straight flight stays smooth and a turn is followed without lag. A single straight-line filter
// has to choose between the two.
class ImmTrack {
 public:
  void start(const Vec2& z, const Mat2& R, double t);  // one look: velocity and turn unknown
  void predictTo(double now);
  void update(const Vec2& z, const Mat2& R);  // a look at the time last predicted to

  double time() const { return t_; }
  double turning() const { return mu_[kTurn]; }                  // probability that it is turning
  double turnRate() const { return models_[kTurn].x(4); }        // if it is, rad/s
  Vec5 state() const;                                            // both models, weighed by probability
  Mat5 covariance() const;

 private:
  enum : std::size_t { kStraight, kTurn };
  struct Model {
    Vec5 x = Vec5::Zero();
    Mat5 P = Mat5::Identity();
  };
  std::array<Model, 2> models_;
  std::array<double, 2> mu_{0.9, 0.1};
  double t_ = 0.0;
};

}  // namespace kestrel
