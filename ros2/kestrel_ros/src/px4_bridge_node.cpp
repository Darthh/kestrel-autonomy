// kestrel_px4_bridge: run Kestrel's navigation filter on a PX4 vehicle's sensors and hand the
// estimate back to PX4 as external-vision odometry, so PX4's EKF2 can fuse it (for example
// while GPS is jammed and Kestrel is navigating on visual odometry).
//
// Subscribes (uXRCE-DDS, best effort): /fmu/out/sensor_combined, /fmu/out/vehicle_gps_position,
//                                      /fmu/out/vehicle_attitude (initial alignment only),
//                                      /fmu/out/vehicle_air_data (barometer),
//                                      /fmu/out/vehicle_{local_position,attitude}_groundtruth
//                                      (simulator only: stand-in camera and compass)
// Publishes:                           /fmu/in/vehicle_visual_odometry
// Built only when px4_msgs is in the workspace; fields follow px4_msgs for PX4 v1.15+.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <deque>
#include <limits>
#include <memory>

#include <px4_msgs/msg/sensor_combined.hpp>
#include <px4_msgs/msg/vehicle_attitude.hpp>
#include <px4_msgs/msg/sensor_gps.hpp>
#include <px4_msgs/msg/vehicle_air_data.hpp>
#include <px4_msgs/msg/vehicle_local_position.hpp>
#include <px4_msgs/msg/vehicle_odometry.hpp>
#include <rclcpp/rclcpp.hpp>

#include "imu.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensors.hpp"

using namespace kestrel;

namespace {
constexpr double kEarthRadius = 6378137.0;  // m, WGS-84 equatorial; fine for a local flat-earth frame
constexpr int kVoWindow = 20;                // camera updates its quality looks back over
MatN startCov() {
  VecN sd;
  // Aligned from PX4's attitude, so attitude starts tight; position is pinned by the first fix.
  // VO bias and scale start at the camera model's 1-sigma (SensorSpec).
  sd << 1.0, 1.0, 1.0, 0.1, 0.1, 0.1, 0.02, 0.02, 0.05, 0.1, 0.1, 0.1, 0.005, 0.005, 0.005, 0.15, 0.15, 0.15, 0.02, 1e-3, 1e-3;
  MatN P = MatN::Zero();
  P.diagonal() = sd.cwiseAbs2();
  return P;
}
}  // namespace

class Px4Bridge : public rclcpp::Node {
 public:
  Px4Bridge() : Node("kestrel_px4_bridge") {
    vision_mode_ = declare_parameter<std::string>("vision_mode", "sih");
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
    // Without GPS, the barometer is the only height reference: VO alone lets height drift with its bias.
    baro_ = create_subscription<px4_msgs::msg::VehicleAirData>("/fmu/out/vehicle_air_data", qos,
                                                               [this](const px4_msgs::msg::VehicleAirData& m) {
                                                                 if (!filter_) return;
                                                                 // Reference the first reading to the filter's height then.
                                                                 if (!baro_set_) baro0_ = m.baro_alt_meter + filter_->state().p.z();
                                                                 baro_set_ = true;
                                                                 filter_->update(baroMeasurement(m.baro_alt_meter - baro0_, spec_.baro_sigma));
                                                               });
    // Initial alignment: start from PX4's attitude (heading is unobservable from GPS alone in a
    // hover), then run independently on the IMU and GPS.
    attitude_ = create_subscription<px4_msgs::msg::VehicleAttitude>("/fmu/out/vehicle_attitude", qos,
                                                                    [this](const px4_msgs::msg::VehicleAttitude& m) {
                                                                      if (!aligned_) aligned_q_ = Quat(m.q[0], m.q[1], m.q[2], m.q[3]).normalized();
                                                                      aligned_ = true;
                                                                    });
    if (vision_mode_ == "external") {
      // Real stereo/VIO path: measured timestamp, covariance, and velocity without simulator truth.
      ext_vo_sub_ = create_subscription<px4_msgs::msg::VehicleOdometry>(
          "/kestrel/external_vo", qos, [this](const px4_msgs::msg::VehicleOdometry& m) { onExternalVo(m); });
    } else {
      // SIH baseline: stand in for camera and compass from simulator truth with SensorSpec errors.
      vo_bias_ = rng_.normal3(spec_.vo_bias_sigma);
      vo_scale_ = 1.0 + rng_.normal(spec_.vo_scale_sigma);
      RCLCPP_INFO(get_logger(), "stand-in camera: scale %.3f, bias %.2f %.2f %.2f m/s (seeded, the same every run)", vo_scale_,
                  vo_bias_.x(), vo_bias_.y(), vo_bias_.z());
      truth_q_sub_ = create_subscription<px4_msgs::msg::VehicleAttitude>("/fmu/out/vehicle_attitude_groundtruth", qos,
                                                                         [this](const px4_msgs::msg::VehicleAttitude& m) {
                                                                           truth_q_ = Quat(m.q[0], m.q[1], m.q[2], m.q[3]).normalized();
                                                                           truth_q_set_ = true;
                                                                         });
      truth_sub_ = create_subscription<px4_msgs::msg::VehicleLocalPosition>(
          "/fmu/out/vehicle_local_position_groundtruth", qos, [this](const px4_msgs::msg::VehicleLocalPosition& m) { onTruth(m); });
    }
  }

