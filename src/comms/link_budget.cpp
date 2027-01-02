#include "kestrel/link_budget.hpp"

#include <algorithm>
#include <cmath>

#include "kestrel/terrain.hpp"

namespace kestrel {

namespace {
double toMw(double dbm) { return std::pow(10.0, dbm / 10.0); }
double toDbm(double mw) { return 10.0 * std::log10(mw); }
}  // namespace

double noiseFloorDbm() { return -174.0 + 10.0 * std::log10(kLinkBandwidthMhz * 1e6) + kNoiseFigureDb; }

double pathLossDb(const LinkSpec& spec, double distance) {
  // Free space out to 1 m (Friis), then the log-distance exponent.
  const double at_1m = 20.0 * std::log10(spec.freq_mhz) - 27.55;
  return at_1m + 10.0 * spec.exponent * std::log10(std::max(distance, 1.0));
}

double diffractionLossDb(const Terrain& terrain, const Vec3& a, const Vec3& b, double wavelength) {
  const double d = (b - a).norm();
  // A sample every 10 m or less, as radioClear; every 3 m among buildings, so none slips between.
  const int n = static_cast<int>(std::ceil(d / (terrain.buildings() ? 3.0 : 10.0)));
  double v_max = -1e9;
  for (int k = 1; k < n; ++k) {
    const double s = static_cast<double>(k) / n;
    const Vec3 q = a + s * (b - a);
    const double h = terrain.surface(q.x(), q.y()) + q.z();  // obstacle above the line of sight
    v_max = std::max(v_max, h * std::sqrt(2.0 / (wavelength * s * (1.0 - s) * d)));
  }
  return knifeEdgeLossDb(v_max);
}

double knifeEdgeLossDb(double v) {
  if (v <= -0.78) return 0.0;
  return 6.9 + 20.0 * std::log10(std::sqrt(std::pow(v - 0.1, 2) + 1.0) + v - 0.1);
}

double jammingMw(const LinkSpec& spec, const Vec2& rx, const std::vector<Zone>& jammers, double t) {
  double mw = 0.0;
  for (const Zone& z : jammers) {
    if (!z.activeAt(t) || z.radius <= 0.0) continue;
    const double d = std::max((rx - z.center).norm(), 1.0);
    mw += toMw(noiseFloorDbm() + 10.0 * spec.exponent * std::log10(z.radius / d));
  }
  return mw;
}

double linkSnrDb(const LinkSpec& spec, const Vec3& a, const Vec3& b, const Terrain* terrain,
                 const std::vector<Zone>& jammers, double t, double gain_db) {
  double rx = spec.tx_dbm + gain_db - pathLossDb(spec, (b - a).norm());
  if (terrain) rx -= diffractionLossDb(*terrain, a, b, 299.792458 / spec.freq_mhz);
  return rx - toDbm(toMw(noiseFloorDbm()) + jammingMw(spec, b.head<2>(), jammers, t));
}

double halfDeliveryRange(const LinkSpec& spec) {
  const double margin = spec.tx_dbm - pathLossDb(spec, 1.0) - noiseFloorDbm() - kSnrDecodeDb;
  return std::pow(10.0, margin / (10.0 * spec.exponent));
}

double videoSnrDb(const LinkSpec& spec) {
  // Shannon: rate = efficiency * B * log2(1 + SNR).
  return 10.0 * std::log10(std::pow(2.0, spec.video_mbps / (kVideoEfficiency * kLinkBandwidthMhz)) - 1.0);
}

}  // namespace kestrel
