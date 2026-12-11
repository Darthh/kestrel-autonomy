// kestrel_px4_bridge: run Kestrel's navigation filter on a PX4 vehicle's sensors and hand the
// estimate back to PX4 as external-vision odometry, so PX4's EKF2 can fuse it (for example
// while GPS is jammed and Kestrel is navigating on visual odometry).
//
// Subscribes (uXRCE-DDS, best effort): /fmu/out/sensor_combined, /fmu/out/vehicle_gps_position,
//                                      /fmu/out/vehicle_attitude (initial alignment only)
// Publishes:                           /fmu/in/vehicle_visual_odometry
// Built only when px4_msgs is in the workspace; fields follow px4_msgs for PX4 v1.15+.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <memory>

#include <px4_msgs/msg/sensor_combined.hpp>
#include <px4_msgs/msg/vehicle_attitude.hpp>
#include <px4_msgs/msg/sensor_gps.hpp>
#include <px4_msgs/msg/vehicle_odometry.hpp>
#include <rclcpp/rclcpp.hpp>

#include "kestrel/nav_filter.hpp"

using namespace kestrel;

namespace {
constexpr double kEarthRadius = 6378137.0;  // m, WGS-84 equatorial; fine for a local flat-earth frame
MatN startCov() {
  VecN sd;
  // Aligned from PX4's attitude, so attitude starts tight; position is pinned by the first fix.
  sd << 1.0, 1.0, 1.0, 0.1, 0.1, 0.1, 0.02, 0.02, 0.05, 0.1, 0.1, 0.1, 0.005, 0.005, 0.005, 1e-3, 1e-3, 1e-3, 1e-3, 1e-3, 1e-3;
  MatN P = MatN::Zero();
  P.diagonal() = sd.cwiseAbs2();
  return P;
}
}  // namespace

class Px4Bridge : public rclcpp::Node {
 public:
  Px4Bridge() : Node("kestrel_px4_bridge") {
    // An unknown IMU: inflate the noise model, as the EuRoC replay showed real sensors need.
    params_.gyro_noise *= 5.0;
    params_.accel_noise *= 5.0;
    params_.gyro_bias_rw *= 5.0;
    params_.accel_bias_rw *= 5.0;
    const auto qos = rclcpp::SensorDataQoS();
    odom_ = create_publisher<px4_msgs::msg::VehicleOdometry>("/fmu/in/vehicle_visual_odometry", qos);
    imu_ = create_subscription<px4_msgs::msg::SensorCombined>("/fmu/out/sensor_combined", qos,
                                                               [this](const px4_msgs::msg::SensorCombined& m) { onImu(m); });
    gps_ = create_subscription<px4_msgs::msg::SensorGps>("/fmu/out/vehicle_gps_position", qos,
                                                          [this](const px4_msgs::msg::SensorGps& m) { onGps(m); });
    // Initial alignment: start from PX4's attitude (heading is unobservable from GPS alone in a
    // hover), then run independently on the IMU and GPS.
    attitude_ = create_subscription<px4_msgs::msg::VehicleAttitude>("/fmu/out/vehicle_attitude", qos,
                                                                    [this](const px4_msgs::msg::VehicleAttitude& m) {
                                                                      if (!aligned_) aligned_q_ = Quat(m.q[0], m.q[1], m.q[2], m.q[3]).normalized();
                                                                      aligned_ = true;
                                                                    });
  }

