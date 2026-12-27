#include "kestrel/integrity.hpp"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <limits>

namespace kestrel {

namespace {
constexpr double kReferenceMargin = 2.0;
constexpr double kArbiterWindow = 60.0;  // s
constexpr double kArbiterJump = 12.0;    // m between two fixes, plus 2 m for each second between them
// Of log evidence. On one straight leg a walking fix and a biased camera look alike, so it takes a turn to tell. To
// go on trusting a spoofer is worse than to drop an honest GPS, so clearing GPS takes more.
constexpr double kBlameGps = 8.0, kClearGps = 20.0, kClearGpsLate = 10.0;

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
  // A jump is a glitch, which the innovation gate deals with, and not a way of parting.
  if (!samples_.empty() && (gps_ne - reference_ne - samples_.back().off).norm() > kArbiterJump + 2.0 * (t - samples_.back().t)) return;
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

GpsArbiter::Cause GpsArbiter::judge(double gps_sigma, bool last_chance) const {
  if (samples_.size() < 50) return Cause::Unclear;
  const auto across = [](const Vec2& v) { return Vec2(-v.y(), v.x()); };
  // GPS minus reference is an offset, plus what an honest camera and compass make of the way flown (a small bias,
  // scale and heading error, at their usual size), plus one fault from its onset on. Every part is a number with a
  // Gaussian prior times a known shape, so how well a fault explains the samples has a closed form: its evidence.
  constexpr int kHonest = 6, kAll = kHonest + 2;
  using Rows = Eigen::Matrix<double, 2, kAll>;
  using Square = Eigen::Matrix<double, kAll, kAll>;
  using Column = Eigen::Matrix<double, kAll, 1>;
  const Sample& start = samples_.front();
  struct Fault {
    Cause cause;
    double prior[2];  // 1 sigma of its one or two numbers
  };
  // In order: a walk (m/s), a camera's scale, its bias (m/s) or growing bias (m/s^2), and a heading error (rad) that may grow (rad/s).
  constexpr Fault kFaults[] = {{Cause::Gps, {1.0, 1.0}}, {Cause::Camera, {0.5, 1e-9}}, {Cause::Camera, {1.5, 1.5}}, {Cause::Camera, {0.05, 0.05}}, {Cause::Heading, {0.5, 0.01}}};
  const auto shape = [&](std::size_t fault, const Sample& s, const Sample& s0) {
    const Vec2 moved = s.at - s0.at, along = s.nose - s0.nose;
    Eigen::Matrix2d X = Eigen::Matrix2d::Zero();
    if (fault == 0) X = (s.t - s0.t) * Eigen::Matrix2d::Identity();
    if (fault == 1) X.col(0) = moved.cast<double>();
    if (fault == 2) X << along.cast<double>(), across(along).cast<double>();
    if (fault == 3) {
      const Vec2 grown = s.nose_t - s0.nose_t - s0.t * along;
      X << grown.cast<double>(), across(grown).cast<double>();
    }
    if (fault == 4) X << across(moved).cast<double>(), across(Vec2(s.at_t - s0.at_t - s0.t * moved)).cast<double>();
    return X;
  };
  double evidence[3] = {-std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()};
  for (std::size_t f = 0; f < std::size(kFaults); ++f) {
    Column prior;
    prior << 30.0, 30.0, 0.15, 0.15, 0.03, 0.03, kFaults[f].prior[0], kFaults[f].prior[1];
    for (std::size_t onset = 0; onset + 25 < samples_.size(); onset += 10) {
      Square A = Square::Zero();
      Column b = Column::Zero();
      double sum = 0.0;
      for (std::size_t i = 0; i < samples_.size(); ++i) {
        const Sample& s = samples_[i];
        const Vec2 moved = s.at - start.at, along = s.nose - start.nose;
        Rows X = Rows::Zero();
        X.leftCols<2>().setIdentity();
        X.col(2) = along.cast<double>();
        X.col(3) = across(along).cast<double>();
        X.col(4) = moved.cast<double>();
        X.col(5) = across(moved).cast<double>();
        if (i > onset) X.rightCols<2>() = shape(f, s, samples_[onset]);
        const Eigen::Vector2d y = s.off.cast<double>();
        A += X.transpose() * X;
        b += X.transpose() * y;
        sum += y.squaredNorm();
      }
      // With W the prior variances and v the noise's: |I + W A / v| and the misfit left over, in logarithms.
      const double v = sq(gps_sigma);
      const Square scaled = Square::Identity() + prior.asDiagonal() * A * prior.asDiagonal() / v;
      const Eigen::LDLT<Square> ldlt(scaled);
      const Column c = prior.asDiagonal() * b / v;
      const double log_evidence = -0.5 * (sum / v - c.dot(ldlt.solve(c)) + ldlt.vectorD().array().log().sum());
      double& best = evidence[static_cast<int>(kFaults[f].cause) - 1];
      best = std::max(best, log_evidence);
    }
  }
  const auto of = [&](Cause c) { return evidence[static_cast<int>(c) - 1]; };
  if (of(Cause::Gps) > std::max(of(Cause::Camera), of(Cause::Heading)) + kBlameGps) return Cause::Gps;
  if (std::max(of(Cause::Camera), of(Cause::Heading)) > of(Cause::Gps) + (last_chance ? kClearGpsLate : kClearGps)) return of(Cause::Heading) > of(Cause::Camera) ? Cause::Heading : Cause::Camera;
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

void ScatterMeter::update(const Vec3& reading, double limit) {
  constexpr double kNew = 0.01;  // weight of the newest reading
  if (seen_ < 2) {
    ++seen_;
  } else {
    const Vec3 off = (reading - 2.0 * last_ + before_) / std::sqrt(6.0);  // white noise shows with 1 + 4 + 1 times its variance
    variance_ += kNew * (off.cwiseAbs2() - variance_);
    share_ += kNew * ((off.cwiseAbs().maxCoeff() > limit ? 1.0 : 0.0) - share_);
    noisy_ = share_ > (noisy_ ? 0.02 : 0.07);
  }
  before_ = last_;
  last_ = reading;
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
