#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <functional>
#include <vector>

#include "kestrel/nav.hpp"

// GNSS at the pseudorange level, with receiver autonomous integrity monitoring (RAIM).
//
// Satellites are far enough away that each one's line of sight is the same direction anywhere
// in the survey area and stays fixed over a flight (the sky moves about 0.5 degrees a minute).
// A pseudorange relative to the satellite's range to home is then linear in position and the
// receiver clock bias: rho_i = -u_i . p + b + noise, with u_i the unit vector toward satellite i.
namespace kestrel {

struct Satellite {
  int prn = 0;
  Vec3 los = Vec3::UnitZ();  // unit vector from the receiver toward the satellite, NED
};

// `count` satellites spread in azimuth at random elevations above `mask_deg`, the same for a seed.
std::vector<Satellite> constellation(std::uint64_t seed, int count, double mask_deg = 15.0);

// A satellite on a circular orbit (gnss_orbits) of GPS's radius and period about a spherical
// Earth whose centre lies straight below the origin; Earth's rotation is ignored. Each orbit
// passes through a satellite of `sky` at t = 0 and heads in a random direction (the same for a
// seed), so the sky starts as constellation() draws it and then moves about 0.5 degrees a minute.
struct Orbit {
  int prn = 0;
  Vec3 e1 = Vec3::UnitX(), e2 = Vec3::UnitY();  // the orbit plane: position at t is a (e1 cos nt + e2 sin nt), NED about Earth's centre
};
std::vector<Orbit> orbits(const std::vector<Satellite>& sky, std::uint64_t seed);
// The satellites above `mask_deg` at time t, with their lines of sight from the origin.
std::vector<Satellite> skyAt(const std::vector<Orbit>& orbits, double t, double mask_deg = 15.0);
inline double elevation(const Satellite& s) { return std::asin(std::clamp<double>(-s.los.z(), -1.0, 1.0)); }

struct GnssSolution {
  bool ok = false;              // false: too few satellites, or RAIM found a fault it could not exclude
  Vec3 position = Vec3::Zero();
  Mat3 cov = Mat3::Zero();      // from the geometry of the satellites used
  double clock = 0.0;           // receiver clock bias, m
  double test = 0.0;            // residual sum of squares / sigma^2 of the satellites used
  double threshold = 0.0;       // the test's chi-square threshold
  int used = 0;
  int excluded_prn = -1;        // the satellite RAIM left out, if any
  double held_out_nis = 0.0;    // that satellite's squared residual against the others' fix, over its variance
  double hpl = 0.0;             // horizontal protection level, m (slope method)
};

// Upper chi-square quantile for `dof` degrees of freedom at the false-alarm rate RAIM uses (1e-5).
double raimThreshold(int dof);

// Weighted least squares for position and clock. With `raim`, the residual test must pass. If it
// fails and at least six satellites are in view, each satellite is left out in turn and the
// subset that passes with the smallest test is used; if none passes, the epoch is refused.
// `hold_out` (a PRN, or -1) is a satellite already excluded: it stays out of the solution and its
// held_out_nis says whether it agrees with the rest again.
GnssSolution solveGnss(const std::vector<Satellite>& sats, const std::vector<double>& rho, double sigma, bool raim,
                       int hold_out = -1);

// Multi-constellation sky (GPS 1..N, Galileo 101.., GLONASS 201.., BeiDou 301..).
std::vector<Satellite> multiConstellation(std::uint64_t seed, int per_system = 6, double mask_deg = 15.0);

// Dual-frequency ionosphere-free pseudorange combination (m).
inline double ionoFreeRange(double p1, double p2, double f1 = 1575.42e6, double f2 = 1227.60e6) {
  const double a = f1 * f1, b = f2 * f2;
  return (a * p1 - b * p2) / (a - b);
}

// Multi-hypothesis single-fault ARAIM-style horizontal protection level (m).
// Returns +infinity when too few satellites remain or any leave-one-out geometry is singular.
double araimHpl(const std::vector<Satellite>& sats, double sigma, double p_sat = 1e-5, double p_phmi = 1e-7);

// Geometric single-bounce specular wall reflection excess path length (m) for a satellite ray
// from `rx` toward unit `los`, or NaN if no building wall produces a valid unobstructed bounce.
class Buildings;
double specularReflectionDelay(const Buildings& buildings, const Vec3& rx, const Vec3& los, double max_range = 300.0,
                               const std::function<bool(const Vec3&, const Vec3&, double)>& clear = {});

}  // namespace kestrel
