#include "kestrel/slam.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace kestrel {

void ImuPreintegrator::integrate(const Vec3& accel, const Vec3& gyro, double dt) {
  if (!(dt > 0.0)) return;
  const Vec3 a = accel - ba_;
  const Vec3 w = gyro - bg_;
  const Mat3 dR_step = expRot(w * dt);
  const Vec3 a_world = dR_ * a;
  dp_ += dv_ * dt + 0.5 * a_world * dt * dt;
  dv_ += a_world * dt;
  dR_ = dR_ * dR_step;
  dt_ += dt;
  ++samples_;
}

void ImuPreintegrator::reset(const Vec3& ba, const Vec3& bg) {
  ba_ = ba;
  bg_ = bg;
  dR_ = Mat3::Identity();
  dv_.setZero();
  dp_.setZero();
  dt_ = 0.0;
  samples_ = 0;
}

std::vector<bool> rejectMovingPoints(const std::vector<Vec2>& observed, const std::vector<Vec2>& predicted,
                                     double max_mad_scale, double floor_tol) {
  if (observed.size() != predicted.size()) throw std::invalid_argument("observed and predicted sizes differ");
  const std::size_t n = observed.size();
  std::vector<bool> inliers(n, true);
  if (n < 3) return inliers;
  std::vector<double> errs(n);
  for (std::size_t i = 0; i < n; ++i) errs[i] = (observed[i] - predicted[i]).norm();
  std::vector<double> sorted = errs;
  std::nth_element(sorted.begin(), sorted.begin() + static_cast<std::ptrdiff_t>(n / 2), sorted.end());
  const double med = sorted[n / 2];
  std::vector<double> devs(n);
  for (std::size_t i = 0; i < n; ++i) devs[i] = std::abs(errs[i] - med);
  std::nth_element(devs.begin(), devs.begin() + static_cast<std::ptrdiff_t>(n / 2), devs.end());
  const double sigma = 1.4826 * devs[n / 2];
  const double gate = std::max(floor_tol, med + max_mad_scale * sigma);
  for (std::size_t i = 0; i < n; ++i) inliers[i] = errs[i] <= gate;
  return inliers;
}

std::uint64_t KeyframeIndex::bucketKey(const std::vector<double>& desc) const {
  std::uint64_t h = 14695981039346656037ULL;
  const std::size_t dims = std::min<std::size_t>(desc.size(), 8);
  for (std::size_t i = 0; i < dims; ++i) {
    const auto q = static_cast<std::int64_t>(std::llround(desc[i] / step_));
    h ^= static_cast<std::uint64_t>(q);
    h *= 1099511628211ULL;
  }
  return h;
}

void KeyframeIndex::add(KeyframeEntry entry) {
  if (entry.descriptor.empty()) throw std::invalid_argument("keyframe descriptor must not be empty");
  const std::size_t idx = entries_.size();
  buckets_[bucketKey(entry.descriptor)].push_back(idx);
  entries_.push_back(std::move(entry));
}

RelocMatch KeyframeIndex::relocalize(const std::vector<double>& descriptor, double max_distance) const {
  RelocMatch best;
  if (entries_.empty() || descriptor.empty()) return best;
  const auto dist = [&](const KeyframeEntry& e) {
    if (e.descriptor.size() != descriptor.size()) return std::numeric_limits<double>::infinity();
    double s = 0.0;
    for (std::size_t i = 0; i < descriptor.size(); ++i) s += sq(e.descriptor[i] - descriptor[i]);
    return std::sqrt(s);
  };
  double d1 = std::numeric_limits<double>::infinity();
  double d2 = std::numeric_limits<double>::infinity();
  std::size_t best_idx = 0;
  // Probe matching bucket first, falling back to full scan if bucket misses or lacks a second match.
  const auto consider = [&](std::size_t i) {
    const double d = dist(entries_[i]);
    if (d < d1) {
      d2 = d1;
      d1 = d;
      best_idx = i;
    } else if (d < d2) {
      d2 = d;
    }
  };
  if (const auto it = buckets_.find(bucketKey(descriptor)); it != buckets_.end() && it->second.size() >= 2) {
    for (std::size_t i : it->second) consider(i);
  }
  if (!(d1 <= max_distance)) {
    d1 = d2 = std::numeric_limits<double>::infinity();
    for (std::size_t i = 0; i < entries_.size(); ++i) consider(i);
  }
  if (!(d1 <= max_distance)) return best;
  best.ok = true;
  best.keyframe_id = entries_[best_idx].id;
  best.map_id = entries_[best_idx].map_id;
  best.distance = d1;
  const double closeness = std::clamp(1.0 - d1 / max_distance, 0.0, 1.0);
  const double ratio = std::isfinite(d2) && d2 > 1e-9 ? std::clamp(1.0 - d1 / d2, 0.0, 1.0) : 1.0;
  best.confidence = std::clamp(0.5 * closeness + 0.5 * ratio, 0.0, 1.0);
  return best;
}

