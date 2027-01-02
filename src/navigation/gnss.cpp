#include "kestrel/gnss.hpp"

#include <algorithm>
#include <limits>

#include "kestrel/buildings.hpp"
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

// Largest condition number of the geometry matrix accepted for a snapshot fix. Above it the
// vertical and receiver-clock columns are nearly the same vector: the covariance, which grows
// with the square of this number, would already be hundreds of kilometres wide at one metre of
// range noise, and rounding can decide the split between height and clock.
constexpr double kMaxGeometryCondition = 1e6;

// A refused epoch with finite zeros in its state: too few satellites, or a geometry that does not
// determine the four unknowns. Integrity cannot be bounded, so threshold and hpl stay infinite.
GnssSolution invalidGeometry(int used) {
  GnssSolution s;
  s.used = used;
  s.threshold = std::numeric_limits<double>::infinity();
  s.hpl = std::numeric_limits<double>::infinity();
  return s;
}

// Least squares over the satellites whose `use` flag is set. Unit weights: one sigma for all.
// The geometry is factorised with column pivoting; rank and conditioning are checked before the
// normal equations are formed, and the same factorisation gives the covariance. An epoch whose
// geometry cannot separate position from clock is rejected here, before any residual test.
GnssSolution leastSquares(const std::vector<Satellite>& sats, const std::vector<double>& rho, double sigma,
                          const std::vector<bool>& use) {
  GnssSolution s;
  int m = 0;
  for (bool u : use) m += u ? 1 : 0;
  if (m < 4) return invalidGeometry(m);
  MatX4 G(m, 4);
  Eigen::VectorXd y(m);
  for (std::size_t i = 0, r = 0; i < sats.size(); ++i) {
    if (!use[i]) continue;
    G.row(static_cast<Eigen::Index>(r)) << -sats[i].los.cast<double>().transpose(), 1.0;
    y(static_cast<Eigen::Index>(r++)) = rho[i];
  }
  const Eigen::ColPivHouseholderQR<MatX4> qr(G);
  if (qr.rank() < 4) return invalidGeometry(m);
  const Eigen::Matrix4d R = qr.matrixR().topLeftCorner<4, 4>();
  double lo = std::numeric_limits<double>::infinity(), hi = 0.0;
  for (int i = 0; i < 4; ++i) {
    const double d = std::abs(R(i, i));
    lo = std::min(lo, d);
    hi = std::max(hi, d);
  }
  if (!(lo > 0.0) || !(hi / lo <= kMaxGeometryCondition)) return invalidGeometry(m);
  const Eigen::Vector4d x = qr.solve(y);
  const Eigen::Matrix4d Rinv = R.triangularView<Eigen::Upper>().solve(Eigen::Matrix4d::Identity());
  // G P = Q R, so (G^T G)^-1 = P R^-1 R^-T P^T and the position covariance is its top-left 3x3.
  const Eigen::Matrix4d Ninv = qr.colsPermutation() * (Rinv * Rinv.transpose()) * qr.colsPermutation().transpose();
  const Eigen::Matrix3d cov = sq(sigma) * Ninv.topLeftCorner<3, 3>();
  const Eigen::VectorXd res = y - G * x;
  if (!x.allFinite() || !cov.allFinite() || !std::isfinite(res.squaredNorm())) return invalidGeometry(m);
  s.ok = true;
  s.used = m;
  s.position = x.head<3>().cast<Scalar>();
  s.clock = x(3);
  s.cov = cov.cast<Scalar>();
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

std::vector<Satellite> multiConstellation(std::uint64_t seed, int per_system, double mask_deg) {
  std::vector<Satellite> out;
  constexpr int kOffsets[4] = {0, 100, 200, 300};
  for (int c = 0; c < 4; ++c) {
    auto sky = constellation(seed + 9973ULL * static_cast<std::uint64_t>(c), per_system, mask_deg);
    for (Satellite& s : sky) {
      s.prn += kOffsets[c];
      out.push_back(s);
    }
  }
  return out;
}

double araimHpl(const std::vector<Satellite>& sats, double sigma, double p_sat, double p_phmi) {
  const double inf = std::numeric_limits<double>::infinity();
  const int m = static_cast<int>(sats.size());
  if (m < 5 || !(sigma > 0.0)) return inf;
  const auto horizSigma = [&](int skip) -> std::pair<bool, double> {
    MatX4 G(skip >= 0 ? m - 1 : m, 4);
    int r = 0;
    for (int i = 0; i < m; ++i) {
      if (i == skip) continue;
      G.row(r++) << -sats[static_cast<std::size_t>(i)].los.cast<double>().transpose(), 1.0;
    }
    const Eigen::ColPivHouseholderQR<MatX4> qr(G);
    if (qr.rank() < 4) return {false, inf};
    const Eigen::Matrix4d R = qr.matrixR().topLeftCorner<4, 4>();
    double lo = inf, hi = 0.0;
    for (int i = 0; i < 4; ++i) {
      lo = std::min(lo, std::abs(R(i, i)));
      hi = std::max(hi, std::abs(R(i, i)));
    }
    if (!(lo > 0.0) || !(hi / lo <= kMaxGeometryCondition)) return {false, inf};
    const Eigen::Matrix4d Rinv = R.triangularView<Eigen::Upper>().solve(Eigen::Matrix4d::Identity());
    const Eigen::Matrix4d Ninv = qr.colsPermutation() * (Rinv * Rinv.transpose()) * qr.colsPermutation().transpose();
    return {true, sigma * std::sqrt(std::max(0.0, Ninv(0, 0) + Ninv(1, 1)))};
  };
  const auto [ok0, s0] = horizSigma(-1);
  if (!ok0) return inf;
  // Normal tail factor approximation: Phi^-1(1 - p) ~= sqrt(-2 ln(p)).
  const double k_ff = std::sqrt(std::max(0.0, -2.0 * std::log(std::max(1e-15, p_phmi))));
  const double k_md = std::sqrt(std::max(0.0, -2.0 * std::log(std::max(1e-15, p_sat))));
  double hpl = k_ff * s0;
  for (int i = 0; i < m; ++i) {
    const auto [ok, si] = horizSigma(i);
    if (!ok) return inf;
    hpl = std::max(hpl, (k_ff + k_md) * si);
  }
  return hpl;
}

double specularReflectionDelay(const Buildings& buildings, const Vec3& rx, const Vec3& los, double max_range,
                               const std::function<bool(const Vec3&, const Vec3&, double)>& clear) {
  const double nan = std::numeric_limits<double>::quiet_NaN();
  double best_excess = std::numeric_limits<double>::infinity();
  const Vec2 u = los.head<2>();
  if (u.norm() < 1e-6) return nan;
  for (const Building& b : buildings.list()) {
    const std::size_t n = b.ring.size();
    for (std::size_t i = 0, j = n - 1; i < n; j = i++) {
      const Vec2 a = b.ring[j], c = b.ring[i];
      const Vec2 edge = c - a;
      const double len = edge.norm();
      if (len < 1e-6) continue;
      Vec2 normal(-edge.y() / len, edge.x() / len);
      double signed_dist = (rx.head<2>() - a).dot(normal);
      if (signed_dist < 0.0) {
        normal = -normal;
        signed_dist = -signed_dist;
      }
      if (signed_dist > max_range || signed_dist < 1e-4) continue;
      const double denom = u.dot(normal);
      // Satellite must be on the same side of the wall as rx (los . n > 0) for a front-face bounce.
      if (denom <= 1e-6) continue;
      const double t_hit = signed_dist / denom;
      if (!(t_hit > 0.0 && t_hit <= max_range)) continue;
      const Vec2 rx_img = rx.head<2>() - 2.0 * signed_dist * normal;
      const Vec2 hit_xy = rx_img + t_hit * u;
      const double s_wall = (hit_xy - a).dot(edge) / (len * len);
      if (s_wall < 0.0 || s_wall > 1.0) continue;
      const double hit_up = -rx.z() + t_hit * (-los.z());
      if (hit_up < b.base || hit_up > b.top) continue;
      const Vec3 hit(hit_xy.x(), hit_xy.y(), -hit_up);
      const Vec3 leg = hit - rx;
      const double leg_len = leg.norm();
      if (leg_len < 1e-4) continue;
      // Verify the incoming leg from rx to hit is unobstructed before accepting the wall bounce.
      if (leg_len > 1e-2 && std::isfinite(buildings.raycast(rx, leg / leg_len, leg_len - 1e-2))) continue;
      // Verify the skyward reflected leg from hit along +los clears all buildings.
      if (std::isfinite(buildings.raycast(hit + 1e-2 * los, los, max_range))) continue;
      if (clear && (!clear(rx, leg / leg_len, leg_len - 1e-2) || !clear(hit + 1e-2 * los, los, 2000.0))) continue;
      const double excess = leg_len - leg.dot(los);
      if (excess >= 0.0 && excess < best_excess) best_excess = excess;
    }
  }
  return std::isfinite(best_excess) ? best_excess : nan;
}

}  // namespace kestrel
