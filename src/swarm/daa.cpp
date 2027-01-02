#include "kestrel/daa.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

#include "kestrel/avoidance.hpp"

namespace kestrel {
namespace {

constexpr double kFalseAlarmProb = 1e-6;
constexpr WellClear kNearMidAir{152.4, 30.48, 0.0, 60.0};  // 500 ft across, 100 ft up or down, a minute ahead
constexpr double kRecoverySlack = 2.0;         // s later than the soonest a recovery may be, so its band has some width
constexpr double kHeadingCell = kPi / 180.0;  // rad between the headings tried
constexpr int kCells = 60;                     // speeds or climb rates tried

// If the volume is entered within its look-ahead (or already is), seconds from now until it is left; else 0.
double lostUntil(const Vec3& d, const Vec3& w, const WellClear& wc) {
  const auto [enter, leave] = timesInside(d, w, wc.horizontal, wc.vertical, wc.tau);
  return enter <= leave && enter <= wc.lookahead ? std::max(leave, 0.0) : 0.0;
}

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

Alerter do365Alerter() {
  return {{1219.2, 213.36, 35.0, 55.0}, {1219.2, 137.16, 35.0, 55.0}, {1219.2, 137.16, 35.0, 25.0}};
}

int alertLevel(const Vec3& d, const Vec3& w, const Alerter& alerter) {
  for (std::size_t k = alerter.size(); k > 0; --k) {
    if (lostUntil(d, w, alerter[k - 1]) > 0.0) return static_cast<int>(k);
  }
  return kNoAlert;
}

// shortcut: the drone takes on each value at once (DAIDALUS's instantaneous bands), and band edges are
// good to half a cell; give it turn and climb rates if a wing, which takes seconds to turn, steers by these.
std::vector<Band> guidanceBands(Control control, double lo, double hi, const Vec3& own, const std::vector<Traffic>& traffic,
                                const Alerter& alerter) {
  const int cells = control == Control::Heading ? static_cast<int>(std::ceil((hi - lo) / kHeadingCell - 1e-9)) : kCells;
  const double cell = (hi - lo) / cells;
  std::vector<int> level(static_cast<std::size_t>(cells), kNoAlert);
  std::vector<double> regained(level.size(), 0.0);  // s until clear of every aircraft's corrective volume
  std::vector<int> passes(level.size(), 10);        // tenths of the near mid-air volume it stays out of
  for (std::size_t c = 0; c < level.size(); ++c) {
    const double x = lo + (static_cast<double>(c) + 0.5) * cell;
    Vec3 u = own;
    if (control == Control::Heading) u.head<2>() = own.head<2>().norm() * Vec2(std::cos(x), std::sin(x));
    if (control == Control::Speed) u.head<2>() = x * own.head<2>().normalized();
    if (control == Control::Climb) u.z() = -x;
    for (const Traffic& a : traffic) {
      const Vec3 w = a.v - u;
      level[c] = std::max(level[c], alertLevel(a.d, w, alerter));
      regained[c] = std::max(regained[c], lostUntil(a.d, w, alerter[kCorrective - 1]));
      const auto within = [&](double part) {
        return lostUntil(a.d, w, {part * kNearMidAir.horizontal, part * kNearMidAir.vertical, 0.0, kNearMidAir.lookahead}) > 0.0;
      };
      while (passes[c] > 0 && within(0.1 * passes[c])) --passes[c];
    }
  }
  if (*std::min_element(level.begin(), level.end()) >= kCorrective) {
    // Where every value passes that close, only those that pass furthest off are worth recovering by.
    const int furthest = *std::max_element(passes.begin(), passes.end());
    double soonest = std::numeric_limits<double>::infinity();
    for (std::size_t c = 0; c < level.size(); ++c) {
      if (passes[c] == furthest) soonest = std::min(soonest, regained[c]);
    }
    for (std::size_t c = 0; c < level.size(); ++c) {
      if (passes[c] == furthest && std::isfinite(regained[c]) && regained[c] <= soonest + kRecoverySlack) level[c] = kRecovery;
    }
  }
  std::vector<Band> bands;
  for (std::size_t c = 0; c < level.size(); ++c) {
    if (bands.empty() || bands.back().level != level[c]) bands.push_back({lo + static_cast<double>(c) * cell, hi, level[c]});
    bands.back().hi = lo + static_cast<double>(c + 1) * cell;
  }
  return bands;
}

}  // namespace kestrel
