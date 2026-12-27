#include <gtest/gtest.h>

#include <cmath>

#include "kestrel/aero.hpp"
#include "kestrel/rotor.hpp"

using namespace kestrel;

namespace {

// Hovers for `seconds` asking for straight-up thrust; returns the worst tilt (rad) over the
// last half and the mean vertical thrust there (m/s^2, up positive).
std::pair<double, double> hover(Rotorcraft& rc, double seconds, double yaw = 0.0) {
  const double dt = 0.005;
  const int steps = static_cast<int>(seconds / dt);
  double worst = 0.0, lift = 0.0;
  int n = 0;
  for (int k = 0; k < steps; ++k) {
    rc.step(Vec3(0.0, 0.0, -kGravity), yaw, 1.0, 1.0, dt);
    if (k >= steps / 2) {
      worst = std::max(worst, std::acos(std::clamp(rc.attitude().col(2).z(), -1.0, 1.0)));
      lift += -rc.thrust().z();
      ++n;
    }
  }
  return {worst, lift / n};
}

}  // namespace

TEST(Rotor, HealthyQuadHoversLevelAndTurnsToItsHeading) {
  Rotorcraft rc;
  rc.settle(0.0);
  const auto [tilt, lift] = hover(rc, 6.0, 1.0);
  EXPECT_LT(tilt, 0.01);
  EXPECT_NEAR(lift, kGravity, 0.05);
  EXPECT_NEAR(yawOf(rc.attitude()), 1.0, 0.02);
}

TEST(Rotor, MixerGivesTheWrenchWhenItFitsAndGivesUpYawFirst) {
  Rotorcraft rc;
  const double weight = 1.5 * kGravity;
  double total = 0.0;
  Vec3 torque;
  rc.wrench(rc.allocate(weight, Vec3(0.2, -0.1, 0.05)), total, torque);
  EXPECT_NEAR(total, weight, 1e-9);
  EXPECT_LT((torque - Vec3(0.2, -0.1, 0.05)).norm(), 1e-9);
  // Far more yaw than the rotors can give: thrust, roll and pitch are kept, yaw is cut.
  rc.wrench(rc.allocate(weight, Vec3(0.3, 0.0, 5.0)), total, torque);
  EXPECT_NEAR(total, weight, 1e-9);
  EXPECT_NEAR(torque.x(), 0.3, 1e-9);
  EXPECT_GT(torque.z(), 0.0);
  EXPECT_LT(torque.z(), 1.0);
  for (const double t : rc.allocate(weight, Vec3(0.3, 0.0, 5.0))) {
    EXPECT_GE(t, 0.0);
    EXPECT_LE(t, rc.maxRotorThrust() + 1e-12);
  }
}

TEST(Rotor, HexKeepsFlyingAndHoldsHeadingWithARotorOut) {
  RotorSpec spec;
  spec.rotors = 6;
  Rotorcraft rc(spec);
  rc.settle(0.0);
  hover(rc, 2.0);
  rc.failRotor(0, 0.0);
  EXPECT_FALSE(rc.yawLost());
  const auto [tilt, lift] = hover(rc, 8.0);
  EXPECT_LT(tilt, 0.05);
  EXPECT_NEAR(lift, kGravity, 0.1);
  EXPECT_LT(std::abs(yawOf(rc.attitude())), 0.3);
}

TEST(Rotor, QuadWithARotorOutSpinsButKeepsItsThrustUp) {
  RotorSpec spec;
  spec.thrust_to_weight = 3.0;
  Rotorcraft rc(spec);
  rc.settle(0.0);
  hover(rc, 2.0);
  rc.failRotor(1, 0.0);
  EXPECT_TRUE(rc.yawLost());
  const auto [tilt, lift] = hover(rc, 10.0);
  EXPECT_GT(std::abs(rc.rates().z()), 5.0);  // spinning
  EXPECT_LT(tilt, 0.3);
  EXPECT_NEAR(lift, kGravity, 0.5);
}

