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
  rollout(spec, start, speeds.data(), 50, 0.01, Reading{}, out.data());
  EXPECT_LT((out.back().p - start.p).norm(), 1e-6);
  EXPECT_LT(out.back().w.norm(), 1e-9);
  // Front right a little faster: roll left, nose up, and yaw right against its counter-clockwise spin.
  for (std::size_t k = 0; k < speeds.size(); k += 4) speeds[k] *= 1.02;
  rollout(spec, start, speeds.data(), 10, 0.01, Reading{}, out.data());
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
  rollout(spec, start, speeds.data(), 40, 0.01, Reading{}, whole.data());
  rollout(spec, whole[19], speeds.data() + 80, 20, 0.01, Reading{}, rest.data());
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
  rollout(spec, Motion{}, throttle.data(), 20, 0.01, Reading{false}, slow.data());
  std::vector<double> speeds;
  for (const double u : throttle) speeds.push_back(speedFor(spec, u * spec.thrust_to_weight * spec.mass * kGravity / spec.rotors));
  rollout(spec, Motion{}, speeds.data(), 20, 0.01, Reading{}, fast.data());
  EXPECT_LT(fast.back().v.z(), 1.5 * slow.back().v.z());  // both climbing: z is down
  EXPECT_LT(slow.back().v.z(), -0.2);
  EXPECT_THROW(rollout(RotorSpec{}, Motion{}, speeds.data(), 20, 0.01, Reading{}, fast.data()), std::invalid_argument);
}

TEST(Rollout, DistrustAndBalanceTakeOutMomentsThatAreNotThere) {
  // The recorded aircraft hovered with even rotors; the model has its battery 5 mm forward, and would tip over.
  RotorSpec spec = airframe();
  const double hover = speedFor(spec, spec.mass * kGravity / spec.rotors);
  spec.cg = Vec2(0.005, 0.0);
  const std::vector<double> speeds(120, hover);
  std::vector<Motion> out(30);
  const auto pitchRate = [&](const Reading& reading) {
    rollout(spec, Motion{}, speeds.data(), 30, 0.01, reading, out.data());
    return out[9].w.y();
  };
  const double full = pitchRate(Reading{});
  EXPECT_LT(full, -0.3);  // nose down
  EXPECT_NEAR(pitchRate(Reading{true, nullptr, Vec2(0.25, 1.0)}), 0.25 * full, 0.02 * std::abs(full));
  EXPECT_NEAR(pitchRate(Reading{true, nullptr, Vec2::Ones(), Vec2(0.5, 0.0)}), 0.5 * full, 0.03 * std::abs(full));
  EXPECT_NEAR(pitchRate(Reading{true, nullptr, Vec2::Ones(), Vec2(1.0, 0.0)}), 0.0, 1e-3);
  EXPECT_THROW(pitchRate(Reading{true, nullptr, Vec2::Zero()}), std::invalid_argument);
}

TEST(Rollout, RotorsStartFromWhatEarlierCommandsLeftThem) {
  RotorSpec spec = airframe();
  spec.motor_tau = 0.2;
  const std::vector<double> throttle(40, 0.5), idle(4, 0.2);
  std::vector<Motion> settled(10), spinning_up(10);
  rollout(spec, Motion{}, throttle.data(), 10, 0.01, Reading{false}, settled.data());
  rollout(spec, Motion{}, throttle.data(), 10, 0.01, Reading{false, idle.data()}, spinning_up.data());
  EXPECT_NEAR(settled.back().v.z(), 0.0, 1e-6);
  EXPECT_GT(spinning_up.back().v.z(), 0.3);  // still short of a hover: sinking
}
