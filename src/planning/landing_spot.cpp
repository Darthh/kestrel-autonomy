#include "kestrel/landing_spot.hpp"

#include <algorithm>
#include <cmath>
#include <tuple>

namespace kestrel {
namespace {

constexpr double kSpacing = 5.0;       // m between spots looked at
constexpr double kFoot = 1.5;          // m, half the width the slope is measured over
constexpr double kMaxSlope = 10.0;     // degrees a drone stands on without tipping over
constexpr double kMoreRoom = 12.0;     // m past the clearance that still make a spot better
constexpr double kSettle = 5.0;        // s to speed up, brake and stop over the spot
constexpr double kSettleHeight = 2.0;  // s for the same up or down, which goes on meanwhile
constexpr double kSlantRate = 2.5;     // m/s, coming down on the way: less than the kClimbRate it is flown at
constexpr double kSlowest = 0.3;       // share of the speed left against any wind
// What a spot costs, in seconds of flight worth spending to avoid it.
constexpr double kPerDegree = 1.0, kPerSteepDegree = 10.0, kPerMissingMetre = 0.5;
constexpr double kOnRoad = 20.0, kOnPeople = 30.0, kOnWater = 60.0, kOnBuilding = 1000.0;

// m/s over the ground towards `to`; a tailwind is not counted on.
double groundSpeed(const Vec2& way, const LandingLimits& limits) {
  const double against = way.norm() > 1e-6 ? std::max(0.0, -limits.wind.dot(way.normalized())) : 0.0;
  return std::max(kSlowest * limits.speed, limits.speed - against);
}

// s for one straight leg: as fast as it crosses, climbs and, following the terrain, takes the slopes below.
double legTime(const Vec3& a, const Vec3& b, double speed, const Terrain& map, const LandingLimits& limits) {
  const Vec2 way = (b - a).head<2>();
  const double flown = std::max(way.norm() / speed, std::abs(b.z() - a.z()) / kClimbRate);
  if (!limits.follow) return flown;
  const int n = std::max(1, static_cast<int>(std::ceil(way.norm() / 10.0)));
  double slopes = 0.0, last = map.height(a.x(), a.y());
  for (int k = 1; k <= n; ++k) {
    const Vec2 p = a.head<2>() + way * (static_cast<double>(k) / n);
    const double next = map.height(p.x(), p.y());
    slopes += std::max(way.norm() / n / speed, std::abs(next - last) / kFollowRate);
    last = next;
  }
  return std::max(flown, slopes);
}

}  // namespace

const char* toString(Cover cover) {
  switch (cover) {
    case Cover::Open: return "open";
    case Cover::Road: return "road";
    case Cover::People: return "people";
    case Cover::Water: return "water";
  }
  return "unknown";
}

Cover coverAt(const std::vector<CoverBox>& cover, const Vec2& p, double margin) {
  // shortcut: a linear scan, fine for a few thousand boxes; index them on a grid for a whole city.
  Cover worst = Cover::Open;
  for (const CoverBox& b : cover) {
    if (b.kind > worst && ((p - b.low).array() > -margin).all() && ((b.high - p).array() > -margin).all()) worst = b.kind;
  }
  return worst;
}

LandingSpot judgeLanding(const Terrain& map, const std::vector<CoverBox>& cover, const Vec2& p, const LandingLimits& limits) {
  LandingSpot spot;
  spot.p = p;
  const double needed = limits.clearance + limits.three_sigma;
  spot.room = map.buildings() ? map.buildings()->room(p, needed + kMoreRoom) : needed + kMoreRoom;
  spot.cover = coverAt(cover, p, limits.three_sigma);
  // The slope here and at the edge of where it may really come down, which also catches a crest or a gully.
  const double off = std::max(limits.three_sigma, kFoot);
  for (const Vec2& d : {Vec2(0, 0), Vec2(off, 0), Vec2(-off, 0), Vec2(0, off), Vec2(0, -off)}) {
    const TerrainPlane ground = map.planeAt(p.x() + d.x(), p.y() + d.y(), kFoot);
    spot.slope = std::max(spot.slope, std::atan(std::hypot(ground.dn, ground.de)) * 180.0 / kPi);
  }
  spot.good = spot.room >= needed && spot.slope <= kMaxSlope && spot.cover != Cover::Water;
  spot.cost = kPerDegree * spot.slope + kPerSteepDegree * std::max(0.0, spot.slope - kMaxSlope) +
              kPerMissingMetre * (needed + kMoreRoom - spot.room) + (spot.room < needed ? kOnBuilding : 0.0) +
              (spot.cover == Cover::Water ? kOnWater : spot.cover == Cover::People ? kOnPeople : spot.cover == Cover::Road ? kOnRoad : 0.0);
  return spot;
}

Vec3 overSpot(const Vec3& from, const Vec2& spot, const Terrain& map, const LandingLimits& limits) {
  const Vec2 way = spot - from.head<2>();
  const double across = way.norm() / groundSpeed(way, limits), ground = map.height(spot.x(), spot.y());
  return {spot.x(), spot.y(), -ground - std::max(limits.approach, -from.z() - ground - kSlantRate * across)};
}

LandingFlight landingFlight(const Vec3& from, const std::vector<Vec3>& way, const Terrain& map, const LandingLimits& limits) {
  LandingFlight f;
  double across = 0.0, legs = 0.0;  // s at full speed, and with the climbs and slopes
  Vec3 at = from;
  for (const Vec3& p : way) {
    const Vec2 leg = (p - at).head<2>();
    const double speed = groundSpeed(leg, limits);
    f.length += leg.norm();
    across += leg.norm() / speed;
    legs += legTime(at, p, speed, map, limits);
    at = p;
  }
  f.seconds = std::max(kSettle + across, kSettleHeight + legs);
  f.height = -at.z() - map.height(at.x(), at.y());
  const double descent = (f.height - limits.approach) / kSlantRate + std::max(0.0, limits.approach - kLandFastAbove) / kLandFast +
                         kLandFastAbove / kLandSlow + 1.0;
  // Speed costs only while crossing: power grows with its square, so a slower or shorter burst costs no more.
  f.battery = (f.seconds + descent) * limits.drain_hover + across * (limits.drain_cruise - limits.drain_hover);
  return f;
}

bool inReach(const LandingFlight& flight, const LandingLimits& limits) {
  return flight.length <= limits.distance && flight.seconds <= limits.time && flight.battery <= limits.battery;
}

std::vector<LandingSpot> landingSpots(const Terrain& map, const std::vector<CoverBox>& cover, const Vec3& from,
                                      const LandingLimits& limits, const std::function<bool(const Vec2&)>& allowed) {
  std::vector<LandingSpot> spots;
  const int n = static_cast<int>(std::min(limits.distance, std::max(0.0, limits.time - kSettle) * limits.speed) / kSpacing);
  for (int i = -n; i <= n; ++i) {
    for (int j = -n; j <= n; ++j) {
      const Vec2 p = from.head<2>() + kSpacing * Vec2(i, j);
      const LandingFlight flight = landingFlight(from, {overSpot(from, p, map, limits)}, map, limits);
      if (!inReach(flight, limits) || !allowed(p)) continue;
      LandingSpot spot = judgeLanding(map, cover, p, limits);
      if (spot.cost >= kOnBuilding) continue;
      spot.flight = flight;
      spot.cost += flight.seconds;
      spots.push_back(spot);
    }
  }
  std::sort(spots.begin(), spots.end(), [](const LandingSpot& a, const LandingSpot& b) {
    return std::make_tuple(a.cost, a.p.x(), a.p.y()) < std::make_tuple(b.cost, b.p.x(), b.p.y());  // the same order everywhere
  });
  return spots;
}

}  // namespace kestrel
