#include "kestrel/rotor.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace kestrel {
namespace {

constexpr double kAirDensity = 1.225;  // kg/m^3
constexpr int kSubsteps = 4;
// Inner-loop gains: attitude error to rate setpoint (1/s), rate error to angular acceleration (1/s).
constexpr double kAttGain = 6.0, kAttGainYaw = 2.5;
constexpr double kRateGain = 18.0, kRateGainYaw = 8.0;
constexpr double kMaxRate = 3.5, kMaxYawRate = 1.5;  // rad/s setpoint limits
constexpr double kYawDrag = 6e-4;  // N m s^2: aerodynamic drag on a spinning airframe

// Body axes from the thrust direction (thrust acts along -z body) and a heading.
Mat3 attitudeFor(const Vec3& thrust, double yaw) {
  const Vec3 zb = -thrust.normalized();
  const Vec3 heading(std::cos(yaw), std::sin(yaw), 0.0);
  Vec3 yb = zb.cross(heading);
  yb = yb.norm() > 1e-6 ? Vec3(yb.normalized()) : Vec3(zb.unitOrthogonal());
  Mat3 R;
  R.col(0) = yb.cross(zb);
  R.col(1) = yb;
  R.col(2) = zb;
  return R;
}

}  // namespace

void RotorSpec::setRpm(RpmModel model) {
  const double moment = model.torque_per_rpm2 / model.thrust_per_rpm2;
  const double ratio = rotors * model.thrust_per_rpm2 * sq(model.max_rpm) / (mass * kGravity);
  if (!(model.max_rpm > 0 && model.tau_up >= 1e-4 && model.tau_up <= 1 && model.tau_down >= 1e-4 && model.tau_down <= 1 &&
        model.thrust_per_rpm2 > 0 && moment >= 0.0001 && moment <= 0.5 && ratio > 0 && ratio <= 10))
    throw std::runtime_error("invalid RPM profile: check motor limits, rise/fall times and thrust/torque coefficients");
  rpm = model;
  thrust_to_weight = ratio;
  yaw_moment = moment;
  motor_tau = model.tau_up;  // controller's lead time if yaw is lost
}

Rotorcraft::Rotorcraft(const RotorSpec& spec) : spec_(spec) {
  const int n = spec_.rotors;
  if (n != 4 && n != 6) throw std::invalid_argument("rotors must be 4 or 6");
  if (spec_.rpm) spec_.setRpm(*spec_.rpm);
  t_max_ = spec_.thrust_to_weight * spec_.mass * kGravity / n;
  B_.resize(4, n);
  for (int i = 0; i < n; ++i) {
    const double angle = kPi / n + 2.0 * kPi * i / n;  // X layout: no rotor straight ahead
    const double spin = i % 2 == 0 ? 1.0 : -1.0;
    B_.col(i) << 1.0, spec_.cg.y() - spec_.arm * std::sin(angle), spec_.arm * std::cos(angle) - spec_.cg.x(), spec_.yaw_moment * spin;
  }
  efficiency_.assign(static_cast<std::size_t>(n), 1.0);
  assumed_ = efficiency_;
  thrust_.assign(static_cast<std::size_t>(n), 0.0);
  command_ = actual_ = model_ = model_avg_ = thrust_;
  updateAllocation();
}

void Rotorcraft::updateAllocation() {
  Eigen::Matrix<double, 4, Eigen::Dynamic> B = B_;
  int working = 0;
  for (int i = 0; i < spec_.rotors; ++i) {
    B.col(i) *= assumed_[static_cast<std::size_t>(i)];
    if (assumed_[static_cast<std::size_t>(i)] > 0.5) ++working;
  }
  // A quad that has lost a rotor cannot hold thrust, roll, pitch and yaw at once: drop yaw.
  yaw_lost_ = working < 4;
  const int rows = yaw_lost_ ? 3 : 4;
  const Eigen::MatrixXd Bt = B.topRows(rows);
  const Eigen::MatrixXd pinv = Bt.completeOrthogonalDecomposition().pseudoInverse();
  alloc_ = Eigen::MatrixXd::Zero(spec_.rotors, 4);
  alloc_.leftCols(rows) = pinv;
}

void Rotorcraft::failRotor(int i, double efficiency, bool reported) {
  if (i < 0 || i >= spec_.rotors) return;
  efficiency_[static_cast<std::size_t>(i)] = std::clamp(efficiency, 0.0, 1.0);
  if (reported) reportRotor(i, efficiency);
}

void Rotorcraft::reportRotor(int i, double efficiency) {
  if (i < 0 || i >= spec_.rotors) return;
  assumed_[static_cast<std::size_t>(i)] = std::clamp(efficiency, 0.0, 1.0);
  updateAllocation();
}

std::vector<double> Rotorcraft::allocate(double thrust, const Vec3& torque) const {
  std::vector<double> out(thrust_.size());
  allocateInto(thrust, torque, out);
  return out;
}

