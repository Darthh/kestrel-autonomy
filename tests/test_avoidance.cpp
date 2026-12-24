#include <gtest/gtest.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <vector>

#include "kestrel/avoidance.hpp"

using namespace kestrel;

namespace {

// Point-mass vehicles that each steer toward a goal and run avoidVelocity against the others.
// Returns the closest any two came.
double fly(std::vector<Vec3> p, const std::vector<Vec3>& goal, bool avoid, double speed = 10.0) {
  const std::size_t n = p.size();
  std::vector<Vec3> v(n, Vec3::Zero());
  AvoidParams params;
  double closest = std::numeric_limits<double>::infinity();
  const double dt = 0.05;
  for (int k = 0; k < 2400; ++k) {
    std::vector<Vec3> next = v;
    for (std::size_t i = 0; i < n; ++i) {
      const Vec3 to = goal[i] - p[i];
      Vec3 pref = to.norm() > 1.0 ? Vec3(to.normalized() * std::min(speed, to.norm())) : Vec3::Zero();
      std::vector<Neighbour> others;
      for (std::size_t j = 0; j < n; ++j) {
        if (j != i) others.push_back({p[j], v[j], 0.5});
      }
      const Vec3 want = avoid ? avoidVelocity(p[i], v[i], pref, 0.5, others, params) : pref;
      Vec3 dv = want - v[i];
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

// One vehicle flies past a neighbour hovering just beside its path (one landing on its pad, say),
// turning only. Returns the closest it came.
double passHovering(bool neighbour_gives_way) {
  const Vec3 hover(150.0, 3.0, 0.0);
  Vec3 p = Vec3::Zero(), v = Vec3::Zero();
  AvoidParams level;
  level.max_climb = 0.0;
  double closest = std::numeric_limits<double>::infinity();
  const double dt = 0.05;
  for (int k = 0; k < 1200; ++k) {
    const Vec3 to = Vec3(300.0, 0.0, 0.0) - p;
    const Vec3 pref = to.norm() > 1.0 ? Vec3(to.normalized() * std::min(10.0, to.norm())) : Vec3::Zero();
    const Neighbour nb{hover, Vec3::Zero(), 0.5, neighbour_gives_way};
    Vec3 dv = avoidVelocity(p, v, pref, 0.5, {nb}, level) - v;
    if (dv.norm() > 5.0 * dt) dv *= 5.0 * dt / dv.norm();  // 5 m/s^2
    v += dv;
    p += v * dt;
    closest = std::min(closest, (p - hover).norm());
  }
  return closest;
}

// A drone flying north at 10 m/s meets an intruder head-on at 30 m/s, `above` metres higher,
// that never gives way and is known only through a 3 m track. Returns the closest it came
// as a share of the protected cylinder: below 1, inside it.
double meetIntruder(double above, bool avoid) {
  AvoidParams params;
  const double sigma = 0.5, track = 3.0;
  const double r = params.radius + 3.0 * (sigma + track), h = params.height + 3.0 * (sigma + track);
  Vec3 p = Vec3::Zero(), v(10.0, 0.0, 0.0), q(900.0, 0.0, -above);
  const Vec3 w(-30.0, 0.0, 0.0);
  double closest = std::numeric_limits<double>::infinity();
  const double dt = 0.05;
  for (int k = 0; k < 800; ++k) {
    const Vec3 pref(10.0, 0.0, 0.0);
    const Neighbour intruder{q, w, track, false};
    Vec3 dv = (avoid ? avoidVelocity(p, v, pref, sigma, {intruder}, params) : pref) - v;
    if (dv.norm() > 5.0 * dt) dv *= 5.0 * dt / dv.norm();  // 5 m/s^2
    v += dv;
    p += v * dt;
    q += w * dt;
    const Vec3 d = p - q;
    closest = std::min(closest, std::max(d.head<2>().norm() / r, std::abs(d.z()) / h));
  }
  return closest;
}

}  // namespace

TEST(Avoidance, LeavesAClearPathAlone) {
  const Vec3 pref(10.0, 0.0, 0.0);
  const Vec3 out = avoidVelocity(Vec3::Zero(), pref, pref, 0.5, {{Vec3(0.0, 200.0, 0.0), Vec3::Zero(), 0.5}}, AvoidParams{});
  EXPECT_LT((out - pref).norm(), 1e-9);
}

TEST(Avoidance, HeadOnPairPassesWithRoomToSpare) {
  const std::vector<Vec3> start = {Vec3(0, 0, 0), Vec3(300, 0, 0)};
  const std::vector<Vec3> goal = {Vec3(300, 0, 0), Vec3(0, 0, 0)};
  EXPECT_LT(fly(start, goal, false), 1.0);       // without avoidance they meet
  EXPECT_GT(fly(start, goal, true), 0.9 * 15.0);  // radius 12 m + 3 sigma of 0.5 m each
}

TEST(Avoidance, TakesAllOfTheAvoidingFromANeighbourThatDoesNotGiveWay) {
  // From a neighbour that gives way it takes half of the swerve, from one that does not all of
  // it; flying past a lander, it keeps 15 m (radius 12 m + 3 sigma of 0.5 m each).
  AvoidParams level;
  level.max_climb = 0.0;
  const Vec3 pref(10.0, 0.0, 0.0);
  Neighbour nb{Vec3(40.0, 3.0, 0.0), Vec3::Zero(), 0.5, true};
  const double half = (avoidVelocity(Vec3::Zero(), pref, pref, 0.5, {nb}, level) - pref).norm();
  nb.gives_way = false;
  EXPECT_GT((avoidVelocity(Vec3::Zero(), pref, pref, 0.5, {nb}, level) - pref).norm(), 1.5 * half);
  EXPECT_GT(passHovering(false), 15.0);
}

TEST(Avoidance, ExpectsANeighbourToHoldWhereItsLegEnds) {
  // 30 m behind a neighbour flying the same way at the same speed: no conflict while it flies
  // on. Told it stops 10 m further on (over its pad, say), the vehicle starts giving way now.
  const Vec3 pref(10.0, 0.0, 0.0);
  Neighbour ahead{Vec3(30.0, 0.0, 0.0), pref, 0.5};
  EXPECT_LT((avoidVelocity(Vec3::Zero(), pref, pref, 0.5, {ahead}, AvoidParams{}) - pref).norm(), 1e-9);
  ahead.stops_in = 1.0;
  EXPECT_GT((avoidVelocity(Vec3::Zero(), pref, pref, 0.5, {ahead}, AvoidParams{}) - pref).norm(), 1.0);
}

TEST(Avoidance, SixVehiclesSwappingAcrossACircleKeepApart) {
  std::vector<Vec3> start, goal;
  for (int i = 0; i < 6; ++i) {
    const double a = 2.0 * kPi * i / 6;
    start.emplace_back(150.0 * std::cos(a), 150.0 * std::sin(a), 0.0);
    goal.push_back(-start.back());
  }
  EXPECT_LT(fly(start, goal, false), 1.0);
  EXPECT_GT(fly(start, goal, true), 0.75 * 15.0);
}

TEST(Avoidance, LeavesAVehicleAtAnotherAltitudeAlone) {
  // Head-on, 20 m above: outside the 8 m + 3 sigma height of the protected cylinder.
  const Vec3 pref(10.0, 0.0, 0.0);
  Neighbour above{Vec3(60.0, 0.0, -20.0), Vec3(-10.0, 0.0, 0.0), 0.5};
  EXPECT_LT((avoidVelocity(Vec3::Zero(), pref, pref, 0.5, {above}, AvoidParams{}) - pref).norm(), 1e-9);
  above.p.z() = -5.0;  // 5 m above: inside it
  EXPECT_GT((avoidVelocity(Vec3::Zero(), pref, pref, 0.5, {above}, AvoidParams{}) - pref).norm(), 1.0);
}

TEST(Avoidance, ClearsANonCooperativeIntruderKnownOnlyFromATrack) {
  EXPECT_LT(meetIntruder(0.0, false), 0.1);  // without avoidance it flies straight into it
  EXPECT_LT(meetIntruder(5.0, false), 0.5);
  EXPECT_GT(meetIntruder(0.0, true), 0.9);   // head-on at the same altitude: clear of the cylinder
  EXPECT_GT(meetIntruder(5.0, true), 0.9);   // 5 m above: free to go under it as well as around
}

// Two drones that turn onto a head-on course 27.5 m apart at 8 m/s, each settling on a new
// velocity with a 1 s lag (and at most 5 m/s^2), as the simulated vehicles do. Judging
// candidates as if they were flown at once, braking straight at each other looks safe and
// they stop too close; allowing for the lag, they swerve and keep the radius.
TEST(Avoidance, AllowingForTheVelocityLagSwervesInsteadOfBrakingHeadOn) {
  const auto closest = [](double lag, double gap) {
    AvoidParams params;
    params.lag = lag;
    std::array<Vec3, 2> p{Vec3(0.0, 0.0, -50.0), Vec3(gap, 0.0, -50.0)};
    std::array<Vec3, 2> v{Vec3(8.0, 0.0, 0.0), Vec3(-8.0, 0.0, 0.0)};
    std::array<Vec3, 2> held{Vec3::Constant(std::nan("")), Vec3::Constant(std::nan(""))};
    double nearest = (p[0] - p[1]).norm();
    const double dt = 0.02;
    for (int k = 0; k < 500; ++k) {
      std::array<Vec3, 2> next = v;
      for (std::size_t i = 0; i < 2; ++i) {
        const std::size_t j = 1 - i;
        const Vec3 want = avoidVelocity(p[i], v[i], v[i], 0.3, {{p[j], v[j], 0.3}}, params, held[i]);
        held[i] = want;
        Vec3 a = (want - v[i]) / 1.0;
        if (a.norm() > 5.0) a *= 5.0 / a.norm();
        next[i] = v[i] + a * dt;
      }
      v = next;
      for (std::size_t i = 0; i < 2; ++i) p[i] += v[i] * dt;
      nearest = std::min(nearest, (p[0] - p[1]).norm());
    }
    return nearest;
  };
  // 27.5 m: judged as if flown at once they pass 11.1 m apart; allowing for the lag, 13.1 m.
  EXPECT_LT(closest(0.0, 27.5), 12.0);
  EXPECT_GT(closest(1.0, 27.5), 12.5);
  EXPECT_GT(closest(1.0, 40.0), 13.0);  // and with room to spare nothing is lost
}

TEST(Avoidance, DronesFarAwayChangeNothing) {
  AvoidParams params;
  for (int k = 0; k < 64; ++k) {
    const double a = 0.1 * k;
    Neighbour close;
    close.p = Vec3(40.0 * std::cos(a), 40.0 * std::sin(a), 0.0);
    close.v = -0.15 * close.p;
    std::vector<Neighbour> crowd{close};
    const Vec3 alone = avoidVelocity(Vec3::Zero(), Vec3(5, 0, 0), Vec3(6, 1, 0), 0.5, crowd, params);
    for (int i = 0; i < 60; ++i) {
      Neighbour far;
      far.p = Vec3(2000.0 + 30.0 * i, -900.0, 0.0);
      far.v = Vec3(-8, 0, 0);
      crowd.insert(crowd.begin() + i / 2, far);
    }
    EXPECT_EQ(avoidVelocity(Vec3::Zero(), Vec3(5, 0, 0), Vec3(6, 1, 0), 0.5, crowd, params), alone) << k;
  }
}

// A helicopter in a turn may straighten out at any moment. Whatever moment it picks, the chosen velocity keeps clear.
TEST(Avoidance, KeepsClearOfEveryWayOutOfATurn) {
  AvoidParams params;
  const Vec3 v(-10.0, 0.0, 0.0);
  Neighbour helo;
  helo.p = Vec3(38.0, 222.0, 0.0), helo.v = Vec3(5.0, -29.5, 0.0), helo.gives_way = false;  // passes well behind if it flies straight on
  EXPECT_EQ(avoidVelocity(Vec3::Zero(), v, v, 0.0, {helo}, params), v);
  helo.turn = -0.19;  // anticlockwise from above: round onto our heading, from behind
  const Vec3 u = avoidVelocity(Vec3::Zero(), v, v, 0.0, {helo}, params);
  EXPECT_NE(u, v);
  const auto closest = [&](const Vec3& ours, double straightens) {
    Vec3 d = helo.p;
    double heading = std::atan2(helo.v.y(), helo.v.x()), least = 1e9;
    for (double t = 0.0; t < 12.0; t += 0.01) {
      if (t < straightens) heading += helo.turn * 0.01;
      d += (helo.v.norm() * Vec3(std::cos(heading), std::sin(heading), 0.0) - ours) * 0.01;
      if (std::abs(d.z()) < params.height) least = std::min(least, d.head<2>().norm());
    }
    return least;
  };
  double kept = 1e9, before = 1e9;
  for (double straightens = 0.0; straightens <= 12.0; straightens += 0.5) {
    kept = std::min(kept, closest(u, straightens)), before = std::min(before, closest(v, straightens));
  }
  EXPECT_LT(before, 5.0);
  EXPECT_GT(kept, params.radius - 1.0);  // the arc is taken as one-second chords
}
