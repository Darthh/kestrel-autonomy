#pragma once

#include <cstdint>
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

}  // namespace kestrel
