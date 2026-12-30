#include <gtest/gtest.h>

#include <Eigen/Eigenvalues>
#include <stdexcept>
#include <string>

#include "kestrel/nav_filter.hpp"
#include "kestrel/rng.hpp"

using namespace kestrel;

namespace {

MatN isotropic(double sigma) { return MatN::Identity() * sigma * sigma; }

// Start-up uncertainty of the simulator's filters.
MatN realistic() { return defaultStartCov(); }

NavState movingState() {
  NavState x;
  x.p = Vec3(10.0, -5.0, -30.0);
  x.v = Vec3(8.0, 3.0, -0.5);
  x.q = expQuat(Vec3(0.1, -0.2, 0.7));
  x.bvo = Vec3(0.05, -0.02, 0.01);
  x.ba = Vec3(0.02, -0.01, 0.03);
  x.scale = 1.03;
  x.wind = Vec2(-2.0, 3.0);
  return x;
}

double maxStateDifference(const NavState& a, const NavState& b) { return nav::boxMinus(a, b).cwiseAbs().maxCoeff(); }

class AllFilters : public ::testing::TestWithParam<const char*> {};

}  // namespace

TEST_P(AllFilters, NoiseFreeImuAtRestKeepsTheStateFixed) {
  auto f = makeFilter(GetParam(), FilterParams{}, NavState{}, realistic());
  for (int i = 0; i < 1000; ++i) f->predict(-gravityNed(), Vec3::Zero(), 0.005);  // 5 s level and still
  // The UKF's mean legitimately moves a little: it carries the second-order effect of attitude
  // and gyro-bias uncertainty on how gravity is removed. The linearised filters do not.
  const double tolerance = std::string(GetParam()) == "ukf" ? 0.05 : 1e-9;
  EXPECT_LT(f->state().p.norm(), tolerance);
  EXPECT_LT(f->state().v.norm(), tolerance);
}

TEST_P(AllFilters, GateRejectsAGpsOutlier) {
  auto f = makeFilter(GetParam(), FilterParams{}, NavState{}, isotropic(1.0));
  EXPECT_FALSE(f->update(gpsMeasurement(Vec3(80.0, 0.0, 0.0), 1.5, 3.0)));
  EXPECT_GT(f->lastNis(), nav::gate(3));
  EXPECT_EQ(f->state().p, Vec3::Zero());
}

TEST_P(AllFilters, MagnetometerCorrectsYaw) {
  NavState x;
  x.q = expQuat(Vec3(0.0, 0.0, 0.2));
  auto f = makeFilter(GetParam(), FilterParams{}, x, isotropic(0.3));
  for (int i = 0; i < 20; ++i) f->update(magMeasurement(0.0, 0.03));
  EXPECT_NEAR(yawOf(f->state().q.toRotationMatrix()), 0.0, 0.01);
}

TEST_P(AllFilters, DelayedUpdateEqualsFusingItOnTime) {
  // Filter a gets a VO measurement 10 IMU steps late; filter b gets it on time. Both also
  // get an on-time barometer reading in between, which a has to replay.
  auto a = makeFilter(GetParam(), FilterParams{}, movingState(), isotropic(0.2));
  auto b = makeFilter(GetParam(), FilterParams{}, movingState(), isotropic(0.2));
  Rng rng(5);
  const Vec3 vo_z = Vec3(nav::predict(Sensor::Vo, movingState(), FilterParams{})) + Vec3(0.1, -0.1, 0.05);
  const Measurement vo = voMeasurement(vo_z, 0.1, 0);
  Measurement late = vo;
  late.delay_steps = 10;
  for (int i = 1; i <= 50; ++i) {
    const Vec3 accel = Vec3(0.3, -0.2, -9.8) + rng.normal3(0.05);
    const Vec3 gyro = rng.normal3(0.02);
    a->predict(accel, gyro, 0.005);
    b->predict(accel, gyro, 0.005);
    if (i == 30) b->update(vo);
    if (i == 35) {
      a->update(baroMeasurement(30.2, 0.4));
      b->update(baroMeasurement(30.2, 0.4));
    }
    if (i == 40) ASSERT_TRUE(a->update(late));
  }
  EXPECT_LT(maxStateDifference(a->state(), b->state()), 1e-9);
  EXPECT_LT((a->cov() - b->cov()).cwiseAbs().maxCoeff(), 1e-9);
}

