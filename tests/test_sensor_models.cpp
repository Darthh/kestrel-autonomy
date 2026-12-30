#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/imu_model.hpp"
#include "kestrel/rio.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/sensor_models.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

SensorSpec noiseless() {
  SensorSpec spec;
  spec.flow_sigma = 0.0;
  spec.range_sigma = 0.0;
  spec.lidar_sigma = 0.0;
  return spec;
}

// Telemetry columns by name.
std::map<std::string, std::vector<double>> columns(const std::string& csv) {
  std::istringstream in(csv);
  std::string line, cell;
  std::getline(in, line);
  std::vector<std::string> head;
  for (std::istringstream h(line); std::getline(h, cell, ',');) head.push_back(cell);
  std::map<std::string, std::vector<double>> out;
  while (std::getline(in, line)) {
    std::istringstream row(line);
    for (std::size_t i = 0; std::getline(row, cell, ',') && i < head.size(); ++i) {
      if (head[i] != "mode" && head[i] != "behavior") out[head[i]].push_back(std::stod(cell));
    }
  }
  return out;
}

Scenario load(const std::string& name) {
  return Scenario::fromConfig(Config::load(std::string(KESTREL_SCENARIO_DIR) + "/" + name + ".cfg"));
}

TruthState level(const Vec3& p, const Vec3& v) {
  TruthState x;
  x.p = p;
  x.v = v;
  return x;
}

}  // namespace

TEST(MagneticNavigation, InterpolatesAndOnlyConstrainsTheLocalGradient) {
  const std::vector<double> grid{0, 10, 20, 20, 30, 40, 40, 50, 60};
  const auto field = anomalyAt(grid, 10, Vec2(5, -3));
  ASSERT_TRUE(field);
  EXPECT_TRUE(field->isApprox(Vec3(37, 2, 1)));
  EXPECT_DOUBLE_EQ(anomalyAt(grid, 10, Vec2(10, 10))->x(), 60);
  EXPECT_FALSE(anomalyAt(grid, 10, Vec2(-11, 0)));
  EXPECT_FALSE(anomalyMeasurement(1, 1, std::vector<double>(9, 1), 10, Vec2::Zero()));
  const auto m = anomalyMeasurement(35, 1, grid, 10, Vec2::Zero());
  ASSERT_TRUE(m);
  Eskf filter(FilterParams{}, NavState{}, defaultStartCov());
  ASSERT_TRUE(filter.update(*m));
  EXPECT_GT(filter.state().p.x(), 0);
  EXPECT_NEAR(filter.state().p.x(), 2 * filter.state().p.y(), 1e-9);
  EXPECT_EQ(filter.state().p.z(), 0);
}

TEST(MagneticNavigation, RejectsMalformedMaps) {
  for (const auto* input : {"mag_nav=1", "mag_grid=0 0 0 0\nmag_step=10",
                            "mag_grid=0 0 0 0 0 0 0 0 0\nmag_step=0",
                            "mag_grid=0 0 0 0 0 0 0 0 0\nmag_step=10\nmag_truth_grid=0"}) {
    EXPECT_THROW(Scenario::fromConfig(Config::parse(input)), std::runtime_error);
  }
}

TEST(MagneticNavigation, CrossesSimultaneousGpsAndCameraOutage) {
  Scenario s = load("../experiments/magnetic");
  s.mag_disturbances = {{40, 42}};
  const auto run = runScenario(s, 1);
  EXPECT_EQ(run.outcome, "completed");
  bool lost = false, resumed = false;
  for (const auto& event : run.events) {
    if (event.kind == "mag_nav_lost" && event.t == 40) lost = true;
    if (event.kind == "mag_nav_tracking" && event.t >= 42) resumed = true;
  }
  EXPECT_TRUE(lost && resumed);
  s.mag_nav = false;
  EXPECT_EQ(runScenario(s, 1).outcome, "rth:nav_degraded");
}

TEST(RotorS, ScenarioOptInAppliesDefaultsBeforeExplicitOverrides) {
  const auto normal = Scenario::fromConfig(Config::parse("imu_profile = default")).sensors;
  EXPECT_FALSE(normal.rotors_imu);
  EXPECT_EQ(normal.gyro_noise, SensorSpec{}.gyro_noise);
  const auto spec = Scenario::fromConfig(Config::parse("imu_profile = rotors\naccel_bias0 = 0.07")).sensors;
  EXPECT_TRUE(spec.rotors_imu);
  EXPECT_DOUBLE_EQ(spec.accel_bias0, 0.07);
  EXPECT_DOUBLE_EQ(spec.accel_noise, 0.004 * std::sqrt(200.0));
  EXPECT_NEAR(spec.gyro_noise, 0.00479941, 1e-7);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("imu_profile = unknown")), std::runtime_error);
}

