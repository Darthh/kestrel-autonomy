#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/lidar_odometry.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/scene.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

constexpr double kPeriod = 0.2;
constexpr int kColumns = 180, kRowsUp = 6;

// NED metres. The drone sets out from x = 0, at y = 0 and its height above z = 0.
const Box kFloor{Vec3(-500, -500, 0), Vec3(500, 500, 1)}, kRoof{Vec3(-500, -500, -10), Vec3(500, 500, -9)};
const std::vector<Box> kTunnel{kFloor, kRoof, {Vec3(-500, 9, -9), Vec3(500, 10, 0)}, {Vec3(-500, -10, -9), Vec3(500, -9, 0)}};
const std::vector<Box> kRoom{kFloor, kRoof, {Vec3(-20, 12, -9), Vec3(60, 13, 0)}, {Vec3(-20, -16, -9), Vec3(60, -15, 0)},
                             {Vec3(60, -16, -9), Vec3(61, 13, 0)}, {Vec3(-21, -16, -9), Vec3(-20, 13, 0)}};
// Two long shelves with an aisle between them, whose fronts the drone passes.
std::vector<Box> shelves(double front) {
  return {kFloor, kRoof, {Vec3(front, 8, -9), Vec3(200, 14, 0)}, {Vec3(front, -14, -9), Vec3(200, -8, 0)}};
}

struct Drift {
  Vec3 total = Vec3::Zero();         // m, all errors of the path added up, in the world frame
  double nis = 0.0;                  // mean
  Vec3 clear = Vec3::Zero();         // m, those of the turns that say they show every direction
  int matched = 0;                   // turns that gave a path
  std::vector<int> unseen = std::vector<int>(4);
};

// Flies 12 s at 4 m/s along x while turning, told all the time that it goes half a metre per second slower.
// Half way it may be thrown `jump` m aside, or see nothing but the floor for `blind` turns.
Drift fly(const std::vector<Box>& world, double height, double jump = 0.0, int blind = 0) {
  const std::vector<Box> floor{kFloor};
  LidarOdometry lidar(0.1);
  Rng rng(3);
  const Vec3 v(4.0, 0.1, 0.0), wrong(-0.5, 0.2, 0.1);
  Vec3 p(0.0, 0.0, -height);
  Mat3 R = expRot(Vec3(0.0, 0.0, 0.1)), before = R;
  Drift d;
  for (int k = 0; k < 60; ++k) {
    const bool jumps = jump > 0.0 && k == 30;
    if (k > 0) {
      p += v * kPeriod + (jumps ? Vec3(0.0, jump, 0.0) : Vec3(Vec3::Zero()));
      R = R * expRot(Vec3(0.01 * std::sin(0.3 * k), 0.01 * std::cos(0.2 * k), 0.02));
    }
    LidarTurn turn{2 * kRowsUp + 1, {}};
    for (int i = 0; i < kColumns; ++i) {
      for (int j = -kRowsUp; j <= kRowsUp; ++j) {
        const double az = 2.0 * kPi * (i + std::fmod(0.618034 * k, 1.0)) / kColumns, el = j * 5.0 * kPi / 180.0;
        const Vec3 dir(std::cos(el) * std::cos(az), std::cos(el) * std::sin(az), -std::sin(el));
        turn.echoes.emplace_back((traceBoxes(k >= 30 && k < 30 + blind ? floor : world, p, R * dir, 120.0).distance + rng.normal(0.1)) * dir);  // NaN for a miss
      }
    }
    const Vec3 moved = k > 0 ? Vec3(before.transpose() * ((v + wrong) * kPeriod)) : Vec3(Vec3::Zero());
    const auto m = lidar.add(turn, before.transpose() * R * expRot(rng.normal3(0.002)), moved);
    if (m && !jumps) {
      const Vec3 e = m->path - before.transpose() * v * kPeriod;
      d.total += before * e;
      if (m->unseen == 0) d.clear += before * e;
      d.nis += e.dot(m->cov.inverse() * e);
      ++d.unseen[static_cast<std::size_t>(m->unseen)];
      ++d.matched;
    }
    before = R;
  }
  d.nis /= std::max(1, d.matched);
  return d;
}

