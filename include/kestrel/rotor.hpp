#pragma once

#include <vector>

#include "kestrel/math.hpp"
#include "kestrel/propeller.hpp"

namespace kestrel {

// A multirotor airframe: n rotors evenly spaced on arms in an X layout, spinning in
// alternate directions. Mass and inertia are for the empty airframe; a payload scales both.
struct RotorSpec {
  int rotors = 4;                 // 4 (quad X) or 6 (hex X)
  double mass = 1.5;              // kg
  double arm = 0.25;              // m, centre to rotor
  Vec3 inertia{0.015, 0.015, 0.025};  // kg m^2, body x y z
  double yaw_moment = 0.016;      // m: reaction torque per newton of thrust
  double rotor_radius = 0.12;     // m, for ground effect
  double thrust_to_weight = 2.0;  // all rotors at full thrust, over the empty weight
  Vec2 cg = Vec2::Zero();  // horizontal centre of mass relative to hub, m
  double motor_tau = 0.04;        // s, rotor thrust spin-up time constant
  // Forces and torques of the air (Rotorcraft::setAir). Off, a rotor gives the thrust it is told to
  // whatever air it flies through, and drag is left to the caller.
  bool aero = false;
  // With `aero`, RotorPy's rotors in place of the blade-element ones: thrust goes with the square of rotor speed,
  // less `climb_k` and plus `glide_k` below, and the motors lag in speed. The equations of
  // Multirotor.compute_body_wrench in RotorPy 3.0.0 (Copyright 2023 RotorPy Authors, MIT, THIRD_PARTY_NOTICES.md),
  // which are also those of PX4's Gazebo drones. RotorPy's k_flap is the same moment as a greater rotor_height.
  bool rotorpy = false;
  double climb_k = 0.0;  // 1/s, thrust lost per unit mass and m/s of climb at hover speed (k_z)
  double glide_k = 0.0;  // 1/m, thrust gained per unit mass and squared speed across the rotors (k_h)
  Propeller propeller;
  double drag_k = 0.16;  // 1/s, rotor drag per unit mass at hover thrust; it grows with rotor speed
  Vec3 body_cda{0.012, 0.012, 0.04};  // m^2, drag coefficient times area of the airframe along each body axis
  double rotor_height = 0.03;         // m, rotor plane above the centre of mass
  double merit = 0.0;  // the rotors' figure of merit in a hover; above 0, Rotorcraft::power is worked out
  // 1/m, the airframe's sideways drag per unit mass and squared airspeed, as a navigation filter models it.
  double bodyDrag() const { return aero ? 0.25 * 1.225 * (body_cda.x() + body_cda.y()) / mass : 0.0; }
};

// Six-degree-of-freedom rotorcraft: per-rotor thrust with a first-order motor lag, rigid-body
// rotation (J dw/dt = tau - w x J w), and the flight controller's inner loops, which turn a
// wanted thrust vector and heading into rotor commands:
//   attitude (SO(3) error, log map) -> body-rate setpoint -> rate loop -> torque -> mixer.
// With aerodynamics on, the rate loop also builds up the torque that steady wind asks for.
// The mixer keeps thrust and roll/pitch first and gives up yaw when the rotors saturate, so
// yaw authority is limited the way it is on a real multirotor. A rotor can fail (a share of
// its thrust lost); the controller is told, as ESC telemetry would tell it, and re-allocates
// over the rest. A failure can also go unreported, until a detector (fdi.hpp) isolates it. With too few rotors left to hold yaw (a quad), it stops trying: it keeps the
// thrust direction only and lets the airframe spin.
class Rotorcraft {
 public:
  explicit Rotorcraft(const RotorSpec& spec = {});

  // Advances the rotation by dt toward `thrust_cmd` (wanted thrust per unit mass, world
  // frame) and `yaw`; `mass_factor` is (1 + payload). `thrust_gain` scales every rotor's
  // thrust (ground effect). Substeps internally.
  void step(const Vec3& thrust_cmd, double yaw, double mass_factor, double thrust_gain, double dt);
  // Advances by dt with each rotor's thrust commanded directly as a fraction (0..1) of its
  // maximum, as an autopilot's motor outputs are, bypassing the inner loops and the mixer.
  // Rotor i sits at angle pi/n + 2 pi i/n from the nose, clockwise seen from above (rotor 0 is
  // front right); even rotors spin counter-clockwise, odd ones clockwise.
  void stepRotors(const std::vector<double>& throttle, double mass_factor, double thrust_gain, double dt);
  // The rotors go steadily from one set of measured speeds (rad/s) to the next over dt: no commands, and no motor
  // lag to follow. For flying the model over a recording (rollout.hpp). `rotor_ct` and `rotor_radius_m` turn a
  // speed into a thrust.
  void stepMeasured(const std::vector<double>& from, const std::vector<double>& to, double dt);
  // Takes up a recorded attitude and body rates, with the rotors settled at `rotors`: speeds (rad/s) if
  // `measured`, else throttles.
  void start(const Mat3& attitude, const Vec3& rates, const std::vector<double>& rotors, bool measured);
  // A steady moment on the airframe that nothing here explains (N m, body axes).
  void setMoment(const Vec3& moment) { moment_ = moment; }
  // The air for the next step, with spec().aero: velocity through it (world frame, m/s), its density
  // (kg/m^3), and the share of full thrust the battery's voltage leaves.
  void setAir(const Vec3& velocity, double density, double supply) {
    air_ = velocity;
    density_ratio_ = density / kSeaLevelDensity;
    supply_ = supply;
  }
  // Standing on the ground: level at `yaw` and not rotating. The rotors keep spinning up.
  void settle(double yaw);