TEST(ImuErrors, AreOffByDefaultAndTheProfileYieldsToExplicitKeys) {
  EXPECT_FALSE(Scenario::fromConfig(Config::parse("")).sensors.imuErrors());
  const Scenario s = Scenario::fromConfig(Config::parse("imu_profile = mems\nvib_accel = 3\nimu_noise_scale = 8"));
  EXPECT_TRUE(s.sensors.imuErrors());
  EXPECT_DOUBLE_EQ(s.sensors.vib_accel, 3.0);
  EXPECT_DOUBLE_EQ(s.sensors.gyro_scale, 0.01);
  EXPECT_DOUBLE_EQ(s.imu_noise_scale, 8.0);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("imu_noise_scale = 0.5")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("accel_scale = -0.01")), std::runtime_error);
}

TEST(ImuErrors, ScaleAndAlignmentAreFixedAndTheBiasSettlesAsTheBoardWarms) {
  SensorSpec spec;
  spec.gyro_scale = 0.01;
  spec.imu_misalign = 0.5;
  const ImuSample turning{Vec3(0.0, 0.0, -kGravity), Vec3(0.0, 0.0, 1.0)};
  ImuErrors fixed(spec, Rng(3)), same(spec, Rng(3)), other(spec, Rng(4));
  const Vec3 first = fixed.apply(turning, 1.0, 0.005).gyro;
  EXPECT_EQ(first, same.apply(turning, 1.0, 0.005).gyro);
  EXPECT_NE(first, other.apply(turning, 1.0, 0.005).gyro);
  EXPECT_NE(first.x(), 0.0);  // a turn about z leaks into x
  EXPECT_LT((first - turning.gyro).norm(), 0.05);
  EXPECT_EQ(first, fixed.apply(turning, 1.0, 0.005).gyro);

  spec = {};
  spec.gyro_temp = 0.001;
  spec.imu_warmup = 20.0;
  ImuErrors warming(spec, Rng(3));
  const ImuSample still{Vec3::Zero(), Vec3::Zero()};
  const double cold = warming.apply(still, 0.0, 0.005).gyro.norm();
  const double warm = warming.apply(still, 0.0, 1500.0).gyro.norm();
  EXPECT_LT(cold, 0.001 * warm);
  EXPECT_NEAR(warming.apply(still, 0.0, 1500.0).gyro.norm(), warm, 0.01 * warm);
}

TEST(ImuErrors, VibrationComesFromTheRotorsAndClippingShiftsItsAverage) {
  SensorSpec spec;
  spec.vib_accel = 60.0;
  const ImuSample hover{Vec3(0.0, 0.0, -kGravity), Vec3::Zero()};
  const auto fly = [&](double thrust) {  // mean and RMS of the error on z over 60 s
    ImuErrors imu(spec, Rng(5));
    double sum = 0.0, squares = 0.0;
    constexpr int kSamples = 12000;
    for (int i = 0; i < kSamples; ++i) {
      const double e = imu.apply(hover, thrust, 0.005).accel.z() + kGravity;
      sum += e;
      squares += e * e;
    }
    return std::pair(sum / kSamples, std::sqrt(squares / kSamples));
  };
  EXPECT_EQ(fly(0.0).second, 0.0);  // rotors stopped
  const auto [mean, rms] = fly(1.0);
  EXPECT_GT(rms, 5.0);
  EXPECT_NEAR(mean, 0.0, 0.05);
  spec.accel_range = 50.0;  // the gravity side clips first, so the average reads short of it
  EXPECT_GT(fly(1.0).first, 0.5);
}

