#include "kestrel/jamming.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <utility>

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
constexpr double kHillReach = 400.0;           // m round the first idea to look again among hills
constexpr double kHillError = 0.3, kHillEdge = 0.05;  // share of a hill's loss, and dB for every metre that a place is wide, that are not to be trusted
constexpr int kHillSide = 21;
constexpr int kPosts = 401;                    // heights kept per side,
constexpr double kPostStep = 12.5;             // m apart: any wider, and the tops of small hills are missed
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

// One try at every place of a grid. `hills`: with the loss over the worst of them on each reading's way.
std::optional<FoundJammer> JammerFinder::tryPlaces(const Vec2& middle, double half, int side, bool hills) const {
  const double edge_db = 10.0 * std::log10(atEdge()), cell = 2.0 * half / (side - 1);
  struct Place {
    Vec2 at;
    double misfit, rest, radius;
  };
  std::vector<Place> places;
  double least = std::numeric_limits<double>::infinity();
  for (int i = 0; i < side; ++i) {
    for (int j = 0; j < side; ++j) {
      Place p{middle + Vec2(i * cell - half, j * cell - half), 0.0, 0.0, 0.0};
      const Vec3 mast(p.at.x(), p.at.y(), -ground(p.at) - kMast);
      double w = 0.0, wr = 0.0, wrr = 0.0;
      for (const JamReading& r : readings_) {
        const double d2 = std::max((r.at - mast).squaredNorm(), 1.0);
        const auto [loss, doubt] = hills ? lossOver(mast, r.at) : std::pair(0.0, 0.0);
        // How loud the jammer would be a metre away; a place stands for all of its cell, and one edge is a rough idea of a hill.
        const double power = r.level + loss + 10.0 * std::log10(d2);
        const double var = sq(r.sigma) + (hills ? sq(kHillError * loss) + sq(doubt) + sq(kHillEdge * cell) : 0.0) + sq(kPerNeper) * (sq(r.place_sigma) + sq(0.4 * cell)) / d2;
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
  if (places.empty()) return std::nullopt;
  // Readings that fit nowhere as well as they should are worth less than they claim.
  const double worse = std::max(1.0, least / static_cast<double>(readings_.size() - 3));
  double most = -std::numeric_limits<double>::infinity();
  const auto fit = [&](const Place& p) { return -0.5 * (p.misfit / worse + p.rest); };
  for (const Place& p : places) most = std::max(most, fit(p));
  double sum = 0.0, radius = 0.0;
  Vec2 at = Vec2::Zero();
  Mat2 square = Mat2::Zero();
  for (const Place& p : places) {
    const double weight = std::exp(fit(p) - most);
    const Vec2 off = p.at - middle;
    sum += weight;
    at += weight * off;
    square += weight * off * off.transpose();
    radius += weight * p.radius;
  }
  at /= sum;
  const Mat2 cov = square / sum - at * at.transpose() + sq(cell) / 12.0 * Mat2::Identity();
  const double spread = std::sqrt(0.5 * (cov(0, 0) + cov(1, 1)) + std::hypot(0.5 * (cov(0, 0) - cov(1, 1)), cov(0, 1)));
  return FoundJammer{0.0, middle + at, spread, radius / sum};
}

void JammerFinder::look(double t, const Terrain& map) {
  if (!news_ || readings_.size() < kFewest) return;
  news_ = false;
  Vec2 middle = Vec2::Zero();
  for (const JamReading& r : readings_) middle += r.at.head<2>() / static_cast<double>(readings_.size());
  if (posts_.empty() || (middle - posts_middle_).norm() > 500.0) survey(middle, map);
  // First as if in the open, over all the country, then closer and closer.
  std::optional<FoundJammer> now;
  const auto closeIn = [&](double half, int side, bool hills) {
    for (int zoom = 0; zoom < 7; ++zoom) {
      now = tryPlaces(middle, half, side, hills);
      if (!now || 2.0 * half / (side - 1) < 0.5 * now->sigma) return;  // fine enough
      middle = now->at;
      // Behind the edge of a hill the loudness jumps, so a coarse grid may favor the wrong place. Close in on it slowly.
      half = hills ? 0.5 * half : std::min(0.5 * half, 5.0 * now->sigma);
    }
  };
  closeIn(kReach, kSide, false);
  // Hills muffle it on some of the ways, and it seems further off on that side. So look round there again with them.
  if (now && hilly_ && now->sigma < kUnsure) closeIn(std::max(kHillReach, 4.0 * now->sigma), kHillSide, true);
  if (now) {  // the drones' own errors of place are much the same from one reading to the next, and no number of them averages those out
    double own = 0.0;
    for (const JamReading& r : readings_) own += r.place_sigma / static_cast<double>(readings_.size());
    now->sigma = std::hypot(now->sigma, own);
  }
  if (now && now->sigma <= (found_ ? kUnsure : kSure)) {
    found_ = now;
    found_->t = t;
  } else {
    found_.reset();
  }
}

// The heights on the map round the drones, at posts close enough for its hills: the terrain itself would take far longer to ask.
void JammerFinder::survey(const Vec2& middle, const Terrain& map) {
  posts_middle_ = middle;
  posts_sigma_ = map.unsure();
  posts_.assign(static_cast<std::size_t>(kPosts) * kPosts, 0.0F);
  float low = std::numeric_limits<float>::infinity(), high = -low;
  for (int i = 0; i < kPosts; ++i) {
    for (int j = 0; j < kPosts; ++j) {
      const Vec2 p = middle + kPostStep * Vec2(i - kPosts / 2, j - kPosts / 2);
      float& h = posts_[static_cast<std::size_t>(i) * kPosts + static_cast<std::size_t>(j)];
      h = static_cast<float>(map.height(p.x(), p.y()));
      low = std::min(low, h);
      high = std::max(high, h);
    }
  }
  hilly_ = high - low > 5.0F;
}

double JammerFinder::ground(const Vec2& at) const {
  const auto along = [](double x) { return std::clamp(x / kPostStep + kPosts / 2, 0.0, kPosts - 1.001); };
  const double x = along(at.x() - posts_middle_.x()), y = along(at.y() - posts_middle_.y());
  const auto i = static_cast<std::size_t>(x), j = static_cast<std::size_t>(y);
  const double fx = x - static_cast<double>(i), fy = y - static_cast<double>(j);
  const float* p = &posts_[i * kPosts + j];
  return (1.0 - fx) * ((1.0 - fy) * p[0] + fy * p[1]) + fx * ((1.0 - fy) * p[kPosts] + fy * p[kPosts + 1]);
}

// diffractionLossDb() on those posts, and its 1-sigma from what the map has wrong.
std::pair<double, double> JammerFinder::lossOver(const Vec3& from, const Vec3& to) const {
  const double d = (to - from).norm();
  const int n = static_cast<int>(std::ceil(d / kPostStep));
  double v = -1e9, per_metre = 0.0;
  for (int k = 1; k < n; ++k) {
    const double share = static_cast<double>(k) / n;
    const Vec3 q = from + share * (to - from);
    const double scale = std::sqrt(2.0 / (kLight / kL1 * share * (1.0 - share) * d)), here = (ground(q.head<2>()) + q.z()) * scale;
    if (here > v) v = here, per_metre = scale;
  }
  const double off = posts_sigma_ * per_metre;
  return {knifeEdgeLossDb(v), off > 0.0 ? 0.5 * (knifeEdgeLossDb(v + off) - knifeEdgeLossDb(v - off)) : 0.0};
}

}  // namespace kestrel
