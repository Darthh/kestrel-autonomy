#include "kestrel/ship.hpp"

#include <algorithm>
#include <cmath>

#include "kestrel/rng.hpp"

namespace kestrel {
namespace {

constexpr double kMinPeriod = 6.0, kMaxPeriod = 14.0;  // s, the wave band
constexpr double kHistory = 120.0;  // s of broadcasts the predictor fits
constexpr double kMinHistory = 40.0;
constexpr double kStep = 0.5;       // s between the samples it fits
constexpr double kRidge = 1e-6;     // keeps the fit well posed on a calm deck

double bandOmega(double u) { return 2.0 * kPi / (kMaxPeriod - u * (kMaxPeriod - kMinPeriod)); }

}  // namespace

Ship::Ship(const Vec2& start, double speed, double heading_deg, double sea_state, std::uint64_t seed,
           double turn_rate_deg_s)
    : start_(start), speed_(speed), heading_rad_(heading_deg * kPi / 180.0),
      turn_rate_rad_s_(turn_rate_deg_s * kPi / 180.0) {
  velocity_ = speed_ * Vec2(std::cos(heading_rad_), std::sin(heading_rad_));
  Rng rng(seed);
  // 1-sigma heave 0.15 m, roll 1 degree and pitch 0.4 degree per step of sea state.
  const auto fill = [&](std::array<Wave, kWaves>& waves, double sigma) {
    double var = 0.0;
    for (Wave& w : waves) {
      w = {bandOmega(rng.uniform()), 2.0 * kPi * rng.uniform(), 0.5 + rng.uniform()};
      var += 0.5 * sq(w.amp);
    }
    for (Wave& w : waves) w.amp *= var > 0.0 ? sigma / std::sqrt(var) : 0.0;
  };
  fill(heave_, 0.15 * sea_state);
  fill(roll_, 1.0 * kPi / 180.0 * sea_state);
  fill(pitch_, 0.4 * kPi / 180.0 * sea_state);
}

DeckState Ship::at(double t) const {
  DeckState d;
  d.t = t;
  if (std::abs(turn_rate_rad_s_) < 1e-12) {
    d.position = start_ + velocity_ * t;
    d.velocity = velocity_;
  } else {
    const double h = heading_rad_ + turn_rate_rad_s_ * t;
    const double r = speed_ / turn_rate_rad_s_;
    d.position = start_ + r * Vec2(std::sin(h) - std::sin(heading_rad_), -std::cos(h) + std::cos(heading_rad_));
    d.velocity = speed_ * Vec2(std::cos(h), std::sin(h));
  }
  for (int i = 0; i < kWaves; ++i) {
    const auto k = static_cast<std::size_t>(i);
    d.heave += heave_[k].amp * std::sin(heave_[k].omega * t + heave_[k].phase);
    d.heave_rate += heave_[k].amp * heave_[k].omega * std::cos(heave_[k].omega * t + heave_[k].phase);
    d.roll += roll_[k].amp * std::sin(roll_[k].omega * t + roll_[k].phase);
    d.pitch += pitch_[k].amp * std::sin(pitch_[k].omega * t + pitch_[k].phase);
  }
  return d;
}

void DeckPredictor::add(const DeckState& s) {
  if (!history_.empty() && s.t < history_.back().t + kStep - 1e-9) return;
  history_.push_back({s.t, s.roll, s.pitch, s.heave_rate});
  while (history_.size() > static_cast<std::size_t>(kHistory / kStep)) history_.pop_front();
}

bool DeckPredictor::ready() const { return history_.size() >= static_cast<std::size_t>(kMinHistory / kStep); }

DeckPredictor::Motion DeckPredictor::worstAhead(double t, double horizon) const {
  Motion m;
  if (!ready()) return m;
  const auto channel = [&](double Sample::*field) {
    std::vector<double> x;
    x.reserve(history_.size());
    for (const Sample& s : history_) x.push_back(s.*field);
    // Least-squares AR fit: x[i] = sum_k a_k x[i-1-k].
    Eigen::Matrix<double, kOrder, kOrder> A = Eigen::Matrix<double, kOrder, kOrder>::Identity() * kRidge;
    Coeffs b = Coeffs::Zero();
    for (std::size_t i = kOrder; i < x.size(); ++i) {
      Coeffs phi;
      for (int k = 0; k < kOrder; ++k) phi(k) = x[i - 1 - static_cast<std::size_t>(k)];
      A += phi * phi.transpose();
      b += phi * x[i];
    }
    const Coeffs a = A.ldlt().solve(b);
    // Run the model forward to cover [t, t + horizon]; keep the largest magnitude in that span.
    const double last = history_.back().t;
    const int steps = static_cast<int>(std::ceil((t + horizon - last) / kStep));
    double worst = 0.0;
    for (int n = 1; n <= steps; ++n) {
      double next = 0.0;
      for (int k = 0; k < kOrder; ++k) next += a(k) * x[x.size() - 1 - static_cast<std::size_t>(k)];
      x.push_back(next);
      if (last + n * kStep >= t - 1e-9) worst = std::max(worst, std::abs(next));
    }
    return worst;
  };
  m.roll = channel(&Sample::roll);
  m.pitch = channel(&Sample::pitch);
  m.heave_rate = channel(&Sample::heave_rate);
  return m;
}

}  // namespace kestrel
