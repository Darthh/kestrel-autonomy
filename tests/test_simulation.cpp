#include <gtest/gtest.h>

#include <algorithm>
#include <sstream>

#include "kestrel/config.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

Scenario load(const std::string& name) {
  return Scenario::fromConfig(Config::load(std::string(KESTREL_SCENARIO_DIR) + "/" + name + ".cfg"));
}

const Event* findEvent(const RunResult& r, const std::string& kind) {
  const auto it = std::find_if(r.events.begin(), r.events.end(), [&](const Event& e) { return e.kind == kind; });
  return it == r.events.end() ? nullptr : &*it;
}

}  // namespace

TEST(Simulation, NominalSurveyCompletesAndLandsAtHome) {
  const RunResult r = runScenario(load("nominal"), 1);
  EXPECT_EQ(r.outcome, "completed");
  EXPECT_LT(r.final_position.head<2>().norm(), 5.0);
  EXPECT_NE(findEvent(r, "survey_complete"), nullptr);
}

TEST(Simulation, LostLinkTriggersReturnWithinTheTimeout) {
  const Scenario s = load("link_loss");
  const RunResult r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "rth:link_lost");
  const Event* rth = findEvent(r, "rth");
  ASSERT_NE(rth, nullptr);
  EXPECT_LE(rth->t - s.link_losses.front().start, s.link_timeout + 0.15);  // 10 Hz decision loop
}

TEST(Simulation, CriticalBatteryLandsInPlace) {
  Scenario s = load("nominal");
  s.battery_start = 7.0;
  s.battery_reserve = 6.5;
  s.battery_critical = 6.0;
  const RunResult r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "emergency_land");
  EXPECT_NE(findEvent(r, "emergency"), nullptr);
}

TEST(Simulation, AnImuFaultDuringTheClimbStillLandsInPlace) {
  Scenario s = load("imu_fault");
  s.gyro_stuck = {{5.0, 600.0}};  // during the climb to survey altitude
  const RunResult r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "emergency_land");
  const Event* emergency = findEvent(r, "emergency");
  ASSERT_NE(emergency, nullptr);
  EXPECT_EQ(findEvent(r, "takeoff_complete"), nullptr);  // it never carried on to the survey
}

TEST(Simulation, StartsFromTheSharedDefaultCovariance) {
  // The firmware, ROS node and benchmark use defaultStartCov(); it must stay the simulator's.
  const AgentSim agent(load("nominal"), 1);
  EXPECT_EQ(agent.navigation().cov(), defaultStartCov());
}

TEST(Simulation, SameSeedReplaysBitForBit) {
  std::ostringstream a, b, c;
  runScenario(load("gps_glitch"), 42, &a);
  runScenario(load("gps_glitch"), 42, &b);
  runScenario(load("gps_glitch"), 43, &c);
  EXPECT_EQ(a.str(), b.str());
  EXPECT_NE(a.str(), c.str());
}

// Seconds of wing flight within 150 m of one of the north-south lanes at `easts`.
double secondsOnLanes(const std::string& telemetry, const std::vector<double>& easts, double south, double north) {
  std::istringstream in(telemetry);
  std::string line, cell;
  std::getline(in, line);
  std::vector<std::string> head;
  for (std::istringstream h(line); std::getline(h, cell, ',');) head.push_back(cell);
  const auto col = [&](const std::string& name) { return std::find(head.begin(), head.end(), name) - head.begin(); };
  const auto t = col("t"), n = col("px"), e = col("py"), wing = col("wing");
  double seconds = 0.0, last = 0.0;
  while (std::getline(in, line)) {
    std::vector<std::string> row;
    for (std::istringstream r(line); std::getline(r, cell, ',');) row.push_back(cell);
    const double now = std::stod(row[t]), north_m = std::stod(row[n]), east_m = std::stod(row[e]);
    const bool near = std::any_of(easts.begin(), easts.end(), [&](double x) { return std::abs(east_m - x) < 150.0; });
    if (row[wing] == "1" && near && north_m >= south && north_m <= north) seconds += now - last;
    last = now;
  }
  return seconds;
}

// A jet turns about 2.8 km wide at 220 m/s and 60 degrees of bank. It follows each 12 km lane as
// a line and joins the next with one turn, so most of the 2.7 minutes of lanes are flown on them.
TEST(Simulation, AJetFliesItsLanesAtCruise) {
  const std::string common =
      "airframe = vtol\nwing_speed = 220\nwing_bank = 60\nwing_accel = 6\naltitude = 300\nfence_radius = 30000\n"
      "duration = 1500\nbattery_drain_hover = 0.02\nbattery_drain_wing = 0.002\nwind_speed = 0\nwind_gust = 0\n";
  std::ostringstream telemetry;
  const RunResult r = runScenario(
      Scenario::fromConfig(Config::parse(common + "survey = -6000 -6000 6000 6000\nsurvey_spacing = 6000")), 1, &telemetry);
  EXPECT_EQ(r.outcome, "completed");
  EXPECT_LT(r.end_time, 900.0);  // minutes at 220 m/s, not the 40 it takes at 18 m/s
  EXPECT_GT(secondsOnLanes(telemetry.str(), {-6000.0, 0.0, 6000.0}, -6000.0, 6000.0), 110.0);
  // Lanes 3 km apart start inside the jet's turn circle: it flies on, then turns (a teardrop),
  // instead of circling the waypoint until the run times out.
  const RunResult tight =
      runScenario(Scenario::fromConfig(Config::parse(common + "survey = -6000 -3000 6000 3000\nsurvey_spacing = 3000")), 1);
  EXPECT_EQ(tight.outcome, "completed");
}

