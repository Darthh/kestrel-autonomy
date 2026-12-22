#include "kestrel/buildings.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace kestrel {

namespace {
constexpr double kCell = 50.0;         // m
constexpr double kMaxSpan = 60000.0;   // m each way: bounds the index grid
constexpr double kMaxWidth = 2000.0;   // m, one building: bounds the cells it is listed in
constexpr double kInf = std::numeric_limits<double>::infinity();

double cross(const Vec2& a, const Vec2& b) { return a.x() * b.y() - a.y() * b.x(); }

bool contains(const Building& b, const Vec2& p) {
  bool in = false;
  for (std::size_t i = 0, j = b.ring.size() - 1; i < b.ring.size(); j = i++) {
    const Vec2 &u = b.ring[i], &v = b.ring[j];
    if ((u.y() > p.y()) != (v.y() > p.y()) && p.x() < (v.x() - u.x()) * (p.y() - u.y()) / (v.y() - u.y()) + u.x()) in = !in;
  }
  return in;
}

double edgeDistance(const Building& b, const Vec2& p) {
  double best = kInf;
  for (std::size_t i = 0, j = b.ring.size() - 1; i < b.ring.size(); j = i++) {
    const Vec2 ab = b.ring[i] - b.ring[j], ap = p - b.ring[j];
    const double s = ab.squaredNorm() > 0.0 ? std::clamp(ap.dot(ab) / ab.squaredNorm(), 0.0, 1.0) : 0.0;
    best = std::min(best, (ap - s * ab).norm());
  }
  return best;
}

// Where the ray is first inside the prism, or infinity. Heights bound one interval of the ray and
// each pair of wall crossings another.
double enter(const Building& b, const Vec3& origin, const Vec3& dir, double max_range) {
  double lo = 0.0, hi = max_range;
  const double up = -origin.z(), rise = -dir.z();
  if (std::abs(rise) < 1e-12) {
    if (up < b.base || up > b.top) return kInf;
  } else {
    const double s0 = (b.base - up) / rise, s1 = (b.top - up) / rise;
    lo = std::max(lo, std::min(s0, s1));
    hi = std::min(hi, std::max(s0, s1));
  }
  if (lo > hi) return kInf;
  const Vec2 o = origin.head<2>(), d = dir.head<2>();
  if (contains(b, o + lo * d)) return lo;
  double best = kInf;
  for (std::size_t i = 0, j = b.ring.size() - 1; i < b.ring.size(); j = i++) {
    const Vec2 wall = b.ring[i] - b.ring[j], to = b.ring[j] - o;
    const double det = cross(d, wall);
    if (std::abs(det) < 1e-12) continue;  // along the wall: its neighbours catch the ray
    const double s = cross(to, wall) / det, w = cross(to, d) / det;
    if (w >= 0.0 && w <= 1.0 && s >= lo && s <= hi) best = std::min(best, s);
  }
  return best;
}
}  // namespace

Buildings::Buildings(std::vector<Building> list) : list_(std::move(list)) {
  if (list_.empty()) return;
  Vec2 high = Vec2::Constant(-kInf);
  low_ = Vec2::Constant(kInf);
  for (const Building& b : list_) {
    if (b.ring.size() < 3 || !(b.top > b.base) || !std::isfinite(b.base) || !std::isfinite(b.top))
      throw std::invalid_argument("a building needs three corners and a top above its base");
    for (const Vec2& p : b.ring) {
      if (!p.allFinite()) throw std::invalid_argument("invalid building corner");
      low_ = low_.cwiseMin(p);
      high = high.cwiseMax(p);
    }
  }
  if ((high - low_).maxCoeff() > kMaxSpan) throw std::invalid_argument("buildings lie too far apart");
  rows_ = static_cast<int>((high.x() - low_.x()) / kCell) + 1;
  cols_ = static_cast<int>((high.y() - low_.y()) / kCell) + 1;
  cells_.resize(static_cast<std::size_t>(rows_) * static_cast<std::size_t>(cols_));
  for (std::size_t k = 0; k < list_.size(); ++k) {
    Vec2 a = Vec2::Constant(kInf), b = Vec2::Constant(-kInf);
    for (const Vec2& p : list_[k].ring) {
      a = a.cwiseMin(p);
      b = b.cwiseMax(p);
    }
    if ((b - a).maxCoeff() > kMaxWidth) throw std::invalid_argument("a building is at most 2 km across");
    const auto [i0, j0] = cellOf(a.x(), a.y());
    const auto [i1, j1] = cellOf(b.x(), b.y());
    for (int i = i0; i <= i1; ++i)
      for (int j = j0; j <= j1; ++j)
        cells_[static_cast<std::size_t>(i) * static_cast<std::size_t>(cols_) + static_cast<std::size_t>(j)].push_back(static_cast<int>(k));
  }
}

