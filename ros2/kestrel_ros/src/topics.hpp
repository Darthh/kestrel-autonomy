#pragma once

// Topic names and conventions shared by the Kestrel nodes. World frame "map_ned" is NED
// (north, east, down); the body frame "base_link_frd" is forward-right-down, as in PX4.
#include <builtin_interfaces/msg/time.hpp>
#include <cstdint>
#include <nav_msgs/msg/odometry.hpp>
#include <sensor_msgs/msg/imu.hpp>

#include "kestrel/imu_model.hpp"
#include "kestrel/nav.hpp"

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
inline constexpr const char* kImage = "/kestrel/camera/image_raw";         // sensor_msgs/Image, mono8
inline constexpr const char* kCameraInfo = "/kestrel/camera/camera_info";  // sensor_msgs/CameraInfo
inline constexpr const char* kPoints = "/kestrel/lidar/points";  // sensor_msgs/PointCloud2: x, y, z, time (s, from the stamp back), ring
inline constexpr const char* kNedFrame = "map_ned";
inline constexpr const char* kBodyFrame = "base_link_frd";
inline constexpr const char* kCameraFrame = "camera_optical";  // x right, y down, z forward in the picture
inline constexpr const char* kLidarFrame = "lidar_frd";

inline double seconds(const builtin_interfaces::msg::Time& t) { return t.sec + 1e-9 * t.nanosec; }
inline builtin_interfaces::msg::Time stamp(double t) {
  builtin_interfaces::msg::Time out;
  out.sec = static_cast<int32_t>(t);
  out.nanosec = static_cast<uint32_t>((t - out.sec) * 1e9);
  return out;
}

inline sensor_msgs::msg::Imu imuMessage(double t, const kestrel::ImuSample& sample) {
  sensor_msgs::msg::Imu m;
  m.header.stamp = stamp(t);
  m.header.frame_id = kBodyFrame;
  m.linear_acceleration.x = sample.accel.x();
  m.linear_acceleration.y = sample.accel.y();
  m.linear_acceleration.z = sample.accel.z();
  m.angular_velocity.x = sample.gyro.x();
  m.angular_velocity.y = sample.gyro.y();
  m.angular_velocity.z = sample.gyro.z();
  m.orientation_covariance[0] = -1.0;  // no orientation in this message
  return m;
}

inline nav_msgs::msg::Odometry odometry(double t, const kestrel::Vec3& p, const kestrel::Quat& q,
                                        const kestrel::Vec3& v, const kestrel::MatN* cov = nullptr) {
  nav_msgs::msg::Odometry o;
  o.header.stamp = stamp(t);
  o.header.frame_id = kNedFrame;
  o.child_frame_id = kBodyFrame;
  o.pose.pose.position.x = p.x();
  o.pose.pose.position.y = p.y();
  o.pose.pose.position.z = p.z();
  o.pose.pose.orientation.w = q.w();
  o.pose.pose.orientation.x = q.x();
  o.pose.pose.orientation.y = q.y();
  o.pose.pose.orientation.z = q.z();
  const kestrel::Mat3 R = q.toRotationMatrix();
  const kestrel::Vec3 body = R.transpose() * v;
  o.twist.twist.linear.x = body.x();
  o.twist.twist.linear.y = body.y();
  o.twist.twist.linear.z = body.z();
  if (cov) {
    // Pose uses world axes, including the filter's body-frame attitude error. Twist uses body axes.
    const auto& P = *cov;
    const kestrel::Mat3 vel = R.transpose() * P.block<3, 3>(3, 3) * R;
    const kestrel::Mat3 att = R * P.block<3, 3>(6, 6) * R.transpose();
    const kestrel::Mat3 cross = P.block<3, 3>(0, 6) * R.transpose();
    for (int r = 0; r < 3; ++r) {
      for (int c = 0; c < 3; ++c) {
        const auto i = static_cast<std::size_t>(6 * r + c);
        o.pose.covariance[i] = P(r, c);
        o.pose.covariance[i + 3] = cross(r, c);
        o.pose.covariance[i + 18] = cross(c, r);
        o.pose.covariance[i + 21] = att(r, c);
        o.twist.covariance[i] = vel(r, c);
      }
    }
  }
  return o;
}
}  // namespace kestrel_ros
