#include "kestrel/integrity.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace kestrel {

namespace {
constexpr double kReferenceMargin = 2.0;
constexpr double kArbiterWindow = 60.0;  // s
constexpr double kArbiterMargin = 10.0;  // of twice the log-likelihood: very strong evidence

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
  Sample s{t, gps_ne - reference_ne, reference_ne, Vec2::Zero(), Vec2::Zero(), Vec2::Zero()};
  if (!samples_.empty()) {
    const Sample& last = samples_.back();
    const Vec2 turned = (t - last.t) * Vec2(std::cos(heading), std::sin(heading));
    s.nose = last.nose + turned;
    s.nose_t = last.nose_t + t * turned;
    s.at_t = last.at_t + t * (reference_ne - last.at);
  }
  samples_.push_back(s);
  while (samples_.back().t - samples_.front().t > kArbiterWindow) samples_.pop_front();
}

GpsArbiter::Cause GpsArbiter::judge() const {
  if (samples_.size() < 50) return Cause::Unclear;
  using Columns = Eigen::Matrix2d;
  const auto across = [](const Vec2& v) { return Eigen::Vector2d(-v.y(), v.x()); };
  // How each cause has moved GPS minus reference between two samples: one or two columns, their sizes unknown.
  const auto walk = [](const Sample& s, const Sample& s0) { return Columns((s.t - s0.t) * Columns::Identity()); };
  const auto grown = [](const Vec2& sum_t, const Vec2& sum, double t0) { return Vec2(sum_t - t0 * sum); };
  const auto turned = [&](const Sample& s, const Sample& s0) {
    return (Columns() << across(s.at - s0.at), across(grown(s.at_t - s0.at_t, s.at - s0.at, s0.t))).finished();
  };
  const auto scaled = [](const Sample& s, const Sample& s0) {
    return (Columns() << Vec2(s.at - s0.at).cast<double>(), Eigen::Vector2d::Zero()).finished();
  };
  const auto biased = [&](const Sample& s, const Sample& s0) {
    const Vec2 along = s.nose - s0.nose;
    return (Columns() << along.cast<double>(), across(along)).finished();
  };
  const auto drifting = [&](const Sample& s, const Sample& s0) {
    const Vec2 along = grown(s.nose_t - s0.nose_t, s.nose - s0.nose, s0.t);
    return (Columns() << along.cast<double>(), across(along)).finished();
  };
  // Bayesian information criterion of a cause at the onset that suits it best: an offset, steady until then.
  const auto cost = [&](const auto& cause) {
    double least = std::numeric_limits<double>::infinity();
    for (std::size_t onset = 0; onset + 25 < samples_.size(); onset += 10) {
      Eigen::Matrix4d A = Eigen::Matrix4d::Identity() * 1e-9;  // for a column a cause does not use
      Eigen::Vector4d b = Eigen::Vector4d::Zero();
      double sum = 0.0;
      for (std::size_t i = 0; i < samples_.size(); ++i) {
        Eigen::Matrix<double, 2, 4> X = Eigen::Matrix<double, 2, 4>::Zero();
        X.leftCols<2>().setIdentity();
        if (i > onset) X.rightCols<2>() = cause(samples_[i], samples_[onset]);
        const Eigen::Vector2d y = samples_[i].off.cast<double>();
        A += X.transpose() * X;
        b += X.transpose() * y;
        sum += y.squaredNorm();
      }
      least = std::min(least, sum - b.dot(A.ldlt().solve(b)));
    }
    const double n = 2.0 * static_cast<double>(samples_.size());
    return n * std::log(std::max(least, 1e-3) / n);
  };
  const double gps = cost(walk), heading = cost(turned), camera = std::min({cost(scaled), cost(biased), cost(drifting)});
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
