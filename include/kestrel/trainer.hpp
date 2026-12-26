#pragma once

#include <array>
#include <string>
#include "kestrel/aero.hpp"

namespace kestrel {

// An illustrative 8 kg electric trainer. Positions and velocity NED, body FRD.
// The external attitude coordinates are ZYX Euler angles. Integration uses SO(3).
using PlaneState = std::array<double, 12>;  // N E D vn ve vd roll pitch yaw p q r
using PlaneInput = std::array<double, 7>;   // throttle aileron elevator rudder flaps brake lift

struct TrainerSpec {
  double payload = 0.0;          // kg, carried at the centre
  bool lift_rotors = false;     // optional separate quad-plane
  double friction = 0.65;       // tyre/ground coefficient
  double grade = 0.0;           // rise per metre north
  double roughness = 0.0;      // m, periodic pavement variation
  double lift_slope = 5.0;     // per radian
  double drag_zero = 0.035;
  double hard_landing = 2.5;   // m/s normal to runway
  Weather weather;
  Vec3 wind = Vec3::Zero();
  std::string profile = "trainer";
};

struct PlaneLoads {
  Vec3 acceleration = Vec3::Zero(), angular = Vec3::Zero();
  double alpha = 0.0, beta = 0.0, lift = 0.0, normal = 0.0, airspeed = 0.0, assist = 0.0;
  double drag = 0.0, side = 0.0, thrust = 0.0, prop_rad_s = 0.0;
  bool stalled = false, table_limited = false;
};

struct Landing {
  int touchdowns = 0;
  bool airborne = false, hard = false;
  double sink = 0.0, peak_load = 0.0, lateral = 0.0;
  double touchdown_n = 0.0, takeoff_distance = -1.0, rollout = -1.0;
};

class Trainer {
 public:
  explicit Trainer(const TrainerSpec& spec = {});
  void reset(const PlaneState& state);
  PlaneState state() const;
  PlaneLoads loads(const PlaneInput& input) const;
  PlaneState derivative(const PlaneInput& input) const;
  void advance(const PlaneInput& input, double seconds);
  double mass() const { return mass_; }
  bool x8() const { return spec_.profile == "skywalker_x8"; }
  const Landing& landing() const { return landing_; }

 private:
  TrainerSpec spec_;
  double mass_, start_n_ = 0.0;
  Vec3 inertia_, pos_ = Vec3::Zero(), vel_ = Vec3::Zero(), rates_ = Vec3::Zero();
  Mat3 rotation_ = Mat3::Identity();
  Landing landing_;
};

}  // namespace kestrel
