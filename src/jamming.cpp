#include "kestrel/jamming.hpp"

#include <algorithm>
#include <cmath>

#include "kestrel/link_budget.hpp"
#include "kestrel/terrain.hpp"

namespace kestrel {
namespace {

constexpr double kLight = 299792458.0;         // m/s
constexpr double kL1 = 1575.42e6;              // Hz
constexpr double kChip = kLight / 1.023e6;     // m, of the C/A code
constexpr double kLoop = 2.5;                  // Hz, noise bandwidth of both loops
constexpr double kDwell = 0.02;                // s of signal in one look: a bit of the navigation message
constexpr double kSpacing = 0.5;               // chips between the early and the late correlator
constexpr double kMast = 2.0;                  // m, the jammer's antenna over the ground

double ratio(double db) { return std::pow(10.0, db / 10.0); }

}  // namespace

double openSkyCn0(const Satellite& sat) { return 38.0 + 8.0 * std::sin(elevation(sat)); }

double jammedCn0(const Satellite& sat, double jamming) { return openSkyCn0(sat) - 10.0 * std::log10(1.0 + jamming); }

double jammingAt(const Vec3& at, const std::vector<Zone>& jammers, double t, const Terrain& terrain) {
  Satellite usual;
  usual.los = Vec3(std::sqrt(0.5), 0.0, -std::sqrt(0.5));
  const double at_edge = ratio(openSkyCn0(usual) - kHoldCn0) - 1.0;
  double sum = 0.0;
  for (const Zone& z : jammers) {
    if (!z.activeAt(t) || z.radius <= 0.0) continue;
    const Vec3 from(z.center.x(), z.center.y(), -terrain.surface(z.center.x(), z.center.y()) - kMast);
    const double d = std::max((at - from).norm(), 1.0);
    sum += at_edge * sq(z.radius / d) / ratio(diffractionLossDb(terrain, from, at, kLight / kL1));
  }
  return sum;
}

// Kaplan and Hegarty, Understanding GPS: the thermal noise of a non-coherent early-minus-late power delay lock loop,
double rangeNoise(double cn0) {
  const double c = ratio(cn0);
  return kChip * std::sqrt(kLoop * kSpacing / (2.0 * c) * (1.0 + 2.0 / (kDwell * c * (2.0 - kSpacing))));
}

// and of a frequency lock loop, near its threshold.
double rateNoise(double cn0) {
  const double c = ratio(cn0);
  return kLight / kL1 / (2.0 * kPi * kDwell) * std::sqrt(8.0 * kLoop / c * (1.0 + 1.0 / (kDwell * c)));
}

}  // namespace kestrel
