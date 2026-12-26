#include <gtest/gtest.h>

#include <cmath>
#include <stdexcept>

#include "kestrel/vehicle.hpp"

using namespace kestrel;

TEST(Vehicle, SamplingAnExtraSensorNeverChangesWindOrOtherSensors) {
  const Terrain flat;
  for (const bool dryden : {false, true}) {
    WindSpec wind;
    wind.dryden = dryden;
    Rng one(42), two(42);
    Vehicle a({}, wind, flat, one), b({}, wind, flat, two);
    for (int i = 0; i < 400; ++i) {
      if (i % 40 == 0) a.gpsPosition();
      if (i % 10 == 0) b.voVelocity();
      if (i % 8 == 0) b.laserRange();
      const auto left = a.step(Vec3(0, 0, -1), 0.005);
      const auto right = b.step(Vec3(0, 0, -1), 0.005);
      ASSERT_EQ(a.truth().wind, b.truth().wind);
      ASSERT_EQ(a.truth().p, b.truth().p);
      ASSERT_EQ(left.accel, right.accel);
      ASSERT_EQ(left.gyro, right.gyro);
      ASSERT_EQ(a.baroAltitude(), b.baroAltitude());
      ASSERT_EQ(a.magYaw(), b.magYaw());
    }
  }
}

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

namespace {

// Climbs to about 20 m, then hovers on a height-hold loop (not the mission) for `seconds`
// and returns the height lost below the hold point.
double hoverSag(bool rotor_model, const std::vector<Vec3>& above, bool ground_effect = false, double hold = 20.0) {
  Terrain flat;
  Rng rng(1);
  Vehicle v(SensorSpec{}, WindSpec{0.0, 270.0, 0.0, 20.0}, flat, rng);
  if (rotor_model) v.setRotorModel(RotorSpec{});
  v.setGroundEffect(ground_effect);
  const auto loop = [&](double seconds) {
    for (int k = 0; k < std::lround(seconds / 0.005); ++k) {
      const Vec3 a(0.0, 0.0, 1.0 * (v.truth().p.z() + hold) + 1.5 * v.truth().v.z());  // P on height, D on rate (NED)
      v.step(Vec3(0.0, 0.0, -std::clamp(a.z(), -3.0, 3.0)), 0.005);
    }
  };
  loop(30.0);
  v.setWakes(above);
  loop(5.0);
  return v.truth().p.z() + hold;
}

}  // namespace

TEST(VehiclePhysics, RotorWakeAbovePushesDownAndFadesToTheSide) {
  for (const bool rotor_model : {false, true}) {
    const double calm = hoverSag(rotor_model, {});
    const double under = hoverSag(rotor_model, {Vec3(0.0, 0.0, -25.0)});  // 5 m above
    const double beside = hoverSag(rotor_model, {Vec3(15.0, 0.0, -25.0)});
    EXPECT_NEAR(calm, 0.0, 0.05) << rotor_model;
    EXPECT_GT(under, 0.5) << rotor_model;  // the hold loop's steady sag under the wake
    EXPECT_LT(std::abs(beside), 0.1) << rotor_model;
  }
}

TEST(VehiclePhysics, GroundEffectLiftsAHoverNearTheGround) {
  for (const bool rotor_model : {false, true}) {
    // At 0.15 m the rotors make several percent more thrust: the hold settles above its point.
    EXPECT_LT(hoverSag(rotor_model, {}, true, 0.15), hoverSag(rotor_model, {}, false, 0.15) - 0.01) << rotor_model;
  }
}

TEST(VehiclePhysics, DirectRotorThrottlesLiftOffHoverAndSettleBack) {
  Rng rng(3);
  const Terrain flat;
  Vehicle v(SensorSpec{}, WindSpec{}, flat, rng);
  EXPECT_THROW(v.stepRotors({0.5, 0.5, 0.5, 0.5}, 0.004), std::logic_error);  // no rotor model yet
  v.setRotorModel(RotorSpec{});
  const std::vector<double> idle(4, 0.1), climb(4, 0.6), hover(4, 0.5);
  for (int k = 0; k < 250; ++k) v.stepRotors(idle, 0.004);
  EXPECT_TRUE(v.onGround());
  ImuSample imu{};
  for (int k = 0; k < 500; ++k) imu = v.stepRotors(climb, 0.004);
  EXPECT_FALSE(v.onGround());
  EXPECT_LT(v.truth().p.z(), -1.0);
  EXPECT_NEAR(imu.accel.z(), -0.6 * 2.0 * kGravity, 0.5);  // specific force along body -z
  const double climb_rate = v.truth().v.z();
  for (int k = 0; k < 500; ++k) v.stepRotors(hover, 0.004);
  EXPECT_NEAR(v.truth().v.z(), climb_rate, 0.1);  // thrust equals weight: the climb rate holds
  EXPECT_GT(v.truth().q.toRotationMatrix().col(2).z(), 0.999);  // level: equal throttles, no torque
  for (int k = 0; k < 2500 && !v.onGround(); ++k) v.stepRotors(idle, 0.004);
  EXPECT_TRUE(v.onGround());
}
