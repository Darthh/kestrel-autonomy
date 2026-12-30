#pragma once

#include <vector>

#include "kestrel/gnss.hpp"
#include "kestrel/planner.hpp"

namespace kestrel {

class Terrain;

// GPS jamming by signal strength (gnss_jamming = 1). A jammer raises the noise in the receiver, less with distance and
// behind hills. How far a satellite stands out over the noise (its C/N0, dB-Hz) says how exact its range is and whether
// the receiver can follow it at all, so the low, faint satellites go first, the fix gets rough, and then there is none.
// Everything here is what any GPS textbook has about receivers; the powers come from the circles on the map.

inline constexpr double kHoldCn0 = 28.0;     // dB-Hz, below which a receiver loses a satellite that it follows
inline constexpr double kAcquireCn0 = 33.0;  // and what it needs to find it again

// C/N0 of a satellite under an open sky: 40 dB-Hz at 15 degrees above the horizon and 46 overhead.
double openSkyCn0(const Satellite& sat);
// The same with the noise raised to 1 + `jamming` times its usual level.
double jammedCn0(const Satellite& sat, double jamming);

// What the jammers add to the noise of a receiver at `at` (NED, m), as a multiple of its usual level. A jammer stands 2 m
// over the ground in the middle of its circle, and is as strong as it takes for a receiver at the circle's edge, with
// nothing between, to lose a satellite 45 degrees up. Free space, and one knife edge over the worst hill or building.
double jammingAt(const Vec3& at, const std::vector<Zone>& jammers, double t, const Terrain& terrain);

// 1-sigma of the noise in one range (m) and one range rate (m/s) at a C/N0: those of a plain code and frequency tracking
// loop for the C/A signal, wide enough that measurements a fifth of a second apart do not share their noise.
double rangeNoise(double cn0);
double rateNoise(double cn0);

}  // namespace kestrel
