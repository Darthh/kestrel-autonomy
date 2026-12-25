#include "kestrel/integrity.hpp"

#include <algorithm>
#include <cmath>

namespace kestrel {

namespace {
constexpr double kReferenceMargin = 2.0;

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
