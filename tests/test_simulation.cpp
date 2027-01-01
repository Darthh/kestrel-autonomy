#include <gtest/gtest.h>

#include <algorithm>
#include <iterator>
#include <memory>
#include <sstream>
#include <vector>

#include "kestrel/batch.hpp"
#include "kestrel/config.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

TEST(FlightModels, DensityChangesWingForcesAndLocalWindIsBounded) {
  Weather w;
  ASSERT_DOUBLE_EQ(atmosphere(w, 1500).density, 1.225);
  w.enabled = true;
  w.temperature = 5;
  const auto cold = atmosphere(w, 0);
  w.temperature = 35;
  const auto warm = atmosphere(w, 0);
  EXPECT_GT(cold.density, warm.density);
  EXPECT_GT(warm.pressure, atmosphere(w, 500).pressure);
  const Vec3 v(11, 0, 0);
  EXPECT_LT(wingForces({}, v, -gravityNed(), cold.density).lift_deficit.norm(),
            wingForces({}, v, -gravityNed(), warm.density).lift_deficit.norm());
  w.local = Vec3(1, 2, -3);
  w.radius = 20;
  EXPECT_TRUE(localWind(w, Vec3::Zero(), Vec2::Zero(), v).isApprox(w.local));
  EXPECT_TRUE(localWind(w, Vec3(20, 0, 0), Vec2::Zero(), v).isZero());
  w.ridge = 1;
  EXPECT_LT(localWind(w, Vec3(40, 0, 0), Vec2(0.2, 0), v).z(), 0);
}

TEST(FlightModels, SceneOcclusionAndSweptContact) {
  const auto s = Scenario::fromConfig(Config::parse("scene_boxes=4 -1 -10 4.1 1 0  6 -1 -10 7 1 0\n"));
  const Terrain ground(0, 1);
  const Vec3 origin(0, 0, -8);
  const Hit hit = traceScene(ground, s.boxes, origin, Vec3(1, 0, 1), 20);
  EXPECT_EQ(hit.object, 1);
  EXPECT_NEAR(hit.distance, std::sqrt(32.0), 1e-6);
  EXPECT_EQ(traceScene(ground, {}, origin, Vec3(1, 0, 1), 20).object, 0);
  EXPECT_EQ(traceBoxes(s.boxes, origin, Vec3::UnitY(), 20).object, -1);
  EXPECT_DOUBLE_EQ(traceBoxes(s.boxes, origin, Vec3::UnitX(), 10, 0.25).distance, 3.75);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("scene_boxes=0 0 -1 1 0 2")), std::runtime_error);
  const auto roof = Scenario::fromConfig(Config::parse("scene_boxes=-5 -5 -5 5 5 -4\n"));
  AgentSim a(roof, 1);
  while (a.step()) {}
  EXPECT_EQ(a.outcome(), "crashed");
}

TEST(FlightModels, HotDayTakeoff) {
  for (const int rotor : {0, 1}) {
    auto s = Scenario::fromConfig(Config::parse("atmosphere=1\nambient_temp=35\nsite_elevation=300\n"));
    s.rotor_model = rotor != 0;
    AgentSim a(s, 1);
    while (a.time() < 10 && a.step()) {}
    EXPECT_LT(a.truth().p.z(), -10.0);
  }
}

TEST(FlightModels, ProfileValidationAndBlankGround) {
  for (const auto* cfg : {"inertia=1 1 3", "cg_m=2 0", "battery_wh=30", "wind_zone=0 0 -2 1 2 3",
                          "profile_status=calibrated", "light=2", "rain_mm_h=-1"}) {
    EXPECT_THROW(Scenario::fromConfig(Config::parse(cfg)), std::runtime_error) << cfg;
  }
  const auto s = Scenario::fromConfig(Config::parse(
      "scene_vision=1\nmap_featureless=0 0 1000\noptical_flow=1\naltitude=20\nduration=20\n"
      "rotor_model=1\nmass_kg=2.5\nbattery_wh=100\nhover_w=180\nefficiency=0.5\n"));
  EXPECT_DOUBLE_EQ(s.rotor_spec.mass, 2.5);
  EXPECT_NEAR(s.battery_drain_hover, 0.1, 1e-9);
  AgentSim a(s, 3);
  while (a.step()) {}
  const auto r = a.result();
  EXPECT_FALSE(a.status().vo);
  EXPECT_TRUE(std::any_of(r.events.begin(), r.events.end(), [](const Event& e) { return e.kind == "texture_lost"; }));
}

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

