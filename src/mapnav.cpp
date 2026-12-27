#include "kestrel/mapnav.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <utility>

#ifndef KESTREL_ATLAS_DIR  // set by CMake; a build without it runs from the source tree
#define KESTREL_ATLAS_DIR "dashboard/live/assets/atlas"
#endif

namespace kestrel {
namespace {

constexpr double kEarthRadius = 6378137.0;  // m, WGS 84 and Web Mercator
constexpr double kE2 = 6.6943799901413165e-3;
constexpr double kDeg = kPi / 180.0;

std::string readFile(const std::string& path) {
  std::ifstream in(path, std::ios::binary);
  if (!in) throw std::runtime_error("cannot read " + path);
  return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

// The `count` numbers after "key" in the builder's site.json.
std::vector<double> jsonNumbers(const std::string& text, const std::string& key, std::size_t count) {
  const std::size_t at = text.find('"' + key + '"');
  if (at == std::string::npos) throw std::runtime_error("site.json has no " + key);
  const char* p = text.c_str() + at + key.size() + 2;
  std::vector<double> out;
  while (out.size() < count) {
    while (*p != '\0' && std::strchr(" \t\r\n:,[", *p) != nullptr) ++p;
    char* end = nullptr;
    const double v = std::strtod(p, &end);
    if (end == p || !std::isfinite(v)) throw std::runtime_error("site.json: bad " + key);
    out.push_back(v);
    p = end;
  }
  return out;
}

// Bilinear sample of a size x size grid with values at pixel centres, at image fraction (u, v).
template <typename T>
double sampleGrid(const std::vector<T>& grid, int size, const Vec2& uv) {
  if (!(uv.x() >= 0.0 && uv.x() <= 1.0 && uv.y() >= 0.0 && uv.y() <= 1.0)) return std::numeric_limits<double>::quiet_NaN();
  const double x = std::clamp(uv.x() * size - 0.5, 0.0, size - 1.0), y = std::clamp(uv.y() * size - 0.5, 0.0, size - 1.0);
  const int c = std::min(size - 2, static_cast<int>(x)), r = std::min(size - 2, static_cast<int>(y));
  const double fx = x - c, fy = y - r;
  const auto at = [&](int i, int j) { return static_cast<double>(grid[static_cast<std::size_t>(i) * static_cast<std::size_t>(size) + static_cast<std::size_t>(j)]); };
  return (1 - fy) * ((1 - fx) * at(r, c) + fx * at(r, c + 1)) + fy * ((1 - fx) * at(r + 1, c) + fx * at(r + 1, c + 1));
}

constexpr double kMinContrast = 0.02;   // image grey-level std below this: nothing to match
constexpr double kMinSeen = 0.4;        // share of the image that must show something
constexpr double kCoarseStep = 3.0;     // m
constexpr double kFineStep = 0.5;       // m
constexpr double kFineSpan = 3.0;       // m either side of the coarse peak
constexpr double kRasterCell = 1.0;     // m, or a third of a ground pixel when pixels are larger
constexpr double kMaxSearch = 150.0;    // m: a prior wider than this is not worth searching
constexpr double kFixPixels = 0.4;      // ... or this many ground pixels, when larger (measured on atlas photos)
constexpr double kPointingSigma = 0.015;  // rad, camera pointing error per axis

std::uint64_t mix(std::uint64_t x) {  // splitmix64 finaliser
  x += 0x9E3779B97F4A7C15ULL;
  x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ULL;
  x = (x ^ (x >> 27)) * 0x94D049BB133111EBULL;
  return x ^ (x >> 31);
}

double smooth(double u) { return u * u * (3.0 - 2.0 * u); }

// The reference map sampled on a grid, so each candidate's patch is bilinear lookups.
struct Raster {
  Vec2 origin;  // north, east of cell (0, 0)
  double cell = kRasterCell;
  int rows = 0, cols = 0;
  std::vector<double> v;
  double at(const Vec2& p) const {
    const double r = (p.x() - origin.x()) / cell, c = (p.y() - origin.y()) / cell;
    const int r0 = std::clamp(static_cast<int>(std::floor(r)), 0, rows - 2);
    const int c0 = std::clamp(static_cast<int>(std::floor(c)), 0, cols - 2);
    const double fr = std::clamp(r - r0, 0.0, 1.0), fc = std::clamp(c - c0, 0.0, 1.0);
    const auto idx = [this](int i, int j) { return static_cast<std::size_t>(i) * static_cast<std::size_t>(cols) + static_cast<std::size_t>(j); };
    return (1 - fr) * ((1 - fc) * v[idx(r0, c0)] + fc * v[idx(r0, c0 + 1)]) +
           fr * ((1 - fc) * v[idx(r0 + 1, c0)] + fc * v[idx(r0 + 1, c0 + 1)]);
  }
};

// Normalized cross-correlation of the image (already zero-mean, unit-norm over `use`) with the
// map patch placed at `centre`.
double correlation(const Raster& map, const std::vector<Vec2>& offsets, const std::vector<double>& image,
                   const std::vector<int>& use, const Vec2& centre) {
  double sum = 0.0, sum2 = 0.0, cross = 0.0;
  for (const int i : use) {
    const double m = map.at(centre + offsets[static_cast<std::size_t>(i)]);
    sum += m;
    sum2 += m * m;
    cross += m * image[static_cast<std::size_t>(i)];
  }
  const double n = static_cast<double>(use.size());
  const double var = sum2 - sum * sum / n;
  return var > 1e-12 ? cross / std::sqrt(var) : 0.0;  // the image term is zero-mean, so the map mean drops out
}

}  // namespace

Vec2 AtlasSite::uv(double north, double east) const {
  if (span > 0.0) return {0.5 + east / span, 0.5 - north / span};
  // Local metres to degrees on the ellipsoid at the launch point, then Web Mercator.
  const double d = 1.0 - kE2 * sq(std::sin(lat * kDeg));
  const double north_degree = kDeg * kEarthRadius * (1.0 - kE2) / std::pow(d, 1.5);
  const double east_degree = kDeg * kEarthRadius * std::cos(lat * kDeg) / std::sqrt(d);
  const double x = kEarthRadius * kDeg * (lon + east / east_degree);
  const double y = kEarthRadius * std::asinh(std::tan(kDeg * (lat + north / north_degree)));
  const auto [west, south, east_edge, north_edge] = bounds;
  return {(x - west) / (east_edge - west), (north_edge - y) / (north_edge - south)};
}

double AtlasSite::greyAt(double north, double east) const { return sampleGrid(grey, size, uv(north, east)) / 255.0; }
double AtlasSite::wetAt(double north, double east) const { return sampleGrid(water, static_cast<int>(std::sqrt(static_cast<double>(water.size()))), uv(north, east)) / 255.0; }
double AtlasSite::heightAt(double north, double east) const { return sampleGrid(heights, samples, uv(north, east)) / 10.0; }

std::vector<double> AtlasSite::elevationGrid(double step, int half) const {
  const double base = heightAt(0.0, 0.0);
  std::vector<double> grid;
  grid.reserve(static_cast<std::size_t>(sq(2 * half + 1)));
  for (int j = -half; j <= half; ++j) {
    for (int i = -half; i <= half; ++i) {
      const double h = heightAt(j * step, i * step);
      if (!std::isfinite(h)) throw std::runtime_error("the terrain grid reaches beyond the atlas site");
      grid.push_back(std::round((h - base) * 10.0) / 10.0);
    }
  }
  return grid;
}

AtlasSite loadAtlasSite(const std::string& folder, bool alternate) {
  AtlasSite site;
  const std::string meta = readFile(folder + "/site.json");
  const auto base = jsonNumbers(meta, "base", 2), bounds = jsonNumbers(meta, "bounds3857", 4);
  site.lat = base[0];
  site.lon = base[1];
  std::copy(bounds.begin(), bounds.end(), site.bounds.begin());
  site.samples = static_cast<int>(jsonNumbers(meta, "samples", 1)[0]);
  const std::string heights = readFile(folder + "/height.i16");
  if (site.samples < 2 || heights.size() != 2 * static_cast<std::size_t>(site.samples) * static_cast<std::size_t>(site.samples) ||
      !(bounds[2] > bounds[0] && bounds[3] > bounds[1]))
    throw std::runtime_error(folder + ": inconsistent site.json and height.i16");
  site.heights.resize(heights.size() / 2);
  for (std::size_t i = 0; i < site.heights.size(); ++i) {  // little-endian on disk
    const auto lo = static_cast<std::uint8_t>(heights[2 * i]), hi = static_cast<std::uint8_t>(heights[2 * i + 1]);
    site.heights[i] = static_cast<std::int16_t>(static_cast<std::uint16_t>(lo | (hi << 8)));
  }
  std::string grey, water;
  try {
    grey = readFile(folder + "/aerial.gray");
    water = readFile(folder + "/water.gray");
  } catch (const std::runtime_error&) {
    throw std::runtime_error(folder + " has no decoded photo: run `python -m kestrel_tools.atlas` from tools/");
  }
  site.size = static_cast<int>(std::lround(std::sqrt(static_cast<double>(grey.size()))));
  if (site.size < 2 || grey.size() != static_cast<std::size_t>(site.size) * static_cast<std::size_t>(site.size) || water.size() != grey.size())
    throw std::runtime_error(folder + ": aerial.gray and water.gray must be the same square size");
  if (alternate) {
    const auto photo = readFile(folder + "/observation.gray");
    if (photo.size() != grey.size()) throw std::runtime_error("observation.gray must match the atlas grid");
    site.observation.assign(photo.begin(), photo.end());
  }
  site.grey.assign(grey.begin(), grey.end());
  site.water.assign(water.begin(), water.end());
  double sum = 0.0, count = 0.0;
  for (std::size_t i = 0; i < site.grey.size(); ++i) {
    if (site.water[i] > 127) {
      sum += alternate ? site.observation[i] : site.grey[i];
      count += 1.0;
    }
  }
  if (count > 0.0) site.water_grey = sum / count / 255.0;
  return site;
}

PhotoGround loadPhotoGround(const std::string& folder) {
  PhotoGround photo;
  std::string meta, grey;
  try {
    meta = readFile(folder + "/camera.json");
    grey = readFile(folder + "/camera.gray");
  } catch (const std::runtime_error&) {
    throw std::runtime_error(folder + " has no decoded camera photo: run `python -m kestrel_tools.atlas <site>` from tools/");
  }
  const auto column = jsonNumbers(meta, "column", 6), row = jsonNumbers(meta, "row", 6);
  std::copy(column.begin(), column.end(), photo.column.begin());
  std::copy(row.begin(), row.end(), photo.row.begin());
  photo.cell = jsonNumbers(meta, "cell", 1)[0];
  PhotoGround::Level level{static_cast<int>(std::lround(std::sqrt(static_cast<double>(grey.size())))), {grey.begin(), grey.end()}};
  if (level.size < 64 || level.grey.size() != static_cast<std::size_t>(level.size) * static_cast<std::size_t>(level.size) || !(photo.cell > 0.0))
    throw std::runtime_error(folder + ": inconsistent camera.json and camera.gray");
  photo.levels.push_back(std::move(level));
  while (photo.levels.size() < 4) {
    const PhotoGround::Level& big = photo.levels.back();
    PhotoGround::Level half{big.size / 2, {}};
    half.grey.reserve(static_cast<std::size_t>(half.size) * static_cast<std::size_t>(half.size));
    for (int r = 0; r < half.size; ++r) {
      for (int c = 0; c < half.size; ++c) {
        const std::uint8_t* p = &big.grey[static_cast<std::size_t>(2 * r) * static_cast<std::size_t>(big.size) + static_cast<std::size_t>(2 * c)];
        half.grey.push_back(static_cast<std::uint8_t>((p[0] + p[1] + p[big.size] + p[big.size + 1] + 2) / 4));
      }
    }
    photo.levels.push_back(std::move(half));
  }
  return photo;
}

std::string atlasFolder(const std::string& site) { return std::string(KESTREL_ATLAS_DIR) + "/" + site; }

GroundTexture::GroundTexture(std::uint64_t seed, std::vector<Zone> featureless, std::uint64_t map_seed,
                             std::shared_ptr<const AtlasSite> site, double registration)
    : seed_(seed), map_seed_(mix(map_seed)), registration_(registration), featureless_(std::move(featureless)), site_(std::move(site)) {}

double GroundTexture::noise(double north, double east, double scale, std::uint64_t salt) const {
  const double x = north / scale, y = east / scale;
  const double fx = std::floor(x), fy = std::floor(y);
  const auto ix = static_cast<std::int64_t>(fx), iy = static_cast<std::int64_t>(fy);
  const auto corner = [&](std::int64_t i, std::int64_t j) {
    const std::uint64_t h = mix(static_cast<std::uint64_t>(i) * 0x9E3779B97F4A7C15ULL ^
                                static_cast<std::uint64_t>(j) * 0xC2B2AE3D27D4EB4FULL ^ (seed_ + salt));
    return static_cast<double>(h >> 11) * 0x1.0p-53 - 0.5;
  };
  const double u = smooth(x - fx), w = smooth(y - fy);
  return (1 - u) * ((1 - w) * corner(ix, iy) + w * corner(ix, iy + 1)) + u * ((1 - w) * corner(ix + 1, iy) + w * corner(ix + 1, iy + 1));
}

double GroundTexture::flatness(double north, double east) const {
  // 1 inside a featureless zone, fading to 0 over its last 20 m.
  double f = 0.0;
  for (const Zone& z : featureless_) {
    const double d = (Vec2(north, east) - z.center).norm();
    f = std::max(f, std::clamp((z.radius - d) / 20.0, 0.0, 1.0));
  }
  return f;
}

double GroundTexture::ground(double north, double east, bool camera) const {
  const double fade = 1.0 - 0.97 * flatness(north, east);
  if (!site_) {
    const double detail = 0.40 * noise(north, east, 40.0, 1) + 0.35 * noise(north, east, 15.0, 2) + 0.25 * noise(north, east, 6.0, 3);
    return 0.5 + 0.9 * detail * fade;
  }
  const double photo = camera && !site_->observation.empty()
      ? sampleGrid(site_->observation, site_->size, site_->uv(north, east)) / 255.0
      : site_->greyAt(north, east);
  return std::isfinite(photo) ? 0.5 + (photo - 0.5) * fade : 0.5;  // beyond the photo: no map, nothing to match
}

Vec2 GroundTexture::registrationError(double north, double east) const {
  // Smooth over a few hundred metres, about 1 m (1-sigma) per axis: orthophotos are typically
  // registered to a metre or two, and the error moves slowly across the map.
  return registration_ * Vec2(noise(north, east, 250.0, map_seed_ + 5), noise(north, east, 250.0, map_seed_ + 6));
}

double GroundTexture::map(double north, double east) const {
  const Vec2 g = registrationError(north, east);  // a feature at x appears on the map at x + g
  return ground(north - g.x(), east - g.y());
}

double GroundTexture::seen(double north, double east, double change) const {
  const double land = ground(north, east, true) + change * 0.3 * noise(north, east, 3.0, 4);
  const double wet = site_ ? site_->wetAt(north, east) : 0.0;
  if (!(wet > 0.0)) return land;  // also NaN: beyond the photo
  return (1.0 - wet) * land + wet * (site_->water_grey + 0.02 * noise(north, east, 3.0, 7));
}

MapImage renderMapImage(const GroundTexture& ground, const MapCameraSpec& spec, const Vec2& true_ne, double height,
                        double heading_error, Rng& rng) {
  MapImage img;
  img.pixels = spec.pixels;
  img.gsd = 2.0 * height * std::tan(0.5 * spec.fov_deg * kPi / 180.0) / spec.pixels;
  const double gain = 1.0 + rng.normal(0.1), offset = rng.normal(0.05);  // exposure changes
  // The gimbal points the camera to within about a degree of straight down.
  const Vec2 centre = true_ne + height * Vec2(rng.normal(kPointingSigma), rng.normal(kPointingSigma));
  const double c = std::cos(heading_error), s = std::sin(heading_error), half = 0.5 * (spec.pixels - 1);
  img.values.reserve(static_cast<std::size_t>(spec.pixels * spec.pixels));
  for (int r = 0; r < spec.pixels; ++r) {
    for (int k = 0; k < spec.pixels; ++k) {
      const double dn = (r - half) * img.gsd, de = (k - half) * img.gsd;
      const Vec2 p = centre + Vec2(c * dn - s * de, s * dn + c * de);
      img.values.push_back(gain * ground.seen(p.x(), p.y(), spec.change) + offset + rng.normal(spec.noise));
    }
  }
  return img;
}

MapFix matchMap(const GroundTexture& ground, const MapImage& image, const Vec2& prior, const Mat2& prior_cov,
                const MapMatchSpec& spec) {
  MapFix fix;
  const int n = image.pixels;
  const std::size_t count = image.values.size();
  if (n < 4 || count != static_cast<std::size_t>(n * n)) {
    fix.reason = "bad image";
    return fix;
  }
  // Every pixel that shows something, and every other one of those for the coarse search.
  std::vector<int> sparse, all;
  double mean = 0.0;
  for (int i = 0; i < n * n; ++i) {
    const double v = image.values[static_cast<std::size_t>(i)];
    if (!std::isfinite(v)) continue;
    all.push_back(i);
    if ((i / n + i % n) % 2 == 0) sparse.push_back(i);
    mean += v;
  }
  if (static_cast<double>(all.size()) < kMinSeen * static_cast<double>(count)) {
    fix.reason = "too little in view";
    return fix;
  }
  mean /= static_cast<double>(all.size());
  double norm2 = 0.0;
  for (const int i : all) norm2 += sq(image.values[static_cast<std::size_t>(i)] - mean);
  if (std::sqrt(norm2 / static_cast<double>(all.size())) < kMinContrast) {
    fix.reason = "no texture";
    return fix;
  }
  std::vector<Vec2> offsets(count);
  const double half = 0.5 * (n - 1);
  for (int r = 0; r < n; ++r) {
    for (int k = 0; k < n; ++k) offsets[static_cast<std::size_t>(r * n + k)] = Vec2((r - half) * image.gsd, (k - half) * image.gsd);
  }

  // Search the prior's 3-sigma circle, plus a little for the prior's own lag.
  const double sigma = std::sqrt(std::max(prior_cov.eigenvalues().real().maxCoeff(), 0.0));
  const double radius = std::min(3.0 * sigma + 10.0, kMaxSearch);
  const double reach = radius + half * image.gsd * std::sqrt(2.0) + kFineSpan + 2.0;
  Raster map;
  map.origin = prior - Vec2::Constant(reach);
  map.cell = std::max(kRasterCell, image.gsd / 3.0);
  map.rows = map.cols = static_cast<int>(std::ceil(2.0 * reach / map.cell)) + 2;
  map.v.reserve(static_cast<std::size_t>(map.rows) * static_cast<std::size_t>(map.cols));
  for (int r = 0; r < map.rows; ++r) {
    for (int c = 0; c < map.cols; ++c) map.v.push_back(ground.map(map.origin.x() + r * map.cell, map.origin.y() + c * map.cell));
  }

  // Coarse: every other pixel, every kCoarseStep metres. Zero-mean, unit-norm image term for each set.
  const auto normalised = [&](const std::vector<int>& use) {
    double m = 0.0, s2 = 0.0;
    for (const int i : use) m += image.values[static_cast<std::size_t>(i)];
    m /= static_cast<double>(use.size());
    std::vector<double> out(count, 0.0);
    for (const int i : use) {
      out[static_cast<std::size_t>(i)] = image.values[static_cast<std::size_t>(i)] - m;
      s2 += sq(out[static_cast<std::size_t>(i)]);
    }
    for (const int i : use) out[static_cast<std::size_t>(i)] /= std::sqrt(s2);
    return out;
  };
  const std::vector<double> coarse_img = normalised(sparse), fine_img = normalised(all);
  std::vector<std::pair<double, Vec2>> scores;
  const int steps = static_cast<int>(radius / kCoarseStep);
  for (int i = -steps; i <= steps; ++i) {
    for (int j = -steps; j <= steps; ++j) {
      const Vec2 d(i * kCoarseStep, j * kCoarseStep);
      if (d.norm() > radius) continue;
      scores.emplace_back(correlation(map, offsets, coarse_img, sparse, prior + d), d);
    }
  }
  if (scores.empty()) {
    fix.reason = "no search area";
    return fix;
  }
  const auto best = *std::max_element(scores.begin(), scores.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
  double runner_up = -1.0;
  for (const auto& [score, d] : scores) {
    if ((d - best.second).norm() > spec.lobe) runner_up = std::max(runner_up, score);
  }

  // Fine: every pixel, every kFineStep metres around the coarse peak.
  Vec2 at = prior + best.second;
  double peak = -1.0;
  const int fine = static_cast<int>(kFineSpan / kFineStep);
  for (int i = -fine; i <= fine; ++i) {
    for (int j = -fine; j <= fine; ++j) {
      const Vec2 p = prior + best.second + Vec2(i * kFineStep, j * kFineStep);
      const double score = correlation(map, offsets, fine_img, all, p);
      if (score > peak) {
        peak = score;
        at = p;
      }
    }
  }
  fix.peak = peak;
  fix.runner_up = runner_up;
  if (peak < spec.min_peak) {
    fix.reason = "weak match";
  } else if (best.first - runner_up < spec.min_lead) {
    fix.reason = "ambiguous";
  } else {
    fix.ok = true;
    fix.position = at;
    fix.cov = Mat2::Identity() * sq(std::max(spec.sigma, kFixPixels * image.gsd));
  }
  return fix;
}

}  // namespace kestrel