Scenario load(const std::string& name) {
  return Scenario::fromConfig(Config::load(std::string(KESTREL_SCENARIO_DIR) + "/" + name + ".cfg"));
}

}  // namespace

TEST(LidarOdometry, FindsItsWayInARoomWhateverItIsTold) {
  const Drift d = fly(kRoom, 4.0);
  EXPECT_GT(d.matched, 55);
  EXPECT_GT(d.unseen[0], 50);
  EXPECT_LT(d.total.norm(), 0.3);  // as it is told, it would be 6 m off
  EXPECT_LT(d.nis, 4.0);  // 3 when its noise is what it says
}

// Nothing in a bare tunnel changes along it. The noise of the walls seems to say that the drone stands still,
// and a matcher that believed it would report so with confidence.
TEST(LidarOdometry, SaysThatABareTunnelDoesNotShowTheWayAlongIt) {
  const Drift d = fly(kTunnel, 4.0);
  EXPECT_GT(d.matched, 55);
  EXPECT_EQ(d.unseen[0], 0);
  EXPECT_NEAR(d.total.x(), -0.5 * kPeriod * d.matched, 0.5);  // as it was told, and no opinion of its own
  EXPECT_LT(d.total.tail<2>().norm(), 0.3);
  EXPECT_LT(d.nis, 3.0);
}

TEST(LidarOdometry, SeesOnlyItsHeightOverAFieldAndNothingFromHighUp) {
  const Drift low = fly({kFloor}, 5.0);
  EXPECT_GT(low.unseen[2], 50);
  EXPECT_LT(std::abs(low.total.z()), 0.2);
  EXPECT_EQ(fly({kFloor}, 80.0).matched, 0);
}

// Past the corner, echoes from the side of a shelf come from the place where its front was. Laid on the
// front, they say that the drone hardly moves. Where the front lies in its cell decides how many do.
TEST(LidarOdometry, IsNotHeldBackByACornerItPasses) {
  double worst = 0.0;
  for (const double front : {10.0, 10.4, 10.8, 11.2, 11.6}) {
    const Drift d = fly(shelves(front), 4.0);
    EXPECT_GT(d.unseen[0], 5);   // the fronts show the way until they are passed
    EXPECT_GT(d.unseen[1], 30);  // and then nothing does
    worst = std::max(worst, std::abs(d.clear.x()));
  }
  EXPECT_LT(worst, 0.15);
}

// For four turns it sees only the floor, and is told a path that is 0.1 m short each time. Then the walls are back
// and set right 0.4 m at once. That is not how far it flew in that turn, which must not claim to know.
TEST(LidarOdometry, DoesNotTakeWhatItMissedForSpeed) {
  const Drift d = fly(kRoom, 4.0, 0.0, 4);
  EXPECT_GT(d.unseen[0], 45);
  EXPECT_GE(d.unseen[2], 4);
  EXPECT_LT(std::abs(d.clear.x()), 0.15);
}

// Thrown 3 m aside between two turns, it finds nothing where it should be and starts afresh.
TEST(LidarOdometry, StartsAfreshWhenNothingFits) {
  const Drift d = fly(kRoom, 4.0, 3.0);
  EXPECT_LT(d.matched, 59);
  EXPECT_GT(d.matched, 45);
  EXPECT_LT(d.nis, 4.0);
}

TEST(LidarOdometry, CarriesADroneThroughAnUnlitGarage) {
  Scenario s = load("dark_garage");
  EXPECT_EQ(runScenario(s, 1).outcome, "completed");
  s.lidar_odometry = false;
  EXPECT_NE(runScenario(s, 1).outcome, "completed");
}

TEST(LidarOdometry, DoesNotNeedASlowCamera) {
  // What a turn says is half a turn old. A filter that remembers no longer than the camera is late would refuse all of it.
  Scenario s = load("dark_garage");
  s.sensors.vo_delay = 0.0;
  const RunResult r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "completed");
  for (const Event& e : r.events) EXPECT_NE(e.kind, "lidar_isolated");
}