TEST(Rotor, DirectThrottlesHoverAndTorqueAsTheLayoutSays) {
  Rotorcraft rc;
  rc.settle(0.0);
  // Thrust-to-weight 2: half throttle on every rotor holds the weight, with no torque.
  for (int k = 0; k < 100; ++k) rc.stepRotors({0.5, 0.5, 0.5, 0.5}, 1.0, 1.0, 0.005);
  EXPECT_NEAR(-rc.thrust().z(), kGravity, 1e-3);  // after the motor lag
  EXPECT_LT(rc.rates().norm(), 1e-9);
  // More on rotor 0, front right and counter-clockwise: roll left, nose up, yaw right.
  for (int k = 0; k < 20; ++k) rc.stepRotors({0.6, 0.5, 0.5, 0.5}, 1.0, 1.0, 0.005);
  EXPECT_LT(rc.rates().x(), -0.1);
  EXPECT_GT(rc.rates().y(), 0.1);
  EXPECT_GT(rc.rates().z(), 0.0);
  // Out-of-range and non-finite commands are clamped.
  Rotorcraft other;
  other.settle(0.0);
  for (int k = 0; k < 100; ++k) other.stepRotors({2.0, -1.0, std::nan(""), 1.0}, 1.0, 1.0, 0.005);
  EXPECT_NEAR(other.rotorThrust()[0], other.maxRotorThrust(), 1e-3);
  EXPECT_NEAR(other.rotorThrust()[1], 0.0, 1e-12);
  EXPECT_NEAR(other.rotorThrust()[2], 0.0, 1e-12);
}

TEST(Propeller, ClimbTakesThrustAwayAndForwardFlightGivesSome) {
  const Propeller p;
  EXPECT_NEAR(p.thrustRatio(0.0, 0.0), 1.0, 1e-9);
  // The momentum balance holds wherever it stops: inflow = axial + ct / (2 sqrt(mu^2 + inflow^2)).
  const double hover = std::sqrt(0.5 * p.ct), pitch = 2.0 * p.ct / p.lift + 0.5 * hover;
  double before = 2.0;
  for (double axial = -0.08; axial <= 0.121; axial += 0.02) {
    const double ratio = p.thrustRatio(axial, 0.0);
    EXPECT_LT(ratio, before) << "faster climb, less thrust: " << axial;
    before = ratio;
    const double inflow = 2.0 * (pitch - 2.0 * ratio * p.ct / p.lift);
    EXPECT_NEAR(inflow, axial + ratio * p.ct / (2.0 * inflow), 1e-6) << axial;
  }
  EXPECT_NEAR(p.thrustRatio(0.04, 0.0), 0.83, 0.02);  // 3 m/s up with 73 m/s tips
  EXPECT_GT(p.thrustRatio(0.0, 0.14), 1.2);           // 10 m/s across
  EXPECT_GE(p.thrustRatio(1.0, 0.0), 0.0);            // blown through far faster than its pitch
  EXPECT_TRUE(std::isfinite(p.thrustRatio(-1.0, 2.0)));
}

TEST(RotorAero, StillAirGivesTheSameHoverAndWindPushesTheAirframe) {
  RotorSpec spec;
  spec.aero = true;
  Rotorcraft rc(spec);
  rc.settle(0.0);
  EXPECT_NEAR(hover(rc, 4.0).second, kGravity, 0.05);
  // 10 m/s of air from the nose: rotor drag plus the airframe's own, backwards, and the attitude held against its moment.
  rc.setAir(Vec3(10.0, 0.0, 0.0), Rotorcraft::kSeaLevelDensity, 1.0);
  const double tilt = hover(rc, 6.0).first;
  const double airframe = 0.5 * 1.225 * spec.body_cda.x() * 100.0 / spec.mass;
  EXPECT_NEAR(rc.thrust().x(), -(spec.drag_k * 10.0 + airframe), 0.2);
  EXPECT_LT(tilt, 0.005);
  EXPECT_GT(-rc.thrust().z(), 1.15 * kGravity);  // translational lift, which the caller has to allow for
}

