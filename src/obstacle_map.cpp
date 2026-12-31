#include "kestrel/obstacle_map.hpp"

#include <algorithm>
#include <cmath>

namespace kestrel {

namespace {
constexpr int kEcho = 3, kPassed = 1;     // evidence for and against a cell
constexpr int kOccupied = 6, kMost = 30;  // two sweeps make a cell; the most it can hold
constexpr std::int64_t kHalf = 1 << 20;   // cells each way from home

// Cells in the order east, then north, then up: columns lie together, and so do their neighbours.
std::uint64_t keyOf(const Vec3& p) {
  const auto index = [](double x) {
    return static_cast<std::uint64_t>(std::clamp<std::int64_t>(std::llround(x / ObstacleMap::kCell) + kHalf, 0, 2 * kHalf - 1));
  };
  return index(p.x()) << 42 | index(p.y()) << 21 | index(-p.z());
}
double at(std::uint64_t key, int shift) {
  return static_cast<double>(static_cast<std::int64_t>(key >> shift & (2 * kHalf - 1)) - kHalf) * ObstacleMap::kCell;
}

// Which bit of the 65,536 is a cell's (Fibonacci hashing).
std::uint64_t bitOf(std::uint64_t key) { return key * 0x9E3779B97F4A7C15ULL >> 48; }

void sortUnique(std::vector<std::uint64_t>& keys) {
  std::sort(keys.begin(), keys.end());
  keys.erase(std::unique(keys.begin(), keys.end()), keys.end());
}
}  // namespace

void ObstacleMap::add(const Vec3& origin, const std::vector<Beam>& sweep) {
  std::vector<std::uint64_t> echoes, passed;
  for (const Beam& b : sweep) {
    if (b.echo && (b.end.head<2>() - home_).norm() < kReach) echoes.push_back(keyOf(b.end));
    if (score_.empty()) continue;
    // Up to a cell short of the end: a wall also fills the cells just in front of where it was hit.
    const int steps = static_cast<int>(std::floor(((b.end - origin).norm() - kCell) / (0.5 * kCell)));
    const Vec3 step = 0.5 * kCell * (b.end - origin).normalized();
    std::uint64_t last = ~std::uint64_t{0};  // no cell: a beam takes about two steps in each
    for (int i = 0; i <= steps; ++i) {
      const std::uint64_t key = keyOf(origin + i * step);
      if (key == last) continue;
      last = key;
      const std::uint64_t bit = bitOf(key);
      if ((maybe_[bit >> 6] >> (bit & 63) & 1U) != 0 && score_.count(key) > 0) passed.push_back(key);
    }
  }
  sortUnique(echoes);
  sortUnique(passed);
  for (const std::uint64_t key : echoes) {
    maybe_[bitOf(key) >> 6] |= std::uint64_t{1} << (bitOf(key) & 63);
    int& score = score_[key];
    const bool was = score >= kOccupied;
    score = std::min(score + kEcho, kMost);
    changed_ = changed_ || was != (score >= kOccupied);
  }
  for (const std::uint64_t key : passed) {
    if (std::binary_search(echoes.begin(), echoes.end(), key)) continue;
    const auto cell = score_.find(key);
    changed_ = changed_ || cell->second == kOccupied;
    cell->second -= kPassed;
    if (cell->second <= 0) score_.erase(cell);
  }
}

std::vector<Building> ObstacleMap::blocks() {
  changed_ = false;
  std::vector<std::uint64_t> cells;
  for (const auto& [key, score] : score_) {
    if (score >= kOccupied) cells.push_back(key);
  }
  std::sort(cells.begin(), cells.end());  // the hash's own order differs between standard libraries
  struct Run {
    double north, west, east, base, top;
  };
  std::vector<Run> runs;
  constexpr double kSide = 0.5 * kCell;
  for (std::size_t i = 0; i < cells.size();) {
    std::size_t j = i + 1;
    while (j < cells.size() && cells[j] == cells[j - 1] + 1) ++j;
    const Run r{at(cells[i], 42), at(cells[i], 21) - kSide, at(cells[i], 21) + kSide, at(cells[i], 0) - kSide, at(cells[j - 1], 0) + kSide};
    if (!runs.empty() && runs.back().north == r.north && runs.back().east == r.west && runs.back().base == r.base && runs.back().top == r.top) {
      runs.back().east = r.east;
    } else {
      runs.push_back(r);
    }
    i = j;
  }
  std::vector<Building> out;
  out.reserve(runs.size());
  for (const Run& r : runs) {
    out.push_back({{{r.north - kSide, r.west}, {r.north + kSide, r.west}, {r.north + kSide, r.east}, {r.north - kSide, r.east}}, r.base, r.top});
  }
  return out;
}

}  // namespace kestrel
