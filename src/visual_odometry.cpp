#include "kestrel/visual_odometry.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <utility>

#include "kestrel/rng.hpp"

namespace kestrel {
namespace {

using Mat2 = Eigen::Matrix<Scalar, 2, 2>;

constexpr int kHalfWindow = 7;          // pixels either side of a corner that are tracked with it
constexpr int kTrackSteps = 12;         // Lucas-Kanade iterations per level
constexpr double kMinCorner = 1.5;      // grey levels per pixel: gradient in the weaker direction, rms over the window
constexpr double kReturnError = 0.5;    // pixels a track may miss its start by when followed back
constexpr int kMinTracks = 20;
constexpr double kMinAgreement = 0.5;   // share of the tracks that must fit one motion
constexpr double kOutlier = 1.0;        // pixels
constexpr double kTrackFloor = 0.05;    // pixels: no track is trusted to better than this
constexpr int kTrials = 60;
// Tracks in one frame err together (blur, a lens a little off), so there is less in them than their number says.
// Set on flights over real photographs, so that the velocity's error is what it is said to be or less (docs/SLAM.md).
constexpr double kCorrelated = 2.5;

// A square of the image round (x, y), between pixels: the weights are the same for all of it.
template <int Half>
using Patch = std::array<float, static_cast<std::size_t>((2 * Half + 1) * (2 * Half + 1))>;
template <int Half>
void sample(const Pyramid::Level& im, const Vec2& at, Patch<Half>& out) {
  constexpr int kSide = 2 * Half + 1;
  const int c = static_cast<int>(at.x()) - Half, r = static_cast<int>(at.y()) - Half;
  const auto fx = static_cast<float>(at.x() - Half - c), fy = static_cast<float>(at.y() - Half - r);
  const float a = (1 - fy) * (1 - fx), b = (1 - fy) * fx, d = fy * (1 - fx), e = fy * fx;
  for (int i = 0; i < kSide; ++i) {
    const float* p = &im.v[static_cast<std::size_t>(r + i) * static_cast<std::size_t>(im.width) + static_cast<std::size_t>(c)];
    const float* q = p + im.width;
    float* row = &out[static_cast<std::size_t>(i * kSide)];
    for (int k = 0; k < kSide; ++k) row[k] = a * p[k] + b * p[k + 1] + d * q[k] + e * q[k + 1];
  }
}

bool inside(const Pyramid::Level& im, double x, double y, double margin) {
  return x >= margin && y >= margin && x < im.width - 1 - margin && y < im.height - 1 - margin;  // also false for NaN
}

// Follows one point through the pyramid. False when it leaves the picture, or the window has no corner in it.
bool follow(const Pyramid& a, const Pyramid& b, const Vec2& from, Vec2& to) {
  const int top = static_cast<int>(std::min(a.levels.size(), b.levels.size())) - 1;
  for (int level = top; level >= 0; --level) {
    const auto& A = a.levels[static_cast<std::size_t>(level)];
    const auto& B = b.levels[static_cast<std::size_t>(level)];
    const double scale = 1.0 / (1 << level);
    // Levels are made by averaging 2 x 2 pixels, so their pixel centres sit half a pixel over.
    const Vec2 p = (from.array() + 0.5) * scale - 0.5;
    Vec2 q = (to.array() + 0.5) * scale - 0.5;
    if (!inside(A, p.x(), p.y(), kHalfWindow + 1.0)) {
      if (level == 0) return false;
      continue;  // too near the edge at this size: start from the guess at the next
    }
    Patch<kHalfWindow + 1> wide;
    sample<kHalfWindow + 1>(A, p, wide);
    Patch<kHalfWindow> v, gx, gy, now;
    constexpr std::size_t kSide = 2 * kHalfWindow + 1, kWide = kSide + 2;
    float xx = 0.0F, xy = 0.0F, yy = 0.0F;
    for (std::size_t r = 0; r < kSide; ++r) {
      for (std::size_t c = 0; c < kSide; ++c) {
        const std::size_t k = r * kSide + c, j = (r + 1) * kWide + c + 1;
        v[k] = wide[j];
        gx[k] = 0.5F * (wide[j + 1] - wide[j - 1]);
        gy[k] = 0.5F * (wide[j + kWide] - wide[j - kWide]);
        xx += gx[k] * gx[k];
        xy += gx[k] * gy[k];
        yy += gy[k] * gy[k];
      }
    }
    Mat2 H;
    H << xx, xy, xy, yy;
    if (H.determinant() < 1e-3 * sq(H.trace())) {
      if (level == 0) return false;
      continue;
    }
    const Mat2 inverse = H.inverse();
    for (int i = 0; i < kTrackSteps; ++i) {
      if (!inside(B, q.x(), q.y(), kHalfWindow)) {
        if (level == 0) return false;
        q = (to.array() + 0.5) * scale - 0.5;
        break;
      }
      // The windows' mean difference is taken out: exposure changes between frames.
      sample<kHalfWindow>(B, q, now);
      float mean = 0.0F;
      for (std::size_t k = 0; k < now.size(); ++k) mean += (now[k] = v[k] - now[k]);
      mean /= static_cast<float>(now.size());
      float x = 0.0F, y = 0.0F;
      for (std::size_t k = 0; k < now.size(); ++k) {
        x += gx[k] * (now[k] - mean);
        y += gy[k] * (now[k] - mean);
      }
      const Vec2 g(x, y);
      const Vec2 step = inverse * g;
      q += step;
      if (step.squaredNorm() < 1e-4) break;
    }
    to = (q.array() + 0.5) / scale - 0.5;
  }
  return inside(b.levels[0], to.x(), to.y(), kHalfWindow);
}

// A 1-2-1 blur across and down. Between pixels a sharp image is guessed wrong, always the same way for the same
// fraction of a pixel, and a steady flight would drift by it.
void smoothen(Pyramid::Level& im) {
  const auto w = static_cast<std::size_t>(im.width);
  const auto along = [&](std::size_t start, std::size_t step, int count) {
    float last = im.v[start];
    for (int i = 0; i < count; ++i) {
      float& here = im.v[start + static_cast<std::size_t>(i) * step];
      const float next = i + 1 < count ? im.v[start + static_cast<std::size_t>(i + 1) * step] : here;
      const float blurred = 0.25F * (last + 2.0F * here + next);
      last = here;
      here = blurred;
    }
  };
  for (int r = 0; r < im.height; ++r) along(static_cast<std::size_t>(r) * w, 1, im.width);
  for (int c = 0; c < im.width; ++c) along(static_cast<std::size_t>(c), w, im.height);
}

}  // namespace

Vec2 Lens::project(const Vec3& point) const {
  const Vec2 d = point.head<2>() / point.z();
  return Vec2(cx, cy) + focal * (1.0 + k1 * d.squaredNorm()) * d;
}

Vec2 Lens::direction(const Vec2& pixel) const {
  const Vec2 bent = (pixel - Vec2(cx, cy)) / focal;
  Vec2 d = bent;
  for (int i = 0; i < 20; ++i) d = bent / (1.0 + k1 * d.squaredNorm());
  return d;
}

Pyramid::Pyramid(const GreyImage& image, int count) {
  Level level{image.width, image.height, {image.pixels.begin(), image.pixels.end()}};
  smoothen(level);
  levels.push_back(std::move(level));
  while (static_cast<int>(levels.size()) < count) {
    const Level& big = levels.back();
    Level half{big.width / 2, big.height / 2, {}};
    if (std::min(half.width, half.height) < 4 * kHalfWindow) break;
    half.v.reserve(static_cast<std::size_t>(half.width) * static_cast<std::size_t>(half.height));
    for (int r = 0; r < half.height; ++r) {
      for (int c = 0; c < half.width; ++c) {
        const float* p = &big.v[static_cast<std::size_t>(2 * r) * static_cast<std::size_t>(big.width) + static_cast<std::size_t>(2 * c)];
        half.v.push_back(0.25F * (p[0] + p[1] + p[big.width] + p[big.width + 1]));
      }
    }
    levels.push_back(std::move(half));
  }
}

std::vector<Vec2> findCorners(const Pyramid& image, int cell) {
  // The gradient's second moments over a 7 x 7 window, by running sums down the columns and along the rows.
  constexpr int kHalf = 3;
  const Pyramid::Level& im = image.levels.front();
  const int w = im.width, h = im.height;
  const auto size = static_cast<std::size_t>(w) * static_cast<std::size_t>(h);
  std::vector<Eigen::Array3f> g(size, Eigen::Array3f::Zero());
  const auto idx = [w](int r, int c) { return static_cast<std::size_t>(r) * static_cast<std::size_t>(w) + static_cast<std::size_t>(c); };
  for (int r = 1; r < h - 1; ++r) {
    for (int c = 1; c < w - 1; ++c) {
      const float gx = 0.5F * (im.v[idx(r, c + 1)] - im.v[idx(r, c - 1)]), gy = 0.5F * (im.v[idx(r + 1, c)] - im.v[idx(r - 1, c)]);
      g[idx(r, c)] = {gx * gx, gx * gy, gy * gy};
    }
  }
  std::vector<Eigen::Array3f> down(size, Eigen::Array3f::Zero());
  for (int c = 0; c < w; ++c) {
    Eigen::Array3f sum = Eigen::Array3f::Zero();
    for (int r = 0; r < h; ++r) {
      sum += g[idx(r, c)];
      if (r > 2 * kHalf) sum -= g[idx(r - 2 * kHalf - 1, c)];
      if (r >= 2 * kHalf) down[idx(r - kHalf, c)] = sum;
    }
  }
  const int columns = w / cell, rows = h / cell;
  std::vector<std::pair<float, Vec2>> best(static_cast<std::size_t>(columns) * static_cast<std::size_t>(rows), {0.0F, Vec2::Zero()});
  const int margin = kHalfWindow + 2;
  const auto least = static_cast<float>(sq(kMinCorner) * sq(2 * kHalf + 1));
  for (int r = margin; r < h - margin; ++r) {
    Eigen::Array3f sum = Eigen::Array3f::Zero();
    for (int c = 0; c < w - margin; ++c) {
      sum += down[idx(r, c)];
      if (c > 2 * kHalf) sum -= down[idx(r, c - 2 * kHalf - 1)];
      const int x = c - kHalf;
      if (x < margin) continue;
      const float strength = 0.5F * (sum[0] + sum[2] - std::sqrt((sum[0] - sum[2]) * (sum[0] - sum[2]) + 4.0F * sum[1] * sum[1]));
      if (strength < least) continue;
      auto& b = best[static_cast<std::size_t>(std::min(r / cell, rows - 1)) * static_cast<std::size_t>(columns) + static_cast<std::size_t>(std::min(x / cell, columns - 1))];
      if (strength > b.first) b = {strength, Vec2(x, r)};
    }
  }
  std::vector<Vec2> out;
  for (const auto& [strength, at] : best) {
    if (strength > 0.0F) out.push_back(at);
  }
  return out;
}

std::vector<Tracked> trackPoints(const Pyramid& a, const Pyramid& b, const std::vector<Vec2>& points, const std::vector<Vec2>& guess) {
  std::vector<Tracked> out(points.size());
  for (std::size_t i = 0; i < points.size(); ++i) {
    Vec2 to = guess[i];
    if (!follow(a, b, points[i], to)) continue;
    Vec2 back = to + points[i] - guess[i];
    out[i] = {to, follow(b, a, to, back) && (back - points[i]).norm() < kReturnError};
  }
  return out;
}

VisualVelocity solveVelocity(const std::vector<Sighting>& sightings, double turn_sigma, double focal) {
  VisualVelocity out;
  const std::size_t n = sightings.size();
  out.inlier.assign(n, 0);
  if (n < static_cast<std::size_t>(kMinTracks)) {
    out.reason = "too few corners";
    return out;
  }
  // The second picture has the point at R' (point - v dt), R being the turn since the first. Times its depth, that is
  // linear in v: two equations a sighting, here in pixels.
  using Rows = Eigen::Matrix<Scalar, 2, 3>;
  std::vector<Rows> A(n);
  std::vector<Vec2> b(n);
  for (std::size_t i = 0; i < n; ++i) {
    const Sighting& s = sightings[i];
    const Mat3 back = s.turn.transpose();
    const Vec3 still = back * s.point;
    const double pixels = focal / std::max(still.z(), 1e-3);
    for (int k = 0; k < 2; ++k) {
      A[i].row(k) = pixels * s.dt * (back.row(k) - s.seen(k) * back.row(2));
      b[i](k) = pixels * (still(k) - s.seen(k) * still.z());
    }
  }
  const auto fit = [&](const auto& used, Mat3& information) {
    information.setZero();
    Vec3 right = Vec3::Zero();
    for (std::size_t i = 0; i < n; ++i) {
      if (!used(i)) continue;
      information += A[i].transpose() * A[i];
      right += A[i].transpose() * b[i];
    }
    return Vec3(information.ldlt().solve(right));
  };
  const auto miss = [&](std::size_t i, const Vec3& v) { return (A[i] * v - b[i]).norm(); };
  Rng rng(n);  // the same tracks always give the same answer
  Mat3 information;
  Vec3 best = Vec3::Zero();
  int most = 0;
  for (int trial = 0; trial < kTrials; ++trial) {
    const auto i = static_cast<std::size_t>(rng.uniform() * static_cast<double>(n)), j = static_cast<std::size_t>(rng.uniform() * static_cast<double>(n));
    if (i == j) continue;
    const Vec3 v = fit([&](std::size_t k) { return k == i || k == j; }, information);
    if (!v.allFinite()) continue;
    int agree = 0;
    for (std::size_t k = 0; k < n; ++k) agree += miss(k, v) < kOutlier;
    if (agree > most) {
      most = agree;
      best = v;
    }
  }
  double squares = 0.0;
  for (int round = 0; round < 2; ++round) {
    out.inliers = 0;
    for (std::size_t i = 0; i < n; ++i) out.inliers += (out.inlier[i] = miss(i, best) < kOutlier ? 1 : 0);
    if (out.inliers < kMinTracks || out.inliers < kMinAgreement * static_cast<double>(n)) {
      out.reason = "the tracks disagree";
      return out;
    }
    best = fit([&](std::size_t i) { return out.inlier[i] != 0; }, information);
    squares = 0.0;
    for (std::size_t i = 0; i < n; ++i) squares += out.inlier[i] != 0 ? sq(miss(i, best)) : 0.0;
  }
  const double pixel = sq(kTrackFloor) + squares / (2.0 * out.inliers - 3.0);
  out.cov = sq(kCorrelated) * pixel * information.inverse();
  // An error of the gyro looks like sideways motion of ground that far away.
  double speed = 0.0;
  for (std::size_t i = 0; i < n; ++i) speed += out.inlier[i] != 0 ? sightings[i].point.z() / sightings[i].dt / out.inliers : 0.0;
  out.cov.topLeftCorner<2, 2>() += Mat2::Identity() * sq(speed * turn_sigma);
  out.v = best;
  out.ok = out.cov.allFinite() && out.v.allFinite();
  if (!out.ok) out.reason = "no solution";
  return out;
}

}  // namespace kestrel
