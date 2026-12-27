#include <gtest/gtest.h>

#include <cmath>
#include <stdexcept>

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
