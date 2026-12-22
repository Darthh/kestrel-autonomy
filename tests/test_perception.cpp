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

TEST(SarCamera, AWingsCameraIsHonestInATurnAndDropsGrazingLooks) {
  // Banked 35 degrees at 60 m, a camera fixed to the wing looks far out to the side: at one person
  // 50 degrees from straight down, and at another 65 degrees out, where a pixel is too coarse.
  const double bank = 35.0 * kPi / 180.0, h = 60.0;
  NavState x = hoverAt(Vec3(0, 0, -h));
  x.q = Quat(Eigen::AngleAxis<double>(bank, Vec3::UnitX()));
  const Vec2 person(0, -h * std::tan(50.0 * kPi / 180.0)), grazing(0, -h * std::tan(65.0 * kPi / 180.0));
  const MatN P = MatN::Identity() * 1e-10;
  CameraSpec spec;
  spec.detect_prob = 1.0;
  spec.false_alarms = 0.0;
  double nees[2] = {0.0, 0.0};
  for (const bool banks : {false, true}) {
    spec.banks = banks;
    SarCamera both(spec, {person, grazing}, 3);
    EXPECT_EQ(both.observe(x.p, x.q, x, P).size(), banks ? 1u : 2u);
    SarCamera cam(spec, {person}, 4);
    for (int i = 0; i < 2000; ++i) {
      const auto dets = cam.observe(x.p, x.q, x, P);
      ASSERT_EQ(dets.size(), 1u);
      const Vec2 r = dets[0].position - person;
      nees[banks] += r.dot(dets[0].cov.inverse() * r) / 2000.0;
    }
  }
  EXPECT_NEAR(nees[1], 2.0, 0.25);  // two dimensions: 2 means the stated uncertainty is right
  EXPECT_GT(nees[0], 3.0);          // the straight-down form is overconfident here
}

