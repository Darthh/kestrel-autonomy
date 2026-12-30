#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <memory>
#include <sstream>

#include "kestrel/gnss.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

std::vector<double> ranges(const std::vector<Satellite>& sats, const Vec3& p, double clock, double sigma, Rng& rng) {
  std::vector<double> rho;
  for (const Satellite& s : sats) rho.push_back(-s.los.dot(p) + clock + rng.normal(sigma));
  return rho;
}

const Vec3 kTruth(250.0, -120.0, -60.0);

Satellite satAt(int prn, double elevation_deg, double azimuth_deg) {
  const double el = elevation_deg * kPi / 180.0, az = azimuth_deg * kPi / 180.0;
  return {prn, Vec3(std::cos(el) * std::cos(az), std::cos(el) * std::sin(az), -std::sin(el))};
}

std::vector<Satellite> equalElevation(double elevation_deg) {
  return {satAt(1, elevation_deg, 0), satAt(2, elevation_deg, 90), satAt(3, elevation_deg, 180), satAt(4, elevation_deg, 270)};
}

// A refused or invalid fix must leave only finite values in its state, with the integrity fields infinite.
void expectCleanRefusal(const GnssSolution& s) {
  EXPECT_FALSE(s.ok);
  EXPECT_TRUE(s.position.allFinite());
  EXPECT_TRUE(s.cov.allFinite());
  EXPECT_TRUE(std::isfinite(s.test));
  EXPECT_TRUE(std::isfinite(s.clock));
  EXPECT_TRUE(std::isinf(s.threshold));
  EXPECT_TRUE(std::isinf(s.hpl));
  EXPECT_EQ(s.excluded_prn, -1);
}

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

TEST(Gnss, EqualElevationSatellitesCannotSeparateHeightFromClockAndAreRejected) {
  // Height and clock are the same column when every satellite sits at the same elevation. The
  // unreduced normal matrix is singular; the solver must refuse it, not return NaNs.
  const auto sats = equalElevation(30.0);
  Rng rng(6);
  const std::vector<double> rho = ranges(sats, kTruth, 40.0, 1.0, rng);
  for (bool raim : {false, true}) {
    const GnssSolution s = solveGnss(sats, rho, 1.0, raim);
    expectCleanRefusal(s);
    EXPECT_EQ(s.used, 4);
  }
}

TEST(Gnss, DuplicateDirectionIsRejected) {
  auto sats = equalElevation(25.0);
  sats[3] = satAt(4, 55.0, 135.0);
  sats[2] = sats[0];  // two satellites along one line of sight: rank at most three
  sats[2].prn = 3;
  Rng rng(7);
  const std::vector<double> rho = ranges(sats, kTruth, 40.0, 1.0, rng);
  for (bool raim : {false, true}) expectCleanRefusal(solveGnss(sats, rho, 1.0, raim));
}

TEST(Gnss, NearlyEqualElevationsYieldLargeVerticalUncertaintyOrRefusal) {
  // A small spread in elevation still separates height from clock, and the vertical covariance
  // says how badly: tens of metres at a hundredth of a degree, refused when the spread is dust.
  Rng rng(8);
  const std::vector<Satellite> mild = {satAt(1, 30.0, 0), satAt(2, 30.05, 80), satAt(3, 29.95, 190), satAt(4, 30.1, 280)};
  const GnssSolution m = solveGnss(mild, ranges(mild, kTruth, 40.0, 1.0, rng), 1.0, true);
  ASSERT_TRUE(m.ok);
  EXPECT_TRUE(m.position.allFinite());
  EXPECT_TRUE(m.cov.allFinite());
  EXPECT_TRUE(std::isinf(m.hpl));  // four satellites leave no redundancy for a protection level
  EXPECT_GT(std::sqrt(m.cov(2, 2)), 3.0);
  EXPECT_LT(std::sqrt(m.cov(0, 0) + m.cov(1, 1)), 10.0);  // horizontal geometry is still good

  const std::vector<Satellite> extreme = {satAt(1, 30.0, 0), satAt(2, 30.000001, 80), satAt(3, 29.999999, 190), satAt(4, 30.000002, 280)};
  expectCleanRefusal(solveGnss(extreme, ranges(extreme, kTruth, 40.0, 1.0, rng), 1.0, true));
}

