#include "kestrel/mapnav.hpp"

#include <algorithm>
#include <cmath>
#include <utility>

namespace kestrel {
namespace {

constexpr double kMinContrast = 0.02;   // image grey-level std below this: nothing to match
constexpr double kMinPeak = 0.6;        // weakest correlation accepted
constexpr double kMinLead = 0.12;       // the match must beat any other place by this much
constexpr double kLobe = 8.0;           // m: correlations closer than this belong to the peak
constexpr double kCoarseStep = 3.0;     // m
constexpr double kFineStep = 0.5;       // m
constexpr double kFineSpan = 3.0;       // m either side of the coarse peak
constexpr double kRasterCell = 1.0;     // m
constexpr double kMaxSearch = 150.0;    // m: a prior wider than this is not worth searching
constexpr double kFixSigma = 1.4;       // m, 1-sigma of an accepted fix (measured in MapNav tests)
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
  int rows = 0, cols = 0;
  std::vector<double> v;
  double at(const Vec2& p) const {
    const double r = (p.x() - origin.x()) / kRasterCell, c = (p.y() - origin.y()) / kRasterCell;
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

GroundTexture::GroundTexture(std::uint64_t seed, std::vector<Zone> featureless, std::uint64_t map_seed)
    : seed_(seed), map_seed_(mix(map_seed)), featureless_(std::move(featureless)) {}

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

double GroundTexture::ground(double north, double east) const {
  const double detail = 0.40 * noise(north, east, 40.0, 1) + 0.35 * noise(north, east, 15.0, 2) + 0.25 * noise(north, east, 6.0, 3);
  return 0.5 + 0.9 * detail * (1.0 - 0.97 * flatness(north, east));
}

Vec2 GroundTexture::registrationError(double north, double east) const {
  // Smooth over a few hundred metres, about 1 m (1-sigma) per axis: orthophotos are typically
  // registered to a metre or two, and the error moves slowly across the map.
  return 5.0 * Vec2(noise(north, east, 250.0, map_seed_ + 5), noise(north, east, 250.0, map_seed_ + 6));
}

double GroundTexture::map(double north, double east) const {
  const Vec2 g = registrationError(north, east);  // a feature at x appears on the map at x + g
  return ground(north - g.x(), east - g.y());
}

double GroundTexture::seen(double north, double east, double change) const {
  return ground(north, east) + change * 0.3 * noise(north, east, 3.0, 4);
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

MapFix matchMap(const GroundTexture& ground, const MapImage& image, const Vec2& prior, const Mat2& prior_cov) {
  MapFix fix;
  const int n = image.pixels;
  const std::size_t count = image.values.size();
  if (n < 4 || count != static_cast<std::size_t>(n * n)) {
    fix.reason = "bad image";
    return fix;
  }
  double mean = 0.0;
  for (const double v : image.values) mean += v;
  mean /= static_cast<double>(count);
  std::vector<double> centred(count);
  double norm2 = 0.0;
  for (std::size_t i = 0; i < count; ++i) {
    centred[i] = image.values[i] - mean;
    norm2 += centred[i] * centred[i];
  }
  if (std::sqrt(norm2 / static_cast<double>(count)) < kMinContrast) {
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
  map.rows = map.cols = static_cast<int>(std::ceil(2.0 * reach / kRasterCell)) + 2;
  map.v.reserve(static_cast<std::size_t>(map.rows) * static_cast<std::size_t>(map.cols));
  for (int r = 0; r < map.rows; ++r) {
    for (int c = 0; c < map.cols; ++c) map.v.push_back(ground.map(map.origin.x() + r * kRasterCell, map.origin.y() + c * kRasterCell));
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
  std::vector<int> sparse, all;
  for (int r = 0; r < n; ++r) {
    for (int k = 0; k < n; ++k) {
      all.push_back(r * n + k);
      if ((r + k) % 2 == 0) sparse.push_back(r * n + k);
    }
  }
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
    if ((d - best.second).norm() > kLobe) runner_up = std::max(runner_up, score);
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
  if (peak < kMinPeak) {
    fix.reason = "weak match";
  } else if (best.first - runner_up < kMinLead) {
    fix.reason = "ambiguous";
  } else {
    fix.ok = true;
    fix.position = at;
    fix.cov = Mat2::Identity() * sq(kFixSigma);
  }
  return fix;
}

}  // namespace kestrel
