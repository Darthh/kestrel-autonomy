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

TEST(GroundTracking, DetectionsWithoutIdentityFindTheirOwnTracks) {
  // Two vehicles 40 m apart driving toward each other, cued 15 m off; once past, the first
  // turns back. Each frame lists the detections in a random order with a clutter detection far
  // from both: association alone must keep each track on its own vehicle as they pass within a
  // few metres, and keep the first through its turn.
  Rng rng(7);
  std::vector<TargetTrack> tracks(2);
  Vec2 truth[2] = {Vec2(0.0, -20.0), Vec2(0.0, 20.0)};
  Vec2 v[2] = {Vec2(0.0, 4.0), Vec2(0.0, -4.0)};
  for (int k = 0; k < 2; ++k) {
    tracks[static_cast<std::size_t>(k)].x << truth[k].x() + 10.0, truth[k].y() + 10.0, 0.0, 0.0;
    tracks[static_cast<std::size_t>(k)].P.diagonal() << 225.0, 225.0, 16.0, 16.0;
  }
  for (int f = 1; f <= 100; ++f) {
    if (f == 60) v[0] = -v[0];
    std::vector<Detection> dets(3);
    for (int k = 0; k < 2; ++k) {
      truth[k] += v[k] * 0.2;
      dets[static_cast<std::size_t>(k)].position = truth[k] + Vec2(rng.normal(1.0), rng.normal(1.0));
    }
    dets[2].position = Vec2(300.0, 300.0);
    if (rng.uniform() < 0.5) std::swap(dets[0], dets[1]);
    updateTracks(tracks, dets, 0.2 * f, 0.5);
    if ((truth[0] - truth[1]).norm() < 6.0) continue;  // side by side: no "nearer" to check
    for (int k = 0; k < 2; ++k) {
      const Vec2 at = tracks[static_cast<std::size_t>(k)].x.head<2>();
      ASSERT_LT((at - truth[k]).norm(), (at - truth[1 - k]).norm()) << "vehicle " << k << ", frame " << f;
    }
  }
  for (int k = 0; k < 2; ++k) EXPECT_LT((tracks[static_cast<std::size_t>(k)].x.head<2>() - truth[k]).norm(), 3.0) << "vehicle " << k;
}

TEST(GroundTracking, OfTwoTracksOnOneVehicleTheStalerIsReleased) {
  // Both tracks sit on the vehicle the camera sees; the one seen less lately has lost its own.
  std::vector<TargetTrack> tracks(2);
  for (TargetTrack& tr : tracks) {
    tr.x << 50.0, 50.0, 0.0, 0.0;
    tr.P = Mat4::Identity() * 4.0;
    tr.t = 9.0;
  }
  tracks[0].last_seen = 9.0;
  tracks[1].last_seen = 8.0;
  Detection d;
  d.position = Vec2(50.0, 50.0);
  updateTracks(tracks, {d}, 9.2, 0.5);
  EXPECT_LT(std::sqrt(tracks[0].positionCov().trace()), 5.0);
  EXPECT_GT(std::sqrt(tracks[1].positionCov().trace()), 100.0);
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

TEST(Tracking, RoadTrafficStaysOnTheRoads) {
  const std::array<double, 4> area{0.0, 0.0, 600.0, 450.0};
  const RoadGrid roads{area, 150.0};
  EXPECT_EQ(roads.rows(), 5);
  EXPECT_EQ(roads.cols(), 4);
  Vec2 along;
  EXPECT_TRUE(roads.nearest(Vec2(160.0, 70.0), &along).isApprox(Vec2(150.0, 70.0)));
  EXPECT_EQ(along, Vec2(0.0, 1.0));  // an east-west road
  GroundTraffic traffic(4, area, 4.0, 3, 150.0);
  for (int k = 0; k < 6000; ++k) {
    traffic.step(0.1);
    for (const Vec2& p : traffic.positions()) ASSERT_LT((roads.nearest(p) - p).norm(), 1e-6);
  }
}

TEST(Tracking, RoadConstraintPutsATrackOnItsRoadAndIsIdempotent) {
  const RoadGrid roads{{0.0, 0.0, 600.0, 600.0}, 150.0};
  TargetTrack tr;
  tr.x << 154.0, 75.0, 1.0, 4.0;  // 4 m north of the east-west road at 150, drifting across it
  tr.P.diagonal() << 25.0, 25.0, 1.0, 1.0;
  constrainToRoad(tr, roads);
  EXPECT_NEAR(tr.x(0), 150.0, 1e-9);
  EXPECT_NEAR(tr.x(2), 0.0, 1e-9);  // no speed across the road
  EXPECT_NEAR(tr.x(3), 4.0, 1e-9);
  EXPECT_NEAR(tr.P(0, 0), 9.0, 1e-9);
  const TargetTrack once = tr;
  constrainToRoad(tr, roads);
  EXPECT_TRUE(tr.x.isApprox(once.x));
  EXPECT_TRUE(tr.P.isApprox(once.P));
  TargetTrack lost = tr;  // unsure which road it is on: left alone
  lost.P.diagonal() << 2500.0, 2500.0, 1.0, 1.0;
  lost.x(0) = 200.0;
  constrainToRoad(lost, roads);
  EXPECT_EQ(lost.x(0), 200.0);
}

TEST(Tracking, JpdaSharesAnAmbiguousDetectionAndTakesAClearOne) {
  TrackerOptions jpda;
  jpda.association = "jpda";
  std::vector<TargetTrack> tracks(2);
  for (std::size_t k = 0; k < 2; ++k) {
    tracks[k].x << 0.0, k == 0 ? -10.0 : 10.0, 0.0, 0.0;
    tracks[k].P.diagonal() << 25.0, 25.0, 0.1, 0.1;
    tracks[k].last_seen = 0.0;
  }
  Detection mid;
  mid.cov = Mat2::Identity() * 9.0;
  updateTracks(tracks, {mid}, 0.0, 0.5, jpda);  // halfway: both pulled in, neither all the way
  EXPECT_GT(tracks[0].x(1), -10.0);
  EXPECT_LT(tracks[0].x(1), -4.0);
  EXPECT_NEAR(tracks[0].x(1), -tracks[1].x(1), 1e-9);
  Detection clear;
  clear.position = Vec2(0.0, 9.0);
  clear.cov = mid.cov;
  std::vector<TargetTrack> gnn = tracks;
  updateTracks(tracks, {clear}, 0.0, 0.5, jpda);
  updateTracks(gnn, {clear}, 0.0, 0.5);
  EXPECT_NEAR(tracks[1].x(1), gnn[1].x(1), 0.2);  // nearly certain: about as GNN
}
