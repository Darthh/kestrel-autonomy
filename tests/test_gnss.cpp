#include <gtest/gtest.h>

#include "kestrel/gnss.hpp"
#include "kestrel/rng.hpp"

using namespace kestrel;

namespace {

std::vector<double> ranges(const std::vector<Satellite>& sats, const Vec3& p, double clock, double sigma, Rng& rng) {
  std::vector<double> rho;
  for (const Satellite& s : sats) rho.push_back(-s.los.dot(p) + clock + rng.normal(sigma));
  return rho;
}

const Vec3 kTruth(250.0, -120.0, -60.0);

}  // namespace

TEST(Gnss, ThresholdIsTheChiSquareQuantileAtOneInAHundredThousand) {
  // Spot checks against the textbook values; one false alarm in 1e5 clean epochs is the design point.
  EXPECT_DOUBLE_EQ(raimThreshold(1), 19.51);
  EXPECT_DOUBLE_EQ(raimThreshold(4), 28.47);
  EXPECT_DOUBLE_EQ(raimThreshold(12), 45.08);
  EXPECT_TRUE(std::isinf(raimThreshold(0)));
}

TEST(Gnss, CleanRangesGiveAnHonestFix) {
  // Over many epochs the error matches the geometry covariance (NEES about 3) and RAIM stays quiet.
  const auto sats = constellation(5, 8);
  Rng rng(1);
  double nees = 0.0;
  int alarms = 0;
  constexpr int n = 2000;
  for (int i = 0; i < n; ++i) {
    const GnssSolution s = solveGnss(sats, ranges(sats, kTruth, 40.0, 1.0, rng), 1.0, true);
    ASSERT_TRUE(s.ok);
    alarms += s.excluded_prn >= 0 ? 1 : 0;
    const Vec3 e = s.position - kTruth;
    nees += e.dot(s.cov.inverse() * e);
  }
  EXPECT_NEAR(nees / n, 3.0, 0.2);
  EXPECT_LE(alarms, 1);
}

TEST(Gnss, RaimExcludesABiasedSatellite) {
  const auto sats = constellation(5, 8);
  Rng rng(2);
  std::vector<double> rho = ranges(sats, kTruth, 40.0, 1.0, rng);
  rho[2] += 60.0;  // PRN 3
  const GnssSolution with = solveGnss(sats, rho, 1.0, true);
  ASSERT_TRUE(with.ok);
  EXPECT_EQ(with.excluded_prn, 3);
  EXPECT_EQ(with.used, 7);
  EXPECT_LT((with.position - kTruth).norm(), 6.0);
  const GnssSolution without = solveGnss(sats, rho, 1.0, false);
  EXPECT_GT((without.position - kTruth).norm(), 15.0);  // the bias drags an unmonitored fix
}

TEST(Gnss, AFaultWithFiveSatellitesIsDetectedButRefused) {
  // Five satellites leave one redundant range: enough to see a fault, not to say which.
  const auto sats = constellation(5, 5);
  Rng rng(3);
  std::vector<double> rho = ranges(sats, kTruth, 40.0, 1.0, rng);
  rho[0] += 80.0;
  EXPECT_FALSE(solveGnss(sats, rho, 1.0, true).ok);
}

TEST(Gnss, AConsistentShiftOfEveryRangeIsInvisibleToRaim) {
  // Spoofing that moves the whole solution keeps the ranges consistent with each other: RAIM
  // passes it, which is why the spoofing monitor compares against a GPS-free solution instead.
  const auto sats = constellation(5, 8);
  Rng rng(4);
  const Vec3 shifted = kTruth + Vec3(0.0, 40.0, 0.0);
  const GnssSolution s = solveGnss(sats, ranges(sats, shifted, 40.0, 1.0, rng), 1.0, true);
  ASSERT_TRUE(s.ok);
  EXPECT_EQ(s.excluded_prn, -1);
  EXPECT_NEAR(s.position.y(), shifted.y(), 5.0);
}

TEST(Gnss, ProtectionLevelGrowsWhenTheSkyShrinks) {
  Rng rng(5);
  const auto many = constellation(5, 10), few = constellation(5, 6);
  const double hpl_many = solveGnss(many, ranges(many, kTruth, 0.0, 1.0, rng), 1.0, true).hpl;
  const double hpl_few = solveGnss(few, ranges(few, kTruth, 0.0, 1.0, rng), 1.0, true).hpl;
  EXPECT_GT(hpl_many, 0.0);
  EXPECT_GT(hpl_few, hpl_many);
}
