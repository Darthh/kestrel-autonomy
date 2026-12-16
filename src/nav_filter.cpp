#include "kestrel/nav_filter.hpp"

#include <algorithm>
#include <stdexcept>

namespace kestrel {

// ---------- NavFilter: history and delayed measurements ----------

NavFilter::NavFilter(const FilterParams& params, const NavState& x0, const MatN& P0)
    : params_(params), x_(x0), P_(P0), ring_(static_cast<std::size_t>(std::max(1, params.history))) {}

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
  step.n_applied = 0;
  next_ = (next_ + 1) % ring_.size();
  size_ = std::min(size_ + 1, ring_.size());
  propagate(accel, gyro, dt);
}

bool NavFilter::update(const Measurement& m) {
  const std::size_t cap = ring_.size();
  if (m.delay_steps <= 0) {
    const bool ok = correct(m);
    if (ok && size_ > 0) {  // remember it so a later delayed update can replay it
      Step& last = ring_[(next_ + cap - 1) % cap];
      if (last.n_applied < kMeasPerStep) last.applied[static_cast<std::size_t>(last.n_applied++)] = m;
    }
    return ok;
  }
  const auto delay = static_cast<std::size_t>(m.delay_steps);
  if (delay > size_) return false;

  // Rewind to the state at the time the measurement was taken, apply it, replay forward.
  std::size_t i = (next_ + cap - delay) % cap;
  x_ = ring_[i].x;
  P_ = ring_[i].P;
  const bool ok = correct(m);
  const Scalar nis = last_nis_;
  if (ok && delay < size_) {  // remember it, so a later, older delayed update replays it too
    Step& before = ring_[(i + cap - 1) % cap];
    if (before.n_applied < kMeasPerStep) {
      Measurement on_time = m;
      on_time.delay_steps = 0;
      before.applied[static_cast<std::size_t>(before.n_applied++)] = on_time;
    }
  }
  for (std::size_t j = 0; j < delay; ++j, i = (i + 1) % cap) {
    Step& step = ring_[i];
    step.x = x_;
    step.P = P_;
    propagate(step.accel, step.gyro, step.dt);
    for (int k = 0; k < step.n_applied; ++k) correct(step.applied[static_cast<std::size_t>(k)]);
  }
  last_nis_ = nis;
  return ok;
}

void NavFilter::degradeGyroAxis(int axis, Scalar rate_sigma) {
  params_.gyro_extra_noise(axis) = rate_sigma;
  // Widen the history too, or the next delayed update rewinds to the narrower covariance.
  const auto widen = [&](MatN& P) {
    P(idx::TH + axis, idx::TH + axis) += sq(rate_sigma);
    P(idx::BG + axis, idx::BG + axis) += sq(0.01);
  };
  widen(P_);
  for (Step& step : ring_) widen(step.P);
}

void NavFilter::reset(const NavState& x, const MatN& P) {
  x_ = x;
  P_ = P;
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
  // Joseph form, expanded: (I-KH)P(I-KH)' + KRK' = P - K PHt' - PHt K' + K S K'.
  // Same result, but every product is 21 x m instead of 21 x 21.
  P_ += K * S * K.transpose() - K * PHt.transpose() - PHt * K.transpose();
  P_ = 0.5 * (P_ + P_.transpose());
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
  P_ += K * S * K.transpose() - K * PHt.transpose() - PHt * K.transpose();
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