TEST(RotorS, WhiteNoiseScalesWithTheActualInterval) {
  SensorSpec spec;
  useRotorS(spec);
  spec.accel_bias_rw = spec.gyro_bias_rw = 0;
  Rng a(42), b(42);
  Vec3 ba = Vec3::Zero(), bg = Vec3::Zero();
  const auto slow = sampleRotorS(spec, {}, ba, bg, 0.02, a);
  const auto fast = sampleRotorS(spec, {}, ba, bg, 0.005, b);
  EXPECT_TRUE(fast.accel.isApprox(2 * slow.accel));
  EXPECT_TRUE(fast.gyro.isApprox(2 * slow.gyro));
  EXPECT_THROW(sampleRotorS(spec, {}, ba, bg, 0, b), std::invalid_argument);
}

TEST(RotorS, OnlyTheDriftingBiasDecaysAndTheInnovationHasExactVariance) {
  Rng a(23), b(23);
  const Vec3 offset(0.2, -0.15, 0.1), delta(0.05, 0.01, -0.03);
  const auto next = correlatedBias(offset + delta, offset, 300, 0.006, 150, a);
  const Vec3 expected = offset + std::exp(-0.5) * delta +
      0.006 * std::sqrt(150 * (1 - std::exp(-1.0))) * b.normal3(1.0);
  EXPECT_TRUE(next.isApprox(expected));
}

TEST(RotorS, StationaryVehicleUsesProfileAndPreservesTurnOnBias) {
  SensorSpec spec;
  useRotorS(spec);
  spec.accel_noise = spec.gyro_noise = spec.accel_bias_rw = spec.gyro_bias_rw = 0.0;
  const Terrain flat;
  Rng rng(11);
  Vehicle v(spec, {}, flat, rng);
  const auto initial = v.truth();
  for (int i = 0; i < 20; ++i) {
    const auto imu = v.step(Vec3::Zero(), 0.005);
    EXPECT_TRUE(imu.accel.isApprox(initial.ba - gravityNed()));
    EXPECT_TRUE(imu.gyro.isApprox(initial.bg));
  }
}

TEST(Raycast, FlatGroundGivesTheSlantRange) {
  const Terrain flat;
  const Vec3 origin(0.0, 0.0, -30.0);
  EXPECT_NEAR(raycastTerrain(flat, origin, Vec3::UnitZ(), 100.0), 30.0, 1e-4);
  EXPECT_NEAR(raycastTerrain(flat, origin, Vec3(1.0, 0.0, 1.0).normalized(), 100.0), 30.0 * std::sqrt(2.0), 1e-4);
  EXPECT_TRUE(std::isnan(raycastTerrain(flat, origin, -Vec3::UnitZ(), 100.0)));
  EXPECT_TRUE(std::isnan(raycastTerrain(flat, origin, Vec3::UnitZ(), 20.0)));  // beyond reach
}

TEST(Raycast, HitsTheHillsWhereTheRayMeetsThem) {
  const Terrain hills(25.0, 7);
  const Vec3 origin(50.0, -20.0, -20.0);
  int hits = 0;
  for (int i = 0; i < 8; ++i) {
    const Vec3 dir = Vec3(std::cos(i * 0.8), std::sin(i * 0.8), 0.4).normalized();
    const double r = raycastTerrain(hills, origin, dir, 300.0);
    if (!std::isfinite(r)) continue;
    ++hits;
    const Vec3 q = origin + r * dir;
    EXPECT_NEAR(-q.z(), hills.height(q.x(), q.y()), 1e-3);
  }
  EXPECT_GT(hits, 4);
}

TEST(Pitot, ReadsTheAirRelativeSpeedAlongTheNose) {
  Rng rng(1);
  TruthState x = level(Vec3(0.0, 0.0, -50.0), Vec3(15.0, 0.0, 0.0));
  x.wind = Vec3(-5.0, 2.0, 0.0);  // a headwind and a crosswind the pitot does not see
  EXPECT_NEAR(pitotAirspeed(x, 0.0, rng), 20.0, 1e-12);
}

TEST(OpticalFlow, DerotatedFlowTimesRangeIsTheVelocityOverGround) {
  Rng rng(1);
  const SensorSpec spec = noiseless();
  TruthState x = level(Vec3(0.0, 0.0, -20.0), Vec3(5.0, -2.0, 0.0));
  x.q = expQuat(Vec3(0.05, -0.1, 0.6));
  const Vec3 rate(0.3, -0.2, 0.1);
  const FlowSample f = opticalFlow(x, rate, Terrain{}, spec, rng);
  ASSERT_TRUE(f.valid);
  const Mat3 R = x.q.toRotationMatrix();
  EXPECT_NEAR(f.range, 20.0 / R(2, 2), 1e-4);
  const Measurement m = flowMeasurement(f, rate, spec);
  EXPECT_LT((m.z - (R.transpose() * x.v).head<2>()).norm(), 1e-4);
  // Without de-rotation the body rate looks like motion.
  EXPECT_GT((flowMeasurement(f, Vec3::Zero(), spec).z - m.z).norm(), 1.0);
}

