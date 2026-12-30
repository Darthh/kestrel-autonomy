#include "kestrel/perception.hpp"

#include <algorithm>
#include <cmath>
#include <tuple>

namespace kestrel {
namespace {

constexpr double kGate = 9.21;            // chi-square, 2 dof, 99 %
constexpr int kConfirmHits = 3;
constexpr double kTentativeTimeout = 3.0;  // s
constexpr double kTrackDrift = 0.05;       // m^2/s: detections share navigation error, so never trust a track fully

// How close, in squared sigmas, two sightings must be to count as one person. People who stay put:
// the 99 % gate. People who walk: a place that has grown vague fits almost anyone, so the two must
// also be likelier one person than two, with about one person to a hectare.
constexpr double kPeoplePerArea = 1e-4;  // 1/m^2
double gateFor(const Mat2& S, double walk) {
  if (walk <= 0.0) return kGate;
  return std::min(kGate, -2.0 * std::log(2.0 * kPi * std::sqrt(S.determinant()) * kPeoplePerArea));
}

}  // namespace

std::vector<Vec2> placeTargets(int count, const std::array<double, 4>& area, std::uint64_t seed, const Buildings* buildings) {
  Rng rng(seed);
  std::vector<Vec2> out;
  out.reserve(static_cast<std::size_t>(std::max(0, count)));
  for (int i = 0; i < count; ++i) {
    // Out in the open: draw again for a spot inside a building.
    for (int tries = 0; tries < 50; ++tries) {
      const double n = area[0] + (area[2] - area[0]) * rng.uniform(), e = area[1] + (area[3] - area[1]) * rng.uniform();
      if (tries < 49 && buildings && std::isfinite(buildings->roof(n, e))) continue;
      out.emplace_back(n, e);
      break;
    }
  }
  return out;
}

Walkers::Walkers(std::vector<Vec2> people, double speed, const std::array<double, 4>& area, std::uint64_t seed)
    : p_(std::move(people)), v_(p_.size(), Vec2::Zero()), speed_(speed), area_(area) {
  for (std::size_t i = 0; i < p_.size(); ++i) {
    rng_.emplace_back(seed + 7919 * i);
    until_.push_back(-kWalkLeg * rng_[i].uniform());  // not all turning at once
  }
}

void Walkers::turn(std::size_t i, const Buildings* buildings) {
  until_[i] += kWalkLeg;
  v_[i].setZero();
  for (int tries = 0; tries < 12; ++tries) {
    const double a = 2.0 * kPi * rng_[i].uniform();
    const Vec2 v = speed_ * Vec2(std::cos(a), std::sin(a)), end = p_[i] + v * kWalkLeg;
    if (end.x() < area_[0] || end.x() > area_[2] || end.y() < area_[1] || end.y() > area_[3]) continue;
    bool clear = true;
    for (int s = 1; clear && buildings && s <= static_cast<int>(kWalkLeg); ++s) {
      const Vec2 q = p_[i] + v * static_cast<double>(s);
      clear = !std::isfinite(buildings->roof(q.x(), q.y()));
    }
    if (!clear) continue;
    v_[i] = v;
    return;
  }
}

const std::vector<Vec2>& Walkers::at(double t, const Buildings* buildings) {
  for (std::size_t i = 0; i < p_.size(); ++i) {
    double now = t_;
    while (now < t) {
      if (until_[i] <= now) turn(i, buildings);
      const double next = std::min(t, std::max(until_[i], now + 1e-9));
      p_[i] += v_[i] * (next - now);
      now = next;
    }
  }
  t_ = std::max(t_, t);
  return p_;
}

SarCamera::SarCamera(CameraSpec spec, std::vector<Vec2> targets, std::uint64_t seed)
    : spec_(spec), targets_(std::move(targets)), rng_(seed) {}

bool SarCamera::geolocate(const Vec3& bearing_body, const NavState& est, const MatN& P, Detection& out, bool oblique,
                          const Terrain* map) const {
  const Vec3 d = est.q.toRotationMatrix() * bearing_body;  // world-frame ray, estimated attitude
  // Not looking down enough to hit the ground. On a banked wing the detector also drops looks more
  // than 60 degrees from straight down, where a pixel covers too much ground to place anyone.
  if (d.z() < (spec_.banks ? 0.5 : 0.1)) return false;
  double s = -est.p.z() / d.z();  // to the launch height, then to the mapped ground where the ray meets it
  for (int k = 0; map && k < 6; ++k) s = (-est.p.z() - map->height(est.p.x() + s * d.x(), est.p.y() + s * d.y())) / d.z();
  if (s <= 0.0) return false;
  out.position = (est.p + s * d).head<2>();
  // First-order error propagation: horizontal position, altitude along the ray, and angular
  // error (attitude + detector) times range.
  const Vec2 slope = d.head<2>() / d.z();
  const double range = s * d.norm();
  const double angle_var = (P(idx::TH, idx::TH) + P(idx::TH + 1, idx::TH + 1) + P(idx::TH + 2, idx::TH + 2)) / 3.0 +
                           sq(spec_.bearing_sigma);
  out.common = P.block<2, 2>(idx::P, idx::P) + slope * slope.transpose() * (P(idx::P + 2, idx::P + 2) + (map ? sq(map->unsure()) : 0.0));
  Mat2 spread = Mat2::Identity();
  // shortcut: a nadir camera keeps the round spread (off-axis it understates along-range error by up to 1 / cos(half_angle)); wings use the oblique form, whose turns make it matter.
  if (oblique && slope.norm() > 1e-6) {
    const Vec2 along = slope.normalized();
    const double sin_elevation = d.z() / d.norm();
    spread += (1.0 / sq(sin_elevation) - 1.0) * along * along.transpose();
  }
  out.cov = out.common + spread * sq(range) * angle_var;
  return true;
}

std::vector<Detection> SarCamera::observe(const Vec3& p_true, const Quat& q_true, const NavState& est, const MatN& P,
                                         const Vec3* aim, const Terrain* ground, const Terrain* map) {
  if (map == nullptr) map = ground;
  std::vector<Detection> out;
  const Mat3 Rt = q_true.toRotationMatrix().transpose();
  const double cos_limit = std::cos(spec_.half_angle);
  for (std::size_t i = 0; i < targets_.size(); ++i) {
    const Vec2& target = targets_[i];
    const double up = ground ? ground->height(target.x(), target.y()) : 0.0;
    const Vec3 w = Vec3(target.x(), target.y(), -up) - p_true;
    const Vec3 b = (Rt * w).normalized();
    double prob = spec_.detect_prob;
    if (aim != nullptr && spec_.max_range > 0.0) prob *= std::clamp(2.0 - 2.0 * w.norm() / spec_.max_range, 0.0, 1.0);
    const bool in_view = aim != nullptr ? w.normalized().dot(*aim) >= cos_limit : b.z() >= cos_limit;
    if (!in_view || rng_.uniform() > prob) continue;
    if (ground && ground->buildings() && ground->buildings()->between(p_true, Vec3(target.x(), target.y(), -up - 1.0))) continue;
    const Vec3 noisy = (b + rng_.normal3(spec_.bearing_sigma)).normalized();
    Detection det;
    if (geolocate(noisy, est, P, det, aim != nullptr || spec_.banks, map)) out.push_back(det);
  }
  // False alarms: a Bernoulli draw per frame is close enough to Poisson at these rates.
  if (rng_.uniform() < spec_.false_alarms) {
    const double r = std::tan(spec_.half_angle) * std::sqrt(rng_.uniform());
    const double a = 2.0 * kPi * rng_.uniform();
    Vec3 bearing = Vec3(r * std::cos(a), r * std::sin(a), 1.0).normalized();
    if (aim != nullptr) {  // the same spread about the aim instead of straight down
      const Vec3 u = aim->unitOrthogonal(), v = aim->cross(u);
      bearing = Rt * (*aim + r * (std::cos(a) * u + std::sin(a) * v)).normalized();
    }
    Detection det;
    if (geolocate(bearing, est, P, det, aim != nullptr || spec_.banks, map)) out.push_back(det);
  }
  return out;
}

std::vector<std::pair<std::size_t, std::size_t>> nearestNeighbour(const std::vector<std::vector<double>>& distance,
                                                                  double gate) {
  std::vector<std::tuple<double, std::size_t, std::size_t>> pairs;
  std::size_t tracks = 0;
  for (std::size_t d = 0; d < distance.size(); ++d) {
    tracks = std::max(tracks, distance[d].size());
    for (std::size_t k = 0; k < distance[d].size(); ++k) {
      if (distance[d][k] < gate) pairs.emplace_back(distance[d][k], d, k);
    }
  }
  std::sort(pairs.begin(), pairs.end());
  std::vector<char> det_used(distance.size(), 0), trk_used(tracks, 0);
  std::vector<std::pair<std::size_t, std::size_t>> out;
  for (const auto& [m, d, k] : pairs) {
    if (det_used[d] || trk_used[k]) continue;
    det_used[d] = trk_used[k] = 1;
    out.emplace_back(d, k);
  }
  return out;
}

std::vector<Track> TargetTracker::tracksAt(double t) const {
  std::vector<Track> out = tracks_;
  for (Track& tr : out) {
    tr.x += drift_ * std::max(0.0, t - last_t_);
    tr.P += Mat2::Identity() * walkNoise(walk_) * std::max(0.0, t - last_t_);
  }
  return out;
}

void TargetTracker::update(const std::vector<Detection>& detections, double t) {
  // Drift since the previous frame (not since each track's last hit, which would compound).
  for (Track& tr : tracks_) {
    tr.x += drift_ * std::max(0.0, t - last_t_);
    tr.P += Mat2::Identity() * (kTrackDrift + walkNoise(walk_)) * std::max(0.0, t - last_t_);
  }
  last_t_ = t;

  std::vector<std::vector<double>> distance(detections.size(), std::vector<double>(tracks_.size()));
  for (std::size_t d = 0; d < detections.size(); ++d) {
    for (std::size_t k = 0; k < tracks_.size(); ++k) {
      const Vec2 r = detections[d].position - tracks_[k].x;
      const Mat2 S = tracks_[k].P + detections[d].cov;
      const double m = r.dot(S.inverse() * r);
      distance[d][k] = m < gateFor(S, walk_) ? m : kGate;
    }
  }
  std::vector<char> det_used(detections.size(), 0);
  for (const auto& [d, k] : nearestNeighbour(distance, kGate)) {
    det_used[d] = 1;
    Track& tr = tracks_[k];
    const Mat2 K = tr.P * (tr.P + detections[d].cov).inverse();
    tr.x += K * (detections[d].position - tr.x);
    tr.P = (Mat2::Identity() - K) * tr.P;
    if (tr.P.trace() < detections[d].common.trace()) tr.P = detections[d].common;  // shared error does not average out
    tr.last = t;
    if (++tr.hits >= kConfirmHits && tr.confirmed_at < 0.0) tr.confirmed_at = t;
  }
  for (std::size_t d = 0; d < detections.size(); ++d) {
    if (!det_used[d]) tracks_.push_back({next_id_++, detections[d].position, detections[d].cov, 1, t, -1.0});
  }
  // One target gives at most one detection per frame, so tracks updated in the same frame
  // are different targets and must never be merged.
  std::vector<int> seen;
  for (const Track& tr : tracks_) {
    if (tr.last == t) seen.push_back(tr.id);
  }
  for (std::size_t a = 0; a < seen.size(); ++a) {
    for (std::size_t b = a + 1; b < seen.size(); ++b) distinct_.insert(std::minmax(seen[a], seen[b]));
  }
  tracks_.erase(std::remove_if(tracks_.begin(), tracks_.end(),
                               [t](const Track& tr) { return tr.confirmed_at < 0.0 && t - tr.last > kTentativeTimeout; }),
                tracks_.end());

  // Merge tracks that cannot be told apart (track splitting: two tracks on one target that
  // take turns absorbing its detections). The older track survives; positions are averaged
  // by hit count, since detections share navigation error and are not independent.
  for (std::size_t i = 0; i < tracks_.size(); ++i) {
    for (std::size_t j = i + 1; j < tracks_.size();) {
      Track& a = tracks_[i];
      const Track& b = tracks_[j];
      const Vec2 r = a.x - b.x;
      const Mat2 S = a.P + b.P;
      // Walkers' tracks grow vague while nobody looks, which is no sign that two of them are one.
      const bool news = walk_ <= 0.0 || a.last == t || b.last == t;
      if (!news || distinct_.count(std::minmax(a.id, b.id)) || r.dot(S.inverse() * r) >= gateFor(S, walk_)) {
        ++j;
        continue;
      }
      const double wa = a.hits, wb = b.hits;
      a.x = (wa * a.x + wb * b.x) / (wa + wb);
      a.P = (wa * a.P + wb * b.P) / (wa + wb);
      a.hits += b.hits;
      a.last = std::max(a.last, b.last);
      if (b.confirmed_at >= 0.0 && (a.confirmed_at < 0.0 || b.confirmed_at < a.confirmed_at)) a.confirmed_at = b.confirmed_at;
      if (a.confirmed_at < 0.0 && a.hits >= kConfirmHits) a.confirmed_at = t;
      tracks_.erase(tracks_.begin() + static_cast<long>(j));
    }
  }
}

int TargetTracker::confirmed() const {
  return static_cast<int>(std::count_if(tracks_.begin(), tracks_.end(), [](const Track& tr) { return tr.confirmed_at >= 0.0; }));
}

}  // namespace kestrel
