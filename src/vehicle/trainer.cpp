#include "kestrel/trainer.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace kestrel {
namespace {
constexpr double kSpan = 2.5, kChord = 0.36, kArea = kSpan * kChord;
constexpr double kStall = 0.28, kGearHeight = 0.28;

double surface(const TrainerSpec& spec, double north) {
  return -spec.grade * north + spec.roughness * std::sin(north * 1.5);
}

Vec3 runwayNormal(const TrainerSpec& spec, double north) {
  return Vec3(-spec.grade + 1.5 * spec.roughness * std::cos(1.5 * north), 0, -1).normalized();
}

template <typename T>
bool finiteArray(const T& values) {
  return std::all_of(values.begin(), values.end(), [](double x) { return std::isfinite(x); });
}
}  // namespace

Trainer::Trainer(const TrainerSpec& spec) : spec_(spec), mass_(8.0 + spec.payload),
    inertia_(Vec3(1.1, 1.45, 2.1) * (mass_ / 8.0)) {
  if (!(mass_ >= 8 && mass_ <= 16 && spec.friction > 0 && spec.friction <= 1.5 &&
        std::abs(spec.grade) <= 0.2 && spec.roughness >= 0 && spec.roughness <= 0.04 &&
        spec.lift_slope >= 2 && spec.lift_slope <= 8 && spec.drag_zero > 0 && spec.drag_zero < 0.4 &&
        spec.hard_landing > 0 && spec.wind.allFinite())) throw std::invalid_argument("invalid trainer parameters");
  reset({0, 0, -kGearHeight});
}

void Trainer::reset(const PlaneState& x) {
  if (!finiteArray(x)) throw std::invalid_argument("trainer state must be finite");
  pos_ = Vec3(x[0], x[1], x[2]);
  start_n_ = x[0];
  vel_ = Vec3(x[3], x[4], x[5]);
  rates_ = Vec3(x[9], x[10], x[11]);
  rotation_ = expRot(Vec3(0, 0, x[8])) * expRot(Vec3(0, x[7], 0)) * expRot(Vec3(x[6], 0, 0));
  landing_ = {};
  landing_.airborne = surface(spec_, pos_.x()) - pos_.z() > kGearHeight + 0.02;
}

PlaneState Trainer::state() const {
  return {pos_.x(), pos_.y(), pos_.z(), vel_.x(), vel_.y(), vel_.z(),
          std::atan2(rotation_(2, 1), rotation_(2, 2)), std::asin(std::clamp(-rotation_(2, 0), -1.0, 1.0)),
          yawOf(rotation_), rates_.x(), rates_.y(), rates_.z()};
}

