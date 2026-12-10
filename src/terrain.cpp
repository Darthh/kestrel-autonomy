#include "kestrel/terrain.hpp"

#include <algorithm>
#include <numeric>

namespace kestrel {

Terrain::Terrain(double amplitude, std::uint64_t seed) : amplitude_(amplitude) {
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

double Terrain::height(double north, double east) const {
  double h = -offset_;
  for (const auto& w : waves_) h += w.amp * std::sin(w.kn * north + w.ke * east + w.phase);
  return h;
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
