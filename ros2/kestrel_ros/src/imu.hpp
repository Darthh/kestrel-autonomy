#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <optional>

namespace kestrel_ros {
// A late or repeated sample must not move the next prediction's start time backwards.
template <class T>
T imuInterval(T stamp, std::optional<T>& last) {
  if (last && stamp <= *last) return 0;
  const T dt = last ? stamp - *last : 0;
  last = stamp;
  return dt;
}

// PX4 external-vision quality (0..100): 0 when stale, nonfinite or losing all updates; otherwise
// scaled by uncertainty and recent acceptance rate so EKF2 stops fusing degraded estimates.
inline std::int8_t visionQuality(double pos_var_trace, double age_s, int accepted, int total, bool finite = true,
                                 double max_age_s = 0.5, double ref_sigma_m = 25.0) {
  if (!finite || !(pos_var_trace >= 0.0) || !std::isfinite(pos_var_trace) || !(age_s >= 0.0) || age_s > max_age_s)
    return 0;
  if (total > 0 && accepted <= 0) return 0;
  const double sigma_factor = std::clamp(1.0 - std::sqrt(pos_var_trace) / ref_sigma_m, 0.05, 1.0);
  const double age_factor = std::clamp(1.0 - age_s / max_age_s, 0.1, 1.0);
  const double track_factor = total > 0 ? std::clamp(static_cast<double>(accepted) / total, 0.0, 1.0) : 1.0;
  return static_cast<std::int8_t>(std::clamp<int>(static_cast<int>(std::lround(100.0 * sigma_factor * age_factor * track_factor)), 1, 100));
}

// Tracks reference-frame jumps so PX4's EKF2 sees an incremented reset_counter after relocalization.
struct FrameJumpTracker {
  std::uint8_t reset_counter = 0;
  bool has_last = false;
  double lx = 0.0, ly = 0.0, lz = 0.0;
  bool update(double x, double y, double z, double jump_threshold = 5.0) {
    bool jumped = false;
    if (has_last) {
      const double dist = std::sqrt((x - lx) * (x - lx) + (y - ly) * (y - ly) + (z - lz) * (z - lz));
      if (dist > jump_threshold) {
        ++reset_counter;
        jumped = true;
      }
    }
    lx = x;
    ly = y;
    lz = z;
    has_last = true;
    return jumped;
  }
};
}  // namespace kestrel_ros
