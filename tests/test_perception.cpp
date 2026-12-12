#include <gtest/gtest.h>

#include "kestrel/perception.hpp"

using namespace kestrel;

namespace {

NavState hoverAt(const Vec3& p) {
  NavState x;
  x.p = p;
  return x;
}

MatN smallCov() { return MatN::Identity() * 1e-4; }

}  // namespace

TEST(SarCamera, SeesTargetsInsideTheFootprintOnly) {
  CameraSpec spec;
  spec.detect_prob = 1.0;
  spec.false_alarms = 0.0;
  SarCamera cam(spec, {Vec2(10, 0), Vec2(200, 0)}, 1);
  const auto dets = cam.observe(Vec3(0, 0, -40), Quat::Identity(), hoverAt(Vec3(0, 0, -40)), smallCov());
  ASSERT_EQ(dets.size(), 1u);  // 200 m away is far outside a 40-degree cone at 40 m
  EXPECT_NEAR(dets[0].position.x(), 10.0, 1.0);
}

TEST(SarCamera, NavigationErrorMovesTheGeolocationAndItsCovarianceSaysSo) {
  CameraSpec spec;
  spec.detect_prob = 1.0;
  spec.false_alarms = 0.0;
  SarCamera cam(spec, {Vec2(0, 0)}, 2);
  MatN P = smallCov();
  P(0, 0) = P(1, 1) = 25.0;  // 5 m horizontal sigma
  // The filter thinks it is 6 m further north than it is: the target lands 6 m north too.
  const auto dets = cam.observe(Vec3(0, 0, -40), Quat::Identity(), hoverAt(Vec3(6, 0, -40)), P);
  ASSERT_EQ(dets.size(), 1u);
  EXPECT_NEAR(dets[0].position.x(), 6.0, 1.0);
  EXPECT_GT(dets[0].cov(0, 0), 25.0);
}

TEST(TargetTracker, ConfirmsRepeatedDetectionsAndDropsOneOffs) {
  TargetTracker tracker;
  const Mat2 R = Mat2::Identity() * 4.0;
  for (int i = 0; i < 5; ++i) {
    std::vector<Detection> dets = {{Vec2(100.0 + (i % 2), 50.0), R}};
    if (i == 0) dets.push_back({Vec2(300, 300), R});  // a single false alarm
    tracker.update(dets, 0.2 * i);
  }
  tracker.update({}, 10.0);  // the false alarm's tentative track times out
  ASSERT_EQ(tracker.tracks().size(), 1u);
  EXPECT_EQ(tracker.confirmed(), 1);
  EXPECT_NEAR(tracker.tracks()[0].x.x(), 100.5, 1.0);
}

TEST(TargetTracker, AnUnseenTrackDoesNotSwallowDistantDetections) {
  TargetTracker tracker;
  const Mat2 R = Mat2::Identity() * 1.0;
  for (int i = 0; i < 4; ++i) tracker.update({{Vec2(0, 0), R}}, 0.2 * i);
  // Ten minutes of frames elsewhere: the first track's uncertainty grows linearly, not quadratically.
  for (int i = 0; i < 3000; ++i) tracker.update({}, 1.0 + 0.2 * i);
  for (int i = 0; i < 4; ++i) tracker.update({{Vec2(120, 0), R}}, 601.0 + 0.2 * i);
  EXPECT_EQ(tracker.confirmed(), 2);
  EXPECT_NEAR(tracker.tracks()[0].x.x(), 0.0, 1e-9);
}

TEST(TargetTracker, MergesTwoTracksOnTheSameTarget) {
  TargetTracker tracker;
  // A gated-out second detection splits one person into two tracks; they must end as one.
  tracker.update({{Vec2(50.0, 50.0), Mat2::Identity() * 0.01}}, 0.0);
  tracker.update({{Vec2(51.0, 50.0), Mat2::Identity() * 0.01}}, 0.2);  // outside the tight gate: a second track
  for (int i = 2; i < 6; ++i) tracker.update({{Vec2(50.5, 50.0), Mat2::Identity() * 4.0}}, 0.2 * i);
  EXPECT_EQ(tracker.tracks().size(), 1u);
  EXPECT_EQ(tracker.confirmed(), 1);
}

TEST(TargetTracker, KeepsNearbyTargetsApart) {
  TargetTracker tracker;
  const Mat2 R = Mat2::Identity() * 1.0;
  for (int i = 0; i < 4; ++i) tracker.update({{Vec2(0, 0), R}, {Vec2(4, 0), R}}, 0.2 * i);
  for (int i = 0; i < 200; ++i) tracker.update({}, 1.0 + 0.5 * i);  // uncertainty grows until the gates overlap
  EXPECT_EQ(tracker.confirmed(), 2);  // seen together, so never merged
}

TEST(TargetTracker, FollowsPeopleDriftingWithAKnownCurrent) {
  TargetTracker tracker;
  tracker.setDrift(Vec2(0.4, 0.3));
  const Mat2 R = Mat2::Identity() * 1.0;
  for (int i = 0; i < 4; ++i) tracker.update({{Vec2(0.0, 0.0) + Vec2(0.4, 0.3) * 0.2 * i, R}}, 0.2 * i);
  // Five minutes unseen, then seen again 150 m away, where the current took it: still one track.
  tracker.update({}, 100.0);
  for (int i = 0; i < 4; ++i) tracker.update({{Vec2(0.4, 0.3) * (300.0 + 0.2 * i), R}}, 300.0 + 0.2 * i);
  EXPECT_EQ(tracker.tracks().size(), 1u);
  EXPECT_NEAR((tracker.tracksAt(400.0)[0].x - Vec2(0.4, 0.3) * 400.0).norm(), 0.0, 1.0);
}
