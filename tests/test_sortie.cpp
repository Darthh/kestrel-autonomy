#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <functional>
#include <string>

#include "kestrel/math.hpp"
#include "kestrel/sortie.hpp"

using namespace kestrel;
using namespace kestrel::sortie;

namespace {

// Flat land, with a wall from x = 100 and a roof of 10 m from x = -100 down.
class Field : public Ground {
 public:
  double height(double x, double) const override { return slope * x; }
  std::optional<double> roof(double x, double) const override { return x < -100 ? std::optional(10.0) : std::nullopt; }
  bool water(double, double) const override { return wet; }
  std::string collision(double x, double, double z) const override {
    return (x > 100 && z < 50) || (x < -100 && z < 10) ? "Hit a building" : "";
  }
  double slope = 0.0;
  bool wet = false;
};

class Sortie : public testing::Test {
 protected:
  Sortie() {
    f.s.limits[0] = {15, 5, 3, 29, 70};
    f.s.limits[1] = {30, 9, 6, 48, 85};
    f.s.limits[2] = {0, 0, 0, 45, 85};
    f.reset(0, 0, 0, 38);
  }
  void fly(double seconds, const Sticks& sticks = {}, const std::function<bool()>& until = [] { return false; }) {
    for (int i = 0; i < seconds / kTick && !until(); ++i) f.step(sticks);
  }
  void mode(Mode m) { f.s.mode = static_cast<double>(m); }
  Phase phase() const { return static_cast<Phase>(static_cast<int>(f.s.phase)); }
  Field field;
  Flight f{field};
};

TEST_F(Sortie, HoversCruisesAndBrakes) {
  fly(5);
  EXPECT_LT(f.s.trip, 0.01);
  EXPECT_NEAR(f.s.agl, 38, 0.01);
  EXPECT_LT(f.s.battery, 100);
  for (const auto& [m, speed] : {std::pair{Mode::Normal, 15.0}, std::pair{Mode::Sport, 30.0}}) {
    mode(m);
    f.reset(0, 0, 0, 38);
    fly(8, {1, 0, 0, 0});
    EXPECT_NEAR(f.s.v, speed, 0.1);
    EXPECT_LT(f.s.pitch, 0);
    const double before = f.s.y;
    fly(60, {1, 0, 0, 0});
    EXPECT_NEAR(f.s.y - before, speed * 60, 0.2);
    EXPECT_NEAR(f.s.time, 68, 1e-3);
    fly(7);
    EXPECT_LT(f.s.v, 0.05);
  }
}

TEST_F(Sortie, LandsSoftlyAndTakesOffAgain) {
  f.reset(0, 0, 0, 10);
  fly(10, {0, 0, -1, 0});
  EXPECT_TRUE(f.s.grounded);
  EXPECT_EQ(f.outcome(), "");
  EXPECT_LT(f.s.touch, 2);
  fly(2, {0, 0, 1, 0});
  EXPECT_GT(f.s.agl, 6);
  EXPECT_FALSE(f.s.grounded);
}

TEST_F(Sortie, StandsOnAFlatRoof) {
  f.reset(-150, 0, 0, 5);
  EXPECT_TRUE(f.s.above_roof);
  fly(8, {0, 0, -1, 0});
  EXPECT_TRUE(f.s.grounded);
  EXPECT_NEAR(f.s.z, 10 + kSkid, 1e-9);
}

TEST_F(Sortie, AFastCrashEndsTheFlightAndASlowBumpDoesNot) {
  mode(Mode::Sport);
  f.reset(0, 0, kPi / 2, 38);
  fly(20, {1, 0, 0, 0});
  EXPECT_EQ(f.outcome(), "Hit a building");
  EXPECT_TRUE(f.s.burns);
  const double time = f.s.time, since = f.s.since;
  fly(1);
  EXPECT_NEAR(f.s.time - time, 1, 0.01);
  EXPECT_NEAR(f.s.since - since, 1, 0.01);

  f.reset(0, 0, kPi / 2, 38);
  EXPECT_EQ(f.outcome(), "");
  EXPECT_LT(f.s.since, 0);
  fly(30, {0.2, 0, 0, 0});
  EXPECT_EQ(f.outcome(), "");
  EXPECT_LE(f.s.x, 100);
}

TEST_F(Sortie, WaterAndSlopesWreckIt) {
  field.wet = true;
  f.reset(0, 0, 0, 5);
  fly(8, {0, 0, -1, 0});
  EXPECT_EQ(f.outcome(), "Lost in the water");
  EXPECT_FALSE(f.s.burns);
  field.wet = false;
  field.slope = 0.1;
  f.s.span = 3;
  f.reset(0, 0, 0, 5);
  fly(8, {0, 0, -1, 0});
  EXPECT_EQ(f.outcome(), "Ground too uneven to land on");
}

TEST_F(Sortie, AnEmptyBatteryBringsItDown) {
  // The Wild Hornets drone hovers for about ten minutes.
  f.s.profile = 7;
  f.reset(0, 0, 0, 38);
  fly(1200, {}, [this] { return f.s.over != 0; });
  EXPECT_EQ(f.outcome(), "Battery empty");
  EXPECT_EQ(f.s.agl, 0);
}

TEST_F(Sortie, GoesNoFurtherThanTheMap) {
  f.reset(0, kHalf - 3, 0, 60);
  fly(3, {1, 0, 0, 0});
  EXPECT_EQ(f.s.y, kHalf);
  EXPECT_EQ(f.outcome(), "");
  fly(3, {-1, 0, 0, 0});
  EXPECT_LT(f.s.y, kHalf - 10);
}

TEST_F(Sortie, ThePracticeEndsInTheCircleOnly) {
  f.s.mission = 1;
  // The pad lies west of the roof's edge here, so move the roof out of the way.
  class Plain : public Field {
    std::optional<double> roof(double, double) const override { return std::nullopt; }
    std::string collision(double, double, double) const override { return ""; }
  } plain;
  Flight g{plain};
  g.s = f.s;
  for (const double off : {kPadRadius + 1, kPadRadius - 1}) {
    g.reset(kPadX + off, kPadY, 0, 5);
    for (int i = 0; i < 8 / kTick; ++i) g.step({0, 0, -1, 0});
    EXPECT_TRUE(g.s.grounded);
    EXPECT_EQ(g.outcome(), off < kPadRadius ? "Landed on the pad" : "");
  }
}

TEST_F(Sortie, TheStrikeRunsFromTheSearchToTheBase) {
  f.seek(0, 0, 0.25);
  f.reset(kPadX, kPadY, 0, 900);
  EXPECT_EQ(phase(), Phase::Search);
  EXPECT_STREQ(f.area(), "Orikhovo-Vasylivka");
  EXPECT_NEAR(f.s.launcher_yaw, kPi / 2, 1e-12);
  EXPECT_EQ(f.task(), "Fly to the search area");
  EXPECT_NEAR(f.s.range, std::hypot(f.s.area_x - kPadX, f.s.area_y - kPadY), 1e-9);
  EXPECT_TRUE(std::isinf(f.s.left));
  f.s.x = f.s.area_x;
  f.s.y = f.s.area_y;
  fly(kTick);
  EXPECT_EQ(f.task(), "Find the Buk");
  const Vec2 launcher(f.s.launcher_x, f.s.launcher_y);
  EXPECT_TRUE(f.mark(std::nullopt, 0));
  EXPECT_FALSE(f.mark(launcher + Vec2(61, 0), 40));
  EXPECT_TRUE(f.mark(launcher, 13));
  EXPECT_EQ(phase(), Phase::Search) << "too small in the picture to be told from a truck";
  EXPECT_TRUE(f.mark(launcher - Vec2(0, 59), 14));
  EXPECT_EQ(phase(), Phase::Inbound);
  EXPECT_EQ(f.s.left, 30);
  EXPECT_TRUE(f.s.tracking);
  f.s.time += 29.9;
  fly(kTick);
  EXPECT_EQ(phase(), Phase::Inbound);
  f.s.time += 0.2;
  fly(kTick);
  EXPECT_EQ(phase(), Phase::Home);
  f.s.x = kPadX + 255;
  f.s.y = kPadY;
  fly(kTick);
  EXPECT_EQ(f.outcome(), "");
  f.s.x = kPadX + 245;
  fly(kTick);
  EXPECT_EQ(f.outcome(), "Back at base");
  f.giveUp();
  EXPECT_EQ(f.task(), "");
}

TEST_F(Sortie, EveryFieldOfTheStateHasAName) {
  const std::string names = kFields;
  EXPECT_EQ(static_cast<std::size_t>(std::count(names.begin(), names.end(), ' ')), offsetof(State, profile) / sizeof(double));
}

}  // namespace
