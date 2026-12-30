#include "kestrel/rio.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

#include "kestrel/rng.hpp"

namespace kestrel {

RadarEgoVel estimateRadarEgoVelocity(const std::vector<RadarPoint>& points, std::uint64_t seed,
                                     double sigma_vr, double min_snr_db, int max_iters,
                                     double inlier_thresh_mps, int min_inliers, double sigma_dir) {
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
  if (Eigen::ColPivHouseholderQR<Eigen::MatrixXd>(D).rank() < 3) return res;
  // Noisy unit vectors d + e, with e across d, add m sigma_dir^2 I to D'D and shorten each d by sigma_dir^2 / 2 per axis.
  // Taking all of it off overshoots with few points; m - 4 of it is Fuller's small-sample form (Measurement Error Models, 1987).
  const double s2 = sq(sigma_dir);
  const Eigen::Matrix3d seen = D.transpose() * D;
  const Eigen::LLT<Eigen::Matrix3d> normal(seen - std::max(m - 4, 0) * s2 * Eigen::Matrix3d::Identity());
  if (normal.info() != Eigen::Success) return res;  // the directions spread no wider than their noise
  const Eigen::Vector3d v = (1.0 - 2.0 * s2) * normal.solve(D.transpose() * y);
  const Eigen::Matrix3d half = normal.solve(seen);
  const Eigen::Matrix3d cov = sq(sigma_vr) * normal.solve(half.transpose());
  if (!v.allFinite() || !cov.allFinite()) return res;

  res.ok = true;
  res.v_body = v.cast<Scalar>();
  res.cov = cov.cast<Scalar>();
  res.inliers = m;
  res.inlier_ratio = static_cast<double>(m) / static_cast<double>(n);
  return res;
}

namespace {
constexpr double kDeg = kPi / 180.0;
constexpr double kHalfView = 60.0 * kDeg, kLookDown = 45.0 * kDeg;
constexpr double kWeakest = 8.0;   // dB, the faintest echo used, at radar_range on average
constexpr double kFading = 3.0;    // dB, 1-sigma
constexpr double kFalse = 0.1;     // share of points that are no echo of anything standing still
constexpr int kLeastAgreeing = 6;  // points that must agree on a velocity
// s that the radar's crooked mount counts as one and the same error: about a leg of a survey. The filter takes
// each scan's noise for new, so what stays the same has to be stated larger (as for GNSS multipath).
constexpr double kMountMemory = 60.0;
}  // namespace

std::vector<RadarPoint> radarScan(const TruthState& x, const Terrain& terrain, const std::vector<Box>& boxes, const Mat3& mount,
                                  const SensorSpec& spec, Rng& rng) {
  const Mat3 R = x.q.toRotationMatrix(), look = expRot(Vec3(0.0, -kLookDown, 0.0));
  const Vec3 v = R.transpose() * x.v;
  std::vector<RadarPoint> points;
  points.reserve(kRadarPoints);
  for (int i = 0; i < kRadarPoints; ++i) {
    const double az = kHalfView * (2.0 * rng.uniform() - 1.0), el = kHalfView * (2.0 * rng.uniform() - 1.0);
    const Vec3 seen = look * Vec3(std::cos(el) * std::cos(az), std::cos(el) * std::sin(az), std::sin(el));
    const Vec3 dir = mount * seen;
    const Vec3 turn = rng.normal3(spec.radar_angle_sigma * kDeg);
    const double noise = rng.normal(spec.radar_sigma), fading = rng.normal(kFading);
    const bool is_false = rng.uniform() < kFalse;
    const double stray = (2.0 * rng.uniform() - 1.0) * (v.norm() + 5.0);
    const Hit hit = traceScene(terrain, boxes, x.p, R * dir, 1.5 * spec.radar_range);
    if (hit.object < 0 || hit.distance < 0.2) continue;
    const double snr = kWeakest + 40.0 * std::log10(spec.radar_range / hit.distance) + fading;
    points.push_back({expRot(turn) * seen, is_false ? stray : -dir.dot(v) + noise, hit.distance, snr});
  }
  return points;
}

std::optional<Measurement> radarVelocity(const std::vector<RadarPoint>& scan, double speed, const SensorSpec& spec, std::uint64_t seed) {
  const double sigma = std::hypot(spec.radar_sigma, spec.radar_angle_sigma * kDeg * speed);
  const RadarEgoVel found = estimateRadarEgoVelocity(scan, seed, sigma, kWeakest, 64, 3.0 * sigma, kLeastAgreeing, spec.radar_angle_sigma * kDeg);
  // By chance alone false points agree with one another now and then, but not with most of the rest.
  if (!found.ok || found.inlier_ratio < 0.5) return std::nullopt;
  // A crooked mount turns the velocity and leaves its size alone.
  const Mat3 turned = found.v_body.squaredNorm() * Mat3::Identity() - found.v_body * found.v_body.transpose();
  return radarVelocityMeasurement(found.v_body, found.cov + 2.0 * kMountMemory * spec.radar_rate * sq(spec.radar_mount_error * kDeg) * turned);
}

}  // namespace kestrel
