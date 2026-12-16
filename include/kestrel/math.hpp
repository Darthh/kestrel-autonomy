#pragma once

#include <Eigen/Dense>
#include <cmath>

namespace kestrel {

// The navigation code's number type. Everything is double unless a target defines
// KESTREL_SCALAR=float to check that the filter holds up in single precision (see test_precision.cpp).
#ifndef KESTREL_SCALAR
#define KESTREL_SCALAR double
#endif
using Scalar = KESTREL_SCALAR;

using Vec2 = Eigen::Matrix<Scalar, 2, 1>;
using Vec3 = Eigen::Matrix<Scalar, 3, 1>;
using Mat3 = Eigen::Matrix<Scalar, 3, 3>;
using Quat = Eigen::Quaternion<Scalar>;

constexpr double kPi = 3.14159265358979323846;
constexpr double kGravity = 9.80665;

// World frame is NED (north, east, down); body frame is FRD. Gravity points down (+z).
inline Vec3 gravityNed() { return {Scalar(0), Scalar(0), Scalar(kGravity)}; }

inline Mat3 skew(const Vec3& v) {
  Mat3 m;
  m << Scalar(0), -v.z(), v.y(),
       v.z(), Scalar(0), -v.x(),
       -v.y(), v.x(), Scalar(0);
  return m;
}

// Exponential map: rotation vector -> unit quaternion.
inline Quat expQuat(const Vec3& rv) {
  const Scalar angle = rv.norm();
  if (angle < Scalar(1e-12)) return Quat(Scalar(1), rv.x() / 2, rv.y() / 2, rv.z() / 2).normalized();
  return Quat(Eigen::AngleAxis<Scalar>(angle, rv / angle));
}

inline Mat3 expRot(const Vec3& rv) { return expQuat(rv).toRotationMatrix(); }

// Log map: rotation matrix -> rotation vector.
inline Vec3 logRot(const Mat3& R) {
  const Eigen::AngleAxis<Scalar> aa(R);
  return aa.angle() * aa.axis();
}

template <class T>
T wrapPi(T a) { return std::remainder(a, T(2 * kPi)); }

// ZYX yaw of a body-to-world rotation.
inline Scalar yawOf(const Mat3& R) { return std::atan2(R(1, 0), R(0, 0)); }

template <class T>
T sq(T x) { return x * x; }

}  // namespace kestrel