TEST_P(AllFilters, AnOlderDelayedUpdateKeepsANewerOne) {
  // a gets VO taken at step 30 ten steps late, then GPS taken at step 25 twenty steps late.
  // The GPS rewinds past the VO; the replay must apply the VO again.
  auto a = makeFilter(GetParam(), FilterParams{}, movingState(), isotropic(0.2));
  auto b = makeFilter(GetParam(), FilterParams{}, movingState(), isotropic(0.2));
  Rng rng(6);
  const Vec3 vo_z = Vec3(nav::predict(Sensor::Vo, movingState(), FilterParams{})) + Vec3(0.1, -0.1, 0.05);
  const Measurement vo = voMeasurement(vo_z, 0.1, 0);
  const Measurement gps = gpsMeasurement(movingState().p + Vec3(0.5, -0.4, 0.3), 1.5, 3.0);
  Measurement vo_late = vo, gps_late = gps;
  vo_late.delay_steps = 10;
  gps_late.delay_steps = 20;
  for (int i = 1; i <= 50; ++i) {
    const Vec3 accel = Vec3(0.3, -0.2, -9.8) + rng.normal3(0.05);
    const Vec3 gyro = rng.normal3(0.02);
    a->predict(accel, gyro, 0.005);
    b->predict(accel, gyro, 0.005);
    if (i == 25) b->update(gps);
    if (i == 30) b->update(vo);
    if (i == 40) ASSERT_TRUE(a->update(vo_late));
    if (i == 45) ASSERT_TRUE(a->update(gps_late));
  }
  EXPECT_LT(maxStateDifference(a->state(), b->state()), 1e-9);
  EXPECT_LT((a->cov() - b->cov()).cwiseAbs().maxCoeff(), 1e-9);
}

TEST_P(AllFilters, BusyStepKeepsEveryCorrectionAcrossReplay) {
  for (int count : {5, 6}) {
    auto a = makeFilter(GetParam(), FilterParams{}, NavState{}, isotropic(1.0));
    auto b = a->clone();
    const auto observe = [&](NavFilter& f) {
      f.predict(-gravityNed(), Vec3::Zero(), 0.005);
      for (int j = 0; j < count; ++j) ASSERT_TRUE(f.update(baroMeasurement(0, 0.4)));
      ASSERT_TRUE(f.update(gpsMeasurement(Vec3(1, 0, 0), 0.5, 0.5)));
    };
    observe(*a);
    const NavState before = a->state();
    const MatN cov = a->cov();
    auto outlier = gpsMeasurement(Vec3(100, 0, 0), 0.5, 0.5);
    outlier.delay_steps = 1;
    EXPECT_FALSE(a->update(outlier));
    EXPECT_EQ(a->state().p, before.p);
    EXPECT_EQ(a->cov(), cov);
    EXPECT_GT(a->lastNis(), nav::gate(3));
    auto m = baroMeasurement(0.2, 0.4);
    ASSERT_TRUE(b->update(m));
    observe(*b);
    m.delay_steps = 1;
    ASSERT_TRUE(a->update(m));
    EXPECT_LT(maxStateDifference(a->state(), b->state()), 1e-9);
    EXPECT_LT((a->cov() - b->cov()).norm(), 1e-9);
  }
}

