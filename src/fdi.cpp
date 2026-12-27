#include "kestrel/fdi.hpp"

#include <algorithm>
#include <cmath>

namespace kestrel {

MotorFdi::MotorFdi(const RotorSpec& spec, double mass_factor, double dt)
    : spec_(spec), mass_(spec.mass * mass_factor), dt_(dt), J_(spec.inertia * mass_factor),
      window_(std::max(2, static_cast<int>(std::lround(kWindow / dt)))),
      persist_(std::max(1, static_cast<int>(std::lround(kPersist / dt)))) {
  const Rotorcraft geometry(spec);  // the mixer matrix, one rotor at a time
  t_max_ = geometry.maxRotorThrust();
  momentum_ = geometry.momentumPerRootNewton();
  B_.resize(4, spec.rotors);
  for (int i = 0; i < spec.rotors; ++i) {
    std::vector<double> unit(static_cast<std::size_t>(spec.rotors), 0.0);
    unit[static_cast<std::size_t>(i)] = 1.0;
    double t = 0.0;
    Vec3 tau;
    geometry.wrench(unit, t, tau);
    B_.col(i) << t, tau.x(), tau.y(), tau.z();
  }
}

bool MotorFdi::update(const Vec3& gyro, const Vec3& accel, const std::vector<double>& model_thrust, bool armed) {
  suspect_ = -1;
  suspect_loss_ = 0.0;
  if (isolated_ >= 0) return false;
  if (!armed) {
    history_.clear();
    settled_ = false;
    streak_ = 0;
    return false;
  }
  const int n = spec_.rotors;
  Eigen::Vector4d w = Eigen::Vector4d::Zero();
  for (int i = 0; i < n; ++i) w += B_.col(i) * model_thrust[static_cast<std::size_t>(i)];
  const double total = w(0);
  const Vec3 tau(w(1), w(2), w(3));
  const Vec3 alpha = (tau - gyro.cross(J_.cwiseProduct(gyro))).cwiseQuotient(J_);
  history_.push_back({gyro, alpha, total + mass_ * accel.z(), model_thrust});  // body z points down: thrust = -m f_z
  if (static_cast<int>(history_.size()) > window_ + 1) history_.pop_front();
  if (static_cast<int>(history_.size()) <= window_) return false;

  // Rate change the model predicts between the oldest and newest gyro samples (each the mean
  // rate over its interval, so the ends count half), against the change measured.
  Vec3 predicted = 0.5 * (history_.front().alpha + history_.back().alpha);
  double thrust = 0.0;
  std::vector<double> model(static_cast<std::size_t>(n), 0.0);
  for (std::size_t j = 0; j < history_.size(); ++j) {
    if (j > 0 && j + 1 < history_.size()) predicted += history_[j].alpha;
    if (j > 0) {
      thrust += history_[j].thrust / window_;
      for (int i = 0; i < n; ++i) model[static_cast<std::size_t>(i)] += history_[j].model[static_cast<std::size_t>(i)] / window_;
    }
  }
  const double span = window_ * dt_;
  Vec3 torque = J_.cwiseProduct(predicted * dt_ - (history_.back().gyro - history_.front().gyro)) / span;
  // As a rotor speeds up, the airframe turns the other way: N m from each over the window.
  std::vector<double> kick(static_cast<std::size_t>(n), 0.0);
  for (std::size_t i = 0; i < kick.size(); ++i) {
    kick[i] = std::copysign(momentum_, B_(3, static_cast<Eigen::Index>(i))) * (std::sqrt(history_.back().model[i]) - std::sqrt(history_.front().model[i])) / span;
    torque.z() += kick[i];
  }
  // Residual (modelled minus measured) in newtons of rotor thrust: torques over their lever arms.
  // Vertical air and payload drag disturb the thrust channel, so it counts for half.
  // Yaw counts for less with rotor momentum: a rotor that stops gives the airframe its spin on top of the torque it no
  // longer makes, several times as much. It must show, though: gusts that load one side of the airframe hardly turn it.
  constexpr double kThrustWeight = 0.5;
  const double yaw_weight = momentum_ > 0.0 ? 0.15 : 1.0;
  const Eigen::Vector4d scale(kThrustWeight, 1.0 / spec_.arm, 1.0 / spec_.arm, yaw_weight / spec_.yaw_moment);
  const Eigen::Vector4d raw = scale.cwiseProduct(Eigen::Vector4d(thrust, torque.x(), torque.y(), torque.z()));
  // What the air does to the airframe changes slowly, and a rotor stops at once: judge the change.
  if (!settled_) air_ = raw;
  settled_ = true;
  const Eigen::Vector4d r = raw - air_;
  int best = -1;
  double best_loss = 0.0, best_err = 1.0 - kMinFit;
  for (int i = 0; i < n; ++i) {
    const Eigen::Vector4d c = scale.cwiseProduct(B_.col(i));
    Eigen::Vector4d without = r;  // a rotor that has stopped does not speed up as its commands say
    without(3) -= scale(3) * kick[static_cast<std::size_t>(i)];
    const double loss = c.dot(without) / c.squaredNorm();
    if (momentum_ > 0.0 && without(3) / c(3) < 0.5 * loss) continue;
    const double err = (without - loss * c).squaredNorm() / std::max(1e-12, without.squaredNorm());  // share it leaves unexplained
    if (loss > 0.0 && err < best_err) {
      best = i;
      best_loss = loss;
      best_err = err;
    }
  }
  const double modelled = best >= 0 ? model[static_cast<std::size_t>(best)] : 0.0;
  const bool fault = best >= 0 && best_loss > kMinLoss * modelled && best_loss > (momentum_ > 0.0 ? 0.2 : 0.1) * t_max_;
  if (!fault) {
    air_ += (raw - air_) * std::min(1.0, dt_ / kAirTime);
    streak_ = 0;
    return false;
  }
  suspect_ = best;
  suspect_loss_ = best_loss;
  if (streak_ > 0 && best != last_) streak_ = 0;
  last_ = best;
  if (++streak_ < persist_) return false;
  isolated_ = best;
  return true;
}

}  // namespace kestrel