TEST(Simulation, GroundEffectLandingRequiresContact) {
  const RunResult r = runScenario(load("dryden_wind"), 1);
  ASSERT_EQ(r.outcome, "completed");
  EXPECT_GE(r.touchdown.t, 0.0);
  EXPECT_TRUE(r.landing_error.has_value());
  EXPECT_DOUBLE_EQ(r.final_position.z(), 0.0);
}

TEST(Simulation, CriticalBatteryLandsInPlace) {
  Scenario s = load("nominal");
  s.battery_start = 5.9;  // already critical, before a low-battery return can land on the pad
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

TEST(Simulation, AGyroThatFreezesInAGustDoesNotSendTheVehicleAway) {
  // The wind steps as a yaw or roll gyro sticks, so it sticks at the spike of the vehicle's reaction.
  for (const int axis : {0, 2})
    for (const int at : {76, 140}) {
      const std::string t = std::to_string(at);
      const Scenario s = Scenario::fromConfig(Config::parse("wind_changes = 7.5 180@" + t + "\ngyro_stuck = " + t + "-600\ngyro_stuck_axis = " + std::to_string(axis)));
      AgentSim a(s, 1);
      double worst = 0.0;
      while (a.step())
        if (a.time() > at + 0.6) worst = std::max(worst, (a.truth().p - a.navigation().state().p).norm());
      EXPECT_EQ(a.outcome(), "emergency_land") << "axis " << axis << " at " << t;
      EXPECT_LT(worst, 5.0) << "axis " << axis << " at " << t;
    }
}

TEST(Simulation, ACompassRuledOutBeforeAGyroFreezesStaysOut) {
  const Scenario s = Scenario::fromConfig(Config::parse("vo_outages = 110-290\nmag_disturbances = 135-250\nmag_disturbance = 0.45\ngyro_stuck = 140-340\n"));
  for (const std::uint64_t seed : {1u, 2u, 3u, 4u}) {
    const RunResult r = runScenario(s, seed);
    EXPECT_EQ(r.outcome, "emergency_land") << seed;
    ASSERT_NE(findEvent(r, "mag_isolated"), nullptr) << seed;
    EXPECT_LT(r.final_position.head<2>().norm(), 800.0) << seed;
  }
}

TEST(Simulation, AFrozenBarometerIsSetAsideBeforeItDragsTheHeightAway) {
  // Believed, it sinks the vehicle toward the ground and turns the spoofing test against a healthy GPS.
  Scenario s = load("nominal");
  s.baro_frozen = {{135.0, 250.0}};
  AgentSim a(s, 1);
  double worst = 0.0;
  while (a.step()) worst = std::max(worst, std::abs(a.truth().p.z() - a.navigation().state().p.z()));
  EXPECT_LT(worst, 3.0);
  EXPECT_EQ(a.outcome(), "completed");
  EXPECT_EQ(findEvent(a.result(), "gps_spoof_detected"), nullptr);
}

TEST(Simulation, AGpsThatTheSpoofingTestCannotJudgeIsReportedBeforeItLeadsFarOff) {
  // Without the camera the GPS-free reference drifts too much to expose the spoof, and the filter believes the GPS.
  Scenario s = load("nominal");
  for (const std::uint64_t seed : {1u, 2u, 3u, 4u}) EXPECT_EQ(findEvent(runScenario(s, seed), "gps_unchecked"), nullptr) << seed;
  s.gps_spoofs = {{110.0, 360.0}};
  s.gps_spoof_rate = 0.6;
  s.vo_outages = {{110.0, 290.0}};
  int misled = 0;  // flights that were far off and sure of themselves; on a lucky seed the spoof is found
  for (const std::uint64_t seed : {1u, 2u, 3u, 4u}) {
    AgentSim a(s, seed);
    bool far = false, silent = false;
    while (a.step()) {
      const NavFilter& nav = a.navigation();
      const double off = (a.truth().p - nav.state().p).head<2>().norm();
      if (off < 3.0 * s.nav_sigma_max || off < 3.0 * Mission::horizontalSigma(nav.cov().block<3, 3>(0, 0))) continue;
      far = true;
      silent = silent || a.status().gps_checked;
    }
    if (far) ++misled;
    EXPECT_FALSE(silent) << seed;
    EXPECT_EQ(far, findEvent(a.result(), "gps_unchecked") != nullptr) << seed;
  }
  EXPECT_GE(misled, 2);
}

TEST(Simulation, AGpsIsUncheckedWhereTheSpoofingTestCannotRun) {
  const auto checkedAt = [](const char* extra, double t) {
    AgentSim a(Scenario::fromConfig(Config::parse(extra)), 1);
    while (a.step() && a.time() < t) {
    }
    return a.status().gps_checked;
  };
  EXPECT_TRUE(checkedAt("", 30.0));
  EXPECT_FALSE(checkedAt("spoof_monitor = 0\n", 30.0));
  EXPECT_FALSE(checkedAt("gnss_pseudorange = 1\ngnss_tight = 1\n", 30.0));  // no position fix to compare
  // Without a compass the reference does not know its heading until the vehicle has moved.
  const char* no_compass = "mag_outages = 0-1200\ngps_velocity = 1\nbackup_yaw = 1\n";
  EXPECT_FALSE(checkedAt(no_compass, 1.0));
  EXPECT_TRUE(checkedAt(no_compass, 60.0));
}

TEST(Simulation, AbortedTakeoffLandsDirectlyOnThePad) {
  Scenario s = load("nominal");
  s.altitude = 6000.0;
  const auto r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "rth:battery_low");
  EXPECT_LT(r.end_time, 10.0);
  EXPECT_EQ(findEvent(r, "takeoff_complete"), nullptr);
}

