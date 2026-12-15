#include "kestrel/tracking.hpp"

#include <algorithm>
#include <cmath>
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

GroundTraffic::GroundTraffic(int count, const std::array<double, 4>& area, double speed, std::uint64_t seed)
    : area_(area), speed_(speed), rng_(seed) {
  for (int i = 0; i < count; ++i) {
    p_.push_back(randomPoint());
    goal_.push_back(randomPoint());
    v_.push_back(Vec2::Zero());
  }
}

Vec2 GroundTraffic::randomPoint() {
  const auto [n0, e0, n1, e1] = area_;
  return Vec2(n0 + (n1 - n0) * rng_.uniform(), e0 + (e1 - e0) * rng_.uniform());
}

void GroundTraffic::step(double dt) {
  for (std::size_t i = 0; i < p_.size(); ++i) {
    Vec2 to = goal_[i] - p_[i];
    if (to.norm() < speed_ * dt + 1.0) {
      goal_[i] = randomPoint();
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

void updateTracks(std::vector<TargetTrack>& tracks, const std::vector<Detection>& detections, double now,
                  double accel_sigma) {
  if (detections.empty()) return;
  // Gate against the track as it would be had the vehicle turned hard since it was last seen,
  // so a turn does not lose it; a detection that only fits that way widens the track first.
  std::vector<Mat4> turned(tracks.size());
  for (std::size_t k = 0; k < tracks.size(); ++k) {
    tracks[k].predictTo(now, accel_sigma);
    // A turn at any moment since: up to kTurnSpeed * since off the prediction (2 sigma), velocity up to kTurnSpeed off.
    const double since = std::clamp(now - tracks[k].last_seen, 0.0, kTurnWindow);
    turned[k] = tracks[k].P;
    turned[k].diagonal() += Vec4(sq(0.5 * kTurnSpeed * since), sq(0.5 * kTurnSpeed * since), sq(0.5 * kTurnSpeed), sq(0.5 * kTurnSpeed));
  }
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
