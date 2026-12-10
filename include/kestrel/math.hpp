#pragma once

#include <Eigen/Dense>
#include <cmath>

namespace kestrel {

using Vec3 = Eigen::Vector3d;
using Mat3 = Eigen::Matrix3d;
using Quat = Eigen::Quaterniond;

constexpr double kPi = 3.14159265358979323846;
constexpr double kGravity = 9.80665;

// World frame is NED (north, east, down); body frame is FRD. Gravity points down (+z).
inline Vec3 gravityNed() { return {0.0, 0.0, kGravity}; }

inline Mat3 skew(const Vec3& v) {
  Mat3 m;
  m << 0.0, -v.z(), v.y(),
       v.z(), 0.0, -v.x(),
       -v.y(), v.x(), 0.0;
  return m;
}

// Exponential map: rotation vector -> unit quaternion.
inline Quat expQuat(const Vec3& rv) {
  const double angle = rv.norm();
  if (angle < 1e-12) return Quat(1.0, 0.5 * rv.x(), 0.5 * rv.y(), 0.5 * rv.z()).normalized();
  return Quat(Eigen::AngleAxisd(angle, rv / angle));
}

inline Mat3 expRot(const Vec3& rv) { return expQuat(rv).toRotationMatrix(); }

// Log map: rotation matrix -> rotation vector.
inline Vec3 logRot(const Mat3& R) {
  const Eigen::AngleAxisd aa(R);
  return aa.angle() * aa.axis();
}

inline double wrapPi(double a) { return std::remainder(a, 2.0 * kPi); }

// ZYX yaw of a body-to-world rotation.
inline double yawOf(const Mat3& R) { return std::atan2(R(1, 0), R(0, 0)); }

inline double sq(double x) { return x * x; }

}  // namespace kestrel
