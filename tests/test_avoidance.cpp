#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <limits>
#include <vector>

#include "kestrel/avoidance.hpp"

using namespace kestrel;

namespace {

// Point-mass vehicles that each steer toward a goal and run avoidVelocity against the others.
// Returns the closest any two came.
double fly(std::vector<Vec2> p, const std::vector<Vec2>& goal, bool avoid, double speed = 10.0) {
  const std::size_t n = p.size();
  std::vector<Vec2> v(n, Vec2::Zero());
  AvoidParams params;
  double closest = std::numeric_limits<double>::infinity();
  const double dt = 0.05;
  for (int k = 0; k < 2400; ++k) {
    std::vector<Vec2> next = v;
    for (std::size_t i = 0; i < n; ++i) {
      const Vec2 to = goal[i] - p[i];
      Vec2 pref = to.norm() > 1.0 ? Vec2(to.normalized() * std::min(speed, to.norm())) : Vec2::Zero();
      std::vector<Neighbour> others;
      for (std::size_t j = 0; j < n; ++j) {
        if (j != i) others.push_back({p[j], v[j], 0.5});
      }
      const Vec2 want = avoid ? avoidVelocity(p[i], v[i], pref, 0.5, others, params) : pref;
      Vec2 dv = want - v[i];
      if (dv.norm() > 5.0 * dt) dv *= 5.0 * dt / dv.norm();  // 5 m/s^2
      next[i] = v[i] + dv;
    }
    v = next;
    for (std::size_t i = 0; i < n; ++i) p[i] += v[i] * dt;
    for (std::size_t i = 0; i < n; ++i) {
      for (std::size_t j = i + 1; j < n; ++j) closest = std::min(closest, (p[i] - p[j]).norm());
    }
  }
  return closest;
}

}  // namespace

TEST(Avoidance, LeavesAClearPathAlone) {
  const Vec2 pref(10.0, 0.0);
  const Vec2 out = avoidVelocity(Vec2::Zero(), pref, pref, 0.5, {{Vec2(0.0, 200.0), Vec2::Zero(), 0.5}}, AvoidParams{});
  EXPECT_LT((out - pref).norm(), 1e-9);
}

TEST(Avoidance, HeadOnPairPassesWithRoomToSpare) {
  const std::vector<Vec2> start = {Vec2(0, 0), Vec2(300, 0)};
  const std::vector<Vec2> goal = {Vec2(300, 0), Vec2(0, 0)};
  EXPECT_LT(fly(start, goal, false), 1.0);       // without avoidance they meet
  EXPECT_GT(fly(start, goal, true), 0.9 * 15.0);  // radius 12 m + 3 sigma of 0.5 m each
}

TEST(Avoidance, SixVehiclesSwappingAcrossACircleKeepApart) {
  std::vector<Vec2> start, goal;
  for (int i = 0; i < 6; ++i) {
    const double a = 2.0 * kPi * i / 6;
    start.emplace_back(150.0 * std::cos(a), 150.0 * std::sin(a));
    goal.push_back(-start.back());
  }
  EXPECT_LT(fly(start, goal, false), 1.0);
  EXPECT_GT(fly(start, goal, true), 0.75 * 15.0);
}
