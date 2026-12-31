#pragma once

#include <optional>
#include <utility>
#include <vector>

#include "kestrel/gnss.hpp"
#include "kestrel/planner.hpp"

namespace kestrel {

class Terrain;

// GPS jamming by signal strength (gnss_jamming = 1). A jammer raises the noise in the receiver, less with distance and
// behind hills. How far a satellite stands out over the noise (its C/N0, dB-Hz) says how exact its range is and whether
// the receiver can follow it at all, so the low, faint satellites go first, the fix gets rough, and then there is none.
// Everything here is what any GPS textbook has about receivers; the powers come from the circles on the map.

inline constexpr double kHoldCn0 = 28.0;     // dB-Hz, below which a receiver loses a satellite that it follows
inline constexpr double kAcquireCn0 = 33.0;  // and what it needs to find it again

// C/N0 of a satellite under an open sky: 40 dB-Hz at 15 degrees above the horizon and 46 overhead.
double openSkyCn0(const Satellite& sat);
// The same with the noise raised to 1 + `jamming` times its usual level.
double jammedCn0(const Satellite& sat, double jamming);

// What the jammers add to the noise of a receiver at `at` (NED, m), as a multiple of its usual level. A jammer stands 2 m
// over the ground in the middle of its circle, and is as strong as it takes for a receiver at the circle's edge, with
// nothing between, to lose a satellite 45 degrees up. Free space, and one knife edge over the worst hill or building.
double jammingAt(const Vec3& at, const std::vector<Zone>& jammers, double t, const Terrain& terrain);

// 1-sigma of the noise in one range (m) and one range rate (m/s) at a C/N0: those of a plain code and frequency tracking
// loop for the C/A signal, wide enough that measurements a fifth of a second apart do not share their noise.
double rangeNoise(double cn0);
double rateNoise(double cn0);

// The jamming that a drone hears also depends on how its antenna happens to look at the jammer: 1-sigma in dB, and over how
// many metres of flight that changes. A reading every kJamSpacing metres therefore tells something new.
inline constexpr double kJamFade = 2.0, kJamFadeLength = 30.0, kJamSpacing = 50.0;

// How loud the jamming was at one place, as a drone's receiver measured it.
struct JamReading {
  Vec3 at = Vec3::Zero();    // NED, m, where the drone believed it was,
  double place_sigma = 0.0;  // and how sure of that (1-sigma per axis, horizontal)
  double level = 0.0;        // dB, the jamming over the receiver's usual noise
  double sigma = kJamFade;   // dB, 1-sigma
};

struct FoundJammer {
  double t = 0.0;            // s, of the latest look
  Vec2 at = Vec2::Zero();    // m
  double sigma = 0.0;        // m, along the least certain direction
  double radius = 0.0;       // m, its circle: where a receiver in the open loses its fix
};

// Works out where a jammer stands from how loud it is in many places. Loudness has no direction, and the jammer's power is
// not known either: along a straight line, a jammer to the left sounds like one to the right, and a weak one nearby like a
// strong one far off. So it tries every place on a grid, asks of each how well some power would explain all readings, and
// only names a place once the others are ruled out and two looks in a row agree. Several drones, or one that turns, get there.
//
// It takes one jammer that stands still on the ground. Hills and buildings between them muffle it, which the drone reckons with
// as its own map has them.
class JammerFinder {
 public:
  void hear(const JamReading& reading);
  // Looks again, if anything new was heard. `map` is the ground as the drone knows it.
  void look(double t, const Terrain& map);
  const std::optional<FoundJammer>& found() const { return found_; }
  int readings() const { return static_cast<int>(readings_.size()); }

 private:
  struct Place {
    Vec2 at = Vec2::Zero();
    double misfit = 0.0, rest = 0.0;  // -2 log of how likely it is: what the readings are off, and the rest
    double radius = 0.0;              // m, of the circle that fits them best from here
  };
  struct Guess {
    Vec2 at = Vec2::Zero();
    Mat2 cov = Mat2::Zero();
    double radius = 0.0, likely = 0.0;
    double sigma() const;  // m, along the least certain direction
  };
  std::vector<Place> tryPlaces(const Vec2& middle, double half, int side, bool hills) const;
  double worse(const std::vector<Place>& places) const;
  static Guess weigh(const std::vector<Place>& places, double cell, double worse);
  std::optional<Guess> lookAmongHills(const Guess& open) const;
  void survey(const Vec2& middle, const Terrain& map);
  double ground(const Vec2& at) const;  // m, by the posts
  std::pair<double, double> lossOver(const Vec3& from, const Vec3& to) const;  // dB, and its 1-sigma

  std::vector<JamReading> readings_;
  std::optional<FoundJammer> found_, last_;  // last_: what the latest look said, named or not
  int fresh_ = 0;  // readings since then
  bool hilly_ = false, town_ = false;  // town_: the map has buildings, which are hills with walls
  std::vector<float> posts_;  // m, heights on the map round posts_middle_
  std::vector<float> lowest_, highest_;  // in a town, of each post and those next to it
  Vec2 posts_middle_ = Vec2::Zero();
  double posts_sigma_ = 0.0;  // m, how far off the map may be
};

}  // namespace kestrel
