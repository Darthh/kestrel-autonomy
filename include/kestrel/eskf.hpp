#pragma once

#include "kestrel/math.hpp"

namespace kestrel {

// Nominal navigation state. q rotates body (FRD) into world (NED).
struct NavState {
  Vec3 p = Vec3::Zero();    // position, m
  Vec3 v = Vec3::Zero();    // velocity, m/s
  Quat q = Quat::Identity();
  Vec3 ba = Vec3::Zero();   // accelerometer bias, m/s^2
  Vec3 bg = Vec3::Zero();   // gyro bias, rad/s
  Vec3 bvo = Vec3::Zero();  // visual-odometry velocity bias (body frame), m/s
};

struct EskfParams {
  double accel_noise = 0.05;     // m/s^2 per IMU sample
  double gyro_noise = 0.002;     // rad/s per IMU sample
  double accel_bias_rw = 2e-4;   // m/s^2 / sqrt(s)
  double gyro_bias_rw = 2e-5;    // rad/s / sqrt(s)
  double vo_bias_sigma = 0.15;   // m/s, steady state of the Gauss-Markov bias
  double vo_bias_tau = 200.0;    // s, correlation time of that bias
};

// 18-state error-state Kalman filter (Sola, "Quaternion kinematics for the
// error-state Kalman filter", 2017). Error state: dp, dv, dtheta (body frame),
// dba, dbg, dbvo. The attitude error is local: R_true = R * Exp(dtheta).
class Eskf {
 public:
  static constexpr int N = 18;
  using VecN = Eigen::Matrix<double, N, 1>;
  using MatN = Eigen::Matrix<double, N, N>;

  // Chi-square gates at 99.9 %: innovations beyond them are rejected as outliers.
  static constexpr double kGate1 = 10.83;
  static constexpr double kGate3 = 16.27;

  Eskf(const EskfParams& params, const NavState& x0, const MatN& P0);

  // Strapdown propagation with one IMU sample covering the next dt seconds.
  void predict(const Vec3& accel, const Vec3& gyro, double dt);

  // Each update returns false (and changes nothing) if the innovation fails its gate.
  bool updateGpsPosition(const Vec3& z, double sigma_h, double sigma_v);
  bool updateBaroAltitude(double altitude, double sigma);
  bool updateMagYaw(double yaw, double sigma);
  bool updateVoVelocity(const Vec3& v_body, double sigma);

  const NavState& state() const { return x_; }
  const MatN& cov() const { return P_; }
  double yawSigma() const;
  double lastNis() const { return last_nis_; }

  // Measurement models, public so tests can check Jacobians numerically.
  static Vec3 voModel(const NavState& x);
  static Eigen::Matrix<double, 3, N> voJacobian(const NavState& x);
  static Eigen::Matrix<double, 1, N> yawJacobian(const NavState& x);
  static NavState boxPlus(const NavState& x, const VecN& dx);  // inject an error state

 private:
  template <int M>
  bool update(const Eigen::Matrix<double, M, 1>& residual, const Eigen::Matrix<double, M, N>& H,
              const Eigen::Matrix<double, M, M>& R, double gate);

  EskfParams params_;
  NavState x_;
  MatN P_;
  double last_nis_ = 0.0;
};

}  // namespace kestrel
