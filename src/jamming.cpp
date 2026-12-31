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
constexpr double kHillError = 0.3, kHillEdge = 0.3;  // share of a hill's loss, and dB for every metre that a place is wide, that are not to be trusted
constexpr int kHillSide = 37, kCloseSide = 11;  // places per side of the coarse grid, and of each closer look
constexpr std::size_t kTries = 10;              // places looked at closely,
constexpr double kTriesApart = 60.0;           // m
constexpr std::size_t kFewestAmongHills = 25;  // readings: with a dozen, almost any place behind some hill can be made to fit
struct Posts {
  int side;      // heights kept per side,
  double step;   // m apart: any wider, and the tops of small hills are missed;
  double error;  // m, how far that alone puts a place off
};
constexpr Posts kCountry{401, 12.5, 3.0};
constexpr Posts kTown{601, 5.0, 10.0};  // walls are steeper than hills: posts 12.5 m apart put a jammer up to 500 m off beside them
const Posts& postsOn(bool town) { return town ? kTown : kCountry; }
constexpr int kFresh = 4;                      // new readings that a look needs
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
  ++fresh_;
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

// How well a jammer at every place of a grid explains what was heard. `hills`: with the loss over the worst of them on each
// reading's way.
std::vector<JammerFinder::Place> JammerFinder::tryPlaces(const Vec2& middle, double half, int side, bool hills) const {
  const double edge_db = 10.0 * std::log10(atEdge()), cell = 2.0 * half / (side - 1);
  std::vector<Place> places;
  for (int i = 0; i < side; ++i) {
    for (int j = 0; j < side; ++j) {
      Place p;
      p.at = middle + Vec2(i * cell - half, j * cell - half);
      const Vec3 mast(p.at.x(), p.at.y(), -ground(p.at) - kMast);
      double w = 0.0, wr = 0.0, wrr = 0.0;
      for (const JamReading& r : readings_) {
        const double d2 = std::max((r.at - mast).squaredNorm(), 1.0);
        const auto [loss, doubt] = hills ? lossOver(mast, r.at) : std::pair(0.0, 0.0);
        // How loud the jammer would be a metre away; a place stands for all of its cell, and one edge is a rough idea of a hill.
        const double power = r.level + loss + 10.0 * std::log10(d2);
        const double var = sq(r.sigma) + (hills ? sq(kHillError * loss) + sq(doubt) + sq(kHillEdge * cell) : 0.0) +
                           sq(kPerNeper) * (sq(r.place_sigma) + sq(0.4 * cell)) / d2;
        w += 1.0 / var;
        wr += power / var;
        wrr += sq(power) / var;
        p.rest += std::log(var);
      }
      p.radius = std::pow(10.0, (wr / w - edge_db) / 20.0);
      if (p.radius < kSmallest || p.radius > kLargest) continue;
      p.misfit = wrr - sq(wr) / w;
      p.rest += std::log(w);
      places.push_back(p);
    }
  }
  return places;
}

// Readings that fit nowhere as well as they should are worth less than they claim: by how much.
double JammerFinder::worse(const std::vector<Place>& places) const {
  double least = std::numeric_limits<double>::infinity();
  for (const Place& p : places) least = std::min(least, p.misfit);
  return std::max(1.0, least / static_cast<double>(readings_.size() - 3));
}

// Where the jammer is by a grid of places, and how likely it is to be in there at all (its log, up to a constant).
JammerFinder::Guess JammerFinder::weigh(const std::vector<Place>& places, double cell, double worse) {
  double most = -std::numeric_limits<double>::infinity();
  const auto fit = [&](const Place& p) { return -0.5 * (p.misfit / worse + p.rest); };
  for (const Place& p : places) most = std::max(most, fit(p));
  Guess g;
  const Vec2 from = places.front().at;
  double sum = 0.0;
  for (const Place& p : places) {
    const double weight = std::exp(fit(p) - most);
    const Vec2 off = p.at - from;
    sum += weight;
    g.at += weight * off;
    g.cov += weight * off * off.transpose();
    g.radius += weight * p.radius;
  }
  g.at /= sum;
  g.cov = Mat2(g.cov / sum - g.at * g.at.transpose() + sq(cell) / 12.0 * Mat2::Identity());
  g.at += from;
  g.radius /= sum;
  g.likely = most + std::log(sum * sq(cell));
  return g;
}

