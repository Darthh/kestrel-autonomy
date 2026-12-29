#include <gtest/gtest.h>

#include <cmath>
#include <vector>

#include "kestrel/buildings.hpp"
#include "kestrel/gnss.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/rio.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensor_models.hpp"
#include "kestrel/slam.hpp"
#include "kestrel/trajectory.hpp"

using namespace kestrel;

TEST(NextGen, FejFreezesLinearizationAnchorAndMatchesDefaultWhenOff) {
  FilterParams fp;
  NavState x0;
  x0.p = Vec3(0, 0, -20);
  MatN P0 = defaultStartCov();
  Eskf plain(fp, x0, P0);
  fp.fej = true;
  Eskf fej(fp, x0, P0);
  fej.setFejAnchor(x0);
  for (int i = 0; i < 20; ++i) {
    plain.predict(-gravityNed(), Vec3::Zero(), 0.005);
    fej.predict(-gravityNed(), Vec3::Zero(), 0.005);
  }
  EXPECT_TRUE(plain.state().p.isApprox(fej.state().p, 1e-12));
  EXPECT_TRUE(plain.cov().isApprox(fej.cov(), 1e-12));
  // After a measurement jump on nominal state, FEJ keeps its linearization trajectory separate.
  const Measurement fix = gpsMeasurement(Vec3(3.0, -2.0, -20.0), 0.5, 0.5);
  ASSERT_TRUE(plain.update(fix));
  ASSERT_TRUE(fej.update(fix));
  plain.predict(-gravityNed() + Vec3(2.0, 0.0, 0.0), Vec3(0.0, 0.0, 0.4), 0.05);
  fej.predict(-gravityNed() + Vec3(2.0, 0.0, 0.0), Vec3(0.0, 0.0, 0.4), 0.05);
  EXPECT_TRUE(fej.cov().allFinite());

  // FEJ testNis() must match the gate inside correct(), and iterated updates must keep H frozen.
  const Measurement meas = gpsMeasurement(Vec3(3.2, -1.7, -19.8), 0.5, 0.5);
  const double nis_before = fej.testNis(meas);
  FilterParams ifp = fp;
  ifp.iterations = 3;
  Eskf ifej(ifp, x0, P0);
  ifej.setFejAnchor(x0);
  for (int i = 0; i < 20; ++i) ifej.predict(-gravityNed(), Vec3::Zero(), 0.005);
  ASSERT_TRUE(ifej.update(fix));
  ifej.predict(-gravityNed() + Vec3(2.0, 0.0, 0.0), Vec3(0.0, 0.0, 0.4), 0.05);
  EXPECT_NEAR(ifej.testNis(meas), nis_before, 1e-12);
  ASSERT_TRUE(fej.update(meas));
  EXPECT_NEAR(fej.lastNis(), nis_before, 1e-12);
}

TEST(NextGen, RadarEgoVelocityRejectsMovingTargets) {
  const Vec3 true_v(4.0, -1.5, 0.5);
  Rng rng(3);
  std::vector<RadarPoint> pts;
  for (int i = 0; i < 24; ++i) {
    const double az = 2.0 * kPi * i / 24.0;
    const double el = (i % 3 - 1) * 0.25;
    const Vec3 d(std::cos(el) * std::cos(az), std::cos(el) * std::sin(az), -std::sin(el));
    const double vr = -d.dot(true_v) + rng.normal(0.02);
    pts.push_back({d, vr, 15.0, 20.0});
  }
  // Inject 4 moving-target outliers and 2 low-SNR clutter points.
  for (int i = 0; i < 4; ++i) pts[static_cast<std::size_t>(i)].radial_vel_mps += 8.0;
  pts.push_back({Vec3::UnitX(), 20.0, 10.0, 2.0});
  pts.push_back({Vec3::UnitY(), -15.0, 10.0, 1.0});
  const RadarEgoVel est = estimateRadarEgoVelocity(pts, 5);
  ASSERT_TRUE(est.ok);
  EXPECT_GE(est.inliers, 19);
  EXPECT_LT((est.v_body - true_v).norm(), 0.08);
  EXPECT_TRUE(est.cov.allFinite());
}

TEST(NextGen, GnssMultiConstellationIonoFreeAraimAndSpecularReflection) {
  const auto multi = multiConstellation(5, 6);
  EXPECT_EQ(multi.size(), 24u);
  EXPECT_EQ(multi[0].prn, 1);
  EXPECT_EQ(multi[6].prn, 101);
  EXPECT_EQ(multi[12].prn, 201);
  EXPECT_EQ(multi[18].prn, 301);

  // Dual-frequency iono-free combination removes a 1/f^2 ionospheric delay exactly.
  const double true_r = 1234.5, f1 = 1575.42e6, f2 = 1227.60e6, k = 1e19;
  EXPECT_NEAR(ionoFreeRange(true_r + k / (f1 * f1), true_r + k / (f2 * f2), f1, f2), true_r, 1e-6);

  const auto sky = constellation(5, 8);
  const double hpl = araimHpl(sky, 1.0);
  EXPECT_TRUE(std::isfinite(hpl) && hpl > 0.0);
  EXPECT_TRUE(std::isinf(araimHpl(constellation(5, 4), 1.0)));

  // Receiver 10 m west of a tall wall at e = 10; satellite 45 deg west reflects off the west face.
  const Building wall{{{-50, 10}, {50, 10}, {50, 30}, {-50, 30}}, 0.0, 80.0};
  const Buildings city({wall});
  const Vec3 rx(0.0, 0.0, -5.0);
  const Vec3 los = Vec3(0.0, -1.0, -1.0).normalized();
  const double excess = specularReflectionDelay(city, rx, los, 200.0);
  ASSERT_TRUE(std::isfinite(excess));
  // Analytic bounce delay = 2 * d * cos(el) = 2 * 10 * (1/sqrt(2)) = 10*sqrt(2) m.
  EXPECT_NEAR(excess, 10.0 * std::sqrt(2.0), 1e-6);

  // Blocker at y in [4,6], top=12 stops rx -> wall (crosses y=4 at 9 m); sky_guard blocks blocker's
  // own bounce (14 m at y=-1) while letting wall's bounce pass overhead (26 m at y=-1), so only NaN is valid.
  const Building blocker{{{-5, 4}, {5, 4}, {5, 6}, {-5, 6}}, 0.0, 12.0};
  const Building sky_guard{{{-5, -2}, {5, -2}, {5, -1}, {-5, -1}}, 0.0, 20.0};
  const Buildings blocked_city({wall, blocker, sky_guard});
  EXPECT_TRUE(std::isnan(specularReflectionDelay(blocked_city, rx, los, 200.0)));
}

