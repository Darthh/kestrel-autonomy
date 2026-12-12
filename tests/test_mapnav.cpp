#include <gtest/gtest.h>

#include <cstdio>

#include "kestrel/mapnav.hpp"

using namespace kestrel;

TEST(MapNav, FindsTheTruePositionFromAWrongPriorWithHonestUncertainty) {
  const GroundTexture ground(11);
  const MapCameraSpec cam;
  Rng rng(5);
  int accepted = 0;
  double nees = 0.0, worst = 0.0;
  constexpr int kTrials = 200;
  for (int i = 0; i < kTrials; ++i) {
    const Vec2 truth(rng.uniform() * 1000.0 - 500.0, rng.uniform() * 1000.0 - 500.0);
    const double sigma = 5.0 + 30.0 * rng.uniform();
    const Vec2 prior = truth + Vec2(rng.normal(sigma), rng.normal(sigma));
    const MapImage img = renderMapImage(ground, cam, truth, 40.0 + rng.normal(0.3), rng.normal(0.02), rng);
    const MapFix fix = matchMap(ground, img, prior, Mat2::Identity() * sq(sigma));
    if (!fix.ok) continue;
    ++accepted;
    const Vec2 e = fix.position - truth;
    nees += e.dot(fix.cov.inverse() * e);
    worst = std::max(worst, e.norm());
  }
  std::printf("map matches accepted %d/%d, mean NEES %.2f (2 is ideal), worst %.2f m\n", accepted, kTrials,
              nees / std::max(accepted, 1), worst);
  EXPECT_GE(accepted, kTrials * 9 / 10);
  EXPECT_LT(worst, 5.0);  // no false match: every accepted fix is near the truth
  EXPECT_GT(nees / accepted, 1.0);
  EXPECT_LT(nees / accepted, 3.0);
}

TEST(MapNav, RefusesFeaturelessGround) {
  Zone lake;
  lake.center = Vec2(0.0, 0.0);
  lake.radius = 250.0;
  const GroundTexture ground(11, {lake});
  const MapCameraSpec cam;
  Rng rng(6);
  for (int i = 0; i < 20; ++i) {
    const Vec2 truth(rng.uniform() * 200.0 - 100.0, rng.uniform() * 200.0 - 100.0);
    const MapImage img = renderMapImage(ground, cam, truth, 40.0, 0.0, rng);
    const MapFix fix = matchMap(ground, img, truth, Mat2::Identity() * 100.0);
    EXPECT_FALSE(fix.ok) << "accepted a fix over water at " << truth.transpose();
  }
}

TEST(MapNav, RefusesAnImageTurnedByALargeHeadingError) {
  const GroundTexture ground(11);
  const MapCameraSpec cam;
  Rng rng(7);
  int accepted_bad = 0;
  for (int i = 0; i < 20; ++i) {
    const Vec2 truth(rng.uniform() * 600.0, rng.uniform() * 600.0);
    const MapImage img = renderMapImage(ground, cam, truth, 40.0, 0.6, rng);  // 34 degrees off
    const MapFix fix = matchMap(ground, img, truth, Mat2::Identity() * 400.0);
    if (fix.ok && (fix.position - truth).norm() > 5.0) ++accepted_bad;
  }
  EXPECT_EQ(accepted_bad, 0);
}
