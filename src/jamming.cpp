#include "kestrel/jamming.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>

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
constexpr double kPerNeper = 8.685889638;      // dB: how the loudness changes with the share of the distance, 20 / ln 10
constexpr int kSide = 41;                      // places tried per side of the grid
constexpr double kReach = 3000.0;              // m from the middle of the readings to the edge of the first grid
constexpr double kSmallest = 20.0, kLargest = 5000.0;  // m, circles that a jammer may have
constexpr std::size_t kMostReadings = 120, kFewest = 8;
constexpr double kSure = 100.0, kUnsure = 200.0;  // m, 1-sigma at which a place is named, and given up again

double ratio(double db) { return std::pow(10.0, db / 10.0); }

// How much louder than its own noise a receiver hears a jammer at the edge of the circle.
double atEdge() {
  Satellite usual;
  usual.los = Vec3(std::sqrt(0.5), 0.0, -std::sqrt(0.5));
  return ratio(openSkyCn0(usual) - kHoldCn0) - 1.0;
}

}  // namespace

double openSkyCn0(const Satellite& sat) { return 38.0 + 8.0 * std::sin(elevation(sat)); }

double jammedCn0(const Satellite& sat, double jamming) { return openSkyCn0(sat) - 10.0 * std::log10(1.0 + jamming); }

double jammingAt(const Vec3& at, const std::vector<Zone>& jammers, double t, const Terrain& terrain) {
  const double at_edge = atEdge();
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

void JammerFinder::hear(const JamReading& reading) {
  readings_.push_back(reading);
  news_ = true;
  if (readings_.size() <= kMostReadings) return;
  // Too many: the two nearest to each other become one that says what both said. Leaving old ones out would forget the loud
  // ones from near the jammer, which say the most, for the faint ones from the way home.
  std::size_t a = 0, b = 1;
  double nearest = std::numeric_limits<double>::infinity();
  for (std::size_t i = 0; i < readings_.size(); ++i) {
    for (std::size_t j = i + 1; j < readings_.size(); ++j) {
      const double d = (readings_[i].at - readings_[j].at).squaredNorm();
      if (d < nearest) nearest = d, a = i, b = j;
    }
  }
  JamReading& one = readings_[a];
  const JamReading other = readings_[b];
  const double share = sq(one.sigma) / (sq(one.sigma) + sq(other.sigma));  // of the other
  one.at += share * (other.at - one.at);
  one.place_sigma += share * (other.place_sigma - one.place_sigma);
  one.level += share * (other.level - one.level);
  one.sigma *= std::sqrt(1.0 - share);
  readings_.erase(readings_.begin() + static_cast<std::ptrdiff_t>(b));
}

void JammerFinder::look(double t, const Terrain& map) {
  if (!news_ || readings_.size() < kFewest) return;
  news_ = false;
  Vec2 middle = Vec2::Zero();
  for (const JamReading& r : readings_) middle += r.at.head<2>() / static_cast<double>(readings_.size());
  const double edge_db = 10.0 * std::log10(atEdge());
  struct Place {
    Vec2 at;
    double misfit, rest, radius;
  };
  std::vector<Place> places;
  FoundJammer now;
  double half = kReach;
  for (int zoom = 0; zoom < 6; ++zoom) {
    const double cell = 2.0 * half / (kSide - 1);
    places.clear();
    double least = std::numeric_limits<double>::infinity();
    for (int i = 0; i < kSide; ++i) {
      for (int j = 0; j < kSide; ++j) {
        Place p{middle + Vec2(i * cell - half, j * cell - half), 0.0, 0.0, 0.0};
        const double down = -map.height(p.at.x(), p.at.y()) - kMast;
        double w = 0.0, wr = 0.0, wrr = 0.0;
        for (const JamReading& r : readings_) {
          const double d2 = std::max((r.at.head<2>() - p.at).squaredNorm() + sq(r.at.z() - down), 1.0);
          // How loud the jammer would be a metre away; a place stands for all of its cell.
          const double power = r.level + 10.0 * std::log10(d2);
          const double var = sq(r.sigma) + sq(kPerNeper) * (sq(r.place_sigma) + sq(0.4 * cell)) / d2;
          w += 1.0 / var;
          wr += power / var;
          wrr += sq(power) / var;
          p.rest += std::log(var);
        }
        p.radius = std::pow(10.0, (wr / w - edge_db) / 20.0);
        if (p.radius < kSmallest || p.radius > kLargest) continue;
        p.misfit = wrr - sq(wr) / w;
        p.rest += std::log(w);
        least = std::min(least, p.misfit);
        places.push_back(p);
      }
    }
    if (places.empty()) return;
    // Readings that fit nowhere as well as they should, behind a hill perhaps, are worth less than they claim.
    const double worse = std::max(1.0, least / static_cast<double>(readings_.size() - 3));
    double most = -std::numeric_limits<double>::infinity();
    const auto fit = [&](const Place& p) { return -0.5 * (p.misfit / worse + p.rest); };
    for (const Place& p : places) most = std::max(most, fit(p));
    double sum = 0.0, radius = 0.0;
    Vec2 at = Vec2::Zero();
    Mat2 square = Mat2::Zero();
    for (const Place& p : places) {
      const double weight = std::exp(fit(p) - most);
      sum += weight;
      at += weight * p.at;
      square += weight * p.at * p.at.transpose();
      radius += weight * p.radius;
    }
    at /= sum;
    const Mat2 cov = square / sum - at * at.transpose() + sq(cell) / 12.0 * Mat2::Identity();
    const double spread = std::sqrt(0.5 * (cov(0, 0) + cov(1, 1)) + std::hypot(0.5 * (cov(0, 0) - cov(1, 1)), cov(0, 1)));
    now = {t, at, spread, radius / sum};
    if (cell < 0.5 * spread) break;  // fine enough
    middle = at;
    half = std::min(0.5 * half, 5.0 * spread);
  }
  if (now.sigma <= (found_ ? kUnsure : kSure)) found_ = now;
  else found_.reset();
}

}  // namespace kestrel
