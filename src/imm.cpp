#include "kestrel/imm.hpp"

#include <algorithm>
#include <cmath>

namespace kestrel {
namespace {

constexpr double kStraightAccel = 0.5;  // m/s^2 / sqrt(Hz), what a straight flight wanders by
constexpr double kTurnAccel = 1.0;
constexpr double kTurnJerk = 0.05;      // rad/s / sqrt(s), how fast a turn rate changes
constexpr double kTurnPrior = 0.2;      // rad/s, 1 sigma of a turn just begun: a helicopter at 30 m/s and 30 degrees of bank does 0.19
constexpr double kStraightFor = 20.0;   // s, how long each motion lasts on average
constexpr double kTurnFor = 10.0;
constexpr double kSpeedPrior = 50.0;    // m/s, 1 sigma per axis of a velocity not yet seen
constexpr double kLeast = 1e-6;         // no model is ever ruled out for good

// The coordinated turn over dt, and its derivative by the state.
Vec5 turned(const Vec5& x, double dt, Mat5* F) {
  const double vn = x(2), ve = x(3), w = x(4), a = w * dt;
  const double s = std::sin(a), c = std::cos(a);
  // sin(a)/w, (1 - cos(a))/w and their derivatives by w, from their series near w = 0.
  double S, C, dS, dC;
  if (std::abs(a) < 1e-3) {
    S = dt * (1.0 - a * a / 6.0), C = dt * a / 2.0, dS = -dt * dt * a / 3.0, dC = dt * dt / 2.0;
  } else {
    S = s / w, C = (1.0 - c) / w, dS = (dt * c - S) / w, dC = (dt * s - C) / w;
  }
  if (F) {
    *F = Mat5::Identity();
    F->block<2, 2>(0, 2) << S, -C, C, S;
    F->block<2, 2>(2, 2) << c, -s, s, c;
    F->col(4) << dS * vn - dC * ve, dC * vn + dS * ve, -dt * (s * vn + c * ve), dt * (c * vn - s * ve), 1.0;
  }
  return (Vec5() << x(0) + S * vn - C * ve, x(1) + C * vn + S * ve, c * vn - s * ve, s * vn + c * ve, w).finished();
}

Mat5 noise(double dt, double accel) {
  Mat5 Q = Mat5::Zero();
  const double q = accel * accel;
  for (int a = 0; a < 2; ++a) {
    Q(a, a) = q * dt * dt * dt / 3.0;
    Q(a, a + 2) = Q(a + 2, a) = q * dt * dt / 2.0;
    Q(a + 2, a + 2) = q * dt;
  }
  return Q;
}

}  // namespace

void ImmTrack::start(const Vec2& z, const Mat2& R, double t) {
  Model m;
  m.x << z, Vec2::Zero(), 0.0;
  m.P.setZero();
  m.P.topLeftCorner<2, 2>() = R;
  m.P(2, 2) = m.P(3, 3) = sq(kSpeedPrior);
  m.P(4, 4) = sq(kTurnPrior);
  models_ = {m, m};
  mu_ = {kStraightFor / (kStraightFor + kTurnFor), kTurnFor / (kStraightFor + kTurnFor)};
  t_ = t;
}

void ImmTrack::predictTo(double now) {
  const double dt = now - t_;
  if (dt <= 0.0) return;
  t_ = now;
  // Mix: each model starts from what both know, weighed by how likely it was to have been flying the other.
  const double stay[2] = {std::exp(-dt / kStraightFor), std::exp(-dt / kTurnFor)};
  std::array<Model, 2> mixed;
  std::array<double, 2> next{};
  for (std::size_t j = 0; j < 2; ++j) {
    const std::size_t k = 1 - j;
    const double same = stay[j] * mu_[j], other = (1.0 - stay[k]) * mu_[k];
    next[j] = same + other;
    const double wj = same / next[j], wk = other / next[j];
    const Vec5 x = wj * models_[j].x + wk * models_[k].x;
    const Vec5 dj = models_[j].x - x, dk = models_[k].x - x;
    mixed[j].x = x;
    mixed[j].P = wj * (models_[j].P + dj * dj.transpose()) + wk * (models_[k].P + dk * dk.transpose());
  }
  mu_ = next;
  for (std::size_t j = 0; j < 2; ++j) {
    Model& m = mixed[j];
    if (j == kStraight) {  // no turn, and nothing known of the next one
      m.x(4) = 0.0;
      m.P.row(4).setZero();
      m.P.col(4).setZero();
    }
    Mat5 F;
    m.x = turned(m.x, dt, &F);
    m.P = F * m.P * F.transpose() + noise(dt, j == kStraight ? kStraightAccel : kTurnAccel);
    if (j == kStraight) {
      m.P.row(4).setZero();
      m.P.col(4).setZero();
      m.P(4, 4) = sq(kTurnPrior);
    } else {
      m.P(4, 4) += sq(kTurnJerk) * dt;
    }
  }
  models_ = mixed;
}

void ImmTrack::update(const Vec2& z, const Mat2& R) {
  std::array<double, 2> fit{};
  for (std::size_t j = 0; j < 2; ++j) {
    Model& m = models_[j];
    const Vec2 y = z - m.x.head<2>();
    const Mat2 S = m.P.topLeftCorner<2, 2>() + R;
    const Mat2 Si = S.inverse();
    const Eigen::Matrix<double, 5, 2> K = m.P.leftCols<2>() * Si;
    m.x += K * y;
    m.P -= K * S * K.transpose();
    m.P = 0.5 * (m.P + m.P.transpose()).eval();
    fit[j] = -0.5 * (y.dot(Si * y) + std::log(S.determinant()));
  }
  // In logarithms, or a look far from both would divide zero by zero.
  const double best = std::max(fit[0], fit[1]);
  double sum = 0.0;
  for (std::size_t j = 0; j < 2; ++j) sum += mu_[j] = std::max(kLeast, mu_[j] * std::exp(fit[j] - best));
  for (double& m : mu_) m /= sum;
}

Vec5 ImmTrack::state() const { return mu_[0] * models_[0].x + mu_[1] * models_[1].x; }

Mat5 ImmTrack::covariance() const {
  const Vec5 x = state();
  Mat5 P = Mat5::Zero();
  for (std::size_t j = 0; j < 2; ++j) P += mu_[j] * (models_[j].P + (models_[j].x - x) * (models_[j].x - x).transpose());
  return P;
}

}  // namespace kestrel
