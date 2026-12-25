#pragma once

// An air defence's search radar, and finding that radar by listening to it. The radar turns, sees a
// drone on some looks and not on others, and holds a track once enough of them agree. Each turn
// its beam also sweeps over the drones, whose receivers hear it far beyond where it sees them:
// each notes a bearing and how strong the signal was. Bearings from several places cross where the
// radar stands. Figures are notional, not any real system's.

#include <vector>

#include "kestrel/nav.hpp"

namespace kestrel {

// Chance that one look of a radar at `radar` (NED) sees a drone at `drone` in the open: a half at
// `half_range`, by radarDetectProb's curve (daa.hpp). Ground clutter hides a drone under 3 degrees
// above the horizon, the more the lower it is.
double searchLookProb(double half_range, const Vec3& radar, const Vec3& drone);

// A radar's track of one drone: started by two hits in three looks, dropped after three misses.
struct LookTrack {
  bool held = false;
  unsigned looks = 0;  // the last three, newest in bit 0
  void look(bool hit);
};

// One sweep of the beam as a drone's receiver hears it.
struct Bearing {
  Vec2 from = Vec2::Zero();  // where the drone believes it was, m
  double angle = 0.0;        // rad from north
  double sigma = 0.0;        // rad, 1-sigma
  double range = 0.0;        // m, what the signal's strength suggests: the true range times a factor
};
// 1-sigma of the log of that factor: a part that stays the same for a radar, whose power is not
// known (2.6 dB), and a part new each sweep (1.3 dB).
constexpr double kPowerSigma = 0.3, kSweepSigma = 0.15;

// Where a drone thinks a radar is. The strength says little about the range, but how it grows on
// the way in says a lot, and flying straight at a radar the bearing says nothing. So a bank of
// Kalman filters, each starting from its own range, tracks the radar's position, velocity and
// power together, and what is heard decides between them (a range-parameterised filter).
class EmitterTrack {
 public:
  bool heard() const { return !guesses_.empty(); }
  double lastHeard() const { return last_heard_; }  // s
  void hear(const Bearing& b, double now);
  void predictTo(double now);
  Vec2 position() const { return mean().head<2>(); }
  Vec2 velocity() const { return mean().segment<2>(2); }
  Mat2 positionCov() const;
  double sigma() const;  // m, along the least certain direction

 private:
  using Vec5 = Eigen::Matrix<double, 5, 1>;
  using Mat5 = Eigen::Matrix<double, 5, 5>;
  struct Guess {
    Vec5 x;  // north, east, their rates, log of the strength's constant factor
    Mat5 P;
    double weight;
    double correct(const Vec5& h, double residual, double var);  // and weighs the guess by how well it fits; squared sigmas off
  };
  Vec5 mean() const;
  std::vector<Guess> guesses_;
  double t_ = 0.0, last_heard_ = -1e9;
};

}  // namespace kestrel
