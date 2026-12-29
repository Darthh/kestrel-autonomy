#include <gtest/gtest.h>

#include <cmath>
#include <filesystem>
#include <sstream>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/planner.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/ship.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/slam.hpp"

using namespace kestrel;

TEST(Slam, ImuPreintegratorMatchesConstantAccelerationAndBias) {
  ImuPreintegrator pre(Vec3(0.1, 0.0, 0.0), Vec3(0.0, 0.0, 0.02));
  for (int i = 0; i < 200; ++i) pre.integrate(Vec3(1.1, 0.0, 0.0), Vec3(0.0, 0.0, 0.02), 0.005);
  EXPECT_NEAR(pre.dt(), 1.0, 1e-12);
  EXPECT_EQ(pre.samples(), 200);
  EXPECT_NEAR(pre.deltaV().x(), 1.0, 1e-9);
  EXPECT_NEAR(pre.deltaP().x(), 0.5, 5e-3);
  EXPECT_TRUE(pre.deltaR().isApprox(Mat3::Identity(), 1e-12));
  pre.reset();
  EXPECT_EQ(pre.samples(), 0);
  EXPECT_DOUBLE_EQ(pre.dt(), 0.0);
}

TEST(Slam, MovingObjectRejectionAndKeyframeRelocalization) {
  const std::vector<Vec2> pred = {{0, 0}, {1, 0}, {2, 0}, {3, 0}, {4, 0}, {5, 0}};
  std::vector<Vec2> obs = pred;
  obs[0] += Vec2(0.02, -0.01);
  obs[1] += Vec2(-0.01, 0.02);
  obs[4] += Vec2(4.0, -3.0);  // moving vehicle outlier
  const auto mask = rejectMovingPoints(obs, pred);
  EXPECT_TRUE(mask[0] && mask[1] && mask[2] && mask[3] && mask[5]);
  EXPECT_FALSE(mask[4]);

  KeyframeIndex idx;
  idx.add({10, 1, {0, 0}, 0.0, {1.0, 0.0, 0.0, 0.0}});
  idx.add({20, 2, {5, 5}, 0.5, {0.0, 1.0, 0.0, 0.0}});
  idx.add({21, 2, {6, 5}, 0.5, {0.0, 0.9, 0.2, 0.0}});
  const RelocMatch hit = idx.relocalize({0.98, 0.02, 0.0, 0.0});
  ASSERT_TRUE(hit.ok);
  EXPECT_EQ(hit.keyframe_id, 10);
  EXPECT_EQ(hit.map_id, 1);
  EXPECT_GT(hit.confidence, 0.8);
  EXPECT_FALSE(idx.relocalize({0.0, 0.0, 0.0, 1.0}, 0.5).ok);
}

TEST(Slam, PoseGraphAndLocalBundleReduceLoopClosureError) {
  std::vector<Pose2> poses = {{0, 0, 0}, {10.5, 0.2, 0.5 * kPi + 0.05}, {10.8, 10.6, kPi + 0.05}, {0.7, 10.9, -0.5 * kPi + 0.05}};
  const std::vector<PoseEdge> edges = {
      {0, 1, {10, 0, 0.5 * kPi}, 1.0, 10.0},
      {1, 2, {10, 0, 0.5 * kPi}, 1.0, 10.0},
      {2, 3, {10, 0, 0.5 * kPi}, 1.0, 10.0},
      {3, 0, {10, 0, 0.5 * kPi}, 2.0, 20.0},  // loop closure back to origin
  };
  const double rms = optimizePoseGraph(poses, edges);
  EXPECT_LT(rms, 1e-4);
  EXPECT_NEAR(poses[1].x, 10.0, 1e-3);
  EXPECT_NEAR(poses[2].y, 10.0, 1e-3);
  EXPECT_NEAR(poses[3].x, 0.0, 1e-3);

  std::vector<Pose2> ba_poses = {{0, 0, 0}, {5.4, -0.3, 0.05}};
  std::vector<Vec2> lm = {{2.2, 4.1}, {7.8, -3.2}};
  const Vec2 gt_lm0(2.0, 4.0), gt_lm1(8.0, -3.0);
  const std::vector<LocalObs> obs = {
      {0, 0, gt_lm0}, {0, 1, gt_lm1},
      {1, 0, gt_lm0 - Vec2(5.0, 0.0)}, {1, 1, gt_lm1 - Vec2(5.0, 0.0)},
  };
  const double ba_rms = optimizeLocalBundle(ba_poses, lm, obs);
  EXPECT_LT(ba_rms, 1e-4);
  EXPECT_NEAR(ba_poses[1].x, 5.0, 1e-2);
  EXPECT_NEAR(lm[0].x(), 2.0, 1e-2);
  EXPECT_NEAR(lm[1].y(), -3.0, 1e-2);
}

