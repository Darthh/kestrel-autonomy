#include "kestrel/rollout.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace kestrel {

void rollout(const RotorSpec& spec, const Motion& start, const double* inputs, int steps, double dt, bool measured, double lead,
             Motion* out) {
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
  Rotorcraft craft(spec);
  at(lead);
  craft.start(start.q.toRotationMatrix(), start.w, rotor, measured);
  Motion x = start;
  for (int k = 0; k < steps; ++k) {
    for (int part = 0; part < parts; ++part) {
      craft.setAir(x.v, Rotorcraft::kSeaLevelDensity, 1.0);
      if (measured) {
        before = rotor;
        at(k * dt + (part + 1) * h + lead);
        craft.stepMeasured(before, rotor, h);
      } else {
        at(k * dt + (part + 0.5) * h + lead);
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
