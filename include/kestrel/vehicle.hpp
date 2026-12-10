#pragma once

#include "kestrel/math.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

// Sensor error model. The filter is tuned from the same numbers ("matched" tuning),
// so its covariance can be checked for consistency against the truth.
struct SensorSpec {
  double imu_rate = 200.0;        // Hz
  double accel_noise = 0.05;      // m/s^2 per sample
  double gyro_noise = 0.002;      // rad/s per sample
  double accel_bias0 = 0.05;      // m/s^2, 1-sigma turn-on bias
  double gyro_bias0 = 0.0035;     // rad/s, 1-sigma turn-on bias
  double accel_bias_rw = 2e-4;    // m/s^2 / sqrt(s)
  double gyro_bias_rw = 2e-5;     // rad/s / sqrt(s)
  double gps_rate = 5.0;          // Hz
  double gps_sigma_h = 1.5;       // m
  double gps_sigma_v = 3.0;       // m
  double baro_rate = 25.0;        // Hz
  double baro_sigma = 0.4;        // m
  double mag_rate = 10.0;         // Hz
  double mag_sigma = 0.03;        // rad
  double vo_rate = 20.0;          // Hz
  double vo_sigma = 0.10;         // m/s white noise
  double vo_bias_sigma = 0.15;    // m/s, slowly varying (Gauss-Markov) body-frame bias
  double vo_bias_tau = 200.0;     // s
};

struct TruthState {
  Vec3 p = Vec3::Zero();
  Vec3 v = Vec3::Zero();
  Vec3 a = Vec3::Zero();  // achieved acceleration, world frame
  Quat q = Quat::Identity();
  Vec3 ba = Vec3::Zero();
  Vec3 bg = Vec3::Zero();
  Vec3 bvo = Vec3::Zero();
};

struct ImuSample {
  Vec3 accel;  // specific force, body frame
  Vec3 gyro;   // angular rate, body frame
};

// Multirotor truth model: acceleration follows the command through a first-order lag,
// the body tilts so thrust produces that acceleration, and yaw turns toward the
// direction of travel. Starts at rest on the ground at the origin.
class Vehicle {
 public:
  Vehicle(const SensorSpec& spec, Rng& rng);

  // Advances the truth by dt and returns the IMU sample measured over that interval.
  ImuSample step(const Vec3& accel_cmd, double dt);

  Vec3 gpsPosition();
  double baroAltitude();
  double magYaw();
  Vec3 voVelocity();

  const TruthState& truth() const { return x_; }
  bool onGround() const { return on_ground_; }

 private:
  SensorSpec spec_;
  Rng& rng_;
  TruthState x_;
  double yaw_ = 0.0;
  bool on_ground_ = true;
};

}  // namespace kestrel
