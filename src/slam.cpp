#include "kestrel/slam.hpp"

#include <Eigen/Sparse>
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <unordered_map>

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

void KeyframeIndex::add(KeyframeEntry entry) {
  if (entry.descriptor.empty()) throw std::invalid_argument("keyframe descriptor must not be empty");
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
  for (std::size_t i = 0; i < entries_.size(); ++i) {
    const double d = dist(entries_[i]);
    if (d < d1) {
      d2 = d1;
      d1 = d;
      best_idx = i;
    } else if (d < d2) {
      d2 = d;
    }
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
  std::size_t valid = 0;
  for (const PoseEdge& e : edges) {
    if (e.from < 0 || e.from >= n || e.to < 0 || e.to >= n || e.from == e.to) continue;
    const Eigen::Vector3d r = residualOf(e);
    sse += r.cwiseAbs2().dot(Eigen::Vector3d(e.w_xy, e.w_xy, e.w_yaw));
    ++valid;
  }
  rms = valid > 0 ? std::sqrt(sse / static_cast<double>(3 * valid)) : 0.0;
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
  std::size_t valid = 0;
  for (const LocalObs& o : obs) {
    if (o.pose_idx < 0 || o.pose_idx >= np || o.landmark_idx < 0 || o.landmark_idx >= nl) continue;
    sse += resid(o).squaredNorm();
    ++valid;
  }
  return valid > 0 ? std::sqrt(sse / static_cast<double>(2 * valid)) : 0.0;
}

BundleEval evaluateGlobalBundle(std::vector<Pose2>& poses, std::vector<Vec2>& landmarks,
                                const std::vector<LocalObs>& obs, int iterations) {
  BundleEval ev;
  if (poses.empty() || landmarks.empty() || obs.empty()) return ev;
  const int np = static_cast<int>(poses.size());
  const int nl = static_cast<int>(landmarks.size());
  const auto rmsNow = [&]() {
    double sse = 0.0;
    std::size_t valid = 0;
    for (const LocalObs& o : obs) {
      if (o.pose_idx < 0 || o.pose_idx >= np || o.landmark_idx < 0 || o.landmark_idx >= nl) continue;
      const auto& p = poses[static_cast<std::size_t>(o.pose_idx)];
      const auto& l = landmarks[static_cast<std::size_t>(o.landmark_idx)];
      const double c = std::cos(p.yaw), s = std::sin(p.yaw);
      const double dx = l.x() - p.x, dy = l.y() - p.y;
      sse += sq(c * dx + s * dy - o.meas_local.x()) + sq(-s * dx + c * dy - o.meas_local.y());
      ++valid;
    }
    return valid > 0 ? std::sqrt(sse / static_cast<double>(2 * valid)) : 0.0;
  };
  const std::vector<Pose2> before = poses;
  ev.before_rms = rmsNow();
  ev.after_rms = optimizeLocalBundle(poses, landmarks, obs, iterations);
  for (std::size_t i = 0; i < poses.size(); ++i)
    ev.max_pose_shift = std::max(ev.max_pose_shift, std::hypot(poses[i].x - before[i].x, poses[i].y - before[i].y));
  return ev;
}

Vec2 CameraCalib::distort(const Vec2& n) const {
  const double r2 = n.squaredNorm();
  const double radial = 1.0 + k1 * r2 + k2 * r2 * r2;
  return Vec2(fx * radial * n.x() + cx, fy * radial * n.y() + cy);
}

Vec2 CameraCalib::undistort(const Vec2& pixel, int iterations) const {
  Vec2 n((pixel.x() - cx) / fx, (pixel.y() - cy) / fy);
  const Vec2 target = n;
  auto errOf = [&](const Vec2& v) {
    const double r2 = v.squaredNorm();
    return ((1.0 + k1 * r2 + k2 * r2 * r2) * v - target).norm();
  };
  double best_err = errOf(n);
  Vec2 best = n;
  for (int i = 0; i < iterations; ++i) {
    const double r2 = n.squaredNorm();
    const double radial = 1.0 + k1 * r2 + k2 * r2 * r2;
    if (std::abs(radial) < 1e-6) break;
    const Vec2 cand = target / radial;
    const double err = errOf(cand);
    if (!(err < best_err)) break;  // stop if step stops improving (strong corner distortion)
    best_err = err;
    best = n = cand;
  }
  return best;
}

Vec2 CameraCalib::project(const Vec3& p_cam) const {
  if (!(p_cam.z() > 1e-6)) return Vec2::Constant(std::numeric_limits<double>::quiet_NaN());
  return distort(Vec2(p_cam.x() / p_cam.z(), p_cam.y() / p_cam.z()));
}

void saveMap(const std::string& path, const KeyframeIndex& index, const std::vector<Pose2>& poses,
             const std::vector<Vec2>& landmarks) {
  std::ofstream out(path);
  if (!out) throw std::runtime_error("cannot write map " + path);
  out << std::setprecision(12);
  for (const auto& kf : index.entries()) {
    out << "KF " << kf.id << ' ' << kf.map_id << ' ' << kf.xy.x() << ' ' << kf.xy.y() << ' ' << kf.yaw << ' '
        << kf.descriptor.size();
    for (double v : kf.descriptor) out << ' ' << v;
    out << '\n';
  }
  for (const auto& p : poses) out << "P " << p.x << ' ' << p.y << ' ' << p.yaw << '\n';
  for (const auto& l : landmarks) out << "L " << l.x() << ' ' << l.y() << '\n';
}

void loadMap(const std::string& path, KeyframeIndex& index, std::vector<Pose2>& poses,
             std::vector<Vec2>& landmarks) {
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot open map " + path);
  poses.clear();
  landmarks.clear();
  std::string line;
  while (std::getline(in, line)) {
    std::istringstream ss(line);
    std::string tag;
    if (!(ss >> tag)) continue;
    if (tag == "KF") {
      KeyframeEntry kf;
      std::size_t dlen = 0;
      if (!(ss >> kf.id >> kf.map_id >> kf.xy.x() >> kf.xy.y() >> kf.yaw >> dlen))
        throw std::runtime_error("invalid KF record in map " + path);
      kf.descriptor.resize(dlen);
      for (std::size_t i = 0; i < dlen; ++i) {
        if (!(ss >> kf.descriptor[i])) throw std::runtime_error("truncated descriptor in map " + path);
      }
      index.add(std::move(kf));
    } else if (tag == "P") {
      Pose2 p;
      if (!(ss >> p.x >> p.y >> p.yaw)) throw std::runtime_error("invalid P record in map " + path);
      poses.push_back(p);
    } else if (tag == "L") {
      Vec2 l;
      if (!(ss >> l.x() >> l.y())) throw std::runtime_error("invalid L record in map " + path);
      landmarks.push_back(l);
    }
  }
}

double optimizePoseGraph3D(std::vector<Pose3>& poses, const std::vector<PoseEdge3>& edges, int iterations) {
  if (poses.size() < 2 || edges.empty()) return 0.0;
  const int n = static_cast<int>(poses.size());
  const int dim = 6 * n;
  const auto residualOf = [&](const PoseEdge3& e) -> Eigen::Matrix<double, 6, 1> {
    const auto& a = poses[static_cast<std::size_t>(e.from)];
    const auto& b = poses[static_cast<std::size_t>(e.to)];
    Eigen::Matrix<double, 6, 1> r;
    r.head<3>() = a.q.conjugate() * (b.p - a.p) - e.meas.p;
    r.tail<3>() = logRot((e.meas.q.conjugate() * a.q.conjugate() * b.q).toRotationMatrix());
    return r;
  };
  const auto costOf = [&](const std::vector<Pose3>& ps) {
    double sse = 0.0;
    for (const PoseEdge3& e : edges) {
      if (e.from < 0 || e.from >= n || e.to < 0 || e.to >= n || e.from == e.to) continue;
      const auto& a = ps[static_cast<std::size_t>(e.from)];
      const auto& b = ps[static_cast<std::size_t>(e.to)];
      const Vec3 rp = a.q.conjugate() * (b.p - a.p) - e.meas.p;
      const Vec3 rr = logRot((e.meas.q.conjugate() * a.q.conjugate() * b.q).toRotationMatrix());
      sse += e.w_p * rp.squaredNorm() + e.w_r * rr.squaredNorm();
    }
    return sse;
  };
  double lambda = 1e-6;
  double cost = costOf(poses);
  for (int it = 0; it < iterations; ++it) {
    std::vector<Eigen::Triplet<double>> triplets;
    triplets.reserve(edges.size() * 144 + static_cast<std::size_t>(dim));
    Eigen::VectorXd g = Eigen::VectorXd::Zero(dim);
    for (const PoseEdge3& e : edges) {
      if (e.from < 0 || e.from >= n || e.to < 0 || e.to >= n || e.from == e.to) continue;
      const auto& a = poses[static_cast<std::size_t>(e.from)];
      const auto& b = poses[static_cast<std::size_t>(e.to)];
      const Mat3 RaT = a.q.toRotationMatrix().transpose();
      const Mat3 Rb = b.q.toRotationMatrix();
      const Vec3 p_ab = RaT * (b.p - a.p);
      Eigen::Matrix<double, 6, 6> Ja = Eigen::Matrix<double, 6, 6>::Zero();
      Eigen::Matrix<double, 6, 6> Jb = Eigen::Matrix<double, 6, 6>::Zero();
      Ja.block<3, 3>(0, 0) = -RaT;
      Ja.block<3, 3>(0, 3) = skew(p_ab);
      Ja.block<3, 3>(3, 3) = -Rb.transpose() * a.q.toRotationMatrix();
      Jb.block<3, 3>(0, 0) = RaT;
      Jb.block<3, 3>(3, 3) = Mat3::Identity();
      Eigen::Matrix<double, 6, 1> w;
      w << e.w_p, e.w_p, e.w_p, e.w_r, e.w_r, e.w_r;
      const Eigen::Matrix<double, 6, 6> W = w.asDiagonal();
      const Eigen::Matrix<double, 6, 1> r = residualOf(e);
      const int ia = 6 * e.from, ib = 6 * e.to;
      const Eigen::Matrix<double, 6, 6> Haa = Ja.transpose() * W * Ja;
      const Eigen::Matrix<double, 6, 6> Hab = Ja.transpose() * W * Jb;
      const Eigen::Matrix<double, 6, 6> Hbb = Jb.transpose() * W * Jb;
      for (int row = 0; row < 6; ++row) {
        for (int col = 0; col < 6; ++col) {
          triplets.emplace_back(ia + row, ia + col, Haa(row, col));
          triplets.emplace_back(ia + row, ib + col, Hab(row, col));
          triplets.emplace_back(ib + row, ia + col, Hab(col, row));
          triplets.emplace_back(ib + row, ib + col, Hbb(row, col));
        }
      }
      g.segment<6>(ia) += Ja.transpose() * W * r;
      g.segment<6>(ib) += Jb.transpose() * W * r;
    }
    for (int d = 0; d < 6; ++d) triplets.emplace_back(d, d, 1e9);  // anchor pose 0
    bool accepted = false;
    for (int attempt = 0; attempt < 6; ++attempt) {
      std::vector<Eigen::Triplet<double>> damped = triplets;
      for (int d = 0; d < dim; ++d) damped.emplace_back(d, d, lambda);
      Eigen::SparseMatrix<double> H(dim, dim);
      H.setFromTriplets(damped.begin(), damped.end());
      Eigen::SimplicialLDLT<Eigen::SparseMatrix<double>> solver(H);
      if (solver.info() != Eigen::Success) {
        lambda *= 10.0;
        continue;
      }
      const Eigen::VectorXd step = -solver.solve(g);
      if (!step.allFinite()) {
        lambda *= 10.0;
        continue;
      }
      std::vector<Pose3> trial = poses;
      for (int i = 1; i < n; ++i) {
        auto& p = trial[static_cast<std::size_t>(i)];
        p.p += step.segment<3>(6 * i);
        p.q = (p.q * expQuat(step.segment<3>(6 * i + 3))).normalized();
      }
      const double next_cost = costOf(trial);
      if (next_cost <= cost) {
        poses = std::move(trial);
        cost = next_cost;
        lambda = std::max(1e-6, lambda * 0.5);
        accepted = true;
        if (step.norm() < 1e-6) it = iterations;
        break;
      }
      lambda *= 10.0;
    }
    if (!accepted) break;
  }
  double sse = 0.0;
  std::size_t valid = 0;
  for (const PoseEdge3& e : edges) {
    if (e.from < 0 || e.from >= n || e.to < 0 || e.to >= n || e.from == e.to) continue;
    const auto r = residualOf(e);
    sse += e.w_p * r.head<3>().squaredNorm() + e.w_r * r.tail<3>().squaredNorm();
    ++valid;
  }
  return valid > 0 ? std::sqrt(sse / static_cast<double>(6 * valid)) : 0.0;
}

IcpResult2D icpAlign2D(const std::vector<Vec2>& source, const std::vector<Vec2>& target,
                       int max_iters, double max_corr_dist) {
  IcpResult2D out;
  if (source.size() < 3 || target.size() < 3 || !(max_corr_dist > 0.0)) return out;
  const auto cellKey = [](std::int64_t cx, std::int64_t cy) {
    return (static_cast<std::uint64_t>(static_cast<std::uint32_t>(cx)) << 32) |
           static_cast<std::uint64_t>(static_cast<std::uint32_t>(cy));
  };
  const double inv_cell = 1.0 / max_corr_dist;
  std::unordered_map<std::uint64_t, std::vector<std::size_t>> grid;
  grid.reserve(target.size());
  for (std::size_t i = 0; i < target.size(); ++i) {
    const auto cx = static_cast<std::int64_t>(std::floor(target[i].x() * inv_cell));
    const auto cy = static_cast<std::int64_t>(std::floor(target[i].y() * inv_cell));
    grid[cellKey(cx, cy)].push_back(i);
  }
  const auto nearest = [&](const Vec2& pw, Vec2& best_q, double& best_d) {
    best_d = max_corr_dist;
    bool found = false;
    const auto cx = static_cast<std::int64_t>(std::floor(pw.x() * inv_cell));
    const auto cy = static_cast<std::int64_t>(std::floor(pw.y() * inv_cell));
    for (std::int64_t dx = -1; dx <= 1; ++dx) {
      for (std::int64_t dy = -1; dy <= 1; ++dy) {
        const auto it = grid.find(cellKey(cx + dx, cy + dy));
        if (it == grid.end()) continue;
        for (std::size_t idx : it->second) {
          const double d = (pw - target[idx]).norm();
          if (d < best_d) {
            best_d = d;
            best_q = target[idx];
            found = true;
          }
        }
      }
    }
    return found;
  };
  Pose2 tf;
  for (int it = 0; it < max_iters; ++it) {
    const double c = std::cos(tf.yaw), s = std::sin(tf.yaw);
    Eigen::Matrix2d R;
    R << c, -s, s, c;
    const Vec2 t(tf.x, tf.y);
    std::vector<Vec2> P, Q;
    for (const Vec2& p : source) {
      const Vec2 pw = R * p + t;
      Vec2 best_q = Vec2::Zero();
      double best_d = max_corr_dist;
      if (nearest(pw, best_q, best_d)) {
        P.push_back(pw);
        Q.push_back(best_q);
      }
    }
    if (P.size() < 3) return out;
    Vec2 mp = Vec2::Zero(), mq = Vec2::Zero();
    for (std::size_t i = 0; i < P.size(); ++i) {
      mp += P[i];
      mq += Q[i];
    }
    mp /= static_cast<double>(P.size());
    mq /= static_cast<double>(Q.size());
    Eigen::Matrix2d W = Eigen::Matrix2d::Zero();
    for (std::size_t i = 0; i < P.size(); ++i) W += (Q[i] - mq) * (P[i] - mp).transpose();
    Eigen::JacobiSVD<Eigen::Matrix2d> svd(W, Eigen::ComputeFullU | Eigen::ComputeFullV);
    Eigen::Matrix2d dR = svd.matrixU() * svd.matrixV().transpose();
    if (dR.determinant() < 0.0) {
      Eigen::Matrix2d U = svd.matrixU();
      U.col(1) *= -1.0;
      dR = U * svd.matrixV().transpose();
    }
    const double dyaw = std::atan2(dR(1, 0), dR(0, 0));
    const Vec2 dt = mq - dR * mp;
    const Vec2 new_t = dR * t + dt;
    tf = {new_t.x(), new_t.y(), wrapPi(tf.yaw + dyaw)};
    out.matches = static_cast<int>(P.size());
    if (std::abs(dyaw) < 1e-6 && dt.norm() < 1e-5) break;
  }
  const double c = std::cos(tf.yaw), s = std::sin(tf.yaw);
  Eigen::Matrix2d R;
  R << c, -s, s, c;
  double sse = 0.0;
  int cnt = 0;
  for (const Vec2& p : source) {
    const Vec2 pw = R * p + Vec2(tf.x, tf.y);
    Vec2 best_q = Vec2::Zero();
    double best_d = max_corr_dist;
    if (nearest(pw, best_q, best_d)) {
      sse += sq(best_d);
      ++cnt;
    }
  }
  out.ok = cnt >= 3;
  out.matches = cnt;
  out.transform = tf;
  out.rms = cnt > 0 ? std::sqrt(sse / cnt) : 0.0;
  return out;
}

double estimateTimeOffset(const std::vector<double>& t_cam, const std::vector<double>& cam_rate,
                          const std::vector<double>& t_imu, const std::vector<double>& imu_rate,
                          double max_offset_s, double step_s) {
  if (t_cam.size() < 4 || t_imu.size() < 4 || t_cam.size() != cam_rate.size() || t_imu.size() != imu_rate.size())
    return 0.0;
  const auto interp = [&](double t) {
    if (t <= t_imu.front()) return imu_rate.front();
    if (t >= t_imu.back()) return imu_rate.back();
    const auto it = std::lower_bound(t_imu.begin(), t_imu.end(), t);
    const auto idx = static_cast<std::size_t>(it - t_imu.begin());
    const double u = (t - t_imu[idx - 1]) / (t_imu[idx] - t_imu[idx - 1]);
    return (1.0 - u) * imu_rate[idx - 1] + u * imu_rate[idx];
  };
  double best_td = 0.0, best_corr = -std::numeric_limits<double>::infinity();
  for (double td = -max_offset_s; td <= max_offset_s + 1e-12; td += step_s) {
    double sum_xy = 0.0, sum_x2 = 0.0, sum_y2 = 0.0;
    for (std::size_t i = 0; i < t_cam.size(); ++i) {
      const double x = cam_rate[i];
      const double y = interp(t_cam[i] + td);
      sum_xy += x * y;
      sum_x2 += x * x;
      sum_y2 += y * y;
    }
    const double denom = std::sqrt(sum_x2 * sum_y2);
    const double corr = denom > 1e-12 ? sum_xy / denom : 0.0;
    if (corr > best_corr) {
      best_corr = corr;
      best_td = td;
    }
  }
  return best_td;
}

}  // namespace kestrel