TEST(NavFilter, ReplaySpaceIsReusedAndFullHistoryRefusesBeforeApplying) {
  FilterParams p;
  p.history = 2;
  p.peer_ranges = 99;
  Eskf f(p, NavState{}, isotropic(1.0));
  for (int cycle = 0; cycle < 4; ++cycle) {
    if (cycle == 2) f.reset(NavState{}, isotropic(1.0));
    f.predict(-gravityNed(), Vec3::Zero(), 0.005);
    for (int i = 0; i < 111; ++i) ASSERT_TRUE(f.update(baroMeasurement(0, 0.4)));
    const MatN cov = f.cov();
    auto m = gpsMeasurement(Vec3(1, 0, 0), 0.5, 0.5);
    EXPECT_FALSE(f.update(m));
    EXPECT_EQ(f.cov(), cov);
    f.predict(-gravityNed(), Vec3::Zero(), 0.005);
    m.delay_steps = 1;
    EXPECT_FALSE(f.update(m));
    EXPECT_EQ(f.state().p.x(), 0);
  }
}

TEST_P(AllFilters, AGyroFaultWideningSurvivesADelayedReplay) {
  auto f = makeFilter(GetParam(), FilterParams{}, movingState(), isotropic(0.05));
  Rng rng(7);
  for (int i = 0; i < 40; ++i) f->predict(Vec3(0.3, -0.2, -9.8) + rng.normal3(0.05), rng.normal3(0.02), 0.005);
  const double before = f->cov()(idx::TH + 2, idx::TH + 2);
  f->degradeGyroAxis(2, 0.3);
  f->predict(Vec3(0.3, -0.2, -9.8), Vec3::Zero(), 0.005);
  // A barometer reading taken before the fault: the rewind starts from history older than the bump.
  Measurement baro = baroMeasurement(nav::predict(Sensor::Baro, f->state(), f->params())(0), 0.4);
  baro.delay_steps = 16;
  ASSERT_TRUE(f->update(baro));
  EXPECT_GT(f->cov()(idx::TH + 2, idx::TH + 2), before + 0.5 * 0.3 * 0.3);
}

TEST_P(AllFilters, CovarianceStaysSymmetricPositiveDefinite) {
  Rng rng(3);
  auto f = makeFilter(GetParam(), FilterParams{}, movingState(), isotropic(0.5));
  for (int i = 0; i < 2000; ++i) {
    f->predict(Vec3(0.3, -0.1, -9.7) + rng.normal3(0.05), rng.normal3(0.01), 0.005);
    if (i % 40 == 0) f->update(gpsMeasurement(f->state().p + rng.normal3(1.5), 1.5, 3.0));
    if (i % 10 == 0) f->update(voMeasurement(nav::predict(Sensor::Vo, f->state(), f->params()) + rng.normal3(0.1), 0.1, 0));
    if (i % 10 == 5) f->update(dragMeasurement(Vec2(nav::predict(Sensor::Drag, f->state(), f->params())) + Vec2(rng.normal(0.05), rng.normal(0.05)), 0.08));
    if (i % 20 == 0) f->update(magMeasurement(yawOf(f->state().q.toRotationMatrix()) + rng.normal(0.03), 0.03));
  }
  const MatN& P = f->cov();
  EXPECT_LT((P - P.transpose()).cwiseAbs().maxCoeff(), 1e-12);
  const Eigen::SelfAdjointEigenSolver<MatN> eig(P);
  EXPECT_GT(eig.eigenvalues().minCoeff(), 0.0);
}

INSTANTIATE_TEST_SUITE_P(Filters, AllFilters, ::testing::Values("eskf", "ieskf", "ukf", "iekf"));

TEST(Eskf, GpsUpdateMatchesTheScalarKalmanGain) {
  Eskf f(FilterParams{}, NavState{}, isotropic(2.0));
  ASSERT_TRUE(f.update(gpsMeasurement(Vec3(1.0, -1.0, 0.5), 1.0, 1.0)));
  // Prior variance 4, measurement variance 1: gain 0.8 on each uncorrelated axis.
  EXPECT_NEAR(f.state().p.x(), 0.8, 1e-9);
  EXPECT_NEAR(f.state().p.y(), -0.8, 1e-9);
  EXPECT_NEAR(f.state().p.z(), 0.4, 1e-9);
  EXPECT_NEAR(f.cov()(0, 0), 0.8, 1e-9);
}