TEST(SarCamera, AGimbalSeesAlongItsAimAndFadesWithRange) {
  // A drone at 100 m; targets 400, 800 and 1100 m north. Looking straight down it sees none of
  // them; aimed at each, it sees it at detect_prob out to half of max_range (slant), less often
  // beyond, falling linearly, and never past max_range.
  CameraSpec spec;
  spec.half_angle = 10.0 * kPi / 180.0;
  spec.detect_prob = 0.8;
  spec.false_alarms = 0.0;
  spec.max_range = 1000.0;
  const Vec3 drone(0, 0, -100);
  auto rate = [&](double north, bool aimed) {
    SarCamera cam(spec, {Vec2(north, 0)}, 7);
    const Vec3 aim = (Vec3(north, 0, 0) - drone).normalized();
    int seen = 0;
    for (int k = 0; k < 4000; ++k) seen += static_cast<int>(cam.observe(drone, Quat::Identity(), hoverAt(drone), smallCov(), aimed ? &aim : nullptr).size());
    return seen / 4000.0;
  };
  EXPECT_EQ(rate(400, false), 0.0);
  EXPECT_NEAR(rate(400, true), 0.8, 0.03);
  const double at_800 = 0.8 * (2.0 - 2.0 * std::hypot(800.0, 100.0) / 1000.0);
  EXPECT_NEAR(rate(800, true), at_800, 0.03);
  EXPECT_EQ(rate(1100, true), 0.0);
  // Aimed the other way, a target in front is out of view.
  spec.detect_prob = 1.0;
  spec.max_range = 0.0;  // no fading: every look sees it
  SarCamera sure(spec, {Vec2(600, 0)}, 9), below(spec, {Vec2(0, 0)}, 9);
  const Vec3 behind = (Vec3(-600, 0, 0) - drone).normalized(), ahead = (Vec3(600, 0, 0) - drone).normalized();
  EXPECT_TRUE(sure.observe(drone, Quat::Identity(), hoverAt(drone), smallCov(), &behind).empty());
  // A grazing look fixes the target far less surely along the line of sight than across it, and
  // its covariance says so: over many looks the errors average two (2 dof) in its metric. The
  // navigation covariance is all but zero, as the pose here is exact: only the detector errs.
  double nees = 0.0, along = 0.0, across = 0.0;
  const int looks = 3000;
  const MatN exact = MatN::Identity() * 1e-12;
  for (int k = 0; k < looks; ++k) {
    const auto far = sure.observe(drone, Quat::Identity(), hoverAt(drone), exact, &ahead);
    ASSERT_EQ(far.size(), 1u);
    const Vec2 e = far[0].position - Vec2(600, 0);
    nees += e.dot(far[0].cov.inverse() * e) / looks;
    along += sq(e.x()) / looks;
    across += sq(e.y()) / looks;
  }
  EXPECT_NEAR(nees, 2.0, 0.3);
  EXPECT_GT(along, 10.0 * across);  // about 1 / sin^2(elevation) = 37 times
  const auto near = below.observe(drone, Quat::Identity(), hoverAt(drone), smallCov());
  ASSERT_EQ(near.size(), 1u);
  EXPECT_NEAR(near[0].cov(0, 0), near[0].cov(1, 1), 1e-9);  // straight down: no direction is worse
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

TEST(Walkers, StayInTheAreaOutOfBuildingsAndAgreeAtAnyTimeStep) {
  const Buildings buildings({{{{40.0, 40.0}, {40.0, 60.0}, {60.0, 60.0}, {60.0, 40.0}}, 0.0, 10.0}});
  const std::array<double, 4> area{0.0, 0.0, 100.0, 100.0};
  const std::vector<Vec2> start = placeTargets(20, area, 5, &buildings);
  Walkers fine(start, 1.0, area, 9), coarse(start, 1.0, area, 9);
  double moved = 0.0;
  for (int k = 1; k <= 3000; ++k) {
    const std::vector<Vec2> before = fine.at(0.2 * (k - 1), &buildings);
    const std::vector<Vec2>& now = fine.at(0.2 * k, &buildings);
    for (std::size_t i = 0; i < now.size(); ++i) {
      EXPECT_LE((now[i] - before[i]).norm(), 0.2 + 1e-9);
      ASSERT_TRUE(now[i].minCoeff() >= -1e-9 && now[i].maxCoeff() <= 100.0 + 1e-9);
      ASSERT_FALSE(std::isfinite(buildings.roof(now[i].x(), now[i].y())));
      moved += (now[i] - before[i]).norm();
    }
  }
  EXPECT_GT(moved / 20.0, 400.0);  // of 600 m at 1 m/s: they rarely have nowhere to go
  coarse.at(7.0, &buildings);
  const std::vector<Vec2>& there = coarse.at(600.0, &buildings);
  for (std::size_t i = 0; i < there.size(); ++i) EXPECT_NEAR((there[i] - fine.at(600.0, &buildings)[i]).norm(), 0.0, 1e-6);
}

TEST(TargetTracker, KeepsPeopleWhoWalkedWhileUnseen) {
  // Seen, then again 80 s later wherever each has wandered to. The walk's own uncertainty keeps the
  // track, and says honestly how far off it may be. Without it, the same person is counted twice.
  const std::array<double, 4> area{-500.0, -500.0, 500.0, 500.0};
  const Mat2 R = Mat2::Identity();
  int kept = 0, kept_blind = 0, inside = 0;
  for (std::uint64_t seed = 0; seed < 100; ++seed) {
    Walkers person({Vec2::Zero()}, 0.5, area, seed);
    TargetTracker walking, blind;
    walking.setWalk(0.5);
    const auto look = [&](double t) {
      const Vec2 p = person.at(t)[0];
      walking.update({{p, R}}, t);
      blind.update({{p, R}}, t);
    };
    for (int i = 0; i < 5; ++i) look(0.2 * i);
    const Track last = walking.tracksAt(80.0)[0];
    const Vec2 off = person.at(80.0)[0] - last.x;
    inside += off.dot(last.P.inverse() * off) < 9.21 ? 1 : 0;
    for (int i = 0; i < 5; ++i) look(80.0 + 0.2 * i);
    kept += walking.confirmed() == 1 ? 1 : 0;
    kept_blind += blind.confirmed() == 1 ? 1 : 0;
  }
  EXPECT_GE(kept, 90);  // the rest walked so far that a second person is the likelier story
  EXPECT_GE(inside, 97);
  EXPECT_LT(kept_blind, 60);
}
