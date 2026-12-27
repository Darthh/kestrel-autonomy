#pragma once

namespace kestrel {

// A small fixed-pitch rotor by blade-element momentum theory: how the air it flies through changes
// its thrust at a given shaft speed. Speeds here are shares of the blade tip speed.
struct Propeller {
  double ct = 0.0125;  // static thrust coefficient: T = ct rho A (omega R)^2
  double lift = 0.53;  // blade solidity times lift slope: how quickly inflow takes thrust away

  // Thrust over the static thrust at the same shaft speed. `axial` is the air coming down through the
  // disc from flight (positive climbing), `edgewise` the air across it. Climbing loses thrust, moving
  // forward gains it (translational lift). The climb solution of momentum theory is used throughout:
  // good to a descent at about the hover's own induced speed. The buffeting of a vortex ring is not in it.
  double thrustRatio(double axial, double edgewise) const;
};

}  // namespace kestrel
