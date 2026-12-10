#include "kestrel/vehicle.hpp"

#include <algorithm>

namespace kestrel {
namespace {

constexpr double kAccelLag = 0.25;              // s
constexpr double kYawRate = 45.0 * kPi / 180.0;  // rad/s
constexpr double kHeadingSpeed = 2.0;           // m/s before yaw follows the velocity

// Body axes from the specific force (thrust is along -z body) and a yaw angle.
Mat3 attitudeFrom(const Vec3& specific_force, double yaw) {
  const Vec3 zb = -specific_force.normalized();
  const Vec3 heading(std::cos(yaw), std::sin(yaw), 0.0);
  const Vec3 yb = zb.cross(heading).normalized();
  Mat3 R;
  R.col(0) = yb.cross(zb);
  R.col(1) = yb;
  R.col(2) = zb;
  return R;
}

}  // namespace

Vehicle::Vehicle(const SensorSpec& spec, Rng& rng) : spec_(spec), rng_(rng) {
  x_.ba = rng_.normal3(spec_.accel_bias0);
  x_.bg = rng_.normal3(spec_.gyro_bias0);
  x_.bvo = rng_.normal3(spec_.vo_bias_sigma);
}

ImuSample Vehicle::step(const Vec3& accel_cmd, double dt) {
  x_.a += (accel_cmd - x_.a) * std::min(1.0, dt / kAccelLag);
  if (on_ground_ && x_.a.z() >= 0.0) x_.a.setZero();  // cannot push into the ground

  const Vec3 v_h(x_.v.x(), x_.v.y(), 0.0);
  if (v_h.norm() > kHeadingSpeed) {
    const double err = wrapPi(std::atan2(v_h.y(), v_h.x()) - yaw_);
    yaw_ = wrapPi(yaw_ + std::clamp(err, -kYawRate * dt, kYawRate * dt));
  }

  const Mat3 R0 = x_.q.toRotationMatrix();
  const Mat3 R1 = attitudeFrom(x_.a - gravityNed(), yaw_);
  const Vec3 v0 = x_.v;

  x_.p += x_.v * dt + 0.5 * x_.a * dt * dt;
  x_.v += x_.a * dt;
  x_.q = Quat(R1);
  if (x_.p.z() >= 0.0) {  // touchdown or still on the pad
    x_.p.z() = 0.0;
    x_.v.setZero();
    x_.a.setZero();
    on_ground_ = true;
  } else {
    on_ground_ = false;
  }

  // Measure the acceleration that actually happened, so touchdown shows up as a shock.
  const Vec3 a_eff = (x_.v - v0) / dt;
  ImuSample imu;
  imu.accel = R0.transpose() * (a_eff - gravityNed()) + x_.ba + rng_.normal3(spec_.accel_noise);
  imu.gyro = logRot(R0.transpose() * R1) / dt + x_.bg + rng_.normal3(spec_.gyro_noise);

  const double sqrt_dt = std::sqrt(dt);
  const double phi = std::exp(-dt / spec_.vo_bias_tau);
  x_.ba += rng_.normal3(spec_.accel_bias_rw * sqrt_dt);
  x_.bg += rng_.normal3(spec_.gyro_bias_rw * sqrt_dt);
  x_.bvo = phi * x_.bvo + rng_.normal3(spec_.vo_bias_sigma * std::sqrt(1.0 - phi * phi));
  return imu;
}

Vec3 Vehicle::gpsPosition() {
  return x_.p + Vec3(rng_.normal(spec_.gps_sigma_h), rng_.normal(spec_.gps_sigma_h),
                     rng_.normal(spec_.gps_sigma_v));
}

double Vehicle::baroAltitude() { return -x_.p.z() + rng_.normal(spec_.baro_sigma); }

double Vehicle::magYaw() {
  return wrapPi(yawOf(x_.q.toRotationMatrix()) + rng_.normal(spec_.mag_sigma));
}

Vec3 Vehicle::voVelocity() {
  return x_.q.toRotationMatrix().transpose() * x_.v + x_.bvo + rng_.normal3(spec_.vo_sigma);
}

}  // namespace kestrel
