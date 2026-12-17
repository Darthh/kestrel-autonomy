#pragma once

#include <limits>
#include <optional>

#include "kestrel/nav.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensors.hpp"
#include "kestrel/vehicle.hpp"

// Precision landing (scenario key landing_target): a downward camera that sees a marker on the
// landing spot, an IR-LOCK beacon or an AprilTag, and a small filter that tracks where the spot
// is relative to the vehicle, as PX4's landing_target_estimator does. Guidance flies to the spot
// relative to the vehicle, so the vehicle's own position error drops out of the touchdown error.
namespace kestrel {

struct TargetSighting {
  Vec3 los = Vec3::UnitZ();  // unit line of sight to the target, body frame, noise included
  double distance = std::numeric_limits<double>::quiet_NaN();  // m along it: AprilTag only
};

// One camera frame. The camera looks along `axis` (body frame) with a cone of spec.target_fov
// degrees and sees `target` (world NED) inside the cone and within spec.target_range, in
// spec.target_detect of its frames. The bearing carries spec.target_noise degrees of noise per
// axis; an AprilTag's distance carries the same share of itself, so its position error grows
// with distance.
std::optional<TargetSighting> sightTarget(const TruthState& x, const Vec3& target, const Vec3& axis, bool apriltag,
                                          const SensorSpec& spec, Rng& rng);

struct TargetFix {
  Vec2 offset = Vec2::Zero();  // m, from the vehicle to the target: north, east
  double var = 0.0;            // m^2 per axis
};
// A sighting turned into the world by the estimated attitude q: along the line of sight to the
// tag's distance (AprilTag), or down to `height` above the target (IR-LOCK, from the altimeter).
// Nothing for a beacon sighted too near the horizon to scale by a height.
std::optional<TargetFix> targetFix(const TargetSighting& s, const Quat& q, double height, const SensorSpec& spec);

// The target's offset from the vehicle and its velocity, per horizontal axis a constant-velocity
// Kalman filter driven by the vehicle's estimated velocity. Both axes share one covariance: the
// model and the noise are the same on each.
class TargetEstimator {
 public:
  static constexpr double kLostAfter = 1.0;  // s without a fix before guidance stops using the track
  void predict(const Vec2& vehicle_velocity, double dt);
  // A fix taken `age` seconds ago. After a gap the track restarts at the fix, with the target
  // moving as the vehicle does (it is holding over the spot, matched to its speed).
  void update(const TargetFix& fix, double age, const Vec2& vehicle_velocity, double t);
  bool valid(double t) const { return t - last_fix_ < kLostAfter; }
  const Vec2& offset() const { return r_; }
  const Vec2& velocity() const { return v_; }  // the target's, world frame
  const Mat2& cov() const { return P_; }       // per axis: offset, target velocity

 private:
  double last_fix_ = -std::numeric_limits<double>::infinity();
  Vec2 r_ = Vec2::Zero(), v_ = Vec2::Zero();
  Mat2 P_ = Mat2::Identity();
};

}  // namespace kestrel
