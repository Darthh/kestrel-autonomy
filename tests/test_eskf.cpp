#include <gtest/gtest.h>

#include <Eigen/Eigenvalues>

#include "kestrel/eskf.hpp"
#include "kestrel/rng.hpp"

using namespace kestrel;

namespace {

Eskf::MatN isotropic(double sigma) { return Eskf::MatN::Identity() * sigma * sigma; }

NavState movingState() {
  NavState x;
  x.p = Vec3(10.0, -5.0, -30.0);
  x.v = Vec3(8.0, 3.0, -0.5);
  x.q = expQuat(Vec3(0.1, -0.2, 0.7));
  x.bvo = Vec3(0.05, -0.02, 0.01);
  return x;
}

}  // namespace

TEST(Eskf, NoiseFreeImuAtRestKeepsTheStateFixed) {
  Eskf f(EskfParams{}, NavState{}, isotropic(0.1));
  for (int i = 0; i < 2000; ++i) f.predict(-gravityNed(), Vec3::Zero(), 0.005);  // 10 s level and still
  EXPECT_LT(f.state().p.norm(), 1e-9);
  EXPECT_LT(f.state().v.norm(), 1e-9);
}

TEST(Eskf, GpsUpdateMatchesTheScalarKalmanGain) {
  Eskf f(EskfParams{}, NavState{}, isotropic(2.0));
  const double before = f.cov().block<3, 3>(0, 0).trace();
  ASSERT_TRUE(f.updateGpsPosition(Vec3(1.0, -1.0, 0.5), 1.0, 1.0));
  // Prior variance 4, measurement variance 1: gain 0.8 on each uncorrelated axis.
  EXPECT_NEAR(f.state().p.x(), 0.8, 1e-9);
  EXPECT_NEAR(f.state().p.y(), -0.8, 1e-9);
  EXPECT_NEAR(f.state().p.z(), 0.4, 1e-9);
  const double after = f.cov().block<3, 3>(0, 0).trace();
  EXPECT_LT(after, before);
}

TEST(Eskf, GateRejectsAGpsOutlier) {
  Eskf f(EskfParams{}, NavState{}, isotropic(1.0));
  EXPECT_FALSE(f.updateGpsPosition(Vec3(80.0, 0.0, 0.0), 1.5, 3.0));
  EXPECT_GT(f.lastNis(), Eskf::kGate3);
  EXPECT_EQ(f.state().p, Vec3::Zero());
}

TEST(Eskf, MagnetometerCorrectsYaw) {
  NavState x;
  x.q = expQuat(Vec3(0.0, 0.0, 0.2));
  Eskf f(EskfParams{}, x, isotropic(0.3));
  for (int i = 0; i < 20; ++i) f.updateMagYaw(0.0, 0.03);
  EXPECT_NEAR(yawOf(f.state().q.toRotationMatrix()), 0.0, 0.01);
}

TEST(Eskf, VisualOdometryJacobianMatchesFiniteDifferences) {
  const NavState x = movingState();
  const auto H = Eskf::voJacobian(x);
  constexpr double h = 1e-6;
  for (int i = 0; i < Eskf::N; ++i) {
    const Eskf::VecN d = Eskf::VecN::Unit(i) * h;
    const Vec3 numeric = (Eskf::voModel(Eskf::boxPlus(x, d)) - Eskf::voModel(Eskf::boxPlus(x, -d))) / (2.0 * h);
    EXPECT_LT((numeric - H.col(i)).norm(), 1e-6) << "error-state column " << i;
  }
}

TEST(Eskf, CovarianceStaysSymmetricPositiveDefinite) {
  Rng rng(3);
  Eskf f(EskfParams{}, movingState(), isotropic(0.5));
  for (int i = 0; i < 4000; ++i) {
    f.predict(Vec3(0.3, -0.1, -9.7) + rng.normal3(0.05), rng.normal3(0.01), 0.005);
    if (i % 40 == 0) f.updateGpsPosition(f.state().p + rng.normal3(1.5), 1.5, 3.0);
    if (i % 10 == 0) f.updateVoVelocity(Eskf::voModel(f.state()) + rng.normal3(0.1), 0.1);
    if (i % 20 == 0) f.updateMagYaw(yawOf(f.state().q.toRotationMatrix()) + rng.normal(0.03), 0.03);
  }
  const Eskf::MatN& P = f.cov();
  EXPECT_LT((P - P.transpose()).cwiseAbs().maxCoeff(), 1e-12);
  const Eigen::SelfAdjointEigenSolver<Eskf::MatN> eig(P);
  EXPECT_GT(eig.eigenvalues().minCoeff(), 0.0);
}
