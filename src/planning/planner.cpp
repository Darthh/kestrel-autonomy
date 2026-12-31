#include "kestrel/planner.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <queue>
#include <tuple>

#include "kestrel/polygon.hpp"

namespace kestrel {

double zoneDepth(const Vec2& p, const std::vector<Zone>& zones, double margin, double t) {
  double deepest = -std::numeric_limits<double>::infinity();
  for (const auto& z : zones) {
    if (z.activeAt(t)) deepest = std::max(deepest, z.depth(p, margin));
  }
  return deepest;
}

std::optional<Vec2> straightOut(const Vec2& start, const std::vector<Zone>& zones, double margin, double t) {
  const double depth = zoneDepth(start, zones, margin, t);
  if (!(depth > 0.0)) return std::nullopt;
  constexpr double kStep = 1e-3;  // m
  constexpr double kClear = 6.0;  // m past the margin: the vehicle turns for the next point that much early
  const auto slope = [&](const Vec2& d) { return (zoneDepth(start + d, zones, margin, t) - zoneDepth(start - d, zones, margin, t)) / (2.0 * kStep); };
  const Vec2 out = start - (depth + kClear) * Vec2(slope({kStep, 0.0}), slope({0.0, kStep}));
  return insideAnyZone(out, zones, margin, t) ? std::nullopt : std::optional(out);
}

double Zone::depth(const Vec2& p, double margin) const {
  if (ring.empty() && !keep_in) return radius + margin - (p - center).norm();
  const double inside = ring.empty() ? radius - (p - center).norm() : (polygon::contains(ring, p) ? 1.0 : -1.0) * polygon::edgeDistance(ring, p);
  return (keep_in ? -inside : inside) + margin;
}

Zone areaZone(std::vector<Vec2> ring, bool keep_in) {
  Zone z;
  for (const Vec2& p : ring) z.center += p / static_cast<double>(ring.size());
  for (const Vec2& p : ring) z.radius = std::max<double>(z.radius, (p - z.center).norm());
  z.ring = std::move(ring);
  z.keep_in = keep_in;
  return z;
}

bool coveredByAny(const Vec2& p, const std::vector<Zone>& zones, double t) {
  return std::any_of(zones.begin(), zones.end(), [&](const Zone& z) { return z.covers(p, t); });
}

double costlyLength(const Vec2& a, const Vec2& b, const std::vector<Zone>& costly, double t) {
  if (costly.empty()) return 0.0;
  const double len = (b - a).norm();
  const int n = std::max(1, static_cast<int>(std::ceil(len / 2.0)));
  int inside = 0;
  for (int k = 0; k < n; ++k) inside += coveredByAny(a + (b - a) * ((k + 0.5) / n), costly, t) ? 1 : 0;
  return len * inside / n;
}

bool insideAnyZone(const Vec2& p, const std::vector<Zone>& zones, double margin, double t) {
  for (const auto& z : zones) {
    if (z.activeAt(t) && z.depth(p, margin) > 0.0) return true;
  }
  return false;
}

bool segmentClear(const Vec2& a, const Vec2& b, const std::vector<Zone>& zones, double margin, double t) {
  const Vec2 ab = b - a;
  const double len2 = ab.squaredNorm();
  for (const auto& z : zones) {
    if (!z.activeAt(t)) continue;
    if (z.keep_in || !z.ring.empty()) {
      // Both ends clear, and no edge in between: a circle bulges outward, so its ends decide.
      if (z.depth(a, margin) > 0.0 || z.depth(b, margin) > 0.0 || (!z.ring.empty() && polygon::edgeDistance(z.ring, a, b) < margin)) return false;
      continue;
    }
    const double s = len2 > 0.0 ? std::clamp((z.center - a).dot(ab) / len2, 0.0, 1.0) : 0.0;
    if ((a + s * ab - z.center).norm() < z.radius + margin) return false;
  }
  return true;
}

std::vector<Vec2> planPath(const Vec2& start, const Vec2& goal, const std::vector<Zone>& zones, double margin,
                           double t, double cell, const std::vector<Zone>& costly, double costly_weight) {
  const bool weigh = costly_weight > 0.0 && costlyLength(start, goal, costly, t) > 0.0;
  if (!weigh && segmentClear(start, goal, zones, margin, t)) return {goal};
  if (insideAnyZone(goal, zones, margin, t)) return {};

  // Grid covering start, goal and every active zone, with room to go around.
  Vec2 lo = start.cwiseMin(goal), hi = start.cwiseMax(goal);
  for (const auto* set : {&zones, &costly}) {
    for (const auto& z : *set) {
      if (!z.activeAt(t)) continue;
      lo = lo.cwiseMin(z.center - Vec2::Constant(z.radius + margin));
      hi = hi.cwiseMax(z.center + Vec2::Constant(z.radius + margin));
    }
  }
  // Bound the grid even when a short leg shares a large map with a distant zone.
  // Keep the requested resolution for local routes. Shortcut tests use exact geometry.
  cell = std::max(cell, (hi - lo).maxCoeff() / 256.0);
  lo -= Vec2::Constant(4.0 * cell + margin);
  hi += Vec2::Constant(4.0 * cell + margin);
  const int nx = static_cast<int>(std::ceil((hi.x() - lo.x()) / cell)) + 1;
  const int ny = static_cast<int>(std::ceil((hi.y() - lo.y()) / cell)) + 1;
  const auto index = [ny](int i, int j) { return static_cast<std::size_t>(i) * static_cast<std::size_t>(ny) + static_cast<std::size_t>(j); };
  const auto at = [&](int i, int j) -> Vec2 { return lo + Vec2(i * cell, j * cell); };  // -> Vec2: an Eigen expression would dangle
  const auto cellOf = [&](const Vec2& p) {
    return std::pair<int, int>{std::clamp(static_cast<int>(std::lround((p.x() - lo.x()) / cell)), 0, nx - 1),
                               std::clamp(static_cast<int>(std::lround((p.y() - lo.y()) / cell)), 0, ny - 1)};
  };
  const auto [si, sj] = cellOf(start);
  const auto [gi, gj] = cellOf(goal);
  if (si == gi && sj == gj) return {goal};  // same cell: the goal is free, so fly straight there

  // Where zones overlap, the grid below finds the way out instead.
  if (const auto out = straightOut(start, zones, margin, t)) {
    std::vector<Vec2> path = planPath(*out, goal, zones, margin, t, cell, costly, costly_weight);
    if (!path.empty()) path.insert(path.begin(), *out);
    return path;
  }

  std::vector<double> cost(static_cast<std::size_t>(nx) * static_cast<std::size_t>(ny), std::numeric_limits<double>::infinity());
  std::vector<std::size_t> parent(cost.size(), std::numeric_limits<std::size_t>::max());
  // (f, h, cell): a total order, so ties break the same way with every standard library.
  using Item = std::tuple<double, double, std::size_t>;
  std::priority_queue<Item, std::vector<Item>, std::greater<>> open;
  cost[index(si, sj)] = 0.0;
  open.emplace((at(si, sj) - goal).norm(), (at(si, sj) - goal).norm(), index(si, sj));
  // Cells are blocked with half a cell diagonal of extra margin, so the straight segment
  // between two neighbouring free cells still keeps `margin` from every zone.
  const double cell_margin = margin + 0.75 * cell;
  std::vector<double> depths(cost.size(), std::numeric_limits<double>::quiet_NaN());  // NaN: not asked yet
  const auto depthAt = [&](int i, int j) {
    double& depth = depths[index(i, j)];
    if (std::isnan(depth)) depth = zoneDepth(at(i, j), zones, cell_margin, t);
    return depth;
  };
  bool found = false;
  while (!open.empty()) {
    const auto [f, h, cur] = open.top();
    open.pop();
    const int ci = static_cast<int>(cur / static_cast<std::size_t>(ny)), cj = static_cast<int>(cur % static_cast<std::size_t>(ny));
    if (ci == gi && cj == gj) {
      found = true;
      break;
    }
    if (f > cost[cur] + h) continue;  // reached more cheaply since
    const double depth = depthAt(ci, cj);
    for (int di = -1; di <= 1; ++di) {
      for (int dj = -1; dj <= 1; ++dj) {
        const int ni = ci + di, nj = cj + dj;
        if ((di == 0 && dj == 0) || ni < 0 || nj < 0 || ni >= nx || nj >= ny) continue;
        // Zone cells are blocked. The one exception is escaping a start inside a zone: a move
        // may enter a zone cell only if it is strictly shallower than the current cell, so an
        // escape always heads outward and a path that has left a zone cannot re-enter it.
        const double depth_next = depthAt(ni, nj);
        // The goal cell is always enterable: the goal itself was checked against `margin` above,
        // and the cell's centre may still fall inside the wider grid margin.
        const bool goal_cell = ni == gi && nj == gj;
        if (!goal_cell && depth_next > 0.0 && depth_next >= depth) continue;
        double step = cell * std::hypot(di, dj);
        if (weigh && coveredByAny(0.5 * (at(ci, cj) + at(ni, nj)), costly, t)) step *= 1.0 + costly_weight;
        const std::size_t next = index(ni, nj);
        if (cost[cur] + step < cost[next]) {
          cost[next] = cost[cur] + step;
          parent[next] = cur;
          const double left = (at(ni, nj) - goal).norm();
          open.emplace(cost[next] + left, left, next);
        }
      }
    }
  }
  if (!found) return {};

  std::vector<Vec2> grid_path;
  for (std::size_t c = index(gi, gj); c != std::numeric_limits<std::size_t>::max(); c = parent[c]) {
    grid_path.push_back(at(static_cast<int>(c / static_cast<std::size_t>(ny)), static_cast<int>(c % static_cast<std::size_t>(ny))));
  }
  std::reverse(grid_path.begin(), grid_path.end());
  grid_path.front() = start;
  grid_path.back() = goal;

  // Line-of-sight shortcutting: from each point, jump to the farthest visible one. With costly
  // zones, a shortcut may not spend more metres inside them than the grid path it replaces.
  std::vector<double> jammed(grid_path.size(), 0.0);
  for (std::size_t q = 1; q < grid_path.size(); ++q) {
    jammed[q] = jammed[q - 1] + (weigh ? costlyLength(grid_path[q - 1], grid_path[q], costly, t) : 0.0);
  }
  const auto shortcut_ok = [&](std::size_t a, std::size_t b) {
    if (!segmentClear(grid_path[a], grid_path[b], zones, margin, t)) return false;
    return !weigh || costlyLength(grid_path[a], grid_path[b], costly, t) <= jammed[b] - jammed[a] + 0.5 * cell;
  };
  std::vector<Vec2> path;
  std::size_t i = 0;
  while (i + 1 < grid_path.size()) {
    std::size_t j = grid_path.size() - 1;
    while (j > i + 1 && !shortcut_ok(i, j)) --j;
    path.push_back(grid_path[j]);
    i = j;
  }
  return path;
}

RouteChoice selectRoute(const std::vector<std::vector<Vec2>>& candidates, const std::vector<RouteScoreInputs>& inputs,
                        double sigma_weight, double energy_weight) {
  RouteChoice best;
  if (candidates.size() != inputs.size()) return best;
  for (std::size_t i = 0; i < candidates.size(); ++i) {
    const auto& pts = candidates[i];
    const RouteScoreInputs& in = inputs[i];
    if (pts.size() < 2 || in.energy_pct > in.battery_budget) continue;
    double length = 0.0;
    for (std::size_t k = 1; k < pts.size(); ++k) length += (pts[k] - pts[k - 1]).norm();
    const double tex = std::clamp(in.texture, 0.0, 1.0);
    const double sky = std::clamp(in.sky_visibility, 0.0, 1.0);
    // Weak texture hurts when GPS is out; blocked sky hurts when VO is out; always penalize predicted sigma.
    const double gps_factor = in.gps_healthy ? (1.0 + 0.5 * (1.0 - sky)) : 2.0;
    const double vo_factor = in.vo_healthy ? (1.0 + (1.0 - tex)) : 1.5;
    const double nav_penalty = sigma_weight * in.nav_sigma_m * gps_factor * vo_factor;
    const double cost = length + nav_penalty + energy_weight * in.energy_pct;
    if (cost < best.cost) {
      best.index = static_cast<int>(i);
      best.cost = cost;
      best.feasible = true;
    }
  }
  return best;
}

}  // namespace kestrel
