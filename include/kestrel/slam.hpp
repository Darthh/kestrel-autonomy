#pragma once

#include <cstdint>
#include <unordered_map>
#include <vector>

#include "kestrel/nav.hpp"

// Compact visual-inertial mapping primitives: midpoint IMU preintegration, moving-object outlier
// rejection, indexed multi-map keyframe retrieval with relocalization confidence, SE(2) pose-graph
// loop closure, and local bundle adjustment.
// shortcut: pose graph and local BA run in SE(2) with dense LDLT; upgrade to sparse 3D Ceres/g2o
// for multi-thousand-keyframe offline global adjustment.
namespace kestrel {

class ImuPreintegrator {
 public:
  explicit ImuPreintegrator(const Vec3& ba = Vec3::Zero(), const Vec3& bg = Vec3::Zero()) : ba_(ba), bg_(bg) {}
  void integrate(const Vec3& accel, const Vec3& gyro, double dt);
  void reset(const Vec3& ba = Vec3::Zero(), const Vec3& bg = Vec3::Zero());
  const Mat3& deltaR() const { return dR_; }
  const Vec3& deltaV() const { return dv_; }
  const Vec3& deltaP() const { return dp_; }
  double dt() const { return dt_; }
  int samples() const { return samples_; }

 private:
  Vec3 ba_, bg_;
  Mat3 dR_ = Mat3::Identity();
  Vec3 dv_ = Vec3::Zero(), dp_ = Vec3::Zero();
  double dt_ = 0.0;
  int samples_ = 0;
};

// Returns a boolean mask keeping observations whose error from `model` is within `max_mad_scale`
// robust deviations (MAD) and at least `floor_tol` — rejecting moving objects against static flow.
std::vector<bool> rejectMovingPoints(const std::vector<Vec2>& observed, const std::vector<Vec2>& predicted,
                                     double max_mad_scale = 3.0, double floor_tol = 0.25);

struct KeyframeEntry {
  int id = -1;
  int map_id = 0;
  Vec2 xy = Vec2::Zero();
  double yaw = 0.0;
  std::vector<double> descriptor;  // fixed-length normalized descriptor vector
};

struct RelocMatch {
  bool ok = false;
  int keyframe_id = -1;
  int map_id = -1;
  double distance = 0.0;
  double confidence = 0.0;  // 0..1 from nearest-to-second distance ratio and absolute closeness
};

// Quantized bucket index for fast keyframe retrieval and multi-map relocalization confidence.
class KeyframeIndex {
 public:
  explicit KeyframeIndex(double bucket_step = 0.5) : step_(bucket_step) {}
  void add(KeyframeEntry entry);
  RelocMatch relocalize(const std::vector<double>& descriptor, double max_distance = 0.8) const;
  const std::vector<KeyframeEntry>& entries() const { return entries_; }
  std::size_t size() const { return entries_.size(); }

 private:
  std::uint64_t bucketKey(const std::vector<double>& desc) const;
  double step_;
  std::vector<KeyframeEntry> entries_;
  std::unordered_map<std::uint64_t, std::vector<std::size_t>> buckets_;
};

struct Pose2 {
  double x = 0.0, y = 0.0, yaw = 0.0;
};

struct PoseEdge {
  int from = 0, to = 0;
  Pose2 meas;             // relative pose of `to` expressed in `from`'s frame
  double w_xy = 1.0;      // inverse variance (1 / m^2)
  double w_yaw = 10.0;    // inverse variance (1 / rad^2)
};

// Gauss-Newton SE(2) pose graph optimizer (anchor pose 0 held fixed). Returns final RMS residual.
double optimizePoseGraph(std::vector<Pose2>& poses, const std::vector<PoseEdge>& edges, int iterations = 10);

struct LocalObs {
  int pose_idx = 0;
  int landmark_idx = 0;
  Vec2 meas_local = Vec2::Zero();  // landmark observed in pose's local 2D frame
};

// Local Gauss-Newton bundle adjustment over SE(2) poses (pose 0 fixed) and 2D landmarks.
// Returns final RMS reprojection residual (m).
double optimizeLocalBundle(std::vector<Pose2>& poses, std::vector<Vec2>& landmarks,
                           const std::vector<LocalObs>& obs, int iterations = 8);

// Offline global adjustment evaluation: reports RMS before/after and largest pose correction (m).
struct BundleEval {
  double before_rms = 0.0, after_rms = 0.0, max_pose_shift = 0.0;
};
BundleEval evaluateGlobalBundle(std::vector<Pose2>& poses, std::vector<Vec2>& landmarks,
                                const std::vector<LocalObs>& obs, int iterations = 15);

// Pinhole + radial distortion camera model with camera-to-IMU extrinsics and time offset.
struct CameraCalib {
  double fx = 160.0, fy = 160.0, cx = 159.5, cy = 119.5;
  double k1 = 0.0, k2 = 0.0;
  Mat3 R_bc = Mat3::Identity();
  Vec3 t_bc = Vec3::Zero();
  double td_s = 0.0;  // camera-to-IMU time offset: t_imu = t_cam + td_s
  Vec2 distort(const Vec2& normalized_xy) const;
  Vec2 undistort(const Vec2& pixel, int iterations = 6) const;
  Vec2 project(const Vec3& p_cam) const;
};

// Serialize / deserialize multi-map keyframes, poses and landmarks for cross-flight relocalization.
void saveMap(const std::string& path, const KeyframeIndex& index, const std::vector<Pose2>& poses,
             const std::vector<Vec2>& landmarks);
void loadMap(const std::string& path, KeyframeIndex& index, std::vector<Pose2>& poses,
             std::vector<Vec2>& landmarks);

// Sparse 3D SE(3) pose graph optimizer (anchor pose 0 fixed) using Eigen::SimplicialLDLT.
struct Pose3 {
  Vec3 p = Vec3::Zero();
  Quat q = Quat::Identity();
};

struct PoseEdge3 {
  int from = 0, to = 0;
  Pose3 meas;             // relative pose of `to` in `from`'s frame
  double w_p = 1.0;       // inverse position variance (1 / m^2)
  double w_r = 10.0;      // inverse rotation variance (1 / rad^2)
};

double optimizePoseGraph3D(std::vector<Pose3>& poses, const std::vector<PoseEdge3>& edges, int iterations = 10);

// 2D point-to-point ICP scan alignment (returns transform mapping source into target frame).
struct IcpResult2D {
  bool ok = false;
  Pose2 transform;
  double rms = 0.0;
  int matches = 0;
};
IcpResult2D icpAlign2D(const std::vector<Vec2>& source, const std::vector<Vec2>& target,
                       int max_iters = 20, double max_corr_dist = 2.0);

// Estimate camera-to-IMU time offset td_s (t_imu = t_cam + td_s) via normalized cross-correlation
// of angular-rate magnitudes.
double estimateTimeOffset(const std::vector<double>& t_cam, const std::vector<double>& cam_rate,
                          const std::vector<double>& t_imu, const std::vector<double>& imu_rate,
                          double max_offset_s = 0.1, double step_s = 0.002);

// Inverse-depth landmark parameterization (anchor frame normalized ray + rho = 1/depth).
inline Vec3 inverseDepthToPoint(const Pose3& anchor, double u_n, double v_n, double rho) {
  return anchor.p + anchor.q * (Vec3(u_n, v_n, 1.0) / rho);
}

}  // namespace kestrel
