#include "kestrel/nav_filter.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <utility>

namespace kestrel {

// ---------- NavFilter: history and delayed measurements ----------

NavFilter::NavFilter(const FilterParams& params, const NavState& x0, const MatN& P0)
    : params_(params), x_(x0), P_(P0), ring_(static_cast<std::size_t>(std::max(1, params.history))),
      updates_(1 + std::max<std::size_t>(12, 6 * ring_.size()) + static_cast<std::size_t>(std::max(0, params.peer_ranges))) {
  for (std::size_t i = 1; i + 1 < updates_.size(); ++i) updates_[i].next = i + 1;
}

void NavFilter::recycle(Step& step) {
  if (!step.first) return;
  updates_[step.last].next = free_;
  free_ = step.first;
  step.first = step.last = 0;
}

void NavFilter::remember(Step& step, const Measurement& m) {
  const auto slot = free_;
  Update& update = updates_[slot];
  free_ = update.next;
  update.next = 0;
  update.measurement = m;
  update.measurement.delay_steps = 0;
  if (step.last) updates_[step.last].next = slot;
  else step.first = slot;
  step.last = slot;
}

bool NavFilter::accept(Scalar nis, int dim) {
  last_nis_ = nis;
  return nis <= nav::gate(dim);  // also rejects NaN
}

void NavFilter::predict(const Vec3& accel, const Vec3& gyro, Scalar dt) {
  Step& step = ring_[next_];
  step.x = x_;
  step.P = P_;
  step.accel = accel;
  step.gyro = gyro;
  step.dt = dt;
  recycle(step);
  if (!clock_ring_.empty()) clock_ring_[next_] = {c_, Pcc_, Pxc_, GnssEpoch{}};
  if (!map_ring_.empty()) map_ring_[next_] = map_;
  next_ = (next_ + 1) % ring_.size();
  size_ = std::min(size_ + 1, ring_.size());
  advance(accel, gyro, dt);
}

void NavFilter::advance(const Vec3& accel, const Vec3& gyro, Scalar dt) {
  if (!clock_ring_.empty()) {
    const MatN F = nav::denseTransition(nav::transition(x_, accel, gyro, dt, params_));
    Mat2 phi;
    phi << 1, dt, 0, 1;
    Pxc_ = F * Pxc_ * phi.transpose();
    c_.x() += c_.y() * dt;
    Pcc_ = phi * Pcc_ * phi.transpose();
    Pcc_(0, 0) += sq(bias_rw_) * dt;
    Pcc_(1, 1) += sq(drift_rw_) * dt;
  }
  if (!map_ring_.empty()) {
    // It changes with the way flown, not with time.
    const Scalar keep = std::exp(-x_.v.head<2>().norm() * dt / map_length_);
    map_.cross = keep * (nav::denseTransition(nav::transition(x_, accel, gyro, dt, params_)) * map_.cross);
    map_.error *= keep;
    map_.var = sq(keep) * map_.var + (1 - sq(keep)) * sq(map_sigma_);
  }
  propagate(accel, gyro, dt);
}

bool NavFilter::apply(const Measurement& m) {
  if (!map_ring_.empty()) {
    if (m.sensor == Sensor::TerrainHeight || m.sensor == Sensor::Lidar) return fuseHeight(m);
    // As for the clock below: not measured, but it moves with the errors it is correlated with.
    const MeasJac H = nav::jacobian(m.sensor, x_, params_, m.anchor, m.axis);
    const MeasVec r = nav::residual(m.sensor, m.z, nav::predict(m.sensor, x_, params_, m.anchor, m.axis));
    const GainMat PHt = P_ * H.transpose();
    const MeasMat S = H * PHt + m.R;
    const Eigen::Matrix<Scalar, 1, Eigen::Dynamic, Eigen::RowMajor, 1, kMaxMeas> gain = map_.cross.transpose() * H.transpose() * S.inverse();
    if (!correct(m)) return false;
    map_.error += gain.dot(r);
    map_.var -= (gain * S * gain.transpose())(0, 0);
    map_.cross -= PHt * gain.transpose();
    return true;
  }
  if (clock_ring_.empty()) return correct(m);
  // The clock is not measured, but it moves with the navigation error it is correlated with:
  // its gain is Pcx H' S^-1, and the cross-covariance loses K S Kc'.
  const MeasJac H = nav::jacobian(m.sensor, x_, params_, m.anchor, m.axis);
  const MeasVec r = nav::residual(m.sensor, m.z, nav::predict(m.sensor, x_, params_, m.anchor, m.axis));
  const GainMat PHt = P_ * H.transpose();
  const MeasMat S = H * PHt + m.R;
  const Eigen::Matrix<Scalar, 2, Eigen::Dynamic, 0, 2, kMaxMeas> Kc = Pxc_.transpose() * H.transpose() * S.inverse();
  if (!correct(m)) return false;
  c_ += Kc * r;
  Pcc_ -= Kc * S * Kc.transpose();
  Pcc_ = 0.5 * (Pcc_ + Pcc_.transpose());
  Pxc_ -= PHt * Kc.transpose();
  return true;
}

void NavFilter::enableMapError(Scalar sigma, Scalar length) {
  if (!clock_ring_.empty()) throw std::logic_error("a map's error and tightly coupled GNSS cannot be estimated together");
  map_sigma_ = sigma;
  map_length_ = length;
  map_ = {0, sq(sigma), VecN::Zero()};
  map_ring_.assign(ring_.size(), map_);
}

bool NavFilter::fuseHeight(const Measurement& m) {
  const VecN h = nav::jacobian(m.sensor, x_, params_, m.anchor, m.axis).transpose();
  // A map that is too high by e predicts a height above ground that is too small by e, and a slanted beam by e over its slope.
  const Scalar on_map = m.sensor == Sensor::Lidar ? -h(idx::P + 2) : Scalar(1);
  const VecN PHt = P_ * h + on_map * map_.cross;
  const Scalar mHt = map_.cross.dot(h) + on_map * map_.var;
  const Scalar S = h.dot(PHt) + on_map * mHt + m.R(0, 0);
  const Scalar r = nav::residual(m.sensor, m.z, nav::predict(m.sensor, x_, params_, m.anchor, m.axis))(0) - on_map * map_.error;
  if (!(S > 0) || !accept(r * r / S, 1)) return false;
  x_ = nav::boxPlus(x_, PHt * (r / S));
  P_ -= PHt * PHt.transpose() / S;
  P_ = 0.5 * (P_ + P_.transpose()).eval();
  map_.error += mHt * r / S;
  map_.var -= mHt * mHt / S;
  map_.cross -= PHt * (mHt / S);
  return true;
}

void NavFilter::enableClock(Scalar bias_sigma, Scalar drift_sigma, Scalar bias_rw, Scalar drift_rw) {
  c_.setZero();
  Pcc_ = Vec2(sq(bias_sigma), sq(drift_sigma)).asDiagonal();
  Pxc_.setZero();
  bias_rw_ = bias_rw;
  drift_rw_ = drift_rw;
  clock_ring_.assign(ring_.size(), ClockStep{c_, Pcc_, Pxc_, GnssEpoch{}});
}

namespace {

constexpr int kAug = kNavDim + 2;  // navigation errors, then clock bias and drift
using VecA = Eigen::Matrix<Scalar, kAug, 1>;
using MatA = Eigen::Matrix<Scalar, kAug, kAug>;
using RangeJac = Eigen::Matrix<Scalar, Eigen::Dynamic, kAug, 0, GnssEpoch::kMaxSats, kAug>;
using RangeVec = Eigen::Matrix<Scalar, Eigen::Dynamic, 1, 0, GnssEpoch::kMaxSats, 1>;
using RangeMat = Eigen::Matrix<Scalar, Eigen::Dynamic, Eigen::Dynamic, 0, GnssEpoch::kMaxSats, GnssEpoch::kMaxSats>;

VecA rangeRow(const Vec3& los) {
  VecA h = VecA::Zero();
  h.segment<3>(idx::P) = -los;
  h(kNavDim) = 1;
  return h;
}

VecA rateRow(const Vec3& los) {
  VecA h = VecA::Zero();
  h.segment<3>(idx::V) = -los;
  h(kNavDim + 1) = 1;
  return h;
}

// Innovation chi-square of the ranges whose `use` flag is set.
Scalar rangeTest(const GnssEpoch& e, const std::array<bool, GnssEpoch::kMaxSats>& use, const NavState& x, const Vec2& c,
                 const MatA& A, int& used) {
  used = 0;
  for (int i = 0; i < e.count; ++i) used += use[static_cast<std::size_t>(i)] ? 1 : 0;
  if (used == 0) return 0;
  RangeJac H(used, kAug);
  RangeVec r(used);
  RangeMat R = RangeMat::Zero(used, used);
  for (int i = 0, k = 0; i < e.count; ++i) {
    const auto s = static_cast<std::size_t>(i);
    if (!use[s]) continue;
    H.row(k) = rangeRow(e.los[s]).transpose();
    r(k) = e.range[s] - (-e.los[s].dot(x.p) + c.x());
    R(k, k) = sq(e.range_sigma[s]);
    ++k;
  }
  const RangeMat S = H * A * H.transpose() + R;
  return r.dot(S.ldlt().solve(r));
}

}  // namespace

GnssCheck NavFilter::updateGnss(GnssEpoch epoch, int hold_out, bool raim) {
  GnssCheck check;
  if (clock_ring_.empty()) return check;
  MatA A;
  A << P_, Pxc_, Pxc_.transpose(), Pcc_;
  std::array<bool, GnssEpoch::kMaxSats> use{};
  int held = -1;
  for (int i = 0; i < epoch.count; ++i) {
    use[static_cast<std::size_t>(i)] = epoch.prn[static_cast<std::size_t>(i)] != hold_out;
    if (!use[static_cast<std::size_t>(i)]) held = i;
  }
  int used = 0;
  check.test = rangeTest(epoch, use, x_, c_, A, used);
  check.threshold = nav::faultGate(used);
  check.ok = !raim || check.test <= check.threshold;
  if (!check.ok && used >= 3) {  // fault exclusion: the one satellite whose removal passes best
    Scalar best = std::numeric_limits<Scalar>::infinity();
    for (int i = 0; i < epoch.count; ++i) {
      const auto s = static_cast<std::size_t>(i);
      if (!use[s]) continue;
      use[s] = false;
      int n = 0;
      const Scalar test = rangeTest(epoch, use, x_, c_, A, n);
      use[s] = true;
      if (test <= nav::faultGate(n) && test / nav::faultGate(n) < best) {
        best = test / nav::faultGate(n);
        held = i;
        check.test = test;
        check.threshold = nav::faultGate(n);
      }
    }
    if (std::isfinite(best)) {
      check.ok = true;
      check.excluded_prn = epoch.prn[static_cast<std::size_t>(held)];
      use[static_cast<std::size_t>(held)] = false;
    }
  } else if (held >= 0) {
    check.excluded_prn = hold_out;
  }
  if (held >= 0 && check.excluded_prn >= 0) {  // that satellite's own innovation, against the prediction
    std::array<bool, GnssEpoch::kMaxSats> only{};
    only[static_cast<std::size_t>(held)] = true;
    int one = 0;
    check.held_out_nis = rangeTest(epoch, only, x_, c_, A, one);
  }
  if (!check.ok) return check;
  GnssEpoch kept;  // the satellites used, as replay will need them
  for (int i = 0; i < epoch.count; ++i) {
    const auto s = static_cast<std::size_t>(i);
    if (!use[s]) continue;
    const auto k = static_cast<std::size_t>(kept.count++);
    kept.prn[k] = epoch.prn[s], kept.los[k] = epoch.los[s];
    kept.range[k] = epoch.range[s], kept.range_sigma[k] = epoch.range_sigma[s];
    kept.rate[k] = epoch.rate[s], kept.rate_sigma[k] = epoch.rate_sigma[s];
  }
  check.used = kept.count;
  fuseEpoch(kept);
  if (size_ > 0) clock_ring_[(next_ + ring_.size() - 1) % ring_.size()].epoch = std::move(kept);  // for replay
  return check;
}

void NavFilter::fuseEpoch(const GnssEpoch& e) {
  // Linear in the errors, so the ranges and rates go in one at a time about the same estimate.
  MatA A;
  A << P_, Pxc_, Pxc_.transpose(), Pcc_;
  VecA d = VecA::Zero();
  const auto scalar = [&](const VecA& h, Scalar residual, Scalar var, bool gated) {
    const Scalar r = residual - h.dot(d);
    const VecA PHt = A * h;
    const Scalar S = h.dot(PHt) + var;
    if (!(S > 0) || (gated && !(r * r / S <= nav::gate(1)))) return;
    d += PHt * (r / S);
    A -= PHt * PHt.transpose() / S;
  };
  for (int i = 0; i < e.count; ++i) {
    const auto s = static_cast<std::size_t>(i);
    scalar(rangeRow(e.los[s]), e.range[s] - (-e.los[s].dot(x_.p) + c_.x()), sq(e.range_sigma[s]), false);
    if (e.rate_sigma[s] > 0) scalar(rateRow(e.los[s]), e.rate[s] - (-e.los[s].dot(x_.v) + c_.y()), sq(e.rate_sigma[s]), true);
  }
  x_ = nav::boxPlus(x_, d.head<kNavDim>());
  c_ += d.tail<2>();
  A = 0.5 * (A + A.transpose());
  P_ = A.topLeftCorner<kNavDim, kNavDim>();
  Pxc_ = A.topRightCorner<kNavDim, 2>();
  Pcc_ = A.bottomRightCorner<2, 2>();
}

bool NavFilter::update(const Measurement& m) {
  const std::size_t cap = ring_.size();
  const auto delay = static_cast<std::size_t>(std::max(0, m.delay_steps));
  if (delay > size_ || (delay < size_ && !free_)) return false;
  std::size_t i = (next_ + cap - delay) % cap;
  Step* before = delay < size_ ? &ring_[(i + cap - 1) % cap] : nullptr;
  if (!delay) {
    if (!apply(m)) return false;
    if (before) remember(*before, m);
    return true;
  }

  // Rewind to the state at the time the measurement was taken, apply it, replay forward.
  const auto current = x_;
  const auto covariance = P_;
  const auto clock = c_;
  const auto clock_cov = Pcc_;
  const auto cross_cov = Pxc_;
  const auto map = map_;
  x_ = ring_[i].x;
  P_ = ring_[i].P;
  if (!clock_ring_.empty()) c_ = clock_ring_[i].c, Pcc_ = clock_ring_[i].Pcc, Pxc_ = clock_ring_[i].Pxc;
  if (!map_ring_.empty()) map_ = map_ring_[i];
  if (!apply(m)) {
    x_ = current;
    P_ = covariance;
    c_ = clock;
    Pcc_ = clock_cov;
    Pxc_ = cross_cov;
    map_ = map;
    return false;
  }
  if (before) remember(*before, m);
  const Scalar nis = last_nis_;
  for (std::size_t j = 0; j < delay; ++j, i = (i + 1) % cap) {
    Step& step = ring_[i];
    step.x = x_;
    step.P = P_;
    if (!clock_ring_.empty()) {
      ClockStep& cs = clock_ring_[i];
      cs.c = c_, cs.Pcc = Pcc_, cs.Pxc = Pxc_;
    }
    if (!map_ring_.empty()) map_ring_[i] = map_;
    advance(step.accel, step.gyro, step.dt);
    for (auto k = step.first; k; k = updates_[k].next) apply(updates_[k].measurement);
    if (!clock_ring_.empty() && clock_ring_[i].epoch.count > 0) fuseEpoch(clock_ring_[i].epoch);
  }
  last_nis_ = nis;
  return true;
}

void NavFilter::degradeGyroAxis(int axis, Scalar rate_sigma) {
  params_.gyro_extra_noise(axis) = rate_sigma;
  VecN sigma = VecN::Zero();
  sigma(idx::TH + axis) = rate_sigma;
  sigma(idx::BG + axis) = 0.01;
  widen(sigma);
}

void NavFilter::degradeImu(Scalar accel_sigma, Scalar rate_sigma) {
  params_.accel_extra_noise = accel_sigma;
  params_.gyro_extra_noise.setConstant(rate_sigma);
  VecN sigma = VecN::Zero();
  sigma.segment<3>(idx::P).setConstant(5.0);
  sigma.segment<3>(idx::V).setConstant(3.0);
  sigma.segment<3>(idx::TH).setConstant(0.3);
  sigma.segment<3>(idx::BA).setConstant(0.3);
  sigma.segment<3>(idx::BG).setConstant(0.03);
  widen(sigma);
}

void NavFilter::doubtMotion(Scalar position_sigma, Scalar velocity_sigma) {
  VecN sigma = VecN::Zero();
  sigma.segment<3>(idx::P).setConstant(position_sigma);
  sigma.segment<3>(idx::V).setConstant(velocity_sigma);
  widen(sigma);
}

void NavFilter::doubtHeading(Scalar sigma) {
  const Vec3 up = x_.q.toRotationMatrix().transpose().col(2);  // the vertical, in the body frame the attitude error lives in
  const Mat3 more = sq(sigma) * up * up.transpose();
  P_.block<3, 3>(idx::TH, idx::TH) += more;
  for (Step& step : ring_) step.P.block<3, 3>(idx::TH, idx::TH) += more;
}

void NavFilter::widen(const VecN& sigma) {
  P_.diagonal() += sigma.cwiseAbs2();
  for (Step& step : ring_) step.P.diagonal() += sigma.cwiseAbs2();
}

void NavFilter::reset(const NavState& x, const MatN& P) {
  for (auto& step : ring_) recycle(step);
  x_ = x;
  P_ = P;
  Pxc_.setZero();  // the new estimate owes nothing to the clock
  map_ = {0, sq(map_sigma_), VecN::Zero()};
  next_ = 0;
  size_ = 0;
}

// ---------- ESKF ----------

void Eskf::propagate(const Vec3& accel, const Vec3& gyro, Scalar dt) {
  const Transition t = nav::transition(x_, accel, gyro, dt, params_);
  nav::propagate(x_, accel, gyro, dt, params_);
  nav::propagateCovariance(t, P_, nav::processNoise(dt, params_));
}

namespace {

// NIS of a linearised update. It does not depend on the error coordinates, so the IEKF shares it.
Scalar linearNis(const Measurement& m, const NavState& x, const MatN& P, const FilterParams& params) {
  const MeasJac H = nav::jacobian(m.sensor, x, params, m.anchor, m.axis);
  const MeasVec r = nav::residual(m.sensor, m.z, nav::predict(m.sensor, x, params, m.anchor, m.axis));
  const MeasMat S = H * P * H.transpose() + m.R;
  return r.dot(S.inverse() * r);
}

// Joseph form, expanded: (I-KH)P(I-KH)' + KRK' = P - K PHt' - PHt K' + K S K'. With A = PHt - K S / 2
// that is P - (K A' + A K'): one product of 21 x m by m x 21, and an exactly symmetric result.
void josephUpdate(MatN& P, const GainMat& K, const GainMat& PHt, const MeasMat& S) {
  // Lazy products: these are too small for Eigen's blocked product to pay.
  const GainMat A = PHt - 0.5 * K.lazyProduct(S);
  const MatN KA = K.lazyProduct(A.transpose());
  P = (0.5 * (P + P.transpose()) - (KA + KA.transpose())).eval();
}

}  // namespace

Scalar Eskf::testNis(const Measurement& m) const { return linearNis(m, x_, P_, params_); }

bool Eskf::correct(const Measurement& m) {
  MeasJac H = nav::jacobian(m.sensor, x_, params_, m.anchor, m.axis);
  MeasVec r = nav::residual(m.sensor, m.z, nav::predict(m.sensor, x_, params_, m.anchor, m.axis));
  GainMat PHt = P_ * H.transpose();
  MeasMat S = H * PHt + m.R;
  MeasMat S_inv = S.inverse();
  if (!accept(r.dot(S_inv * r), static_cast<int>(m.z.size()))) return false;

  GainMat K = PHt * S_inv;
  VecN dx = K * r;
  // Iterated update: re-linearise at the new estimate and solve again (Gauss-Newton).
  for (int it = 1; it < params_.iterations; ++it) {
    const NavState xi = nav::boxPlus(x_, dx);
    H = nav::jacobian(m.sensor, xi, params_, m.anchor, m.axis);
    r = nav::residual(m.sensor, m.z, nav::predict(m.sensor, xi, params_, m.anchor, m.axis)) + H * nav::boxMinus(xi, x_);
    PHt = P_ * H.transpose();
    S = H * PHt + m.R;
    S_inv = S.inverse();
    K = PHt * S_inv;
    dx = K * r;
  }
  x_ = nav::boxPlus(x_, dx);
  josephUpdate(P_, K, PHt, S);
  return true;
}

// ---------- UKF ----------

namespace {

// Columns of the square root of n * P (lambda = 0: every sigma point has weight 1/(2n)).
MatN sigmaSpread(const MatN& P) {
  Eigen::LLT<MatN> llt(static_cast<Scalar>(kNavDim) * P);
  if (llt.info() != Eigen::Success) llt.compute(static_cast<Scalar>(kNavDim) * (P + MatN::Identity() * 1e-12));
  return llt.matrixL();
}

}  // namespace

void Ukf::propagate(const Vec3& accel, const Vec3& gyro, Scalar dt) {
  const MatN L = sigmaSpread(P_);
  NavState center = x_;
  nav::propagate(center, accel, gyro, dt, params_);

  constexpr int n = kNavDim;
  std::array<VecN, 2 * n> d;
  VecN mean = VecN::Zero();
  for (int i = 0; i < 2 * n; ++i) {
    const VecN offset = (i < n ? 1.0 : -1.0) * L.col(i % n);
    NavState s = nav::boxPlus(x_, offset);
    nav::propagate(s, accel, gyro, dt, params_);
    d[static_cast<std::size_t>(i)] = nav::boxMinus(s, center);
    mean += d[static_cast<std::size_t>(i)];
  }
  mean /= 2.0 * n;
  MatN P = MatN::Zero();
  for (const VecN& di : d) P.noalias() += (di - mean) * (di - mean).transpose();
  P_ = P / (2.0 * n);
  P_.diagonal() += nav::processNoise(dt, params_);
  x_ = nav::boxPlus(center, mean);
}

Ukf::Innovation Ukf::innovation(const Measurement& m) const {
  const MatN L = sigmaSpread(P_);
  const MeasVec h0 = nav::predict(m.sensor, x_, params_, m.anchor, m.axis);
  const int dim = static_cast<int>(m.z.size());
  constexpr int n = kNavDim;
  std::array<MeasVec, 2 * n> Z;
  MeasVec mean = MeasVec::Zero(dim);
  for (int i = 0; i < 2 * n; ++i) {
    const VecN offset = (i < n ? 1.0 : -1.0) * L.col(i % n);
    // Measure each sigma point relative to h0 so wrapped angles average correctly.
    Z[static_cast<std::size_t>(i)] = h0 - nav::residual(m.sensor, h0, nav::predict(m.sensor, nav::boxPlus(x_, offset), params_, m.anchor, m.axis));
    mean += Z[static_cast<std::size_t>(i)];
  }
  mean /= 2.0 * n;
  Innovation out;
  out.S = m.R;
  out.Pxz = GainMat::Zero(kNavDim, dim);
  for (int i = 0; i < 2 * n; ++i) {
    const MeasVec dz = Z[static_cast<std::size_t>(i)] - mean;
    out.S += dz * dz.transpose() / (2.0 * n);
    out.Pxz += (i < n ? 1.0 : -1.0) * L.col(i % n) * dz.transpose() / (2.0 * n);
  }
  out.r = nav::residual(m.sensor, m.z, mean);
  return out;
}

Scalar Ukf::testNis(const Measurement& m) const {
  const Innovation in = innovation(m);
  return in.r.dot(in.S.inverse() * in.r);
}

bool Ukf::correct(const Measurement& m) {
  const Innovation in = innovation(m);
  const MeasMat S_inv = in.S.inverse();
  if (!accept(in.r.dot(S_inv * in.r), static_cast<int>(m.z.size()))) return false;
  const GainMat K = in.Pxz * S_inv;
  x_ = nav::boxPlus(x_, K * in.r);
  P_ -= K * in.S * K.transpose();
  P_ = 0.5 * (P_ + P_.transpose());
  return true;
}

// ---------- invariant EKF ----------

namespace nav {

using namespace idx;

// Invariant error xi vs ESKF error e at x: xi_th = R e_th, xi_v = e_v + v^x xi_th, xi_p = e_p + p^x xi_th.
MatN fromInvariant(const NavState& x) {
  MatN T = MatN::Identity();
  T.block<3, 3>(TH, TH) = x.q.toRotationMatrix().transpose();
  T.block<3, 3>(V, TH) = -skew(x.v);
  T.block<3, 3>(P, TH) = -skew(x.p);
  return T;
}

MatN toInvariant(const NavState& x) {
  const Mat3 R = x.q.toRotationMatrix();
  MatN T = MatN::Identity();
  T.block<3, 3>(TH, TH) = R;
  T.block<3, 3>(V, TH) = skew(x.v) * R;
  T.block<3, 3>(P, TH) = skew(x.p) * R;
  return T;
}

MatN invariantTransition(const NavState& x0, const Vec3& accel, const Vec3& gyro, Scalar dt, const FilterParams& params) {
  // Matches nav::propagate's discretisation: velocity and position use the start attitude, so a
  // bias error tilts them only from the next step. A gyro-bias error rotates the attitude over the
  // step (world frame, mid-step rotation), which the end-of-step v and p then carry.
  const Mat3 R0 = x0.q.toRotationMatrix();
  NavState mid = x0, x1 = x0;
  propagate(mid, accel, gyro, 0.5 * dt, params);
  propagate(x1, accel, gyro, dt, params);
  const Mat3 Rbg = -mid.q.toRotationMatrix() * dt;
  const Mat3 g = skew(gravityNed());
  MatN Phi = MatN::Identity();
  Phi.block<3, 3>(P, V) = Mat3::Identity() * dt;
  Phi.block<3, 3>(V, TH) = g * dt;
  Phi.block<3, 3>(P, TH) = 0.5 * g * dt * dt;
  Phi.block<3, 3>(TH, BG) = Rbg;
  Phi.block<3, 3>(V, BG) = skew(x1.v) * Rbg;
  Phi.block<3, 3>(P, BG) = skew(x1.p) * Rbg;
  Phi.block<3, 3>(V, BA) = -R0 * dt;
  Phi.block<3, 3>(P, BA) = -0.5 * R0 * dt * dt;
  Phi.block<3, 3>(BVO, BVO) = Mat3::Identity() * std::exp(-dt / params.vo_bias_tau);
  return Phi;
}

namespace {

Mat3 leftJacobian(const Vec3& phi) {
  const Scalar a = phi.norm();
  const Mat3 K = skew(phi);
  if (a < 1e-8) return Mat3::Identity() + 0.5 * K;
  return Mat3::Identity() + (1.0 - std::cos(a)) / (a * a) * K + (a - std::sin(a)) / (a * a * a) * K * K;
}

}  // namespace

NavState invariantRetract(const NavState& x, const VecN& xi) {
  NavState out = boxPlus(x, xi);  // biases, VO terms and wind are additive
  const Vec3 phi = xi.segment<3>(TH);
  const Mat3 dR = expRot(phi);
  const Mat3 J = leftJacobian(phi);
  out.q = (expQuat(phi) * x.q).normalized();
  out.v = dR * x.v + J * xi.segment<3>(V);
  out.p = dR * x.p + J * xi.segment<3>(P);
  return out;
}

}  // namespace nav

namespace {

using Rows9 = Eigen::Matrix<Scalar, 9, kNavDim>;

// P <- M P M' for an M that is the identity except in its p, v, theta rows (`top`) and a VO-bias
// block of phi * I. Row updates only, like nav::applyTransitionRows: about 5x cheaper than dense.
void sandwich(MatN& P, const Rows9& top, Scalar phi) {
  const auto rows = [&](MatN& A) {
    const Rows9 r = top * A;
    A.topRows<9>() = r;
    A.middleRows<3>(idx::BVO) *= phi;
  };
  rows(P);
  P.transposeInPlace();
  rows(P);
}

}  // namespace

void Iekf::propagate(const Vec3& accel, const Vec3& gyro, Scalar dt) {
  const Rows9 phi_rows = nav::invariantTransition(x_, accel, gyro, dt, params_).topRows<9>() * nav::toInvariant(x_);
  nav::propagate(x_, accel, gyro, dt, params_);
  // fromInvariant's p, v, theta rows only touch the p, v, theta columns.
  const Rows9 top = nav::fromInvariant(x_).topLeftCorner<9, 9>() * phi_rows;
  sandwich(P_, top, std::exp(-dt / params_.vo_bias_tau));
  P_.diagonal() += nav::processNoise(dt, params_);
}

Scalar Iekf::testNis(const Measurement& m) const { return linearNis(m, x_, P_, params_); }

bool Iekf::correct(const Measurement& m) {
  // Gain and gating are coordinate-free; only the correction and the covariance's re-expression differ.
  const MeasJac H = nav::jacobian(m.sensor, x_, params_, m.anchor, m.axis);
  const MeasVec r = nav::residual(m.sensor, m.z, nav::predict(m.sensor, x_, params_, m.anchor, m.axis));
  const GainMat PHt = P_ * H.transpose();
  const MeasMat S = H * PHt + m.R;
  const MeasMat S_inv = S.inverse();
  if (!accept(r.dot(S_inv * r), static_cast<int>(m.z.size()))) return false;
  const GainMat K = PHt * S_inv;
  josephUpdate(P_, K, PHt, S);
  const Rows9 to_inv = nav::toInvariant(x_).topRows<9>();
  VecN xi = K * r;
  xi.head<9>() = to_inv * xi;
  x_ = nav::invariantRetract(x_, xi);
  // The same invariant error, expressed at the new estimate.
  sandwich(P_, nav::fromInvariant(x_).topLeftCorner<9, 9>() * to_inv, 1.0);
  P_ = 0.5 * (P_ + P_.transpose());
  return true;
}

// ---------- factory ----------

std::unique_ptr<NavFilter> makeFilter(const std::string& kind, FilterParams params, const NavState& x0,
                                      const MatN& P0) {
  if (kind == "eskf") {
    params.iterations = 1;
    return std::make_unique<Eskf>(params, x0, P0);
  }
  if (kind == "ieskf") {
    params.iterations = 3;
    return std::make_unique<Eskf>(params, x0, P0);
  }
  if (kind == "ukf") return std::make_unique<Ukf>(params, x0, P0);
  if (kind == "iekf") {
    params.iterations = 1;
    return std::make_unique<Iekf>(params, x0, P0);
  }
  throw std::invalid_argument("unknown filter '" + kind + "' (expected eskf, ieskf, ukf or iekf)");
}

}  // namespace kestrel
