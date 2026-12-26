#pragma once

#include <array>
#include <cstdint>
#include <set>
#include <utility>
#include <vector>

#include "kestrel/nav.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/terrain.hpp"

namespace kestrel {

struct CameraSpec {
  double half_angle = 40.0 * kPi / 180.0;  // rad, nadir camera cone
  double detect_prob = 0.85;               // per frame, target inside the footprint
  double bearing_sigma = 0.005;            // rad, detector pixel error as an angle
  double false_alarms = 0.05;              // expected false detections per frame
  double max_range = 0.0;  // m: aimed (gimballed), detection fades from half this range to nothing at it; 0: no limit
  bool banks = false;      // fixed to a wing: it looks far to the side in turns, so use the oblique error form
};

// A ground detection, geolocated with the navigation estimate (never the truth).
struct Detection {
  Vec2 position = Vec2::Zero();
  Mat2 cov = Mat2::Identity();
  // The part of cov that comes from navigation error. It is shared by every detection made
  // around the same time, so averaging detections cannot shrink a track below it.
  Mat2 common = Mat2::Zero();
  // No identity: which target (or clutter) produced it is for the trackers to work out.
};

// Simulated camera plus detector, looking straight down or, given `aim` (a world-frame unit
// vector), gimballed along it. Bearings come from the true pose; geolocation uses the estimated
// pose, so navigation error becomes target-location error, and the covariance says by how much
// (position covariance + altitude and attitude error along the ray, growing with range).
class SarCamera {
 public:
  SarCamera(CameraSpec spec, std::vector<Vec2> targets, std::uint64_t seed);
  std::vector<Detection> observe(const Vec3& p_true, const Quat& q_true, const NavState& est, const MatN& P,
                                 const Vec3* aim = nullptr, const Terrain* ground = nullptr);  // else flat, at the launch height
  const std::vector<Vec2>& targets() const { return targets_; }
  void setTargets(std::vector<Vec2> targets) { targets_ = std::move(targets); }  // moving targets

 private:
  // oblique: spread the angular error along the line of sight by 1 / sin(elevation), as a
  // grazing look does; a nadir look keeps it round.
  bool geolocate(const Vec3& bearing_body, const NavState& est, const MatN& P, Detection& out, bool oblique, const Terrain* ground) const;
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
// tentative tracks that go unseen. Confirmed tracks are kept: the targets do not move, (at sea)
// all drift together with a known surface current, or wander on foot at up to a known pace.
class TargetTracker {
 public:
  void update(const std::vector<Detection>& detections, double t);
  const std::vector<Track>& tracks() const { return tracks_; }
  void setClutter(double false_alarms) { confirm_hits_ = false_alarms > 0.1 ? 4 : 3; }
  void setDrift(const Vec2& velocity) { drift_ = velocity; }
  void setWalk(double speed) { walk_ = speed; }  // m/s: they wander, so a track unseen grows less certain
  std::vector<Track> tracksAt(double t) const;  // carried forward with the drift to time t
  int confirmed() const;

 private:
  std::vector<Track> tracks_;
  Vec2 drift_ = Vec2::Zero();
  double walk_ = 0.0;
  int confirm_hits_ = 3;
  int next_id_ = 1;
  double last_t_ = 0.0;
  std::set<std::pair<int, int>> distinct_;  // tracks seen in the same frame: two different targets
};

// Global nearest neighbour: from the cost of every (detection, track) pair, distance[d][k]
// (usually the squared Mahalanobis distance), the pairs below `gate`, cheapest first, each
// detection and each track used at most once. Returned as (detection, track).
std::vector<std::pair<std::size_t, std::size_t>> nearestNeighbour(const std::vector<std::vector<double>>& distance,
                                                                  double gate);

// `count` targets placed uniformly in the survey rectangle (north0 east0 north1 east1).
std::vector<Vec2> placeTargets(int count, const std::array<double, 4>& area, std::uint64_t seed,
                               const Buildings* buildings = nullptr);

// People wandering on foot: each walks straight for kWalkLeg seconds, then picks a new direction,
// keeping inside the area and out of buildings (someone with nowhere to go waits out the leg).
constexpr double kWalkLeg = 20.0;
class Walkers {
 public:
  Walkers(std::vector<Vec2> people, double speed, const std::array<double, 4>& area, std::uint64_t seed);
  const std::vector<Vec2>& at(double t, const Buildings* buildings = nullptr);  // t never goes back

 private:
  void turn(std::size_t i, const Buildings* buildings);
  std::vector<Vec2> p_, v_;
  double speed_, t_ = 0.0;
  std::array<double, 4> area_;
  std::vector<double> until_;
  std::vector<Rng> rng_;  // one each, so where someone is does not depend on how often it is asked
};

// The variance a wandering person's place gains each second, m^2/s per axis.
constexpr double walkNoise(double speed) { return 0.5 * speed * speed * kWalkLeg; }

}  // namespace kestrel