TEST(OpticalFlow, InvalidOutsideTheRangefinderWindow) {
  Rng rng(1);
  const SensorSpec spec = noiseless();
  EXPECT_FALSE(opticalFlow(level(Vec3(0, 0, -0.2), Vec3::Zero()), Vec3::Zero(), Terrain{}, spec, rng).valid);
  EXPECT_FALSE(opticalFlow(level(Vec3(0, 0, -spec.flow_max_range - 5.0), Vec3::Zero()), Vec3::Zero(), Terrain{}, spec, rng).valid);
  EXPECT_TRUE(opticalFlow(level(Vec3(0, 0, -10.0), Vec3::Zero()), Vec3::Zero(), Terrain{}, spec, rng).valid);
}

// 300 scans of one motion: how far off the velocity is, and whether the filter is told so.
TEST(RadarVelocity, MeasuresItsMotionAsWellAsItSays) {
  SensorSpec spec;
  spec.radar_mount_error = 0.0;
  Rng rng(4);
  TruthState x = level(Vec3(0.0, 0.0, -30.0), Vec3(8.0, -3.0, 1.0));
  x.q = expQuat(Vec3(0.05, -0.1, 0.6));
  const Vec3 v = x.q.toRotationMatrix().transpose() * x.v;
  int scans = 0;
  double nees = 0.0;
  Vec3 bias = Vec3::Zero();
  for (std::uint64_t i = 0; i < 300; ++i) {
    const auto m = radarVelocity(radarScan(x, Terrain{}, {}, Mat3::Identity(), spec, rng), x.v.norm(), spec, i);
    if (!m) continue;
    ++scans;
    const Vec3 e = Vec3(m->z) - v;
    bias += e;
    nees += e.dot(Mat3(m->R).inverse() * e);
  }
  ASSERT_GT(scans, 290);
  EXPECT_LT(bias.norm() / scans, 0.03);
  EXPECT_GT(nees / scans, 1.5);  // 3 when its noise is what it says
  EXPECT_LT(nees / scans, 4.0);
}

TEST(RadarVelocity, SeesWallsAndRoofsAndNothingOutOfReach) {
  const SensorSpec spec;
  Rng rng(1);
  const auto high = radarScan(level(Vec3(0.0, 0.0, -200.0), Vec3(5.0, 0.0, 0.0)), Terrain{}, {}, Mat3::Identity(), spec, rng);
  EXPECT_TRUE(high.empty());
  EXPECT_FALSE(radarVelocity(high, 5.0, spec, 1).has_value());
  // A wall 20 m ahead gives echoes to the drone that is too high to hear the ground.
  const std::vector<Box> wall{{Vec3(20.0, -100.0, -300.0), Vec3(21.0, 100.0, 0.0)}};
  EXPECT_GT(radarScan(level(Vec3(0.0, 0.0, -200.0), Vec3(5.0, 0.0, 0.0)), Terrain{}, wall, Mat3::Identity(), spec, rng).size(), 20u);
}

// A radar that points half a degree to one side drifts to that side for as long as the drone flies one way.
TEST(RadarVelocity, StatesACrookedMountAcrossTheFlightDirectionOnly) {
  const SensorSpec spec;
  Rng rng(2);
  const TruthState x = level(Vec3(0.0, 0.0, -30.0), Vec3(10.0, 0.0, 0.0));
  const auto m = radarVelocity(radarScan(x, Terrain{}, {}, Mat3::Identity(), spec, rng), 10.0, spec, 1);
  ASSERT_TRUE(m.has_value());
  EXPECT_LT(m->R(0, 0), 0.1);
  EXPECT_GT(m->R(1, 1), 1.0);
  EXPECT_GT(m->R(2, 2), 1.0);
}

// The same unlit tunnel with and without the radar.
TEST(RadarVelocity, CarriesADroneThroughAnUnlitTunnel) {
  Scenario s = load("dark_tunnel");
  EXPECT_EQ(runScenario(s, 1).outcome, "completed");
  s.radar_velocity = false;
  EXPECT_EQ(runScenario(s, 1).outcome, "crashed");
}

