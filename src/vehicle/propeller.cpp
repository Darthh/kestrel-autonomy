#include "kestrel/propeller.hpp"

#include <algorithm>
#include <cmath>

namespace kestrel {

double Propeller::pitch() const { return 2.0 * ct / lift + 0.5 * std::sqrt(0.5 * ct); }

double Propeller::inflow(double axial, double edgewise) const {
  const double hover = std::sqrt(0.5 * ct);  // inflow of the static rotor
  const double mu2 = edgewise * edgewise;
  const double reach = pitch() * (1.0 + 1.5 * mu2);
  // Inflow x = axial + thrust / (2 sqrt(mu^2 + x^2)), with thrust = lift / 2 (reach - x / 2). The right-hand side
  // only falls as x grows, so there is one root above zero; Newton's steps are kept on that side.
  double x = 0.5 * axial + std::sqrt(0.25 * axial * axial + hover * hover);
  for (int i = 0; i < 4; ++i) {
    const double speed = std::sqrt(mu2 + x * x);
    const double thrust = 0.5 * lift * (reach - 0.5 * x);
    const double f = x - axial - thrust / (2.0 * speed);
    const double slope = 1.0 + 0.125 * lift / speed + thrust * x / (2.0 * speed * speed * speed);
    x = std::max(0.2 * x, x - f / std::max(slope, 0.5));
  }
  return x;
}

double Propeller::thrustRatio(double axial, double edgewise) const {
  const double reach = pitch() * (1.0 + 1.5 * (edgewise * edgewise));
  return std::max(0.0, 0.5 * lift * (reach - 0.5 * inflow(axial, edgewise)) / ct);
}

double Propeller::powerRatio(double axial, double edgewise, double merit) const {
  const double push = thrustRatio(axial, edgewise) * inflow(axial, edgewise) / std::sqrt(0.5 * ct);
  return std::max(0.0, merit * push + (1.0 - merit) * (1.0 + edgewise * edgewise));  // a windmill charges nothing
}

}  // namespace kestrel
