#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "kestrel/nav.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/scene.hpp"
#include "kestrel/sensors.hpp"
#include "kestrel/vehicle.hpp"

// Velocity over the ground from a 4D mmWave radar, after the idea of christopherdoer/rio. Each point
// it returns has a direction and a Doppler shift, d_i . v_body = -v_r,i if it stands still, and
// 3-point RANSAC leaves out what does not. It needs neither light nor texture.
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

// `sigma_dir` (rad per axis) is the noise of the directions. Left out of the fit, it makes the drone seem
// slower than it is on every scan, by a percent or two, and that does not average out.
RadarEgoVel estimateRadarEgoVelocity(const std::vector<RadarPoint>& points, std::uint64_t seed = 1,
                                     double sigma_vr = 0.08, double min_snr_db = 8.0,
                                     int max_iters = 64, double inlier_thresh_mps = 0.25,
                                     int min_inliers = 4, double sigma_dir = 0.0);

// One scan: up to kRadarPoints echoes from ground, buildings and boxes in a view 120 degrees wide and
// high, centred 45 degrees below the nose. An echo weakens with the fourth power of its range, and one
// point in ten is false (multipath, clutter). `mount` is the small turn between where the radar really
// points and where the drone takes it to point. The points are as the drone sees them.
// shortcut: the radar sits at the centre of mass, so turning adds nothing; add its lever arm if one is studied.
constexpr int kRadarPoints = 40;
std::vector<RadarPoint> radarScan(const TruthState& x, const Terrain& terrain, const std::vector<Box>& boxes, const Mat3& mount,
                                  const SensorSpec& spec, Rng& rng);

// What a scan says about the velocity, or nothing if too few points agree. `speed` is about how fast
// the drone thinks it flies: an error of direction costs the more the faster it goes.
std::optional<Measurement> radarVelocity(const std::vector<RadarPoint>& scan, double speed, const SensorSpec& spec, std::uint64_t seed);

}  // namespace kestrel
