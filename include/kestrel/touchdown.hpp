#pragma once

#include <algorithm>

// Landing and crashing in the simulators one flies oneself. They are kinder than real landing gear. KestrelBeam, which does not load
// the engine, has the same rules in dashboard/live/touchdown.ts.
namespace kestrel {

inline constexpr double kFlyAgain = 5.0;  // s from a crash to the next flight

// The landing help: the fastest that it lets an aircraft sink at a height above the ground, m/s.
inline double flareSink(double height) {
  const double h = std::max(0.0, height);
  return 1.1 + h * (0.4 + 0.01 * h);
}

}  // namespace kestrel
