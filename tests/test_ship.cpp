#include <gtest/gtest.h>

#include <cstdio>

#include "kestrel/ship.hpp"

using namespace kestrel;

namespace {

struct Worst {
  double roll = 0.0, pitch = 0.0, rate = 0.0;
};

Worst actualWorst(const Ship& ship, double t, double horizon) {
  Worst w;
  for (double s = t; s <= t + horizon; s += 0.05) {
    const DeckState d = ship.at(s);
    w.roll = std::max(w.roll, std::abs(d.roll));
    w.pitch = std::max(w.pitch, std::abs(d.pitch));
    w.rate = std::max(w.rate, std::abs(d.heave_rate));
  }
  return w;
}

}  // namespace

TEST(Ship, MovesAtItsSpeedAndHeaveRateIsTheDerivativeOfHeave) {
  const Ship ship(Vec2(0.0, 0.0), 5.0, 90.0, 4.0, 3);
  EXPECT_NEAR((ship.at(100.0).position - Vec2(0.0, 500.0)).norm(), 0.0, 1e-9);
  for (double t = 10.0; t < 60.0; t += 7.3) {
    const double numeric = (ship.at(t + 1e-4).heave - ship.at(t - 1e-4).heave) / 2e-4;
    EXPECT_NEAR(ship.at(t).heave_rate, numeric, 1e-5);
  }
  EXPECT_EQ(Ship(Vec2::Zero(), 5.0, 90.0, 0.0, 3).at(42.0).roll, 0.0);  // calm sea, still deck
}

TEST(DeckPredictor, PredictedQuietSpellsAreReallyQuiet) {
  constexpr double kRoll = 5.0 * kPi / 180.0, kPitch = 2.5 * kPi / 180.0, kRate = 1.0, kHorizon = 7.0;
  int predicted = 0, really = 0, both = 0, unsafe = 0, total = 0;
  for (std::uint64_t seed = 1; seed <= 10; ++seed) {
    const Ship ship(Vec2::Zero(), 5.0, 90.0, 4.0, seed);
    DeckPredictor p;
    for (int k = 0; k <= 6000; ++k) {  // 10 Hz for 10 minutes
      const double t = 0.1 * k;
      p.add(ship.at(t));
      if (!p.ready() || k % 10 != 0) continue;
      const DeckPredictor::Motion m = p.worstAhead(t, kHorizon);
      const Worst w = actualWorst(ship, t, kHorizon);
      const bool says = m.roll <= kRoll && m.pitch <= kPitch && m.heave_rate <= kRate;
      const bool is = w.roll <= kRoll && w.pitch <= kPitch && w.rate <= kRate;
      ++total;
      predicted += says;
      really += is;
      both += says && is;
      unsafe += says && (w.roll > 1.5 * kRoll || w.pitch > 1.5 * kPitch || w.rate > 1.5 * kRate);
    }
  }
  std::printf("quiet spells: really %d of %d, predicted %d, both %d, predicted but over 1.5x a limit %d\n", really, total,
              predicted, both, unsafe);
  EXPECT_GE(both, really * 7 / 10);     // it finds most real quiet spells
  EXPECT_GE(both, predicted * 7 / 10);  // most spells it predicts are real; the others only just miss
  EXPECT_LE(unsafe, predicted / 50);    // and almost none is badly wrong
}
