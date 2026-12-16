// Monte Carlo consistency of every navigation filter, built twice: into kestrel_tests with
// double and into kestrel_tests_f32 with KESTREL_SCALAR=float. Truth and sensors are always
// simulated in double; only the filter runs at the build's precision.
#include <gtest/gtest.h>

#include <Eigen/Eigenvalues>
#include <string>
#include <vector>

#include "kestrel/nav_filter.hpp"
#include "kestrel/rng.hpp"

using namespace kestrel;

namespace {

using V3 = Eigen::Vector3d;
using M3 = Eigen::Matrix3d;
using Q = Eigen::Quaterniond;

Q expQd(const V3& rv) {
  const double a = rv.norm();
  return a < 1e-12 ? Q(1.0, 0.5 * rv.x(), 0.5 * rv.y(), 0.5 * rv.z()).normalized() : Q(Eigen::AngleAxisd(a, rv / a));
}

// Upper or lower two-sided 95 % bound of the mean of n chi-square(k) draws (Wilson-Hilferty).
double chi2MeanBound(int k, int n, double z) {
  const double dof = static_cast<double>(k) * n;
  return dof * std::pow(1.0 - 2.0 / (9.0 * dof) + z * std::sqrt(2.0 / (9.0 * dof)), 3) / n;
}

struct Result {
  double mean_nees = 0.0;
  double inside = 0.0;  // share of 1 s samples whose ensemble NEES is inside its 95 % bounds
  bool healthy = true;  // covariance symmetric, positive definite and finite at the end
};

// 90 s of a banked, climbing circle at 200 Hz. GPS at 5 Hz except 40-70 s; barometer and
// magnetometer at 10 Hz. NEES over position, velocity and attitude (9 states).
Result monteCarlo(const char* kind, int runs) {
  constexpr double dt = 0.005, duration = 90.0;
  const int steps = static_cast<int>(duration / dt), every_s = static_cast<int>(1.0 / dt);
  const FilterParams params;
  const MatN P0 = defaultStartCov();
  const Eigen::Matrix<double, kNavDim, 1> sd = P0.cast<double>().diagonal().cwiseSqrt();
  std::vector<double> nees_sum(static_cast<std::size_t>(steps / every_s), 0.0);
  Result out;
  for (int run = 0; run < runs; ++run) {
    Rng rng(1000 + static_cast<std::uint64_t>(run));
    V3 p(300.0, -200.0, -60.0), v(8.0, 0.0, 0.0), ba, bg;
    Q q = Q::Identity();
    ba << rng.normal(sd(idx::BA)), rng.normal(sd(idx::BA + 1)), rng.normal(sd(idx::BA + 2));
    bg << rng.normal(sd(idx::BG)), rng.normal(sd(idx::BG + 1)), rng.normal(sd(idx::BG + 2));
    NavState x0;  // the filter starts at truth plus an error drawn from P0
    x0.p = (p + V3(rng.normal(sd(0)), rng.normal(sd(1)), rng.normal(sd(2)))).cast<Scalar>();
    x0.v = (v + V3(rng.normal(sd(3)), rng.normal(sd(4)), rng.normal(sd(5)))).cast<Scalar>();
    x0.q = (q * expQd(V3(rng.normal(sd(6)), rng.normal(sd(7)), rng.normal(sd(8))))).cast<Scalar>();
    auto f = makeFilter(kind, params, x0, P0);
    for (int n = 1; n <= steps; ++n) {
      const double t = n * dt;
      // Truth: yaw rate for a 120 m circle, a gentle climb, specific force from the wanted acceleration.
      const V3 w_body(0.0, 0.0, v.head<2>().norm() / 120.0);
      const V3 a_world = V3(0.0, 0.0, -0.3 * std::cos(0.2 * t)) + q.toRotationMatrix() * w_body.cross(q.toRotationMatrix().transpose() * v);
      const V3 f_body = q.toRotationMatrix().transpose() * (a_world - gravityNed().cast<double>());
      const V3 accel = f_body + ba + V3(rng.normal(params.accel_noise), rng.normal(params.accel_noise), rng.normal(params.accel_noise));
      const V3 gyro = w_body + bg + V3(rng.normal(params.gyro_noise), rng.normal(params.gyro_noise), rng.normal(params.gyro_noise));
      p += v * dt + 0.5 * a_world * dt * dt;
      v += a_world * dt;
      q = (q * expQd(w_body * dt)).normalized();
      f->predict(accel.cast<Scalar>(), gyro.cast<Scalar>(), static_cast<Scalar>(dt));
      if (n % 40 == 0 && (t < 40.0 || t > 70.0)) {
        f->update(gpsMeasurement((p + V3(rng.normal(1.5), rng.normal(1.5), rng.normal(3.0))).cast<Scalar>(), 1.5, 3.0));
      }
      if (n % 20 == 0) {
        f->update(baroMeasurement(static_cast<Scalar>(-p.z() + rng.normal(0.4)), 0.4));
        f->update(magMeasurement(static_cast<Scalar>(yawOf(q.toRotationMatrix().cast<Scalar>()) + rng.normal(0.03)), 0.03));
      }
      if (n % every_s == 0) {
        NavState truth;
        truth.p = p.cast<Scalar>();
        truth.v = v.cast<Scalar>();
        truth.q = q.cast<Scalar>();
        const Eigen::Matrix<double, 9, 1> e = nav::boxMinus(truth, f->state()).head<9>().cast<double>();
        const Eigen::Matrix<double, 9, 9> P = f->cov().topLeftCorner<9, 9>().cast<double>();
        nees_sum[static_cast<std::size_t>(n / every_s - 1)] += e.dot(P.ldlt().solve(e));
      }
    }
    // Variances span 1e-8 (gyro bias) to 25 (wind), so judge the correlation matrix, in double:
    // an eigen-solver run on the raw float matrix has more rounding than its smallest eigenvalue.
    const Eigen::Matrix<double, kNavDim, kNavDim> P = f->cov().cast<double>();
    const Eigen::Matrix<double, kNavDim, 1> d = P.diagonal().cwiseSqrt().cwiseInverse();
    const Eigen::Matrix<double, kNavDim, kNavDim> C = d.asDiagonal() * P * d.asDiagonal();
    const Eigen::SelfAdjointEigenSolver<Eigen::Matrix<double, kNavDim, kNavDim>> eig(0.5 * (C + C.transpose()));
    out.healthy = out.healthy && P.allFinite() && (C - C.transpose()).cwiseAbs().maxCoeff() < 1e-5 &&
                  eig.eigenvalues().minCoeff() > 0;
  }
  const double lo = chi2MeanBound(9, runs, -1.96), hi = chi2MeanBound(9, runs, 1.96);
  int inside = 0, counted = 0;
  double total = 0.0;
  for (std::size_t i = 5; i < nees_sum.size(); ++i) {  // skip the first 5 s while the filter settles
    const double m = nees_sum[i] / runs;
    total += m;
    inside += (m >= lo && m <= hi) ? 1 : 0;
    ++counted;
  }
  out.mean_nees = total / counted;
  out.inside = static_cast<double>(inside) / counted;
  return out;
}

class Precision : public ::testing::TestWithParam<const char*> {};

}  // namespace

TEST_P(Precision, FilterStaysConsistentThroughAGpsOutage) {
  const Result r = monteCarlo(GetParam(), 20);
  RecordProperty("scalar", sizeof(Scalar) == 4 ? "float" : "double");
  std::printf("[ %s, %s ] mean NEES %.2f (ideal 9), inside bounds %.0f %%\n", GetParam(),
              sizeof(Scalar) == 4 ? "float" : "double", r.mean_nees, 100.0 * r.inside);
  EXPECT_TRUE(r.healthy);
  EXPECT_GT(r.mean_nees, 7.0);
  EXPECT_LT(r.mean_nees, 11.5);
  EXPECT_GT(r.inside, 0.7);  // every variant is slightly cautious here (mean NEES about 8)
}

INSTANTIATE_TEST_SUITE_P(Filters, Precision, ::testing::Values("eskf", "ieskf", "ukf", "iekf"));
