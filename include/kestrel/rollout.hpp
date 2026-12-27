#pragma once

#include "kestrel/math.hpp"
#include "kestrel/rotor.hpp"

namespace kestrel {

// How a multirotor moves at one moment of a recording: NED world, front-right-down body axes.
struct Motion {
  Vec3 p = Vec3::Zero(), v = Vec3::Zero();  // m, m/s
  Quat q = Quat::Identity();                // body to world
  Vec3 w = Vec3::Zero();                    // rad/s, body frame
};

// Flies the rotor model open loop from one recorded moment, in still sea-level air, on what a recording says the
// rotors did. `inputs` holds `steps` rows, `dt` apart, of one value per rotor in Rotorcraft::stepRotors' order:
// measured rotor speeds (rad/s) if `measured`, else throttles (0 to 1) that the motor lag still has to follow.
// `lead` (s) is how much later than the motion the recording stamps them. No row outside `inputs` is looked at:
// for up to one row more at either end they go on as they were changing, then hold. Writes the motion after each
// row to `out`.
void rollout(const RotorSpec& spec, const Motion& start, const double* inputs, int steps, double dt, bool measured, double lead,
             Motion* out);

}  // namespace kestrel
