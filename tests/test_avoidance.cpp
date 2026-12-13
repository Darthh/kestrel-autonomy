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

// One vehicle flies past a neighbour hovering just beside its path (one landing on its pad, say).
// Returns the closest it came.
double passHovering(bool neighbour_gives_way) {
  const Vec2 hover(150.0, 3.0);
  Vec2 p = Vec2::Zero(), v = Vec2::Zero();
  double closest = std::numeric_limits<double>::infinity();
  const double dt = 0.05;
  for (int k = 0; k < 1200; ++k) {
    const Vec2 to = Vec2(300.0, 0.0) - p;
    const Vec2 pref = to.norm() > 1.0 ? Vec2(to.normalized() * std::min(10.0, to.norm())) : Vec2::Zero();
    const Neighbour nb{hover, Vec2::Zero(), 0.5, neighbour_gives_way};
    Vec2 dv = avoidVelocity(p, v, pref, 0.5, {nb}, AvoidParams{}) - v;
    if (dv.norm() > 5.0 * dt) dv *= 5.0 * dt / dv.norm();  // 5 m/s^2
    v += dv;
    p += v * dt;
    closest = std::min(closest, (p - hover).norm());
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

TEST(Avoidance, TakesAllOfTheAvoidingFromANeighbourThatDoesNotGiveWay) {
  // It must keep 15 m (radius 12 m + 3 sigma of 0.5 m each). Counting on the lander to take
  // half of the avoiding, it cuts inside that (13.4 m); taking all of it, it does not (15.3 m).
  EXPECT_LT(passHovering(true), 14.0);
  EXPECT_GT(passHovering(false), 15.0);
}

TEST(Avoidance, ExpectsANeighbourToHoldWhereItsLegEnds) {
  // 30 m behind a neighbour flying the same way at the same speed: no conflict while it flies
  // on. Told it stops 10 m further on (over its pad, say), the vehicle starts giving way now.
  const Vec2 pref(10.0, 0.0);
  Neighbour ahead{Vec2(30.0, 0.0), pref, 0.5};
  EXPECT_LT((avoidVelocity(Vec2::Zero(), pref, pref, 0.5, {ahead}, AvoidParams{}) - pref).norm(), 1e-9);
  ahead.stops_in = 1.0;
  EXPECT_GT((avoidVelocity(Vec2::Zero(), pref, pref, 0.5, {ahead}, AvoidParams{}) - pref).norm(), 1.0);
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