TEST(Lidar, FanRunsFromStraightDownToJustBelowTheNose) {
  EXPECT_LT((lidarBeam(0, 8) - Vec3::UnitZ()).norm(), 1e-12);
  EXPECT_NEAR(std::asin(lidarBeam(7, 8).z()), 15.0 * kPi / 180.0, 1e-12);
  Rng rng(1);
  const SensorSpec spec = noiseless();
  const TruthState x = level(Vec3(0.0, 0.0, -40.0), Vec3::Zero());
  EXPECT_NEAR(lidarRange(x, Terrain{}, 0, 8, spec, rng), 40.0, 1e-4);
  EXPECT_TRUE(std::isnan(lidarRange(x, Terrain{}, 7, 8, spec, rng)));  // 155 m away, past its 120 m reach
}

TEST(OptionalSensors, AreOffUnlessAScenarioAsks) {
  Config c;
  const Scenario off = Scenario::fromConfig(c);
  EXPECT_FALSE(off.airspeed || off.optical_flow || off.lidar || off.radar_velocity);
  c.set("airspeed=1");
  c.set("airspeed_faults=10-20");
  c.set("optical_flow=1");
  c.set("lidar=1");
  c.set("lidar_beams=5");
  c.set("flow_max_range=40");
  const Scenario on = Scenario::fromConfig(c);
  EXPECT_TRUE(on.airspeed && on.optical_flow && on.lidar);
  EXPECT_EQ(on.lidar_beams, 5);
  EXPECT_EQ(on.airspeed_faults.size(), 1u);
  EXPECT_EQ(on.sensors.flow_max_range, 40.0);
  c.set("ship=1");
  EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error);
}

// Rotor-drag aiding is off in wing flight, so without a pitot the wind estimate there only
// drifts, through airspeed_survey's wind shift at 300 s.
TEST(OptionalSensors, APitotMakesWindObservableInWingFlight) {
  const auto wingWindError = [](bool pitot) {
    Scenario s = load("airspeed_survey");
    s.airspeed = pitot;
    std::ostringstream csv;
    runScenario(s, 1, &csv);
    auto c = columns(csv.str());
    double sum = 0.0;
    int n = 0;
    for (std::size_t i = 0; i < c["t"].size(); ++i) {
      if (c["wing"][i] < 0.5 || c["t"][i] < 400.0) continue;
      sum += sq(c["wn"][i] - c["twn"][i]) + sq(c["we"][i] - c["twe"][i]);
      ++n;
    }
    EXPECT_GT(n, 1000);
    return std::sqrt(sum / std::max(1, n));
  };
  const double with = wingWindError(true), without = wingWindError(false);
  EXPECT_LT(with, 1.5);
  EXPECT_GT(without, 4.0);
}

// Ground that ramps up 36 m over 40 m, 250 m north of home, under a survey flown at 40 m. The
// altimeter sees it only from above; the lidar fan sees it coming and the safety monitor climbs
// in time to keep its 8 m floor.
TEST(OptionalSensors, TheLidarFanShowsTheSafetyMonitorRisingGroundAhead) {
  const auto ridge = [](double north) { return std::clamp((north - 250.0) / 40.0 * 36.0, 0.0, 36.0); };
  const auto closest = [&](bool lidar) {
    Scenario s = load("nominal");
    s.lidar = lidar;
    s.elevation_step = 20.0;
    s.elevation_grid.assign(65 * 65, 0.0);
    for (int j = 0; j < 65; ++j) {
      for (int i = 0; i < 65; ++i) s.elevation_grid[static_cast<std::size_t>(j * 65 + i)] = ridge((j - 32) * 20.0);
    }
    const Terrain ground(0.0, 0, s.elevation_grid, s.elevation_step);
    std::ostringstream csv;
    runScenario(s, 1, &csv);
    auto c = columns(csv.str());
    double least = 1e9;
    for (std::size_t i = 0; i < c["t"].size(); ++i) {
      if (c["px"][i] > 240.0) least = std::min(least, -c["pz"][i] - ground.height(c["px"][i], c["py"][i]));
    }
    return least;
  };
  EXPECT_GT(closest(true), 7.5);
  EXPECT_LT(closest(false), 6.0);
}
