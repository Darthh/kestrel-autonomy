#include <gtest/gtest.h>

#include "kestrel/trajectory.hpp"

using namespace kestrel;

TEST(MinSnap, PassesEveryWaypointAndStopsAtSharpCornersAndTheEnd) {
  // A lawnmower: two long lanes and a short crossover, starting already moving.
  const std::vector<Vec3> pts{Vec3(0, 0, -40), Vec3(300, 0, -40), Vec3(300, 60, -40), Vec3(0, 60, -40)};
  const Vec3 v0(2.0, 0.0, 0.0);
  const MinSnapTrajectory traj(pts, v0, 10.0, 2.0);
  for (std::size_t i = 0; i < pts.size(); ++i) EXPECT_LT((traj.at(traj.timeAt(i)).p - pts[i]).norm(), 1e-6) << i;
  EXPECT_LT((traj.at(traj.duration()).v).norm(), 1e-6);
  EXPECT_LT((traj.at(traj.duration()).a).norm(), 1e-6);
  EXPECT_LT((traj.at(0.0).v - v0).norm(), 1.0);  // v0 / the time stretch, if any
  double v_max = 0.0, a_max = 0.0;
  for (double t = 0.0; t <= traj.duration(); t += 0.01) {
    v_max = std::max(v_max, static_cast<double>(traj.at(t).v.norm()));
    a_max = std::max(a_max, static_cast<double>(traj.at(t).a.norm()));
  }
  EXPECT_LE(v_max, 11.0 * 1.01);
  EXPECT_LE(a_max, 2.2 * 1.01);
  EXPECT_GT(v_max, 8.0);  // not stretched needlessly
  for (std::size_t i = 1; i + 1 < pts.size(); ++i) EXPECT_LT(traj.at(traj.timeAt(i)).v.norm(), 1e-6);  // 90 degrees: from rest
  // Taken from rest, each straight leg stays on its line: no swing outside the lanes.
  for (double t = 0.0; t <= traj.duration(); t += 0.1) {
    const Vec3 p = traj.at(t).p;
    EXPECT_GT(p.x(), -1.0);
    EXPECT_LT(p.x(), 301.0);
    EXPECT_GT(p.y(), -0.5);
    EXPECT_LT(p.y(), 60.5);
  }
}

TEST(MinSnap, FliesThroughGentleCornersWithoutKinks) {
  const std::vector<Vec3> pts{Vec3(0, 0, -40), Vec3(150, 20, -40), Vec3(300, 0, -40), Vec3(450, 30, -40)};
  const MinSnapTrajectory traj(pts, Vec3::Zero(), 10.0, 2.0);
  for (std::size_t i = 1; i + 1 < pts.size(); ++i) {
    const double t = traj.timeAt(i);
    EXPECT_LT((traj.at(t).p - pts[i]).norm(), 1e-6);
    EXPECT_GT(traj.at(t).v.norm(), 5.0);  // through, at speed
    EXPECT_LT((traj.at(t - 1e-6).v - traj.at(t + 1e-6).v).norm(), 1e-3);  // velocity and acceleration continuous
    EXPECT_LT((traj.at(t - 1e-6).a - traj.at(t + 1e-6).a).norm(), 1e-3);
  }
  double a_max = 0.0;
  for (double t = 0.0; t <= traj.duration(); t += 0.01) a_max = std::max(a_max, static_cast<double>(traj.at(t).a.norm()));
  EXPECT_LE(a_max, 2.2 * 1.01);
}

TEST(MinSnap, RejectsDegenerateInput) {
  EXPECT_THROW(MinSnapTrajectory({Vec3::Zero()}, Vec3::Zero(), 10.0, 2.0), std::invalid_argument);
  EXPECT_THROW(MinSnapTrajectory({Vec3::Zero(), Vec3(0.1, 0, 0)}, Vec3::Zero(), 10.0, 2.0), std::invalid_argument);
}
