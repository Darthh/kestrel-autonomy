// kestrel_mission: the behavior tree and controller as a ROS node. Reads the estimate from
// /kestrel/odometry, ticks the tree at 10 Hz of simulation time, and answers every estimate
// with an acceleration command. Publishes the active branch and, once, the outcome.
#include <memory>
#include <string>

#include <geometry_msgs/msg/vector3_stamped.hpp>
#include <nav_msgs/msg/odometry.hpp>
#include <rclcpp/rclcpp.hpp>
#include <std_msgs/msg/float64.hpp>
#include <std_msgs/msg/string.hpp>

#include "kestrel/config.hpp"
#include "kestrel/mission.hpp"
#include "topics.hpp"

using namespace kestrel;
using namespace kestrel_ros;

class MissionNode : public rclcpp::Node {
 public:
  MissionNode()
      : Node("kestrel_mission"),
        mission_(Scenario::fromConfig(Config::load(declare_parameter("scenario", std::string("scenarios/nominal.cfg"))))) {
    cmd_ = create_publisher<geometry_msgs::msg::Vector3Stamped>(kAccelCmd, 10);
    behavior_ = create_publisher<std_msgs::msg::String>(kBehavior, 10);
    outcome_ = create_publisher<std_msgs::msg::String>(kOutcome, rclcpp::QoS(1).transient_local());
    battery_sub_ = create_subscription<std_msgs::msg::Float64>(kBattery, 10, [this](const std_msgs::msg::Float64& m) { battery_ = m.data; });
    odom_sub_ = create_subscription<nav_msgs::msg::Odometry>(kOdometry, 100, [this](const nav_msgs::msg::Odometry& m) { onOdometry(m); });
  }

 private:
  void onOdometry(const nav_msgs::msg::Odometry& m) {
    const double t = seconds(m.header.stamp);
    MissionInputs in;
    in.t = t;
    in.nav.p = Vec3(m.pose.pose.position.x, m.pose.pose.position.y, m.pose.pose.position.z);
    in.nav.v = Vec3(m.twist.twist.linear.x, m.twist.twist.linear.y, m.twist.twist.linear.z);
    const auto& o = m.pose.pose.orientation;
    in.nav.q = Quat(o.w, o.x, o.y, o.z);
    for (int r = 0; r < 3; ++r)
      for (int c = 0; c < 3; ++c) in.pos_cov(r, c) = m.pose.covariance[static_cast<std::size_t>(r * 6 + c)];
    in.battery = battery_;
    in.height_agl = -in.nav.p.z();  // flat ground in this demo
    if (t >= next_tick_) {
      next_tick_ = t + 0.1;
      mission_.tick(in);
      std_msgs::msg::String b;
      b.data = mission_.activePath();
      behavior_->publish(b);
      if (mission_.finished() && !reported_) {
        reported_ = true;
        std_msgs::msg::String done;
        done.data = mission_.outcome();
        outcome_->publish(done);
        RCLCPP_INFO(get_logger(), "mission finished: %s at t = %.1f s", done.data.c_str(), t);
      }
    }
    const Vec3 a = mission_.accelCommand(in.nav);
    geometry_msgs::msg::Vector3Stamped cmd;
    cmd.header = m.header;
    cmd.vector.x = a.x();
    cmd.vector.y = a.y();
    cmd.vector.z = a.z();
    cmd_->publish(cmd);
  }

  Mission mission_;
  double battery_ = 100.0;
  double next_tick_ = 0.0;
  bool reported_ = false;
  rclcpp::Publisher<geometry_msgs::msg::Vector3Stamped>::SharedPtr cmd_;
  rclcpp::Publisher<std_msgs::msg::String>::SharedPtr behavior_;
  rclcpp::Publisher<std_msgs::msg::String>::SharedPtr outcome_;
  rclcpp::Subscription<std_msgs::msg::Float64>::SharedPtr battery_sub_;
  rclcpp::Subscription<nav_msgs::msg::Odometry>::SharedPtr odom_sub_;
};

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<MissionNode>());
  rclcpp::shutdown();
  return 0;
}