TEST(Simulation, HighShipSurveyReturnsToTheMovingDeck) {
  Scenario s = load("ship_recovery");
  s.altitude = 600.0;
  s.duration = 3000.0;
  const auto r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "completed");
  EXPECT_TRUE(r.touchdown.on_deck);
  EXPECT_NE(findEvent(r, "transition_to_hover"), nullptr);
}

TEST(Simulation, HighVtolWithoutAWingDrainStartsItsSurvey) {
  Scenario s = load("vtol_survey");
  s.altitude = 600.0;
  s.survey_spacing = 500.0;  // three lanes so the survey fits the default battery
  ASSERT_LT(s.battery_drain_wing, 0.0);
  const auto r = runScenario(s, 1);
  EXPECT_NE(findEvent(r, "transition_to_wing"), nullptr);
  EXPECT_NE(findEvent(r, "waypoint"), nullptr);
  EXPECT_EQ(r.outcome, "completed");
}

TEST(Simulation, TerrainImpactEndsTheFlight) {
  Scenario s = load("vtol_survey");
  s.altitude = 200.0;
  s.elevation_step = 20.0;
  s.elevation_grid.assign(65 * 65, 0.0);
  std::fill(s.elevation_grid.begin() + 43 * 65, s.elevation_grid.end(), 300.0);
  const auto r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "crashed");
  EXPECT_NE(findEvent(r, "crashed"), nullptr);
  EXPECT_LT(r.end_time, s.duration);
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

TEST(Simulation, RepeatedTerrainHoldsReturnBeforeTheBatteryRunsLow) {
  Scenario s = load("nominal");
  s.altitude = 200.0;
  s.duration = 900.0;
  s.fence_radius = 2000.0;
  s.survey = {100, -100, 1200, 100};
  s.survey_spacing = 100.0;
  s.elevation_step = 40.0;
  for (int j = -32; j <= 32; ++j) {
    const double height = std::clamp(0.4 * (40.0 * j - 30.0), 0.0, 300.0);
    s.elevation_grid.insert(s.elevation_grid.end(), 65, height);
  }
  const auto r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "rth:safety_blocked");
  const auto* first = findEvent(r, "safety_override");
  const auto* rth = findEvent(r, "rth");
  ASSERT_NE(first, nullptr);
  ASSERT_NE(rth, nullptr);
  EXPECT_LT(rth->t - first->t, 25.0);
}