double JammerFinder::Guess::sigma() const {
  return std::sqrt(0.5 * (cov(0, 0) + cov(1, 1)) + std::hypot(0.5 * (cov(0, 0) - cov(1, 1)), cov(0, 1)));
}

void JammerFinder::look(double t, const Terrain& map) {
  if (fresh_ < kFresh || readings_.size() < kFewest) return;
  fresh_ = 0;
  Vec2 middle = Vec2::Zero();
  for (const JamReading& r : readings_) middle += r.at.head<2>() / static_cast<double>(readings_.size());
  if (posts_.empty() || (middle - posts_middle_).norm() > 500.0) survey(middle, map);
  // As if in the open, over all the country, then closer and closer.
  std::optional<Guess> now;
  double half = kReach;
  for (int zoom = 0; zoom < 6; ++zoom) {
    const double cell = 2.0 * half / (kSide - 1);
    const auto places = tryPlaces(middle, half, kSide, false);
    if (places.empty()) break;
    now = weigh(places, cell, worse(places));
    if (cell < 0.5 * now->sigma()) break;  // fine enough
    middle = now->at;
    half = std::min(0.5 * half, 5.0 * now->sigma());
  }
  if (now && hilly_) now = readings_.size() >= kFewestAmongHills && now->sigma() < kUnsure ? lookAmongHills(*now) : std::nullopt;
  if (now) {
    // The drones' own errors of place are much the same from one reading to the next, and no number of them averages those out.
    double own = 0.0;
    for (const JamReading& r : readings_) own += r.place_sigma / static_cast<double>(readings_.size());
    const double sigma = std::hypot(now->sigma(), own, hilly_ ? postsOn(town_).error : 0.0);
    // A wrong place that happens to explain everything so far seldom explains what comes next. So two looks in a row have to be
    // sure, and to agree.
    const std::optional<FoundJammer> before = std::exchange(last_, FoundJammer{t, now->at, sigma, now->radius});
    const double enough = found_ ? kUnsure : kSure;
    if (before && sigma <= enough && before->sigma <= enough && (before->at - now->at).norm() < 3.0 * std::hypot(sigma, before->sigma)) {
      found_ = last_;
      return;
    }
  } else {
    last_.reset();
  }
  found_.reset();
}

// Hills muffle the jammer on some of the ways, so in the open it seemed to be somewhere else. Behind their edges the loudness
// jumps, and several places may explain all that was heard. So the best few of a coarse grid are each looked at closely, and
// what is said in the end covers all that are still in question.
std::optional<JammerFinder::Guess> JammerFinder::lookAmongHills(const Guess& open) const {
  const double reach = std::max(kHillReach, 4.0 * open.sigma()), cell = 2.0 * reach / (kHillSide - 1);
  auto coarse = tryPlaces(open.at, reach, kHillSide, true);
  if (coarse.empty()) return std::nullopt;
  std::sort(coarse.begin(), coarse.end(), [](const Place& a, const Place& b) { return a.misfit + a.rest < b.misfit + b.rest; });
  std::vector<Vec2> tries;
  for (const Place& p : coarse) {
    if (std::all_of(tries.begin(), tries.end(), [&](const Vec2& q) { return (q - p.at).norm() > kTriesApart; })) tries.push_back(p.at);
    if (tries.size() == kTries) break;
  }
  struct Close {
    std::vector<Place> places;
    double cell;
  };
  std::vector<Close> close;
  double scale = std::numeric_limits<double>::infinity();
  for (Vec2 at : tries) {
    double half = 1.25 * cell;
    Close c;
    for (int zoom = 0; zoom < 2; ++zoom) {
      const double fine = 2.0 * half / (kCloseSide - 1);
      auto places = tryPlaces(at, half, kCloseSide, true);
      if (places.empty()) break;
      const Guess g = weigh(places, fine, worse(places));
      c = {std::move(places), fine};
      if (fine < 0.5 * g.sigma()) break;
      at = g.at;
      half *= 0.4;
    }
    if (c.places.empty()) continue;
    scale = std::min(scale, worse(c.places));  // the best of them says how far the readings can be trusted
    close.push_back(std::move(c));
  }
  if (close.empty()) return std::nullopt;
  std::vector<Guess> guesses;
  double most = -std::numeric_limits<double>::infinity();
  for (const Close& c : close) {
    guesses.push_back(weigh(c.places, c.cell, scale));
    most = std::max(most, guesses.back().likely);
  }
  Guess all;
  double sum = 0.0;
  for (const Guess& g : guesses) {
    const double weight = std::exp(g.likely - most);
    const Vec2 off = g.at - open.at;
    sum += weight;
    all.at += weight * off;
    all.cov += weight * (g.cov + off * off.transpose());
    all.radius += weight * g.radius;
  }
  all.at /= sum;
  all.cov = Mat2(all.cov / sum - all.at * all.at.transpose());
  all.at += open.at;
  all.radius /= sum;
  return all;
}

