#include "kestrel/rotor.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace kestrel {
namespace {

constexpr int kSubsteps = 4;
// Inner-loop gains: attitude error to rate setpoint (1/s), rate error to angular acceleration (1/s).
constexpr double kAttGain = 6.0, kAttGainYaw = 2.5;
constexpr double kRateGain = 18.0, kRateGainYaw = 8.0;
constexpr double kTrimGain = 24.0;  // rate error to torque that builds up (1/s^2), against the air's steady moments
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

Rotorcraft::Rotorcraft(const RotorSpec& spec) : spec_(spec) {
  const int n = spec_.rotors;
  t_max_ = spec_.thrust_to_weight * spec_.mass * kGravity / n;
  B_.resize(4, n);
  for (int i = 0; i < n; ++i) {
    const double angle = kPi / n + 2.0 * kPi * i / n;  // X layout: no rotor straight ahead
    const double spin = i % 2 == 0 ? 1.0 : -1.0;
    arms_.emplace_back(spec_.arm * std::cos(angle) - spec_.cg.x(), spec_.arm * std::sin(angle) - spec_.cg.y(), -spec_.rotor_height);
    B_.col(i) << 1.0, spec_.cg.y() - spec_.arm * std::sin(angle), spec_.arm * std::cos(angle) - spec_.cg.x(), spec_.yaw_moment * spin;
  }
  efficiency_.assign(static_cast<std::size_t>(n), 1.0);
  assumed_ = efficiency_;
  thrust_.assign(static_cast<std::size_t>(n), 0.0);
  model_ = model_avg_ = mixed_ = thrust_;
  const double r = spec_.rotor_radius;
  tip_per_root_newton_ = 1.0 / std::sqrt(spec_.propeller.ct * kSeaLevelDensity * kPi * r * r);
  rotor_inertia_ = 6e-5 * std::pow(r / 0.12, 5);  // a 24 cm propeller and its motor bell, scaled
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
  coll_ = alloc_ * Eigen::Vector4d(1.0, 0.0, 0.0, 0.0);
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

const std::vector<double>& Rotorcraft::allocate(double thrust, const Vec3& torque) {
  const int n = spec_.rotors;
  const double t_max = t_max_ * supply_;
  base_.noalias() = alloc_ * Eigen::Vector4d(thrust, torque.x(), torque.y(), 0.0);
  yaw_.noalias() = alloc_ * Eigen::Vector4d(0.0, 0.0, 0.0, torque.z());
  // Shift the collective to bring roll/pitch inside the limits, if any shift can.
  double lo = -std::numeric_limits<double>::infinity(), hi = std::numeric_limits<double>::infinity();
  for (int i = 0; i < n; ++i) {
    if (coll_(i) < 1e-9) continue;
    lo = std::max(lo, (0.0 - base_(i)) / coll_(i));
    hi = std::min(hi, (t_max - base_(i)) / coll_(i));
  }
  const double shift = lo <= hi ? std::clamp(0.0, lo, hi) : 0.5 * (lo + hi);
  Eigen::VectorXd& u = base_;
  u += shift * coll_;
  // Then as much of the yaw torque as fits.
  double k = 1.0;
  for (int i = 0; i < n; ++i) {
    if (yaw_(i) > 1e-12) k = std::min(k, std::max(0.0, t_max - u(i)) / yaw_(i));
    if (yaw_(i) < -1e-12) k = std::min(k, std::max(0.0, u(i)) / -yaw_(i));
  }
  u += std::max(0.0, k) * yaw_;
  for (int i = 0; i < n; ++i) mixed_[static_cast<std::size_t>(i)] = std::clamp(u(i), 0.0, t_max);
  return mixed_;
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
  trim_.setZero();
}

void Rotorcraft::step(const Vec3& thrust_cmd, double yaw, double mass_factor, double thrust_gain, double dt) {
  const double h = dt / kSubsteps;
  const double mass = spec_.mass * mass_factor;
  const Vec3 J = spec_.inertia * mass_factor;  // a payload slung under the centre adds inertia roughly in proportion
  const double motor = spec_.motor_tau > 0.0 ? std::min(1.0, h / spec_.motor_tau) : 1.0;
  thrust_avg_.setZero();
  std::fill(model_avg_.begin(), model_avg_.end(), 0.0);
  const bool asked = thrust_cmd.norm() > 1e-3;
  Mat3 Rd = attitudeFor(asked ? thrust_cmd : Vec3(-R_.col(2)), yaw);
  for (int s = 0; s < kSubsteps; ++s) {
    if (!asked && s > 0) Rd = attitudeFor(-R_.col(2), yaw);  // no thrust, no wish: as it leans now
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
    if (spec_.aero && !yaw_lost_) {  // spinning, a steady moment is not steady in the body frame
      const Vec3 most = Vec3(spec_.arm, spec_.arm, spec_.yaw_moment) * (0.25 * t_max_);
      trim_ = (trim_ + J.cwiseProduct(rate_err) * (kTrimGain * h)).cwiseMax(-most).cwiseMin(most);
      tau_cmd += trim_;
    }
    if (yaw_lost_) {
      // Spinning: the torque arrives a motor lag late, when the body has turned on by w_z tau.
      // Point it where the body will be, or roll and pitch couple into each other.
      const double lead = -w_.z() * spec_.motor_tau;
      const double cl = std::cos(lead), sl = std::sin(lead);
      tau_cmd.head<2>() = Eigen::Vector2d(cl * tau_cmd.x() - sl * tau_cmd.y(), sl * tau_cmd.x() + cl * tau_cmd.y()).cast<Scalar>();
    }
    const double collective = mass * std::max(0.0, thrust_cmd.dot(-R_.col(2)));
    integrate(allocate(collective, tau_cmd), mass, J, motor, thrust_gain, h);
  }
}

void Rotorcraft::stepRotors(const std::vector<double>& throttle, double mass_factor, double thrust_gain, double dt) {
  const double h = dt / kSubsteps;
  const double motor = spec_.motor_tau > 0.0 ? std::min(1.0, h / spec_.motor_tau) : 1.0;
  std::vector<double> cmd(thrust_.size(), 0.0);
  for (std::size_t i = 0; i < cmd.size() && i < throttle.size(); ++i) {
    cmd[i] = t_max_ * supply_ * (std::isfinite(throttle[i]) ? std::clamp(throttle[i], 0.0, 1.0) : 0.0);
  }
  thrust_avg_.setZero();
  std::fill(model_avg_.begin(), model_avg_.end(), 0.0);
  for (int s = 0; s < kSubsteps; ++s) integrate(cmd, spec_.mass * mass_factor, spec_.inertia * mass_factor, motor, thrust_gain, h);
}

void Rotorcraft::stepMeasured(const std::vector<double>& from, const std::vector<double>& to, double dt) {
  std::vector<double> cmd(thrust_.size(), 0.0);
  thrust_avg_.setZero();
  std::fill(model_avg_.begin(), model_avg_.end(), 0.0);
  for (int s = 1; s <= kSubsteps; ++s) {  // ending on `to`, so that the yaw kick of the whole change is felt
    for (std::size_t i = 0; i < cmd.size() && i < from.size() && i < to.size(); ++i)
      cmd[i] = stillThrust(from[i] + (to[i] - from[i]) * s / kSubsteps);
    integrate(cmd, spec_.mass, spec_.inertia, 1.0, 1.0, dt / kSubsteps);
  }
}

void Rotorcraft::start(const Mat3& attitude, const Vec3& rates, const std::vector<double>& rotors, bool measured) {
  R_ = attitude;
  w_ = rates;
  trim_.setZero();
  spin_ = 0.0;
  for (std::size_t i = 0; i < thrust_.size() && i < rotors.size(); ++i) {
    thrust_[i] = measured ? stillThrust(rotors[i]) : t_max_ * std::clamp(rotors[i], 0.0, 1.0);
    spin_ -= (i % 2 == 0 ? 1.0 : -1.0) * momentumPerRootNewton() * std::sqrt(thrust_[i]);
  }
  model_ = thrust_;
}

void Rotorcraft::integrate(const std::vector<double>& cmd, double mass, const Vec3& J, double motor, double thrust_gain, double h) {
  const auto follow = [&](double& thrust, double wanted) {
    if (spec_.rotorpy) {
      thrust = sq(std::sqrt(thrust) + (std::sqrt(wanted) - std::sqrt(thrust)) * motor);  // rotor speed lags, not thrust
    } else {
      thrust += (wanted - thrust) * motor;
    }
  };
  for (std::size_t i = 0; i < thrust_.size(); ++i) {
    follow(thrust_[i], efficiency_[i] * cmd[i]);
    follow(model_[i], cmd[i]);
    model_avg_[i] += model_[i] / kSubsteps;
  }
  Vec3 force = Vec3::Zero(), tau;
  if (spec_.aero) {
    aerodynamics(thrust_gain, h, force, tau);
  } else {
    std::vector<double> actual = thrust_;
    for (double& thrust : actual) thrust *= thrust_gain;
    double total = 0.0;
    wrench(actual, total, tau);
    force.z() = -total;
  }
  tau.z() -= kYawDrag * w_.z() * std::abs(w_.z());
  tau += moment_;
  w_ += (tau - w_.cross(J.cwiseProduct(w_))).cwiseQuotient(J) * h;
  R_ = Quat(R_ * expRot(w_ * h)).normalized().toRotationMatrix();
  if (spec_.aero) {
    thrust_avg_ += R_ * force / (mass * kSubsteps);
  } else {
    thrust_avg_ += R_.col(2) * (force.z() / mass) / kSubsteps;
  }
}

double Rotorcraft::rotorSpeed() const {
  if (!spec_.aero) return 1.0;
  double sum = 0.0;
  for (const double t : model_avg_) sum += std::sqrt(t / (spec_.mass * kGravity / spec_.rotors));
  return sum / spec_.rotors;
}

void Rotorcraft::aerodynamics(double thrust_gain, double h, Vec3& force, Vec3& torque) {
  const int n = spec_.rotors;
  const Vec3 u = R_.transpose() * air_;
  const double hover = spec_.mass * kGravity / n;
  const double rotor_drag = spec_.drag_k * spec_.mass / n * density_ratio_;  // N per m/s, one rotor at hover speed
  force = -0.5 * kSeaLevelDensity * density_ratio_ * u.norm() * spec_.body_cda.cwiseProduct(u);
  torque.setZero();
  double spin = 0.0, power = 0.0;
  for (int i = 0; i < n; ++i) {
    const double still = thrust_[static_cast<std::size_t>(i)];  // N in still air: the square of rotor speed
    const double side = i % 2 == 0 ? 1.0 : -1.0;
    const Vec3& arm = arms_[static_cast<std::size_t>(i)];
    const Vec3 v = u + w_.cross(arm);
    const double tip = tip_per_root_newton_ * std::sqrt(still);
    const bool blades = still > 0.02 * hover && !spec_.rotorpy;
    const double ratio = blades ? spec_.propeller.thrustRatio(-v.z() / tip, v.head<2>().norm() / tip) : 1.0;
    if (spec_.merit > 0.0)
      power += std::pow(still / hover, 1.5) * density_ratio_ / n * (blades ? spec_.propeller.powerRatio(-v.z() / tip, v.head<2>().norm() / tip, spec_.merit) : 1.0);
    const double turn = std::sqrt(still / hover), slide = rotor_drag * turn;
    Vec3 f(-slide * v.x(), -slide * v.y(), -still * thrust_gain * ratio);
    if (spec_.rotorpy) f.z() -= density_ratio_ * spec_.mass / n * (spec_.climb_k * turn * v.z() + spec_.glide_k * v.head<2>().squaredNorm());
    force += f;
    torque += arm.cross(f);
    torque.z() += side * spec_.yaw_moment * still * density_ratio_;
    spin -= side * momentumPerRootNewton() * std::sqrt(still);
  }
  // The rotors' own angular momentum: precession when the airframe turns, and a yaw kick as they speed up.
  torque -= w_.cross(Vec3(0.0, 0.0, spin)) + Vec3(0.0, 0.0, (spin - spin_) / h);
  spin_ = spin;
  power_ = power;
}

LevelFlight levelFlight(const RotorSpec& spec, double speed) {
  const double r = spec.rotor_radius, weight = spec.mass * kGravity;
  const double press = 0.5 * Rotorcraft::kSeaLevelDensity * speed * speed;  // Pa
  const double hover = weight / spec.rotors;                                 // N per rotor
  const double tip_hover = std::sqrt(hover / (spec.propeller.ct * Rotorcraft::kSeaLevelDensity * kPi * r * r));
  LevelFlight out;
  double turn = 1.0;  // rotor speed over a hover's
  for (int i = 0; i < 50; ++i) {
    // Along the leaning airframe: gravity against the rotors' and the airframe's drag. Across it: thrust.
    out.tilt = std::atan((spec.drag_k * turn * speed + press * spec.body_cda.x() / spec.mass) / kGravity);
    const double tip = tip_hover * turn, axial = speed * std::sin(out.tilt) / tip, edgewise = speed * std::cos(out.tilt) / tip;
    const double needed = std::cos(out.tilt) + press * spec.body_cda.z() * std::sin(out.tilt) / weight;
    const double ratio = spec.rotorpy ? 1.0 : std::max(0.05, spec.propeller.thrustRatio(axial, edgewise));
    if (spec.merit > 0.0) out.power = turn * turn * turn * (spec.rotorpy ? 1.0 : spec.propeller.powerRatio(axial, edgewise, spec.merit));
    turn += 0.5 * (std::sqrt(needed / ratio) - turn);
  }
  return out;
}

double groundEffectGain(double height, double rotor_radius) {
  const double z = std::max(height, 0.5 * rotor_radius);
  const double r = rotor_radius / (4.0 * z);
  return 1.0 / (1.0 - r * r);
}

double rotorWake(double above, double lateral, const RotorSpec& spec, double mass_factor) {
  if (above <= 0.0) return 0.0;
  const double r0 = std::sqrt(static_cast<double>(spec.rotors)) * spec.rotor_radius / std::sqrt(2.0);
  const double width = r0 + 0.1 * above;
  if (lateral > 39.0 * width) return 0.0;  // as the exp() below: a double has nothing smaller
  const double disc = spec.rotors * kPi * spec.rotor_radius * spec.rotor_radius;
  const double v_induced = std::sqrt(spec.mass * mass_factor * kGravity / (2.0 * Rotorcraft::kSeaLevelDensity * disc));
  // The wake contracts to 1/sqrt(2) of the equivalent disc, then spreads at about 6 degrees;
  // its centreline speed falls as the wake widens (momentum flux is conserved).
  const double centre = 2.0 * v_induced * r0 / width;
  return centre * std::exp(-0.5 * (lateral / width) * (lateral / width));
}

}  // namespace kestrel
