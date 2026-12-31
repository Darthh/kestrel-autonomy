#include "kestrel/terrain.hpp"

#include <algorithm>
#include <limits>
#include <numeric>
#include <stdexcept>

namespace kestrel {

Terrain::Terrain(double amplitude, std::uint64_t seed, const std::vector<double>& grid, double step)
    : amplitude_(amplitude), grid_(grid), step_(step) {
  if (!grid_.empty()) {
    side_ = static_cast<std::size_t>(std::lround(std::sqrt(static_cast<double>(grid_.size()))));
    if (grid_.size() != side_ * side_ || side_ % 2 == 0 || side_ < 3 || !(step_ > 0.0)) throw std::invalid_argument("invalid terrain grid");
    highest_ += *std::max_element(grid_.begin(), grid_.end());
    return;
  }
  Rng rng(seed);
  for (auto& w : waves_) {
    const double heading = 2.0 * kPi * rng.uniform();
    const double wavelength = 90.0 + 330.0 * rng.uniform();
    const double k = 2.0 * kPi / wavelength;
    w = {k * std::cos(heading), k * std::sin(heading), 2.0 * kPi * rng.uniform(), 0.5 + rng.uniform()};
  }
  // Scale so the waves' combined standard deviation is amplitude / 2.
  double var = 0.0;
  for (const auto& w : waves_) var += 0.5 * sq(w.amp);
  const double gain = amplitude_ > 0.0 ? 0.5 * amplitude_ / std::sqrt(var) : 0.0;
  for (auto& w : waves_) w.amp *= gain;
  offset_ = 0.0;
  offset_ = height(0.0, 0.0);
  highest_ -= offset_;
  for (const auto& w : waves_) highest_ += w.amp;
}

double Terrain::surface(double north, double east) const {
  const double ground = height(north, east);
  return buildings_ ? std::max(ground, buildings_->roof(north, east)) : ground;
}

Terrain Terrain::mapped(const SensorSpec& made, const SensorSpec& stated, const Vec2& home, std::uint64_t seed) const {
  Terrain map;
  map.ground_ = std::make_shared<const Terrain>(*this);
  map.buildings_ = buildings_;
  map.highest_ = std::numeric_limits<double>::infinity();
  Rng rng(seed);
  map.off_ = made.terrain_map_shift * Vec2(rng.normal(), rng.normal());
  map.cell_ = made.terrain_map_cell;
  // Many waves with normally distributed wave numbers add up to an error whose correlation is exp(-(d / length)^2).
  constexpr int kWaves = 24;
  const double k = std::sqrt(2.0) / made.terrain_map_length;
  if (made.terrain_map_error > 0.0) {
    for (int i = 0; i < kWaves; ++i) map.wrong_.push_back({rng.normal(k), rng.normal(k), 2.0 * kPi * rng.uniform(), made.terrain_map_error * std::sqrt(2.0 / kWaves)});
  }
  map.error_ = stated.terrain_map_error;
  map.length_ = stated.terrain_map_length;
  map.shift_ = stated.terrain_map_shift;
  map.stated_cell_ = stated.terrain_map_cell;
  map.datum_ = map.height(home.x(), home.y()) - height(home.x(), home.y());
  return map;
}

double repeatedErrorSigma(double sigma, double length, double step) {
  const double phi = std::exp(-step / length);
  return sigma * std::sqrt((1.0 + phi) / std::max(1e-9, 1.0 - phi));
}

double Terrain::height(double north, double east) const {
  if (ground_) {
    double h = -datum_;
    for (const auto& w : wrong_) h += w.amp * std::sin(w.kn * north + w.ke * east + w.phase);
    const double n = north + off_.x(), e = east + off_.y();
    if (!(cell_ > 0.0)) return h + ground_->height(n, e);
    // A smooth curve through the posts (Catmull-Rom). Over these hills straight lines would be wrong 2.5 times as far.
    const double n0 = std::floor(n / cell_), e0 = std::floor(e / cell_);
    const auto weights = [](double u) {
      return std::array<double, 4>{((2.0 - u) * u - 1.0) * u / 2.0, ((3.0 * u - 5.0) * u * u + 2.0) / 2.0, ((4.0 - 3.0 * u) * u + 1.0) * u / 2.0, (u - 1.0) * u * u / 2.0};
    };
    const auto wn = weights(n / cell_ - n0), we = weights(e / cell_ - e0);
    for (std::size_t a = 0; a < 4; ++a) {
      for (std::size_t b = 0; b < 4; ++b) h += wn[a] * we[b] * ground_->height((n0 + static_cast<double>(a) - 1.0) * cell_, (e0 + static_cast<double>(b) - 1.0) * cell_);
    }
    return h;
  }
  if (!grid_.empty()) {
    // Clamp off-map samples at the border. Never extrapolate a mountain slope.
    const double last = static_cast<double>(side_ - 1);
    const double x = std::clamp(0.5 * last + east / step_, 0.0, last);
    const double y = std::clamp(0.5 * last + north / step_, 0.0, last);
    if (!std::isfinite(x + y)) return 0.0;
    const auto i = static_cast<std::size_t>(std::min(last - 1.0, x));
    const auto j = static_cast<std::size_t>(std::min(last - 1.0, y));
    const auto k = j * side_ + i;
    const double u = x - static_cast<double>(i), v = y - static_cast<double>(j);
    return (1 - v) * ((1 - u) * grid_[k] + u * grid_[k + 1]) + v * ((1 - u) * grid_[k + side_] + u * grid_[k + side_ + 1]);
  }
  if (amplitude_ == 0.0) return 0.0;
  double h = -offset_;
  for (const auto& w : waves_) h += w.amp * std::sin(w.kn * north + w.ke * east + w.phase);
  return h;
}

bool radioClear(const Terrain& terrain, const Vec3& a, const Vec3& b, double wavelength) {
  const double d = (b - a).norm();
  const int n = static_cast<int>(std::ceil(d / 10.0));  // a sample every 10 m or less
  for (int k = 1; k < n; ++k) {
    const double s = static_cast<double>(k) / n;
    const Vec3 q = a + s * (b - a);
    const double fresnel = std::sqrt(wavelength * s * (1.0 - s) * d);
    if (-q.z() - terrain.height(q.x(), q.y()) < 0.6 * fresnel) return false;
  }
  return !(terrain.buildings() && terrain.buildings()->between(a, b));
}

bool gnssLineOfSight(const Terrain& terrain, const Vec3& receiver, const Vec3& los, double max_range,
                     double* hit_distance) {
  const double nan = std::numeric_limits<double>::quiet_NaN();
  double best = std::numeric_limits<double>::infinity();
  if (!(max_range > 0.0) || !receiver.allFinite() || !los.allFinite()) {
    if (hit_distance != nullptr) *hit_distance = nan;
    return false;
  }
  if (const Buildings* b = terrain.buildings()) {
    const double d = b->raycast(receiver, los, max_range);
    if (std::isfinite(d)) best = d;
  }
  if (!terrain.flat()) {
    const double limit = std::min(best, max_range);
    const int steps = static_cast<int>(limit / 10.0);
    for (int k = 1; k <= steps; ++k) {
      const double d = 10.0 * k;
      const Vec3 q = receiver + d * los;
      if (!terrain.under(-q.z()) && -q.z() < terrain.height(q.x(), q.y())) {
        best = std::min(best, d);
        break;
      }
    }
  }
  const bool clear = !(best <= max_range);
  if (hit_distance != nullptr) *hit_distance = clear ? nan : best;
  return clear;
}

TerrainPlane Terrain::planeAt(double north, double east, double half_width) const {
  const double w = half_width;
  const double h0 = height(north, east);
  const double hn = height(north + w, east), hs = height(north - w, east);
  const double he = height(north, east + w), hw = height(north, east - w);
  TerrainPlane p;
  p.dn = (hn - hs) / (2.0 * w);
  p.de = (he - hw) / (2.0 * w);
  p.c = h0 - p.dn * north - p.de * east;
  p.misfit = std::sqrt(0.5 * (sq(0.5 * (hn + hs) - h0) + sq(0.5 * (he + hw) - h0)));
  p.shifted = shift_ * std::hypot(p.dn, p.de);
  if (stated_cell_ > 0.0) {
    // How far the ground bends in half a cell. The smooth curve through the posts misses about 0.3 of that.
    const double c = 0.5 * stated_cell_;
    const double n = 0.5 * (height(north + c, east) + height(north - c, east)) - h0, e = 0.5 * (height(north, east + c) + height(north, east - c)) - h0;
    p.between = 0.3 * std::hypot(n, e);
  }
  return p;
}

FollowSurface::FollowSurface(const Terrain& ground, const Vec2& center, double reach, double max_slope)
    : low_(center - Vec2::Constant(reach)), reach_(reach), cell_(std::max(4.0, reach / 128.0)), max_slope_(max_slope),
      n_(static_cast<int>(std::ceil(2.0 * reach / cell_)) + 1) {
  const auto index = [this](int i, int j) { return static_cast<std::size_t>(i) * static_cast<std::size_t>(n_) + static_cast<std::size_t>(j); };
  heights_.resize(static_cast<std::size_t>(n_) * static_cast<std::size_t>(n_));
  for (int i = 0; i < n_; ++i) {
    for (int j = 0; j < n_; ++j) {
      const Vec2 p = low_ + cell_ * Vec2(i, j);
      double top = ground.height(p.x(), p.y());
      // Wide cells: a knoll between the corners counts too.
      if (cell_ > 12.0) {
        for (const auto& [dn, de] : {std::pair{0.5, 0.0}, {-0.5, 0.0}, {0.0, 0.5}, {0.0, -0.5}, {0.5, 0.5}, {0.5, -0.5}, {-0.5, 0.5}, {-0.5, -0.5}})
          top = std::max(top, ground.height(p.x() + dn * cell_, p.y() + de * cell_));
      }
      heights_[index(i, j)] = top;
    }
  }
  // Raise every cell to within the slope of its neighbours: once down the grid and once back up.
  const double side = max_slope * cell_, corner = side * std::sqrt(2.0);
  const auto lift = [&](int i, int j, int di, int dj, double drop) {
    if (i + di < 0 || i + di >= n_ || j + dj < 0 || j + dj >= n_) return;
    heights_[index(i, j)] = std::max(heights_[index(i, j)], heights_[index(i + di, j + dj)] - drop);
  };
  for (const int s : {-1, 1}) {
    for (int a = 0; a < n_; ++a) {
      for (int b = 0; b < n_; ++b) {
        const int i = s < 0 ? a : n_ - 1 - a, j = s < 0 ? b : n_ - 1 - b;
        lift(i, j, s, 0, side);
        lift(i, j, 0, s, side);
        lift(i, j, s, s, corner);
        lift(i, j, s, -s, corner);
      }
    }
  }
}

std::pair<Eigen::Vector2i, Vec2> FollowSurface::cellOf(const Vec2& p) const {
  const Vec2 at = ((p - low_) / cell_).cwiseMax(0.0).cwiseMin(static_cast<double>(n_ - 1));
  const Eigen::Vector2i k = at.cast<int>().cwiseMin(n_ - 2);
  return {k, at - k.cast<double>()};
}

double FollowSurface::height(const Vec2& p) const {
  const auto [k, f] = cellOf(p);
  const int i = k.x(), j = k.y();
  return (1 - f.x()) * ((1 - f.y()) * at(i, j) + f.y() * at(i, j + 1)) + f.x() * ((1 - f.y()) * at(i + 1, j) + f.y() * at(i + 1, j + 1));
}

Vec2 FollowSurface::slope(const Vec2& p) const {
  const double h = 0.5 * cell_;
  return Vec2(height(p + Vec2(h, 0)) - height(p - Vec2(h, 0)), height(p + Vec2(0, h)) - height(p - Vec2(0, h))) / cell_;
}

std::shared_ptr<const Terrain> FollowSurface::flattened(const Buildings* buildings) const {
  auto flat = std::make_shared<Terrain>();
  if (buildings == nullptr) return flat;
  std::vector<Building> list = buildings->list();
  for (Building& b : list) {
    double under = std::numeric_limits<double>::infinity();
    for (const Vec2& corner : b.ring) under = std::min(under, height(corner));
    under -= max_slope_ * 20.0;  // what passes beside it may be over ground this much lower
    b.base -= under;
    b.top -= under;
  }
  flat->setBuildings(std::make_shared<const Buildings>(std::move(list)));
  return flat;
}

TerrainNav::TerrainNav(const Terrain& terrain, int particles, std::uint64_t seed)
    : terrain_(terrain), rng_(seed), particles_(static_cast<std::size_t>(particles)),
      weights_(static_cast<std::size_t>(particles)), scratch_(static_cast<std::size_t>(particles)),
      wrong_(static_cast<std::size_t>(particles)), wrong_scratch_(static_cast<std::size_t>(particles)) {}

void TerrainNav::start(const Vec2& north_east, const Mat2& cov) {
  const Eigen::LLT<Mat2> llt(cov + Mat2::Identity() * 1.0);
  const Mat2 L = llt.matrixL();
  for (auto& p : particles_) p = north_east + L * Vec2(rng_.normal(), rng_.normal());
  std::fill(weights_.begin(), weights_.end(), 1.0 / static_cast<double>(weights_.size()));
  std::fill(wrong_.begin(), wrong_.end(), 0.0);
  wrong_var_ = sq(terrain_.unsure());
  step_ = 0.0;
  active_ = true;
}

void TerrainNav::predict(const Vec2& displacement, double sigma) {
  step_ += displacement.norm();
  for (auto& p : particles_) p += displacement + Vec2(rng_.normal(sigma), rng_.normal(sigma));
}

void TerrainNav::update(double measured_terrain_height, double sigma) {
  // The map's error changes along the way: a first-order Gauss-Markov process, one Kalman filter per particle. The gain
  // is the same for all, and nothing without a stated error.
  const double keep = std::exp(-step_ / terrain_.errorLength()), stated = sq(terrain_.unsure());
  step_ = 0.0;
  double gain = 0.0, spread = sigma;
  if (stated > 0.0) {
    const double var = sq(keep) * wrong_var_ + (1.0 - sq(keep)) * stated;
    spread = std::sqrt(var + sq(sigma));
    gain = var / sq(spread);
    wrong_var_ = (1.0 - gain) * var;
  }
  double total = 0.0;
  for (std::size_t i = 0; i < particles_.size(); ++i) {
    wrong_[i] *= keep;
    const double e = terrain_.height(particles_[i].x(), particles_[i].y()) - wrong_[i] - measured_terrain_height;
    wrong_[i] += gain * e;
    weights_[i] *= std::exp(-0.5 * sq(e / spread)) + 1e-300;
    total += weights_[i];
  }
  for (auto& w : weights_) w /= total;

  // Systematic resampling when the effective sample size drops below half.
  const double ess = 1.0 / std::inner_product(weights_.begin(), weights_.end(), weights_.begin(), 0.0);
  if (ess > 0.5 * static_cast<double>(particles_.size())) return;
  const double n = static_cast<double>(particles_.size());
  double u = rng_.uniform() / n, cumulative = weights_[0];
  std::size_t j = 0;
  for (std::size_t i = 0; i < particles_.size(); ++i, u += 1.0 / n) {
    while (u > cumulative && j + 1 < particles_.size()) cumulative += weights_[++j];
    scratch_[i] = particles_[j];
    wrong_scratch_[i] = wrong_[j];
  }
  particles_.swap(scratch_);
  wrong_.swap(wrong_scratch_);
  std::fill(weights_.begin(), weights_.end(), 1.0 / n);
}

Vec2 TerrainNav::mean() const {
  Vec2 m = Vec2::Zero();
  for (std::size_t i = 0; i < particles_.size(); ++i) m += weights_[i] * particles_[i];
  return m;
}

Mat2 TerrainNav::covariance() const {
  const Vec2 m = mean();
  Mat2 c = Mat2::Zero();
  for (std::size_t i = 0; i < particles_.size(); ++i) c += weights_[i] * (particles_[i] - m) * (particles_[i] - m).transpose();
  return c;
}

bool TerrainNav::converged(double max_sigma) const {
  if (!active_) return false;
  const Eigen::SelfAdjointEigenSolver<Mat2> eig(covariance());
  return std::sqrt(eig.eigenvalues().maxCoeff()) < max_sigma;
}

}  // namespace kestrel