// The heights on the map round the drones, at posts close enough for its hills: the terrain itself would take far longer to ask.
void JammerFinder::survey(const Vec2& middle, const Terrain& map) {
  town_ = map.buildings() != nullptr;
  const Posts& posts = postsOn(town_);
  const int side = posts.side, half = side / 2;
  posts_middle_ = middle;
  posts_sigma_ = map.unsure();
  posts_.assign(static_cast<std::size_t>(side) * static_cast<std::size_t>(side), 0.0F);
  float low = std::numeric_limits<float>::infinity(), high = -low;
  for (int i = 0; i < side; ++i) {
    for (int j = 0; j < side; ++j) {
      const Vec2 p = middle + posts.step * Vec2(i - half, j - half);
      float& h = posts_[static_cast<std::size_t>(i) * static_cast<std::size_t>(side) + static_cast<std::size_t>(j)];
      h = static_cast<float>(map.surface(p.x(), p.y()));
      low = std::min(low, h);
      high = std::max(high, h);
    }
  }
  hilly_ = high - low > 5.0F;
  lowest_.clear();
  highest_.clear();
  if (!town_) return;
  lowest_ = highest_ = posts_;
  for (int i = 0; i < side * side; ++i) {
    for (const int by : {-side - 1, -side, -side + 1, -1, 1, side - 1, side, side + 1}) {
      if (i + by < 0 || i + by >= side * side) continue;
      const auto at = static_cast<std::size_t>(i);
      const float next = posts_[static_cast<std::size_t>(i + by)];
      lowest_[at] = std::min(lowest_[at], next);
      highest_[at] = std::max(highest_[at], next);
    }
  }
}

double JammerFinder::ground(const Vec2& at) const {
  const Posts& posts = postsOn(town_);
  const int half = posts.side / 2;
  const auto side = static_cast<std::size_t>(posts.side);
  const auto along = [&](double x) { return std::clamp(x / posts.step + half, 0.0, posts.side - 1.001); };
  const double x = along(at.x() - posts_middle_.x()), y = along(at.y() - posts_middle_.y());
  const auto i = static_cast<std::size_t>(x), j = static_cast<std::size_t>(y);
  const double fx = x - static_cast<double>(i), fy = y - static_cast<double>(j);
  const float* p = &posts_[i * side + j];
  return (1.0 - fx) * ((1.0 - fy) * p[0] + fy * p[1]) + fx * ((1.0 - fy) * p[side] + fy * p[side + 1]);
}

// diffractionLossDb() on those posts, and its 1-sigma from what the map has wrong.
std::pair<double, double> JammerFinder::lossOver(const Vec3& from, const Vec3& to) const {
  const double d = (to - from).norm();
  const Posts& posts = postsOn(town_);
  const int n = static_cast<int>(std::ceil(d / posts.step));
  if (town_) {
    // Past the corner of a building, a few metres decide between nothing and a whole wall. So it reckons with both.
    double low = -1e9, high = -1e9;
    const auto along = [&](double x) { return std::clamp(static_cast<int>(std::lround(x / posts.step)) + (posts.side - 1) / 2, 0, posts.side - 1); };
    for (int k = 1; k < n; ++k) {
      const double share = static_cast<double>(k) / n;
      const Vec3 q = from + share * (to - from);
      const double scale = std::sqrt(2.0 / (kLight / kL1 * share * (1.0 - share) * d));
      const auto at = static_cast<std::size_t>(along(q.x() - posts_middle_.x()) * posts.side + along(q.y() - posts_middle_.y()));
      low = std::max(low, (lowest_[at] - posts_sigma_ + q.z()) * scale);
      high = std::max(high, (highest_[at] + posts_sigma_ + q.z()) * scale);
    }
    const double least = knifeEdgeLossDb(low), most = knifeEdgeLossDb(high);
    return {0.5 * (least + most), 0.5 * (most - least)};
  }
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
