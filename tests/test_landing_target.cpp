#include <gtest/gtest.h>

#include <cmath>

#include "kestrel/config.hpp"
#include "kestrel/landing_target.hpp"
#include "kestrel/scenario.hpp"

using namespace kestrel;

namespace {

const Vec3 kBelly(0.0, 0.0, 1.0);

TruthState hoverAt(const Vec3& p) {
  TruthState x;
  x.p = p;
  return x;
}

}  // namespace

TEST(LandingTarget, CameraSeesTheMarkerOnlyInsideItsConeAndRange) {
  SensorSpec spec;
  spec.target_noise = 0.0;
  spec.target_detect = 1.0;
  Rng rng(1);
  const Vec3 pad(0.0, 0.0, 0.0);
  // 10 m up and 3 m south: 17 degrees off the axis, inside the 60 degree cone.
  const auto seen = sightTarget(hoverAt(Vec3(-3.0, 0.0, -10.0)), pad, kBelly, false, spec, rng);
  ASSERT_TRUE(seen);
  EXPECT_NEAR((seen->los - Vec3(3.0, 0.0, 10.0).normalized()).norm(), 0.0, 1e-12);
  EXPECT_TRUE(std::isnan(seen->distance));  // a beacon gives a bearing only
  EXPECT_FALSE(sightTarget(hoverAt(Vec3(-8.0, 0.0, -10.0)), pad, kBelly, false, spec, rng));   // 39 degrees off
  EXPECT_FALSE(sightTarget(hoverAt(Vec3(0.0, 0.0, -31.0)), pad, kBelly, false, spec, rng));    // past 30 m
  // A tail-sitter's camera looks out of its tail (-body x); nose up, that is straight down.
  TruthState tail = hoverAt(Vec3(0.0, 0.0, -10.0));
  tail.q = Quat(Eigen::AngleAxisd(0.5 * kPi, Vec3::UnitY()));  // body x up
  EXPECT_TRUE(sightTarget(tail, pad, Vec3(-1.0, 0.0, 0.0), false, spec, rng));
  EXPECT_FALSE(sightTarget(tail, pad, kBelly, false, spec, rng));

  spec.target_detect = 0.7;
  int found = 0;
  for (int i = 0; i < 2000; ++i) found += sightTarget(hoverAt(Vec3(0.0, 0.0, -10.0)), pad, kBelly, false, spec, rng) ? 1 : 0;
  EXPECT_NEAR(found / 2000.0, 0.7, 0.03);
}

TEST(LandingTarget, FixScalesTheBearingByHeightOrTagDistance) {
  SensorSpec spec;
  spec.target_noise = 0.0;
  spec.target_detect = 1.0;
  Rng rng(2);
  const Vec3 pad(2.0, -1.0, 0.0);
  const TruthState x = hoverAt(Vec3(0.0, 0.0, -12.0));
  const auto beacon = targetFix(*sightTarget(x, pad, kBelly, false, spec, rng), x.q, 12.0, spec);
  ASSERT_TRUE(beacon);
  EXPECT_NEAR((beacon->offset - Vec2(2.0, -1.0)).norm(), 0.0, 1e-9);
  const auto tag = targetFix(*sightTarget(x, pad, kBelly, true, spec, rng), x.q, 0.0, spec);  // no altimeter needed
  ASSERT_TRUE(tag);
  EXPECT_NEAR((tag->offset - Vec2(2.0, -1.0)).norm(), 0.0, 1e-9);
  // A beacon with no height to scale it by gives nothing.
  EXPECT_FALSE(targetFix(*sightTarget(x, pad, kBelly, false, spec, rng), x.q, 0.0, spec));

  // A tag's position error grows with distance: compare the spread at 5 m and at 25 m.
  spec.target_noise = 0.5;
  const auto spread = [&](double h) {
    const TruthState y = hoverAt(Vec3(0.0, 0.0, -h));
    double sum = 0.0;
    for (int i = 0; i < 500; ++i) sum += (targetFix(*sightTarget(y, Vec3::Zero(), kBelly, true, spec, rng), y.q, h, spec)->offset).squaredNorm();
    return std::sqrt(sum / 500.0);
  };
  EXPECT_GT(spread(25.0), 4.0 * spread(5.0));
  EXPECT_NEAR(spread(25.0), std::sqrt(2.0) * 25.0 * 0.5 * kPi / 180.0, 0.03);
}

// A deck steaming at 5 m/s, a vehicle above it at 4.5 m/s: the filter learns the deck's velocity
// from the fixes alone, and holds the offset to centimetres despite the 0.05 s latency.
TEST(LandingTarget, EstimatorTracksAMovingDeckAndDropsAStaleTrack) {
  SensorSpec spec;
  spec.target_detect = 1.0;
  Rng rng(3);
  TargetEstimator est;
  const Vec2 vehicle_v(0.0, 4.5);
  const Vec2 deck_v(0.0, 5.0);
  const double dt = 0.005, latency = 0.05;
  double worst_late = 0.0;
  for (int k = 1; k <= 2000; ++k) {  // 10 s
    const double t = k * dt;
    est.predict(vehicle_v, dt);
    if (k % 10 == 0) {  // 20 Hz frames
      const double taken = t - latency;
      const Vec3 deck(1.0, -2.5 + 5.0 * taken, 0.0);
      const TruthState x = hoverAt(Vec3(0.0, 4.5 * taken, -10.0));
      if (const auto s = sightTarget(x, deck, kBelly, false, spec, rng)) est.update(*targetFix(*s, x.q, 10.0, spec), latency, vehicle_v, t);
    }
    const Vec2 truth(1.0, -2.5 + 0.5 * t);
    if (t > 5.0) worst_late = std::max(worst_late, (est.offset() - truth).norm());
  }
  EXPECT_TRUE(est.valid(10.0));
  EXPECT_NEAR((est.velocity() - deck_v).norm(), 0.0, 0.3);
  EXPECT_LT(worst_late, 0.15);
  EXPECT_FALSE(est.valid(10.0 + TargetEstimator::kLostAfter));
  // A fix after the gap restarts the track where it says the target is.
  TargetFix fix;
  fix.offset = Vec2(-3.0, 4.0);
  fix.var = 0.01;
  est.update(fix, 0.0, Vec2(1.0, 0.0), 12.0);
  EXPECT_EQ(est.offset(), fix.offset);
  EXPECT_EQ(est.velocity(), Vec2(1.0, 0.0));
}

TEST(LandingTarget, IsOffUnlessAScenarioAsksAndIsValidated) {
  Config c;
  EXPECT_TRUE(Scenario::fromConfig(c).landing_target.empty());
  c.set("landing_target=apriltag");
  c.set("target_fov=40");
  c.set("target_noise=0.5");
  const Scenario s = Scenario::fromConfig(c);
  EXPECT_EQ(s.landing_target, "apriltag");
  EXPECT_EQ(s.sensors.target_fov, 40.0);
  EXPECT_EQ(s.sensors.target_noise, 0.5);
  c.set("ship=1");
  EXPECT_NO_THROW(Scenario::fromConfig(c));  // a deck carries a marker too
  c.set("landing_target=lidar");
  EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error);
  c.set("landing_target=irlock");
  c.set("target_latency=0.5");
  EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error);
}
