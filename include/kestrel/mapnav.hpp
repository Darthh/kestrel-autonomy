#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "kestrel/nav.hpp"
#include "kestrel/planner.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

// What the ground looks like from above: a grey level everywhere, the same in every run (like
// the terrain map). Value noise at 6, 15 and 40 m gives detail at several scales. Inside a
// featureless zone (water, snow, a uniform field) it fades to flat grey. The reference map's
// registration error is drawn per run (`map_seed`), so Monte Carlo runs sample it.
class GroundTexture {
 public:
  GroundTexture(std::uint64_t seed, std::vector<Zone> featureless = {}, std::uint64_t map_seed = 0);
  // The reference map, as an orthophoto made before the flight would show it: the ground as it
  // was, placed with a slowly varying registration error.
  double map(double north, double east) const;
  Vec2 registrationError(double north, double east) const;
  // What a camera sees today: the ground as it really is, plus `change` (0 to 1) of new detail
  // at 3 m (vehicles, vegetation, shadows) that the map does not have.
  double seen(double north, double east, double change) const;

 private:
  double noise(double north, double east, double scale, std::uint64_t salt) const;
  double ground(double north, double east) const;  // the ground as it really is
  double flatness(double north, double east) const;
  std::uint64_t seed_, map_seed_;
  std::vector<Zone> featureless_;
};

// A gimballed nadir camera that keeps its image north-up using the estimated attitude, so the
// image is turned by the navigation filter's heading error.
struct MapImage {
  int pixels = 24;              // square image
  double gsd = 2.0;             // m per pixel on the ground
  std::vector<double> values;   // row-major, row = north, column = east
};

struct MapCameraSpec {
  int pixels = 24;
  double fov_deg = 60.0;        // full field of view
  double noise = 0.03;          // grey-level noise per pixel
  double change = 0.15;         // scene change since the map was made
};

// Renders what the camera sees from the true position and height, turned by `heading_error`.
// Brightness and contrast vary from frame to frame; the matcher's correlation ignores both.
MapImage renderMapImage(const GroundTexture& ground, const MapCameraSpec& spec, const Vec2& true_ne,
                        double height, double heading_error, Rng& rng);

struct MapFix {
  bool ok = false;
  Vec2 position = Vec2::Zero();  // north, east
  Mat2 cov = Mat2::Identity();
  double peak = 0.0;             // normalized cross-correlation at the match
  double runner_up = 0.0;        // best correlation away from the match
  std::string reason;            // why a match was refused
};

// Absolute position from the camera: normalized cross-correlation of the image against the
// reference map, searched over the prior's 3-sigma area (coarse grid, then a fine one around
// the best cell). A match is refused when the image has no texture, the peak is weak, or
// another place fits almost as well (repeated or featureless ground). The match does not use
// the prior except to bound the search, so an accepted fix is independent of the filter.
MapFix matchMap(const GroundTexture& ground, const MapImage& image, const Vec2& prior, const Mat2& prior_cov);

}  // namespace kestrel