void Rotorcraft::allocateInto(double thrust, const Vec3& torque, std::vector<double>& out) const {
  const int n = spec_.rotors;
  using MotorVector = Eigen::Matrix<double, Eigen::Dynamic, 1, 0, 6, 1>;
  const MotorVector base = alloc_ * Eigen::Vector4d(thrust, torque.x(), torque.y(), 0.0);
  const MotorVector yaw = alloc_ * Eigen::Vector4d(0.0, 0.0, 0.0, torque.z());
  const MotorVector coll = alloc_ * Eigen::Vector4d(1.0, 0.0, 0.0, 0.0);
  // Shift the collective to bring roll/pitch inside the limits, if any shift can.
  double lo = -std::numeric_limits<double>::infinity(), hi = std::numeric_limits<double>::infinity();
  for (int i = 0; i < n; ++i) {
    if (coll(i) < 1e-9) continue;
    lo = std::max(lo, (0.0 - base(i)) / coll(i));
    hi = std::min(hi, (t_max_ - base(i)) / coll(i));
  }
  const double shift = lo <= hi ? std::clamp(0.0, lo, hi) : 0.5 * (lo + hi);
  MotorVector u = base + shift * coll;
  // Then as much of the yaw torque as fits.
  double k = 1.0;
  for (int i = 0; i < n; ++i) {
    if (yaw(i) > 1e-12) k = std::min(k, std::max(0.0, t_max_ - u(i)) / yaw(i));
    if (yaw(i) < -1e-12) k = std::min(k, std::max(0.0, u(i)) / -yaw(i));
  }
  u += std::max(0.0, k) * yaw;
  for (int i = 0; i < n; ++i) out[static_cast<std::size_t>(i)] = std::clamp(u(i), 0.0, t_max_);
}

void Rotorcraft::wrench(const std::vector<double>& thrust, double& total, Vec3& torque) const {
  Eigen::Vector4d w = Eigen::Vector4d::Zero();
  for (int i = 0; i < spec_.rotors; ++i) w += B_.col(i) * thrust[static_cast<std::size_t>(i)];
  total = w(0);
  torque = Vec3(w(1), w(2), w(3));
}

void Rotorcraft::settle(double yaw) {
  R_ = attitudeFor(Vec3(0.0, 0.0, -1.0), yaw);
  w_.setZero();
}

void Rotorcraft::step(const Vec3& thrust_cmd, double yaw, double mass_factor, double thrust_gain, double dt) {
  const double h = dt / kSubsteps;
  const double mass = spec_.mass * mass_factor;
  const Vec3 J = spec_.inertia * mass_factor;  // a payload slung under the centre adds inertia roughly in proportion
  const double motor = spec_.motor_tau > 0.0 ? std::min(1.0, h / spec_.motor_tau) : 1.0;
  thrust_avg_.setZero();
  std::fill(model_avg_.begin(), model_avg_.end(), 0.0);
  for (int s = 0; s < kSubsteps; ++s) {
    const Vec3 up = thrust_cmd.norm() > 1e-3 ? thrust_cmd : Vec3(-R_.col(2));
    const Mat3 Rd = attitudeFor(up, yaw);
    // Tilt and heading are controlled apart (as PX4 does): the thrust axis is turned onto the
    // wanted one by the shortest rotation, and the heading error, whatever its size, only
    // ever asks for yaw. Without a heading (yaw lost), the yaw rate is left alone.
    const Vec3 axis = R_.col(2).cross(Rd.col(2));
    const double angle = std::atan2(axis.norm(), R_.col(2).dot(Rd.col(2)));
    const Vec3 e = axis.norm() > 1e-9 ? Vec3(R_.transpose() * (axis.normalized() * angle)) : Vec3::Zero();
    Vec3 w_des(kAttGain * e.x(), kAttGain * e.y(), w_.z());
    if (!yaw_lost_) w_des.z() = kAttGainYaw * wrapPi(yaw - yawOf(R_));
    const double xy = w_des.head<2>().norm();
    if (xy > kMaxRate) w_des.head<2>() *= kMaxRate / xy;
    if (!yaw_lost_) w_des.z() = std::clamp(w_des.z(), -kMaxYawRate, kMaxYawRate);
    const Vec3 Jw = J.cwiseProduct(w_);
    const Vec3 rate_err = w_des - w_;
    Vec3 tau_cmd = J.cwiseProduct(Vec3(kRateGain * rate_err.x(), kRateGain * rate_err.y(), kRateGainYaw * rate_err.z())) + w_.cross(Jw);
    if (yaw_lost_) {
      // Spinning: the torque arrives a motor lag late, when the body has turned on by w_z tau.
      // Point it where the body will be, or roll and pitch couple into each other.
      const double lead = -w_.z() * spec_.motor_tau;
      const double cl = std::cos(lead), sl = std::sin(lead);
      tau_cmd.head<2>() = Eigen::Vector2d(cl * tau_cmd.x() - sl * tau_cmd.y(), sl * tau_cmd.x() + cl * tau_cmd.y()).cast<Scalar>();
    }
    const double collective = mass * std::max(0.0, thrust_cmd.dot(-R_.col(2)));
    allocateInto(collective, tau_cmd, command_);
    integrate(command_, mass, J, motor, thrust_gain, h);
  }
}

