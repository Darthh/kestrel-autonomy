#pragma once

#include <functional>
#include <vector>

#include "kestrel/terrain.hpp"

namespace kestrel {

// What is known to lie on the ground, from the least bad to land on to the worst.
enum class Cover { Open, Road, People, Water };
const char* toString(Cover cover);

// A north-east rectangle of road, footpath (people) or water on the onboard map.
struct CoverBox {
  Cover kind = Cover::Open;
  Vec2 low = Vec2::Zero(), high = Vec2::Zero();
};

// The worst cover within `margin` of a point.
Cover coverAt(const std::vector<CoverBox>& cover, const Vec2& p, double margin);

inline constexpr double kClimbRate = 3.0;                 // m/s, the most up or down on the way
inline constexpr double kFollowRate = 0.75 * kClimbRate;  // m/s of it for the slope when following the terrain
// The final descent: fast, then slow for the last metres.
inline constexpr double kLandFast = 1.5;       // m/s descent above kLandFastAbove
inline constexpr double kLandSlow = 0.5;       // m/s final descent
inline constexpr double kLandFastAbove = 6.0;  // m

// What an emergency leaves for reaching better ground.
struct LandingLimits {
  double clearance = 8.0;    // m kept from buildings, on top of 3-sigma
  double three_sigma = 0.0;  // m, how far off the estimate the drone may really come down
  double time = 0.0;         // s the flight there may take
  double distance = 250.0;   // m, and how far it may be
  double battery = 100.0;    // % it may use to get there and land
  double drain_cruise = 0.15, drain_hover = 0.1;  // %/s
  double speed = 10.0;       // m/s
  bool follow = false;       // it follows the terrain, so it slows down where the ground is steep
  Vec2 wind = Vec2::Zero();  // m/s, where the air moves to
  double approach = 12.0;    // m above the spot, where the final descent starts
};

// The flight to a spot.
struct LandingFlight {
  double length = 0.0;   // m
  double seconds = 0.0;  // to get there
  double height = 0.0;   // m above the spot on arrival, coming down on the way without slowing for it
  double battery = 0.0;  // % to get there and land
};

struct LandingSpot {
  Vec2 p = Vec2::Zero();
  double slope = 0.0;   // degrees, the steepest within 3-sigma
  double room = 0.0;    // m to the nearest building, no further than it was looked for
  Cover cover = Cover::Open;
  LandingFlight flight;
  double cost = 0.0;    // seconds of flight that the spot is as bad as
  bool good = false;    // flat, clear of buildings and dry
};

// How good the ground at p is to come down on, by the onboard map; getting there is not counted.
LandingSpot judgeLanding(const Terrain& map, const std::vector<CoverBox>& cover, const Vec2& p, const LandingLimits& limits);

// Where a straight flight from `from` arrives over a spot (NED): coming down on the way without slowing
// for it, and no lower than the approach.
Vec3 overSpot(const Vec3& from, const Vec2& spot, const Terrain& map, const LandingLimits& limits);

// The flight from `from` along the points of `way` (NED), the last one over the spot. It is slower against
// the wind and where it climbs, and takes time to speed up and settle. And whether the limits allow it.
LandingFlight landingFlight(const Vec3& from, const std::vector<Vec3>& way, const Terrain& map, const LandingLimits& limits);
bool inReach(const LandingFlight& flight, const LandingLimits& limits);

// Every spot clear of buildings and `allowed` that can be reached in a straight line in time, best first.
std::vector<LandingSpot> landingSpots(const Terrain& map, const std::vector<CoverBox>& cover, const Vec3& from,
                                      const LandingLimits& limits, const std::function<bool(const Vec2&)>& allowed);

}  // namespace kestrel