std::pair<int, int> Buildings::cellOf(double north, double east) const {
  return {static_cast<int>(std::floor((north - low_.x()) / kCell)), static_cast<int>(std::floor((east - low_.y()) / kCell))};
}

const std::vector<int>* Buildings::at(int i, int j) const {
  if (i < 0 || j < 0 || i >= rows_ || j >= cols_) return nullptr;
  return &cells_[static_cast<std::size_t>(i) * static_cast<std::size_t>(cols_) + static_cast<std::size_t>(j)];
}

double Buildings::roof(double north, double east) const {
  double best = -kInf;
  const auto [i, j] = cellOf(north, east);
  if (const auto* near = at(i, j))
    for (const int k : *near) {
      const Building& b = list_[static_cast<std::size_t>(k)];
      if (b.top > best && contains(b, Vec2(north, east))) best = b.top;
    }
  return best;
}

bool Buildings::touches(const Vec3& p, double radius) const {
  const Vec2 q = p.head<2>();
  const auto [i0, j0] = cellOf(q.x() - radius, q.y() - radius);
  const auto [i1, j1] = cellOf(q.x() + radius, q.y() + radius);
  for (int i = i0; i <= i1; ++i)
    for (int j = j0; j <= j1; ++j)
      if (const auto* near = at(i, j))
        for (const int k : *near) {
          const Building& b = list_[static_cast<std::size_t>(k)];
          if (-p.z() < b.base - radius || -p.z() > b.top + radius) continue;
          if (contains(b, q) || edgeDistance(b, q) < radius) return true;
        }
  return false;
}

double Buildings::raycast(const Vec3& origin, const Vec3& dir, double max_range) const {
  double best = kInf;
  if (list_.empty()) return std::numeric_limits<double>::quiet_NaN();
  const Vec2 o = origin.head<2>(), d = dir.head<2>();
  auto [i, j] = cellOf(o.x(), o.y());
  const auto [ei, ej] = cellOf(o.x() + max_range * d.x(), o.y() + max_range * d.y());
  // Walk the cells the ray crosses, nearest first (Amanatides and Woo).
  const int si = d.x() > 0.0 ? 1 : -1, sj = d.y() > 0.0 ? 1 : -1;
  const auto edge = [](double from, double low, int cell, int step, double slope) {
    return slope == 0.0 ? kInf : (low + (cell + (step > 0 ? 1 : 0)) * kCell - from) / slope;
  };
  double ti = edge(o.x(), low_.x(), i, si, d.x()), tj = edge(o.y(), low_.y(), j, sj, d.y());
  const double di = d.x() == 0.0 ? kInf : kCell / std::abs(d.x()), dj = d.y() == 0.0 ? kInf : kCell / std::abs(d.y());
  double entered = 0.0;
  for (int left = std::abs(ei - i) + std::abs(ej - j) + 1; left > 0 && entered <= std::min(best, max_range); --left) {
    if (const auto* near = at(i, j))
      for (const int k : *near) best = std::min(best, enter(list_[static_cast<std::size_t>(k)], origin, dir, max_range));
    if (ti < tj) {
      entered = ti;
      ti += di;
      i += si;
    } else {
      entered = tj;
      tj += dj;
      j += sj;
    }
  }
  return best <= max_range ? best : std::numeric_limits<double>::quiet_NaN();
}

bool Buildings::between(const Vec3& a, const Vec3& b) const {
  const double d = (b - a).norm();
  return d > 1e-6 && std::isfinite(raycast(a, (b - a) / d, d));
}

std::vector<Zone> Buildings::keepOuts(double level, double clearance) const {
  std::vector<Zone> out;
  for (const Building& b : list_) {
    if (b.top <= level - clearance || b.base >= level + clearance) continue;
    // The longest line between two corners is the axis; circles along it cover the width.
    Vec2 p = b.ring[0], q = b.ring[1];
    for (std::size_t i = 0; i < b.ring.size(); ++i)
      for (std::size_t j = i + 1; j < b.ring.size(); ++j)
        if ((b.ring[i] - b.ring[j]).norm() > (p - q).norm()) {
          p = b.ring[i];
          q = b.ring[j];
        }
    const double length = std::max(1e-6, (q - p).norm());
    const Vec2 along = (q - p) / length;
    double left = 0.0, right = 0.0;
    for (const Vec2& c : b.ring) {
      left = std::min(left, cross(along, c - p));
      right = std::max(right, cross(along, c - p));
    }
    const double width = right - left;
    const int n = std::max(1, static_cast<int>(std::ceil(length / std::max(width, 10.0) - 1e-6)));
    const Vec2 start = p + 0.5 * (left + right) * Vec2(-along.y(), along.x());
    for (int k = 0; k < n; ++k) {
      Zone z;
      z.center = start + along * (length * (k + 0.5) / n);
      z.radius = std::hypot(0.5 * length / n, 0.5 * width);
      out.push_back(z);
    }
  }
  return out;
}

}  // namespace kestrel
