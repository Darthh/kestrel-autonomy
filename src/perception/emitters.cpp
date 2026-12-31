#include "kestrel/emitters.hpp"

#include <algorithm>
#include <cmath>

#include "kestrel/daa.hpp"

namespace kestrel {
namespace {

constexpr double kClutterElevation = 3.0 * kPi / 180.0;  // rad above the horizon, below which clutter hides a drone
constexpr double kEmitterSpeed = 3.0;                    // m/s, 1-sigma per axis of how fast a radar drives
constexpr double kSteady = 30.0;                         // s over which it keeps its velocity
constexpr double kNearest = 10.0;                        // m, a bearing from closer than this says nothing useful
constexpr int kEachSide = 3;                             // guesses nearer, and further, than the strength suggests
constexpr double kStep = 0.2;                            // between their logs: together they reach two sigma
constexpr double kHopeless = 1e-6;                       // a guess less likely than this is given up
constexpr double kRefuted = 30.0;                        // squared sigmas off, for both readings together: chance has it once in 3 million

}  // namespace

double searchLookProb(double half_range, const Vec3& radar, const Vec3& drone) {
  const Vec3 d = drone - radar;
  const double elevation = std::atan2(-d.z(), d.head<2>().norm());
  if (elevation <= 0.0) return 0.0;
  RadarSpec spec;
  // The echo falls with the square of the elevation in clutter, so the range with its square root.
  spec.range = half_range * std::sqrt(std::min(1.0, elevation / kClutterElevation));
  return radarDetectProb(spec, d.norm());
}

void LookTrack::look(bool hit) {
  looks = (looks << 1 | (hit ? 1U : 0U)) & 7U;
  const unsigned hits = (looks & 1U) + (looks >> 1 & 1U) + (looks >> 2);
  held = hits >= 2 || (held && hits > 0);
}

double EmitterTrack::Guess::correct(const Vec5& h, double residual, double var) {
  const Vec5 Ph = P * h;
  const double s = h.dot(Ph) + var;
  const Vec5 gain = Ph / s;
  x += gain * residual;
  const Mat5 keep = Mat5::Identity() - gain * h.transpose();
  P = keep * P * keep.transpose() + var * gain * gain.transpose();
  weight *= std::exp(-0.5 * sq(residual) / s) / std::sqrt(s);
  return sq(residual) / s;
}

void EmitterTrack::hear(const Bearing& b, double now) {
  const bool first = !heard();
  if (first) {
    const Vec2 along(std::cos(b.angle), std::sin(b.angle)), across(-along.y(), along.x());
    for (int k = -kEachSide; k <= kEachSide; ++k) {
      const double off = kStep * k, range = b.range * std::exp(off), sigma = 0.5 * kStep;
      Guess g;
      g.x << b.from + range * along, 0.0, 0.0, -off;
      g.P.setZero();
      g.P.topLeftCorner<2, 2>() = sq(sigma * range) * along * along.transpose() + sq(b.sigma * range) * across * across.transpose();
      g.P(2, 2) = g.P(3, 3) = sq(kEmitterSpeed);
      g.P(4, 4) = sq(sigma) + sq(kSweepSigma);
      g.P.block<2, 1>(0, 4) = -sq(sigma) * range * along;  // further away means a stronger radar
      g.P.block<1, 2>(4, 0) = g.P.block<2, 1>(0, 4).transpose();
      g.weight = std::exp(-0.5 * sq(off) / (sq(kPowerSigma) + sq(kSweepSigma)));
      guesses_.push_back(g);
    }
    t_ = now;
  }
  predictTo(now);
  last_heard_ = now;
  double most = 0.0, off = first ? 0.0 : 1e9;  // of the guess that fits best
  for (Guess& g : guesses_) {
    double by = 0.0;
    if (!first) {
      Vec2 d = g.x.head<2>() - b.from;
      if (d.norm() > kNearest) {
        Vec5 h = Vec5::Zero();
        h.head<2>() = Vec2(-d.y(), d.x()) / d.squaredNorm();  // how the bearing changes with the state
        by += g.correct(h, std::remainder(b.angle - std::atan2(d.y(), d.x()), 2.0 * kPi), sq(b.sigma));
        d = g.x.head<2>() - b.from;
      }
      if (d.norm() > kNearest) {
        Vec5 h = Vec5::Zero();
        h.head<2>() = d / d.squaredNorm();  // and the log of the strength's range
        h(4) = 1.0;
        by += g.correct(h, std::log(b.range) - std::log(d.norm()) - g.x(4), sq(kSweepSigma));
      }
    }
    most = std::max(most, g.weight);
    off = std::min(off, by);
  }
  if (off > kRefuted) {  // it is nowhere near any of them: start again from here
    guesses_.clear();
    return hear(b, now);
  }
  guesses_.erase(std::remove_if(guesses_.begin(), guesses_.end(), [&](const Guess& g) { return !(g.weight > kHopeless * most); }), guesses_.end());
  double sum = 0.0;
  for (const Guess& g : guesses_) sum += g.weight;
  for (Guess& g : guesses_) g.weight /= sum;
}

// Its velocity wanders about zero (an Ornstein-Uhlenbeck process), so a silent radar's place grows
// less certain without the track running off.
void EmitterTrack::predictTo(double now) {
  const double dt = now - t_;
  if (dt <= 0.0) return;
  t_ = now;
  const double e = std::exp(-dt / kSteady), v = sq(kEmitterSpeed);
  Mat5 F = Mat5::Identity(), Q = Mat5::Zero();
  for (int k = 0; k < 2; ++k) {
    F(k, k + 2) = kSteady * (1.0 - e);
    F(k + 2, k + 2) = e;
    Q(k, k) = v * kSteady * (2.0 * dt - kSteady * (3.0 - 4.0 * e + e * e));
    Q(k, k + 2) = Q(k + 2, k) = v * kSteady * sq(1.0 - e);
    Q(k + 2, k + 2) = v * (1.0 - e * e);
  }
  for (Guess& g : guesses_) {
    g.x = F * g.x;
    g.P = F * g.P * F.transpose() + Q;
  }
}

EmitterTrack::Vec5 EmitterTrack::mean() const {
  Vec5 x = Vec5::Zero();
  for (const Guess& g : guesses_) x += g.weight * g.x;
  return x;
}

Mat2 EmitterTrack::positionCov() const {
  const Vec2 at = position();
  Mat2 c = Mat2::Zero();
  for (const Guess& g : guesses_) {
    const Vec2 off = g.x.head<2>() - at;
    c += g.weight * (g.P.topLeftCorner<2, 2>() + off * off.transpose());
  }
  return c;
}

double EmitterTrack::sigma() const {
  const Mat2 c = positionCov();
  return std::sqrt(0.5 * (c(0, 0) + c(1, 1)) + std::hypot(0.5 * (c(0, 0) - c(1, 1)), c(0, 1)));
}

}  // namespace kestrel
