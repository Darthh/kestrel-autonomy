#pragma once

// Topic names and conventions shared by the Kestrel nodes. World frame "map_ned" is NED
// (north, east, down); the body frame "base_link_frd" is forward-right-down, as in PX4.
#include <builtin_interfaces/msg/time.hpp>
#include <cstdint>

namespace kestrel_ros {
inline constexpr const char* kImu = "/kestrel/imu";                  // sensor_msgs/Imu (body FRD)
inline constexpr const char* kPositionFix = "/kestrel/position_fix"; // geometry_msgs/PoseWithCovarianceStamped (NED)
inline constexpr const char* kAltitude = "/kestrel/altitude";        // geometry_msgs/PointStamped: z = altitude up
inline constexpr const char* kHeading = "/kestrel/heading";          // geometry_msgs/Vector3Stamped: z = yaw (rad)
inline constexpr const char* kVo = "/kestrel/vo";                    // geometry_msgs/TwistWithCovarianceStamped (body), stamped at capture
inline constexpr const char* kOdometry = "/kestrel/odometry";        // nav_msgs/Odometry: the filter's estimate
inline constexpr const char* kTruth = "/kestrel/truth";              // nav_msgs/Odometry: simulator ground truth
inline constexpr const char* kBattery = "/kestrel/battery";          // std_msgs/Float64 (%)
inline constexpr const char* kAccelCmd = "/kestrel/accel_cmd";       // geometry_msgs/Vector3Stamped (NED, m/s^2)
inline constexpr const char* kBehavior = "/kestrel/behavior";        // std_msgs/String: active tree branch
inline constexpr const char* kOutcome = "/kestrel/outcome";          // std_msgs/String: published once, at the end
inline constexpr const char* kNedFrame = "map_ned";
inline constexpr const char* kBodyFrame = "base_link_frd";

inline double seconds(const builtin_interfaces::msg::Time& t) { return t.sec + 1e-9 * t.nanosec; }
inline builtin_interfaces::msg::Time stamp(double t) {
  builtin_interfaces::msg::Time out;
  out.sec = static_cast<int32_t>(t);
  out.nanosec = static_cast<uint32_t>((t - out.sec) * 1e9);
  return out;
}
}  // namespace kestrel_ros
