#pragma once

#include <cstdint>
#include <vector>

#include "kestrel/nav.hpp"

// 4D mmWave Radar Inertial Odometry (RIO) ego-velocity estimator inspired by christopherdoer/rio.
// Solves d_i . v_body = -v_r,i with 3-point RANSAC to reject moving targets and static clutter.
namespace kestrel {

struct RadarPoint {
  Vec3 dir_body = Vec3::UnitX();  // unit vector from radar toward reflection, body frame
  double radial_vel_mps = 0.0;    // measured radial Doppler velocity (+ moving away, - approaching)
  double range_m = 0.0;
  double snr_db = 20.0;
};

struct RadarEgoVel {
  bool ok = false;
  Vec3 v_body = Vec3::Zero();
  Mat3 cov = Mat3::Zero();
  int inliers = 0;
  double inlier_ratio = 0.0;
};

RadarEgoVel estimateRadarEgoVelocity(const std::vector<RadarPoint>& points, std::uint64_t seed = 1,
                                     double sigma_vr = 0.08, double min_snr_db = 8.0,
                                     int max_iters = 64, double inlier_thresh_mps = 0.25,
                                     int min_inliers = 4);

}  // namespace kestrel