TEST(Ukf, MatchesTheKalmanFilterOnALinearMeasurement) {
  Rng rng(11);
  MatN P0 = isotropic(0.3);
  for (int i = 0; i < 6; ++i) P0(i, (i + 3) % 6) = P0((i + 3) % 6, i) = 0.02;  // some correlation
  Eskf eskf(FilterParams{}, movingState(), P0);
  Ukf ukf(FilterParams{}, movingState(), P0);
  const Measurement gps = gpsMeasurement(movingState().p + Vec3(0.4, -0.3, 0.2), 1.0, 1.5);
  ASSERT_TRUE(eskf.update(gps));
  ASSERT_TRUE(ukf.update(gps));
  EXPECT_LT(maxStateDifference(eskf.state(), ukf.state()), 1e-9);
  EXPECT_LT((eskf.cov() - ukf.cov()).cwiseAbs().maxCoeff(), 1e-9);
}

TEST(Iekf, InvariantTransitionMatchesFiniteDifferences) {
  // Perturb the state by an invariant error, run both through the same IMU step, and check the
  // propagated difference against Phi: column by column, in ESKF coordinates at the new estimate.
  const NavState x = movingState();
  const FilterParams params;
  const Vec3 accel(0.4, -0.3, -9.5), gyro(0.1, -0.05, 0.3);
  constexpr double dt = 0.005, h = 1e-6;
  NavState x1 = x;
  nav::propagate(x1, accel, gyro, dt, params);
  const MatN predicted = nav::fromInvariant(x1) * nav::invariantTransition(x, accel, gyro, dt, params);
  for (int i = 0; i < kNavDim; ++i) {
    NavState plus = nav::invariantRetract(x, VecN::Unit(i) * h), minus = nav::invariantRetract(x, -VecN::Unit(i) * h);
    nav::propagate(plus, accel, gyro, dt, params);
    nav::propagate(minus, accel, gyro, dt, params);
    const VecN numeric = (nav::boxMinus(plus, x1) - nav::boxMinus(minus, x1)) / (2.0 * h);
    EXPECT_LT((numeric - predicted.col(i)).norm(), 1e-5) << "column " << i;
  }
}

TEST(Iekf, InvariantCoordinatesRoundTrip) {
  EXPECT_LT((nav::fromInvariant(movingState()) * nav::toInvariant(movingState()) - MatN::Identity()).cwiseAbs().maxCoeff(), 1e-12);
}

TEST(Iekf, HoveringOnGpsDoesNotInventYaw) {
  // Level and still with GPS only, yaw is unobservable. The IEKF's transition does not depend
  // on the noisy estimate, so it must not gain yaw information from GPS.
  Rng rng(12);
  auto f = makeFilter("iekf", FilterParams{}, NavState{}, realistic());
  const double yaw0 = nav::yawSigma(f->state(), f->cov());
  for (int i = 0; i < 12000; ++i) {  // 60 s
    f->predict(-gravityNed() + rng.normal3(0.05), rng.normal3(0.002), 0.005);
    if (i % 40 == 0) f->update(gpsMeasurement(rng.normal3(1.5), 1.5, 3.0));
  }
  EXPECT_GT(nav::yawSigma(f->state(), f->cov()), 0.95 * yaw0);
}

TEST(NavModel, SparseCovariancePropagationMatchesDense) {
  Rng rng(2);
  MatN A;
  for (int r = 0; r < kNavDim; ++r)
    for (int c = 0; c < kNavDim; ++c) A(r, c) = rng.normal();
  const MatN P = A * A.transpose() + MatN::Identity();
  const Transition t = nav::transition(movingState(), Vec3(0.4, -0.3, -9.5), Vec3(0.1, -0.05, 0.3), 0.005, FilterParams{});
  const VecN q = nav::processNoise(0.005, FilterParams{});
  MatN sparse = P;
  nav::propagateCovariance(t, sparse, q);
  const MatN F = nav::denseTransition(t);
  MatN dense = F * P * F.transpose();
  dense.diagonal() += q;
  EXPECT_LT((sparse - dense).cwiseAbs().maxCoeff(), 1e-9);
}