void Rotorcraft::stepRotors(const std::vector<double>& throttle, double mass_factor, double thrust_gain, double dt) {
  direct(throttle, false, mass_factor, thrust_gain, dt);
}

void Rotorcraft::stepRpm(const std::vector<double>& rpm, double mass_factor, double thrust_gain, double dt) {
  if (!spec_.rpm) throw std::logic_error("stepRpm requires an RPM profile");
  direct(rpm, true, mass_factor, thrust_gain, dt);
}

double Rotorcraft::rotorRpm(std::size_t rotor) const {
  if (!spec_.rpm) throw std::logic_error("rotorRpm requires an RPM profile");
  if (rotor >= thrust_.size()) throw std::out_of_range("rotor index");
  return rpm_[rotor];
}

void Rotorcraft::direct(const std::vector<double>& throttle, bool rpm, double mass_factor, double thrust_gain, double dt) {
  const double h = dt / kSubsteps;
  const double motor = spec_.motor_tau > 0.0 ? std::min(1.0, h / spec_.motor_tau) : 1.0;
  for (std::size_t i = 0; i < command_.size(); ++i) {
    const double input = i < throttle.size() && std::isfinite(throttle[i]) ? throttle[i] : 0.0;
    command_[i] = rpm ? spec_.rpm->thrust_per_rpm2 * sq(std::clamp(input, 0.0, spec_.rpm->max_rpm))
                      : t_max_ * std::clamp(input, 0.0, 1.0);
  }
  thrust_avg_.setZero();
  std::fill(model_avg_.begin(), model_avg_.end(), 0.0);
  for (int s = 0; s < kSubsteps; ++s) integrate(command_, spec_.mass * mass_factor, spec_.inertia * mass_factor, motor, thrust_gain, h);
}

void Rotorcraft::integrate(const std::vector<double>& cmd, double mass, const Vec3& J, double motor, double thrust_gain, double h) {
  if (spec_.rpm) {
    const auto& rpm = *spec_.rpm;
    const double rise = -std::expm1(-h / rpm.tau_up), fall = -std::expm1(-h / rpm.tau_down);
    const auto follow = [&](double& speed, double target) {
      speed += (target - speed) * (target > speed ? rise : fall);
      return rpm.thrust_per_rpm2 * sq(speed);
    };
    for (std::size_t i = 0; i < thrust_.size(); ++i) {
      const double target = std::sqrt(cmd[i] / rpm.thrust_per_rpm2);
      thrust_[i] = follow(rpm_[i], target * std::sqrt(efficiency_[i]));
      model_[i] = follow(model_rpm_[i], target);
    }
  } else {
    for (std::size_t i = 0; i < thrust_.size(); ++i) {
      thrust_[i] += (efficiency_[i] * cmd[i] - thrust_[i]) * motor;
      model_[i] += (cmd[i] - model_[i]) * motor;
    }
  }
  for (std::size_t i = 0; i < thrust_.size(); ++i) {
    actual_[i] = thrust_[i] * thrust_gain;
    model_avg_[i] += model_[i] / kSubsteps;
  }
  double total = 0.0;
  Vec3 tau;
  wrench(actual_, total, tau);
  tau.z() -= kYawDrag * w_.z() * std::abs(w_.z());
  w_ += (tau - w_.cross(J.cwiseProduct(w_))).cwiseQuotient(J) * h;
  R_ = Quat(R_ * expRot(w_ * h)).normalized().toRotationMatrix();
  thrust_avg_ += -R_.col(2) * (total / mass) / kSubsteps;
}

double groundEffectGain(double height, double rotor_radius) {
  const double z = std::max(height, 0.5 * rotor_radius);
  const double r = rotor_radius / (4.0 * z);
  return 1.0 / (1.0 - r * r);
}

double rotorWake(double above, double lateral, const RotorSpec& spec, double mass_factor) {
  if (above <= 0.0) return 0.0;
  const double disc = spec.rotors * kPi * spec.rotor_radius * spec.rotor_radius;
  const double v_induced = std::sqrt(spec.mass * mass_factor * kGravity / (2.0 * kAirDensity * disc));
  // The wake contracts to 1/sqrt(2) of the equivalent disc, then spreads at about 6 degrees;
  // its centreline speed falls as the wake widens (momentum flux is conserved).
  const double r0 = std::sqrt(static_cast<double>(spec.rotors)) * spec.rotor_radius / std::sqrt(2.0);
  const double width = r0 + 0.1 * above;
  const double centre = 2.0 * v_induced * r0 / width;
  return centre * std::exp(-0.5 * (lateral / width) * (lateral / width));
}

}  // namespace kestrel
