#include "kestrel/trajectory.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace kestrel {
namespace {

constexpr double kStopAngle = 45.0 * kPi / 180.0;
constexpr double kPiece = 50.0;  // m

// d^m/dtau^m of tau^k at tau = 1: k! / (k - m)!
double falling(int k, int m) {
  double f = 1.0;
  for (int j = 0; j < m; ++j) f *= k - j;
  return f;
}

// Time to cover s of a d-long leg at up to `speed`, accelerating at `accel`: from rest if
// `ramp_in`, else already at speed; to rest if `ramp_out`.
double trapezoidTime(double s, double d, double speed, double accel, bool ramp_in, bool ramp_out) {
  const int ramps = ramp_in + ramp_out;
  const double ramp = ramps == 0 ? 0.0 : std::min(speed * speed / (2.0 * accel), d / ramps);  // distance per ramp
  const double top = ramps == 0 ? speed : std::max(std::sqrt(2.0 * accel * ramp), 1e-6);
  const double in = ramp_in ? ramp : 0.0, out = ramp_out ? ramp : 0.0;
  const double total = (in + out) * 2.0 / top + (d - in - out) / top;
  if (s < in) return std::sqrt(2.0 * s / accel);
  if (s > d - out) return total - std::sqrt(2.0 * std::max(0.0, d - s) / accel);
  return 2.0 * in / top + (s - in) / top;
}

}  // namespace

MinSnapTrajectory::MinSnapTrajectory(const std::vector<Vec3>& given, const Vec3& start_velocity, double speed, double accel) {
  std::vector<Vec3> points;
  std::vector<std::size_t> as;  // which of `points` each given one is passed with
  for (const Vec3& p : given) {
    if (points.empty() || !((p - points.back()).norm() < kShortestLeg)) points.push_back(p);
    as.push_back(points.size() - 1);
  }
  if (points.size() < 2 || speed <= 0.0 || accel <= 0.0) throw std::invalid_argument("a trajectory needs two points 0.5 m apart and positive limits");
  const int n = static_cast<int>(points.size()) - 1;
  // A corner sharper than kStopAngle is taken from rest: a pass-through polynomial would
  // swing wide of it at speed, as wide as the turn radius v^2/a. Gentler ones are flown through.
  std::vector<char> corner_stop(points.size(), 0);
  for (int j = 1; j < n; ++j) {
    const Vec3 in = points[j] - points[j - 1], out = points[j + 1] - points[j];
    corner_stop[j] = in.dot(out) < std::cos(kStopAngle) * in.norm() * out.norm();
  }
  // One polynomial over a long leg peaks at about twice its mean speed, so legs are cut into
  // pieces of at most kPiece, timed along a trapezoidal speed profile, which lets the
  // trajectory hold its cruise between the ends.
  std::vector<Vec3> knots{points[0]};
  std::vector<char> stop{0};
  std::vector<std::size_t> passed{0};  // the piece boundary each of `points` is
  for (int i = 0; i < n; ++i) {
    const Vec3 leg = points[i + 1] - points[i];
    const double d = leg.norm();
    const int pieces = std::max(1, static_cast<int>(std::ceil(d / kPiece)));
    double before = 0.0;
    for (int k = 1; k <= pieces; ++k) {
      const double along = trapezoidTime(d * k / pieces, d, speed, accel, i == 0 || corner_stop[i], i + 1 == n || corner_stop[i + 1]);
      knots.push_back(points[i] + leg * (static_cast<double>(k) / pieces));
      stop.push_back(k == pieces ? corner_stop[i + 1] : 0);
      T_.push_back(along - before);
      before = along;
    }
    passed.push_back(knots.size() - 1);
  }
  for (const std::size_t k : as) index_.push_back(passed[k]);
  start_.assign(T_.size() + 1, 0.0);
  solve(knots, start_velocity, stop);
  double v_max = 0.0, a_max = 0.0;
  for (int k = 0; k * 0.01 <= start_.back(); ++k) {
    const Sample s = raw(k * 0.01);
    v_max = std::max(v_max, static_cast<double>(s.v.norm()));
    a_max = std::max(a_max, static_cast<double>(s.a.norm()));
  }
  scale_ = std::max({1.0, v_max / (1.1 * speed), std::sqrt(a_max / (1.1 * accel))});
}

void MinSnapTrajectory::solve(const std::vector<Vec3>& points, const Vec3& start_velocity, const std::vector<char>& stop) {
  const int pieces = static_cast<int>(T_.size());
  for (int i = 0; i < pieces; ++i) start_[i + 1] = start_[i] + T_[i];
  legs_.clear();
  // At rest at every stop, it can be solved from one to the next: the time a solve takes grows with its cube.
  for (int from = 0; from < pieces;) {
    int to = from + 1;
    while (to < pieces && !stop[to]) ++to;
    solve(points, from == 0 ? start_velocity : Vec3::Zero(), from, to);
    from = to;
  }
}

