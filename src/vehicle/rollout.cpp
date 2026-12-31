#include "kestrel/rollout.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace kestrel {

void rollout(const RotorSpec& spec, const Motion& start, const double* inputs, int steps, double dt, const Reading& reading, Motion* out) {
  if (!spec.aero) throw std::invalid_argument("a rollout needs the rotor aerodynamics");
  const int parts = std::max(1, static_cast<int>(std::ceil(dt / 0.005 - 1e-9)));  // the simulator's own step, or finer
  const double h = dt / parts;
  std::vector<double> rotor(static_cast<std::size_t>(spec.rotors)), before = rotor;
  const auto at = [&](double t) {
    const double row = std::clamp(t / dt, -1.0, static_cast<double>(steps));
    const int a = std::clamp(static_cast<int>(std::floor(row)), 0, std::max(0, steps - 2)), b = std::min(a + 1, steps - 1);
    for (int i = 0; i < spec.rotors; ++i) {
      const double from = inputs[a * spec.rotors + i], to = inputs[b * spec.rotors + i];
      rotor[static_cast<std::size_t>(i)] = std::max(0.0, from + (row - a) * (to - from));
    }
  };
  if (!(reading.trust.minCoeff() > 0.0)) throw std::invalid_argument("trust must be above 0");
  RotorSpec believed = spec;  // a moment believed by half turns the airframe as if it were twice as hard to turn
  believed.inertia = spec.inertia.cwiseQuotient(Vec3(reading.trust.x(), reading.trust.x(), reading.trust.y()));
  Rotorcraft craft(believed);
  at(0.0);
  if (reading.giving != nullptr) rotor.assign(reading.giving, reading.giving + spec.rotors);
  craft.start(start.q.toRotationMatrix(), start.w, rotor, reading.measured);
  if (!reading.balance.isZero()) {
    Rotorcraft still = craft;
    still.setAir(start.v, Rotorcraft::kSeaLevelDensity, 1.0);
    if (reading.measured) {
      still.stepMeasured(rotor, rotor, 1e-5);
    } else {
      still.stepRotors(rotor, 1.0, 1.0, 1e-5);
    }
    const Vec3 moment = (still.rates() - start.w).cwiseProduct(believed.inertia) / 1e-5;
    craft.setMoment(-moment.cwiseProduct(Vec3(reading.balance.x(), reading.balance.x(), reading.balance.y())));
  }
  Motion x = start;
  for (int k = 0; k < steps; ++k) {
    for (int part = 0; part < parts; ++part) {
      craft.setAir(x.v, Rotorcraft::kSeaLevelDensity, 1.0);
      if (reading.measured) {
        before = rotor;
        at(k * dt + (part + 1) * h);
        craft.stepMeasured(before, rotor, h);
      } else {
        at(k * dt + (part + 0.5) * h);
        craft.stepRotors(rotor, 1.0, 1.0, h);
      }
      const Vec3 a = craft.thrust() + gravityNed();
      x.p += x.v * h + 0.5 * a * h * h;
      x.v += a * h;
    }
    x.q = Quat(craft.attitude());
    x.w = craft.rates();
    out[k] = x;
  }
}

}  // namespace kestrel
