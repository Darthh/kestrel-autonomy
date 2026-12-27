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

// How to read a recording's rotors.
struct Reading {
  bool measured = true;  // rotor speeds (rad/s); else throttles (0 to 1), which the motor lag still has to follow
  const double* giving = nullptr;  // the throttle each rotor had come to at the start, where earlier commands tell; else the first row
  // A flight controller keeps the real net moment on the airframe close to zero, so a good part of the net moment
  // the model works out is the model's own error. How much of it to believe, about the level axes and about the
  // vertical one: 1 is the model as it is.
  Vec2 trust = Vec2::Ones();
  // The share of the moment seen at the start that is taken for a standing error, such as a battery seated a
  // millimetre off, and cancelled from then on.
  Vec2 balance = Vec2::Zero();
};

// Flies the rotor model open loop from one recorded moment, in still sea-level air, on what a recording says the
// rotors did. `inputs` holds `steps` rows, `dt` apart, of one value per rotor in Rotorcraft::stepRotors' order. No
// row outside `inputs` is looked at: for up to one row more at either end they go on as they were changing, then
// hold. Writes the motion after each row to `out`.
void rollout(const RotorSpec& spec, const Motion& start, const double* inputs, int steps, double dt, const Reading& reading, Motion* out);

}  // namespace kestrel