 private:
  void onImu(const px4_msgs::msg::SensorCombined& m) {
    // Integrate over the time since the previous sample we received, not the sample's own
    // period: a best-effort DDS link drops messages, and skipping their time would make the
    // filter's clock run slow. Gaps longer than 50 ms are not bridged.
    const auto elapsed = kestrel_ros::imuInterval(m.timestamp, last_imu_us_);
    if (!elapsed || elapsed > 50000) return;
    const double dt = static_cast<double>(elapsed) * 1e-6;
    const Vec3 accel(m.accelerometer_m_s2[0], m.accelerometer_m_s2[1], m.accelerometer_m_s2[2]);
    const Vec3 gyro(m.gyro_rad[0], m.gyro_rad[1], m.gyro_rad[2]);
    if (!filter_) {
      // Before starting, measure the IMU's per-sample noise and model at least that much: SIH's
      // simulated IMU is far noisier than the inflated default (up to 1.7 m/s^2 and 0.14 rad/s
      // per sample), and an overconfident filter gates out the VO it needs without GPS.
      // shortcut: assumes the bridge starts at rest on the ground; started in flight, the motion
      // inflates the estimate, which is conservative.
      ++calib_n_;
      calib_[0] += accel;
      calib_[1] += accel.cwiseAbs2();
      calib_[2] += gyro;
      calib_[3] += gyro.cwiseAbs2();
      if (!aligned_ || !origin_set_ || calib_n_ < 500) return;  // wait for the alignment, the first fix and the noise
      const double n = static_cast<double>(calib_n_);
      const auto worst_sd = [n](const Vec3& sum, const Vec3& sum_sq) { return std::sqrt((sum_sq / n - (sum / n).cwiseAbs2()).maxCoeff()); };
      params_.accel_noise = std::max(params_.accel_noise, worst_sd(calib_[0], calib_[1]));
      params_.gyro_noise = std::max(params_.gyro_noise, worst_sd(calib_[2], calib_[3]));
      NavState x0;
      x0.q = aligned_q_;
      filter_ = std::make_unique<Eskf>(params_, x0, startCov());
      RCLCPP_INFO(get_logger(), "aligned; IMU noise %.2f m/s^2 and %.3f rad/s per sample; estimating", params_.accel_noise,
                  params_.gyro_noise);
    }
    filter_->predict(accel, gyro, dt);
    last_timestamp_ = m.timestamp;
    imu_stamps_.push_back(m.timestamp);
    if (imu_stamps_.size() > static_cast<std::size_t>(params_.history)) imu_stamps_.pop_front();
    if (++samples_ % 4 == 0) publish();
  }

  void onTruth(const px4_msgs::msg::VehicleLocalPosition& m) {
    if (!filter_ || !truth_q_set_) return;
    const double t = static_cast<double>(m.timestamp_sample) * 1e-6;
    if (t - last_vo_s_ >= 1.0 / spec_.vo_rate) {
      const double phi = std::exp(-(t - last_vo_s_) / spec_.vo_bias_tau);
      vo_bias_ = phi * vo_bias_ + rng_.normal3(spec_.vo_bias_sigma * std::sqrt(1.0 - phi * phi));
      const Vec3 v_body = vo_scale_ * (truth_q_.toRotationMatrix().transpose() * Vec3(m.vx, m.vy, m.vz)) + vo_bias_ +
                          rng_.normal3(spec_.vo_sigma);
      vo_ok_ += filter_->update(voMeasurement(v_body, spec_.vo_sigma, 0));
      last_vo_ok_ = std::clamp(last_vo_ok_ + (filter_->lastNis() <= nav::gate(3) ? 1 : -1), 0, kVoWindow);
      last_vo_s_ = t;
      last_vo_stamp_us_ = m.timestamp_sample;
      if (++vo_n_ % 200 == 0) {  // every 10 s
        RCLCPP_INFO(get_logger(), "VO: %d of the last 200 updates accepted", vo_ok_);
        vo_ok_ = 0;
      }
    }
    if (t - last_mag_s_ >= 1.0 / spec_.mag_rate) {
      filter_->update(magMeasurement(wrapPi(m.heading + rng_.normal(spec_.mag_sigma)), spec_.mag_sigma));
      last_mag_s_ = t;
    }
  }

