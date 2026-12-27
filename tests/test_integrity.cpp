#include <gtest/gtest.h>

#include <Eigen/Eigenvalues>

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

TEST(SpoofMonitor, TheBlindSpotIsHowFarASpoofCanGoUnseen) {
  Mat2 ref_cov;
  ref_cov << 300.0, 120.0, 120.0, 100.0;  // m^2: far less sure along one direction than along the other
  const Eigen::SelfAdjointEigenSolver<Mat2> axes(ref_cov);
  const double unseen = SpoofMonitor().blindSpot(1.5, ref_cov);
  const auto alarms = [&](const Vec2& offset) {
    SpoofMonitor monitor;
    for (int i = 0; i < 9000; ++i) monitor.update(offset, 1.5, Vec2::Zero(), ref_cov);  // half an hour
    return monitor.alarmed();
  };
  EXPECT_FALSE(alarms(0.99 * unseen * axes.eigenvectors().col(1)));
  EXPECT_TRUE(alarms(1.01 * unseen * axes.eigenvectors().col(1)));
  EXPECT_TRUE(alarms(0.99 * unseen * axes.eigenvectors().col(0)));  // seen sooner in every other direction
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

TEST(ScatterMeter, MeasuresNoiseAndSpikesButNotMotionOrOneJolt) {
  constexpr double kLimit = 0.5;  // m/s^2, ten times the noise
  const auto fly = [&](double sigma, double spikes, int jolt_at) {
    Rng rng(5);
    ScatterMeter meter;
    bool noisy = false;
    for (int i = 0; i < 2000; ++i) {
      const double t = i * 0.005;
      Vec3 reading = Vec3(4.0 * std::sin(6.0 * t), 0.0, -9.8) + rng.normal3(0.05);  // manoeuvring hard
      reading.y() += rng.normal(sigma) + (rng.uniform() < 0.05 ? spikes : 0.0) + (i >= jolt_at ? 30.0 : 0.0);
      meter.update(reading, kLimit);
      noisy = noisy || meter.noisy();
    }
    return std::make_pair(noisy, meter.sigma());
  };
  const auto healthy = fly(0.0, 0.0, 10000);
  EXPECT_FALSE(healthy.first);
  EXPECT_NEAR(healthy.second.x(), 0.05, 0.02);
  EXPECT_FALSE(fly(0.0, 0.0, 1000).first);  // a step, as when something hits the vehicle
  const auto noise = fly(3.0, 0.0, 10000);
  EXPECT_TRUE(noise.first);
  EXPECT_NEAR(noise.second.y(), 3.0, 0.8);
  EXPECT_LT(noise.second.x(), 0.1);
  EXPECT_TRUE(fly(0.0, 10.0, 10000).first);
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
