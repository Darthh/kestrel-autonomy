#include <gtest/gtest.h>

#include "kestrel/integrity.hpp"
#include "kestrel/rng.hpp"

using namespace kestrel;

TEST(SpoofMonitor, StaysQuietOnHonestGps) {
  Rng rng(1);
  SpoofMonitor monitor;
  const Mat2 ref_cov = Mat2::Identity() * 4.0;
  // 5 Hz for 30 minutes of honest GPS: errors match the stated covariances.
  for (int i = 0; i < 9000; ++i) {
    const Vec2 truth(rng.normal(2.0), rng.normal(2.0));
    monitor.update(Vec2(rng.normal(1.5), rng.normal(1.5)), 1.5, truth, ref_cov);
  }
  EXPECT_FALSE(monitor.alarmed());
}

TEST(SpoofMonitor, CatchesASlowWalkTheGateWouldAccept) {
  Rng rng(2);
  SpoofMonitor monitor;
  int samples = 0;
  // GPS walks away at 0.5 m/s (0.1 m per 5 Hz sample): each step is well inside a 3-sigma gate.
  while (!monitor.alarmed() && samples < 1000) {
    const Vec2 gps(rng.normal(1.5), 0.1 * samples + rng.normal(1.5));
    monitor.update(gps, 1.5, Vec2::Zero(), Mat2::Identity() * 4.0);
    ++samples;
  }
  EXPECT_TRUE(monitor.alarmed());
  EXPECT_LT(samples / 5.0, 40.0) << "seconds to detect";
}

TEST(SensorHealth, IsolatesAfterRepeatedRejectionsAndReadmitsWhenClean) {
  SensorHealth health;
  for (int i = 0; i < 11; ++i) EXPECT_FALSE(health.record(false));
  EXPECT_TRUE(health.record(false));  // 12th reject in the window
  EXPECT_FALSE(health.healthy());
  for (int i = 0; i < 19; ++i) health.record(true);
  EXPECT_FALSE(health.healthy());  // the last rejection is still in the window
  for (int i = 0; i < 2; ++i) health.record(true);
  EXPECT_TRUE(health.healthy());
}

TEST(SensorHealth, ToleratesOccasionalRejections) {
  SensorHealth health;
  for (int i = 0; i < 400; ++i) health.record(i % 5 != 0);  // 20 % rejections
  EXPECT_TRUE(health.healthy());
}

TEST(StuckDetector, IgnoresNoiseAndCatchesAFrozenAxis) {
  Rng rng(3);
  StuckDetector detector;
  for (int i = 0; i < 1000; ++i) EXPECT_FALSE(detector.update(rng.normal3(0.002)));
  bool stuck = false;
  for (int i = 0; i < 100; ++i) stuck = detector.update(Vec3(rng.normal(0.002), 0.0123, rng.normal(0.002)));
  EXPECT_TRUE(stuck);
  EXPECT_EQ(detector.stuckAxis(), 1);
  EXPECT_FALSE(detector.update(rng.normal3(0.002)));  // the axis moves again
  EXPECT_EQ(detector.stuckAxis(), -1);
}
