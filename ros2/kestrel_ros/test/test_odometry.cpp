#include "../src/imu.hpp"
#include "../src/topics.hpp"

using namespace kestrel;
using namespace kestrel_ros;

int main() {
  std::optional<std::uint64_t> last;
  if (imuInterval<std::uint64_t>(10000, last) || imuInterval<std::uint64_t>(5000, last) ||
      imuInterval<std::uint64_t>(10000, last) || imuInterval<std::uint64_t>(15000, last) != 5000) return 1;
  std::optional<double> sec;
  if (imuInterval(0.0, sec) || imuInterval(0.25, sec) != 0.25 || imuInterval(0.1, sec) ||
      imuInterval(0.5, sec) != 0.25) return 2;

  // Facing east, eastward motion is forward and northward motion is left.
  const Quat q(Eigen::AngleAxisd(kPi / 2, Vec3::UnitZ()));
  const Vec3 v(2, 5, -1);
  MatN P = MatN::Identity();
  P(4, 4) = 9;
  P(6, 6) = 4;
  P(0, 6) = P(6, 0) = 0.5;
  const auto msg = odometry(1.0, Vec3::Zero(), q, v, &P);
  const auto& b = msg.twist.twist.linear;
  const Vec3 body(b.x, b.y, b.z);
  if (msg.child_frame_id != kBodyFrame || msg.header.frame_id != kNedFrame) return 3;
  if (!body.isApprox(Vec3(5, -2, -1)) || !(q * body).isApprox(v)) return 4;
  if (std::abs(msg.twist.covariance[0] - 9) > 1e-10 || std::abs(msg.twist.covariance[7] - 1) > 1e-10) return 5;
  if (std::abs(msg.pose.covariance[28] - 4) > 1e-10 || std::abs(msg.pose.covariance[4] - 0.5) > 1e-10 ||
      std::abs(msg.pose.covariance[24] - 0.5) > 1e-10) return 6;
  if (visionQuality(1.0, 0.05, 20, 20) <= 70) return 7;
  if (visionQuality(1.0, 1.0, 20, 20) != 0) return 8;      // stale sample -> quality 0
  if (visionQuality(1.0, 0.05, 0, 20) != 0) return 9;      // tracking lost -> quality 0
  if (visionQuality(NAN, 0.05, 20, 20) != 0) return 10;    // nonfinite covariance -> quality 0
  FrameJumpTracker jt;
  if (jt.update(0, 0, 0) || jt.update(1, 0, 0) || !jt.update(12, 0, 0) || jt.reset_counter != 1) return 11;
}
