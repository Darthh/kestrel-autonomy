#pragma once

#include <array>
#include <cstdint>
#include <set>
#include <utility>
#include <vector>

#include "kestrel/nav.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

struct CameraSpec {
  double half_angle = 40.0 * kPi / 180.0;  // rad, nadir camera cone
  double detect_prob = 0.85;               // per frame, target inside the footprint
  double bearing_sigma = 0.005;            // rad, detector pixel error as an angle
  double false_alarms = 0.05;              // expected false detections per frame
};

// A ground detection, geolocated with the navigation estimate (never the truth).
struct Detection {
  Vec2 position = Vec2::Zero();
  Mat2 cov = Mat2::Identity();
  // The part of cov that comes from navigation error. It is shared by every detection made
  // around the same time, so averaging detections cannot shrink a track below it.
  Mat2 common = Mat2::Zero();
  // Which target produced it (-1 for a false alarm). Only the moving-vehicle tracker reads it,
  // as if vehicles were told apart by appearance; the search-and-rescue tracker associates
  // by position alone.
  int target = -1;
};

// Simulated nadir camera plus detector. Bearings come from the true pose; geolocation uses
// the estimated pose, so navigation error becomes target-location error, and the covariance
// says by how much (position covariance + altitude and attitude error along the ray).
class SarCamera {
 public:
  SarCamera(CameraSpec spec, std::vector<Vec2> targets, std::uint64_t seed);
  std::vector<Detection> observe(const Vec3& p_true, const Quat& q_true, const NavState& est, const MatN& P);
  const std::vector<Vec2>& targets() const { return targets_; }
  void setTargets(std::vector<Vec2> targets) { targets_ = std::move(targets); }  // moving targets

 private:
  bool geolocate(const Vec3& bearing_body, const NavState& est, const MatN& P, Detection& out) const;
  CameraSpec spec_;
  std::vector<Vec2> targets_;
  Rng rng_;
};

struct Track {
  int id = 0;
  Vec2 x = Vec2::Zero();
  Mat2 P = Mat2::Identity();
  int hits = 0;
  double last = 0.0;
  double confirmed_at = -1.0;  // < 0 while tentative
};

// Multi-target tracker for stationary ground targets: global-nearest-neighbour association
// inside a chi-square gate, a Kalman update per track, M-hit confirmation, and deletion of
// tentative tracks that go unseen. Confirmed tracks are kept: the targets do not move, or (at
// sea) all drift together with a known surface current.
class TargetTracker {
 public:
  void update(const std::vector<Detection>& detections, double t);
  const std::vector<Track>& tracks() const { return tracks_; }
  void setDrift(const Vec2& velocity) { drift_ = velocity; }
  std::vector<Track> tracksAt(double t) const;  // carried forward with the drift to time t
  int confirmed() const;

 private:
  std::vector<Track> tracks_;
  Vec2 drift_ = Vec2::Zero();
  int next_id_ = 1;
  double last_t_ = 0.0;
  std::set<std::pair<int, int>> distinct_;  // tracks seen in the same frame: two different targets
};

// `count` targets placed uniformly in the survey rectangle (north0 east0 north1 east1).
std::vector<Vec2> placeTargets(int count, const std::array<double, 4>& area, std::uint64_t seed);

}  // namespace kestrel
