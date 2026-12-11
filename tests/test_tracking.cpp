#include <gtest/gtest.h>

#include <cmath>
#include <set>

#include "kestrel/tracking.hpp"

using namespace kestrel;

TEST(GroundTracking, KalmanFilterLocksOntoAMovingVehicleFromARoughCue) {
  Rng rng(5);
  TargetTrack tr;
  tr.x << 40.0, -30.0, 0.0, 0.0;  // cue 50 m off, velocity unknown
  tr.P.diagonal() << 900.0, 900.0, 16.0, 16.0;
  Vec2 truth(0.0, 0.0);
  const Vec2 v(3.0, -2.0);
  for (int k = 1; k <= 100; ++k) {
    const double t = 0.2 * k;
    truth += v * 0.2;
    tr.predictTo(t, 0.5);
    tr.update(truth + Vec2(rng.normal(3.0), rng.normal(3.0)), Mat2::Identity() * 9.0);
  }
  EXPECT_LT((tr.x.head<2>() - truth).norm(), 5.0);
  EXPECT_LT((tr.x.tail<2>() - v).norm(), 1.0);
  EXPECT_LT(std::sqrt(tr.positionCov().trace()), 5.0);
}

TEST(GroundTracking, AnUnseenTrackGrowsButStaysInItsArea) {
  TargetTrack tr;
  tr.x << 100.0, 100.0, 4.0, 0.0;
  tr.P.diagonal() << 4.0, 4.0, 0.25, 0.25;
  tr.predictTo(600.0, 0.5);
  tr.clampTo({0.0, 0.0, 300.0, 300.0});
  EXPECT_LE(tr.x(0), 300.0);  // the decaying velocity does not coast off forever
  EXPECT_GT(std::sqrt(tr.positionCov().trace()), 50.0);
}

TEST(GroundTracking, LookingIsWorthMoreWhenUncertainButOnlyIfTheVehicleCanBeFound) {
  const Mat2 tight = Mat2::Identity() * 4.0, loose = Mat2::Identity() * 2500.0, lost = Mat2::Identity() * 1e6;
  EXPECT_LT(informationGain(tight, 3.0), informationGain(loose, 3.0));
  EXPECT_DOUBLE_EQ(detectionChance(tight, 80.0, 10.0), 1.0);
  EXPECT_LT(detectionChance(lost, 80.0, 10.0), 0.05);
}

TEST(GroundTracking, TaskingCoversEveryTrackBeforeDoublingUp) {
  std::vector<TargetTrack> tracks(3);
  for (int k = 0; k < 3; ++k) {
    tracks[static_cast<std::size_t>(k)].x << 100.0 * k, 0.0, 0.0, 0.0;
    tracks[static_cast<std::size_t>(k)].P = Mat4::Identity() * 100.0;
  }
  const std::vector<Vec2> drones = {Vec2(0, 10), Vec2(5, 10), Vec2(10, 10), Vec2(15, 10)};
  for (const std::string method : {"eig", "nearest"}) {
    const std::vector<int> task = assignTracks(drones, tracks, 10.0, 80.0, method, {});
    const std::set<int> covered(task.begin(), task.end());
    EXPECT_EQ(covered, (std::set<int>{0, 1, 2})) << method;
  }
}
