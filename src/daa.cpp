#include "kestrel/daa.hpp"

#include <algorithm>
#include <cmath>

namespace kestrel {
namespace {

constexpr double kFalseAlarmProb = 1e-6;

}  // namespace

double radarDetectProb(const RadarSpec& spec, double range) {
  const double snr_half = std::log(kFalseAlarmProb) / std::log(0.5) - 1.0;  // SNR at which Pd is 0.5
  const double snr = snr_half * std::pow(spec.range / std::max(range, 1e-3), 4);
  return std::pow(kFalseAlarmProb, 1.0 / (1.0 + snr));
}

std::optional<RadarDetection> radarLook(const RadarSpec& spec, const Vec3& rel, double yaw, Rng& rng) {
  const double r = rel.norm();
  const double az = std::remainder(std::atan2(rel.y(), rel.x()) - yaw, 2.0 * kPi);
  const double el = std::atan2(-rel.z(), rel.head<2>().norm());  // up is positive
  if (std::abs(az) > spec.half_azimuth || std::abs(el) > spec.half_elevation) return std::nullopt;
  if (rng.uniform() >= radarDetectProb(spec, r)) return std::nullopt;
  const double mr = r + rng.normal(spec.range_sigma);
  const double ma = yaw + az + rng.normal(spec.azimuth_sigma);
  const double me = el + rng.normal(spec.elevation_sigma);
  RadarDetection det;
  det.rel = mr * Vec3(std::cos(me) * std::cos(ma), std::cos(me) * std::sin(ma), -std::sin(me));
  // Covariance: range error along the line of sight, angle errors across it, scaled by range.
  const double bearing = yaw + az;
  const Vec3 along(std::cos(el) * std::cos(bearing), std::cos(el) * std::sin(bearing), -std::sin(el));
  const Vec3 across(-std::sin(bearing), std::cos(bearing), 0.0);
  const Vec3 up(-std::sin(el) * std::cos(bearing), -std::sin(el) * std::sin(bearing), -std::cos(el));
  det.cov = sq(spec.range_sigma) * along * along.transpose() +
            sq(r * std::cos(el) * spec.azimuth_sigma) * across * across.transpose() +
            sq(r * spec.elevation_sigma) * up * up.transpose();
  return det;
}

bool losesWellClear(const Vec3& d, const Vec3& w, const WellClear& wc) {
  if (std::abs(d.z()) > wc.vertical) return false;
  const Vec2 s = d.head<2>(), v = w.head<2>();
  const double sv = s.dot(v);
  const double t_cpa = v.squaredNorm() > 1e-12 ? std::max(0.0, -sv / v.squaredNorm()) : 0.0;
  if ((s + v * t_cpa).norm() > wc.horizontal) return false;  // misses by more than DMOD
  if (s.norm() <= wc.horizontal) return true;
  return sv < 0.0 && (sq(wc.horizontal) - s.squaredNorm()) / sv <= wc.tau;
}

}  // namespace kestrel
