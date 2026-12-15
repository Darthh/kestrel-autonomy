#pragma once

#include "kestrel/math.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensors.hpp"
#include "kestrel/ship.hpp"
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

// The last time the vehicle came down: on the ship's deck or not, and how hard.
struct Touchdown {
  double t = -1.0;           // < 0: not yet
  bool on_deck = false;
  double deck_offset = 0.0;  // m from the landing spot
  double rel_speed = 0.0;    // m/s, vertical speed relative to the deck at contact
  double tilt = 0.0;         // rad, the deck's larger of roll and pitch at contact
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
  // Tail-sitter (V-BAT style): hovers nose-up with the thrust along body x, pitches over for
  // wing flight, and rotates no faster than a real airframe through the transition.
  void setTailsitter(bool tailsitter);
  bool tailsitter() const { return tailsitter_; }
  // Unit magnetic field in the body frame, plus noise (3-axis magnetometer). `disturbance`
  // rotates the field about the vertical, as a nearby magnetic source would.
  Vec3 magField(double disturbance = 0.0);
  bool wingMode() const { return wing_; }
  void setMaxSpeed(double speed) { max_speed_ = speed; }  // m/s, horizontal
  // Wing flight limits: the turn at the steepest bank and the fastest speed change, in m/s^2.
  void setWingLimits(double lateral, double along) {
    wing_lateral_ = lateral;
    wing_along_ = along;
  }
  // Ship operations: the vehicle starts on `ship`'s deck and is carried by it while on it. Away
  // from the deck the surface below is the sea, kFreeboard metres under the deck.
  void setShip(const Ship* ship);
  // After copying the vehicle together with its Rng and ship (a sim checkpoint): point it at the copies.
  void rebind(Rng& rng, const Ship* ship) {
    rng_ = &rng;
    ship_ = ship;
  }
  void setPayloadFraction(double fraction) { payload_ = fraction; }
  const Touchdown& touchdown() const { return touchdown_; }
  static constexpr double kDeckRadius = 12.0;  // m of flight deck around the landing spot
  static constexpr double kFreeboard = 6.0;    // m from the deck down to the sea

 private:
  double groundZ(const Vec2& north_east) const;  // NED z of the surface below
  SensorSpec spec_;
  WindSpec wind_;
  const Terrain& terrain_;
  Rng* rng_;  // a pointer, so a copied vehicle (a sim checkpoint) can draw from its own copy
  TruthState x_;
  Vec3 mean_wind_ = Vec3::Zero();
  Vec2 gust_ = Vec2::Zero();
  double yaw_ = 0.0;
  bool on_ground_ = true;
  bool wing_ = false;
  bool tailsitter_ = false;
  const Ship* ship_ = nullptr;
  double max_speed_ = 25.0;
  double wing_lateral_ = 6.87;  // m/s^2, 35 degrees of bank
  double wing_along_ = 2.0;     // m/s^2
  double payload_ = 0.0;
  double t_ = 0.0;
  Vec2 deck_offset_ = Vec2::Zero();  // where on the deck it stands, while it stands there
  Touchdown touchdown_;
};

}  // namespace kestrel