TEST(Simulation, WingStaysInHoverForAShortReturnHome) {
  Scenario s = load("vtol_survey");
  MissionInputs in;
  in.nav.p = Vec3(0, 0, -s.altitude);
  in.height_agl = s.altitude;
  // End the survey 155 m away, inside the hover gate. Holding the estimate
  // still here used to start and immediately cancel a transition on every tick.
  Mission returning(s);
  returning.setWaypoints({Vec3(155, 0, -s.altitude)});
  returning.tick(in);
  in.nav.p.x() = 155.0;
  for (int step = 1; step <= 50; ++step) {
    in.t = step / 10.0;
    returning.tick(in);
  }
  EXPECT_EQ(returning.activePath(), "Root > Mission > FlyHome");
  const auto& events = returning.events();
  EXPECT_EQ(std::count_if(events.begin(), events.end(), [](const auto& e) { return e.kind == "transition_started"; }), 0);
}

TEST(Simulation, SmallDeckUpdatesReuseTheReturnRoute) {
  Scenario s = load("ship_recovery");
  s.airframe = "multirotor";
  s.no_fly_zones = {{Vec2(250, 0), 50}};
  Mission mission(s);
  MissionInputs in;
  in.nav.p.z() = -s.altitude;
  in.height_agl = s.altitude;
  in.deck_valid = true;
  in.deck.velocity.y() = 1.0;
  mission.setWaypoints({Vec3(500, 0, -s.altitude)});
  mission.tick(in);
  in.nav.p.x() = 500.0;
  for (int step = 1; step <= 40; ++step) {
    in.deck.t = in.t = step / 10.0;
    in.deck.position.y() = in.t;
    mission.tick(in);
  }
  ASSERT_EQ(mission.activePath(), "Root > Mission > FlyHome");
  const auto& events = mission.events();
  const auto routes = std::count_if(events.begin(), events.end(), [](const auto& e) {
    return e.kind == "route" && e.t > 0.0;
  });
  EXPECT_EQ(routes, 1);
}

TEST(Simulation, AReassignedLaneInsideTheTurnDoesNotTrapASurveyWing) {
  Scenario s = load("vtol_survey");
  s.wing_speed = 30.0;
  Mission mission(s);
  MissionInputs in;
  in.nav.p.z() = -s.altitude;
  in.height_agl = s.altitude;
  mission.setWaypoints({Vec3(500, 0, -s.altitude)});
  mission.tick(in);
  in.t = 0.1;
  in.nav.v.x() = s.wing_speed;
  mission.tick(in);
  ASSERT_TRUE(mission.wingMode());

  // A new survey starts at the centre of the turn. Compare the same
  // position and heading on arrival and after a complete orbit.
  const double radius = s.wing_speed * s.wing_speed / s.wingLateral();
  mission.setWaypoints({Vec3(0, radius, -s.altitude), Vec3(500, radius, -s.altitude)});
  in.t = 0.2;
  mission.tick(in);
  EXPECT_GT(mission.accelCommand(in.nav).y(), 0.0);
  in.t += 2 * kPi * radius / s.wing_speed + 0.1;
  mission.tick(in);
  EXPECT_NEAR(mission.accelCommand(in.nav).y(), 0.0, 1e-8);
}

// The Monte Carlo batch runner: seeds on a thread pool match a one-thread run bit for bit.
TEST(Simulation, ThreadedSeedsMatchOneThreadExactly) {
  const Scenario s = load("gps_vo_loss");
  const auto runAll = [&](unsigned threads) {
    std::vector<std::string> out(6);
    parallelFor(out.size(), threads, [&](std::size_t i) {
      std::ostringstream telemetry;
      const RunResult r = runScenario(s, i + 1, &telemetry);
      telemetry << r.outcome << ' ' << r.end_time << ' ' << r.final_position.transpose() << ' ' << r.events.size();
      out[i] = telemetry.str();
    });
    return out;
  };
  const auto one = runAll(1);
  EXPECT_EQ(runAll(6), one);
  EXPECT_NE(one[0], one[1]);  // and the seeds really differ
}

