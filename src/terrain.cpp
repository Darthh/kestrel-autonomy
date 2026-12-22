#include "kestrel/terrain.hpp"

#include <algorithm>
#include <numeric>
#include <stdexcept>

namespace kestrel {

Terrain::Terrain(double amplitude, std::uint64_t seed, const std::vector<double>& grid, double step)
    : amplitude_(amplitude), grid_(grid), step_(step) {
  if (!grid_.empty()) {
    if (grid_.size() != 65 * 65 || !(step_ > 0.0)) throw std::invalid_argument("invalid terrain grid");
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
}

double Terrain::surface(double north, double east) const {
  const double ground = height(north, east);
  return buildings_ ? std::max(ground, buildings_->roof(north, east)) : ground;
}

double Terrain::height(double north, double east) const {
  if (!grid_.empty()) {
    // Clamp off-map samples at the border. Never extrapolate a mountain slope.
    const double x = std::clamp(32.0 + east / step_, 0.0, 64.0);
    const double y = std::clamp(32.0 + north / step_, 0.0, 64.0);
    if (!std::isfinite(x + y)) return 0.0;
    const auto i = static_cast<std::size_t>(std::min(63.0, x));
    const auto j = static_cast<std::size_t>(std::min(63.0, y));
    const auto k = j * 65 + i;
    const double u = x - static_cast<double>(i), v = y - static_cast<double>(j);
    return (1 - v) * ((1 - u) * grid_[k] + u * grid_[k + 1]) + v * ((1 - u) * grid_[k + 65] + u * grid_[k + 66]);
  }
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
  return p;
}

TerrainNav::TerrainNav(const Terrain& terrain, int particles, std::uint64_t seed)
    : terrain_(terrain), rng_(seed), particles_(static_cast<std::size_t>(particles)),
      weights_(static_cast<std::size_t>(particles)), scratch_(static_cast<std::size_t>(particles)) {}

void TerrainNav::start(const Vec2& north_east, const Mat2& cov) {
  const Eigen::LLT<Mat2> llt(cov + Mat2::Identity() * 1.0);
  const Mat2 L = llt.matrixL();
  for (auto& p : particles_) p = north_east + L * Vec2(rng_.normal(), rng_.normal());
  std::fill(weights_.begin(), weights_.end(), 1.0 / static_cast<double>(weights_.size()));
  active_ = true;
}

void TerrainNav::predict(const Vec2& displacement, double sigma) {
  for (auto& p : particles_) p += displacement + Vec2(rng_.normal(sigma), rng_.normal(sigma));
}

void TerrainNav::update(double measured_terrain_height, double sigma) {
  double total = 0.0;
  for (std::size_t i = 0; i < particles_.size(); ++i) {
    const double e = terrain_.height(particles_[i].x(), particles_[i].y()) - measured_terrain_height;
    weights_[i] *= std::exp(-0.5 * sq(e / sigma)) + 1e-300;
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
  }
  particles_.swap(scratch_);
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
