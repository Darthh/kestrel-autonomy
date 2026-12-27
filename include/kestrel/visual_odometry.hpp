#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "kestrel/math.hpp"

// A camera's velocity from two pictures: corners, tracked between them, and the motion that explains
// most of the tracks. It knows pixels, a lens, a gyro rate and how far off each corner is, and nothing
// about the simulator, so frames from a real camera go through the same code.
namespace kestrel {

struct GreyImage {
  int width = 0, height = 0;
  std::vector<std::uint8_t> pixels;  // row-major
};

// Pinhole with radial distortion. x right, y down, z forward; pixel centres at whole numbers.
struct Lens {
  int width = 320, height = 240;
  double focal = 160.0;  // pixels
  double cx = 159.5, cy = 119.5;
  double k1 = 0.0;
  Vec2 project(const Vec3& point) const;   // pixel of a point in front of the camera
  Vec2 direction(const Vec2& pixel) const;  // its x / z and y / z
};

// An image at full, half, quarter ... size, for tracking.
struct Pyramid {
  struct Level {
    int width = 0, height = 0;
    std::vector<float> v;
    float at(float x, float y) const;  // bilinear; the caller keeps it inside
  };
  std::vector<Level> levels;
  explicit Pyramid(const GreyImage& image, int count = 4);
};

// The best corner (Shi and Tomasi) of each cell of the image, where there is a good one.
std::vector<Vec2> findCorners(const Pyramid& image, int cell = 20);

struct Tracked {
  Vec2 to = Vec2::Zero();
  bool ok = false;
};
// Where each point of `a` is in `b` (pyramidal Lucas-Kanade), searched from `guess`. A track counts only
// if following it back ends where it began.
std::vector<Tracked> trackPoints(const Pyramid& a, const Pyramid& b, const std::vector<Vec2>& points, const std::vector<Vec2>& guess);

// One tracked corner: where it was as a point in the first camera's frame, where the second picture has
// it (x / z, y / z), and the time and the camera's turn between the two sightings, by the gyro. With a
// rolling shutter both depend on the rows.
struct Sighting {
  Vec3 point = Vec3::Zero();
  Vec2 seen = Vec2::Zero();
  double dt = 0.0;
  Mat3 turn = Mat3::Identity();  // second camera to first
};

struct VisualVelocity {
  bool ok = false;
  Vec3 v = Vec3::Zero();         // m/s, in the first camera's frame, the mean over the interval
  Mat3 cov = Mat3::Identity();
  std::vector<char> inlier;      // per sighting
  int inliers = 0;
  std::string reason;            // why there is no result
};

// The velocity that explains most sightings: RANSAC on pairs, then least squares. `turn_sigma` is the gyro's
// error over the interval, rad per axis, and `focal` turns angles into pixels.
VisualVelocity solveVelocity(const std::vector<Sighting>& sightings, double turn_sigma, double focal);

}  // namespace kestrel
