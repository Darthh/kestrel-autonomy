#include "kestrel/yaw_estimator.hpp"

#include <algorithm>
#include <cmath>

namespace kestrel {

namespace nav {

Scalar headingBetween(const Quat& a, const Quat& b) {
  return logRot(a.toRotationMatrix() * b.toRotationMatrix().transpose()).z();
}

Scalar headingSigma(const NavState& x, const MatN& cov) {
  const Vec3 up = x.q.toRotationMatrix().row(2);  // the vertical, in the body frame
  return std::sqrt(up.dot(cov.block<3, 3>(idx::TH, idx::TH) * up));
}

void widenHeading(const NavState& x, MatN& cov, Scalar variance) {
  const Vec3 up = x.q.toRotationMatrix().row(2);
  cov.block<3, 3>(idx::TH, idx::TH) += variance * up * up.transpose();
}

Scalar logLikelihood(const NavFilter& f, const Measurement& m) {
  const Mat3 S = f.cov().block<3, 3>(idx::V, idx::V) + Mat3(m.R);
  return -0.5 * (f.testNis(m) + std::log(S.determinant()));
}

}  // namespace nav

YawEstimator::YawEstimator(const FilterParams& params, const NavState& x0, const MatN& P0) {
  FilterParams p = params;
  p.history = 1;  // GPS velocity is never late here
  for (auto& member : bank_) member = makeFilter("eskf", p, x0, P0);
  spread();
}

void YawEstimator::spread() {
  // From the likeliest member: the others have bent their tilt and biases to fit a wrong heading.
  const NavFilter& best = *bank_[likeliest()];
  const Quat q = best.state().q;
  NavState x = best.state();
  MatN P = best.cov();
  const Vec3 up = q.toRotationMatrix().row(2);
  MatN forget = MatN::Identity();
  forget.block<3, 3>(idx::TH, idx::TH) -= up * up.transpose();
  P = forget * P * forget.transpose();
  nav::widenHeading(x, P, sq(0.5 * kSpacing));
  for (std::size_t i = 0; i < kMembers; ++i) {
    x.q = (expQuat(Vec3(0, 0, static_cast<Scalar>(i) * kSpacing)) * q).normalized();
    bank_[i]->reset(x, P);
    log_weight_[i] = 0;
  }
}

std::size_t YawEstimator::likeliest() const {
  return static_cast<std::size_t>(std::max_element(log_weight_.begin(), log_weight_.end()) - log_weight_.begin());
}

void YawEstimator::predict(const Vec3& accel, const Vec3& gyro, Scalar dt) {
  for (auto& member : bank_) member->predict(accel, gyro, dt);
  age_ += dt;
}

Scalar YawEstimator::update(const Measurement& m) {
  Scalar before = 0, after = 0;
  for (std::size_t i = 0; i < kMembers; ++i) {
    before += std::exp(log_weight_[i]);
    log_weight_[i] += nav::logLikelihood(*bank_[i], m);
    // A member that refused what it did not expect would never learn better, and all of them can be surprised at once.
    Measurement doubted = m;
    for (int k = 0; k < 20 && !bank_[i]->update(doubted); ++k) doubted.R *= 2.0;
  }
  const Scalar best = *std::max_element(log_weight_.begin(), log_weight_.end());
  for (Scalar& w : log_weight_) after += std::exp(w -= best);
  // Hovering tells nothing, but the noise of the two sensors matches some heading by chance, and in
  // time the bank would believe it: 12 degrees 1-sigma after 10 minutes, and wrong. So a heading that
  // is not found soon is looked for afresh. A departure settles it in a second or two.
  if (age_ > kPatience) {
    age_ = 0;
    if (solution().sigma > kFound) spread();
  }
  return best + std::log(after / before);
}

YawEstimator::Solution YawEstimator::solution() const {
  const std::size_t best = likeliest();
  Solution s{bank_[best]->state(), bank_[best]->cov(), 0};
  const Scalar own = sq(nav::headingSigma(s.x, s.P));
  Scalar sum = 0, variance = 0;
  for (std::size_t i = 0; i < kMembers; ++i) {
    const Scalar w = std::exp(log_weight_[i]);
    const NavFilter& f = *bank_[i];
    sum += w;
    variance += w * (sq(nav::headingSigma(f.state(), f.cov())) + sq(nav::headingBetween(f.state().q, s.x.q)));
  }
  variance /= sum;
  nav::widenHeading(s.x, s.P, std::max(Scalar(0), variance - own));
  s.sigma = nav::headingSigma(s.x, s.P);
  return s;
}

}  // namespace kestrel
