#include "kestrel/gnss.hpp"

#include <algorithm>
#include <limits>

#include "kestrel/rng.hpp"

namespace kestrel {

std::vector<Satellite> constellation(std::uint64_t seed, int count, double mask_deg) {
  Rng rng(seed);
  std::vector<Satellite> sats;
  const double mask = mask_deg * kPi / 180.0;
  for (int i = 0; i < count; ++i) {
    // Even azimuth spacing with jitter, so a small sky still surrounds the receiver.
    const double az = 2.0 * kPi * (i + 0.6 * rng.uniform()) / count;
    const double el = mask + (0.5 * kPi - mask) * std::sqrt(rng.uniform());
    sats.push_back({i + 1, Vec3(Scalar(std::cos(el) * std::cos(az)), Scalar(std::cos(el) * std::sin(az)), Scalar(-std::sin(el)))});
  }
  return sats;
}

namespace {
constexpr double kEarthRadius = 6371e3;     // m
constexpr double kOrbitRadius = 26560e3;    // m, GPS
constexpr double kOrbitRate = 1.4585e-4;    // rad/s: sqrt(mu / a^3), a 12-hour orbit
}  // namespace

std::vector<Orbit> orbits(const std::vector<Satellite>& sky, std::uint64_t seed) {
  Rng rng(seed);
  const Vec3 centre(0.0, 0.0, kEarthRadius);
  std::vector<Orbit> out;
  for (const Satellite& s : sky) {
    // The point along the line of sight at orbit radius from Earth's centre.
    const Vec3 u = s.los.cast<double>();
    const double b = u.dot(centre);
    const double range = b + std::sqrt(b * b - kEarthRadius * kEarthRadius + kOrbitRadius * kOrbitRadius);
    Orbit o;
    o.prn = s.prn;
    o.e1 = (range * u - centre).normalized();
    const Vec3 dir(rng.normal(1.0), rng.normal(1.0), rng.normal(1.0));
    o.e2 = (dir - dir.dot(o.e1) * o.e1).normalized();
    out.push_back(o);
  }
  return out;
}

std::vector<Satellite> skyAt(const std::vector<Orbit>& orbits, double t, double mask_deg) {
  std::vector<Satellite> sky;
  const double mask = std::sin(mask_deg * kPi / 180.0);
  const Vec3 centre(0.0, 0.0, kEarthRadius);
  for (const Orbit& o : orbits) {
    const Vec3 sat = centre + kOrbitRadius * (o.e1 * std::cos(kOrbitRate * t) + o.e2 * std::sin(kOrbitRate * t));
    const Vec3 los = sat.normalized();
    if (-los.z() >= mask) sky.push_back({o.prn, los.cast<Scalar>()});
  }
  return sky;
}

double raimThreshold(int dof) {
  return nav::faultGate(dof);  // 1-12 redundant ranges from 5-16 satellites
}

namespace {

using MatX4 = Eigen::Matrix<double, Eigen::Dynamic, 4>;

// Least squares over the satellites whose `use` flag is set. Unit weights: one sigma for all.
GnssSolution leastSquares(const std::vector<Satellite>& sats, const std::vector<double>& rho, double sigma,
                          const std::vector<bool>& use) {
  GnssSolution s;
  int m = 0;
  for (bool u : use) m += u ? 1 : 0;
  s.used = m;
  if (m < 4) return s;
  MatX4 G(m, 4);
  Eigen::VectorXd y(m);
  for (std::size_t i = 0, r = 0; i < sats.size(); ++i) {
    if (!use[i]) continue;
    G.row(static_cast<Eigen::Index>(r)) << -sats[i].los.cast<double>().transpose(), 1.0;
    y(static_cast<Eigen::Index>(r++)) = rho[i];
  }
  const Eigen::Matrix4d N = G.transpose() * G;
  const Eigen::Matrix4d Ninv = N.inverse();
  const Eigen::Vector4d x = Ninv * G.transpose() * y;
  const Eigen::VectorXd res = y - G * x;
  s.ok = true;
  s.position = x.head<3>().cast<Scalar>();
  s.clock = x(3);
  s.cov = (sq(sigma) * Ninv.topLeftCorner<3, 3>()).cast<Scalar>();
  s.test = res.squaredNorm() / sq(sigma);
  s.threshold = m > 4 ? raimThreshold(m - 4) : std::numeric_limits<double>::infinity();
  // Slope method: the horizontal error a bias on satellite i causes per unit of test statistic.
  if (m > 4) {
    const Eigen::Matrix<double, 4, Eigen::Dynamic> A = Ninv * G.transpose();
    const Eigen::MatrixXd S = Eigen::MatrixXd::Identity(m, m) - G * A;
    double slope = 0.0;
    for (int i = 0; i < m; ++i) {
      if (S(i, i) > 1e-9) slope = std::max(slope, std::hypot(A(0, i), A(1, i)) / std::sqrt(S(i, i)));
    }
    s.hpl = slope * sigma * std::sqrt(s.threshold);
  } else {
    s.hpl = std::numeric_limits<double>::infinity();
  }
  return s;
}

}  // namespace

namespace {

// How far satellite i's range is from what the fix (from the other satellites) predicts, as a
// squared residual over its variance: the range noise plus the fix's own uncertainty along it.
double heldOutNis(const Satellite& sat, double rho, const GnssSolution& s, double sigma) {
  Eigen::Vector4d g;
  g << -sat.los.cast<double>(), 1.0;
  Eigen::Vector4d x;
  x << s.position.cast<double>(), s.clock;
  Eigen::Matrix4d C = Eigen::Matrix4d::Zero();  // only position and clock variances are needed here
  C.topLeftCorner<3, 3>() = s.cov.cast<double>();
  C(3, 3) = sq(sigma);  // the clock's variance is of the order of one range's
  return sq(rho - g.dot(x)) / (sq(sigma) + g.dot(C * g));
}

}  // namespace

GnssSolution solveGnss(const std::vector<Satellite>& sats, const std::vector<double>& rho, double sigma, bool raim,
                       int hold_out) {
  std::vector<bool> use(sats.size(), true);
  std::size_t held = sats.size();
  for (std::size_t i = 0; i < sats.size(); ++i) {
    if (sats[i].prn == hold_out) use[i] = false, held = i;
  }
  const auto finish = [&](GnssSolution s) {
    if (held < sats.size() && s.ok) {
      s.excluded_prn = hold_out;
      s.held_out_nis = heldOutNis(sats[held], rho[held], s, sigma);
    }
    return s;
  };
  GnssSolution all = leastSquares(sats, rho, sigma, use);
  if (!raim || !all.ok || all.test <= all.threshold) return finish(all);
  GnssSolution refused = all;
  refused.ok = false;
  if (all.used < 6) return refused;  // with five, a fault is detectable but not attributable
  GnssSolution best = refused;
  std::size_t best_i = sats.size();
  for (std::size_t i = 0; i < sats.size(); ++i) {
    if (!use[i]) continue;
    use[i] = false;
    GnssSolution s = leastSquares(sats, rho, sigma, use);
    use[i] = true;
    if (s.ok && s.test <= s.threshold && (!best.ok || s.test / s.threshold < best.test / best.threshold)) {
      best = s;
      best_i = i;
    }
  }
  if (best.ok) {
    best.excluded_prn = sats[best_i].prn;
    best.held_out_nis = heldOutNis(sats[best_i], rho[best_i], best, sigma);
  }
  return best;
}

}  // namespace kestrel