  void onExternalVo(const px4_msgs::msg::VehicleOdometry& m) {
    if (!filter_ || m.quality <= 0) return;
    if (m.reset_counter != last_ext_reset_) {
      last_ext_reset_ = m.reset_counter;
      jumps_.reset_counter++;
    }
    const Vec3 v(m.velocity[0], m.velocity[1], m.velocity[2]);
    if (!v.allFinite() || m.timestamp_sample <= last_vo_stamp_us_) return;  // a camera that hangs repeats itself
    const auto to_body = kestrel_ros::velocityToBody(m.velocity_frame, m.pose_frame, Quat(m.q[0], m.q[1], m.q[2], m.q[3]));
    const auto delay = kestrel_ros::stepsSince(imu_stamps_, m.timestamp_sample);
    if (!to_body || !delay) {
      RCLCPP_WARN_THROTTLE(get_logger(), *get_clock(), 5000, "external vision not used: %s",
                           to_body ? "its timestamp_sample is too old or not on the autopilot's clock" : "its velocity frame is unknown, or it has no attitude to turn it by");
      return;
    }
    Measurement vo = voMeasurement(*to_body * v, 1.0, *delay);
    const Vec3 variance(std::max(0.01, static_cast<double>(m.velocity_variance[0])),
                        std::max(0.01, static_cast<double>(m.velocity_variance[1])),
                        std::max(0.01, static_cast<double>(m.velocity_variance[2])));
    const Mat3 R = to_body->toRotationMatrix();
    vo.R = R * variance.asDiagonal() * R.transpose();
    const bool accepted = filter_->update(vo);
    last_vo_ok_ = std::clamp(last_vo_ok_ + (accepted ? 1 : -1), 0, kVoWindow);
    last_vo_stamp_us_ = m.timestamp_sample;
    last_ext_quality_ = m.quality;
  }

  void onGps(const px4_msgs::msg::SensorGps& m) {
    if ((m.fix_type >= 3) != gps_ok_) {
      gps_ok_ = m.fix_type >= 3;
      RCLCPP_INFO(get_logger(), gps_ok_ ? "GPS fix: fusing GPS" : "GPS lost: navigating without it");
    }
    if (!gps_ok_) return;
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
    const double age_s = last_vo_stamp_us_ == 0 ? std::numeric_limits<double>::infinity()  // nothing seen yet
                         : last_timestamp_ >= last_vo_stamp_us_ ? static_cast<double>(last_timestamp_ - last_vo_stamp_us_) * 1e-6
                                                                : 0.0;
    const bool finite = x.p.allFinite() && x.v.allFinite() && P.topLeftCorner<3, 3>().allFinite();
    jumps_.update(x.p.x(), x.p.y(), x.p.z());
    o.reset_counter = jumps_.reset_counter;
    const int q_internal = kestrel_ros::visionQuality(P.topLeftCorner<2, 2>().trace(), age_s, last_vo_ok_, kVoWindow, finite);
    o.quality = vision_mode_ == "external" ? static_cast<std::int8_t>(std::min(q_internal, last_ext_quality_))
                                           : static_cast<std::int8_t>(q_internal);
    odom_->publish(o);
  }

  std::string vision_mode_ = "sih";
  kestrel_ros::FrameJumpTracker jumps_;
  int last_vo_ok_ = kVoWindow, last_ext_quality_ = 100;
  std::uint8_t last_ext_reset_ = 0;
  std::uint64_t last_vo_stamp_us_ = 0;
  std::deque<std::uint64_t> imu_stamps_;  // of the filter's steps, as far back as its history
  rclcpp::Subscription<px4_msgs::msg::VehicleOdometry>::SharedPtr ext_vo_sub_;

  FilterParams params_;
  std::unique_ptr<Eskf> filter_;
  bool aligned_ = false;
  Quat aligned_q_ = Quat::Identity();
  rclcpp::Subscription<px4_msgs::msg::VehicleAttitude>::SharedPtr attitude_;
  SensorSpec spec_;
  Rng rng_{7};
  Vec3 vo_bias_ = Vec3::Zero();
  double vo_scale_ = 1.0;
  Quat truth_q_ = Quat::Identity();
  bool truth_q_set_ = false;
  double last_vo_s_ = 0.0, last_mag_s_ = 0.0;
  bool gps_ok_ = false;
  bool baro_set_ = false;
  double baro0_ = 0.0;
  rclcpp::Subscription<px4_msgs::msg::VehicleAirData>::SharedPtr baro_;
  int vo_n_ = 0, vo_ok_ = 0;
  long calib_n_ = 0;
  Vec3 calib_[4] = {Vec3::Zero(), Vec3::Zero(), Vec3::Zero(), Vec3::Zero()};  // accel and gyro sums and sums of squares
  rclcpp::Subscription<px4_msgs::msg::VehicleAttitude>::SharedPtr truth_q_sub_;
  rclcpp::Subscription<px4_msgs::msg::VehicleLocalPosition>::SharedPtr truth_sub_;
  bool origin_set_ = false;
  double lat0_ = 0.0, lon0_ = 0.0, alt0_ = 0.0;
  std::uint64_t last_timestamp_ = 0;
  std::optional<std::uint64_t> last_imu_us_;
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
