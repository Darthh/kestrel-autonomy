#include "kestrel/render.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <map>
#include <stdexcept>
#include <thread>

#include <Eigen/Geometry>

#include "kestrel/batch.hpp"

namespace kestrel {

namespace {

using Eigen::Matrix3f;
using Eigen::Vector2f;
using Eigen::Vector3d;
using Eigen::Vector3f;

constexpr float kNear = 0.15f;         // m
constexpr float kChunk = 160.0f;       // m, the squares triangles are sorted into
constexpr int kBand = 16;              // rows a thread fills at a time
constexpr int kShadowSize = 2048;      // texels a side
constexpr float kShadowHalf = 520.0f;  // m each way that casts and takes sharp shadows
constexpr std::uint32_t kNone = std::numeric_limits<std::uint32_t>::max();

float fract(float x) { return x - std::floor(x); }
float mix(float a, float b, float t) { return a + (b - a) * t; }
Vector3f mix(const Vector3f& a, const Vector3f& b, float t) { return a + (b - a) * t; }
float smooth(float lo, float hi, float x) {
  const float t = std::clamp((x - lo) / (hi - lo), 0.0f, 1.0f);
  return t * t * (3.0f - 2.0f * t);
}
// The same scatter everywhere: integers only.
float hash(std::int32_t a, std::int32_t b, std::int32_t c = 0) {
  std::uint32_t h = static_cast<std::uint32_t>(a) * 374761393u + static_cast<std::uint32_t>(b) * 668265263u + static_cast<std::uint32_t>(c) * 2147483647u;
  h = (h ^ (h >> 13)) * 1274126177u;
  return static_cast<float>((h ^ (h >> 16)) & 0xffffffu) / 16777216.0f;
}
float noise(float x, float y, std::int32_t seed) {
  const auto i = static_cast<std::int32_t>(std::floor(x)), j = static_cast<std::int32_t>(std::floor(y));
  const float u = fract(x), v = fract(y), a = u * u * (3 - 2 * u), b = v * v * (3 - 2 * v);
  return mix(mix(hash(i, j, seed), hash(i + 1, j, seed), a), mix(hash(i, j + 1, seed), hash(i + 1, j + 1, seed), a), b);
}

// A triangle on the image: pixel coordinates and a depth value that is larger when closer and
// changes linearly across the image.
struct Flat {
  std::array<float, 3> x, y, w;
  std::uint32_t id;
};

// Fill the rows [row0, row1) of a depth and id buffer. Triangles come in one order on every run
// and a depth within 0.01 % keeps the first, so walls that share a plane do not flicker and the
// picture does not depend on the threads.
void fill(const Flat& t, int width, int row0, int row1, float* depth, std::uint32_t* ids) {
  const float area = (t.x[1] - t.x[0]) * (t.y[2] - t.y[0]) - (t.x[2] - t.x[0]) * (t.y[1] - t.y[0]);
  if (!(std::abs(area) > 1e-9f)) return;
  const float inv = 1.0f / area;
  const int y0 = std::max(row0, static_cast<int>(std::ceil(std::min({t.y[0], t.y[1], t.y[2]}) - 0.5f)));
  const int y1 = std::min(row1 - 1, static_cast<int>(std::floor(std::max({t.y[0], t.y[1], t.y[2]}) - 0.5f)));
  const float left = std::min({t.x[0], t.x[1], t.x[2]}), right = std::max({t.x[0], t.x[1], t.x[2]});
  for (int row = y0; row <= y1; ++row) {
    const float py = static_cast<float>(row) + 0.5f;
    // The stretch of this row inside all three edges, solved rather than tested pixel by pixel.
    float from = left, to = right;
    bool empty = false;
    std::array<float, 3> k{}, c{};
    for (int e = 0; e < 3; ++e) {
      const int a = (e + 1) % 3, b = (e + 2) % 3;
      // Weight of corner e: k x + c, zero on the opposite edge.
      k[static_cast<std::size_t>(e)] = (t.y[static_cast<std::size_t>(a)] - t.y[static_cast<std::size_t>(b)]) * inv;
      c[static_cast<std::size_t>(e)] = (t.x[static_cast<std::size_t>(a)] * (t.y[static_cast<std::size_t>(b)] - py) - t.x[static_cast<std::size_t>(b)] * (t.y[static_cast<std::size_t>(a)] - py)) * inv;
      const float slope = k[static_cast<std::size_t>(e)], value = c[static_cast<std::size_t>(e)];
      if (slope > 0.0f) from = std::max(from, -value / slope);
      else if (slope < 0.0f) to = std::min(to, -value / slope);
      else if (value < 0.0f) empty = true;
    }
    if (empty) continue;
    const int x0 = std::max(0, static_cast<int>(std::ceil(std::max(from, -1.0f) - 0.5f)));
    const int x1 = std::min(width - 1, static_cast<int>(std::floor(std::min(to, static_cast<float>(width) + 1.0f) - 0.5f)));
    const float dw = k[0] * t.w[0] + k[1] * t.w[1] + k[2] * t.w[2], w0 = c[0] * t.w[0] + c[1] * t.w[1] + c[2] * t.w[2];
    const std::size_t line = static_cast<std::size_t>(row - row0) * static_cast<std::size_t>(width);
    for (int x = x0; x <= x1; ++x) {
      const float w = w0 + dw * (static_cast<float>(x) + 0.5f);
      const std::size_t at = line + static_cast<std::size_t>(x);
      if (w - depth[at] > 1e-4f * std::abs(depth[at])) {
        depth[at] = w;
        ids[at] = t.id;
      }
    }
  }
}

Vector3f corner(const RenderMesh& m, std::size_t i, int k) {
  const float* v = &m.corners[9 * i + 3 * static_cast<std::size_t>(k)];
  return {v[0], v[1], v[2]};
}

Vector3f skyColor(const Vector3f& ray, const Vector3f& sun) {
  const float day = smooth(-0.12f, 0.2f, sun.z()), up = std::clamp(ray.z(), 0.0f, 1.0f);
  const Vector3f noon = mix(Vector3f(0.74f, 0.82f, 0.88f), Vector3f(0.22f, 0.42f, 0.74f), std::pow(up, 0.55f));
  const Vector3f dusk = mix(Vector3f(0.93f, 0.62f, 0.42f), Vector3f(0.25f, 0.32f, 0.52f), std::pow(up, 0.45f));
  const Vector3f dark = mix(Vector3f(0.05f, 0.06f, 0.10f), Vector3f(0.01f, 0.015f, 0.035f), up);
  const Vector3f lit = mix(dusk, noon, smooth(0.02f, 0.3f, sun.z()));
  const float glow = std::pow(std::max(0.0f, ray.dot(sun)), 200.0f) * day;
  return (mix(dark, lit, day) + Vector3f::Constant(glow)).cwiseMin(1.0f);
}

}  // namespace

void RenderMesh::append(const RenderMesh& o) {
  corners.insert(corners.end(), o.corners.begin(), o.corners.end());
  color.insert(color.end(), o.color.begin(), o.color.end());
  label.insert(label.end(), o.label.begin(), o.label.end());
  surface.insert(surface.end(), o.surface.begin(), o.surface.end());
  object.insert(object.end(), o.object.begin(), o.object.end());
  base.insert(base.end(), o.base.begin(), o.base.end());
  if (!bays.empty() || !o.bays.empty()) {
    bays.resize(4 * (label.size() - o.label.size()));
    bays.insert(bays.end(), o.bays.begin(), o.bays.end());
    bays.resize(4 * label.size());
  }
}

void RenderMesh::check() const {
  const std::size_t n = label.size();
  if (corners.size() != 9 * n || color.size() != 3 * n || surface.size() != n || object.size() != n || base.size() != n || (!bays.empty() && bays.size() != 4 * n))
    throw std::invalid_argument("mesh columns differ in length");
  if (!std::all_of(corners.begin(), corners.end(), [](float v) { return std::isfinite(v); })) throw std::invalid_argument("mesh corners must be finite");
  for (std::size_t i = 0; i < bays.size(); i += 4)
    if (!std::all_of(&bays[i], &bays[i] + 4, [](float v) { return std::isfinite(v) && v >= 0.0f; }) || (bays[i] > 0.0f && !(bays[i + 1] > 0.0f)))
      throw std::invalid_argument("a facade needs bays and floors above 0 m");
  if (std::any_of(label.begin(), label.end(), [](std::uint8_t v) { return v > static_cast<std::uint8_t>(Label::Drone); }) ||
      std::any_of(surface.begin(), surface.end(), [](std::uint8_t v) { return v > static_cast<std::uint8_t>(Surface::Leaves); }))
    throw std::invalid_argument("unknown label or surface");
}

RenderScene::RenderScene(double side, std::vector<float> heights, int samples, std::vector<std::uint8_t> water, int water_samples)
    : side_(side), heights_(std::move(heights)), samples_(samples), water_(std::move(water)), water_samples_(water_samples) {
  if (!(side > 0.0) || samples < 2 || heights_.size() != static_cast<std::size_t>(samples) * static_cast<std::size_t>(samples) ||
      water_samples < 1 || water_.size() != static_cast<std::size_t>(water_samples) * static_cast<std::size_t>(water_samples))
    throw std::invalid_argument("the ground needs square grids of heights and water");
  RenderMesh land;
  const auto n = static_cast<std::size_t>(samples - 1);
  const auto spot = [&](std::size_t r, std::size_t c) {
    const double step = side_ / static_cast<double>(n);
    return Vector3f(static_cast<float>(-0.5 * side_ + step * static_cast<double>(c)), static_cast<float>(0.5 * side_ - step * static_cast<double>(r)),
                    heights_[r * static_cast<std::size_t>(samples_) + c]);
  };
  land.corners.reserve(18 * n * n);
  for (std::size_t r = 0; r < n; ++r)
    for (std::size_t c = 0; c < n; ++c)
      for (const auto& p : {spot(r, c), spot(r + 1, c), spot(r + 1, c + 1), spot(r, c), spot(r + 1, c + 1), spot(r, c + 1)})
        land.corners.insert(land.corners.end(), {p.x(), p.y(), p.z()});
  // Beyond the square: a flat plain to the horizon.
  const float in = static_cast<float>(0.5 * side_), out = 40000.0f;
  for (const auto& q : {std::array<float, 4>{-out, in, out, out}, {-out, -out, out, -in}, {-out, -in, -in, in}, {in, -in, out, in}})
    for (const auto& p : {Vector2f(q[0], q[1]), Vector2f(q[2], q[1]), Vector2f(q[2], q[3]), Vector2f(q[0], q[1]), Vector2f(q[2], q[3]), Vector2f(q[0], q[3])})
      land.corners.insert(land.corners.end(), {p.x(), p.y(), -1.0f});
  const std::size_t count = land.corners.size() / 9;
  land.color.assign(3 * count, 255);
  land.label.assign(count, static_cast<std::uint8_t>(Label::Ground));
  land.surface.assign(count, static_cast<std::uint8_t>(Surface::Photo));
  land.object.assign(count, 0);
  land.base.assign(count, 0.0f);
  add(land);
}

// Put triangles into squares of ground, so that a view can skip those it cannot see.
void RenderScene::sort(const RenderMesh& mesh, RenderMesh& sorted, std::vector<Chunk>& chunks) const {
  if (!mesh.bays.empty()) sorted.bays.resize(4 * sorted.size());
  std::map<std::pair<int, int>, std::vector<std::uint32_t>> squares;
  for (std::size_t i = 0; i < mesh.size(); ++i) {
    const float* v = &mesh.corners[9 * i];
    squares[{static_cast<int>(std::floor(v[0] / kChunk)), static_cast<int>(std::floor(v[1] / kChunk))}].push_back(static_cast<std::uint32_t>(i));
  }
  for (const auto& square : squares) {
    Chunk c;
    c.first = static_cast<std::uint32_t>(sorted.size());
    c.count = static_cast<std::uint32_t>(square.second.size());
    c.low = Vector3f::Constant(std::numeric_limits<float>::infinity());
    c.high = -c.low;
    for (const std::uint32_t i : square.second) {
      for (int k = 0; k < 3; ++k) {
        const Vector3f p = corner(mesh, i, k);
        c.low = c.low.cwiseMin(p);
        c.high = c.high.cwiseMax(p);
      }
      sorted.corners.insert(sorted.corners.end(), mesh.corners.begin() + 9 * static_cast<std::ptrdiff_t>(i), mesh.corners.begin() + 9 * static_cast<std::ptrdiff_t>(i) + 9);
      sorted.color.insert(sorted.color.end(), mesh.color.begin() + 3 * static_cast<std::ptrdiff_t>(i), mesh.color.begin() + 3 * static_cast<std::ptrdiff_t>(i) + 3);
      sorted.label.push_back(mesh.label[i]);
      sorted.surface.push_back(mesh.surface[i]);
      sorted.object.push_back(mesh.object[i]);
      sorted.base.push_back(mesh.base[i]);
      if (!mesh.bays.empty()) sorted.bays.insert(sorted.bays.end(), &mesh.bays[4 * i], &mesh.bays[4 * i] + 4);
    }
    chunks.push_back(c);
  }
  if (!sorted.bays.empty()) sorted.bays.resize(4 * sorted.size());
}

void RenderScene::add(const RenderMesh& mesh) {
  mesh.check();
  sort(mesh, solid_, chunks_);
  const std::lock_guard<std::mutex> lock(shadow_lock_);
  shadow_.reset();
}

void RenderScene::setPhoto(int tiles, int row, int column, int pixels, const std::uint8_t* rgb) {
  if (tiles < 1 || tiles > 64 || row < 0 || column < 0 || row >= tiles || column >= tiles || pixels < 2 || pixels > 8192)
    throw std::invalid_argument("invalid photo tile");
  if (tiles != tiles_) {
    tiles_ = tiles;
    photos_.assign(static_cast<std::size_t>(tiles) * static_cast<std::size_t>(tiles), {});
  }
  Photo photo;
  photo.pixels = pixels;
  photo.levels.emplace_back(rgb, rgb + 3 * static_cast<std::size_t>(pixels) * static_cast<std::size_t>(pixels));
  for (int size = pixels / 2; size >= 8 && photo.levels.size() < 8; size /= 2) {
    const std::vector<std::uint8_t>& big = photo.levels.back();
    std::vector<std::uint8_t> half(3 * static_cast<std::size_t>(size) * static_cast<std::size_t>(size));
    const std::size_t wide = static_cast<std::size_t>(pixels >> (photo.levels.size() - 1));
    for (std::size_t r = 0; r < static_cast<std::size_t>(size); ++r)
      for (std::size_t c = 0; c < static_cast<std::size_t>(size); ++c)
        for (std::size_t k = 0; k < 3; ++k) {
          const std::size_t at = 3 * (2 * r * wide + 2 * c) + k;
          half[3 * (r * static_cast<std::size_t>(size) + c) + k] = static_cast<std::uint8_t>((big[at] + big[at + 3] + big[at + 3 * wide] + big[at + 3 * wide + 3] + 2) / 4);
        }
    photo.levels.push_back(std::move(half));
  }
  photos_[static_cast<std::size_t>(row) * static_cast<std::size_t>(tiles) + static_cast<std::size_t>(column)] = std::move(photo);
}

void RenderScene::dropPhoto(int row, int column) {
  if (row >= 0 && column >= 0 && row < tiles_ && column < tiles_)
    photos_[static_cast<std::size_t>(row) * static_cast<std::size_t>(tiles_) + static_cast<std::size_t>(column)] = {};
}

double RenderScene::ground(double x, double y) const {
  const double n = samples_ - 1, c = std::clamp((x / side_ + 0.5) * n, 0.0, n), r = std::clamp((0.5 - y / side_) * n, 0.0, n);
  const auto c0 = static_cast<std::size_t>(std::min(c, n - 1.0)), r0 = static_cast<std::size_t>(std::min(r, n - 1.0));
  const double u = c - static_cast<double>(c0), v = r - static_cast<double>(r0);
  const auto at = [&](std::size_t i, std::size_t j) { return static_cast<double>(heights_[i * static_cast<std::size_t>(samples_) + j]); };
  return (1 - v) * ((1 - u) * at(r0, c0) + u * at(r0, c0 + 1)) + v * ((1 - u) * at(r0 + 1, c0) + u * at(r0 + 1, c0 + 1));
}

bool RenderScene::waterAt(float x, float y) const {
  const float u = x / static_cast<float>(side_) + 0.5f, v = 0.5f - y / static_cast<float>(side_);
  if (u < 0.0f || v < 0.0f || u >= 1.0f || v >= 1.0f) return false;
  const auto n = static_cast<float>(water_samples_);
  return water_[static_cast<std::size_t>(v * n) * static_cast<std::size_t>(water_samples_) + static_cast<std::size_t>(u * n)] > 127;
}

Vector3f RenderScene::photoAt(float x, float y, float footprint) const {
  Vector3f bare(0.52f, 0.50f, 0.44f);
  const float u = x / static_cast<float>(side_) + 0.5f, v = 0.5f - y / static_cast<float>(side_);
  if (tiles_ == 0 || u < 0.0f || v < 0.0f || u >= 1.0f || v >= 1.0f) return bare;
  const float tu = u * static_cast<float>(tiles_), tv = v * static_cast<float>(tiles_);
  const Photo& photo = photos_[static_cast<std::size_t>(tv) * static_cast<std::size_t>(tiles_) + static_cast<std::size_t>(tu)];
  if (photo.pixels == 0) return bare;
  const float texel = static_cast<float>(side_) / static_cast<float>(tiles_ * photo.pixels);
  const auto level = static_cast<std::size_t>(std::clamp(std::log2(std::max(footprint / texel, 1.0f)) + 0.5f, 0.0f, static_cast<float>(photo.levels.size() - 1)));
  const std::vector<std::uint8_t>& image = photo.levels[level];
  const int size = photo.pixels >> level;
  const float px = std::clamp(fract(tu) * static_cast<float>(size) - 0.5f, 0.0f, static_cast<float>(size) - 1.001f);
  const float py = std::clamp(fract(tv) * static_cast<float>(size) - 0.5f, 0.0f, static_cast<float>(size) - 1.001f);
  const auto c = static_cast<std::size_t>(px), r = static_cast<std::size_t>(py), wide = static_cast<std::size_t>(size);
  const float a = fract(px), b = fract(py);
  Vector3f out;
  for (std::size_t k = 0; k < 3; ++k) {
    const std::size_t at = 3 * (r * wide + c) + k;
    out(static_cast<Eigen::Index>(k)) = mix(mix(image[at], image[at + 3], a), mix(image[at + 3 * wide], image[at + 3 * wide + 3], a), b) / 255.0f;
  }
  return out;
}

std::shared_ptr<const RenderScene::Shadow> RenderScene::shadowFor(const Vector3f& sun, const Vector2f& focus, unsigned threads) const {
  const std::lock_guard<std::mutex> lock(shadow_lock_);
  if (shadow_ && shadow_->sun == sun && (shadow_->middle - focus).norm() < 0.25f * kShadowHalf) return shadow_;
  auto s = std::make_shared<Shadow>();
  s->sun = sun;
  // Snap the centre to a coarse grid, so the same place always gets the same shadows.
  s->middle = Vector2f(std::round(focus.x() / 100.0f) * 100.0f, std::round(focus.y() / 100.0f) * 100.0f);
  s->half = kShadowHalf;
  const Vector3f right = Vector3f(-sun.y(), sun.x(), 0.0f).normalized(), up = sun.cross(right);
  s->axes << right.transpose(), up.transpose(), sun.transpose();
  const Vector3f middle(s->middle.x(), s->middle.y(), static_cast<float>(ground(s->middle.x(), s->middle.y())));
  const float scale = 0.5f * kShadowSize / s->half;
  std::vector<Flat> flats;
  for (const Chunk& c : chunks_) {
    if (c.low.x() > middle.x() + 2 * s->half || c.high.x() < middle.x() - 2 * s->half || c.low.y() > middle.y() + 2 * s->half || c.high.y() < middle.y() - 2 * s->half) continue;
    for (std::uint32_t i = c.first; i < c.first + c.count; ++i) {
      Flat t;
      t.id = 0;
      for (int k = 0; k < 3; ++k) {
        const Vector3f p = s->axes * (corner(solid_, i, k) - middle);
        const auto at = static_cast<std::size_t>(k);
        t.x[at] = (p.x() + s->half) * scale;
        t.y[at] = (p.y() + s->half) * scale;
        t.w[at] = p.z();
      }
      const auto beyond = [](const std::array<float, 3>& v) { return std::max({v[0], v[1], v[2]}) < 0.0f || std::min({v[0], v[1], v[2]}) > kShadowSize; };
      if (!beyond(t.x) && !beyond(t.y)) flats.push_back(t);
    }
  }
  s->depth.assign(static_cast<std::size_t>(kShadowSize) * kShadowSize, -1e9f);
  std::vector<std::uint32_t> ids(s->depth.size());
  constexpr int kRows = 64;
  parallelFor(kShadowSize / kRows, threads, [&](std::size_t band) {
    const int row0 = static_cast<int>(band) * kRows;
    const std::size_t at = static_cast<std::size_t>(row0) * kShadowSize;
    for (const Flat& t : flats) fill(t, kShadowSize, row0, row0 + kRows, &s->depth[at], &ids[at]);
  });
  shadow_ = s;
  return s;
}

Picture RenderScene::render(const PinholeCamera& cam, const Daylight& light, const RenderMesh& extra, unsigned threads) const {
  if (cam.width < 1 || cam.height < 1 || cam.width > 8192 || cam.height > 8192 || !(cam.fx > 0.0) || !(cam.fy > 0.0) || !cam.eye.allFinite() ||
      !(cam.axes * cam.axes.transpose()).isIdentity(1e-3) || !(light.haze > 0.0f) || std::abs(light.sun.norm() - 1.0f) > 1e-3f)
    throw std::invalid_argument("invalid camera or light");
  extra.check();
  if (threads == 0) threads = std::max(1u, std::thread::hardware_concurrency());
  const Matrix3f axes = cam.axes.cast<float>();
  const Vector3f eye = cam.eye.cast<float>();
  const auto fx = static_cast<float>(cam.fx), fy = static_cast<float>(cam.fy), cx = static_cast<float>(cam.cx), cy = static_cast<float>(cam.cy);
  const auto wide = static_cast<float>(cam.width), tall = static_cast<float>(cam.height);
  const std::size_t fixed = solid_.size();
  const auto meshOf = [&](std::uint32_t id) -> const RenderMesh& { return id < fixed ? solid_ : extra; };
  const auto rowOf = [&](std::uint32_t id) { return id < fixed ? id : id - static_cast<std::uint32_t>(fixed); };

  // The four side planes of the view, as inward normals through the eye.
  const std::array<Vector3f, 4> planes = {
      Vector3f(axes.transpose() * Vector3f(fx, 0, cx)), Vector3f(axes.transpose() * Vector3f(-fx, 0, wide - cx)),
      Vector3f(axes.transpose() * Vector3f(0, fy, cy)), Vector3f(axes.transpose() * Vector3f(0, -fy, tall - cy))};
  const auto seen = [&](const Chunk& c) {
    const auto outermost = [&](const Vector3f& n) {
      return n.dot(Vector3f(n.x() > 0 ? c.high.x() : c.low.x(), n.y() > 0 ? c.high.y() : c.low.y(), n.z() > 0 ? c.high.z() : c.low.z()) - eye);
    };
    return std::all_of(planes.begin(), planes.end(), [&](const Vector3f& n) { return outermost(n) >= 0.0f; }) && outermost(axes.row(2).transpose()) >= kNear;
  };
  std::vector<Chunk> visible;
  for (const Chunk& c : chunks_)
    if (seen(c)) visible.push_back(c);
  for (std::uint32_t i = 0; i < extra.size(); i += 4096)
    visible.push_back({static_cast<std::uint32_t>(fixed) + i, static_cast<std::uint32_t>(std::min<std::size_t>(4096, extra.size() - i)), eye, eye});

  std::vector<std::vector<Flat>> projected(visible.size());
  parallelFor(visible.size(), threads, [&](std::size_t v) {
    for (std::uint32_t id = visible[v].first; id < visible[v].first + visible[v].count; ++id) {
      std::array<Vector3f, 4> p;  // in the camera's axes; clipping at the near plane can add a corner
      int n = 0;
      std::array<Vector3f, 3> q;
      for (int k = 0; k < 3; ++k) q[static_cast<std::size_t>(k)] = axes * (corner(meshOf(id), rowOf(id), k) - eye);
      for (std::size_t k = 0; k < 3; ++k) {
        const Vector3f &a = q[k], &b = q[(k + 1) % 3];
        if (a.z() >= kNear) p[static_cast<std::size_t>(n++)] = a;
        if ((a.z() >= kNear) != (b.z() >= kNear)) p[static_cast<std::size_t>(n++)] = a + (b - a) * ((kNear - a.z()) / (b.z() - a.z()));
      }
      for (int k = 2; k < n; ++k) {
        Flat t;
        t.id = id;
        const std::array<const Vector3f*, 3> at = {&p[0], &p[static_cast<std::size_t>(k - 1)], &p[static_cast<std::size_t>(k)]};
        for (std::size_t j = 0; j < 3; ++j) {
          const float w = 1.0f / at[j]->z();
          t.x[j] = cx + fx * at[j]->x() * w;
          t.y[j] = cy + fy * at[j]->y() * w;
          t.w[j] = w;
        }
        if (std::max({t.x[0], t.x[1], t.x[2]}) < 0.0f || std::min({t.x[0], t.x[1], t.x[2]}) > wide || std::max({t.y[0], t.y[1], t.y[2]}) < 0.0f ||
            std::min({t.y[0], t.y[1], t.y[2]}) > tall)
          continue;
        projected[v].push_back(t);
      }
    }
  });
  const int bands = (cam.height + kBand - 1) / kBand;
  std::vector<std::vector<const Flat*>> rows(static_cast<std::size_t>(bands));
  for (const auto& list : projected) {
    for (const Flat& t : list) {
      const int first = std::clamp(static_cast<int>(std::floor(std::max(std::min({t.y[0], t.y[1], t.y[2]}), 0.0f))) / kBand, 0, bands - 1);
      const int last = std::clamp(static_cast<int>(std::floor(std::min(std::max({t.y[0], t.y[1], t.y[2]}), tall))) / kBand, 0, bands - 1);
      for (int b = first; b <= last; ++b) rows[static_cast<std::size_t>(b)].push_back(&t);
    }
  }

  Picture out;
  out.width = cam.width;
  out.height = cam.height;
  const std::size_t pixels = static_cast<std::size_t>(cam.width) * static_cast<std::size_t>(cam.height);
  out.rgb.resize(3 * pixels);
  out.depth.assign(pixels, std::numeric_limits<float>::infinity());
  out.label.assign(pixels, 0);
  out.object.assign(pixels, 0);
  std::vector<float> nearness(pixels, 0.0f);
  std::vector<std::uint32_t> ids(pixels, kNone);

  const Vector3f sun = light.sun;
  const float day = smooth(-0.12f, 0.2f, sun.z());
  // Shadows around where the camera looks, or below it when it looks away from the ground.
  const Vector3f forward = axes.row(2).transpose();
  const float above = eye.z() - static_cast<float>(ground(eye.x(), eye.y()));
  const float reach = forward.z() < -0.05f ? std::min(above / -forward.z(), 0.6f * kShadowHalf) : 0.6f * kShadowHalf;
  const std::shared_ptr<const Shadow> shadow = light.shadows && sun.z() > 0.05f ? shadowFor(sun, (eye + forward * reach).head<2>(), threads) : nullptr;
  const Vector3f shadow_middle = shadow ? Vector3f(shadow->middle.x(), shadow->middle.y(), static_cast<float>(ground(shadow->middle.x(), shadow->middle.y()))) : Vector3f::Zero();
  const auto lit = [&](const Vector3f& p, const Vector3f& normal) {
    if (!shadow) return 1.0f;
    const Vector3f q = shadow->axes * (p + normal * 0.7f - shadow_middle);
    const float scale = 0.5f * kShadowSize / shadow->half, u = (q.x() + shadow->half) * scale - 0.5f, v = (q.y() + shadow->half) * scale - 0.5f;
    if (u < 1.0f || v < 1.0f || u > kShadowSize - 2 || v > kShadowSize - 2) return 1.0f;
    const auto c = static_cast<std::size_t>(u), r = static_cast<std::size_t>(v);
    const auto open = [&](std::size_t i, std::size_t j) { return shadow->depth[i * kShadowSize + j] > q.z() + 0.6f ? 0.0f : 1.0f; };
    return mix(mix(open(r, c), open(r, c + 1), fract(u)), mix(open(r + 1, c), open(r + 1, c + 1), fract(u)), fract(v));
  };

  parallelFor(static_cast<std::size_t>(bands), threads, [&](std::size_t band) {
    const int row0 = static_cast<int>(band) * kBand, row1 = std::min(cam.height, row0 + kBand);
    const std::size_t start = static_cast<std::size_t>(row0) * static_cast<std::size_t>(cam.width);
    for (const Flat* t : rows[band]) fill(*t, cam.width, row0, row1, &nearness[start], &ids[start]);
    for (int y = row0; y < row1; ++y) {
      for (int x = 0; x < cam.width; ++x) {
        const std::size_t at = static_cast<std::size_t>(y) * static_cast<std::size_t>(cam.width) + static_cast<std::size_t>(x);
        const Vector3f ray = axes.transpose() * Vector3f((static_cast<float>(x) + 0.5f - cx) / fx, (static_cast<float>(y) + 0.5f - cy) / fy, 1.0f);
        const float stretch = ray.norm();
        const Vector3f sky = skyColor(ray / stretch, sun);
        Vector3f shade = sky;
        if (ids[at] != kNone) {
          const RenderMesh& mesh = meshOf(ids[at]);
          const std::size_t row = rowOf(ids[at]);
          const float depth = 1.0f / nearness[at], distance = depth * stretch;
          const Vector3f p = eye + ray * depth;
          const Vector3f a = corner(mesh, row, 0);
          Vector3f normal = (corner(mesh, row, 1) - a).cross(corner(mesh, row, 2) - a).normalized();
          if (normal.dot(ray) > 0.0f) normal = -normal;
          const auto surface = static_cast<Surface>(mesh.surface[row]);
          if (surface == Surface::Leaves) {  // break up the few faces of a crown
            const auto rough = [&](float scale, std::int32_t seed) { return noise(p.x() * scale + p.z(), p.y() * scale - p.z(), seed) - 0.5f; };
            normal = (normal + 1.5f * Vector3f(rough(1.3f, 21), rough(1.3f, 22), rough(1.3f, 23)) + Vector3f(0, 0, 0.25f)).normalized();
          }
          const float footprint = depth / fx / std::max(0.15f, std::abs(normal.dot(ray)) / stretch);
          auto label = static_cast<Label>(mesh.label[row]);
          const std::int32_t object = mesh.object[row];
          const Vector3f tint(mesh.color[3 * row] / 255.0f, mesh.color[3 * row + 1] / 255.0f, mesh.color[3 * row + 2] / 255.0f);
          const float shadowed = lit(p, normal), direct = std::max(0.0f, normal.dot(sun)) * shadowed;
          const Vector3f warm = mix(Vector3f(1.0f, 0.62f, 0.38f), Vector3f(1.0f, 0.97f, 0.9f), smooth(0.05f, 0.4f, sun.z()));
          const Vector3f light_in = day * (warm * (0.95f * direct) + Vector3f(0.44f, 0.48f, 0.55f) * (0.75f + 0.25f * normal.z())) + Vector3f::Constant(0.045f);
          Vector3f glow = Vector3f::Zero();
          Vector3f color = tint;
          if (surface == Surface::Photo) {
            color = photoAt(p.x(), p.y(), footprint).cwiseProduct(tint);
            if (label == Label::Ground && waterAt(p.x(), p.y())) {
              label = Label::Water;
              const Vector3f bounce(ray.x(), ray.y(), std::abs(ray.z()));
              const float fresnel = 0.03f + 0.75f * std::pow(1.0f - std::abs(ray.z()) / stretch, 5.0f);
              const float ripple = 0.9f + 0.2f * noise(p.x() * 0.35f, p.y() * 0.35f, 5);
              color = mix(Vector3f(color * ripple), skyColor(bounce.normalized(), sun), fresnel);
            } else if (footprint < 0.8f) {
              // The photo is 0.6 m a pixel at best: give the ground a grain close up.
              const float fade = 1.0f - footprint / 0.8f;
              color *= 1.0f + fade * (0.16f * (noise(p.x() * 1.9f, p.y() * 1.9f, 1) - 0.5f) + 0.20f * (noise(p.x() * 9.0f, p.y() * 9.0f, 2) - 0.5f));
            }
            // The photo already holds the light of the day it was taken.
            color *= day * (0.62f + 0.38f * shadowed) * (0.75f + 0.25f * smooth(0.0f, 0.5f, sun.z())) + 0.05f;
          } else {
            if (surface == Surface::Facade) {
              const Vector2f along = Vector2f(-normal.y(), normal.x()).normalized();
              const float height = p.z() - mesh.base[row], u = along.dot(p.head<2>());
              const float style = hash(object, 11), glass = style > 0.72f ? 1.0f : 0.0f;
              const float* own = !mesh.bays.empty() && mesh.bays[4 * row] > 0.0f ? &mesh.bays[4 * row] : nullptr;
              const float bay = own ? own[0] : glass > 0 ? 1.6f : 2.6f + 1.6f * hash(object, 12), floor = own ? own[1] : 3.3f + 0.5f * hash(object, 13);
              const auto column = static_cast<std::int32_t>(std::floor(u / bay)), storey = static_cast<std::int32_t>(std::floor(height / floor));
              const float edge = glass > 0 ? 0.04f : 0.22f, fu = fract(u / bay), fv = fract(height / floor);
              const float inside = own ? (std::abs(fu - 0.5f) < 0.5f * own[2] && std::abs(fv - 0.5f) < 0.5f * own[3] ? 1.0f : 0.0f)
                                       : fu > edge && fu < 1.0f - edge && fv > (glass > 0 ? 0.08f : 0.28f) && fv < (glass > 0 ? 0.94f : 0.82f) ? 1.0f : 0.0f;
              const float share = own ? own[2] * own[3] : glass > 0 ? 0.80f : 0.30f;
              const float window = mix(inside, share, smooth(0.25f, 0.9f, footprint / bay));
              const Vector3f bounce = ray / stretch - 2.0f * normal.dot(ray / stretch) * normal;
              const Vector3f pane = mix(Vector3f(0.10f, 0.13f, 0.17f), skyColor(bounce, sun), 0.38f);
              color = mix(Vector3f(tint * (0.9f + 0.2f * hash(object, storey, column / 6))), pane, window);
              if (day < 0.6f) glow = Vector3f(1.0f, 0.78f, 0.45f) * (window * (1.0f - day) * (hash(object, storey, column) > 0.62f ? 0.8f : 0.02f));
            } else if (surface == Surface::Leaves) {
              color *= 0.75f + 0.5f * noise(p.x() * 1.7f + p.z(), p.y() * 1.7f - p.z(), object);
            }
            color = color.cwiseProduct(light_in);
          }
          const float clear = std::exp(-distance / light.haze);
          const Vector3f horizon = skyColor(Vector3f(ray.x(), ray.y(), 0.0f).normalized(), sun);
          shade = mix(horizon, Vector3f(color + glow), clear);
          out.depth[at] = depth;
          out.label[at] = static_cast<std::uint8_t>(label);
          out.object[at] = object;
        }
        for (int k = 0; k < 3; ++k) out.rgb[3 * at + static_cast<std::size_t>(k)] = static_cast<std::uint8_t>(std::lround(std::clamp(shade(k), 0.0f, 1.0f) * 255.0f));
      }
    }
  });
  return out;
}

}  // namespace kestrel
