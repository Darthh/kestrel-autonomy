#include "kestrel/lidar_odometry.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace kestrel {

namespace {
constexpr double kCells[] = {2.0, 6.0};  // m: near things in fine cells, far walls, which few echoes reach, in coarse ones
constexpr int kPlaneEchoes = 8;       // echoes a cell needs before it can be a plane
constexpr int kMostEchoes = 100;      // after which it stays as it is, so that hovering does not drift
constexpr int kMemory = 25;           // turns a cell is kept for after it was last hit
constexpr int kLeastMatched = 30;     // echoes on planes that a match needs
// Echoes of one turn that tell something of their own. More of them share the errors of the planes, of the mount and of the
// tilt within the turn, which no number of echoes averages out: with 11,000 a path was up to four times worse than it said.
constexpr double kOwnEchoes = 2340.0;
constexpr double kTurnSigma = 0.005;  // rad per axis, how well the gyro knows the turn between two sweeps
constexpr double kSameWay = 0.8;      // cosine between a plane and the surface round an echo that lies on it
constexpr double kFirstGate = 0.5;    // m off a plane that an echo may be while the match is still rough
constexpr double kClear = 3.0;        // times what noise alone would show that a direction must show; a bare tunnel stays under 1

std::uint64_t keyOf(const Vec3& p, int level) {
  const auto index = [&](double x) { return static_cast<std::uint64_t>(static_cast<std::int64_t>(std::floor(x / kCells[level])) + (1 << 20)) & 0x1FFFFF; };
  return static_cast<std::uint64_t>(level) << 63 | index(p.x()) << 42 | index(p.y()) << 21 | index(p.z());
}
}  // namespace

std::vector<LidarOdometry::Echo> LidarOdometry::look(const LidarTurn& turn) {
  const int rows = turn.rows, columns = static_cast<int>(turn.echoes.size()) / rows;
  const auto at = [&](int column, int row) -> const Vec3& { return turn.echoes[static_cast<std::size_t>((column + columns) % columns * rows + row)]; };
  std::vector<Echo> echoes;
  echoes.reserve(turn.echoes.size());
  for (int i = 0; i < columns; ++i) {
    for (int j = 0; j < rows; ++j) {
      if (!at(i, j).allFinite()) continue;
      Echo e;
      e.at = at(i, j);
      // The nearer neighbour each way: the other one may lie past the edge of a pillar, or round a corner.
      const auto nearer = [&](const Vec3& a, const Vec3& b) { return Vec3(!b.allFinite() || (a - e.at).norm() < (b - e.at).norm() ? a - e.at : b - e.at); };
      const Vec3 none = Vec3::Constant(std::numeric_limits<double>::quiet_NaN());
      const Vec3 facing = nearer(at(i + 1, j), at(i - 1, j)).cross(nearer(j + 1 < rows ? at(i, j + 1) : none, j > 0 ? at(i, j - 1) : none));
      if (facing.allFinite() && facing.norm() > 1e-9) e.facing = facing.normalized();
      echoes.push_back(e);
    }
  }
  return echoes;
}

bool LidarOdometry::lies(const Echo& echo, const Cell& cell) const { return std::abs(cell.normal.dot(R_ * echo.facing)) > kSameWay; }

void LidarOdometry::insert(const std::vector<Echo>& echoes) {
  ++turn_;
  std::vector<std::uint64_t> grown;
  for (const Echo& e : echoes) {
    const Vec3 q = R_ * e.at + p_;
    for (const int level : {0, 1}) {
      const std::uint64_t key = keyOf(q, level);
      Cell& c = cells_[key];
      if (c.plane && !lies(e, c)) continue;
      c.last_turn = turn_;
      if (c.n >= kMostEchoes) continue;
      const Vec3 d = q - c.mean;
      c.mean += d / ++c.n;
      c.scatter += d * (q - c.mean).transpose();
      if (c.n >= kPlaneEchoes) grown.push_back(key);
    }
  }
  std::sort(grown.begin(), grown.end());
  grown.erase(std::unique(grown.begin(), grown.end()), grown.end());
  for (const std::uint64_t key : grown) {
    Cell& c = cells_[key];
    const Eigen::SelfAdjointEigenSolver<Mat3> axes(c.scatter / c.n);
    const Vec3& spread = axes.eigenvalues();  // smallest first
    c.off = std::max(spread(0), sq(sigma_));
    // Thin one way, and wide the two others.
    c.plane = spread(0) < sq(2.0 * sigma_) && spread(1) > sq(0.2) && spread(1) > 9.0 * spread(0);
    c.normal = axes.eigenvectors().col(0);
    c.tilt = c.off / (c.n * std::max(spread(1), 1e-9));
  }
  for (auto it = cells_.begin(); it != cells_.end();) it = it->second.last_turn < turn_ - kMemory ? cells_.erase(it) : std::next(it);
}

