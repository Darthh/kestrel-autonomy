#include <gtest/gtest.h>

#include <cmath>

#include "kestrel/autonomy_api.hpp"
#include "kestrel/vehicle.hpp"

using namespace kestrel;

namespace {

// A quad with a 0.5 kg load on 3 m of cable, held at `hold` m by a P-D loop on position.
struct Rig {
  Rig() : rng(1), v(SensorSpec{}, WindSpec{0.0, 270.0, 0.0, 20.0}, flat, rng) {
    v.setRotorModel(RotorSpec{});
    v.setSlungLoad(0.5, 3.0);
  }
  // Returns the longest the cable got.
  double hold(const Vec3& at, double seconds) {
    double longest = 0.0;
    for (int k = 0; k < std::lround(seconds / 0.005); ++k) {
      Vec3 a = 1.0 * (at - v.truth().p) - 1.8 * v.truth().v;
      a.head<2>() = a.head<2>().cwiseMax(-3.0).cwiseMin(3.0);
      a.z() = std::clamp(a.z(), -3.0, 3.0);
      v.step(a, 0.005);
      longest = std::max(longest, (v.slungLoad().p - v.truth().p).norm());
    }
    return longest;
  }
  Terrain flat;
  Rng rng;
  Vehicle v;
};

}  // namespace

TEST(Payload, CableLiftsTheLoadAndCarriesItsWeight) {
  Rig r;
  EXPECT_TRUE(r.v.slungLoad().on_ground);
  r.hold(Vec3(0.0, 0.0, -2.0), 3.0);  // below the cable length: slack, the load stays down
  EXPECT_TRUE(r.v.slungLoad().on_ground);
  EXPECT_EQ(r.v.slungLoad().tension, 0.0);
  const double longest = r.hold(Vec3(0.0, 0.0, -20.0), 30.0);
  EXPECT_LT(longest, 3.0 + 1e-9);  // inextensible
  EXPECT_NEAR(r.v.slungLoad().tension, 0.5 * kGravity, 0.2);
  EXPECT_NEAR(r.v.truth().p.z(), -20.0, 0.3);  // the controller lifts the weight it knows about
  EXPECT_LT(r.v.slungLoad().swing(r.v.truth().p), 0.02);
}

TEST(Payload, SwingsAtThePendulumPeriodAndFallsWhenReleased) {
  Rig r;
  r.hold(Vec3(0.0, 0.0, -20.0), 30.0);
  r.hold(Vec3(6.0, 0.0, -20.0), 2.0);  // a short dash starts the load swinging
  // Time between zero crossings of the load's offset along north, the hook held still.
  std::vector<double> crossings;
  double last = 0.0;
  for (int k = 0; k < 2400; ++k) {
    r.hold(Vec3(6.0, 0.0, -20.0), 0.005);
    const double off = r.v.slungLoad().p.x() - r.v.truth().p.x();
    if (k > 0 && (off > 0.0) != (last > 0.0)) crossings.push_back(k * 0.005);
    last = off;
  }
  ASSERT_GE(crossings.size(), 4u);
  const double period = 2.0 * (crossings.back() - crossings.front()) / static_cast<double>(crossings.size() - 1);
  EXPECT_NEAR(period, 2.0 * kPi * std::sqrt(3.0 / kGravity), 0.4);
  r.v.releaseLoad();
  r.hold(Vec3(6.0, 0.0, -20.0), 4.0);
  ASSERT_TRUE(r.v.slungLoad().landed);
  EXPECT_NEAR(r.v.slungLoad().landed_at.x(), 6.0, 1.5);
  EXPECT_NEAR(r.v.truth().p.z(), -20.0, 1.0);
}

TEST(Payload, DeliverReleasesOnlyOnceTheLoadHangsStillOverThePoint) {
  auto skill = api::makeSkill("deliver", {100.0, 50.0, 10.0});
  api::VehicleView v;
  v.carrying = true;
  v.load_offset = Vec3(0.0, 0.0, 3.0);
  v.position = Vec3(0.0, 0.0, -40.0);
  EXPECT_EQ(skill->tick(v).target.head<2>(), Vec2(100.0, 50.0));
  v.position = Vec3(100.0, 50.0, -40.0);
  skill->tick(v);
  v.position = Vec3(100.0, 50.0, -10.0);
  v.t = 1.0;
  skill->tick(v);  // reached the low hover: settling
  for (int k = 0; k < 20; ++k) {  // swinging: no release
    v.t += 0.1;
    v.load_offset = Vec3(k % 2 ? 1.5 : -1.5, 0.0, 2.6);
    EXPECT_FALSE(skill->tick(v).release);
  }
  bool released = false;
  for (int k = 0; k < 40 && !released; ++k) {
    v.t += 0.1;
    v.load_offset = Vec3(0.0, 0.0, 3.0);
    released = skill->tick(v).release;
  }
  EXPECT_TRUE(released);
  v.carrying = false;
  EXPECT_LT(skill->tick(v).target.z(), -30.0);  // climbs away
  EXPECT_THROW(api::makeSkill("deliver", {1.0, 2.0}), std::invalid_argument);
}
