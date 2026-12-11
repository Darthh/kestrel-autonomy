// kestrel_nav: the navigation filter as a ROS node. Every measurement is applied at the time
// in its stamp: the filter's delayed-measurement replay absorbs both sensor latency and any
// reordering between topics. Publishes the estimate with its covariance at 50 Hz.
#include <algorithm>
#include <array>
#include <cmath>
#include <memory>

#include <geometry_msgs/msg/point_stamped.hpp>
#include <geometry_msgs/msg/pose_with_covariance_stamped.hpp>
#include <geometry_msgs/msg/twist_with_covariance_stamped.hpp>
#include <geometry_msgs/msg/vector3_stamped.hpp>
#include <nav_msgs/msg/odometry.hpp>
#include <rclcpp/rclcpp.hpp>
#include <sensor_msgs/msg/imu.hpp>

#include "kestrel/nav_filter.hpp"
#include "topics.hpp"

using namespace kestrel;
using namespace kestrel_ros;

namespace {
MatN startCov() {
  VecN sd;
  sd << 1.0, 1.0, 0.5, 0.05, 0.05, 0.05, 0.01, 0.01, 0.05, 0.05, 0.05, 0.05, 0.0035, 0.0035, 0.0035, 0.15, 0.15, 0.15, 0.02, 5.0, 5.0;
  MatN P = MatN::Zero();
  P.diagonal() = sd.cwiseAbs2();
  return P;
}
}  // namespace

class NavNode : public rclcpp::Node {
 public:
  NavNode() : Node("kestrel_nav"), filter_(makeFilter(declare_parameter("filter", std::string("eskf")), FilterParams{}, NavState{}, startCov())) {
    odom_ = create_publisher<nav_msgs::msg::Odometry>(kOdometry, 100);
    imu_ = create_subscription<sensor_msgs::msg::Imu>(kImu, 1000, [this](const sensor_msgs::msg::Imu& m) { onImu(m); });
    fix_ = create_subscription<geometry_msgs::msg::PoseWithCovarianceStamped>(kPositionFix, 100, [this](const geometry_msgs::msg::PoseWithCovarianceStamped& m) {
      const auto& c = m.pose.covariance;
      apply(gpsMeasurement(Vec3(m.pose.pose.position.x, m.pose.pose.position.y, m.pose.pose.position.z), std::sqrt(c[0]), std::sqrt(c[14])), m.header.stamp);
    });
    alt_ = create_subscription<geometry_msgs::msg::PointStamped>(kAltitude, 100, [this](const geometry_msgs::msg::PointStamped& m) {
      apply(baroMeasurement(m.point.z, 0.4), m.header.stamp);
    });
    heading_ = create_subscription<geometry_msgs::msg::Vector3Stamped>(kHeading, 100, [this](const geometry_msgs::msg::Vector3Stamped& m) {
      apply(magMeasurement(m.vector.z, 0.03), m.header.stamp);
    });
    vo_ = create_subscription<geometry_msgs::msg::TwistWithCovarianceStamped>(kVo, 100, [this](const geometry_msgs::msg::TwistWithCovarianceStamped& m) {
      const auto& v = m.twist.twist.linear;
      apply(voMeasurement(Vec3(v.x, v.y, v.z), std::sqrt(m.twist.covariance[0]), 0), m.header.stamp);
    });
  }

 private:
  void onImu(const sensor_msgs::msg::Imu& m) {
    const double t = seconds(m.header.stamp);
    if (last_imu_ >= 0.0 && t > last_imu_) {
      filter_->predict(Vec3(m.linear_acceleration.x, m.linear_acceleration.y, m.linear_acceleration.z),
                       Vec3(m.angular_velocity.x, m.angular_velocity.y, m.angular_velocity.z), t - last_imu_);
      // shortcut: one period for the whole history assumes a steady IMU rate; per-step times would not.
      // The median of recent gaps ignores dropped bursts and clock jumps, yet follows a real rate change.
      gaps_[static_cast<std::size_t>(samples_) % gaps_.size()] = t - last_imu_;
      const auto n = static_cast<std::ptrdiff_t>(std::min<std::size_t>(static_cast<std::size_t>(samples_) + 1, gaps_.size()));
      auto recent = gaps_;
      std::nth_element(recent.begin(), recent.begin() + n / 2, recent.begin() + n);
      imu_period_ = recent[static_cast<std::size_t>(n / 2)];
      if (++samples_ % 4 == 0) publish(t);
    }
    last_imu_ = t;
  }

  void apply(Measurement m, const builtin_interfaces::msg::Time& when) {
    if (last_imu_ < 0.0) return;
    // Clamp before the cast: a stale stamp must not overflow int. Older than the history is refused by update().
    const double steps = std::clamp((last_imu_ - seconds(when)) / imu_period_, 0.0, 1e6);
    m.delay_steps = static_cast<int>(std::lround(steps));
    filter_->update(m);
  }

  void publish(double t) {
    const NavState& x = filter_->state();
    const MatN& P = filter_->cov();
    nav_msgs::msg::Odometry o;
    o.header.stamp = stamp(t);
    o.header.frame_id = kNedFrame;
    o.child_frame_id = kBodyFrame;
    o.pose.pose.position.x = x.p.x();
    o.pose.pose.position.y = x.p.y();
    o.pose.pose.position.z = x.p.z();
    o.pose.pose.orientation.w = x.q.w();
    o.pose.pose.orientation.x = x.q.x();
    o.pose.pose.orientation.y = x.q.y();
    o.pose.pose.orientation.z = x.q.z();
    o.twist.twist.linear.x = x.v.x();  // world-frame (NED) velocity
    o.twist.twist.linear.y = x.v.y();
    o.twist.twist.linear.z = x.v.z();
    for (int r = 0; r < 3; ++r) {
      for (int c = 0; c < 3; ++c) {
        o.pose.covariance[static_cast<std::size_t>(r * 6 + c)] = P(r, c);
        o.pose.covariance[static_cast<std::size_t>((r + 3) * 6 + c + 3)] = P(6 + r, 6 + c);
        o.twist.covariance[static_cast<std::size_t>(r * 6 + c)] = P(3 + r, 3 + c);
      }
    }
    odom_->publish(o);
  }

  std::unique_ptr<NavFilter> filter_;
  double last_imu_ = -1.0;
  double imu_period_ = 0.005;  // s, measured: the filter's history counts IMU steps, not seconds
  std::array<double, 15> gaps_{};  // recent IMU sample gaps
  long samples_ = 0;
  rclcpp::Publisher<nav_msgs::msg::Odometry>::SharedPtr odom_;
  rclcpp::Subscription<sensor_msgs::msg::Imu>::SharedPtr imu_;
  rclcpp::Subscription<geometry_msgs::msg::PoseWithCovarianceStamped>::SharedPtr fix_;
  rclcpp::Subscription<geometry_msgs::msg::PointStamped>::SharedPtr alt_;
  rclcpp::Subscription<geometry_msgs::msg::Vector3Stamped>::SharedPtr heading_;
  rclcpp::Subscription<geometry_msgs::msg::TwistWithCovarianceStamped>::SharedPtr vo_;
};

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<NavNode>());
  rclcpp::shutdown();
  return 0;
}
