#include "kestrel/buildings.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

#include "kestrel/polygon.hpp"

namespace kestrel {

namespace {
constexpr double kCell = 50.0;         // m
constexpr double kMaxSpan = 60000.0;   // m each way: bounds the index grid
constexpr double kMaxWidth = 2000.0;   // m, one building: bounds the cells it is listed in
constexpr double kInf = std::numeric_limits<double>::infinity();
constexpr double kHair = 1e-6;         // m: more than rounding can put a wall outside its box

using polygon::cross;

bool contains(const Building& b, const Vec2& p) { return polygon::contains(b.ring, p); }
}  // namespace

double footprintDistance(const Building& building, const Vec2& p) { return contains(building, p) ? 0.0 : polygon::edgeDistance(building.ring, p); }

namespace {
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
  boxes_.reserve(list_.size());
  cells_.resize(static_cast<std::size_t>(rows_) * static_cast<std::size_t>(cols_));
  for (std::size_t k = 0; k < list_.size(); ++k) {
    Vec2 a = Vec2::Constant(kInf), b = Vec2::Constant(-kInf);
    for (const Vec2& p : list_[k].ring) {
      a = a.cwiseMin(p);
      b = b.cwiseMax(p);
    }
    if ((b - a).maxCoeff() > kMaxWidth) throw std::invalid_argument("a building is at most 2 km across");
    boxes_.push_back({a - Vec2::Constant(kHair), b + Vec2::Constant(kHair)});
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

template <class F>
void Buildings::eachWithin(const Vec2& p, double radius, F visit) const {
  const auto [i0, j0] = cellOf(p.x() - radius, p.y() - radius);
  const auto [i1, j1] = cellOf(p.x() + radius, p.y() + radius);
  for (int i = std::max(i0, 0); i <= std::min(i1, rows_ - 1); ++i)
    for (int j = std::max(j0, 0); j <= std::min(j1, cols_ - 1); ++j)
      for (const int k : *at(i, j)) {
        const Box& box = boxes_[static_cast<std::size_t>(k)];
        if ((box.low - p).cwiseMax(p - box.high).cwiseMax(0.0).squaredNorm() <= radius * radius) visit(list_[static_cast<std::size_t>(k)]);
      }
}

double Buildings::roof(double north, double east) const {
  double best = -kInf;
  eachWithin(Vec2(north, east), 0.0, [&](const Building& b) {
    if (b.top > best && contains(b, Vec2(north, east))) best = b.top;
  });
  return best;
}

double Buildings::roofWithin(const Vec2& p, double radius) const {
  double best = -kInf;
  eachWithin(p, radius, [&](const Building& b) {
    if (b.top > best && footprintDistance(b, p) < radius) best = b.top;
  });
  return best;
}

double Buildings::clearance(const Vec3& p, double radius) const {
  double best = radius;
  const double up = -p.z();
  eachWithin(p.head<2>(), radius, [&](const Building& b) {
    const double over = std::max({b.base - up, up - b.top, 0.0});
    if (over < best) best = std::min(best, std::hypot(over, footprintDistance(b, p.head<2>())));
  });
  return best;
}

double Buildings::room(const Vec2& p, double radius) const {
  double best = radius;
  eachWithin(p, radius, [&](const Building& b) { best = std::min(best, footprintDistance(b, p)); });
  return best;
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
  // Whether the ray passes over a building's box before `end`: where it is between the box's two sides, each way.
  const auto passes = [&](const Box& box, double end) {
    double from = -kHair, to = end + kHair;
    for (int axis = 0; axis < 2; ++axis) {
      if (d[axis] == 0.0) {
        if (o[axis] < box.low[axis] || o[axis] > box.high[axis]) return false;
        continue;
      }
      const double s0 = (box.low[axis] - o[axis]) / d[axis], s1 = (box.high[axis] - o[axis]) / d[axis];
      from = std::max(from, std::min(s0, s1));
      to = std::min(to, std::max(s0, s1));
    }
    return from <= to;
  };
  double entered = 0.0;
  for (int left = std::abs(ei - i) + std::abs(ej - j) + 1; left > 0 && entered <= std::min(best, max_range); --left) {
    if (const auto* near = at(i, j))
      for (const int k : *near) {
        if (passes(boxes_[static_cast<std::size_t>(k)], std::min(best, max_range))) best = std::min(best, enter(list_[static_cast<std::size_t>(k)], origin, dir, max_range));
      }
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

}  // namespace kestrel
