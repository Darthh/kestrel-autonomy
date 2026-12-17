#pragma once

#include "kestrel/math.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

// MIL-F-8785C low-altitude wind: a logarithmic mean-wind profile over open ground, scaled
// from the wind at 6.1 m (20 ft), and Dryden turbulence whose intensities and scale lengths
// depend on height. Below 3 m (10 ft) the 10 ft values are used.
double windShearFactor(double height);  // mean wind at `height` over the wind at 6.1 m
double drydenSigmaW(double wind20);     // m/s, vertical gust 1-sigma for wind20 at 6.1 m
double drydenSigmaU(double wind20, double height);  // m/s, horizontal gust 1-sigma
double drydenLengthW(double height);    // m, vertical scale length
double drydenLengthU(double height);    // m, horizontal scale length

// Dryden turbulence as three shaping filters driven by white noise, along the flow (u),
// across it (v) and vertically (w), so each has the Dryden spectrum for the speed `airspeed`
// at which the air moves past the vehicle (frozen turbulence). u is first order; v and w
// are (1 + sqrt(3) T s) / (1 + T s)^2. The filters are exact for a constant T over a step.
class DrydenGust {
 public:
  // Advances by dt and returns the gust in the world frame (NED); `flow` is the horizontal
  // direction the air moves past the vehicle (unit; any if hovering in calm air).
  Vec3 step(double wind20, double height, double airspeed, const Vec3& flow, double dt, Rng& rng);

 private:
  double u_ = 0.0;
  double v1_ = 0.0, v2_ = 0.0;
  double w1_ = 0.0, w2_ = 0.0;
};

// Local atmosphere. NED is relative to the launch site. The default is the
// original constant density, even when battery ambient temperature is set.
struct Weather {
  bool enabled = false;
  double elevation = 0.0, temperature = 15.0, sea_pressure = 101325.0;
  double visibility = 100000.0, rain = 0.0;
  Vec2 centre = Vec2::Zero();
  double radius = 0.0, ridge = 0.0;
  Vec3 local = Vec3::Zero();  // additional wind in m/s at the centre
};

struct Air {
  double kelvin, pressure, density;
};

Air atmosphere(const Weather& weather, double altitude);
Vec3 localWind(const Weather& weather, const Vec3& position, const Vec2& slope, const Vec3& mean);
double transmission(const Weather& weather, double range);

// A fixed wing as a point mass with lift and drag from coefficients: CL = CL0 + CLa alpha up
// to CLmax, drag CD0 + k CL^2, thrust up to a limit along the air-relative velocity. Values
// are for an illustrative small quad-plane: wing loading for a 12 m/s stall, aspect ratio 8.
struct WingSpec {
  double area_per_mass = 0.0927;  // m^2/kg (wing loading 106 N/m^2)
  double cl0 = 0.25;
  double cl_alpha = 5.0;          // per rad
  double cl_max = 1.2;
  double cd0 = 0.03;
  double k_induced = 0.0497;      // 1 / (pi e AR), e = 0.8, AR = 8
  double thrust_to_weight = 0.5;  // forward propeller
};

struct WingForces {
  Vec3 specific_force = Vec3::Zero();  // world, per unit mass: lift + drag + thrust
  double alpha = 0.0;                  // rad, angle of attack the lift needs
  Vec3 lift_deficit = Vec3::Zero();    // world, per unit mass: wanted lift the wing could not give
  double thrust = 0.0;                 // m/s^2 of forward thrust
  bool stalled = false;
};

// The forces a wing gives when asked for `specific_force` (world, per unit mass), flying
// through the air at `air_velocity`: as much of the wanted lift as the wing can make, the
// drag that comes with it, and the thrust to hold the wanted speed change within the limit.
WingForces wingForces(const WingSpec& spec, const Vec3& air_velocity, const Vec3& specific_force, double density = 1.225);

}  // namespace kestrel
