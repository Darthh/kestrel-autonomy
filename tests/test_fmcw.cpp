// The radar altimeter, the repeater that lies to it, and the check that tells their echoes apart.
#include <gtest/gtest.h>

#include <array>
#include <cmath>
#include <vector>

#include "kestrel/fmcw.hpp"

using namespace kestrel;

namespace {

struct Example {
  std::array<double, 4> x{};
  bool real = false;
  double given = 0.0;  // what the altimeter made of it
};

// Echoes of random looks, half of them with a repeater at work.
std::vector<Example> examples(std::uint64_t seed, int looks) {
  Rng rng(seed);
  RadarAltimeter radar(seed + 1);
  std::vector<Example> out;
  for (int i = 0; i < looks; ++i) {
    const double height = 15.0 + 235.0 * rng.uniform(), way = 2.0 * kPi * rng.uniform(), speed = 3.0 + 17.0 * rng.uniform();
    const std::optional<double> late = i % 2 ? std::optional(6.0 + 60.0 * rng.uniform()) : std::nullopt;
    const auto& look = radar.look(height, {speed * std::cos(way), speed * std::sin(way), rng.normal()}, late, true);
    for (const auto& e : look.echoes) {
      const bool repeated = late && std::abs(e.range - height - *late) < 3.0;
      if (!repeated && std::abs(e.range - height) > 3.0 + 0.2 * height) continue;
      out.push_back({{e.f[0], e.f[1], e.f[2], 1.0}, !repeated, e.real});
    }
  }
  return out;
}

double chance(const std::array<double, 4>& w, const Example& e) {
  double sum = 0.0;
  for (std::size_t i = 0; i < 4; ++i) sum += w[i] * e.x[i];
  return 1.0 / (1.0 + std::exp(-sum));
}

}  // namespace

TEST(Radar, MeasuresHeightAndLosesNoLook) {
  RadarAltimeter radar(3);
  for (const double height : {12.0, 40.0, 120.0, 250.0}) {
    double sum = 0.0, worst = 0.0;
    for (int i = 0; i < 200; ++i) {
      const double off = radar.look(height, {12.0, 0.0, 0.0}, std::nullopt, false).height - height;
      ASSERT_TRUE(std::isfinite(off));
      sum += off / 200;
      worst = std::max(worst, std::abs(off));
    }
    EXPECT_LT(std::abs(sum), 0.5) << height;
    EXPECT_LT(worst, 2.0 + 0.06 * height) << height;
  }
}

TEST(Radar, TheEchoCheckIsAsGoodAsAFreshFit) {
  const auto learn = examples(11, 3000), test = examples(12, 3000);
  std::array<double, 4> w{};
  for (int round = 0; round < 4000; ++round) {
    std::array<double, 4> step{};
    for (const Example& e : learn) {
      const double miss = (e.real ? 1.0 : 0.0) - chance(w, e);
      for (std::size_t i = 0; i < 4; ++i) step[i] += miss * e.x[i] / static_cast<double>(learn.size());
    }
    for (std::size_t i = 0; i < 4; ++i) w[i] += 3.0 * step[i];
  }
  double fresh = 0.0, given = 0.0, wrong_real = 0.0, wrong_false = 0.0, reals = 0.0;
  for (const Example& e : test) {
    fresh += (chance(w, e) >= 0.5) == e.real;
    given += (e.given >= 0.5) == e.real;
    reals += e.real;
    wrong_real += e.real && e.given < 0.5;
    wrong_false += !e.real && e.given >= 0.5;
  }
  const double n = static_cast<double>(test.size());
  EXPECT_GT(given / n, 0.97) << "a fresh fit: " << w[0] << ", " << w[1] << ", " << w[2] << ", " << w[3];
  EXPECT_GT(given / n, fresh / n - 0.005);
  EXPECT_LT(wrong_real / reals, 0.04);
  EXPECT_LT(wrong_false / (n - reals), 0.03);
}

TEST(Radar, KeepsToTheGroundWhileARepeaterLies) {
  for (const double height : {8.0, 80.0, 160.0}) {
    for (const double late : {10.0, 30.0, 80.0}) {
      int kept = 0, taken_in = 0, taken_in_unchecked = 0;
      RadarAltimeter radar(5), open(5);
      for (int i = 0; i < 400; ++i) {
        const Vec3 v(10.0, 0.0, 0.0);
        const double h = radar.look(height, v, late, true).height, o = open.look(height, v, late, false).height;
        kept += std::abs(h - height) < 1.0 + 0.1 * height;
        taken_in += std::abs(h - height - late) < 3.0;
        taken_in_unchecked += std::abs(o - height - late) < 3.0;
      }
      EXPECT_GT(kept, late < 0.2 * height ? 280 : 390) << height << " m, " << late << " m late";  // at first the two run together
      EXPECT_LE(taken_in, 2) << height << " m, " << late << " m late";
      EXPECT_GT(taken_in_unchecked, 200) << height << " m, " << late << " m late";
    }
  }
}
