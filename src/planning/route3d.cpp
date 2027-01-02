#include "kestrel/route3d.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <queue>
#include <tuple>

namespace kestrel {

namespace {

constexpr double kInf = std::numeric_limits<double>::infinity();
constexpr double kClimbCost = 2.0;   // metres of level flight worth one of climb or descent
constexpr double kTouch = 2.0;       // m: closer than this to a wall or a roof is never flown, whatever the margin
constexpr double kLevel = 5.0;       // m between height levels
constexpr double kCell = 4.0;        // m, on routes up to about a kilometre
constexpr double kMaxCells = 65536;  // wider areas use wider cells
constexpr int kMaxLevels = 64;

// The city as the planner sees it: two floors for each cell, one that keeps the margin and one that
// only just misses.
class Floors {
 public:
  Floors(const Terrain& map, Vec2 lo, Vec2 hi, double margin, const Vec2& start, const Vec2& goal) {
    cell_ = std::max(kCell, std::sqrt((hi - lo).prod() / kMaxCells));
    // A move between two cells may cut a corner by half their diagonal. Beyond the few metres that
    // the margin allows for, keep that much further off, or a thin building could slip between.
    const double half = 0.5 * std::sqrt(2.0) * cell_, soft = margin + half - 0.5 * std::sqrt(2.0) * kCell, hard = kTouch + half;
    lo_ = lo;
    nx_ = static_cast<int>(std::ceil((hi.x() - lo.x()) / cell_)) + 1;
    ny_ = static_cast<int>(std::ceil((hi.y() - lo.y()) / cell_)) + 1;
    soft_.resize(static_cast<std::size_t>(nx_) * static_cast<std::size_t>(ny_));
    hard_.resize(soft_.size());
    for (int i = 0; i < nx_; ++i) {
      for (int j = 0; j < ny_; ++j) {
        const Vec2 p = at(i, j);
        // The ground does not count where the vehicle takes off, hovers low or lands.
        const bool pad = std::min((p - start).norm(), (p - goal).norm()) < 1.5 * cell_;
        const double ground = pad ? -kInf : map.height(p.x(), p.y());
        soft_[index(i, j)] = ground + margin;
        hard_[index(i, j)] = ground + kTouch;
      }
    }
    if (!map.buildings()) return;
    for (const Building& b : map.buildings()->list()) {
      Vec2 a = Vec2::Constant(kInf), c = Vec2::Constant(-kInf);
      for (const Vec2& p : b.ring) {
        a = a.cwiseMin(p);
        c = c.cwiseMax(p);
      }
      const double reach = std::max(soft, hard);
      const int i0 = std::max(0, cellIndex(a.x() - reach, lo_.x())), i1 = std::min(nx_ - 1, cellIndex(c.x() + reach, lo_.x()) + 1);
      const int j0 = std::max(0, cellIndex(a.y() - reach, lo_.y())), j1 = std::min(ny_ - 1, cellIndex(c.y() + reach, lo_.y()) + 1);
      for (int i = i0; i <= i1; ++i) {
        for (int j = j0; j <= j1; ++j) {
          const std::size_t k = index(i, j);
          if (soft_[k] >= b.top + margin && hard_[k] >= b.top + kTouch) continue;
          const double d = footprintDistance(b, at(i, j));
          if (d < soft) soft_[k] = std::max(soft_[k], b.top + margin);
          if (d < hard) hard_[k] = std::max(hard_[k], b.top + kTouch);
        }
      }
    }
  }

  std::size_t index(int i, int j) const { return static_cast<std::size_t>(i) * static_cast<std::size_t>(ny_) + static_cast<std::size_t>(j); }
  Vec2 at(int i, int j) const { return lo_ + Vec2(i * cell_, j * cell_); }
  std::pair<int, int> cellOf(const Vec2& p) const {
    return {std::clamp(static_cast<int>(std::lround((p.x() - lo_.x()) / cell_)), 0, nx_ - 1),
            std::clamp(static_cast<int>(std::lround((p.y() - lo_.y()) / cell_)), 0, ny_ - 1)};
  }
  double soft(int i, int j) const { return soft_[index(i, j)]; }
  double hard(int i, int j) const { return hard_[index(i, j)]; }
  double highest() const { return *std::max_element(soft_.begin(), soft_.end()); }
  int nx() const { return nx_; }
  int ny() const { return ny_; }
  double cell() const { return cell_; }

  // Whether the straight line a-b stays above the margin's floor, flown no higher than `top`.
  bool sees(const Vec3& a, const Vec3& b, double top) const {
    const int n = std::max(1, static_cast<int>(std::ceil((b - a).head<2>().norm() / (0.5 * cell_))));
    for (int k = 0; k <= n; ++k) {
      const Vec3 p = a + (b - a) * (static_cast<double>(k) / n);
      const auto [i, j] = cellOf(p.head<2>());
      if (std::min(-p.z(), top) < soft(i, j)) return false;
    }
    return true;
  }