 private:
  void onImu(const px4_msgs::msg::SensorCombined& m) {
    // Integrate over the time since the previous sample we received, not the sample's own
    // period: a best-effort DDS link drops messages, and skipping their time would make the
    // filter's clock run slow. Gaps longer than 50 ms are not bridged.
    const double dt = last_imu_us_ > 0 ? (static_cast<double>(m.timestamp) - static_cast<double>(last_imu_us_)) * 1e-6 : 0.0;
    last_imu_us_ = m.timestamp;
    if (dt <= 0.0 || dt > 0.05) return;
    if (!filter_) {
      if (!aligned_ || !origin_set_) return;  // wait for the alignment and the first fix
      NavState x0;
      x0.q = aligned_q_;
      filter_ = std::make_unique<Eskf>(params_, x0, startCov());
      RCLCPP_INFO(get_logger(), "aligned; estimating from IMU and GPS");
    }
    filter_->predict(Vec3(m.accelerometer_m_s2[0], m.accelerometer_m_s2[1], m.accelerometer_m_s2[2]),
                    Vec3(m.gyro_rad[0], m.gyro_rad[1], m.gyro_rad[2]), dt);
    last_timestamp_ = m.timestamp;
    if (++samples_ % 4 == 0) publish();
  }

  void onGps(const px4_msgs::msg::SensorGps& m) {
    if (m.fix_type < 3) return;
    if (!origin_set_) {  // the first good fix defines the local NED origin
      lat0_ = m.latitude_deg;
      lon0_ = m.longitude_deg;
      alt0_ = m.altitude_msl_m;
      origin_set_ = true;
    }
    const double d2r = kPi / 180.0;
    const Vec3 ned((m.latitude_deg - lat0_) * d2r * kEarthRadius,
                   (m.longitude_deg - lon0_) * d2r * kEarthRadius * std::cos(lat0_ * d2r), -(m.altitude_msl_m - alt0_));
    if (filter_) filter_->update(gpsMeasurement(ned, std::max(0.5, static_cast<double>(m.eph)), std::max(1.0, static_cast<double>(m.epv))));
  }

  void publish() {
    const NavState& x = filter_->state();
    const MatN& P = filter_->cov();
    px4_msgs::msg::VehicleOdometry o;
    o.timestamp = last_timestamp_;
    o.timestamp_sample = last_timestamp_;
    o.pose_frame = px4_msgs::msg::VehicleOdometry::POSE_FRAME_NED;
    o.velocity_frame = px4_msgs::msg::VehicleOdometry::VELOCITY_FRAME_NED;
    for (int i = 0; i < 3; ++i) {
      o.position[static_cast<std::size_t>(i)] = static_cast<float>(x.p(i));
      o.velocity[static_cast<std::size_t>(i)] = static_cast<float>(x.v(i));
      o.angular_velocity[static_cast<std::size_t>(i)] = NAN;
      o.position_variance[static_cast<std::size_t>(i)] = static_cast<float>(P(i, i));
      o.velocity_variance[static_cast<std::size_t>(i)] = static_cast<float>(P(3 + i, 3 + i));
      o.orientation_variance[static_cast<std::size_t>(i)] = static_cast<float>(P(6 + i, 6 + i));
    }
    o.q = {static_cast<float>(x.q.w()), static_cast<float>(x.q.x()), static_cast<float>(x.q.y()), static_cast<float>(x.q.z())};
    o.quality = 100;
    odom_->publish(o);
  }

  FilterParams params_;
  std::unique_ptr<Eskf> filter_;
  bool aligned_ = false;
  Quat aligned_q_ = Quat::Identity();
  rclcpp::Subscription<px4_msgs::msg::VehicleAttitude>::SharedPtr attitude_;
  bool origin_set_ = false;
  double lat0_ = 0.0, lon0_ = 0.0, alt0_ = 0.0;
  std::uint64_t last_timestamp_ = 0;
  std::uint64_t last_imu_us_ = 0;
  long samples_ = 0;
  rclcpp::Publisher<px4_msgs::msg::VehicleOdometry>::SharedPtr odom_;
  rclcpp::Subscription<px4_msgs::msg::SensorCombined>::SharedPtr imu_;
  rclcpp::Subscription<px4_msgs::msg::SensorGps>::SharedPtr gps_;
};

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<Px4Bridge>());
  rclcpp::shutdown();
  return 0;
}
