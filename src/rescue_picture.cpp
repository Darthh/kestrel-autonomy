#include "kestrel/rescue_picture.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <sstream>
#include <utility>

namespace kestrel {
namespace {

constexpr double kGate = 9.21;            // 99% chi-square, two horizontal dimensions
constexpr double kGrowth = 0.05;          // m²/s, on top of people's own walk
constexpr double kFloor = 0.0025;         // m², protects the inverse from rounded, near-singular covariances
constexpr double kPeople = 1e-4;          // per m²: one person to a hectare
constexpr std::size_t kHistory = 240;

bool sameSensor(const RescuePicture::Report& a, const RescuePicture::Report& b) { return a.agent == b.agent && a.sensor == b.sensor; }

}  // namespace

// The engine already moved the position to the report time, also during link loss. Advance only the remaining interval, and keep the
// time of the last hit.
RescuePicture::Source RescuePicture::carry(const Report& r, double t) const {
  const double dt = std::max(0.0, t - r.at), age = std::max(0.0, t - r.last);
  Source s{r, age, (1 - std::exp(-r.hits / 4.0)) * std::exp2(-age / 90)};
  s.report.p += dt * drift_;
  s.report.cov.diagonal().array() += (kGrowth + spread_) * dt;
  return s;
}

// Average information matrices rather than add them: optical and thermal channels share pose errors. This keeps two identical reports
// at their original covariance.
RescuePicture::Estimate RescuePicture::estimate(const Track& track, double t) const {
  Estimate e;
  e.last = -std::numeric_limits<double>::infinity();
  Eigen::Matrix2d info = Eigen::Matrix2d::Zero();
  Eigen::Vector2d rhs = Eigen::Vector2d::Zero();
  const auto n = static_cast<double>(track.reports.size());
  for (const Report& r : track.reports) {
    e.sources.push_back(carry(r, t));
    const Source& s = e.sources.back();
    const Eigen::Matrix2d w = s.report.cov.inverse();
    info += w / n;
    rhs += w * s.report.p / n;
    e.last = std::max(e.last, r.last);
    e.score = std::max(e.score, s.score);
  }
  e.cov = info.inverse();
  e.p = e.cov * rhs;
  return e;
}

// The track that a report from a new detector track belongs to, or a new one.
std::size_t RescuePicture::associate(const Report& r, double t) {
  std::size_t best = tracks_.size();
  double closest = kGate;
  const Report sample = carry(r, t).report;
  for (std::size_t i = 0; i < tracks_.size(); ++i) {
    const auto& reports = tracks_[i].reports;
    // A detector can distinguish neighbours even if another sensor cannot.
    if (std::any_of(reports.begin(), reports.end(), [&r](const Report& other) { return sameSensor(other, r); })) continue;
    const Estimate prior = estimate(tracks_[i], t);
    const Eigen::Vector2d d = sample.p - prior.p;
    const Eigen::Matrix2d s = prior.cov + sample.cov;
    // As the engine's tracker does (perception.cpp): someone who walks could be nearly anywhere after a while, so two sightings must
    // also be likelier one person than two.
    const double alike = spread_ > 0 ? -2 * std::log(2 * kPi * std::sqrt(s.determinant()) * kPeople) : std::numeric_limits<double>::infinity();
    const double cost = d.dot(s.inverse() * d);
    if (cost >= std::min(closest, alike)) continue;
    best = i;
    closest = cost;
  }
  if (best == tracks_.size()) tracks_.emplace_back();
  return best;
}

void RescuePicture::add(Report report) {
  const auto key = std::make_tuple(report.agent, report.sensor, report.id);
  const auto same = [&report](const Report& other) { return sameSensor(other, report); };
  const auto owner = owners_.find(key);
  report.cov.diagonal().array() += kFloor;
  if (owner == owners_.end()) {
    const std::size_t track = associate(report, report.received);
    owners_.emplace(key, track);
    tracks_[track].reports.push_back(std::move(report));
    tracks_[track].changed = true;
    return;
  }
  Track& track = tracks_[owner->second];
  const auto old = std::find_if(track.reports.begin(), track.reports.end(), same);
  if (report.last <= old->last) return;
  *old = std::move(report);
  track.changed = true;
}

void RescuePicture::settle(double t) {
  for (Track& track : tracks_) {
    if (!track.changed) continue;
    track.changed = false;
    const Vec2 p = estimate(track, t).p;
    track.history.push_back({t, p.x(), p.y()});
    if (track.history.size() > kHistory) track.history.pop_front();
  }
}

std::string RescuePicture::json(double t) const {
  std::ostringstream o;
  o.precision(17);
  const auto place = [&o](const Vec2& p, const Eigen::Matrix2d& cov) {
    o << "\"n\":" << p.x() << ",\"e\":" << p.y() << ",\"cov\":[" << cov(0, 0) << "," << cov(0, 1) << "," << cov(1, 1) << "]";
  };
  o << "[";
  for (std::size_t i = 0; i < tracks_.size(); ++i) {
    const Estimate e = estimate(tracks_[i], t);
    o << (i ? "," : "") << "{\"id\":" << i + 1 << ",";
    place(e.p, e.cov);
    o << ",\"last\":" << e.last << ",\"age\":" << std::max(0.0, t - e.last) << ",\"score\":" << e.score << ",\"sources\":[";
    for (std::size_t k = 0; k < e.sources.size(); ++k) {
      const auto& [r, age, score] = e.sources[k];
      const char* sensor = r.sensor == Sensor::Optical ? "optical" : "thermal";
      o << (k ? "," : "") << "{\"agent\":" << r.agent << ",\"sensor\":\"" << sensor << "\",\"channel\":\"" << r.agent << "/" << sensor << "\",\"id\":" << r.id << ",";
      place(r.p, r.cov);
      o << ",\"hits\":" << r.hits << ",\"time\":" << r.time << ",\"last\":" << r.last << ",\"at\":" << r.at << ",\"received\":" << r.received
        << ",\"age\":" << age << ",\"score\":" << score << "}";
    }
    o << "],\"history\":[";
    for (std::size_t k = 0; k < tracks_[i].history.size(); ++k) {
      const auto& [at, n, east] = tracks_[i].history[k];
      o << (k ? "," : "") << "{\"t\":" << at << ",\"n\":" << n << ",\"e\":" << east << "}";
    }
    o << "]}";
  }
  o << "]";
  return o.str();
}

}  // namespace kestrel
