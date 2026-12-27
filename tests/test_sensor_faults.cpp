#include <gtest/gtest.h>

#include <cmath>
#include <set>
#include <stdexcept>
#include <string>

#include "kestrel/integrity.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensor_faults.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;
using Faulty = SensorFault::Sensor;

TEST(SensorFaults, EachKindDoesWhatItSays) {
  const auto faults = parseSensorFaults("vo stuck 10-20, gps out 5-6, baro drift 10-20 0.5, gyro.z bias 10-20 0.1, vo.x scale 30-40 2, mag spikes 0-1000 1");
  ASSERT_EQ(faults.size(), 6U);
  FaultySensors f(1);
  const auto read = [&](Faulty sensor, double t, Vec3 v, int n = 3) {
    EXPECT_TRUE(f.apply(faults, sensor, t, v, n));
    return v;
  };
  EXPECT_EQ(read(Faulty::Vo, 9.9, Vec3(1, 2, 3)), Vec3(1, 2, 3));    // not yet
  EXPECT_EQ(read(Faulty::Vo, 10.0, Vec3(4, 5, 6)), Vec3(4, 5, 6));   // the reading it freezes at
  EXPECT_EQ(read(Faulty::Vo, 15.0, Vec3(7, 8, 9)), Vec3(4, 5, 6));
  EXPECT_EQ(read(Faulty::Vo, 20.0, Vec3(7, 8, 9)), Vec3(7, 8, 9));   // over
  EXPECT_EQ(read(Faulty::Vo, 35.0, Vec3(7, 8, 9)), Vec3(14, 8, 9));  // one axis only
  EXPECT_DOUBLE_EQ(read(Faulty::Baro, 14.0, Vec3(100, 0, 0), 1).x(), 102.0);
  EXPECT_EQ(read(Faulty::Gyro, 12.0, Vec3::Zero()), Vec3(0, 0, 0.1));
  Vec3 fix = Vec3::Zero();
  EXPECT_FALSE(f.apply(faults, Faulty::Gps, 5.5, fix));
  EXPECT_TRUE(f.apply(faults, Faulty::Gps, 6.0, fix));
  int off = 0;
  for (int i = 0; i < 1000; ++i) off += std::abs(read(Faulty::Mag, i, Vec3::Zero(), 1).x()) == 1.0 ? 1 : 0;
  EXPECT_NEAR(off, 50, 25);
}

TEST(SensorFaults, ABadEntryIsRefusedWithAReason) {
  for (const char* bad : {"gps", "gps wobble 1-2", "sonar out 1-2", "baro bias 1-2", "gps bias 5-2 1", "baro.x bias 1-2 1", "gyro.w bias 1-2 1",
                          "accel out 1-2", "gps noise 1-2 -1", "gps out 1-2 3 4", "vo.x out 1-2"}) {
    EXPECT_THROW(parseSensorFaults(bad), std::runtime_error) << bad;
  }
  EXPECT_TRUE(parseSensorFaults("none").empty());
}

// The key reaches the flight, and an old key and its general form are the same fault.
TEST(SensorFaults, TheGeneralFormFliesLikeTheSpecialOne) {
  const auto fly = [](const std::string& fault) {
    return runScenario(Scenario::fromConfig(Config::parse("survey = 50 -50 150 50\n" + fault)), 3);
  };
  const RunResult own = fly("baro_biases = 30-90\nbaro_bias = 3"), general = fly("sensor_faults = baro bias 30-90 3"), none = fly("");
  EXPECT_LT((own.final_position - general.final_position).norm(), 1e-9);
  EXPECT_GT((none.final_position - general.final_position).norm(), 1e-6);
}

// Two minutes of a survey flown up and down, and a GPS-free reference that goes wrong in one way from 60 s on.
// Half of these flights were lost: the filter stayed sure of the noisy IMU, and the healthy GPS looked spoofed.
TEST(SensorFaults, ANoisyImuIsMeasuredAndFlownOnWith) {
  const auto kinds = [](const char* fault, const char* channels, std::uint64_t seed) {
    Config c = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/nominal.cfg");
    c.set(std::string("sensor_faults=") + fault);
    c.set(std::string("nav_channels=") + channels);
    const RunResult r = runScenario(Scenario::fromConfig(c), seed);
    EXPECT_EQ(r.outcome, "completed") << fault << ", seed " << seed;
    std::set<std::string> out;
    for (const Event& e : r.events) out.insert(e.kind);
    return out;
  };
  for (const char* fault : {"accel.x noise 100-220 3", "accel.x spikes 100-220 10", "gyro.z noise 100-220 0.2"}) {
    const auto seen = kinds(fault, "1", 2);
    EXPECT_TRUE(seen.count("imu_noisy") && seen.count("imu_quiet")) << fault;
    EXPECT_FALSE(seen.count("gps_spoof_detected") || seen.count("imu_fault")) << fault;
  }
  EXPECT_TRUE(kinds("accel.x noise 100-220 3", "3", 6).count("nav_channel_switch"));  // to a spare that is quiet
}

TEST(GpsArbiter, TellsASpoofedGpsFromACameraOrAHeadingThatIsOff) {
  using Cause = GpsArbiter::Cause;
  const auto judge = [](Cause truth, double legs) {
    Rng rng(5);
    GpsArbiter arbiter;
    Vec2 at = Vec2::Zero(), reference = Vec2::Zero(), spoofed = Vec2::Zero();
    for (int i = 0; i < 500; ++i) {
      const double t = 0.2 * i, heading = legs > 0.0 && std::fmod(t, 2.0 * legs) >= legs ? kPi : 0.0;
      const double speed = legs > 0.0 && std::fmod(t, legs) > 0.6 * legs ? 3.0 : 8.0;  // at one speed, a camera biased sideways is a heading error
      const Vec2 v(speed * std::cos(heading), speed * std::sin(heading));
      const bool wrong = t > 60.0;
      at += 0.2 * v;
      reference += 0.2 * (wrong && truth == Cause::Camera ? Vec2(1.1 * v) : wrong && truth == Cause::Heading ? Vec2(v + 0.1 * Vec2(-v.y(), v.x())) : v);
      if (wrong && truth == Cause::Gps) spoofed.y() += 0.2 * 0.5;
      arbiter.add(t, at + spoofed + Vec2(rng.normal(1.5), rng.normal(1.5)), reference, heading);
    }
    return arbiter.judge(1.5, false);
  };
  for (const Cause truth : {Cause::Gps, Cause::Camera, Cause::Heading}) EXPECT_EQ(judge(truth, 20.0), truth);
  // Along one straight line a fix that walks sideways and a heading that is off look the same.
  EXPECT_EQ(judge(Cause::Gps, 0.0), Cause::Unclear);
  EXPECT_EQ(judge(Cause::Heading, 0.0), Cause::Unclear);
}