void MinSnapTrajectory::solve(const std::vector<Vec3>& points, const Vec3& start_velocity, int from, int to) {
  const int n = to - from, N = 8 * n;
  Eigen::MatrixXd A = Eigen::MatrixXd::Zero(N, N);
  Eigen::MatrixXd b = Eigen::MatrixXd::Zero(N, 3);
  int r = 0;
  for (int i = 0; i < n; ++i) {  // each leg starts and ends at its waypoints
    A(r, 8 * i) = 1.0;
    b.row(r++) = points[from + i].cast<double>().transpose();
    A.block(r, 8 * i, 1, 8).setOnes();
    b.row(r++) = points[from + i + 1].cast<double>().transpose();
  }
  for (int m = 1; m <= 3; ++m) {  // velocity given at the start, then still; at rest at the end
    A(r, m) = falling(m, m);
    if (m == 1) b.row(r) = start_velocity.cast<double>().transpose() * T_[from];
    ++r;
    for (int k = m; k < 8; ++k) A(r, 8 * (n - 1) + k) = falling(k, m);
    ++r;
  }
  for (int j = 1; j < n; ++j) {  // derivatives 1 to 6 continuous through each waypoint
    const double Ta = T_[from + j - 1], Tb = T_[from + j], Tm = std::min(Ta, Tb);  // rows scaled by Tm^m to stay well conditioned
    for (int m = 1; m <= 6; ++m) {
      for (int k = m; k < 8; ++k) A(r, 8 * (j - 1) + k) = falling(k, m) * std::pow(Tm / Ta, m);
      A(r, 8 * j + m) = -falling(m, m) * std::pow(Tm / Tb, m);
      ++r;
    }
  }
  const Eigen::MatrixXd x = A.partialPivLu().solve(b);
  for (int i = 0; i < n; ++i) legs_.push_back(x.block(8 * i, 0, 8, 3));
}

MinSnapTrajectory::Sample MinSnapTrajectory::raw(double t) const {
  const std::size_t i = std::min<std::size_t>(
      legs_.size() - 1, static_cast<std::size_t>(std::upper_bound(start_.begin(), start_.end(), t) - start_.begin()) - 1);
  const double T = T_[i];
  const double tau = std::clamp((t - start_[i]) / T, 0.0, 1.0);
  Eigen::RowVector3d p = Eigen::RowVector3d::Zero(), v = p, a = p;
  double pow_k = 1.0;  // tau^k
  for (int k = 0; k < 8; ++k) {
    p += pow_k * legs_[i].row(k);
    if (k + 1 < 8) v += (k + 1) * pow_k * legs_[i].row(k + 1);
    if (k + 2 < 8) a += (k + 2) * (k + 1) * pow_k * legs_[i].row(k + 2);
    pow_k *= tau;
  }
  Sample s;
  s.p = p.transpose().cast<Scalar>();
  s.v = (v.transpose() / T).cast<Scalar>();
  s.a = (a.transpose() / (T * T)).cast<Scalar>();
  return s;
}

MinSnapTrajectory::Sample MinSnapTrajectory::at(double t) const {
  Sample s = raw(std::clamp(t, 0.0, duration()) / scale_);
  s.v /= scale_;
  s.a /= scale_ * scale_;
  return s;
}

CubicBSpline3::CubicBSpline3(std::vector<Vec3> control_points, double knot_dt)
    : pts_(std::move(control_points)), knot_dt_(knot_dt) {
  if (pts_.size() < 4 || !(knot_dt_ > 0.0)) throw std::invalid_argument("CubicBSpline3 needs >= 4 points and knot_dt > 0");
}

CubicBSpline3::Sample CubicBSpline3::at(double t) const {
  const double max_s = static_cast<double>(pts_.size() - 3);
  const double clamped = std::clamp(t / knot_dt_, 0.0, max_s - 1e-12);
  const auto i = static_cast<std::size_t>(std::floor(clamped));
  const double u = clamped - static_cast<double>(i);
  const double u2 = u * u, u3 = u2 * u;
  const double b[4] = {(1.0 - 3.0 * u + 3.0 * u2 - u3) / 6.0, (4.0 - 6.0 * u2 + 3.0 * u3) / 6.0,
                       (1.0 + 3.0 * u + 3.0 * u2 - 3.0 * u3) / 6.0, u3 / 6.0};
  const double db[4] = {(-3.0 + 6.0 * u - 3.0 * u2) / 6.0, (-12.0 * u + 9.0 * u2) / 6.0,
                        (3.0 + 6.0 * u - 9.0 * u2) / 6.0, (3.0 * u2) / 6.0};
  const double d2b[4] = {(6.0 - 6.0 * u) / 6.0, (-12.0 + 18.0 * u) / 6.0,
                         (6.0 - 18.0 * u) / 6.0, (6.0 * u) / 6.0};
  const double d3b[4] = {-1.0, 3.0, -3.0, 1.0};
  Sample s;
  const double inv = 1.0 / knot_dt_, inv2 = inv * inv, inv3 = inv2 * inv;
  for (int k = 0; k < 4; ++k) {
    const Vec3& cp = pts_[i + static_cast<std::size_t>(k)];
    s.p += b[k] * cp;
    s.v += db[k] * inv * cp;
    s.a += d2b[k] * inv2 * cp;
    s.j += d3b[k] * inv3 * cp;
  }
  return s;
}

}  // namespace kestrel
