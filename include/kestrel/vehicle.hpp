#pragma once

#include <optional>
#include <vector>

#include "kestrel/aero.hpp"
#include "kestrel/imu_model.hpp"
#include "kestrel/math.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/rotor.hpp"
#include "kestrel/sensors.hpp"
#include "kestrel/ship.hpp"
#include "kestrel/terrain.hpp"

namespace kestrel {

struct WindSpec {
  double speed = 0.0;       // m/s, mean
  double from_deg = 270.0;  // direction the wind blows from, degrees clockwise from north
  double gust = 0.0;        // m/s, 1-sigma Gauss-Markov gusts per horizontal axis
  double gust_tau = 20.0;   // s
  // Dryden turbulence and a logarithmic wind profile (MIL-F-8785C) instead of the gusts above:
  // `speed` is then the mean wind at 6.1 m (20 ft), and the gusts have a vertical part.
  bool dryden = false;
  Weather weather{};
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
  Vec3 wind = Vec3::Zero();  // world frame; vertical only with Dryden turbulence or rotor wakes
};

// The last time the vehicle came down: on the ship's deck or not, and how hard.
struct Touchdown {
  double t = -1.0;           // < 0: not yet
  bool on_deck = false;
  double deck_offset = 0.0;  // m from the landing spot
  double rel_speed = 0.0;    // m/s, vertical speed relative to the deck at contact
  double tilt = 0.0;         // rad, the deck's larger of roll and pitch at contact
};

// Battery pack. Charge is in % of a full, warm pack; loads are power draws in % of that per second.
struct BatterySpec {
  double start = 100.0;          // % charge at take-off
  double drain_hover = 0.10;     // %/s hovering
  double drain_speed2 = 0.0005;  // %/s per (m/s)^2 of rotor-borne flight
  double drain_wing = -1.0;      // %/s in wing flight; below 0, 0.35 x hover + 0.00005 %/s per (m/s)^2
  double ambient = 20.0;         // deg C of the air, and of the pack at take-off
};

// An illustrative lithium pack, not a calibrated cell model. The cell voltage sags under load
// through an internal resistance that grows in the cold, and the pack warms by I^2 R and cools
// toward the air. Two things lock charge away: cells colder than 15 C or hotter than 50 C hold
// less, and charge below the point where the voltage at hover load would sag through the 3.3 V
// cut-off can't be drawn (landing is in hover). `usable()` is what is left above both, in the
// same % as the drains, so a return-home cost can be compared against it directly.
class Battery {
 public:
  explicit Battery(const BatterySpec& spec = {}) : spec_(spec), charge_(spec.start), temp_(spec.ambient) {}
  void step(double load, double dt);   // load in %/s
  double usable() const;               // %
  double voltage(double load) const;   // V per cell under `load` (%/s)
  double charge() const { return charge_; }
  double temperature() const { return temp_; }  // deg C
  const BatterySpec& spec() const { return spec_; }

 private:
  double resistanceScale() const;  // internal resistance relative to 25 C
  double current(double load) const;  // relative to the hover current

  BatterySpec spec_;
  double charge_;
  double temp_;
};

// A load hung on a cable from the airframe's centre of mass (scenario key slung_mass): a point
// mass with quadratic air drag on an inextensible cable that can go slack. A taut cable pulls
// both ends together with whatever impulse stops them separating, so the load swings as a
// damped pendulum and jerks the airframe when the cable snaps taut.
struct SlungLoad {
  double mass = 0.0;     // kg; 0: no load
  double length = 3.0;   // m of cable
  bool attached = false;
  Vec3 p = Vec3::Zero(), v = Vec3::Zero();  // truth, NED
  bool on_ground = true;
  double tension = 0.0;  // N over the last step
  bool landed = false;   // came to rest on the ground after its release
  Vec3 landed_at = Vec3::Zero();
  // Angle of the cable from straight down, rad (0 while slack or released).
  double swing(const Vec3& hook) const;
};

// Multirotor truth model. Acceleration follows the command, saturated at the rotors' thrust
// limit, through the motors' spin-up lag and then the attitude's first-order lag; the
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
  double magYaw(Rng* noise = nullptr);  // from `noise`, for a second magnetometer, instead of the vehicle's stream
  Vec3 voVelocity();
  double laserRange();  // vertical distance to the terrain
  double rangeBelow() const;  // the same without noise

