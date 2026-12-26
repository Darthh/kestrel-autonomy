#pragma once

#include <algorithm>
#include <cmath>
#include <deque>
#include <string_view>

#include "kestrel/rng.hpp"
#include "kestrel/sensors.hpp"

namespace kestrel {

// Physical delivery orders frames. Only the camera's reported timestamp is available to the filter.
struct VoFrame {
  long long capture, delivery;
  double reported;
  Vec3 velocity;
  int lag = 0;
  std::string_view status = "delivered";
};

class VoQueue {
 public:
  explicit VoQueue(const Rng& run) : noise_(run.stream(12)) {}

  static int history(const SensorSpec& s) {
    const double delay = s.vo_delay + s.vo_delivery_jitter + std::abs(s.vo_clock_offset) + s.vo_timestamp_jitter;
    return static_cast<int>(std::lround((delay + (s.vo_clock_drift_ppm != 0 ? .1 : 0.)) * s.imu_rate)) + 8;
  }

  void capture(const SensorSpec& s, long long tick, const Vec3& z) {
    const double jitter = 2 * noise_.uniform() - 1, latency = 2 * noise_.uniform() - 1;
    const bool drop = noise_.uniform() < s.vo_drop_probability;
    const auto delay = std::llround(std::max(0., s.vo_delay + latency * s.vo_delivery_jitter) * s.imu_rate);
    const double stamp = tick / s.imu_rate * (1 + 1e-6 * s.vo_clock_drift_ppm)
                         + s.vo_clock_offset + jitter * s.vo_timestamp_jitter;
    VoFrame frame{tick, drop ? tick : tick + delay, stamp, z};
    if (drop) frame.status = "dropped";
    const auto pos = std::upper_bound(pending_.begin(), pending_.end(), frame.delivery,
                                      [](long long t, const VoFrame& f) { return t < f.delivery; });
    pending_.insert(pos, frame);
  }

  template <typename Fuse, typename Log>
  void deliver(const SensorSpec& s, long long tick, Fuse fuse, Log log) {
    while (!pending_.empty() && pending_.front().delivery <= tick) {
      auto& f = pending_.front();
      const auto reported = std::llround(f.reported * s.imu_rate);
      if (f.status != "dropped") {
        if (reported < 0 || reported > tick || tick - reported >= history(s)) {
          f.status = "invalid_time";
        } else {
          f.lag = static_cast<int>(tick - reported);
          fuse(f);
        }
      }
      if (s.voTiming()) log(f);
      pending_.pop_front();
    }
  }

 private:
  Rng noise_;
  std::deque<VoFrame> pending_;
};
}  // namespace kestrel