 private:
  int cellIndex(double x, double low) const { return static_cast<int>(std::floor((x - low) / cell_)); }

  Vec2 lo_ = Vec2::Zero();
  double cell_ = kCell;
  int nx_ = 0, ny_ = 0;
  std::vector<double> soft_, hard_;
};

}  // namespace

double clearHeight(const Terrain& map, const Vec2& p, double margin) {
  const double ground = map.height(p.x(), p.y());
  return margin + (map.buildings() ? std::max(ground, map.buildings()->roofWithin(p, margin)) : ground);
}

std::vector<Vec3> planRoute3d(const Vec3& start, const Vec3& goal, const Terrain& map, const RouteLimits& limits,
                              const std::vector<Zone>& zones, double t, const std::vector<Zone>& costly, double costly_weight) {
  const Vec2 from = start.head<2>(), to = goal.head<2>();
  if (insideAnyZone(to, zones, limits.zone_margin, t)) return {};
  if ((to - from).norm() < 1.0) return {goal};  // straight up or down
  Vec2 lo = from.cwiseMin(to), hi = from.cwiseMax(to);
  for (const auto* set : {&zones, &costly}) {
    for (const Zone& z : *set) {
      if (!z.activeAt(t)) continue;
      lo = lo.cwiseMin(z.center - Vec2::Constant(z.radius + limits.zone_margin));
      hi = hi.cwiseMax(z.center + Vec2::Constant(z.radius + limits.zone_margin));
    }
  }
  const double room = std::max(120.0, 0.25 * (to - from).norm());  // to go round what stands at either end
  const Floors city(map, lo - Vec2::Constant(room), hi + Vec2::Constant(room), limits.margin, from, to);
  const bool weigh = costly_weight > 0.0 && costlyLength(from, to, costly, t) > 0.0;
  // A level route is judged at the height of its lower end: until it has climbed, it clears only that.
  const double low = -std::max(start.z(), goal.z()), top = limits.level ? low : kInf;
  const auto clearOfCity = [&](const Vec3& a, const Vec3& b) {
    if (!city.sees(a, b, top)) return false;
    if (!map.buildings()) return true;
    // The cells are rounded, so measure what they pass: every 2 m, to the walls themselves.
    const int n = std::max(1, static_cast<int>(std::ceil((b - a).norm() / 2.0)));
    for (int k = 0; k <= n; ++k) {
      Vec3 p = a + (b - a) * (static_cast<double>(k) / n);
      p.z() = std::max<double>(p.z(), -top);
      if (map.buildings()->clearance(p, limits.margin) < limits.margin - 0.1) return false;
    }
    return true;
  };
  const auto clear = [&](const Vec3& a, const Vec3& b) {
    return segmentClear(a.head<2>(), b.head<2>(), zones, limits.zone_margin, t) && clearOfCity(a, b);
  };
  if (!weigh && clear(start, goal)) return {goal};
  // Where zones overlap or a building stands in the way, the grid below finds the way out instead.
  if (const auto out = straightOut(from, zones, limits.zone_margin, t)) {
    const Vec3 first(out->x(), out->y(), limits.level ? goal.z() : start.z());
    if (clearOfCity(start, first)) {
      std::vector<Vec3> route = planRoute3d(first, goal, map, limits, zones, t, costly, costly_weight);
      if (!route.empty()) route.insert(route.begin(), first);
      return route;
    }
  }

  // Height levels from the lower end up to above everything in reach.
  const double high = std::max({city.highest(), -start.z(), -goal.z()});
  const int nz = limits.level ? 1 : std::clamp(static_cast<int>(std::ceil((high - low) / kLevel)) + 1, 1, kMaxLevels);
  const double rise = nz > 1 ? std::max(kLevel, (high - low) / (nz - 1)) : kLevel;
  const auto levelOf = [&](double up) { return std::clamp(static_cast<int>(std::lround((up - low) / rise)), 0, nz - 1); };
  const auto [si, sj] = city.cellOf(from);
  const auto goal_cell = city.cellOf(to);  // no structured binding: a lambda below captures it
  const int gi = goal_cell.first, gj = goal_cell.second;
  const int sk = levelOf(-start.z()), gk = levelOf(-goal.z());
  const int ny = city.ny(), nx = city.nx();
  const auto id = [&](int i, int j, int k) {
    return static_cast<std::uint32_t>((static_cast<std::size_t>(i) * static_cast<std::size_t>(ny) + static_cast<std::size_t>(j)) * static_cast<std::size_t>(nz) + static_cast<std::size_t>(k));
  };
  const double cell = city.cell(), cell_margin = limits.zone_margin + 0.75 * cell;
  std::vector<double> zone_depth(static_cast<std::size_t>(nx) * static_cast<std::size_t>(ny), -kInf);
  if (!zones.empty()) {
    for (int i = 0; i < nx; ++i)
      for (int j = 0; j < ny; ++j) zone_depth[city.index(i, j)] = zoneDepth(city.at(i, j), zones, cell_margin, t);
  }
  // How far short of its margins a state is. Only a move toward more room may enter one that is
  // short, so a start too close to a wall or inside a zone gets out, and nothing gets back in.
  const auto shortfall = [&](int i, int j, int k) { return std::max(city.soft(i, j) - (low + k * rise), zone_depth[city.index(i, j)]); };
  const auto distance = [&](int i, int j, int k) {
    const int di = std::abs(i - gi), dj = std::abs(j - gj);
    return cell * (std::max(di, dj) + (std::sqrt(2.0) - 1.0) * std::min(di, dj)) + kClimbCost * rise * std::abs(k - gk);
  };

  const std::size_t states = static_cast<std::size_t>(nx) * static_cast<std::size_t>(ny) * static_cast<std::size_t>(nz);
  std::vector<double> cost(states, kInf);
  constexpr std::uint32_t kNone = std::numeric_limits<std::uint32_t>::max();
  std::vector<std::uint32_t> parent(states, kNone);
  using Item = std::tuple<double, double, std::uint32_t>;  // (f, h, state): a total order, the same everywhere
  std::priority_queue<Item, std::vector<Item>, std::greater<>> open;
  const std::uint32_t first = id(si, sj, sk), last = id(gi, gj, gk);
  cost[first] = 0.0;
  open.emplace(distance(si, sj, sk), distance(si, sj, sk), first);
  bool found = false;
  while (!open.empty()) {
    const std::uint32_t cur = std::get<2>(open.top());
    const double f = std::get<0>(open.top()), h = std::get<1>(open.top());
    open.pop();
    if (cur == last) {
      found = true;
      break;
    }
    if (f > cost[cur] + h + 1e-9) continue;  // reached more cheaply since
    const int ck = static_cast<int>(cur % static_cast<std::uint32_t>(nz));
    const int column = static_cast<int>(cur / static_cast<std::uint32_t>(nz)), ci = column / ny, cj = column % ny;
    const double here = shortfall(ci, cj, ck);
    const auto visit = [&](int i, int j, int k, double step) {
      if (i < 0 || j < 0 || k < 0 || i >= nx || j >= ny || k >= nz) return;
      const std::uint32_t next = id(i, j, k);
      if (next != last) {  // the goal itself was checked by the caller
        const double there = shortfall(i, j, k);
        if (there > 0.0 && there >= here) return;
        // Straight up out of a tight spot is always open; sideways never passes through a building.
        if ((i != ci || j != cj) && low + k * rise < city.hard(i, j)) return;
      }
      if (weigh && (i != ci || j != cj) && coveredByAny(0.5 * (city.at(ci, cj) + city.at(i, j)), costly, t)) step *= 1.0 + costly_weight;
      if (cost[cur] + step < cost[next]) {
        cost[next] = cost[cur] + step;
        parent[next] = cur;
        const double left = distance(i, j, k);
        open.emplace(cost[next] + left, left, next);
      }
    };
    for (int di = -1; di <= 1; ++di)
      for (int dj = -1; dj <= 1; ++dj)
        if (di != 0 || dj != 0) visit(ci + di, cj + dj, ck, cell * std::hypot(di, dj));
    visit(ci, cj, ck + 1, kClimbCost * rise);
    visit(ci, cj, ck - 1, kClimbCost * rise);
  }
  if (!found) return {};

  std::vector<Vec3> steps;
  for (std::uint32_t s = last; s != kNone; s = parent[s]) {
    const int k = static_cast<int>(s % static_cast<std::uint32_t>(nz)), column = static_cast<int>(s / static_cast<std::uint32_t>(nz));
    const Vec2 p = city.at(column / ny, column % ny);
    steps.emplace_back(p.x(), p.y(), limits.level ? goal.z() : -(low + k * rise));
  }
  std::reverse(steps.begin(), steps.end());
  steps.front() = start;
  steps.back() = goal;

  // Jump from each point to the farthest one in plain sight, without spending more in costly areas.
  std::vector<double> paid(steps.size(), 0.0);
  for (std::size_t q = 1; q < steps.size(); ++q) {
    paid[q] = paid[q - 1] + (weigh ? costlyLength(steps[q - 1].head<2>(), steps[q].head<2>(), costly, t) : 0.0);
  }
  std::vector<Vec3> route;
  for (std::size_t i = 0; i + 1 < steps.size();) {
    std::size_t j = steps.size() - 1;
    while (j > i + 1 && !(clear(steps[i], steps[j]) &&
                          (!weigh || costlyLength(steps[i].head<2>(), steps[j].head<2>(), costly, t) <= paid[j] - paid[i] + 0.5 * cell))) {
      --j;
    }
    route.push_back(steps[j]);
    i = j;
  }
  return route;
}

}  // namespace kestrel
