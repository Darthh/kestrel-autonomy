#include "kestrel/aero.hpp"

#include <algorithm>
#include <cmath>

namespace kestrel {
namespace {

constexpr double kFeet = 0.3048;          // m per ft
constexpr double kRoughness = 0.15 * kFeet;  // m, open ground (MIL-F-8785C category C)
constexpr double kAirDensity = 1.225;     // kg/m^3

double heightFeet(double height) { return std::clamp(height / kFeet, 10.0, 1000.0); }

}  // namespace

double windShearFactor(double height) {
  const double h = std::max(height, 3.0 * kFeet);
  return std::log(h / kRoughness) / std::log(20.0 * kFeet / kRoughness);
}

double drydenSigmaW(double wind20) { return 0.1 * wind20; }

double drydenSigmaU(double wind20, double height) {
  return drydenSigmaW(wind20) / std::pow(0.177 + 0.000823 * heightFeet(height), 0.4);
}

double drydenLengthW(double height) { return heightFeet(height) * kFeet; }

double drydenLengthU(double height) {
  const double h = heightFeet(height);
  return h / std::pow(0.177 + 0.000823 * h, 1.2) * kFeet;
}

Vec3 DrydenGust::step(double wind20, double height, double airspeed, const Vec3& flow, double dt, Rng& rng) {
  const double speed = std::max(airspeed, 1.0);
  const double su = drydenSigmaU(wind20, height), sw = drydenSigmaW(wind20);
  const double pu = std::exp(-dt * speed / drydenLengthU(height));
  const double pw = std::exp(-dt * speed / drydenLengthW(height));
  u_ = pu * u_ + su * std::sqrt(1.0 - pu * pu) * rng.normal();
  // Two equal first-order lags; the output sqrt(3) x1 + (1 - sqrt(3)) x2 has the Dryden v/w
  // spectrum and twice the variance of x1, so x1 is driven at sigma / sqrt(2).
  const double r3 = std::sqrt(3.0);
  const double v_prev = v1_, w_prev = w1_;
  v1_ = pu * v1_ + su / std::sqrt(2.0) * std::sqrt(1.0 - pu * pu) * rng.normal();
  w1_ = pw * w1_ + sw / std::sqrt(2.0) * std::sqrt(1.0 - pw * pw) * rng.normal();
  v2_ = pu * v2_ + (1.0 - pu) * v_prev;
  w2_ = pw * w2_ + (1.0 - pw) * w_prev;
  const double v = r3 * v1_ + (1.0 - r3) * v2_;
  const double w = r3 * w1_ + (1.0 - r3) * w2_;
  const Vec3 along = flow.head<2>().norm() > 1e-6 ? Vec3(Vec3(flow.x(), flow.y(), 0.0).normalized()) : Vec3(1.0, 0.0, 0.0);
  const Vec3 across(-along.y(), along.x(), 0.0);
  return u_ * along + v * across + Vec3(0.0, 0.0, w);
}

WingForces wingForces(const WingSpec& spec, const Vec3& air_velocity, const Vec3& specific_force) {
  WingForces out;
  const double speed = air_velocity.norm();
  if (speed < 1.0) {  // no airflow: no lift, no drag
    out.lift_deficit = specific_force;
    return out;
  }
  const Vec3 along = air_velocity / speed;
  const double f_along = specific_force.dot(along);
  const Vec3 normal = specific_force - f_along * along;
  const double lift_wanted = normal.norm();
  const double qs = 0.5 * kAirDensity * speed * speed * spec.area_per_mass;  // m/s^2 per unit CL
  const double cl_wanted = lift_wanted / qs;
  const double cl = std::min(cl_wanted, spec.cl_max);
  out.stalled = cl_wanted > spec.cl_max;
  out.alpha = (cl - spec.cl0) / spec.cl_alpha;
  const double lift = cl * qs;
  const double drag = qs * (spec.cd0 + spec.k_induced * cl * cl);
  out.thrust = std::clamp(f_along + drag, 0.0, spec.thrust_to_weight * kGravity);
  const Vec3 lift_dir = lift_wanted > 1e-9 ? Vec3(normal / lift_wanted) : Vec3::Zero();
  out.lift_deficit = std::max(0.0, lift_wanted - lift) * lift_dir;
  out.specific_force = (out.thrust - drag) * along + lift * lift_dir;
  return out;
}

}  // namespace kestrel