TEST(Propeller, PowerGoesIntoTheAirAndTheBlades) {
  const Propeller p;
  EXPECT_NEAR(p.powerRatio(0.0, 0.0, 0.65), 1.0, 1e-6);
  EXPECT_LT(p.powerRatio(0.0, 0.1, 0.65) / p.thrustRatio(0.0, 0.1), 0.85);  // moving, the same thrust costs less
  EXPECT_GT(p.powerRatio(0.04, 0.0, 0.65) / p.thrustRatio(0.04, 0.0), 1.2);  // climbing, more
  EXPECT_GE(p.powerRatio(-1.0, 0.0, 0.65), 0.0);
}

TEST(RotorAero, SteadyFlightLeansAndDrawsWhatLevelFlightSays) {
  RotorSpec spec;
  spec.aero = true;
  spec.merit = 0.65;
  spec.thrust_to_weight = 3.0;
  EXPECT_NEAR(levelFlight(spec, 0.0).tilt, 0.0, 1e-9);
  EXPECT_NEAR(levelFlight(spec, 0.0).power, 1.0, 1e-6);
  EXPECT_LT(levelFlight(spec, 6.0).power, 0.97);  // the airspeed's help with the lift, before drag takes over
  EXPECT_GT(levelFlight(spec, 18.0).power, 1.3);
  for (const double speed : {6.0, 12.0}) {
    Rotorcraft rc(spec);
    rc.settle(0.0);
    Vec3 v(speed, 0.0, 0.0), ask(0.0, 0.0, -kGravity);
    for (int k = 0; k < 4000; ++k) {  // hold the speed and the height
      rc.setAir(v, Rotorcraft::kSeaLevelDensity, 1.0);
      rc.step(ask, 0.0, 1.0, 1.0, 0.005);
      const Vec3 a = rc.thrust() + gravityNed();
      v += a * 0.005;
      ask -= 0.02 * (a + 2.0 * (v - Vec3(speed, 0.0, 0.0)));
    }
    const LevelFlight steady = levelFlight(spec, speed);
    EXPECT_NEAR(v.x(), speed, 0.05);
    EXPECT_NEAR(std::acos(rc.attitude().col(2).z()), steady.tilt, 0.01) << speed;
    EXPECT_NEAR(rc.power(), steady.power, 0.01 * steady.power) << speed;
  }
}

TEST(RotorAero, RotorPysRotorsGiveWhatItsEquationsSay) {
  RotorSpec spec;
  spec.aero = spec.rotorpy = true;
  spec.body_cda.setZero();
  spec.climb_k = 0.3;
  spec.glide_k = 0.01;
  spec.motor_tau = 0.1;
  Rotorcraft rc(spec);
  rc.settle(0.0);
  const std::vector<double> half(4, 1.0 / spec.thrust_to_weight);
  for (int k = 0; k < 600; ++k) rc.stepRotors(half, 1.0, 1.0, 0.005);
  EXPECT_NEAR(-rc.thrust().z(), kGravity, 1e-6);
  // Level, climbing at 2 m/s and moving at 3 m/s: k_z takes 0.3 x 2 away, k_h gives 0.01 x 9, k_d drags 0.16 x 3.
  rc.setAir(Vec3(3.0, 0.0, -2.0), Rotorcraft::kSeaLevelDensity, 1.0);
  rc.stepRotors(half, 1.0, 1.0, 1e-6);
  EXPECT_NEAR(-rc.thrust().z(), kGravity - 0.6 + 0.09, 1e-4);
  EXPECT_NEAR(rc.thrust().x(), -spec.drag_k * 3.0, 1e-4);
  EXPECT_EQ(rc.momentumPerRootNewton(), 0.0);
  // The motors lag in speed: one time constant after full throttle, rotor speed has 1/e of the way to go.
  Rotorcraft up(spec);
  up.settle(0.0);
  for (int k = 0; k < 1000; ++k) up.stepRotors({1.0, 1.0, 1.0, 1.0}, 1.0, 1.0, 1e-4);
  EXPECT_NEAR(std::sqrt(up.rotorThrust()[0] / up.maxRotorThrust()), 1.0 - std::exp(-1.0), 1e-3);
}