TEST(Gnss, OrdinarySkyGivesAFiniteFixAndProtectionLevel) {
  const auto sats = constellation(5, 8);
  Rng rng(9);
  const std::vector<double> rho = ranges(sats, kTruth, 40.0, 1.0, rng);
  for (bool raim : {false, true}) {
    const GnssSolution s = solveGnss(sats, rho, 1.0, raim);
    ASSERT_TRUE(s.ok);
    EXPECT_TRUE(s.position.allFinite());
    EXPECT_TRUE(s.cov.allFinite());
    EXPECT_TRUE(std::isfinite(s.hpl) && s.hpl > 0.0);
    EXPECT_TRUE(std::isfinite(s.test) && std::isfinite(s.threshold));
    EXPECT_LT(std::sqrt(s.cov(0, 0) + s.cov(1, 1)), 5.0);
  }
}

TEST(Gnss, RemovingTheOnlyIndependentSatelliteLeavesNoFixAndNoNaN) {
  // Four satellites share an elevation and the fifth alone breaks the height/clock degeneracy.
  // With it held out, every remaining geometry is singular and must be refused cleanly.
  std::vector<Satellite> sats = equalElevation(30.0);
  sats.push_back(satAt(5, 80.0, 45.0));
  Rng rng(10);
  const std::vector<double> rho = ranges(sats, kTruth, 40.0, 1.0, rng);
  const GnssSolution all = solveGnss(sats, rho, 1.0, true);
  ASSERT_TRUE(all.ok);
  EXPECT_TRUE(all.position.allFinite());
  const GnssSolution held = solveGnss(sats, rho, 1.0, true, 5);
  expectCleanRefusal(held);
  EXPECT_EQ(held.used, 4);
  // With a second independent satellite RAIM can attribute a fault in the equal-elevation group:
  // excluding it leaves a valid geometry.
  std::vector<Satellite> six = sats;
  six.push_back(satAt(6, 70.0, 200.0));
  Rng rng6(11);
  std::vector<double> biased = ranges(six, kTruth, 40.0, 1.0, rng6);
  biased[0] += 60.0;
  const GnssSolution s = solveGnss(six, biased, 1.0, true);
  ASSERT_TRUE(s.ok);
  EXPECT_EQ(s.excluded_prn, 1);
  EXPECT_TRUE(s.position.allFinite());
  EXPECT_TRUE(s.cov.allFinite());
  EXPECT_LT((s.position - kTruth).norm(), 6.0);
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

namespace {

Building slab(double n0, double n1, double e0, double e1, double base, double top) {
  return {{{n0, e0}, {n1, e0}, {n1, e1}, {n0, e1}}, base, top};
}

std::string runWithGnssLog(const Scenario& s, std::uint64_t seed) {
  std::ostringstream log;
  AgentSim sim(s, seed);
  sim.setGnssLog(&log);
  while (sim.step()) {
  }
  return log.str();
}

Scenario streetScenario(double alt, bool surveyed = false) {
  Scenario s;
  s.duration = 2.0;
  s.altitude = alt;
  s.home = {60.0, 0.0};
  s.waypoints = {Vec3(60.0, 0.0, alt)};
  s.mission_end = "hold";
  s.path_planning = false;
  s.safety_monitor = false;
  s.buildings_surveyed = surveyed;
  s.gnss_pseudorange = true;
  s.gnss_scene_visibility = true;
  s.buildings = std::make_shared<Buildings>(std::vector<Building>{slab(0, 120, -40, -10, 0, 60), slab(0, 120, 10, 40, 0, 60)});
  return s;
}

}  // namespace

TEST(GnssVisibility, AnalyticWallRoofAndTerrainLineOfSight) {
  Terrain flat;
  flat.setBuildings(std::make_shared<Buildings>(std::vector<Building>{slab(0, 120, 10, 40, 0, 60)}));
  double dist = 0.0;
  const Vec3 rx(60.0, 0.0, -5.0);
  // Horizontal ray east hits the wall at e = 10 m, exactly 10 m from the receiver.
  EXPECT_FALSE(gnssLineOfSight(flat, rx, Vec3(0.0, 1.0, 0.0), 500.0, &dist));
  EXPECT_NEAR(dist, 10.0, 1e-9);
  // Steep ray above the 60 m roof edge (dz/de = 55/10 = 5.5) clears the building.
  EXPECT_TRUE(gnssLineOfSight(flat, rx, Vec3(0.0, 1.0, -6.0).normalized(), 500.0, &dist));
  EXPECT_TRUE(std::isnan(dist));
  // Open sky west is clear.
  EXPECT_TRUE(gnssLineOfSight(flat, rx, Vec3(0.0, -1.0, -0.5).normalized(), 500.0, &dist));
  // A 3x3 elevation ridge north of the receiver blocks a low northern ray.
  std::vector<double> grid = {0, 0, 0, 0, 0, 0, 0, 80, 0};
  Terrain ridge(0.0, 1, grid, 50.0);
  EXPECT_FALSE(gnssLineOfSight(ridge, Vec3(0, 0, -5), Vec3(1, 0, -0.2).normalized(), 200.0, &dist));
  EXPECT_TRUE(std::isfinite(dist));
}

TEST(GnssVisibility, UnmappedBuildingsBoxesReacquisitionAndPerSatelliteRng) {
  // Block a specific satellite only by putting a small wall along its line of sight.
  const auto sky = constellation(5, 8);
  const auto boxFor = [](const Satellite& sat, double d) {
    const Vec3 c = d * sat.los.cast<double>() + Vec3(60, 0, 0);
    return Box{c - Vec3(5, 5, 5), c + Vec3(5, 5, 5)};
  };
  Scenario one = streetScenario(40.0);
  one.buildings.reset();
  one.duration = 0.6;
  one.gnss_reflection_prob = 1.0;
  one.gnss_reflection_bias = 10.0;
  one.boxes = {boxFor(sky[0], 30.0)};
  Scenario two = one;
  two.boxes.push_back(boxFor(sky[2], 30.0));  // also block PRN 3

  const auto excessFor = [](const std::string& csv, int prn) {
    std::vector<std::string> out;
    std::istringstream in(csv);
    std::string line;
    std::getline(in, line);
    while (std::getline(in, line)) {
      std::stringstream row(line);
      std::string cell;
      std::vector<std::string> cols;
      while (std::getline(row, cell, ',')) cols.push_back(cell);
      if (cols.size() == 11 && std::stoi(cols[1]) == prn) out.push_back(cols[10]);
    }
    return out;
  };
  const std::string log1 = runWithGnssLog(one, 7);
  const std::string log2 = runWithGnssLog(two, 7);
  const auto e1 = excessFor(log1, sky[0].prn);
  const auto e2 = excessFor(log2, sky[0].prn);
  ASSERT_FALSE(e1.empty());
  EXPECT_EQ(e1, e2);  // blocking PRN 3 did not touch PRN 1's RNG stream
  EXPECT_GT(std::stod(e1.front()), 0.0);  // NLOS reflection adds a positive delay

  // Reacquisition holds back a newly visible satellite until gnss_reacquire seconds elapse.
  Scenario reacq = streetScenario(40.0);
  reacq.buildings.reset();
  reacq.duration = 1.2;
  reacq.gnss_reacquire = 0.5;
  const std::string rlog = runWithGnssLog(reacq, 7);
  EXPECT_NE(rlog.find(",0,1,0,1,0,"), std::string::npos);  // reacquiring=1, used=0 initially
  EXPECT_NE(rlog.find(",0,1,0,0,1,"), std::string::npos);  // reacquiring=0, used=1 once elapsed

  // With the log absent, the flight is identical to having the log attached.
  Scenario plain = streetScenario(5.0, false);
  plain.duration = 1.0;
  AgentSim logged(plain, 3), unlogged(plain, 3);
  std::ostringstream sink;
  logged.setGnssLog(&sink);
  while (logged.step()) ASSERT_TRUE(unlogged.step());
  EXPECT_EQ(logged.truth().p, unlogged.truth().p);
  EXPECT_EQ(logged.navigation().state().p, unlogged.navigation().state().p);
  EXPECT_NE(sink.str().find(",1,0,"), std::string::npos);  // unmapped canyon walls blocked rays
}

namespace {

Config makeConfig(std::initializer_list<const char*> items) {
  Config c;
  for (const char* kv : items) c.set(kv);
  return c;
}

}  // namespace

TEST(SensorTruthAndTiming, MismatchLeavesFilterConfigUnchanged) {
  const Config base = makeConfig({"duration=3", "vo_bias_sigma=0.15", "accel_noise=0.05", "gnss_pseudorange=1", "gnss_range_sigma=1.0"});
  const Config changed = makeConfig({"duration=3", "vo_bias_sigma=0.15", "accel_noise=0.05", "gnss_pseudorange=1", "gnss_range_sigma=1.0",
                                     "sensor_mismatch=1", "truth_vo_bias_sigma=1.5", "truth_accel_noise=0.4", "truth_gnss_range_sigma=5.0"});
  AgentSim a(Scenario::fromConfig(base), 5), b(Scenario::fromConfig(changed), 5);
  EXPECT_EQ(a.navigation().params().vo_bias_sigma, b.navigation().params().vo_bias_sigma);
  EXPECT_EQ(a.navigation().params().accel_noise, b.navigation().params().accel_noise);
  EXPECT_EQ(a.navigation().cov(), b.navigation().cov());
  while (a.step()) ASSERT_TRUE(b.step());
  EXPECT_NE(a.navigation().state().p, b.navigation().state().p);  // hidden truth errors changed the run
}

TEST(SensorTruthAndTiming, WithoutATruthKeyNothingChanges) {
  AgentSim a(Scenario::fromConfig(makeConfig({"duration=20"})), 5), b(Scenario::fromConfig(makeConfig({"duration=20", "sensor_mismatch=1"})), 5);
  while (a.step()) ASSERT_TRUE(b.step());
  EXPECT_EQ(a.truth().p, b.truth().p);
  EXPECT_EQ(a.navigation().state().p, b.navigation().state().p);
}

TEST(SensorTruthAndTiming, ACameraLaterThanAssumedIsUsedUntilItIsDoubted) {
  // The filter's history is as long as the delay it assumes (0.08 s): stamped with the true one, every frame would be refused.
  AgentSim sim(Scenario::fromConfig(makeConfig({"duration=20", "sensor_mismatch=1", "truth_vo_delay=0.2"})), 5);
  while (sim.step()) {
  }
  EXPECT_GT(sim.status().aids.vo, 1.0);
}

TEST(SensorTruthAndTiming, ConfigValidationAndPacketAnomalies) {
  EXPECT_THROW(Scenario::fromConfig(makeConfig({"truth_vo_bias_sigma=0.5"})), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(makeConfig({"device_clock_drift=0.001"})), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(makeConfig({"gnss_scene_visibility=1"})), std::runtime_error);
  // A key that would change nothing is refused; one that is empty or 0 asks for nothing.
  for (const char* kv : {"sensor_mismatch=1\ntruth_vo_rate=5", "sensor_mismatch=1\ntruth_drag_sigma=1", "gnss_pseudorange=1\ngnss_reflection_prob=0.3",
                         "sat_faults=10-20", "airspeed_faults=10-20", "deck_glare_prob=0.2", "lidar_motion_comp=1",
                         "trajectory=minsnap\nwaypoints=0 0 40, 20000 0 40", "trajectory=minsnap\nsurvey=0 0 20000 100",
                         "trajectory=minsnap\nsurvey_spacing=0"}) {
    EXPECT_THROW(Scenario::fromConfig(Config::parse(kv)), std::runtime_error) << kv;
  }
  EXPECT_NO_THROW(Scenario::fromConfig(makeConfig({"sat_faults=", "gnss_reflection_prob=0.0"})));

  // Drops, duplicates, late CPU delays and expired packets from clock bias / hidden latency.
  const Config cfg = makeConfig({"duration=4", "timing_model=1", "vo_drop_prob=0.3", "vo_dup_prob=1.0",
                                 "cpu_delay=0.05", "sample_jitter=0.01", "device_clock_drift=0.002"});
  const RunResult r = runScenario(Scenario::fromConfig(cfg), 11);
  EXPECT_GT(r.vo_packets.dropped, 0);
  EXPECT_GT(r.vo_packets.duplicated, 0);
  EXPECT_GT(r.vo_packets.late, 0);
  EXPECT_GT(r.vo_packets.delivered, 0);

  const Config exp_cfg = makeConfig({"duration=3", "timing_model=1", "device_clock_bias=-0.3"});
  const RunResult exp = runScenario(Scenario::fromConfig(exp_cfg), 11);
  EXPECT_GT(exp.vo_packets.expired, 0);

  // Correlated outage drops GPS and VO together.
  const Config corr = makeConfig({"duration=12", "timing_model=1", "correlated_outages=4-6"});
  AgentSim cs(Scenario::fromConfig(corr), 3);
  bool saw_both_out = false;
  while (cs.step()) {
    if (cs.time() >= 4.2 && cs.time() <= 5.8 && !cs.status().gps && !cs.status().vo) saw_both_out = true;
  }
  EXPECT_TRUE(saw_both_out);

  // Hidden VO calibration shift leaves the early flight identical and diverges afterward.
  const Config nom = makeConfig({"duration=6", "timing_model=1"});
  const Config shifted = makeConfig({"duration=6", "timing_model=1", "calib_change_t=3.0", "calib_vo_scale=1.2", "calib_vo_bias=0.35"});
  AgentSim na(Scenario::fromConfig(nom), 4), nb(Scenario::fromConfig(shifted), 4);
  while (na.step()) {
    ASSERT_TRUE(nb.step());
    if (na.time() < 2.8) EXPECT_EQ(na.navigation().state().p, nb.navigation().state().p);
  }
  EXPECT_GT((na.navigation().state().p - nb.navigation().state().p).norm(), 0.05);
}
