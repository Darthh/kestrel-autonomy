#include <gtest/gtest.h>

#include "kestrel/fdi.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/rotor.hpp"

using namespace kestrel;

namespace {

// Hovers a rotorcraft with IMU noise; rotor `fail` (if >= 0) stops silently at 2 s. Returns
// the rotor the detector isolated (-1 if none) and when.
std::pair<int, double> fly(int rotors, int fail, bool armed = true, double seconds = 4.0) {
  RotorSpec spec;
  spec.rotors = rotors;
  spec.thrust_to_weight = 3.0;
  Rotorcraft rc(spec);
  rc.settle(0.0);
  const double dt = 0.005;
  MotorFdi fdi(spec, 1.0, dt);
  Rng rng(7);
  for (int k = 0; k * dt < seconds; ++k) {
    const double t = k * dt;
    if (fail >= 0 && k == static_cast<int>(2.0 / dt)) rc.failRotor(fail, 0.0, false);
    // A gentle weave, so the residual is tested with the inner loops working.
    rc.step(Vec3(0.5 * std::sin(t), 0.5 * std::cos(1.3 * t), -kGravity), 0.3 * t, 1.0, 1.0, dt);
    const Vec3 gyro = rc.rates() + rng.normal3(0.002);
    const Vec3 accel = rc.attitude().transpose() * rc.thrust() + rng.normal3(0.05);
    if (fdi.update(gyro, accel, rc.modelThrust(), armed)) return {fdi.isolated(), t};
  }
  return {-1, 0.0};
}

}  // namespace

TEST(Fdi, UnreportedFailureLeavesTheMixerUnawareUntilReported) {
  Rotorcraft rc;
  rc.failRotor(1, 0.0, false);
  EXPECT_FALSE(rc.yawLost());
  rc.reportRotor(1, 0.0);
  EXPECT_TRUE(rc.yawLost());
}

TEST(Fdi, HealthyHoverRaisesNoAlarm) {
  EXPECT_EQ(fly(4, -1).first, -1);
  EXPECT_EQ(fly(6, -1).first, -1);
}

TEST(Fdi, IsolatesEachRotorOfAQuadAndAHexQuickly) {
  for (const int n : {4, 6}) {
    for (int i = 0; i < n; ++i) {
      const auto [rotor, t] = fly(n, i);
      EXPECT_EQ(rotor, i) << n << " rotors";
      EXPECT_GT(t, 2.0);
      EXPECT_LT(t, 2.15) << n << " rotors, rotor " << i;
    }
  }
}

TEST(Fdi, StaysQuietWhileDisarmed) { EXPECT_EQ(fly(4, 2, false).first, -1); }