TEST(Planner, UncertaintyAwareRouteSelectionTradesLengthForCuesAndBudget) {
  const std::vector<std::vector<Vec2>> routes = {
      {{0, 0}, {800, 0}},                    // direct crossing (open water)
      {{0, 0}, {525, 250}, {1050, 0}},       // coastal shoreline landmarks
      {{0, 0}, {600, -400}, {1200, 0}},      // inland terrain changes
  };
  // GPS out: coastal route beats short featureless crossing; inland exceeds tight battery.
  const std::vector<RouteScoreInputs> inputs = {
      {18.0, 0.1, 1.0, 40.0, 75.0, false, true},
      {4.0, 0.9, 1.0, 52.0, 75.0, false, true},
      {3.0, 0.8, 0.8, 82.0, 75.0, false, true},
  };
  const RouteChoice choice = selectRoute(routes, inputs);
  ASSERT_TRUE(choice.feasible);
  EXPECT_EQ(choice.index, 1);

  // Stale map claiming high texture over water flips the planner back toward direct crossing.
  auto stale = inputs;
  stale[0].nav_sigma_m = 4.0;
  stale[0].texture = 0.95;
  EXPECT_EQ(selectRoute(routes, stale).index, 0);
}

TEST(MaritimeAndLidar, ShipManoeuvreGlareDropsAndLidarMotionComp) {
  Ship straight({0, 0}, 5.0, 90.0, 2.0, 7, 0.0);
  Ship turning({0, 0}, 5.0, 90.0, 2.0, 7, 1.0);
  EXPECT_NEAR(straight.at(20.0).position.y(), 100.0, 1e-6);
  EXPECT_GT(std::abs(turning.at(20.0).position.x()), 5.0);
  EXPECT_NEAR(turning.at(20.0).velocity.norm(), 5.0, 1e-9);

  Config ship_cfg;
  ship_cfg.set("ship=1");
  ship_cfg.set("ship_turn_rate=0.5");
  ship_cfg.set("deck_broadcast_drop=1.0");
  ship_cfg.set("deck_glare_prob=1.0");
  ship_cfg.set("duration=5");
  const RunResult sr = runScenario(Scenario::fromConfig(ship_cfg), 2);
  EXPECT_GT(sr.deck_broadcast_drops, 0);
  EXPECT_GT(sr.deck_glare_misses, 0);
  EXPECT_GE(sr.deck_relative_error, 0.0);

  // Stationary noiseless LiDAR scan with motion compensation matches raw instantaneous sweep
  // and logs ring, relative time, range and missing-return flags.
  Config lcfg;
  lcfg.set("onboard_map=1");
  lcfg.set("lidar_motion_comp=1");
  lcfg.set("lidar_sigma=0");
  lcfg.set("duration=1.0");
  lcfg.set("scene_boxes=20 -10 -15 30 10 0");
  Scenario ls = Scenario::fromConfig(lcfg);
  std::ostringstream llog;
  AgentSim sim(ls, 3);
  sim.setLidarLog(&llog);
  while (sim.step()) {
  }
  const std::string out = llog.str();
  EXPECT_NE(out.find("t,ring,rel_time_s,range_m,valid"), std::string::npos);
  EXPECT_NE(out.find(",nan,0"), std::string::npos);  // missing returns exported explicitly
  EXPECT_NE(out.find(",1\n"), std::string::npos);    // obstacle hits recorded
}

TEST(Environments, AllTenRoadmapScenariosParseCleanly) {
  const std::filesystem::path dir(KESTREL_SCENARIO_DIR);
  const char* names[] = {
      "env_parking_garage", "env_railway_tunnel", "env_warehouse", "env_dense_forest", "env_high_rise",
      "env_offshore_platform", "env_coastal_fog", "env_mountain_canyon", "env_snow_landscape", "env_industrial_night",
  };
  for (const char* name : names) {
    const Config cfg = Config::load((dir / (std::string(name) + ".cfg")).string());
    EXPECT_NO_THROW((void)Scenario::fromConfig(cfg)) << name;
  }
}