PlaneLoads Trainer::loads(const PlaneInput& u) const {
  if (!finiteArray(u)) throw std::invalid_argument("plane controls must be finite");
  for (std::size_t i = 0; i < u.size(); ++i) {
    if (u[i] > 1 || u[i] < ((i >= 1 && i <= 3) ? -1 : 0)) throw std::invalid_argument("control out of range");
  }
  if (!spec_.lift_rotors && u[6] != 0) throw std::invalid_argument("conventional trainer has no lift rotors");
  PlaneLoads l;
  const Vec3 air = rotation_.transpose() * (vel_ - spec_.wind);
  const double speed = air.norm(), denom = std::max(speed, 1.0);
  l.airspeed = speed;
  const double rho = atmosphere(spec_.weather, -pos_.z()).density;
  const double qs = 0.5 * rho * speed * speed * kArea;
  l.alpha = speed > 0.1 ? std::atan2(air.z(), air.x()) : 0.0;
  l.beta = speed > 0.1 ? std::asin(std::clamp(air.y() / speed, -1.0, 1.0)) : 0.0;
  const double a = l.alpha, b = l.beta;
  const double p = rates_.x() * kSpan / (2 * denom), q = rates_.y() * kChord / (2 * denom);
  const double r = rates_.z() * kSpan / (2 * denom);
  const double sep = std::clamp((std::abs(a) - kStall) / 0.22, 0.0, 1.0);
  l.stalled = std::abs(a) > kStall;
  // Blend attached flow into a flat-plate approximation after separation.
  const double cl = (1 - sep) * (0.28 + spec_.lift_slope * a + 0.42 * u[4] + 2.8 * q) + sep * std::sin(2 * a);
  const double cd = spec_.drag_zero + 0.057 * cl * cl + 0.06 * u[4] + 1.45 * sep * std::sin(a) * std::sin(a);
  l.lift = qs * cl;
  l.assist = 125.0 * u[6] * rho / 1.225;
  Vec3 force(48 * u[0] * rho / 1.225, qs * (-0.7 * b - 0.18 * u[3]), -l.assist);
  force += l.lift * Vec3(std::sin(a), 0, -std::cos(a)) - qs * cd * air / denom;
  Vec3 moment = qs * Vec3(kSpan * (-0.08 * b - 0.43 * p + 0.09 * r + 0.16 * u[1]),
                          kChord * (0.035 - 1.1 * std::sin(a) - 9 * q + 0.83 * u[2] - 0.08 * u[4]),
                          kSpan * (0.14 * b - 0.22 * r + 0.095 * u[3] + 0.012 * u[1]));
  if (spec_.lift_rotors) {
    moment += u[6] * (Vec3(6 * u[1], 8 * u[2], 2 * u[3]) - 3 * rates_);
  }

  // Independent struts. Limit the combined rolling, braking and lateral tyre
  // force by the local normal force. Smooth around zero to avoid reversing at rest.
  const std::array<Vec3, 3> gear{Vec3(0.63, 0, kGearHeight), Vec3(-0.21, 0.43, kGearHeight),
                                 Vec3(-0.21, -0.43, kGearHeight)};
  for (const auto& arm : gear) {
    const Vec3 point = pos_ + rotation_ * arm;
    const double compression = point.z() - surface(spec_, point.x());
    if (compression <= 0) continue;
    const Vec3 normal = runwayNormal(spec_, point.x());
    const Vec3 velocity = vel_ + rotation_ * rates_.cross(arm);
    const double load = std::max(0.0, 5300 * compression - 105 * velocity.dot(normal));
    l.normal += load;
    const Vec3 along = Vec3(rotation_.col(0) - normal.dot(rotation_.col(0)) * normal).stableNormalized();
    const Vec3 across = along.cross(normal);
    Vec3 tyre = -(0.022 + u[5]) * std::tanh(velocity.dot(along) / 0.25) * along
                - 0.8 * std::tanh(velocity.dot(across) / 0.4) * across;
    if (tyre.norm() > spec_.friction) tyre *= spec_.friction / tyre.norm();
    const Vec3 contact = rotation_.transpose() * (load * (normal + tyre));
    force += contact;
    moment += arm.cross(contact);
  }
  l.acceleration = gravityNed() + rotation_ * force / mass_;
  l.angular = (moment - rates_.cross(inertia_.cwiseProduct(rates_))).cwiseQuotient(inertia_);
  return l;
}

PlaneState Trainer::derivative(const PlaneInput& input) const {
  const auto l = loads(input);
  const auto x = state();
  const double c = std::cos(x[6]), s = std::sin(x[6]), cp = std::cos(x[7]);
  if (std::abs(cp) < 1e-5) throw std::domain_error("Euler derivatives singular near vertical pitch");
  const double dyaw = (s * x[10] + c * x[11]) / cp;
  return {x[3], x[4], x[5], l.acceleration.x(), l.acceleration.y(), l.acceleration.z(),
          x[9] + dyaw * std::sin(x[7]), c * x[10] - s * x[11], dyaw,
          l.angular.x(), l.angular.y(), l.angular.z()};
}

void Trainer::advance(const PlaneInput& u, double seconds) {
  if (!(seconds > 0 && seconds <= 10)) throw std::invalid_argument("step must be in (0, 10] s");
  const int n = static_cast<int>(std::ceil(seconds / 0.002));
  const double h = seconds / n;
  for (int i = 0; i < n; ++i) {
    const auto l = loads(u);
    if (l.normal > 0) {
      if (landing_.airborne) {
        if (landing_.touchdowns++ == 0) landing_.touchdown_n = pos_.x();
        const double sink = -vel_.dot(runwayNormal(spec_, pos_.x()));
        landing_.sink = std::max(landing_.sink, sink);
        landing_.hard = landing_.sink > spec_.hard_landing;
        landing_.airborne = false;
      }
      landing_.peak_load = std::max(landing_.peak_load, l.normal / (mass_ * kGravity));
      landing_.lateral = std::max(landing_.lateral, std::abs(pos_.y()));
      if (landing_.touchdowns > 0 && landing_.rollout < 0 && vel_.norm() < 0.1)
        landing_.rollout = std::abs(pos_.x() - landing_.touchdown_n);
    } else if (!landing_.airborne && surface(spec_, pos_.x()) - pos_.z() > kGearHeight + 0.02) {
      landing_.airborne = true;
      if (landing_.touchdowns == 0) landing_.takeoff_distance = std::abs(pos_.x() - start_n_);
    }
    pos_ += h * (vel_ + 0.5 * h * l.acceleration);
    vel_ += h * l.acceleration;
    rotation_ *= expRot(h * (rates_ + 0.5 * h * l.angular));
    rates_ += h * l.angular;
    if (!vel_.allFinite() || !rates_.allFinite() || rates_.norm() > 100 || vel_.norm() > 200)
      throw std::runtime_error("trainer exceeded model limits");
  }
}
}  // namespace kestrel
