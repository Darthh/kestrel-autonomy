#pragma once

#include "kestrel/math.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensors.hpp"
#include "kestrel/terrain.hpp"

namespace kestrel {

struct WindSpec {
  double speed = 0.0;       // m/s, mean
  double from_deg = 270.0;  // direction the wind blows from, degrees clockwise from north
  double gust = 0.0;        // m/s, 1-sigma Gauss-Markov gusts per horizontal axis
  double gust_tau = 20.0;   // s
};

struct TruthState {
  Vec3 p = Vec3::Zero();
  Vec3 v = Vec3::Zero();
  Vec3 a = Vec3::Zero();  // achieved acceleration, world frame
  Quat q = Quat::Identity();
  Vec3 ba = Vec3::Zero();
  Vec3 bg = Vec3::Zero();
  Vec3 bvo = Vec3::Zero();
  double vo_scale = 1.0;
  Vec3 wind = Vec3::Zero();  // world frame, horizontal
};

struct ImuSample {
  Vec3 accel;  // specific force, body frame
  Vec3 gyro;   // angular rate, body frame
};

// Multirotor truth model. Acceleration follows the command through a first-order lag; the
// body tilts so that thrust plus linear rotor drag produce it; yaw turns toward the direction
// of travel. Rotor drag opposes the air-relative velocity in the rotor plane, which is what
// lets the filter see wind and velocity in the accelerometer. Starts at rest on the home pad.
class Vehicle {
 public:
  Vehicle(const SensorSpec& spec, const WindSpec& wind, const Terrain& terrain, Rng& rng, const Vec2& start = Vec2::Zero());

  // Advances the truth by dt and returns the IMU sample measured over that interval.
  ImuSample step(const Vec3& accel_cmd, double dt);

  Vec3 gpsPosition();
  double baroAltitude();
  double magYaw();
  Vec3 voVelocity();
  double laserRange();  // vertical distance to the terrain

  const TruthState& truth() const { return x_; }
  bool onGround() const { return on_ground_; }
  // VTOL wing flight: coordinated turns (bank-limited), no hover, nose along the velocity.
  void setWingMode(bool wing) { wing_ = wing; }
  // Changes the mean wind (gusts carry on around it).
  void setMeanWind(double speed, double from_deg);
  bool wingMode() const { return wing_; }

 private:
  SensorSpec spec_;
  WindSpec wind_;
  const Terrain& terrain_;
  Rng& rng_;
  TruthState x_;
  Vec3 mean_wind_ = Vec3::Zero();
  Vec2 gust_ = Vec2::Zero();
  double yaw_ = 0.0;
  bool on_ground_ = true;
  bool wing_ = false;
};

}  // namespace kestrel
