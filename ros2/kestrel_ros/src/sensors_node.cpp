// kestrel_sensors: a whole scenario flight, with Kestrel at the controls, whose raw sensors go out as ROS topics: IMU,
// camera pictures and lidar turns, for another navigation program (OpenVINS, FAST-LIO, KISS-ICP) to find its way by.
// Kestrel's estimate and the truth go out beside them for comparison. Time is simulation time, carried in message
// stamps; `speedup` sets how fast it runs against the wall clock.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <exception>
#include <memory>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include <geometry_msgs/msg/transform_stamped.hpp>
#include <rclcpp/rclcpp.hpp>
#include <sensor_msgs/msg/camera_info.hpp>
#include <sensor_msgs/msg/image.hpp>
#include <sensor_msgs/msg/point_cloud2.hpp>
#include <sensor_msgs/point_cloud2_iterator.hpp>
#include <std_msgs/msg/string.hpp>
#include <tf2_ros/static_transform_broadcaster.h>

#include "kestrel/camera_flight.hpp"
#include "kestrel/config.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "topics.hpp"

using namespace kestrel;
using namespace kestrel_ros;

namespace {

Scenario scenarioFor(rclcpp::Node& node) {
  Config config = Config::load(node.declare_parameter<std::string>("scenario"));
  for (const auto& change : node.declare_parameter("set", std::vector<std::string>{})) {
    if (!change.empty()) config.set(change);
  }
  return Scenario::fromConfig(config);
}

geometry_msgs::msg::TransformStamped mounted(const char* frame, const Mat3& axes) {
  geometry_msgs::msg::TransformStamped out;
  out.header.frame_id = kBodyFrame;
  out.child_frame_id = frame;
  const Quat q(axes);
  out.transform.rotation.w = q.w();
  out.transform.rotation.x = q.x();
  out.transform.rotation.y = q.y();
  out.transform.rotation.z = q.z();
  return out;
}

}  // namespace

class SensorsNode : public rclcpp::Node {
 public:
  SensorsNode()
      : Node("kestrel_sensors"),
        agent_(scenarioFor(*this), static_cast<std::uint64_t>(declare_parameter("seed", 1))),
        frames_(this) {
    const double speedup = declare_parameter("speedup", 1.0);
    if (!(speedup > 0.0)) throw std::invalid_argument("speedup must be above 0");
    const Scenario& s = agent_.scenario();
    truth_every_ = std::max(1L, std::lround(s.sensors.imu_rate / 20.0));
    imu_ = create_publisher<sensor_msgs::msg::Imu>(kImu, 1000);
    truth_ = create_publisher<nav_msgs::msg::Odometry>(kTruth, 100);
    odometry_ = create_publisher<nav_msgs::msg::Odometry>(kOdometry, 100);
    outcome_ = create_publisher<std_msgs::msg::String>(kOutcome, rclcpp::QoS(1).transient_local());
    std::vector<geometry_msgs::msg::TransformStamped> mounts;
    SensorTap tap;
    tap.imu = [this](double t, const ImuSample& m) { imu(t, m); };
    if (s.camera_flight) {
      image_ = create_publisher<sensor_msgs::msg::Image>(kImage, 10);
      camera_info_ = create_publisher<sensor_msgs::msg::CameraInfo>(kCameraInfo, 10);
      mounts.push_back(mounted(kCameraFrame, cameraMount()));
      tap.frame = [this](double t, const GreyImage& picture) { image(t, picture); };
    }
    if (s.onboard_map || s.lidar_odometry) {
      points_ = create_publisher<sensor_msgs::msg::PointCloud2>(kPoints, 10);
      mounts.push_back(mounted(kLidarFrame, Mat3::Identity()));
      tap.turn = [this](double t, const std::vector<LidarReturn>& returns) { points(t, returns); };
    }
    if (!mounts.empty()) frames_.sendTransform(mounts);
    agent_.setSensorTap(std::move(tap));
    // Each tick advances 10 ms of simulation.
    steps_ = std::max(1L, std::lround(0.01 * s.sensors.imu_rate));
    timer_ = create_wall_timer(std::chrono::duration<double>(static_cast<double>(steps_) / s.sensors.imu_rate / speedup), [this] { tick(); });
  }

 private:
  void tick() {
    for (long i = 0; i < steps_; ++i) {
      if (agent_.step()) continue;
      timer_->cancel();
      std_msgs::msg::String m;
      m.data = agent_.outcome();
      outcome_->publish(m);
      RCLCPP_INFO(get_logger(), "flight over after %.1f s: %s", agent_.time(), m.data.c_str());
      return;
    }
  }