TEST(NextGen, Sparse3dPoseGraphIcpTimeOffsetAndInverseDepth) {
  std::vector<Pose3> poses = {
      {Vec3::Zero(), Quat::Identity()},
      {Vec3(10.3, -0.2, 0.1), expQuat(Vec3(0, 0, 0.05))},
      {Vec3(10.6, 10.4, 0.2), expQuat(Vec3(0, 0, 0.5 * kPi + 0.04))},
  };
  const std::vector<PoseEdge3> edges = {
      {0, 1, {Vec3(10, 0, 0), Quat::Identity()}, 1.0, 10.0},
      {1, 2, {Vec3(0, 10, 0), expQuat(Vec3(0, 0, 0.5 * kPi))}, 1.0, 10.0},
      {2, 0, {Vec3(-10, 10, 0), expQuat(Vec3(0, 0, -0.5 * kPi))}, 2.0, 20.0},
  };
  const double rms = optimizePoseGraph3D(poses, edges);
  EXPECT_LT(rms, 1e-4);
  EXPECT_NEAR(poses[1].p.x(), 10.0, 1e-3);
  EXPECT_NEAR(poses[2].p.y(), 10.0, 1e-3);

  std::vector<Vec2> target, source;
  const double yaw = 0.08;
  const Eigen::Matrix2d R = (Eigen::Matrix2d() << std::cos(yaw), -std::sin(yaw), std::sin(yaw), std::cos(yaw)).finished();
  const Vec2 t(0.4, -0.3);
  for (int i = 0; i < 10; ++i) {
    const Vec2 q(static_cast<double>(i), std::sin(i * 0.7) * 3.0);
    target.push_back(q);
    source.push_back(R.transpose() * (q - t));
  }
  const IcpResult2D icp = icpAlign2D(source, target);
  ASSERT_TRUE(icp.ok);
  EXPECT_NEAR(icp.transform.x, t.x(), 1e-2);
  EXPECT_NEAR(icp.transform.y, t.y(), 1e-2);
  EXPECT_NEAR(icp.transform.yaw, yaw, 1e-2);

  std::vector<double> t_cam, cam_w, t_imu, imu_w;
  const double true_td = 0.036;
  for (int i = 0; i < 200; ++i) {
    const double tc = i * 0.01;
    t_cam.push_back(tc);
    cam_w.push_back(std::sin(4.0 * tc) + 0.5 * std::cos(9.0 * tc));
  }
  for (int i = 0; i < 400; ++i) {
    const double ti = i * 0.005;
    t_imu.push_back(ti);
    imu_w.push_back(std::sin(4.0 * (ti - true_td)) + 0.5 * std::cos(9.0 * (ti - true_td)));
  }
  EXPECT_NEAR(estimateTimeOffset(t_cam, cam_w, t_imu, imu_w, 0.08, 0.002), true_td, 0.004);

  const Vec3 pt = inverseDepthToPoint({Vec3(1, 2, 3), Quat::Identity()}, 0.5, -0.25, 0.1);
  EXPECT_TRUE(pt.isApprox(Vec3(6.0, -0.5, 13.0), 1e-12));

  // Extreme corner barrel distortion must return finite coordinates without oscillating/diverging.
  CameraCalib fisheye;
  fisheye.k1 = -0.8;
  fisheye.k2 = 0.0;
  EXPECT_TRUE(fisheye.undistort(Vec2(320.0, 240.0)).allFinite());
}

TEST(NextGen, RosetteLidarWeatherDropoutAndCubicBSpline) {
  const Vec3 b0 = rosetteBeam(0, 100);
  const Vec3 b1 = rosetteBeam(8, 100);
  EXPECT_NEAR(b0.norm(), 1.0, 1e-12);
  EXPECT_GT((b0 - b1).norm(), 0.1);
  EXPECT_GT(lidarDropoutProb(80.0, 100.0, 20.0), lidarDropoutProb(10.0, 10000.0, 0.0));

  const CubicBSpline3 sp({Vec3(0, 0, 0), Vec3(1, 0, 0), Vec3(2, 1, 0), Vec3(3, 1, 1), Vec3(4, 0, 1)}, 1.0);
  const double t = 0.8, h = 1e-4;
  const auto s = sp.at(t);
  const Vec3 v_fd = (sp.at(t + h).p - sp.at(t - h).p) / (2.0 * h);
  const Vec3 a_fd = (sp.at(t + h).v - sp.at(t - h).v) / (2.0 * h);
  const Vec3 j_fd = (sp.at(t + h).a - sp.at(t - h).a) / (2.0 * h);
  EXPECT_TRUE(s.v.isApprox(v_fd, 1e-6));
  EXPECT_TRUE(s.a.isApprox(a_fd, 1e-5));
  EXPECT_TRUE(s.j.isApprox(j_fd, 1e-4));
}