// Sim checkpoints: a copy taken mid-flight flies on exactly as the original, whatever it carries
// (behavior tree mid-sequence, plug-in skill, ship, terrain navigator, spoofing reference filter,
// map camera, search camera and tracker).
TEST(Simulation, ACopiedRunFliesOnExactlyAsTheOriginal) {
  const char* names[] = {"link_loss", "ship_recovery", "skill_orbit", "terrain_nav", "gps_spoof", "map_nav", "sar_search", "vtol_survey",
                         "gyro_drift_redundant", "unmapped_buildings"};
  parallelFor(std::size(names), 8, [&](std::size_t k) {
    const char* name = names[k];
    AgentSim original(load(name), 3);
    std::vector<std::unique_ptr<AgentSim>> copies;
    for (const double at : {40.0, 150.0}) {
      while (original.time() < at && original.step()) {
      }
      copies.push_back(std::make_unique<AgentSim>(original));
    }
    while (original.step()) {
    }
    const RunResult want = original.result();
    for (auto& copy : copies) {
      while (copy->step()) {
      }
      const RunResult got = copy->result();
      EXPECT_EQ(got.outcome, want.outcome) << name;
      EXPECT_EQ(got.end_time, want.end_time) << name;
      EXPECT_EQ(got.final_position, want.final_position) << name;
      EXPECT_EQ(copy->navigation().cov(), original.navigation().cov()) << name;
      ASSERT_EQ(got.events.size(), want.events.size()) << name;
      for (std::size_t i = 0; i < want.events.size(); ++i) {
        EXPECT_EQ(got.events[i].t, want.events[i].t) << name;
        EXPECT_EQ(got.events[i].detail, want.events[i].detail) << name;
      }
    }
  });
}

namespace {

// Flies a ground-station style plan until it holds at the last waypoint, a few seconds on.
std::unique_ptr<AgentSim> holdingAtLastWaypoint() {
  Config c;
  c.set("waypoints=60 0 25, 60 60 30");
  c.set("mission_end=hold");
  c.set("duration=400");
  auto sim = std::make_unique<AgentSim>(Scenario::fromConfig(c), 3);
  auto holding = [&] {
    const auto& e = sim->mission().events();
    return std::any_of(e.begin(), e.end(), [](const Event& ev) { return ev.kind == "holding"; });
  };
  while (!holding() && sim->step()) {
  }
  const double until = sim->time() + 5.0;
  while (sim->time() < until && sim->step()) {
  }
  return sim;
}

}  // namespace

TEST(Simulation, AWaypointPlanHoldsAtItsEndUntilTheOperatorCallsItHome) {
  auto sim = holdingAtLastWaypoint();
  EXPECT_FALSE(sim->done());
  EXPECT_LT((sim->truth().p - Vec3(60, 60, -30)).norm(), 3.0);
  sim->mission().commandReturn();
  while (sim->step()) {
  }
  EXPECT_EQ(sim->outcome(), "rth:operator");
  EXPECT_LT(sim->truth().p.head<2>().norm(), 3.0);
}

TEST(Simulation, AnOperatorLandCommandLandsWhereTheVehicleIs) {
  auto sim = holdingAtLastWaypoint();
  sim->mission().commandLand();
  while (sim->step()) {
  }
  EXPECT_EQ(sim->outcome(), "landed");
  EXPECT_LT((sim->truth().p.head<2>() - Vec2(60, 60)).norm(), 3.0);
}

TEST(Simulation, WaypointKeysAreCheckedLikeAnyOther) {
  auto bad = [](const std::string& line) {
    Config c;
    c.set(line);
    EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error) << line;
  };
  bad("waypoints=60 0");
  bad("waypoints=60 0 -5");
  bad("mission_end=loiter");
  Config c;
  c.set("waypoints=60 0 25");
  c.set("agents=2");
  EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error);
}

TEST(NavChannels, WithEveryImuFrozenTheDroneStillLandsInPlace) {
  Scenario s = load("imu_fault_redundant");
  s.faulty_channels = 3;
  const RunResult r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "emergency_land");
  EXPECT_EQ(findEvent(r, "nav_channel_switch"), nullptr);
}

TEST(NavChannels, AFaultTheChannelsShareMovesNothing) {
  for (const char* name : {"gps_glitch", "gps_spoof", "mag_disturbance"}) {
    Scenario s = load(name);
    s.nav_channels = 3;
    const RunResult r = runScenario(s, 1);
    EXPECT_EQ(r.outcome, "completed") << name;
    EXPECT_EQ(findEvent(r, "nav_channel_switch"), nullptr) << name;
  }
}