  void imu(double t, const ImuSample& sample) {
    imu_->publish(imuMessage(t, sample));
    if (++samples_ % truth_every_ != 0) return;
    // The truth has reached the end of the sample's interval, and the estimate follows within this step.
    const double end = t + 0.5 / agent_.scenario().sensors.imu_rate;
    const TruthState& x = agent_.truth();
    truth_->publish(odometry(end, x.p, x.q, x.v));
    const NavState& e = agent_.navigation().state();
    odometry_->publish(odometry(agent_.time(), e.p, e.q, e.v, &agent_.navigation().cov()));
  }

  void image(double t, const GreyImage& picture) {
    sensor_msgs::msg::Image m;
    m.header.stamp = stamp(t);
    m.header.frame_id = kCameraFrame;
    m.width = static_cast<std::uint32_t>(picture.width);
    m.height = static_cast<std::uint32_t>(picture.height);
    m.encoding = "mono8";
    m.step = m.width;
    m.data = picture.pixels;
    // What the drone has been told of its lens, which is not quite the true one.
    const Lens lens = FrameSpec{}.lens;
    sensor_msgs::msg::CameraInfo info;
    info.header = m.header;
    info.width = m.width;
    info.height = m.height;
    info.distortion_model = "plumb_bob";
    info.d = {lens.k1, 0.0, 0.0, 0.0, 0.0};
    info.k = {lens.focal, 0.0, lens.cx, 0.0, lens.focal, lens.cy, 0.0, 0.0, 1.0};
    info.r = {1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0};
    info.p = {lens.focal, 0.0, lens.cx, 0.0, 0.0, lens.focal, lens.cy, 0.0, 0.0, 0.0, 1.0, 0.0};
    camera_info_->publish(info);
    image_->publish(std::move(m));
  }

  void points(double t, const std::vector<LidarReturn>& returns) {
    const double first = returns.empty() ? 0.0 : returns.front().t;  // FAST-LIO and others take the stamp for the start of a turn
    // The first turn of a flight is made in an instant, when the next one starts: that would be two with one stamp.
    if (agent_.scenario().lidar_motion_comp && !returns.empty() && returns.back().t == first) return;
    using sensor_msgs::msg::PointField;
    PointCloud2 m;
    m.header.stamp = stamp(t + first);
    m.header.frame_id = kLidarFrame;
    m.is_dense = true;
    sensor_msgs::PointCloud2Modifier shape(m);
    shape.setPointCloud2Fields(5, "x", 1, PointField::FLOAT32, "y", 1, PointField::FLOAT32, "z", 1, PointField::FLOAT32,
                               "time", 1, PointField::FLOAT32, "ring", 1, PointField::UINT16);
    shape.resize(returns.size());
    sensor_msgs::PointCloud2Iterator<float> x(m, "x"), y(m, "y"), z(m, "z"), time(m, "time");
    sensor_msgs::PointCloud2Iterator<std::uint16_t> ring(m, "ring");
    for (const LidarReturn& r : returns) {
      *x = static_cast<float>(r.p.x());
      *y = static_cast<float>(r.p.y());
      *z = static_cast<float>(r.p.z());
      *time = static_cast<float>(r.t - first);
      *ring = static_cast<std::uint16_t>(r.ring);
      ++x, ++y, ++z, ++time, ++ring;
    }
    points_->publish(std::move(m));
  }

  using PointCloud2 = sensor_msgs::msg::PointCloud2;
  AgentSim agent_;
  tf2_ros::StaticTransformBroadcaster frames_;
  long steps_ = 2, truth_every_ = 10, samples_ = 0;
  rclcpp::Publisher<sensor_msgs::msg::Imu>::SharedPtr imu_;
  rclcpp::Publisher<sensor_msgs::msg::Image>::SharedPtr image_;
  rclcpp::Publisher<sensor_msgs::msg::CameraInfo>::SharedPtr camera_info_;
  rclcpp::Publisher<PointCloud2>::SharedPtr points_;
  rclcpp::Publisher<nav_msgs::msg::Odometry>::SharedPtr truth_, odometry_;
  rclcpp::Publisher<std_msgs::msg::String>::SharedPtr outcome_;
  rclcpp::TimerBase::SharedPtr timer_;
};

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  try {
    rclcpp::spin(std::make_shared<SensorsNode>());
  } catch (const std::exception& e) {
    RCLCPP_FATAL(rclcpp::get_logger("kestrel_sensors"), "%s", e.what());
    rclcpp::shutdown();
    return 1;
  }
  rclcpp::shutdown();
  return 0;
}
