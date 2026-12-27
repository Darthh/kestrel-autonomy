#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/nav.hpp"
#include "kestrel/planner.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

// A field site of the ground station's atlas (dashboard/live/assets/atlas/<site>/): a north-up
// aerial photo and a height grid in Web Mercator around a launch point, which is the local
// north/east origin. The geometry is FieldSite's in dashboard/live/geography.mjs.
struct AtlasSite {
  double lat = 0.0, lon = 0.0;              // launch point, degrees
  std::array<double, 4> bounds{};           // Web Mercator metres: west, south, east, north
  int size = 0;                             // photo pixels per side
  std::vector<std::uint8_t> grey, water;    // photo grey level; 255 where the census maps water, on a grid of its own size
  std::vector<std::uint8_t> observation;   // optional independent camera raster on the same grid
  double water_grey = 0.3;                  // mean grey of the photo's water, 0 to 1
  int samples = 0;                          // height samples per side
  std::vector<std::int16_t> heights;        // decimetres; rows north to south, like the photo
  double span = 0.0;                        // m: a square this wide round the launch point on the local plane, instead of `bounds`

  // Image fraction at a local point: u from west to east, v from north to south (0 to 1 inside).
  Vec2 uv(double north, double east) const;
  // Bilinear, pixel-centred samples; NaN outside the site.
  double greyAt(double north, double east) const;   // 0 to 1
  double wetAt(double north, double east) const;    // 0 land to 1 water
  double heightAt(double north, double east) const; // m above NAVD 88
  // Heights relative to the launch point, south to north then west to east, `step` m apart and `half`
  // steps out from it. 65 x 65 are a Scenario::elevation_grid, sampled as the ground station's mission planner does.
  std::vector<double> elevationGrid(double step, int half = 32) const;
};

// Reads site.json and height.i16, plus aerial.gray and water.gray, the raw grey levels that
// `python -m kestrel_tools.atlas <site>` decodes from the site's aerial.webp and water.png.
AtlasSite loadAtlasSite(const std::string& folder, bool alternate = false);
// The folder of a named site in the source tree's atlas.
std::string atlasFolder(const std::string& site);

// The photo the camera looks at: camera.gray and camera.json beside an atlas site's map, which
// `python -m kestrel_tools.atlas <site>` cuts out of KestrelBeam's 2024 photos.
struct PhotoGround {
  struct Level {
    int size = 0;
    std::vector<std::uint8_t> grey;
  };
  std::vector<Level> levels;               // full size, then halved
  std::array<double, 6> column{}, row{};   // a local point's pixel: weights of 1, n, e, n e, n n, e e
  double cell = 0.6;                       // m per pixel at full size
  Vec2 pixel(double north, double east) const;     // at full size
  float at(double x, double y, int level) const;  // the grey level at such a pixel, 0 to 255; below 0 outside the photo
};
PhotoGround loadPhotoGround(const std::string& folder);

// What the ground looks like from above: a grey level everywhere, the same in every run (like
// the terrain map). Value noise at 6, 15 and 40 m gives detail at several scales, unless an
// atlas site is given: then it is the site's real aerial photo. Inside a featureless zone
// (water, snow, a uniform field) it fades to flat grey. The reference map's registration error
// is drawn per run (`map_seed`), so Monte Carlo runs sample it.
class GroundTexture {
 public:
  // `registration`: how far that error reaches, in units of about 0.2 m (1 sigma). 0 for a real map, which has its own.
  GroundTexture(std::uint64_t seed, std::vector<Zone> featureless = {}, std::uint64_t map_seed = 0,
                std::shared_ptr<const AtlasSite> site = nullptr, double registration = 5.0);
  // The reference map, as an orthophoto made before the flight would show it: the ground as it
  // was, placed with a slowly varying registration error.
  double map(double north, double east) const;
  Vec2 registrationError(double north, double east) const;
  // What a camera sees today: the ground as it really is, plus `change` (0 to 1) of new detail
  // at 3 m (vehicles, vegetation, shadows) that the map does not have. On an atlas site's
  // water it sees a fresh, nearly uniform surface: waves and glint are never the photo's.
  double seen(double north, double east, double change) const;

 private:
  double noise(double north, double east, double scale, std::uint64_t salt) const;
  double ground(double north, double east, bool camera = false) const;  // the ground as it really is
  double flatness(double north, double east) const;
  std::uint64_t seed_, map_seed_;
  double registration_;
  std::vector<Zone> featureless_;
  std::shared_ptr<const AtlasSite> site_;
};

// A gimballed nadir camera that keeps its image north-up using the estimated attitude, so the
// image is turned by the navigation filter's heading error.
struct MapImage {
  int pixels = 24;              // square image
  double gsd = 2.0;             // m per pixel on the ground
  std::vector<double> values;   // row-major, row = north, column = east; not a number where nothing was seen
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
// What counts as a match, and how good it is. The defaults suit an image from the map's own photo.
struct MapMatchSpec {
  double min_peak = 0.6;   // weakest correlation accepted
  double min_lead = 0.12;  // the match must beat any other place by this much
  double lobe = 8.0;       // m: correlations closer than this belong to the peak
  double sigma = 1.4;      // m, 1-sigma of an accepted fix (measured in MapNav tests)
};
MapFix matchMap(const GroundTexture& ground, const MapImage& image, const Vec2& prior, const Mat2& prior_cov,
                const MapMatchSpec& spec = {});

}  // namespace kestrel