TEST(NavChannels, SparesLeaveAHealthyFlightUnchanged) {
  // Their sensors draw from streams of their own, so the channel flown on sees the same flight.
  Scenario s = load("nominal");
  AgentSim one(s, 1);
  s.nav_channels = 3;
  AgentSim three(s, 1);
  while (one.step()) ASSERT_TRUE(three.step());
  EXPECT_EQ(one.truth().p, three.truth().p);
  EXPECT_EQ(one.navigation().cov(), three.navigation().cov());
}

TEST(ImuErrors, MakeTheFilterOverconfidentUntilItsNoiseIsInflated) {
  // The mean NEES of the position over a few flights: 3 is honest, and real logs give 5 and up at
  // the datasheet's noise (docs/REFERENCE.md, Real flight data).
  Scenario s = load("imu_realistic");
  const auto nees = [&s] {
    double sum = 0.0;
    long n = 0;
    for (int seed = 1; seed <= 4; ++seed) {
      AgentSim sim(s, seed);
      while (sim.step()) {
        const Vec3 e = sim.truth().p - sim.navigation().state().p;
        sum += e.dot(sim.navigation().cov().topLeftCorner<3, 3>().inverse() * e);
        ++n;
      }
    }
    return sum / static_cast<double>(n);
  };
  EXPECT_LT(nees(), 6.0);
  s.imu_noise_scale = 1.0;
  EXPECT_GT(nees(), 12.0);
}

TEST(ImuErrors, EveryChannelsImuHasItsOwn) {
  Scenario s = load("imu_fault_redundant");
  useMems(s.sensors);
  s.imu_noise_scale = 16.0;
  const RunResult r = runScenario(s, 1);
  EXPECT_EQ(r.outcome, "completed");
  EXPECT_NE(findEvent(r, "nav_channel_switch"), nullptr);
}

namespace {
double worstNavError(Scenario s, int seed) {
  AgentSim sim(std::move(s), seed);
  double worst = 0.0;
  while (sim.step()) worst = std::max(worst, (sim.truth().p - sim.navigation().state().p).norm());
  return worst;
}
}  // namespace

TEST(BackupYaw, KeepsTheRouteWithABadCompassOrNone) {
  for (const char* name : {"compass_offset", "no_compass"}) {
    Scenario s = load(name);
    EXPECT_LT(worstNavError(s, 1), 5.0) << name;
    s.nav_channels = 3;
    EXPECT_LT(worstNavError(s, 1), 5.0) << name << " with spares";
    s.nav_channels = 1;
    s.backup_yaw = false;
    double worst = 0.0;  // on some seeds the turns after take-off find the heading anyway
    for (int seed = 1; seed <= 6; ++seed) worst = std::max(worst, worstNavError(s, seed));
    EXPECT_GT(worst, 50.0) << name;
  }
}

TEST(Simulation, CoarseRangesAreNotTakenForASpoofer) {
  // The spoofing test has to know how good each fix is: with 5 m ranges it is far worse than spec.gps_sigma_h.
  for (const std::uint64_t seed : {1u, 2u, 3u}) {
    const std::string coarse = "gnss_pseudorange = 1\ngnss_range_sigma = 5\nduration = 60\n";
    EXPECT_EQ(findEvent(runScenario(Scenario::fromConfig(Config::parse(coarse)), seed), "gps_spoof_detected"), nullptr) << seed;
    const RunResult spoofed = runScenario(Scenario::fromConfig(Config::parse(coarse + "gps_spoofs = 20-60\ngps_spoof_rate = 2\n")), seed);
    EXPECT_TRUE(findEvent(spoofed, "gps_spoof_detected") || findEvent(spoofed, "gps_rejected")) << seed;
  }
}

TEST(BackupYaw, LeavesAGoodCompassAlone) {
  Scenario s = load("nominal");
  s.gps_velocity = true;
  AgentSim without(s, 1);
  s.backup_yaw = true;
  AgentSim with(s, 1);
  while (without.step()) ASSERT_TRUE(with.step());
  EXPECT_EQ(without.truth().p, with.truth().p);
  EXPECT_EQ(without.navigation().cov(), with.navigation().cov());
}

