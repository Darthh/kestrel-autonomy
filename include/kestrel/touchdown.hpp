#pragma once

#include <algorithm>

// Landing and crashing in the simulators one flies oneself. They are kinder than real landing gear. KestrelBeam, which does not load
// the engine, has the same rules in dashboard/live/touchdown.ts.
namespace kestrel {

inline constexpr double kFlyAgain = 5.0;  // s from a crash to the next flight
inline constexpr double kBump = 9.0;      // m/s, slower than this what stands in the way is a bump and not a crash

// The landing help: the fastest that it lets an aircraft sink at a height above the ground, m/s.
inline double flareSink(double height) {
  const double h = std::max(0.0, height);
  return 1.1 + h * (0.4 + 0.01 * h);
}

struct Touch {
  double sink, speed;  // m/s down and along the ground
  double lean;         // rad that it leans to any side
  double slope;        // m that the ground rises or falls in a metre
};
// What is wrong with a touchdown, or "" if it holds. `fast` is the speed at which wheels or skids give way.
inline const char* touchdownFault(const Touch& t, double fast) {
  if (t.sink > 4.5) return "Hit the ground too hard";
  if (t.speed > fast) return "Too fast to land";
  if (t.lean > 0.5) return "Not level at touchdown";
  return t.slope > 0.08 ? "Ground too uneven to land on" : "";
}

}  // namespace kestrel