TEST(NavModel, MeasurementUpdateMatchesTheDenseJosephForm) {
  Rng rng(3);
  MatN A;
  for (int r = 0; r < kNavDim; ++r)
    for (int c = 0; c < kNavDim; ++c) A(r, c) = rng.normal();
  const MatN P = 0.1 * A * A.transpose() + MatN::Identity();
  const FilterParams params;
  const NavState x = movingState();
  const Measurement m = gpsMeasurement(x.p, 1.5, 3.0);  // no residual, so the IEKF stays where it is too
  const MeasJac H = nav::jacobian(m.sensor, x, params, m.anchor, m.axis);
  const GainMat K = P * H.transpose() * MeasMat(H * P * H.transpose() + m.R).inverse();
  const MatN I_KH = MatN::Identity() - K * H;
  const MatN dense = I_KH * P * I_KH.transpose() + K * m.R * K.transpose();
  for (const char* kind : {"eskf", "iekf"}) {
    auto f = makeFilter(kind, params, x, P);
    ASSERT_TRUE(f->update(m)) << kind;
    EXPECT_LT((f->cov() - dense).cwiseAbs().maxCoeff(), 1e-9) << kind;
  }
}

TEST(NavModel, JacobiansMatchFiniteDifferences) {
  const NavState x = movingState();
  FilterParams params;
  params.drag_k2 = 0.02;
  const Vec3 anchor(30.0, -12.0, -25.0);
  for (const Sensor sensor : {Sensor::Gps, Sensor::Baro, Sensor::Mag, Sensor::Vo, Sensor::Drag, Sensor::PositionFix,
                              Sensor::Range, Sensor::Mag3, Sensor::TerrainHeight, Sensor::Airspeed, Sensor::Flow,
                              Sensor::Lidar, Sensor::Anomaly, Sensor::GpsVelocity, Sensor::BodyVelocity}) {
    const Vec3 axis = Vec3(0.6, 0.0, 0.8);  // a lidar beam ahead and down
    const MeasJac H = nav::jacobian(sensor, x, params, anchor, axis);
    constexpr double h = 1e-6;
    for (int i = 0; i < kNavDim; ++i) {
      const VecN d = VecN::Unit(i) * h;
      const MeasVec numeric = nav::residual(sensor, nav::predict(sensor, nav::boxPlus(x, d), params, anchor, axis),
                                            nav::predict(sensor, nav::boxPlus(x, -d), params, anchor, axis)) / (2.0 * h);
      EXPECT_LT((numeric - H.col(i)).norm(), 1e-5) << toString(sensor) << " column " << i;
    }
  }
}

TEST(NavModel, BoxMinusInvertsBoxPlus) {
  VecN d;
  for (int i = 0; i < kNavDim; ++i) d(i) = 0.01 * (i + 1) * (i % 2 ? -1.0 : 1.0);
  EXPECT_LT((nav::boxMinus(nav::boxPlus(movingState(), d), movingState()) - d).cwiseAbs().maxCoeff(), 1e-12);
}

TEST(NavFilter, RejectsMeasurementsOlderThanItsHistory) {
  FilterParams params;
  params.history = 8;
  Eskf f(params, NavState{}, isotropic(0.5));
  for (int i = 0; i < 20; ++i) f.predict(-gravityNed(), Vec3::Zero(), 0.005);
  EXPECT_FALSE(f.update(voMeasurement(Vec3::Zero(), 0.1, 9)));
  EXPECT_TRUE(f.update(voMeasurement(Vec3::Zero(), 0.1, 8)));
}

TEST(NavFilter, FactoryRejectsUnknownFilters) {
  EXPECT_THROW(makeFilter("kalman", FilterParams{}, NavState{}, isotropic(1.0)), std::invalid_argument);
}