namespace {

Pose2 between(const Pose2& a, const Pose2& b) {
  const double c = std::cos(a.yaw), s = std::sin(a.yaw);
  const double dx = b.x - a.x, dy = b.y - a.y;
  return {c * dx + s * dy, -s * dx + c * dy, wrapPi(b.yaw - a.yaw)};
}

}  // namespace

double optimizePoseGraph(std::vector<Pose2>& poses, const std::vector<PoseEdge>& edges, int iterations) {
  if (poses.size() < 2 || edges.empty()) return 0.0;
  const int n = static_cast<int>(poses.size());
  const int dim = 3 * n;
  const auto residualOf = [&](const PoseEdge& e) -> Eigen::Vector3d {
    const Pose2 pred = between(poses[static_cast<std::size_t>(e.from)], poses[static_cast<std::size_t>(e.to)]);
    return {pred.x - e.meas.x, pred.y - e.meas.y, wrapPi(pred.yaw - e.meas.yaw)};
  };
  double rms = 0.0;
  for (int it = 0; it < iterations; ++it) {
    Eigen::MatrixXd H = Eigen::MatrixXd::Zero(dim, dim);
    Eigen::VectorXd g = Eigen::VectorXd::Zero(dim);
    double sse = 0.0;
    for (const PoseEdge& e : edges) {
      if (e.from < 0 || e.from >= n || e.to < 0 || e.to >= n || e.from == e.to) continue;
      const auto& a = poses[static_cast<std::size_t>(e.from)];
      const auto& b = poses[static_cast<std::size_t>(e.to)];
      const double c = std::cos(a.yaw), s = std::sin(a.yaw);
      const double dx = b.x - a.x, dy = b.y - a.y;
      Eigen::Matrix3d Ja, Jb;
      Ja << -c, -s, -s * dx + c * dy,
             s, -c, -c * dx - s * dy,
             0,  0, -1;
      Jb <<  c,  s, 0,
            -s,  c, 0,
             0,  0, 1;
      const Eigen::Vector3d r = residualOf(e);
      const Eigen::Vector3d w(e.w_xy, e.w_xy, e.w_yaw);
      sse += r.cwiseAbs2().dot(w);
      const int ia = 3 * e.from, ib = 3 * e.to;
      const Eigen::Matrix3d W = w.asDiagonal();
      H.block<3, 3>(ia, ia) += Ja.transpose() * W * Ja;
      H.block<3, 3>(ia, ib) += Ja.transpose() * W * Jb;
      H.block<3, 3>(ib, ia) += Jb.transpose() * W * Ja;
      H.block<3, 3>(ib, ib) += Jb.transpose() * W * Jb;
      g.segment<3>(ia) += Ja.transpose() * W * r;
      g.segment<3>(ib) += Jb.transpose() * W * r;
    }
    rms = std::sqrt(sse / static_cast<double>(3 * edges.size()));
    H.block<3, 3>(0, 0) += Eigen::Matrix3d::Identity() * 1e9;  // anchor pose 0
    H.diagonal().array() += 1e-6;
    const Eigen::VectorXd step = -H.ldlt().solve(g);
    if (!step.allFinite()) break;
    for (int i = 1; i < n; ++i) {
      auto& p = poses[static_cast<std::size_t>(i)];
      p.x += step(3 * i);
      p.y += step(3 * i + 1);
      p.yaw = wrapPi(p.yaw + step(3 * i + 2));
    }
    if (step.norm() < 1e-6) break;
  }
  double sse = 0.0;
  for (const PoseEdge& e : edges) {
    const Eigen::Vector3d r = residualOf(e);
    sse += r.cwiseAbs2().dot(Eigen::Vector3d(e.w_xy, e.w_xy, e.w_yaw));
  }
  rms = std::sqrt(sse / static_cast<double>(3 * edges.size()));
  return rms;
}