// Cruising at 3.4 km, a jet climbs in hover only to 150 m and the rest on the wing at 15% of its
// speed, then comes home on the wing, circling down to 150 m before it slows to hover and lands.
TEST(Simulation, AHighFlyingJetClimbsAndDescendsOnTheWing) {
  const RunResult r = runScenario(Scenario::fromConfig(Config::parse(
      "airframe = vtol\nwing_speed = 220\nwing_bank = 65\nwing_accel = 6\naltitude = 3400\nfence_radius = 30000\n"
      "survey = -6000 -6000 6000 6000\nsurvey_spacing = 6000\nduration = 1800\nbattery_drain_hover = 0.02\n"
      "battery_drain_wing = 0.002\nwind_speed = 0\nwind_gust = 0")), 1);
  EXPECT_EQ(r.outcome, "completed");
  ASSERT_NE(findEvent(r, "takeoff_complete"), nullptr);
  EXPECT_LT(findEvent(r, "takeoff_complete")->t, 60.0);  // 150 m at 3 m/s, not 3.4 km
  EXPECT_LT(r.end_time, 1200.0);
  EXPECT_LT(r.final_position.head<2>().norm(), 5.0);
}

TEST(TailSitter, StandsOnItsTailThenPitchesOverForWingFlight) {
  SensorSpec spec;
  spec.accel_noise = spec.gyro_noise = spec.accel_bias0 = spec.gyro_bias0 = 0.0;
  Terrain flat;
  Rng rng(3);
  Vehicle v(spec, WindSpec{0.0, 270.0, 0.0, 20.0}, flat, rng);
  v.setTailsitter(true);
  // On the pad the nose points up, so the accelerometer feels the ground's push along +x.
  EXPECT_LT(v.truth().q.toRotationMatrix().col(0).z(), -0.99);
  const ImuSample rest = v.step(Vec3::Zero(), 0.005);
  EXPECT_NEAR(rest.accel.x(), 9.81, 0.05);
  // Climb, then accelerate north on the wing: the nose comes down toward the velocity.
  for (int k = 0; k < 600; ++k) v.step(Vec3(0.0, 0.0, -2.0), 0.005);
  for (int k = 0; k < 1200; ++k) v.step(Vec3(3.0, 0.0, 0.0), 0.005);
  v.setWingMode(true);
  for (int k = 0; k < 400; ++k) v.step(Vec3(1.0, 0.0, 0.0), 0.005);
  const Vec3 nose = v.truth().q.toRotationMatrix().col(0);
  EXPECT_GT(nose.x(), 0.9);  // pointing north, nearly level
  // The 3-axis magnetometer reads the field in the body frame at any attitude.
  EXPECT_NEAR(v.magField().norm(), 1.0, 0.1);
}

TEST(TailSitter, GyroAccountsForEveryRotationThroughRepeatedTransitions) {
  SensorSpec spec;
  spec.gyro_noise = spec.gyro_bias0 = spec.gyro_bias_rw = 0.0;
  Terrain flat;
  Rng rng(5);
  Vehicle v(spec, WindSpec{0.0, 270.0, 0.0, 20.0}, flat, rng);
  v.setTailsitter(true);
  constexpr double dt = 0.005;
  Quat q = v.truth().q;  // dead-reckoned from the gyro alone
  double worst = 0.0;
  const auto fly = [&](const Vec3& accel, int steps) {
    for (int k = 0; k < steps; ++k) {
      q = (q * expQuat(v.step(accel, dt).gyro * dt)).normalized();
      worst = std::max(worst, logRot(v.truth().q.toRotationMatrix().transpose() * q.toRotationMatrix()).norm());
    }
  };
  fly(Vec3(0.0, 0.0, -2.0), 600);
  for (int leg = 0; leg < 12; ++leg) {  // pitch over and back up on a new heading each time
    const double h = 0.9 * leg;
    const Vec3 dir(std::cos(h), std::sin(h), 0.0);
    v.setWingMode(false);
    fly(3.0 * dir, 1400);
    v.setWingMode(true);
    fly(Vec3::Zero(), 400);
    v.setWingMode(false);
    for (int k = 0; k < 1600; ++k) {
      const Vec3 vel(v.truth().v.x(), v.truth().v.y(), 0.0);
      fly(vel.norm() > 0.5 ? Vec3(-2.5 * vel.normalized()) : Vec3::Zero(), 1);
    }
  }
  EXPECT_NEAR(v.truth().q.norm(), 1.0, 1e-9);
  EXPECT_LT(worst, 1e-6);  // the truth never turns without the gyro seeing it
}

TEST(Contingency, ALearnedOrOutsideDecisionReplacesTheBatteryAndNavigationRules) {
  const auto fly = [](const std::string& extra) {
    return runScenario(Scenario::fromConfig(Config::parse("name = c\nduration = 400\n" + extra)), 3);
  };
  // A policy that always says "go home" turns back as soon as it is airborne.
  const RunResult eager = fly("contingency = learned\ncontingency_weights = 1 0 0 0 0 0\n");
  EXPECT_EQ(eager.outcome, "rth:learned");
  // One that never does flies the whole survey, just like the rules on a healthy flight.
  EXPECT_EQ(fly("contingency = learned\ncontingency_weights = -1 0 0 0 0 0\n").outcome, "completed");
  EXPECT_EQ(fly("").outcome, "completed");
  // With an outside decider and no decision, nothing but the hard safety rules can end the survey.
  EXPECT_EQ(fly("contingency = external\n").outcome, "completed");
  EXPECT_THROW(fly("contingency = learned\n"), std::runtime_error);  // weights required
}
