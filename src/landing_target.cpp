#include "kestrel/landing_target.hpp"

#include <cmath>

namespace kestrel {
namespace {

constexpr double kFixFloor = 0.05;         // m: marker size and attitude-estimate error, per axis
constexpr double kTargetAccel = 0.5;       // m/s^2, white acceleration of the target (a ship's turns; a pad has none)
constexpr double kVehicleVelNoise = 0.1;   // m/s, error of the vehicle's estimated velocity, which moves the offset
constexpr double kStartVelSigma = 1.0;     // m/s, the target's velocity against the vehicle's when a track starts
constexpr double kMinElevation = 0.2;      // sine: a beacon nearer the horizon is too far out to scale by height

double rad(double deg) { return deg * kPi / 180.0; }

}  // namespace

std::optional<TargetSighting> sightTarget(const TruthState& x, const Vec3& target, const Vec3& axis, bool apriltag,
                                          const SensorSpec& spec, Rng& rng) {
  const Vec3 rel = target - x.p;
  const double d = rel.norm();
  if (d > spec.target_range || d < 1e-3) return std::nullopt;
  const Vec3 los = x.q.toRotationMatrix().transpose() * rel / d;
  if (los.dot(axis) < std::cos(0.5 * rad(spec.target_fov))) return std::nullopt;
  if (rng.uniform() >= spec.target_detect) return std::nullopt;
  const double sigma = rad(spec.target_noise);
  TargetSighting s;
  s.los = (los + rng.normal3(sigma)).normalized();  // the share along the line of sight normalises away
  // shortcut: a tag's range error grows linearly here; a real tag's depth error grows nearer the
  // square of distance over tag size. Model the tag's size if tag choice ever matters.
  if (apriltag) s.distance = d * (1.0 + rng.normal(sigma));
  return s;
}

std::optional<TargetFix> targetFix(const TargetSighting& s, const Quat& q, double height, const SensorSpec& spec) {
  const Vec3 u = q * s.los;
  double range = s.distance;
  TargetFix f;
  if (!std::isfinite(range)) {
    if (u.z() < kMinElevation || !(height > 0.0)) return std::nullopt;
    range = height / u.z();
    f.offset = range * u.head<2>();
    f.var = sq(spec.range_sigma * f.offset.norm() / height);  // the altimeter's error scales the offset
  } else {
    f.offset = range * u.head<2>();
  }
  f.var += sq(rad(spec.target_noise) * range) + sq(kFixFloor);
  return f;
}

void TargetEstimator::predict(const Vec2& vehicle_velocity, double dt) {
  r_ += (v_ - vehicle_velocity) * dt;
  Mat2 F;
  F << 1.0, dt, 0.0, 1.0;
  const double a = sq(kTargetAccel);
  Mat2 Q;
  Q << sq(kVehicleVelNoise) * dt + a * dt * dt * dt / 3.0, a * dt * dt / 2.0, a * dt * dt / 2.0, a * dt;
  P_ = F * P_ * F.transpose() + Q;
}

void TargetEstimator::update(const TargetFix& fix, double age, const Vec2& vehicle_velocity, double t) {
  if (!valid(t)) {
    r_ = fix.offset;
    v_ = vehicle_velocity;
    P_ << fix.var, 0.0, 0.0, sq(kStartVelSigma);
    last_fix_ = t;
    return;
  }
  // shortcut: a late fix is compared with the offset wound back along the current velocities, and
  // the covariance is not; fine for camera latencies under 0.2 s, keep a state history beyond.
  const Vec2 y = fix.offset - (r_ - (v_ - vehicle_velocity) * age);
  const double S = P_(0, 0) + fix.var;
  const Vec2 K = P_.col(0) / S;
  r_ += K(0) * y;
  v_ += K(1) * y;
  P_ -= K * P_.row(0);
  last_fix_ = t;
}

}  // namespace kestrel
