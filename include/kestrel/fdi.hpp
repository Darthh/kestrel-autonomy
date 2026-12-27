#pragma once

#include <deque>
#include <vector>

#include "kestrel/math.hpp"
#include "kestrel/rotor.hpp"

namespace kestrel {

// Motor failure detection and isolation from the IMU alone, with no ESC telemetry: the
// residual-based approach of PX4's and ArduPilot's failure detectors. Over a short sliding
// window it compares the wrench the commanded rotor thrusts predict (through the nominal
// motor lag) with the wrench the IMU measured: torque from the change in body rate
// (J dw/dt + w x J w) and collective thrust from the body-z specific force. A rotor that has
// lost thrust leaves a residual along its own column of the mixer matrix, so each single-rotor
// hypothesis is fitted by least squares and the best one, if it explains the residual and the
// loss is large, is the failed rotor. It latches on the first rotor it isolates, which the
// controller then treats as dead, as PX4 does: the windowed residual lags the motor's spin-down,
// so how much thrust the rotor keeps is not yet known when it is isolated.
class MotorFdi {
 public:
  // `mass_factor` is (1 + payload), as for Rotorcraft::step; `dt` the IMU interval.
  MotorFdi(const RotorSpec& spec, double mass_factor, double dt);

  // One IMU interval: body rate (rad/s) and specific force (m/s^2), body frame, and the
  // per-rotor thrust (N) the controller's commands should have given over it
  // (Rotorcraft::modelThrust). With `armed` false (on or near the ground, where contact
  // forces swamp the model) the history is cleared. True on the step it isolates a rotor.
  bool update(const Vec3& gyro, const Vec3& accel, const std::vector<double>& model_thrust, bool armed);

  int isolated() const { return isolated_; }  // the failed rotor, -1 until one is isolated
  int suspect() const { return suspect_; }           // the best single-rotor fit last step, -1 if none
  double suspectLoss() const { return suspect_loss_; }  // N of thrust that fit says it lost

  static constexpr double kWindow = 0.05;    // s of IMU history in each residual
  static constexpr double kPersist = 0.02;   // s the same rotor must stay the suspect
  static constexpr double kMinLoss = 0.3;    // share of its modelled thrust a rotor must have lost
  static constexpr double kAirTime = 0.5;    // s over which it learns the air's own forces and moments
  static constexpr double kMinFit = 0.8;     // share of the residual the single-rotor fit must explain

 private:
  struct Sample {
    Vec3 gyro;
    Vec3 alpha;    // rad/s^2 the model predicts
    double thrust;  // N, modelled minus measured collective
    std::vector<double> model;
  };
  RotorSpec spec_;
  double mass_, dt_;
  Vec3 J_;
  Eigen::Matrix<double, 4, Eigen::Dynamic> B_;  // thrust and body torques per newton of each rotor
  double t_max_ = 0.0;                          // N per rotor
  double momentum_ = 0.0;                       // N m s per square root of a rotor's thrust
  int window_, persist_;
  std::deque<Sample> history_;
  Eigen::Vector4d air_ = Eigen::Vector4d::Zero();  // the residual of a healthy airframe in this air
  bool settled_ = false;
  int suspect_ = -1, last_ = -1, streak_ = 0, isolated_ = -1;
  double suspect_loss_ = 0.0;
};

}  // namespace kestrel
