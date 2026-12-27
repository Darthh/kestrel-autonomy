#include <gtest/gtest.h>

#include <cmath>
#include <vector>

#include "kestrel/rollout.hpp"

using namespace kestrel;

namespace {
RotorSpec airframe() {
  RotorSpec spec;
  spec.aero = true;
  return spec;
}

// Shaft speed (rad/s) at which one rotor of `spec` gives `thrust` newtons in still air.
double speedFor(const RotorSpec& spec, double thrust) {
  const double r = spec.rotor_radius;
  return std::sqrt(thrust / (spec.propeller.ct * Rotorcraft::kSeaLevelDensity * kPi * r * r)) / r;
}
}  // namespace

TEST(Rollout, HoverSpeedsHoldStillAndOneRotorsSpeedTurnsTheAirframe) {
  const RotorSpec spec = airframe();
  const double hover = speedFor(spec, spec.mass * kGravity / spec.rotors);
  std::vector<double> speeds(200, hover);
  std::vector<Motion> out(50);
  Motion start;
  start.p = Vec3(1.0, 2.0, -5.0);
  rollout(spec, start, speeds.data(), 50, 0.01, true, 0.0, out.data());
  EXPECT_LT((out.back().p - start.p).norm(), 1e-6);
  EXPECT_LT(out.back().w.norm(), 1e-9);
  // Front right a little faster: roll left, nose up, and yaw right against its counter-clockwise spin.
  for (std::size_t k = 0; k < speeds.size(); k += 4) speeds[k] *= 1.02;
  rollout(spec, start, speeds.data(), 10, 0.01, true, 0.0, out.data());
  EXPECT_LT(out[9].w.x(), -0.05);
  EXPECT_GT(out[9].w.y(), 0.05);
  EXPECT_GT(out[9].w.z(), 0.0);
}

TEST(Rollout, ContinuesAFlightFromAnyOfItsMoments) {
  const RotorSpec spec = airframe();
  const double hover = speedFor(spec, spec.mass * kGravity / spec.rotors);
  std::vector<double> speeds;
  for (int k = 0; k < 40; ++k)
    for (int i = 0; i < 4; ++i) speeds.push_back(hover * (1.0 + 0.03 * std::sin(0.3 * k + i)));
  Motion start;
  start.v = Vec3(4.0, -1.0, 0.5);
  start.q = Quat(expRot(Vec3(0.1, -0.2, 0.3)));
  start.w = Vec3(0.2, 0.1, -0.3);
  std::vector<Motion> whole(40), rest(20);
  rollout(spec, start, speeds.data(), 40, 0.01, true, 0.0, whole.data());
  rollout(spec, whole[19], speeds.data() + 80, 20, 0.01, true, 0.0, rest.data());
  EXPECT_LT((rest.back().p - whole.back().p).norm(), 1e-3);
  EXPECT_LT((rest.back().v - whole.back().v).norm(), 5e-3);
  EXPECT_LT((rest.back().w - whole.back().w).norm(), 2e-2);
}

TEST(Rollout, CommandsWaitForTheMotorsAndMeasuredSpeedsDoNot) {
  RotorSpec spec = airframe();
  spec.motor_tau = 0.1;
  std::vector<double> throttle(80, 0.5);  // thrust-to-weight 2: a hover, then a climb from the first row on
  for (std::size_t k = 4; k < throttle.size(); ++k) throttle[k] = 0.7;
  std::vector<Motion> slow(20), fast(20);
  rollout(spec, Motion{}, throttle.data(), 20, 0.01, false, 0.0, slow.data());
  std::vector<double> speeds;
  for (const double u : throttle) speeds.push_back(speedFor(spec, u * spec.thrust_to_weight * spec.mass * kGravity / spec.rotors));
  rollout(spec, Motion{}, speeds.data(), 20, 0.01, true, 0.0, fast.data());
  EXPECT_LT(fast.back().v.z(), 1.5 * slow.back().v.z());  // both climbing: z is down
  EXPECT_LT(slow.back().v.z(), -0.2);
  // A recording that stamps its rotors late is read that much further on.
  std::vector<Motion> shifted(20);
  rollout(spec, Motion{}, speeds.data(), 20, 0.01, true, 0.01, shifted.data());
  EXPECT_LT(shifted.back().v.z(), fast.back().v.z());
  EXPECT_THROW(rollout(RotorSpec{}, Motion{}, speeds.data(), 20, 0.01, true, 0.0, fast.data()), std::invalid_argument);
}