  // Thrust per unit mass, world frame, averaged over the last step; with spec().aero, every force of the air.
  const Vec3& thrust() const { return thrust_avg_; }
  const Mat3& attitude() const { return R_; }
  const Vec3& rates() const { return w_; }  // body frame, rad/s
  const std::vector<double>& rotorThrust() const { return thrust_; }  // N
  // A rotor's angular momentum (N m s) per square root of its thrust in still air (N); 0 without blade-element aerodynamics.
  double momentumPerRootNewton() const { return spec_.aero && !spec_.rotorpy ? rotor_inertia_ * tip_per_root_newton_ / spec_.rotor_radius : 0.0; }
  double maxRotorThrust() const { return t_max_; }  // N per rotor
  // Per-rotor thrust (N) the last step's commands give through the nominal motor lag, as if
  // every motor were healthy, averaged over the step: the controller's own motor model.
  const std::vector<double>& modelThrust() const { return model_avg_; }

  // Shaft power of the last step over that of a hover at the empty weight in sea-level air. 0 without spec().merit.
  double power() const { return power_; }

  // Mean speed of the rotors by that model, over their speed in a hover. 1 without aerodynamics.
  double rotorSpeed() const;

  // Rotor i keeps `efficiency` (0 = dead, 1 = healthy) of its thrust from now on. Unless
  // `reported`, the controller keeps allocating as if it were healthy until reportRotor.
  void failRotor(int i, double efficiency, bool reported = true);
  // The controller learns that rotor i keeps `efficiency` and re-allocates over the rest.
  void reportRotor(int i, double efficiency);
  static constexpr double kSeaLevelDensity = 1.225;  // kg/m^3, at which thrust_to_weight holds
  bool yawLost() const { return yaw_lost_; }
  const RotorSpec& spec() const { return spec_; }

  // The mixer: per-rotor thrusts (N) for a collective thrust (N) and body torques (N m),
  // within [0, max]. Thrust and roll/pitch come first; yaw takes what is left.
  // The result is good until the next call: this runs 800 times a second, and allocates nothing.
  const std::vector<double>& allocate(double thrust, const Vec3& torque);
  // Collective thrust (N) and body torque (N m) that per-rotor thrusts produce.
  void wrench(const std::vector<double>& thrust, double& total, Vec3& torque) const;

 private:
  void updateAllocation();
  // N in still sea-level air at a shaft speed (rad/s).
  double stillThrust(double speed) const { return sq(speed * spec_.rotor_radius / tip_per_root_newton_); }
  // One substep: the motors toward `cmd` (N per rotor), then the rigid body.
  void integrate(const std::vector<double>& cmd, double mass, const Vec3& J, double motor, double thrust_gain, double h);
  // Force (N) and torque (N m) of the air on the rotors and the airframe, body frame.
  void aerodynamics(double thrust_gain, double h, Vec3& force, Vec3& torque);

  RotorSpec spec_;
  double t_max_ = 0.0;
  Eigen::Matrix<double, 4, Eigen::Dynamic> B_;      // wrench from rotor thrusts
  Eigen::Matrix<double, Eigen::Dynamic, 4> alloc_;  // pseudo-inverse over working rotors
  Eigen::VectorXd base_, yaw_, coll_;  // N per rotor: for thrust, roll and pitch; for yaw; and for a newton of thrust
  std::vector<double> mixed_;          // N, what allocate() returned last
  std::vector<Vec3> arms_;             // m, from the centre of mass to each rotor
  std::vector<double> efficiency_;  // what each rotor gives
  std::vector<double> assumed_;     // what the controller allocates for
  std::vector<double> thrust_;  // N, actual (after the motor lag and any failure)
  std::vector<double> model_;      // N, the commands through the nominal motor lag
  std::vector<double> model_avg_;  // N, model_ averaged over the last step
  Mat3 R_ = Mat3::Identity();
  Vec3 w_ = Vec3::Zero();
  Vec3 trim_ = Vec3::Zero();  // N m, the rate loop's integral
  Vec3 thrust_avg_ = Vec3::Zero();
  Vec3 air_ = Vec3::Zero();
  Vec3 moment_ = Vec3::Zero();
  double density_ratio_ = 1.0, supply_ = 1.0;
  double tip_per_root_newton_ = 0.0;  // m/s of blade tip speed per square root of static thrust
  double rotor_inertia_ = 0.0;        // kg m^2, propeller and motor bell
  double spin_ = 0.0;                 // N m s, the rotors' angular momentum along body z
  double power_ = 0.0;
  bool yaw_lost_ = false;
};

// Steady level flight at `speed` (m/s) in still sea-level air, with spec.aero: how far the airframe leans, and the
// shaft power over a hover's (0 without spec.merit).
struct LevelFlight {
  double tilt = 0.0;  // rad
  double power = 0.0;
};
LevelFlight levelFlight(const RotorSpec& spec, double speed);

// Ground effect on a rotor (Cheeseman and Bennett): thrust at the same power rises as
// 1 / (1 - (R / 4z)^2) at height z above the surface. Clamped near the ground.
double groundEffectGain(double height, double rotor_radius);

// Downward air speed (m/s) in the wake of a hovering rotorcraft `above` metres higher and
// `lateral` metres to the side. Momentum theory gives the far-wake speed 2 v_i, which spreads
// and slows with distance below the rotors; outside the wake it is zero.
double rotorWake(double above, double lateral, const RotorSpec& spec, double mass_factor = 1.0);

}  // namespace kestrel
