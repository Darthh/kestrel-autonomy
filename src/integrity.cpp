#include "kestrel/integrity.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace kestrel {

namespace {
constexpr double kReferenceMargin = 2.0;
constexpr double kArbiterWindow = 60.0;  // s
constexpr double kArbiterMargin = 10.0;  // of the information criterion: very strong evidence

// Integrity margin: the reference's stated covariance is doubled, because a GPS-free
// solution is occasionally overconfident in the tail and a false alarm costs GPS for the rest of the flight.
Mat2 innovationCov(double gps_sigma, const Mat2& reference_cov) {
  return kReferenceMargin * reference_cov + Mat2::Identity() * sq(gps_sigma);
}
}  // namespace

bool SpoofMonitor::update(const Vec2& gps_ne, double gps_sigma, const Vec2& reference_ne, const Mat2& reference_cov) {
  const Vec2 d = gps_ne - reference_ne;
  const double q = d.dot(innovationCov(gps_sigma, reference_cov).inverse() * d);
  s_ = std::max(0.0, s_ + q - k_);
  if (s_ > h_) alarmed_ = true;
  return alarmed_;
}

double SpoofMonitor::blindSpot(double gps_sigma, const Mat2& reference_cov) const {
  const Mat2 S = innovationCov(gps_sigma, reference_cov);
  const double mean = 0.5 * S.trace();
  return std::sqrt(k_ * (mean + std::sqrt(std::max(0.0, sq(mean) - S.determinant()))));  // of the larger eigenvalue
}

void GpsArbiter::add(double t, const Vec2& gps_ne, const Vec2& reference_ne, double heading) {
  Vec2 nose = Vec2::Zero();
  if (!samples_.empty()) nose = samples_.back().nose + (t - samples_.back().t) * Vec2(std::cos(heading), std::sin(heading));
  samples_.push_back({t, gps_ne - reference_ne, reference_ne, nose});
  while (samples_.back().t - samples_.front().t > kArbiterWindow) samples_.pop_front();
}

GpsArbiter::Cause GpsArbiter::judge() const {
  if (samples_.size() < 50) return Cause::Unclear;
  const auto turned = [](const Vec2& v) { return Vec2(-v.y(), v.x()); };
  // Misfit of one cause: an offset (2 numbers) that is steady until `onset`, then grows along the cause's own columns.
  const auto misfit = [&](Cause cause, int columns, std::size_t onset) {
    Eigen::Matrix4d A = Eigen::Matrix4d::Zero();
    Eigen::Vector4d b = Eigen::Vector4d::Zero();
    double sum = 0.0;
    const Sample& s0 = samples_[onset];
    for (std::size_t i = 0; i < samples_.size(); ++i) {
      const Sample& s = samples_[i];
      Eigen::Matrix<double, 2, 4> X = Eigen::Matrix<double, 2, 4>::Zero();
      X.leftCols<2>().setIdentity();
      if (i > onset) {
        const Vec2 moved = s.at - s0.at, along = s.nose - s0.nose;
        if (cause == Cause::Gps) X.rightCols<2>() = (s.t - s0.t) * Eigen::Matrix2d::Identity();
        if (cause == Cause::Heading) X.col(2) = turned(moved).cast<double>();
        if (cause == Cause::Camera && columns == 1) X.col(2) = moved.cast<double>();
        if (cause == Cause::Camera && columns == 2) X.col(2) = along.cast<double>(), X.col(3) = turned(along).cast<double>();
      }
      const Eigen::Vector2d y = s.off.cast<double>();
      A += X.transpose() * X;
      b += X.transpose() * y;
      sum += y.squaredNorm();
    }
    A.diagonal().array() += 1e-6;  // unused columns
    return sum - b.dot(A.ldlt().solve(b));
  };
  const double n = 2.0 * static_cast<double>(samples_.size());
  const auto cost = [&](Cause cause, int columns) {  // Bayesian information criterion, at its best onset
    double best = std::numeric_limits<double>::infinity();
    for (std::size_t onset = 0; onset + 25 < samples_.size(); onset += 10) best = std::min(best, misfit(cause, columns, onset));
    return n * std::log(std::max(best, 1e-3) / n) + columns * std::log(n);
  };
  const double gps = cost(Cause::Gps, 2), heading = cost(Cause::Heading, 1);
  const double camera = std::min(cost(Cause::Camera, 1), cost(Cause::Camera, 2));
  if (gps + kArbiterMargin < std::min(heading, camera)) return Cause::Gps;
  if (std::min(heading, camera) + kArbiterMargin < gps) return heading < camera ? Cause::Heading : Cause::Camera;
  return Cause::Unclear;
}

bool SensorHealth::record(bool passed_gate) {
  window_[next_] = !passed_gate;
  next_ = (next_ + 1) % kWindow;
  count_ = std::min(count_ + 1, kWindow);
  const int rejected = rejects();
  const bool was = healthy_;
  if (healthy_ && rejected >= max_rejects_) healthy_ = false;
  // Re-admit only after a full window of passing innovations.
  if (!healthy_ && count_ == kWindow && rejected == 0) healthy_ = true;
  return healthy_ != was;
}

int SensorHealth::rejects() const {
  return static_cast<int>(std::count(window_.begin(), window_.begin() + static_cast<long>(count_), true));
}

bool StuckDetector::update(const Vec3& reading) {
  bool stuck = false;
  axis_ = -1;
  for (int i = 0; i < 3; ++i) {
    const auto axis = static_cast<std::size_t>(i);
    repeats_[axis] = reading(i) == last_(i) ? repeats_[axis] + 1 : 0;
    if (!stuck && repeats_[axis] + 1 >= samples_) {  // the same value `samples` readings in a row
      stuck = true;
      axis_ = i;
    }
  }
  last_ = reading;
  return stuck;
}

}  // namespace kestrel