double optimizeLocalBundle(std::vector<Pose2>& poses, std::vector<Vec2>& landmarks,
                           const std::vector<LocalObs>& obs, int iterations) {
  if (poses.empty() || landmarks.empty() || obs.empty()) return 0.0;
  const int np = static_cast<int>(poses.size());
  const int nl = static_cast<int>(landmarks.size());
  const int dim = 3 * np + 2 * nl;
  const auto resid = [&](const LocalObs& o) -> Eigen::Vector2d {
    const auto& p = poses[static_cast<std::size_t>(o.pose_idx)];
    const auto& l = landmarks[static_cast<std::size_t>(o.landmark_idx)];
    const double c = std::cos(p.yaw), s = std::sin(p.yaw);
    const double dx = l.x() - p.x, dy = l.y() - p.y;
    return {c * dx + s * dy - o.meas_local.x(), -s * dx + c * dy - o.meas_local.y()};
  };
  for (int it = 0; it < iterations; ++it) {
    Eigen::MatrixXd H = Eigen::MatrixXd::Zero(dim, dim);
    Eigen::VectorXd g = Eigen::VectorXd::Zero(dim);
    for (const LocalObs& o : obs) {
      if (o.pose_idx < 0 || o.pose_idx >= np || o.landmark_idx < 0 || o.landmark_idx >= nl) continue;
      const auto& p = poses[static_cast<std::size_t>(o.pose_idx)];
      const auto& l = landmarks[static_cast<std::size_t>(o.landmark_idx)];
      const double c = std::cos(p.yaw), s = std::sin(p.yaw);
      const double dx = l.x() - p.x, dy = l.y() - p.y;
      Eigen::Matrix<double, 2, 3> Jp;
      Jp << -c, -s, -s * dx + c * dy,
             s, -c, -c * dx - s * dy;
      Eigen::Matrix2d Jl;
      Jl <<  c, s,
            -s, c;
      const Eigen::Vector2d r = resid(o);
      const int ip = 3 * o.pose_idx;
      const int il = 3 * np + 2 * o.landmark_idx;
      H.block<3, 3>(ip, ip) += Jp.transpose() * Jp;
      H.block<3, 2>(ip, il) += Jp.transpose() * Jl;
      H.block<2, 3>(il, ip) += Jl.transpose() * Jp;
      H.block<2, 2>(il, il) += Jl.transpose() * Jl;
      g.segment<3>(ip) += Jp.transpose() * r;
      g.segment<2>(il) += Jl.transpose() * r;
    }
    H.block<3, 3>(0, 0) += Eigen::Matrix3d::Identity() * 1e9;
    H.diagonal().array() += 1e-6;
    const Eigen::VectorXd step = -H.ldlt().solve(g);
    if (!step.allFinite()) break;
    for (int i = 1; i < np; ++i) {
      poses[static_cast<std::size_t>(i)].x += step(3 * i);
      poses[static_cast<std::size_t>(i)].y += step(3 * i + 1);
      poses[static_cast<std::size_t>(i)].yaw = wrapPi(poses[static_cast<std::size_t>(i)].yaw + step(3 * i + 2));
    }
    for (int j = 0; j < nl; ++j) {
      landmarks[static_cast<std::size_t>(j)].x() += step(3 * np + 2 * j);
      landmarks[static_cast<std::size_t>(j)].y() += step(3 * np + 2 * j + 1);
    }
    if (step.norm() < 1e-6) break;
  }
  double sse = 0.0;
  for (const LocalObs& o : obs) sse += resid(o).squaredNorm();
  return std::sqrt(sse / static_cast<double>(2 * obs.size()));
}

}  // namespace kestrel
