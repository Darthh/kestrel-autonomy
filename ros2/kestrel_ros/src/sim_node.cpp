// kestrel_sim: the truth vehicle and its sensors, as ROS topics. Drives the vehicle with
// whatever acceleration command arrives on /kestrel/accel_cmd. Time is simulation time,
// carried in message stamps; `speedup` sets how fast it runs against the wall clock.
#include <deque>
#include <memory>

#include <geometry_msgs/msg/point_stamped.hpp>
#include <geometry_msgs/msg/pose_with_covariance_stamped.hpp>
#include <geometry_msgs/msg/twist_with_covariance_stamped.hpp>
#include <geometry_msgs/msg/vector3_stamped.hpp>
#include <nav_msgs/msg/odometry.hpp>
#include <rclcpp/rclcpp.hpp>
#include <sensor_msgs/msg/imu.hpp>
#include <std_msgs/msg/float64.hpp>

#include "kestrel/vehicle.hpp"
#include "topics.hpp"

using namespace kestrel;
using namespace kestrel_ros;

class SimNode : public rclcpp::Node {
 public:
  SimNode()
      : Node("kestrel_sim"),
        rng_(static_cast<std::uint64_t>(declare_parameter("seed", 1))),
        vehicle_(spec_, WindSpec{4.0, 270.0, 0.8, 20.0}, terrain_, rng_) {
    const double speedup = declare_parameter("speedup", 1.0);
    imu_ = create_publisher<sensor_msgs::msg::Imu>(kImu, 1000);
    fix_ = create_publisher<geometry_msgs::msg::PoseWithCovarianceStamped>(kPositionFix, 100);
    alt_ = create_publisher<geometry_msgs::msg::PointStamped>(kAltitude, 100);
    heading_ = create_publisher<geometry_msgs::msg::Vector3Stamped>(kHeading, 100);
    vo_ = create_publisher<geometry_msgs::msg::TwistWithCovarianceStamped>(kVo, 100);
    truth_ = create_publisher<nav_msgs::msg::Odometry>(kTruth, 100);
    battery_ = create_publisher<std_msgs::msg::Float64>(kBattery, 10);
    cmd_sub_ = create_subscription<geometry_msgs::msg::Vector3Stamped>(
        kAccelCmd, 10, [this](const geometry_msgs::msg::Vector3Stamped& m) { cmd_ = Vec3(m.vector.x, m.vector.y, m.vector.z); });
    // Each tick advances 10 ms of simulation (two IMU samples).
    timer_ = create_wall_timer(std::chrono::duration<double>(0.01 / speedup), [this] { tick(); });
  }

 private:
  void tick() {
    for (int i = 0; i < 2; ++i) step();
  }

  void step() {
    const double dt = 1.0 / spec_.imu_rate;
    const ImuSample imu = vehicle_.step(cmd_, dt);
    ++k_;
    const double t = k_ * dt;
    if (!vehicle_.onGround()) battery_level_ -= (0.10 + 0.0005 * vehicle_.truth().v.squaredNorm()) * dt;

    sensor_msgs::msg::Imu m;
    m.header.stamp = stamp(t);
    m.header.frame_id = kBodyFrame;
    m.linear_acceleration.x = imu.accel.x();
    m.linear_acceleration.y = imu.accel.y();
    m.linear_acceleration.z = imu.accel.z();
    m.angular_velocity.x = imu.gyro.x();
    m.angular_velocity.y = imu.gyro.y();
    m.angular_velocity.z = imu.gyro.z();
    m.orientation_covariance[0] = -1.0;  // no orientation in this message
    imu_->publish(m);

    if (k_ % 40 == 0) {
      const Vec3 p = vehicle_.gpsPosition();
      geometry_msgs::msg::PoseWithCovarianceStamped fix;
      fix.header.stamp = stamp(t);
      fix.header.frame_id = kNedFrame;
      fix.pose.pose.position.x = p.x();
      fix.pose.pose.position.y = p.y();
      fix.pose.pose.position.z = p.z();
      fix.pose.covariance[0] = fix.pose.covariance[7] = spec_.gps_sigma_h * spec_.gps_sigma_h;
      fix.pose.covariance[14] = spec_.gps_sigma_v * spec_.gps_sigma_v;
      fix_->publish(fix);
    }
    if (k_ % 8 == 0) {
      geometry_msgs::msg::PointStamped alt;
      alt.header.stamp = stamp(t);
      alt.point.z = vehicle_.baroAltitude();
      alt_->publish(alt);
    }
    if (k_ % 20 == 0) {
      geometry_msgs::msg::Vector3Stamped h;
      h.header.stamp = stamp(t);
      h.vector.z = vehicle_.magYaw();
      heading_->publish(h);
    }
    // VO frames are captured now and delivered vo_delay later, stamped with the capture time.
    if (k_ % 10 == 0) vo_queue_.emplace_back(t, vehicle_.voVelocity());
    while (!vo_queue_.empty() && vo_queue_.front().first + spec_.vo_delay <= t + 1e-9) {
      geometry_msgs::msg::TwistWithCovarianceStamped vo;
      vo.header.stamp = stamp(vo_queue_.front().first);
      vo.header.frame_id = kBodyFrame;
      vo.twist.twist.linear.x = vo_queue_.front().second.x();
      vo.twist.twist.linear.y = vo_queue_.front().second.y();
      vo.twist.twist.linear.z = vo_queue_.front().second.z();
      vo.twist.covariance[0] = vo.twist.covariance[7] = vo.twist.covariance[14] = spec_.vo_sigma * spec_.vo_sigma;
      vo_->publish(vo);
      vo_queue_.pop_front();
    }
    if (k_ % 20 == 0) {
      const TruthState& x = vehicle_.truth();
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
      o.twist.twist.linear.x = x.v.x();
      o.twist.twist.linear.y = x.v.y();
      o.twist.twist.linear.z = x.v.z();
      truth_->publish(o);
      std_msgs::msg::Float64 b;
      b.data = battery_level_;
      battery_->publish(b);
    }
  }

  SensorSpec spec_;
  Terrain terrain_;
  Rng rng_;
  Vehicle vehicle_;
  Vec3 cmd_ = Vec3::Zero();
  long k_ = 0;
  double battery_level_ = 100.0;
  std::deque<std::pair<double, Vec3>> vo_queue_;
  rclcpp::Publisher<sensor_msgs::msg::Imu>::SharedPtr imu_;
  rclcpp::Publisher<geometry_msgs::msg::PoseWithCovarianceStamped>::SharedPtr fix_;
  rclcpp::Publisher<geometry_msgs::msg::PointStamped>::SharedPtr alt_;
  rclcpp::Publisher<geometry_msgs::msg::Vector3Stamped>::SharedPtr heading_;
  rclcpp::Publisher<geometry_msgs::msg::TwistWithCovarianceStamped>::SharedPtr vo_;
  rclcpp::Publisher<nav_msgs::msg::Odometry>::SharedPtr truth_;
  rclcpp::Publisher<std_msgs::msg::Float64>::SharedPtr battery_;
  rclcpp::Subscription<geometry_msgs::msg::Vector3Stamped>::SharedPtr cmd_sub_;
  rclcpp::TimerBase::SharedPtr timer_;
};

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<SimNode>());
  rclcpp::shutdown();
  return 0;
}
