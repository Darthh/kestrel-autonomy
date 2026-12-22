#pragma once

#include <algorithm>
#include <cmath>
#include <limits>
#include <vector>

#include "kestrel/nav.hpp"

// Plane polygons as a ring of corners in order, the first not repeated.
namespace kestrel::polygon {

inline double cross(const Vec2& a, const Vec2& b) { return a.x() * b.y() - a.y() * b.x(); }

inline bool contains(const std::vector<Vec2>& ring, const Vec2& p) {
  bool in = false;
  for (std::size_t i = 0, j = ring.size() - 1; i < ring.size(); j = i++) {
    const Vec2 &u = ring[i], &v = ring[j];
    if ((u.y() > p.y()) != (v.y() > p.y()) && p.x() < (v.x() - u.x()) * (p.y() - u.y()) / (v.y() - u.y()) + u.x()) in = !in;
  }
  return in;
}

inline double segmentDistance(const Vec2& a, const Vec2& b, const Vec2& p) {
  const Vec2 ab = b - a, ap = p - a;
  const double s = ab.squaredNorm() > 0.0 ? std::clamp<double>(ap.dot(ab) / ab.squaredNorm(), 0.0, 1.0) : 0.0;
  return (ap - s * ab).norm();
}

// Metres from a point to the nearest edge, inside or out.
inline double edgeDistance(const std::vector<Vec2>& ring, const Vec2& p) {
  double best = std::numeric_limits<double>::infinity();
  for (std::size_t i = 0, j = ring.size() - 1; i < ring.size(); j = i++) best = std::min(best, segmentDistance(ring[j], ring[i], p));
  return best;
}

// Metres between the segment a-b and the nearest edge, 0 where they cross.
inline double edgeDistance(const std::vector<Vec2>& ring, const Vec2& a, const Vec2& b) {
  double best = std::numeric_limits<double>::infinity();
  for (std::size_t i = 0, j = ring.size() - 1; i < ring.size(); j = i++) {
    const Vec2 &u = ring[j], &v = ring[i];
    const double d1 = cross(b - a, u - a), d2 = cross(b - a, v - a), d3 = cross(v - u, a - u), d4 = cross(v - u, b - u);
    if (((d1 > 0.0) != (d2 > 0.0)) && ((d3 > 0.0) != (d4 > 0.0))) return 0.0;
    best = std::min({best, segmentDistance(u, v, a), segmentDistance(u, v, b), segmentDistance(a, b, u), segmentDistance(a, b, v)});
  }
  return best;
}

}  // namespace kestrel::polygon
