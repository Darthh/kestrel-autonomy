#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <vector>

#include "kestrel/imm.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/tracking.hpp"

using namespace kestrel;

namespace {

constexpr double kStep = 0.2, kSigma = 3.0, kRate = 9.81 * 0.57735 / 30.0;  // a helicopter at 30 m/s and 30 degrees of bank

// 40 s straight, half a turn, 40 s straight.
struct Racetrack {
  Vec2 p = Vec2::Zero();
  double heading = 0.0, t = 0.0;
  Vec2 v() const { return 30.0 * Vec2(std::cos(heading), std::sin(heading)); }
  bool turning() const { return t > 40.0 && t <= 40.0 + kPi / kRate; }
  void step() {
    if (turning()) heading += kRate * kStep;
    p += v() * kStep;
    t += kStep;
  }
  bool over() const { return t > 80.0 + kPi / kRate; }
};

struct Errors {
  double straight = 0.0, turn = 0.0, nees = 0.0, settled = 0.0;  // m/s RMS velocity error, mean position NEES, s to get over the turn
};

template <class Track>
Errors fly(int seeds, Track make) {
  double straight = 0.0, turn = 0.0, nees = 0.0, settled = 0.0;
  int ns = 0, nt = 0, n = 0;
  for (int seed = 1; seed <= seeds; ++seed) {
    Rng rng(static_cast<std::uint64_t>(seed));
    Racetrack truth;
    auto track = make();
    bool begun = false;
    double late = 0.0;
    while (!truth.over()) {
      truth.step();
      const Vec3 e = rng.normal3(kSigma);
      track.look(truth.p + e.head<2>(), truth.t, begun);
      begun = true;
      if (truth.t < 15.0) continue;  // let it settle
      const double miss = (track.v() - truth.v()).norm();
      if (truth.turning()) turn += miss * miss, ++nt;
      else if (truth.t < 40.0) straight += miss * miss, ++ns;
      else if (miss > 6.0) late = truth.t - 40.0 - kPi / kRate;
      const Vec2 d = track.p() - truth.p;
      nees += d.dot(track.cov().inverse() * d), ++n;
    }
    settled += late;
  }
  return {std::sqrt(straight / ns), std::sqrt(turn / nt), nees / n, settled / seeds};
}

struct Imm {
  ImmTrack f;
  void look(const Vec2& z, double t, bool begun) {
    const Mat2 R = Mat2::Identity() * sq(kSigma);
    if (!begun) return f.start(z, R, t);
    f.predictTo(t);
    f.update(z, R);
  }
  Vec2 p() const { return f.state().head<2>(); }
  Vec2 v() const { return f.state().segment<2>(2); }
  Mat2 cov() const { return f.covariance().topLeftCorner<2, 2>(); }
};
struct Straight {  // the drones' straight-line track, at swarm.cpp's 2 m/s^2
  TargetTrack f;
  void look(const Vec2& z, double t, bool begun) {
    if (!begun) {
      f.x << z, 0.0, 0.0;
      f.P.diagonal() << 9.0, 9.0, 2500.0, 2500.0;
      f.t = t;
      return;
    }
    f.predictTo(t, 2.0);
    f.update(z, Mat2::Identity() * sq(kSigma));
  }
  Vec2 p() const { return f.x.head<2>(); }
  Vec2 v() const { return f.x.tail<2>(); }
  Mat2 cov() const { return f.positionCov(); }
};

}  // namespace

TEST(Imm, FollowsATurnBetterThanAStraightLineTrackAndIsSmootherOutOfIt) {
  const Errors imm = fly(20, [] { return Imm{}; }), line = fly(20, [] { return Straight{}; });
  RecordProperty("imm_turn", std::to_string(imm.turn));
  EXPECT_LT(imm.turn, 0.6 * line.turn) << imm.turn << " " << line.turn;
  EXPECT_LT(imm.straight, 0.8 * line.straight) << imm.straight << " " << line.straight;
  EXPECT_LT(imm.settled, line.settled) << imm.settled << " " << line.settled;
  EXPECT_GT(imm.nees, 1.4);  // an honest 2-D covariance averages 2
  EXPECT_LT(imm.nees, 2.8);
}

TEST(Imm, KnowsWhenItTurnsAndHowFast) {
  Rng rng(3);
  Racetrack truth;
  Imm track;
  double before = 0.0, during = 0.0, after = 0.0, rate = 0.0;
  for (bool begun = false; !truth.over(); begun = true) {
    truth.step();
    track.look(truth.p + rng.normal3(kSigma).head<2>(), truth.t, begun);
    if (truth.t < 39.9) before = track.f.turning();
    else if (truth.t < 40.0 + 0.8 * kPi / kRate) during = track.f.turning(), rate = track.f.turnRate();
    else after = track.f.turning();
  }
  EXPECT_LT(before, 0.3);
  EXPECT_GT(during, 0.9);
  EXPECT_NEAR(rate, kRate, 0.05);
  EXPECT_LT(after, 0.3);
}

TEST(Imm, StaysFiniteThroughLongGapsAndWildLooks) {
  ImmTrack track;
  const Mat2 R = Mat2::Identity() * 9.0;
  track.start(Vec2(0.0, 0.0), R, 0.0);
  double t = 0.0;
  for (const double gap : {0.2, 60.0, 0.2, 1e-9, 5.0}) {
    track.predictTo(t += gap);
    track.update(Vec2(1e6, -1e6), R);
    ASSERT_TRUE(track.state().allFinite() && track.covariance().allFinite());
    EXPECT_GT(track.covariance().llt().matrixL().determinant(), 0.0);
    EXPECT_GT(track.turning(), 0.0);
    EXPECT_LT(track.turning(), 1.0);
  }
}
