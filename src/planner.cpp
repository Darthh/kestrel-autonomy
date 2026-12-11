#include "kestrel/planner.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <queue>
#include <tuple>

namespace kestrel {

bool insideAnyZone(const Vec2& p, const std::vector<Zone>& zones, double margin, double t) {
  for (const auto& z : zones) {
    if (z.activeAt(t) && (p - z.center).norm() < z.radius + margin) return true;
  }
  return false;
}

bool segmentClear(const Vec2& a, const Vec2& b, const std::vector<Zone>& zones, double margin, double t) {
  const Vec2 ab = b - a;
  const double len2 = ab.squaredNorm();
  for (const auto& z : zones) {
    if (!z.activeAt(t)) continue;
    const double s = len2 > 0.0 ? std::clamp((z.center - a).dot(ab) / len2, 0.0, 1.0) : 0.0;
    if ((a + s * ab - z.center).norm() < z.radius + margin) return false;
  }
  return true;
}

std::vector<Vec2> planPath(const Vec2& start, const Vec2& goal, const std::vector<Zone>& zones, double margin,
                           double t, double cell) {
  if (segmentClear(start, goal, zones, margin, t)) return {goal};
  if (insideAnyZone(goal, zones, margin, t)) return {};

  // Grid covering start, goal and every active zone, with room to go around.
  Vec2 lo = start.cwiseMin(goal), hi = start.cwiseMax(goal);
  for (const auto& z : zones) {
    if (!z.activeAt(t)) continue;
    lo = lo.cwiseMin(z.center - Vec2::Constant(z.radius + margin));
    hi = hi.cwiseMax(z.center + Vec2::Constant(z.radius + margin));
  }
  lo -= Vec2::Constant(4.0 * cell + margin);
  hi += Vec2::Constant(4.0 * cell + margin);
  const int nx = static_cast<int>(std::ceil((hi.x() - lo.x()) / cell)) + 1;
  const int ny = static_cast<int>(std::ceil((hi.y() - lo.y()) / cell)) + 1;
  const auto index = [ny](int i, int j) { return static_cast<std::size_t>(i) * static_cast<std::size_t>(ny) + static_cast<std::size_t>(j); };
  const auto at = [&](int i, int j) { return lo + Vec2(i * cell, j * cell); };
  const auto cellOf = [&](const Vec2& p) {
    return std::pair<int, int>{std::clamp(static_cast<int>(std::lround((p.x() - lo.x()) / cell)), 0, nx - 1),
                               std::clamp(static_cast<int>(std::lround((p.y() - lo.y()) / cell)), 0, ny - 1)};
  };
  const auto [si, sj] = cellOf(start);
  const auto [gi, gj] = cellOf(goal);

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
  const bool start_inside = insideAnyZone(start, zones, cell_margin, t);
  bool found = false;
  while (!open.empty()) {
    const std::size_t cur = std::get<2>(open.top());
    open.pop();
    const int ci = static_cast<int>(cur / static_cast<std::size_t>(ny)), cj = static_cast<int>(cur % static_cast<std::size_t>(ny));
    if (ci == gi && cj == gj) {
      found = true;
      break;
    }
    for (int di = -1; di <= 1; ++di) {
      for (int dj = -1; dj <= 1; ++dj) {
        const int ni = ci + di, nj = cj + dj;
        if ((di == 0 && dj == 0) || ni < 0 || nj < 0 || ni >= nx || nj >= ny) continue;
        // Cells inside a zone are blocked, except while escaping from a start inside one.
        const bool escaping = start_inside && insideAnyZone(at(ci, cj), zones, cell_margin, t);
        if (insideAnyZone(at(ni, nj), zones, cell_margin, t) && !escaping) continue;
        const double step = cell * std::hypot(di, dj);
        const std::size_t next = index(ni, nj);
        if (cost[cur] + step < cost[next]) {
          cost[next] = cost[cur] + step;
          parent[next] = cur;
          const double h = (at(ni, nj) - goal).norm();
          open.emplace(cost[next] + h, h, next);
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

  // Line-of-sight shortcutting: from each point, jump to the farthest visible one.
  std::vector<Vec2> path;
  std::size_t i = 0;
  while (i + 1 < grid_path.size()) {
    std::size_t j = grid_path.size() - 1;
    while (j > i + 1 && !segmentClear(grid_path[i], grid_path[j], zones, margin, t)) --j;
    path.push_back(grid_path[j]);
    i = j;
  }
  return path;
}

}  // namespace kestrel