TEST(RotorAero, ALowBatteryCapsTheThrust) {
  RotorSpec spec;
  spec.aero = true;
  Rotorcraft rc(spec);
  rc.settle(0.0);
  rc.setAir(Vec3::Zero(), Rotorcraft::kSeaLevelDensity, 0.75);
  for (int k = 0; k < 200; ++k) rc.stepRotors({1.0, 1.0, 1.0, 1.0}, 1.0, 1.0, 0.005);
  EXPECT_NEAR(-rc.thrust().z(), 0.75 * spec.thrust_to_weight * kGravity, 0.02);
}

TEST(Rotor, GroundEffectAndWake) {
  EXPECT_NEAR(groundEffectGain(10.0, 0.12), 1.0, 1e-3);
  EXPECT_GT(groundEffectGain(0.06, 0.12), 1.3);
  EXPECT_LE(groundEffectGain(0.0, 0.12), 1.0 / 0.75 + 1e-12);
  const RotorSpec spec;
  EXPECT_EQ(rotorWake(-1.0, 0.0, spec), 0.0);  // nothing above
  EXPECT_GT(rotorWake(2.0, 0.0, spec), rotorWake(10.0, 0.0, spec));
  EXPECT_GT(rotorWake(10.0, 0.0, spec), rotorWake(10.0, 3.0, spec));
  EXPECT_NEAR(rotorWake(2.0, 0.0, spec), 5.0, 2.0);  // about twice the induced speed, slowed
}

TEST(Aero, DrydenGustsHaveTheirStatedIntensity) {
  Rng rng(5);
  DrydenGust gust;
  const double wind20 = 8.0, height = 40.0, speed = 10.0, dt = 0.005;
  double su = 0.0, sv = 0.0, sw = 0.0;
  const int n = 4'000'000;
  for (int k = 0; k < n; ++k) {
    const Vec3 g = gust.step(wind20, height, speed, Vec3(1.0, 0.0, 0.0), dt, rng);
    su += g.x() * g.x();
    sv += g.y() * g.y();
    sw += g.z() * g.z();
  }
  EXPECT_NEAR(std::sqrt(su / n), drydenSigmaU(wind20, height), 0.1 * drydenSigmaU(wind20, height));
  EXPECT_NEAR(std::sqrt(sv / n), drydenSigmaU(wind20, height), 0.1 * drydenSigmaU(wind20, height));
  EXPECT_NEAR(std::sqrt(sw / n), drydenSigmaW(wind20), 0.1 * drydenSigmaW(wind20));
  EXPECT_GT(drydenSigmaU(wind20, height), drydenSigmaW(wind20));  // horizontal gusts are stronger low down
  EXPECT_NEAR(windShearFactor(6.096), 1.0, 1e-9);
  EXPECT_GT(windShearFactor(40.0), 1.3);
}

TEST(Aero, WingLiftsAtCruiseAndStallsWhenSlow) {
  const WingSpec spec;
  const Vec3 level(0.0, 0.0, -kGravity);  // specific force for level, unaccelerated flight
  const WingForces cruise = wingForces(spec, Vec3(18.0, 0.0, 0.0), level);
  EXPECT_FALSE(cruise.stalled);
  EXPECT_LT(cruise.lift_deficit.norm(), 1e-9);
  EXPECT_NEAR(cruise.specific_force.z(), -kGravity, 1e-9);
  EXPECT_NEAR(cruise.specific_force.x(), 0.0, 1e-9);  // thrust balances drag
  EXPECT_GT(cruise.alpha, 0.0);
  EXPECT_LT(cruise.alpha, 0.2);
  const WingForces slow = wingForces(spec, Vec3(8.0, 0.0, 0.0), level);
  EXPECT_TRUE(slow.stalled);
  EXPECT_GT(slow.lift_deficit.norm(), 4.0);  // the rotors must hold up over half the weight
  EXPECT_NEAR((slow.specific_force + slow.lift_deficit).z(), -kGravity, 1e-9);
}
