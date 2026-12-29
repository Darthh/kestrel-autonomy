#include "kestrel/rio.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

#include "kestrel/rng.hpp"

namespace kestrel {

RadarEgoVel estimateRadarEgoVelocity(const std::vector<RadarPoint>& points, std::uint64_t seed,
                                     double sigma_vr, double min_snr_db, int max_iters,
                                     double inlier_thresh_mps, int min_inliers) {
  RadarEgoVel res;
  std::vector<RadarPoint> valid;
  valid.reserve(points.size());
  for (const auto& p : points) {
    if (p.snr_db >= min_snr_db && p.dir_body.allFinite() && std::isfinite(p.radial_vel_mps) && p.dir_body.norm() > 1e-6) {
      RadarPoint q = p;
      q.dir_body.normalize();
      valid.push_back(q);
    }
  }
  const int n = static_cast<int>(valid.size());
  if (n < std::max(3, min_inliers)) return res;

  Rng rng(seed);
  std::vector<int> best_inliers;
  for (int it = 0; it < max_iters; ++it) {
    const int i0 = static_cast<int>(rng.uniform() * n) % n;
    int i1 = static_cast<int>(rng.uniform() * n) % n;
    int i2 = static_cast<int>(rng.uniform() * n) % n;
    if (i0 == i1 || i0 == i2 || i1 == i2) continue;
    Eigen::Matrix3d A;
    A.row(0) = valid[static_cast<std::size_t>(i0)].dir_body.cast<double>().transpose();
    A.row(1) = valid[static_cast<std::size_t>(i1)].dir_body.cast<double>().transpose();
    A.row(2) = valid[static_cast<std::size_t>(i2)].dir_body.cast<double>().transpose();
    const Eigen::Vector3d b(-valid[static_cast<std::size_t>(i0)].radial_vel_mps,
                            -valid[static_cast<std::size_t>(i1)].radial_vel_mps,
                            -valid[static_cast<std::size_t>(i2)].radial_vel_mps);
    const Eigen::ColPivHouseholderQR<Eigen::Matrix3d> qr(A);
    if (qr.rank() < 3) continue;
    const Eigen::Vector3d v = qr.solve(b);
    if (!v.allFinite()) continue;
    std::vector<int> inliers;
    for (int i = 0; i < n; ++i) {
      const auto& q = valid[static_cast<std::size_t>(i)];
      const double err = std::abs(q.dir_body.cast<double>().dot(v) + q.radial_vel_mps);
      if (err <= inlier_thresh_mps) inliers.push_back(i);
    }
    if (inliers.size() > best_inliers.size()) best_inliers = std::move(inliers);
  }
  if (static_cast<int>(best_inliers.size()) < min_inliers) return res;

  const int m = static_cast<int>(best_inliers.size());
  Eigen::MatrixXd D(m, 3);
  Eigen::VectorXd y(m);
  for (int r = 0; r < m; ++r) {
    const auto& q = valid[static_cast<std::size_t>(best_inliers[static_cast<std::size_t>(r)])];
    D.row(r) = q.dir_body.cast<double>().transpose();
    y(r) = -q.radial_vel_mps;
  }
  const Eigen::ColPivHouseholderQR<Eigen::MatrixXd> qr(D);
  if (qr.rank() < 3) return res;
  const Eigen::Matrix3d R = qr.matrixR().topLeftCorner<3, 3>();
  const Eigen::Vector3d v = qr.solve(y);
  const Eigen::Matrix3d Rinv = R.triangularView<Eigen::Upper>().solve(Eigen::Matrix3d::Identity());
  const Eigen::Matrix3d cov = sq(sigma_vr) * (qr.colsPermutation() * (Rinv * Rinv.transpose()) * qr.colsPermutation().transpose());
  if (!v.allFinite() || !cov.allFinite()) return res;

  res.ok = true;
  res.v_body = v.cast<Scalar>();
  res.cov = cov.cast<Scalar>();
  res.inliers = m;
  res.inlier_ratio = static_cast<double>(m) / static_cast<double>(n);
  return res;
}

}  // namespace kestrel