  const TruthState& truth() const { return x_; }
  const ImuSample& idealImu() const { return ideal_imu_; }  // the last step's, before any sensor error
  double rotorThrust() const;  // over the weight, for the vibration it makes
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
  Vec3 magField(double disturbance = 0.0, Rng* noise = nullptr);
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
  // A slung load of `mass` kg on `length` m of cable, resting on the ground under the vehicle
  // (rotor model only). A load cell at the hook tells the flight controller the cable tension,
  // which it lifts on top of the airframe's weight.
  void setSlungLoad(double mass, double length);
  void releaseLoad() { load_.attached = false; }
  const SlungLoad& slungLoad() const { return load_; }
  void setBattery(const BatterySpec& spec) { battery_ = Battery(spec); }
  // Rotor-borne flight: the most thrust, as a multiple of the (unloaded) weight, and the motors'
  // spin-up time constant. Thrust past the limit is cut horizontal-first.
  void setMotors(double thrust_to_weight, double motor_tau) {
    thrust_to_weight_ = thrust_to_weight;
    motor_tau_ = motor_tau;
  }
  // Six-degree-of-freedom rotor model (rotor.hpp) for rotor-borne flight, in place of the
  // two first-order lags; `spec.thrust_to_weight` and `motor_tau` come from setMotors.
  void setRotorModel(RotorSpec spec);
  // Rotor-borne flight with each rotor's thrust set directly (Rotorcraft::stepRotors), as an
  // outside autopilot flies it; needs the rotor model. Returns the IMU sample, as step() does.
  ImuSample stepRotors(const std::vector<double>& throttle, double dt);
  const Rotorcraft* rotorcraft() const { return rotor_ ? &*rotor_ : nullptr; }
  // Rotor i keeps `efficiency` of its thrust (rotor model only); unless `reported`, the
  // controller flies on as if it were healthy until reportRotor.
  void failRotor(int i, double efficiency, bool reported = true) {
    if (rotor_) rotor_->failRotor(i, efficiency, reported);
  }
  void reportRotor(int i, double efficiency) {
    if (rotor_) rotor_->reportRotor(i, efficiency);
  }
  // Extra rotor thrust near the ground (Cheeseman and Bennett).
  void setGroundEffect(bool on) { ground_effect_ = on; }
  // Positions of other rotorcraft this step; their wakes push down on this one below them.
  void setWakes(std::vector<Vec3> others) { wakes_ = std::move(others); }
  // Wing flight with lift, drag, stall and thrust from coefficients (aero.hpp) instead of
  // bank and speed-change limits alone; below the lift the wing can give, the rotors make up
  // the difference at hover power.
  void setWingSpec(const WingSpec& spec) { wing_spec_ = spec; }
  Air air() const { return atmosphere(wind_.weather, -x_.p.z()); }
  void setWingAero(bool on) { wing_aero_ = on; }
  double requiredLift() const { return required_lift_; }  // m/s^2 normal to the airspeed
  double wingAssist() const { return wing_assist_; }  // m/s^2 of lift the rotors are giving
  const Battery& battery() const { return battery_; }
  const Touchdown& touchdown() const { return touchdown_; }
  static constexpr double kDeckRadius = 12.0;  // m of flight deck around the landing spot
  static constexpr double kFreeboard = 6.0;    // m from the deck down to the sea

 private:
  double groundZ(const Vec2& north_east) const;  // NED z of the surface below
  Vec3 saturate(const Vec3& accel) const;        // the acceleration the rotors can give
  double supply() const;                         // share of full thrust the battery's voltage leaves
  double loadFactor() const;                     // 1 + the load cell's tension over the airframe's weight
  void stepLoad(double dt, double density);      // the slung load and its cable
  SensorSpec spec_;
  WindSpec wind_;
  const Terrain& terrain_;
  Rng* rng_;  // a pointer, so a copied vehicle (a sim checkpoint) can draw from its own copy
  TruthState x_;
  ImuOffset turn_on_;
  ImuSample ideal_imu_{Vec3::Zero(), Vec3::Zero()};
  std::optional<ImuErrors> imu_errors_;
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
  double thrust_to_weight_ = 2.0;
  double motor_tau_ = 0.04;          // s
  Vec3 motor_ = Vec3::Zero();        // acceleration the motors give, before the attitude catches up
  // Per unit mass, what the controller corrects for: last step's rotor drag, or with rotor aerodynamics
  // everything the accelerometer feels beyond the thrust it asked for, smoothed.
  Vec3 drag_ = Vec3::Zero();
  Battery battery_;
  std::optional<Rotorcraft> rotor_;
  const std::vector<double>* direct_ = nullptr;  // throttles, during stepRotors only
  bool ground_effect_ = false;
  std::vector<Vec3> wakes_;
  DrydenGust dryden_;
  bool wing_aero_ = false;
  WingSpec wing_spec_;
  double wing_assist_ = 0.0;
  double required_lift_ = 0.0;
  double t_ = 0.0;
  Vec2 deck_offset_ = Vec2::Zero();  // where on the deck it stands, while it stands there
  Touchdown touchdown_;
  SlungLoad load_;
  double load_power_ = 0.0;  // %/s, the last step's power draw
  double airframe_mass_ = 1.0;  // kg, the rotor model's, kept when a slung load is attached
  double tension_ff_ = 0.0;  // N, the hook's load cell, low-passed: the controller lifts this much more
};

}  // namespace kestrel
