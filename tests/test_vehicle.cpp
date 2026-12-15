#include <gtest/gtest.h>

#include <cmath>

#include "kestrel/vehicle.hpp"

using namespace kestrel;

TEST(Battery, AWarmPackGivesUpEveryPercentItIsCharged) {
  Battery b;
  for (int k = 0; k < 1000; ++k) b.step(0.10, 0.1);  // 100 s of hover
  EXPECT_NEAR(b.usable(), 90.0, 1e-9);
  EXPECT_GT(b.temperature(), 20.0);  // I^2 R heating
  EXPECT_LT(b.voltage(0.20), b.voltage(0.10));  // sags more under more load
  EXPECT_LT(b.voltage(0.10), b.voltage(0.0));
}

TEST(Battery, AColdPackLocksChargeAwayUntilItWarms) {
  BatterySpec cold;
  cold.ambient = -10.0;
  Battery b(cold);
  const double at_start = b.usable();
  EXPECT_LT(at_start, 80.0);  // less capacity, and the hover sag reaches the cut-off sooner
  for (int k = 0; k < 3000; ++k) b.step(0.10, 0.1);  // 300 s of hover heats it
  EXPECT_GT(b.temperature(), 0.0);
  EXPECT_LT(b.charge() - b.usable(), 100.0 - at_start);  // less locked away than at take-off
}

namespace {

struct Rig {
  explicit Rig(double thrust_to_weight, double motor_tau) : rng(1), v(SensorSpec{}, WindSpec{0.0, 270.0, 0.0, 20.0}, flat, rng) {
    v.setMotors(thrust_to_weight, motor_tau);
  }
  void fly(const Vec3& accel, double seconds) {
    for (int k = 0; k < std::lround(seconds / 0.005); ++k) v.step(accel, 0.005);
  }
  Terrain flat;
  Rng rng;
  Vehicle v;
};

}  // namespace

TEST(Vehicle, RunsOutOfThrustSidewaysBeforeItGivesUpHeight) {
  Rig weak(1.5, 0.0), strong(10.0, 0.0);
  for (Rig* r : {&weak, &strong}) {
    r->fly(Vec3(0, 0, -2), 3.0);
    r->fly(Vec3(15, 0, -3), 1.0);  // climb and accelerate hard at once
  }
  EXPECT_GT(strong.v.truth().a.x(), 14.0);
  EXPECT_LT(weak.v.truth().a.x(), 7.5);  // sqrt(1.5^2 - 1.3^2) g is all that is left, less drag
  EXPECT_NEAR(weak.v.truth().a.z(), -3.0, 0.3);  // the climb is kept
}

TEST(Vehicle, MotorLagSlowsTheResponse) {
  Rig instant(2.0, 0.0), slow(2.0, 0.1);
  instant.fly(Vec3(0, 0, -3), 0.1);
  slow.fly(Vec3(0, 0, -3), 0.1);
  EXPECT_LT(instant.v.truth().a.z(), slow.v.truth().a.z() - 0.2);
}