std::optional<LidarOdometry::Motion> LidarOdometry::add(const LidarTurn& turn, const Mat3& turned, const Vec3& moved) {
  using Mat6 = Eigen::Matrix<double, 6, 6>;
  using Vec6 = Eigen::Matrix<double, 6, 1>;
  const std::vector<Echo> echoes = look(turn);
  const Mat3 R0 = R_, R_guess = R_ * turned;
  const Vec3 p0 = p_;
  R_ = R_guess;
  p_ = p0 + R0 * moved;
  Motion m;
  int on_known = 0;
  Mat3 axes = Mat3::Identity();
  Vec3 shown = Vec3::Zero();  // information along each axis, 1 / m^2
  double noise = 0.0;         // what tilted planes would show along any axis
  // The steps move an echo by less and less, so most stay in the cell they were in: it is looked up again only when it changes.
  struct Found {
    std::uint64_t key[2] = {~std::uint64_t{0}, ~std::uint64_t{0}};  // the fine cell and the coarse one; at first none
    const Cell* cell[2] = {};
  };
  std::vector<Found> found(echoes.size());
  const auto planeAt = [&](Found& f, const Vec3& q, int level) {
    const std::uint64_t key = keyOf(q, level);
    if (key != f.key[level]) {
      const auto it = cells_.find(key);
      f.key[level] = key;
      f.cell[level] = it != cells_.end() && it->second.plane ? &it->second : nullptr;
    }
    return f.cell[level];
  };
  constexpr int kSteps = 6;
  for (int step = 0; step < kSteps; ++step) {
    Mat6 H = Mat6::Zero();
    Vec6 b = Vec6::Zero();
    m.matched = on_known = 0;
    noise = 0.0;
    for (std::size_t i = 0; i < echoes.size(); ++i) {
      const Echo& e = echoes[i];
      const Vec3 q = R_ * e.at + p_;
      const Cell* cell = planeAt(found[i], q, 0);
      if (cell == nullptr) cell = planeAt(found[i], q, 1);
      if (cell == nullptr) continue;
      const Cell& c = *cell;
      if (!lies(e, c)) continue;
      ++on_known;
      const double r = c.normal.dot(q - c.mean), var = sq(sigma_) + c.off / c.n + c.tilt * (q - c.mean).squaredNorm();
      if (std::abs(r) > (step < 2 ? std::max(kFirstGate, 3.0 * std::sqrt(var)) : 3.0 * std::sqrt(var))) continue;
      ++m.matched;
      Vec6 J;
      J << c.normal, e.at.cross(R_.transpose() * c.normal);
      H += J * J.transpose() / var;
      b -= J * (r / var);
      noise += c.tilt / var;
    }
    if (m.matched < kLeastMatched || 2 * m.matched < on_known) {
      if (on_known >= kLeastMatched) cells_.clear();  // it lies on nothing it should: lost
      insert(echoes);
      p_cov_ = sq(kUnseen) * Mat3::Identity();
      return std::nullopt;
    }
    H.bottomRightCorner<3, 3>() += Mat3::Identity() / sq(kTurnSigma);
    b.tail<3>() -= logRot(R_guess.transpose() * R_) / sq(kTurnSigma);
    // What is left for the path once the turn is solved for too.
    const Mat3 cross = H.topRightCorner<3, 3>() * H.bottomRightCorner<3, 3>().inverse();
    const Mat3 path = H.topLeftCorner<3, 3>() - cross * H.bottomLeftCorner<3, 3>();
    const Eigen::SelfAdjointEigenSolver<Mat3> solver(0.5 * (path + path.transpose()));
    axes = solver.eigenvectors();
    shown = solver.eigenvalues();
    const Vec3 pull = axes.transpose() * (b.head<3>() - cross * b.tail<3>());
    Vec3 dp = Vec3::Zero();
    for (int i = 0; i < 3; ++i) {
      if (shown(i) > kClear * noise) dp += axes.col(i) * (pull(i) / shown(i));  // else as the drone thinks
    }
    const Vec3 dr = H.bottomRightCorner<3, 3>().ldlt().solve(b.tail<3>() - H.bottomLeftCorner<3, 3>() * dp);
    p_ += dp;
    R_ = R_ * expRot(dr);
    if (step >= 2 && dp.norm() < 1e-4 && dr.norm() < 1e-5) break;
  }
  const Mat3 before = p_cov_;
  p_cov_.setZero();
  const double shared = std::max(1.0, m.matched / kOwnEchoes);
  for (int i = 0; i < 3; ++i) p_cov_ += (shown(i) > kClear * noise ? shared / (shown(i) - noise) : sq(kUnseen)) * axes.col(i) * axes.col(i).transpose();
  const Mat3 cov = before + p_cov_;
  const Vec3 spread = Eigen::SelfAdjointEigenSolver<Mat3>(cov, Eigen::EigenvaluesOnly).eigenvalues();
  m.unseen = static_cast<int>((spread.array() > sq(0.5 * kUnseen)).count());
  m.path = R0.transpose() * (p_ - p0);
  m.cov = R0.transpose() * cov * R0;
  insert(echoes);
  return m;
}

}  // namespace kestrel
