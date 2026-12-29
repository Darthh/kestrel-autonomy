#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <memory>

#include "kestrel/gnss.hpp"
#include "kestrel/nav_filter.hpp"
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

namespace {

// A receiver at rest at kTruth with a drifting clock: an epoch from the given satellites.
GnssEpoch epochAt(const std::vector<Satellite>& sats, double t, Rng& rng, int faulty_prn = -1, double fault = 0.0) {
  GnssEpoch e;
  for (const Satellite& s : sats) {
    const auto i = static_cast<std::size_t>(e.count++);
    e.prn[i] = s.prn;
    e.los[i] = s.los;
    e.range[i] = -s.los.dot(kTruth) + 40.0 + 0.3 * t + rng.normal(1.0) + (s.prn == faulty_prn ? fault : 0.0);
    e.range_sigma[i] = 1.0;
    e.rate[i] = 0.3 + rng.normal(0.05);
    e.rate_sigma[i] = 0.05;
  }
  return e;
}

// A filter started 5 m off at kTruth, level and still, with the clock states on.
std::unique_ptr<NavFilter> tightFilter(const std::string& kind) {
  NavState x0;
  x0.p = kTruth + Vec3(4.0, -3.0, 1.0);
  MatN P0 = defaultStartCov();
  P0.topLeftCorner<3, 3>() = Mat3::Identity() * 25.0;
  auto f = makeFilter(kind, FilterParams{}, x0, P0);
  f->enableClock(300.0, 2.0, 0.1, 0.01);
  return f;
}

}  // namespace

class TightGnss : public ::testing::TestWithParam<std::string> {};

TEST_P(TightGnss, ThreeSatellitesAndTheBarometerHoldPositionAndLearnTheClock) {
  // Three satellites cannot fix position and clock alone; with the clock model, the rates and
  // a barometer the filter still converges, and its covariance agrees with its error.
  auto sky = constellation(5, 8);
  std::sort(sky.begin(), sky.end(), [](const Satellite& a, const Satellite& b) { return a.los.z() < b.los.z(); });
  sky.resize(3);
  auto f = tightFilter(GetParam());
  Rng rng(2);
  double nees = 0.0;
  int n = 0;
  for (int k = 1; k <= 200 * 120; ++k) {
    f->predict(-gravityNed(), Vec3::Zero(), 0.005);
    const double t = k * 0.005;
    if (k % 40 == 0) {
      const GnssCheck c = f->updateGnss(epochAt(sky, t, rng));
      ASSERT_TRUE(c.ok);
      EXPECT_EQ(c.used, 3);
      ASSERT_TRUE(f->update(baroMeasurement(-kTruth.z() + rng.normal(0.5), 0.5)));
      if (t > 60.0) {
        const Vec3 e = f->state().p - kTruth;
        nees += e.dot(f->cov().topLeftCorner<3, 3>().inverse() * e);
        ++n;
      }
    }
  }
  EXPECT_LT((f->state().p - kTruth).norm(), 3.0);
  EXPECT_NEAR(f->clock().x(), 40.0 + 0.3 * 120.0, 3.0);
  EXPECT_NEAR(f->clock().y(), 0.3, 0.05);
  EXPECT_LT(nees / n, 6.0);  // 3 if consistent; a single run wanders
}

TEST_P(TightGnss, RaimOnTheInnovationsExcludesABiasedSatellite) {
  const auto sky = constellation(5, 5);
  auto f = tightFilter(GetParam());
  Rng rng(3);
  for (int k = 1; k <= 200 * 30; ++k) {  // settle on clean ranges
    f->predict(-gravityNed(), Vec3::Zero(), 0.005);
    if (k % 40 == 0) ASSERT_TRUE(f->updateGnss(epochAt(sky, k * 0.005, rng)).ok);
  }
  const Vec3 before = f->state().p;
  const GnssCheck c = f->updateGnss(epochAt(sky, 30.0, rng, 4, 40.0));
  EXPECT_TRUE(c.ok);
  EXPECT_EQ(c.excluded_prn, 4);
  EXPECT_EQ(c.used, 4);
  EXPECT_GT(c.held_out_nis, 100.0);
  EXPECT_LT((f->state().p - before).norm(), 1.0);
  // Held out by the caller, it stays out and its NIS keeps saying it disagrees.
  const GnssCheck held = f->updateGnss(epochAt(sky, 30.0, rng, 4, 40.0), 4);
  EXPECT_TRUE(held.ok);
  EXPECT_EQ(held.excluded_prn, 4);
  EXPECT_GT(held.held_out_nis, 100.0);
  // With RAIM off the bad range goes in.
  const GnssCheck off = f->updateGnss(epochAt(sky, 30.0, rng, 4, 40.0), -1, false);
  EXPECT_TRUE(off.ok);
  EXPECT_EQ(off.used, 5);
  EXPECT_EQ(off.excluded_prn, -1);
}

INSTANTIATE_TEST_SUITE_P(EveryFilter, TightGnss, ::testing::Values("eskf", "ieskf", "ukf", "iekf"));

TEST(Gnss, ADelayedUpdateReplaysTheRangesAfterIt) {
  // A delayed measurement rewinds the filter and replays the history, the ranges included: one
  // that carries no information leaves the state where it was.
  const auto sky = constellation(5, 6);
  auto a = tightFilter("eskf");
  auto b = tightFilter("eskf");
  Rng ra(4), rb(4);
  for (int k = 1; k <= 40; ++k) {
    a->predict(-gravityNed(), Vec3::Zero(), 0.005);
    b->predict(-gravityNed(), Vec3::Zero(), 0.005);
    if (k == 20) {
      a->updateGnss(epochAt(sky, 0.1, ra));
      b->updateGnss(epochAt(sky, 0.1, rb));
    }
  }
  Measurement baro = baroMeasurement(-kTruth.z(), 1e4);  // so loose it changes nothing
  baro.delay_steps = 30;
  ASSERT_TRUE(a->update(baro));
  EXPECT_LT((a->state().p - b->state().p).norm(), 1e-3);
  EXPECT_NEAR(a->clock().x(), b->clock().x(), 1e-3);
  EXPECT_LT((a->cov() - b->cov()).norm(), 1e-6);
  const auto copy = a->clone();
  auto bad = gpsMeasurement(Vec3::Constant(1e6), 1, 1);
  bad.delay_steps = 30;
  EXPECT_FALSE(a->update(bad));
  EXPECT_EQ(a->clock(), copy->clock());
  EXPECT_EQ(a->clockCov(), copy->clockCov());
  EXPECT_EQ(a->cov(), copy->cov());
  EXPECT_EQ(a->state().p, copy->state().p);
}

TEST(Gnss, OrbitsStartOnTheSkyAndMoveAboutHalfADegreeAMinute) {
  const auto sky = constellation(5, 8);
  const auto paths = orbits(sky, 6);
  const auto now = skyAt(paths, 0.0);
  ASSERT_EQ(now.size(), sky.size());
  for (std::size_t i = 0; i < sky.size(); ++i) EXPECT_LT((now[i].los - sky[i].los).norm(), 1e-9);
  const auto later = skyAt(paths, 600.0, 0.0);  // ten minutes on, no mask
  ASSERT_EQ(later.size(), sky.size());
  for (std::size_t i = 0; i < sky.size(); ++i) {
    const double moved = std::acos(std::clamp<double>(later[i].los.dot(sky[i].los), -1.0, 1.0)) * 180.0 / kPi;
    EXPECT_GT(moved, 2.0);
    EXPECT_LT(moved, 8.0);
    EXPECT_NEAR(later[i].los.norm(), 1.0, 1e-12);
  }
}
