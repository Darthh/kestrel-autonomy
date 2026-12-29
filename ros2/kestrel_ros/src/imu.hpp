#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <deque>
#include <optional>

#include "kestrel/nav.hpp"

namespace kestrel_ros {
// A late or repeated sample must not move the next prediction's start time backwards.
template <class T>
T imuInterval(T stamp, std::optional<T>& last) {
  if (last && stamp <= *last) return 0;
  const T dt = last ? stamp - *last : 0;
  last = stamp;
  return dt;
}

// How many of the kept IMU samples came after `when`, all on one clock: a measurement's delay in filter steps.
// Nothing for one older than they reach back, or from a clock that runs ahead of theirs.
inline std::optional<int> stepsSince(const std::deque<std::uint64_t>& stamps_us, std::uint64_t when) {
  if (stamps_us.empty() || when < stamps_us.front() || when > stamps_us.back() + 50000) return std::nullopt;
  return static_cast<int>(std::count_if(stamps_us.begin(), stamps_us.end(), [when](std::uint64_t s) { return s > when; }));
}

// What turns a px4_msgs VehicleOdometry velocity into the body frame (forward, right, down). A velocity in the
// frame of its pose (NED, or level with a heading of its own) turns by the message's own attitude `q`.
// Nothing when the frame is unknown or the attitude is missing.
inline std::optional<kestrel::Quat> velocityToBody(int velocity_frame, int pose_frame, const kestrel::Quat& q) {
  constexpr int kNed = 1, kFrd = 2, kBodyFrd = 3;  // VELOCITY_FRAME_*; POSE_FRAME_NED and _FRD have the same numbers
  if (velocity_frame == kBodyFrd) return kestrel::Quat::Identity();
  if ((velocity_frame != kNed && velocity_frame != kFrd) || velocity_frame != pose_frame) return std::nullopt;
  if (!q.coeffs().allFinite() || std::abs(q.norm() - 1.0) > 0.01) return std::nullopt;
  return q.normalized().conjugate();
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
