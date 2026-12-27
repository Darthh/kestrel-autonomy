#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <deque>
#include <limits>

#include "kestrel/nav.hpp"

// Fault detection, isolation and recovery (FDIR) building blocks.
namespace kestrel {

// Detects slow GPS spoofing that each single innovation gate would accept. GPS is compared
// with an independent navigation solution that never uses GPS (IMU, VO, drag, baro, mag).
// q = d' (P_ref + R_gps)^-1 d is chi-square with 2 dof (mean 2) when GPS is honest; a
// one-sided CUSUM S = max(0, S + q - k) accumulates the excess and alarms when S > h.
// The reference error drifts slowly, so successive q are correlated: k sits near the 99th
// percentile (10) so honest drift never accumulates, while a growing spoof offset soon does.
class SpoofMonitor {
 public:
  SpoofMonitor(double allowance = 10.0, double threshold = 40.0) : k_(allowance), h_(threshold) {}
  // Returns true once the alarm has been raised (it latches).
  bool update(const Vec2& gps_ne, double gps_sigma, const Vec2& reference_ne, const Mat2& reference_cov);
  // m: how far off a false GPS position can be without ever raising the alarm, along the direction the
  // reference knows least. It grows with the reference's own uncertainty, as when the camera is out.
  double blindSpot(double gps_sigma, const Mat2& reference_cov) const;
  double statistic() const { return s_; }
  bool alarmed() const { return alarmed_; }

 private:
  double k_, h_;
  double s_ = 0.0;
  bool alarmed_ = false;
};

// When GPS and the GPS-free reference drift apart, says which of them went wrong, from how they part. A spoofer
// walks the fix steadily across the ground, whatever the vehicle does. A camera that is biased or off in scale, or a
// wrong heading, moves the reference with the vehicle: the error turns when it turns and stops when it stops. Each
// cause, steady or growing, is fitted to the last minute of GPS minus reference, from whatever moment suits it best.
class GpsArbiter {
 public:
  enum class Cause { Unclear, Gps, Camera, Heading };
  void add(double t, const Vec2& gps_ne, const Vec2& reference_ne, double heading);  // at every fix
  Cause judge(double gps_sigma, bool last_chance) const;  // with last_chance, less evidence clears GPS
  void clear() { samples_.clear(); }

 private:
  struct Sample {
    double t;
    Vec2 off, at;    // GPS minus reference, and the reference itself
    Vec2 nose;       // the nose's direction added up over time: how far a unit bias along it has carried
    Vec2 at_t, nose_t;  // the same two added up with time as a weight, for errors that grow
  };
  std::deque<Sample> samples_;
};

// Isolates a sensor whose measurements keep failing their innovation gate, and re-admits it
// once its innovations look healthy again (checked without applying them).
class SensorHealth {
 public:
  static constexpr std::size_t kWindow = 20;
  explicit SensorHealth(int max_rejects = 12) : max_rejects_(max_rejects) {}
  // Record one update attempt. Returns true when the healthy/isolated state changed.
  bool record(bool passed_gate);
  bool healthy() const { return healthy_; }
  int rejects() const;  // among the last kWindow attempts
  void clear() { *this = SensorHealth(max_rejects_); }

 private:
  std::array<bool, kWindow> window_{};
  std::size_t next_ = 0;
  std::size_t count_ = 0;
  int max_rejects_;
  bool healthy_ = true;
};

// A live MEMS sensor always shows noise; an output that is bit-for-bit constant for
// `samples` readings is stuck.
class StuckDetector {
 public:
  explicit StuckDetector(int samples = 100) : samples_(samples) {}
  bool update(const Vec3& reading);  // returns true while some axis is stuck
  int stuckAxis() const { return axis_; }  // -1 if none
  bool repeating() const { return std::any_of(repeats_.begin(), repeats_.end(), [](int n) { return n > 0; }); }

 private:
  int samples_;
  Vec3 last_ = Vec3::Constant(std::numeric_limits<double>::quiet_NaN());
  std::array<int, 3> repeats_{};
  int axis_ = -1;
};

// How far a sensor's readings scatter, per axis (1 sigma). It looks at what a reading does not share with a straight
// line through the two before it: a vehicle moves too smoothly to show there. Only scatter that lasts counts, the least
// of three half seconds (at 200 Hz) in a row: a single jolt falls into two of them at most.
class ScatterMeter {
 public:
  void update(const Vec3& reading);
  Vec3 sigma() const { return blocks_[0].cwiseMin(blocks_[1]).cwiseMin(blocks_[2]).cwiseSqrt(); }

 private:
  static constexpr int kBlock = 100;  // readings
  Vec3 last_ = Vec3::Zero(), before_ = Vec3::Zero(), sum_ = Vec3::Zero();
  std::array<Vec3, 3> blocks_{Vec3::Zero(), Vec3::Zero(), Vec3::Zero()};  // variances
  int seen_ = 0, filled_ = 0;
  std::size_t next_ = 0;
};

}  // namespace kestrel