TEST(BackupYaw, SpoofedGpsIsStillFoundOut) {
  // Handing over again and again would keep restarting the GPS-free solution that the test needs.
  for (const char* compass : {"good", "off", "dead"}) {
    Scenario s = load("gps_spoof");
    s.gps_velocity = s.backup_yaw = true;
    if (compass == std::string("off")) s.mag_disturbances = {{0.0, 1200.0}};
    if (compass == std::string("dead")) s.mag_outages = {{0.0, 1200.0}};
    s.mag_disturbance = 0.1;
    for (int seed = 1; seed <= 4; ++seed) {
      const RunResult r = runScenario(s, seed);
      const Event* found = findEvent(r, "gps_spoof_detected");
      ASSERT_NE(found, nullptr) << compass << " compass, seed " << seed;
      EXPECT_GT(found->t, 120.0) << compass << " compass, seed " << seed;
      EXPECT_LT(found->t, 165.0) << compass << " compass, seed " << seed;
    }
  }
}

TEST(BackupYaw, AHandoverRightAfterAGpsOutageDoesNotSendTheDroneHome) {
  Scenario s = load("compass_offset");
  s.mag_disturbance = 0.1;
  s.mag_disturbances = {{195.0, 1200.0}};
  s.gps_outages = {{60.0, 200.0}};
  for (int seed = 1; seed <= 4; ++seed) {
    const RunResult r = runScenario(s, seed);
    EXPECT_EQ(r.outcome, "completed") << seed;
    EXPECT_NE(findEvent(r, "yaw_backup"), nullptr) << seed;
  }
}

TEST(BackupYaw, ACompassThatComesBackIsUsed) {
  Scenario s = load("no_compass");
  s.mag_outages = {{0.0, 4.0}};  // back while the drone still flies on a guess, which it contradicts
  for (int seed = 1; seed <= 20; ++seed) {
    EXPECT_LT(worstNavError(s, seed), 5.0) << seed;
    const RunResult r = runScenario(s, seed);
    const Event* backup = findEvent(r, "yaw_backup");  // only a heading found before the compass came back
    EXPECT_TRUE(backup == nullptr || backup->t < 4.0) << seed;
  }
}

TEST(BackupYaw, NeedsGpsVelocity) {
  Config c;
  c.set("backup_yaw=1");
  EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error);
  c.set("gps_velocity=1");
  EXPECT_TRUE(Scenario::fromConfig(c).backup_yaw);
  c.set("gnss_pseudorange=1");
  c.set("gnss_tight=1");
  EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error);
}

TEST(ExternalNavigation, RejectsBadPosesAndStopsOnStaleTracking) {
  AgentSim flight(Scenario{}, 1);
  NavState pose;
  pose.p.x() = 4.;
  EXPECT_THROW(flight.externalEstimate(.01, pose, 1., true), std::invalid_argument);
  EXPECT_THROW(flight.externalEstimate(0., pose, -1., true), std::invalid_argument);
  EXPECT_THROW(flight.externalEstimate(0., pose, 1., false), std::invalid_argument);
  flight.externalEstimate(0., pose, .4, true);
  EXPECT_THROW(flight.externalEstimate(0., pose, 1., true), std::invalid_argument);
  while (flight.time() < .25) ASSERT_TRUE(flight.step());
  EXPECT_DOUBLE_EQ(flight.navigation().state().p.x(), 4.);
  EXPECT_NEAR(flight.navigation().cov()(0, 0), .16, 1e-8);
  flight.externalEstimate(flight.time(), NavState{}, .2, false);
  while (flight.step()) ASSERT_LT(flight.time(), .55);
  EXPECT_EQ(flight.outcome(), "external_timeout");
}

TEST(IndoorNavigation, AnchorFailureAndSurveyValidation) {
  Config c;
  c.set("uwb_anchors=1 0 2");
  c.set("uwb_failed=2");
  EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error);
  c.set("uwb_failed=1");
  c.set("uwb_survey_sigma=0.1");
  c.set("duration=5");
  const auto r = runScenario(Scenario::fromConfig(c), 1);
  EXPECT_GT(r.uwb.attempted, 0);
  EXPECT_EQ(r.uwb.attempted, r.uwb.dropped);
  EXPECT_EQ(r.uwb.fused, 0);
}
