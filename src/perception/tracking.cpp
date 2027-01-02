#include "kestrel/tracking.hpp"

#include <algorithm>
#include <cmath>
#include <functional>
#include <limits>
#include <tuple>

namespace kestrel {
namespace {

constexpr double kTrackAccel = 0.5;    // m/s^2, how hard the tracker assumes a vehicle manoeuvres
constexpr double kSensorSigma = 3.0;   // m, typical geolocation error of one look
constexpr double kLookTime = 10.0;     // s spent over a vehicle per visit
constexpr double kKeepBonus = 1.3;     // a current task must be beaten by 30 % to switch
constexpr double kVelocityTau = 30.0;  // s over which an unobserved velocity decays to zero
constexpr double kGate = 9.21;         // chi-square, 2 dof, 99 %
// m/s: the most a vehicle's velocity can change when it turns at the end of a leg (it can
// reverse). kTrackAccel's gate would lose a vehicle that does.
constexpr double kTurnSpeed = 8.0;
constexpr double kTurnWindow = 30.0;   // s since the last detection beyond which no more widening is added
constexpr double kRecent = 2.0;        // s: a track detected this lately is on a vehicle
// JPDA: false detections per m^2 per frame. The tracking camera reports none, so clutter is all
// but absent; the floor only keeps a detection no track explains from being forced onto one.
constexpr double kClutter = 1e-9;
constexpr double kGateProb = 0.99;
constexpr double kMinBeta = 0.3;       // JPDA: association probabilities below this are dropped     // JPDA: chance a detection of the track falls inside its gate
constexpr double kRoadSigma = 3.0;     // m: half a road's width, the cross-road position sigma on a road
constexpr double kRoadSpeedSigma = 0.3;  // m/s across the road
constexpr double kJunction = 15.0;     // m: closer to a junction than this, a vehicle may be turning

Mat4 transition(double dt) {
  const double decay = std::exp(-dt / kVelocityTau);
  Mat4 F = Mat4::Identity();
  F(0, 2) = F(1, 3) = kVelocityTau * (1.0 - decay);
  F(2, 2) = F(3, 3) = decay;
  return F;
}

Mat4 processNoise(double dt, double accel_sigma) {
  // White-noise acceleration (Bar-Shalom), per axis.
  const double q = accel_sigma * accel_sigma;
  Mat4 Q = Mat4::Zero();
  for (int a = 0; a < 2; ++a) {
    Q(a, a) = q * dt * dt * dt / 3.0;
    Q(a, a + 2) = Q(a + 2, a) = q * dt * dt / 2.0;
    Q(a + 2, a + 2) = q * dt;
  }
  return Q;
}

}  // namespace

int RoadGrid::rows() const { return 1 + static_cast<int>(std::floor(std::abs(area[2] - area[0]) / spacing)); }
int RoadGrid::cols() const { return 1 + static_cast<int>(std::floor(std::abs(area[3] - area[1]) / spacing)); }

Vec2 RoadGrid::junction(int row, int col) const {
  return Vec2(std::min(area[0], area[2]) + row * spacing, std::min(area[1], area[3]) + col * spacing);
}

Vec2 RoadGrid::nearest(const Vec2& p, Vec2* along) const {
  const Vec2 o = junction(0, 0), far = junction(rows() - 1, cols() - 1);
  const Vec2 q = p.cwiseMax(o).cwiseMin(far);
  const double row = std::round((q.x() - o.x()) / spacing) * spacing + o.x();  // nearest east-west road
  const double col = std::round((q.y() - o.y()) / spacing) * spacing + o.y();  // nearest north-south road
  const Vec2 on_row(row, q.y()), on_col(q.x(), col);
  const bool east_west = (p - on_row).norm() <= (p - on_col).norm();
  if (along != nullptr) *along = east_west ? Vec2(0.0, 1.0) : Vec2(1.0, 0.0);
  return east_west ? on_row : on_col;
}

double RoadGrid::toJunction(const Vec2& p) const {
  const Vec2 o = junction(0, 0);
  const int r = std::clamp(static_cast<int>(std::lround((p.x() - o.x()) / spacing)), 0, rows() - 1);
  const int c = std::clamp(static_cast<int>(std::lround((p.y() - o.y()) / spacing)), 0, cols() - 1);
  return (p - junction(r, c)).norm();
}

GroundTraffic::GroundTraffic(int count, const std::array<double, 4>& area, double speed, std::uint64_t seed, double road_spacing)
    : area_(area), roads_{area, road_spacing}, speed_(speed), rng_(seed) {
  for (int i = 0; i < count; ++i) {
    if (roads_.enabled()) {
      const std::array<int, 2> j{static_cast<int>(rng_.uniform() * roads_.rows()), static_cast<int>(rng_.uniform() * roads_.cols())};
      p_.push_back(roads_.junction(j[0], j[1]));
      at_.push_back(j);
      from_.push_back({-1, -1});
      goal_.push_back(p_.back());
      nextJunction(static_cast<std::size_t>(i));
    } else {
      p_.push_back(randomPoint());
      goal_.push_back(randomPoint());
    }
    v_.push_back(Vec2::Zero());
  }
}

void GroundTraffic::nextJunction(std::size_t i) {
  const auto [r, c] = at_[i];
  std::vector<std::array<int, 2>> next;
  for (const auto& [dr, dc] : {std::array<int, 2>{1, 0}, {-1, 0}, {0, 1}, {0, -1}}) {
    const std::array<int, 2> n{r + dr, c + dc};
    if (n[0] >= 0 && n[0] < roads_.rows() && n[1] >= 0 && n[1] < roads_.cols() && n != from_[i]) next.push_back(n);
  }
  if (next.empty()) next.push_back(from_[i]);  // a dead end: back the way it came
  from_[i] = at_[i];
  at_[i] = next[std::min(next.size() - 1, static_cast<std::size_t>(rng_.uniform() * static_cast<double>(next.size())))];
  goal_[i] = roads_.junction(at_[i][0], at_[i][1]);
}

Vec2 GroundTraffic::randomPoint() {
  const auto [n0, e0, n1, e1] = area_;
  return Vec2(n0 + (n1 - n0) * rng_.uniform(), e0 + (e1 - e0) * rng_.uniform());
}

void GroundTraffic::step(double dt) {
  for (std::size_t i = 0; i < p_.size(); ++i) {
    Vec2 to = goal_[i] - p_[i];
    if (to.norm() < speed_ * dt + 1.0) {
      if (roads_.enabled()) {
        p_[i] = goal_[i];  // on the junction, so the next leg runs along the road
        nextJunction(i);
      } else {
        goal_[i] = randomPoint();
      }
      to = goal_[i] - p_[i];
    }
    v_[i] = to.norm() > 1e-9 ? Vec2(to.normalized() * speed_) : Vec2::Zero();
    p_[i] += v_[i] * dt;
  }
}

void TargetTrack::predictTo(double now, double accel_sigma) {
  const double dt = now - t;
  if (dt <= 0.0) return;
  const Mat4 F = transition(dt);
  x = F * x;
  P = F * P * F.transpose() + processNoise(dt, accel_sigma);
  t = now;
}

void TargetTrack::update(const Vec2& z, const Mat2& R) {
  last_seen = t;
  Eigen::Matrix<double, 2, 4> H = Eigen::Matrix<double, 2, 4>::Zero();
  H(0, 0) = H(1, 1) = 1.0;
  const Mat2 S = H * P * H.transpose() + R;
  const Eigen::Matrix<double, 4, 2> K = P * H.transpose() * S.inverse();
  x += K * (z - H * x);
  const Mat4 I_KH = Mat4::Identity() - K * H;
  P = I_KH * P * I_KH.transpose() + K * R * K.transpose();  // Joseph form
}

void constrainToRoad(TargetTrack& track, const RoadGrid& roads) {
  Vec2 along;
  const Vec2 on = roads.nearest(track.x.head<2>(), &along);
  const Vec2 n(-along.y(), along.x());
  // Only a track sure where it is: one that may be a block off could be on another road.
  if (track.positionCov().trace() > sq(0.25 * roads.spacing)) return;
  // Project the cross-road components out and put back a road's width of them (and the slow
  // drift of a vehicle across its road), so applying this again changes nothing.
  // A vehicle that may have reached a junction since may have turned off this road: leave it.
  const double along_sigma = std::sqrt(along.dot(track.positionCov() * along));
  if (roads.toJunction(on) < kJunction + 2.0 * along_sigma) return;
  Mat4 T = Mat4::Identity();
  T.topLeftCorner<2, 2>() -= n * n.transpose();
  T.bottomRightCorner<2, 2>() -= n * n.transpose();
  track.x = T * track.x;
  track.x.head<2>() += n * n.dot(on);
  track.P = T * track.P * T.transpose();
  track.P.topLeftCorner<2, 2>() += sq(kRoadSigma) * n * n.transpose();
  track.P.bottomRightCorner<2, 2>() += sq(kRoadSpeedSigma) * n * n.transpose();
}

namespace {

// JPDA over one frame: every feasible joint assignment of detections to tracks (each detection
// to at most one track or to clutter, each track at most one detection) is weighted by its
// likelihood; each track is then updated by its detections' marginal probabilities.
void jpda(std::vector<TargetTrack>& tracks, const std::vector<Detection>& detections, const std::vector<Mat4>& turned,
          const TrackerOptions& options) {
  const std::size_t K = tracks.size(), D = detections.size();
  // Likelihood ratio of detection d coming from track k against clutter, over a missed detection.
  std::vector<std::vector<double>> ratio(D, std::vector<double>(K, 0.0));
  for (std::size_t d = 0; d < D; ++d) {
    for (std::size_t k = 0; k < K; ++k) {
      const Mat2 S = turned[k].topLeftCorner<2, 2>() + detections[d].cov;
      const Vec2 r = detections[d].position - tracks[k].x.head<2>();
      const double m = r.dot(S.inverse() * r);
      if (m >= kGate) continue;
      const double g = std::exp(-0.5 * m) / (2.0 * kPi * std::sqrt(S.determinant()));
      ratio[d][k] = options.detect_prob * g / kClutter / (1.0 - options.detect_prob * kGateProb);
    }
  }
  std::vector<std::vector<double>> beta(D, std::vector<double>(K, 0.0));
  double total = 0.0;
  std::vector<int> pick(D, -1);
  std::vector<char> used(K, 0);
  // Depth-first over detections; few vehicles and few detections per frame keep this small.
  const std::function<void(std::size_t, double)> walk = [&](std::size_t d, double weight) {
    if (d == D) {
      total += weight;
      for (std::size_t e = 0; e < D; ++e) {
        if (pick[e] >= 0) beta[e][static_cast<std::size_t>(pick[e])] += weight;
      }
      return;
    }
    walk(d + 1, weight);  // clutter
    for (std::size_t k = 0; k < K; ++k) {
      if (used[k] || ratio[d][k] == 0.0) continue;
      used[k] = 1;
      pick[d] = static_cast<int>(k);
      walk(d + 1, weight * ratio[d][k]);
      pick[d] = -1;
      used[k] = 0;
    }
  };
  walk(0, 1.0);
  for (std::size_t k = 0; k < K; ++k) {
    double hit = 0.0;
    std::size_t best = 0;
    for (std::size_t d = 0; d < D; ++d) {
      beta[d][k] /= total;
      // A small share, applied frame after frame through a wide track's large gain, drags it
      // onto a neighbour's vehicle: drop pairings less likely than kMinBeta.
      if (beta[d][k] < kMinBeta) beta[d][k] = 0.0;
      hit += beta[d][k];
      if (beta[d][k] > beta[best][k]) best = d;
    }
    if (hit < 1e-6) continue;
    TargetTrack& tr = tracks[k];
    // As with GNN: a detection that only fits had the vehicle turned widens the track first.
    const Vec2 rb = detections[best].position - tr.x.head<2>();
    if (rb.dot((tr.positionCov() + detections[best].cov).inverse() * rb) >= kGate) tr.P = turned[k];
    Mat2 R = Mat2::Zero();
    for (std::size_t d = 0; d < D; ++d) R += beta[d][k] / hit * detections[d].cov;
    Eigen::Matrix<double, 2, 4> H = Eigen::Matrix<double, 2, 4>::Zero();
    H(0, 0) = H(1, 1) = 1.0;
    const Mat2 S = H * tr.P * H.transpose() + R;
    const Eigen::Matrix<double, 4, 2> G = tr.P * H.transpose() * S.inverse();
    Vec2 nu = Vec2::Zero();
    Mat2 spread = Mat2::Zero();
    for (std::size_t d = 0; d < D; ++d) {
      const Vec2 r = detections[d].position - tr.x.head<2>();
      nu += beta[d][k] * r;
      spread += beta[d][k] * r * r.transpose();
    }
    tr.x += G * nu;
    // Bar-Shalom: the missed-detection share keeps the prior, the rest the updated covariance,
    // plus the spread of the innovations the track was not sure between.
    const Mat4 updated = tr.P - G * S * G.transpose();
    tr.P = (1.0 - hit) * tr.P + hit * updated + G * (spread - nu * nu.transpose()) * G.transpose();
    tr.P = 0.5 * (tr.P + tr.P.transpose());
    if (hit > 0.5) tr.last_seen = tr.t;
  }
}

}  // namespace

void updateTracks(std::vector<TargetTrack>& tracks, const std::vector<Detection>& detections, double now,
                  double accel_sigma, const TrackerOptions& options) {
  if (detections.empty() && options.roads == nullptr) return;
  // Gate against the track as it would be had the vehicle turned hard since it was last seen,
  // so a turn does not lose it; a detection that only fits that way widens the track first.
  std::vector<Mat4> turned(tracks.size());
  for (std::size_t k = 0; k < tracks.size(); ++k) {
    tracks[k].predictTo(now, accel_sigma);
    if (options.roads != nullptr) constrainToRoad(tracks[k], *options.roads);
    // A turn at any moment since: up to kTurnSpeed * since off the prediction (2 sigma), velocity up to kTurnSpeed off.
    const double since = std::clamp(now - tracks[k].last_seen, 0.0, kTurnWindow);
    turned[k] = tracks[k].P;
    turned[k].diagonal() += Vec4(sq(0.5 * kTurnSpeed * since), sq(0.5 * kTurnSpeed * since), sq(0.5 * kTurnSpeed), sq(0.5 * kTurnSpeed));
  }
  if (detections.empty()) return;
  if (options.association == "jpda") {
    jpda(tracks, detections, turned, options);
  } else {
    const auto mahalanobis = [&](std::size_t d, std::size_t k, const Mat2& P) {
      const Vec2 r = detections[d].position - tracks[k].x.head<2>();
      return r.dot((P + detections[d].cov).inverse() * r);
    };
    // Pairs are ranked by likelihood (Mahalanobis plus ln det S), not Mahalanobis alone, or a
    // track long unseen, wide enough to fit anything, would take its neighbours' detections.
    std::vector<std::vector<double>> cost(detections.size(), std::vector<double>(tracks.size()));
    for (std::size_t d = 0; d < detections.size(); ++d) {
      for (std::size_t k = 0; k < tracks.size(); ++k) {
        const Mat2 P = turned[k].topLeftCorner<2, 2>();
        const double m = mahalanobis(d, k, P);
        cost[d][k] = m < kGate ? m + std::log((P + detections[d].cov).determinant()) : std::numeric_limits<double>::infinity();
      }
    }
    for (const auto& [d, k] : nearestNeighbour(cost, std::numeric_limits<double>::infinity())) {
      if (mahalanobis(d, k, tracks[k].positionCov()) >= kGate) tracks[k].P = turned[k];
      tracks[k].update(detections[d].position, detections[d].cov);
    }
  }
  // Two tracks both seen lately that cannot be told apart sit on one vehicle, and since every
  // vehicle has its own track, the other vehicle is unwatched. The one seen less recently has
  // lost its own: widen it as if unseen for kTurnWindow, so the next unexplained detection is its.
  for (std::size_t a = 0; a < tracks.size(); ++a) {
    for (std::size_t b = a + 1; b < tracks.size(); ++b) {
      TargetTrack& older = tracks[a].last_seen < tracks[b].last_seen ? tracks[a] : tracks[b];
      if (now - std::min(tracks[a].last_seen, tracks[b].last_seen) > kRecent) continue;
      const Vec2 r = tracks[a].x.head<2>() - tracks[b].x.head<2>();
      if (r.dot((tracks[a].positionCov() + tracks[b].positionCov()).inverse() * r) >= kGate) continue;
      older.P.diagonal() += Vec4(sq(0.5 * kTurnSpeed * kTurnWindow), sq(0.5 * kTurnSpeed * kTurnWindow), sq(0.5 * kTurnSpeed), sq(0.5 * kTurnSpeed));
      older.last_seen = now - kTurnWindow;
    }
  }
}

void TargetTrack::clampTo(const std::array<double, 4>& area) {
  const auto [n0, e0, n1, e1] = area;
  x(0) = std::clamp(x(0), std::min(n0, n1), std::max(n0, n1));
  x(1) = std::clamp(x(1), std::min(e0, e1), std::max(e0, e1));
}

double detectionChance(const Mat2& P, double footprint, double speed) {
  // Area the camera sweeps in one visit against the area the vehicle is likely in (2-sigma).
  const double swept = kPi * footprint * footprint + 2.0 * footprint * speed * kLookTime;
  const double likely = kPi * 4.0 * 0.5 * P.trace() + 1e-9;
  return std::min(1.0, swept / likely);
}

Mat2 TargetTrack::positionCovAfter(double dt, double accel_sigma) const {
  const Mat4 F = transition(dt);
  return (F * P * F.transpose() + processNoise(dt, accel_sigma)).topLeftCorner<2, 2>();
}

double informationGain(const Mat2& P, double sensor_sigma) {
  const Mat2 Rinv = Mat2::Identity() / (sensor_sigma * sensor_sigma);
  const Mat2 after = (P.inverse() + Rinv).inverse();
  return 0.5 * std::log(P.determinant() / after.determinant());
}

std::vector<int> assignTracks(const std::vector<Vec2>& drones, const std::vector<TargetTrack>& tracks, double speed,
                              double footprint, const std::string& method, const std::vector<int>& previous) {
  std::vector<int> task(drones.size(), -1);
  if (tracks.empty()) return task;
  // (score, drone, track): higher is better.
  std::vector<std::tuple<double, std::size_t, std::size_t>> pairs;
  for (std::size_t d = 0; d < drones.size(); ++d) {
    for (std::size_t k = 0; k < tracks.size(); ++k) {
      const Vec2 where = tracks[k].x.head<2>();
      const double travel = (where - drones[d]).norm() / speed;
      double score;
      if (method == "nearest") {
        score = -travel;
      } else {
        const Mat2 P = tracks[k].positionCovAfter(travel, kTrackAccel);
        score = detectionChance(P, footprint, speed) * informationGain(P, kSensorSigma) / (travel + kLookTime);
      }
      const bool current = d < previous.size() && previous[d] == static_cast<int>(k);
      if (current) score = score >= 0.0 ? score * kKeepBonus : score / kKeepBonus;
      pairs.emplace_back(score, d, k);
    }
  }
  std::sort(pairs.begin(), pairs.end(), [](const auto& a, const auto& b) {
    return std::get<0>(a) > std::get<0>(b) || (std::get<0>(a) == std::get<0>(b) && std::get<1>(a) < std::get<1>(b));
  });
  std::vector<int> drones_on(tracks.size(), 0);
  int assigned = 0;
  // Each round gives every free drone its best track that has the fewest drones so far, so
  // every track is covered before any gets a second drone.
  for (int round = 0; round < static_cast<int>(drones.size()) && assigned < static_cast<int>(drones.size()); ++round) {
    const int fewest = *std::min_element(drones_on.begin(), drones_on.end());
    for (const auto& [score, d, k] : pairs) {
      if (task[d] >= 0 || drones_on[k] != fewest) continue;
      task[d] = static_cast<int>(k);
      ++drones_on[k];
      ++assigned;
      if (*std::min_element(drones_on.begin(), drones_on.end()) > fewest) break;
    }
  }
  return task;
}

}  // namespace kestrel
