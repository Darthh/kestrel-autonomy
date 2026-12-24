#include <gtest/gtest.h>

#include <cmath>

#include "kestrel/rng.hpp"
#include "kestrel/yaw_estimator.hpp"

using namespace kestrel;

namespace {

constexpr double kDeg = kPi / 180.0;

// A level drone at a heading the estimator is not told, with a tilt and IMU biases drawn from the
// covariance it is told. `accel` is its acceleration over the ground.
class Drone {
 public:
  Drone(double heading, unsigned seed) : rng_(seed), true_q_(expQuat(Vec3(0, 0, heading))), estimator_(FilterParams{}, start(), defaultStartCov()) {}

  void fly(double seconds, const Vec3& accel = Vec3::Zero()) {
    const FilterParams p;
    const Mat3 to_body = true_q_.toRotationMatrix().transpose();
    for (long end = step_ + std::lround(seconds / kDt); step_ < end;) {
      v_ += accel * kDt;
      estimator_.predict(to_body * (accel - gravityNed()) + ba_ + rng_.normal3(p.accel_noise), bg_ + rng_.normal3(p.gyro_noise), kDt);
      if (++step_ % 40 == 0) estimator_.update(gpsVelocityMeasurement(v_ + rng_.normal3(0.1), 0.1));
    }
  }
  double sigma() const { return estimator_.solution().sigma; }
  double error() const { return nav::headingBetween(estimator_.solution().x.q, true_q_); }

 private:
  static constexpr double kDt = 0.005;
  // The start handed over is off by the errors its covariance names; its heading is always north.
  NavState start() {
    const VecN sd = defaultStartCov().diagonal().cwiseSqrt();
    NavState x;
    x.q = expQuat(Vec3(rng_.normal(sd(idx::TH)), rng_.normal(sd(idx::TH + 1)), 0));
    ba_ = rng_.normal3(sd(idx::BA));
    bg_ = rng_.normal3(sd(idx::BG));
    return x;
  }

  Rng rng_;
  Vec3 ba_, bg_, v_ = Vec3::Zero();
  Quat true_q_;
  YawEstimator estimator_;
  long step_ = 0;
};

}  // namespace

TEST(YawEstimator, FindsAnyHeadingAndIsHonestAboutIt) {
  double sum = 0;
  constexpr int kFlights = 72;
  for (int i = 0; i < kFlights; ++i) {
    Drone drone(i * 5.0 * kDeg, static_cast<unsigned>(i) + 1);
    drone.fly(5.0);
    drone.fly(4.0, Vec3(2.0, 0, 0));  // a normal departure: 8 m/s in 4 s
    drone.fly(2.0, Vec3(0, 2.0, 0));
    EXPECT_LT(drone.sigma(), 3.0 * kDeg) << i * 5;
    EXPECT_LT(std::abs(drone.error()), 4.0 * drone.sigma()) << i * 5;
    sum += sq(drone.error() / drone.sigma());
  }
  // The mean squared error over its variance is 1 for an honest filter, give or take 0.17 over 72 flights.
  EXPECT_GT(sum / kFlights, 0.5);
  EXPECT_LT(sum / kFlights, 1.5);
}

TEST(YawEstimator, ClaimsNoHeadingInHoverHoweverLong) {
  // Noise alone would talk it into one, and into biases that spoil the search once the drone leaves.
  for (int i = 0; i < 12; ++i) {
    Drone drone(i * 30.0 * kDeg, static_cast<unsigned>(i) + 1);
    if (i % 2 == 1) {  // found once, and lost again to the gyro's drift
      drone.fly(4.0, Vec3(2.0, 0, 0));
      drone.fly(4.0, Vec3(-2.0, 0, 0));
      EXPECT_LT(drone.sigma(), 3.0 * kDeg);
    }
    drone.fly(120.0);
    for (int s = 0; s < 6; ++s) {
      drone.fly(10.0);
      EXPECT_GT(drone.sigma(), 30.0 * kDeg) << i * 30 << " deg after " << 120 + (s + 1) * 10 << " s";
    }
    drone.fly(4.0, Vec3(2.0, 0, 0));
    drone.fly(2.0, Vec3(0, 2.0, 0));
    EXPECT_LT(drone.sigma(), 3.0 * kDeg) << i * 30;
    EXPECT_LT(std::abs(drone.error()), 4.0 * drone.sigma()) << i * 30;
  }
}
