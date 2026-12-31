#include <gtest/gtest.h>

#include <algorithm>
#include <chrono>

#include "kestrel/live.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/trajectory.hpp"

using namespace kestrel;

TEST(MinSnap, ALongSurveyTakesTimeInProportion) {
  // It is computed in the control loop. Solved in one piece, four times the lanes took some sixty times as long.
  const auto seconds = [](int lanes) {
    std::vector<Vec3> pts;
    for (int i = 0; i < lanes; ++i) {
      pts.emplace_back(i % 2 ? 600 : 0, 60 * i, -40);
      pts.emplace_back(i % 2 ? 0 : 600, 60 * i, -40);
    }
    const auto began = std::chrono::steady_clock::now();
    const MinSnapTrajectory traj(pts, Vec3::Zero(), 10.0, 2.0);
    EXPECT_LT((traj.at(traj.timeAt(pts.size() - 1)).p - pts.back()).norm(), 1e-6);
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - began).count();
  };
  const double few = std::min({seconds(8), seconds(8), seconds(8)});
  EXPECT_LT(seconds(32), 16.0 * few);
}

TEST(MinSnap, PassesEveryWaypointAndStopsAtSharpCornersAndTheEnd) {
  // A lawnmower: two long lanes and a short crossover, starting already moving.
  const std::vector<Vec3> pts{Vec3(0, 0, -40), Vec3(300, 0, -40), Vec3(300, 60, -40), Vec3(0, 60, -40)};
  const Vec3 v0(2.0, 0.0, 0.0);
  const MinSnapTrajectory traj(pts, v0, 10.0, 2.0);
  for (std::size_t i = 0; i < pts.size(); ++i) EXPECT_LT((traj.at(traj.timeAt(i)).p - pts[i]).norm(), 1e-6) << i;
  EXPECT_LT((traj.at(traj.duration()).v).norm(), 1e-6);
  EXPECT_LT((traj.at(traj.duration()).a).norm(), 1e-6);
  EXPECT_LT((traj.at(0.0).v - v0).norm(), 1.0);  // v0 / the time stretch, if any
  double v_max = 0.0, a_max = 0.0;
  for (double t = 0.0; t <= traj.duration(); t += 0.01) {
    v_max = std::max(v_max, static_cast<double>(traj.at(t).v.norm()));
    a_max = std::max(a_max, static_cast<double>(traj.at(t).a.norm()));
  }
  EXPECT_LE(v_max, 11.0 * 1.01);
  EXPECT_LE(a_max, 2.2 * 1.01);
  EXPECT_GT(v_max, 8.0);  // not stretched needlessly
  for (std::size_t i = 1; i + 1 < pts.size(); ++i) EXPECT_LT(traj.at(traj.timeAt(i)).v.norm(), 1e-6);  // 90 degrees: from rest
  // Taken from rest, each straight leg stays on its line: no swing outside the lanes.
  for (double t = 0.0; t <= traj.duration(); t += 0.1) {
    const Vec3 p = traj.at(t).p;
    EXPECT_GT(p.x(), -1.0);
    EXPECT_LT(p.x(), 301.0);
    EXPECT_GT(p.y(), -0.5);
    EXPECT_LT(p.y(), 60.5);
  }
}

TEST(MinSnap, FliesThroughGentleCornersWithoutKinks) {
  const std::vector<Vec3> pts{Vec3(0, 0, -40), Vec3(150, 20, -40), Vec3(300, 0, -40), Vec3(450, 30, -40)};
  const MinSnapTrajectory traj(pts, Vec3::Zero(), 10.0, 2.0);
  for (std::size_t i = 1; i + 1 < pts.size(); ++i) {
    const double t = traj.timeAt(i);
    EXPECT_LT((traj.at(t).p - pts[i]).norm(), 1e-6);
    EXPECT_GT(traj.at(t).v.norm(), 5.0);  // through, at speed
    EXPECT_LT((traj.at(t - 1e-6).v - traj.at(t + 1e-6).v).norm(), 1e-3);  // velocity and acceleration continuous
    EXPECT_LT((traj.at(t - 1e-6).a - traj.at(t + 1e-6).a).norm(), 1e-3);
  }
  double a_max = 0.0;
  for (double t = 0.0; t <= traj.duration(); t += 0.01) a_max = std::max(a_max, static_cast<double>(traj.at(t).a.norm()));
  EXPECT_LE(a_max, 2.2 * 1.01);
}

TEST(MinSnap, PassesRepeatedPointsTogether) {
  // Rows with no length: both ends of each are the same point, or nearly.
  const std::vector<Vec3> pts{Vec3(0, 0, -40), Vec3(100, 0, -40), Vec3(100, 0, -40), Vec3(100, 30, -40), Vec3(100.2, 30, -40), Vec3(0, 30, -40)};
  const MinSnapTrajectory traj(pts, Vec3::Zero(), 10.0, 2.0);
  for (std::size_t i = 0; i < pts.size(); ++i) EXPECT_LT((traj.at(traj.timeAt(i)).p - pts[i]).norm(), 0.21) << i;
  EXPECT_EQ(traj.timeAt(1), traj.timeAt(2));
  EXPECT_LT(traj.at(traj.timeAt(2)).v.norm(), 1e-6);  // still a sharp corner, taken from rest
}

TEST(MinSnap, RejectsDegenerateInput) {
  EXPECT_THROW(MinSnapTrajectory({Vec3::Zero()}, Vec3::Zero(), 10.0, 2.0), std::invalid_argument);
  EXPECT_THROW(MinSnapTrajectory({Vec3::Zero(), Vec3(0.1, 0, 0)}, Vec3::Zero(), 10.0, 2.0), std::invalid_argument);
}

namespace {

// Legs of `length` m from the pad, turning by `turns` degrees between them, at 40 m.
Scenario legs(double length, const std::vector<double>& turns) {
  Scenario s = Scenario::fromConfig(Config::load(std::string(KESTREL_SCENARIO_DIR) + "/corridor_survey.cfg"));
  s.survey_until = 0.0;
  s.waypoints.clear();
  Vec3 at(0.0, 0.0, -s.altitude);
  double heading = 0.0;
  for (const double turn : turns) {
    at += length * Vec3(std::cos(heading), std::sin(heading), 0.0);
    s.waypoints.push_back(at);
    heading += turn * kPi / 180.0;
  }
  return s;
}

struct Flown {
  double seconds = 0.0;  // from the first waypoint to the last
  double rms = 0.0, worst = 0.0;  // m between the true position and the nearest leg on the way
};

Flown fly(const Scenario& s, std::uint64_t seed) {
  AgentSim sim(s, seed);
  Flown out;
  double from = -1.0, sum = 0.0;
  int n = 0;
  while (sim.step() && sim.mission().nextWaypoint() < s.waypoints.size()) {
    if (sim.mission().nextWaypoint() == 0) continue;
    if (from < 0.0) from = sim.time();
    double off = 1e9;
    for (std::size_t i = 0; i < s.waypoints.size(); ++i) {
      const Vec2 a = i > 0 ? Vec2(s.waypoints[i - 1].head<2>()) : Vec2(Vec2::Zero()), leg = s.waypoints[i].head<2>() - a, p = sim.truth().p.head<2>() - a;
      off = std::min(off, static_cast<double>((p - std::clamp(p.dot(leg) / leg.squaredNorm(), 0.0, 1.0) * leg).norm()));
    }
    sum += off * off;
    out.worst = std::max(out.worst, off);
    ++n;
  }
  EXPECT_EQ(sim.mission().nextWaypoint(), s.waypoints.size());
  out.seconds = sim.time() - from;
  out.rms = std::sqrt(sum / std::max(n, 1));
  return out;
}

// A mission in the air on its first leg.
Mission underway(const Scenario& s, MissionInputs& in) {
  Mission mission(s);
  in.nav.p = Vec3(0.0, 0.0, -s.altitude);
  in.height_agl = s.altitude;
  in.pos_cov = Mat3::Identity() * 0.1;
  mission.tick(in);
  in.t = 0.1;
  mission.tick(in);
  return mission;
}

}  // namespace

TEST(MinSnap, FliesASurveyWhoseRowsHaveNoLength) {
  Config config = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/nominal.cfg");
  for (const char* line : {"trajectory = minsnap", "survey = 60 0 60 80", "survey_spacing = 40"}) config.set(line);
  AgentSim sim(Scenario::fromConfig(config), 1);
  while (sim.step()) {}
  EXPECT_EQ(sim.outcome(), "completed");
  EXPECT_EQ(sim.mission().nextWaypoint(), 6u);
}

TEST(MinSnap, PlansAfreshAfterItWasSteeredAway) {
  Scenario s = legs(60.0, {90, 0, 0});
  s.trajectory = "minsnap";
  MissionInputs in;
  Mission mission = underway(s, in);
  mission.steer({true, Vec3(-80.0, -80.0, -s.altitude), Vec3::Zero(), true});
  in.t = 5.0;
  mission.tick(in);
  in.nav.p = Vec3(-80.0, -80.0, -s.altitude);
  mission.release();
  in.t = 60.0;
  mission.tick(in);
  EXPECT_LT((mission.guidance().target - in.nav.p).norm(), 1.0);  // from here, not back to where it was left
}

TEST(MinSnap, FliesLegsRoundABuildingInstead) {
  Config config = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/nominal.cfg");
  for (const char* line : {"trajectory = minsnap", "survey = 100 -60 240 60", "survey_spacing = 120", "altitude = 30",
                           "buildings = 0 60 4 150 -80 170 -80 170 -45 150 -45"})
    config.set(line);
  AgentSim sim(Scenario::fromConfig(config), 1);
  while (sim.step()) {}
  EXPECT_EQ(sim.outcome(), "completed");
}

TEST(FlyThrough, KeepsItsSpeedThroughGentleBends) {
  Scenario s = legs(45.0, {20, 25, -30, -20, 30, 0});
  const Flown through = fly(s, 3);
  s.trajectory = "waypoints";
  const Flown stops = fly(s, 3);
  EXPECT_LT(through.seconds, 0.85 * stops.seconds);
  EXPECT_LT(through.worst, 2.0);
}

TEST(FlyThrough, HoldsTheLineOfLegsBetweenSharpCornersInTheSameTime) {
  Scenario s = legs(60.0, {90, 90, -90, -90, 135, 0});
  const Flown line = fly(s, 3);
  s.trajectory = "waypoints";
  const Flown pursuit = fly(s, 3);
  EXPECT_LT(line.rms, 0.7 * pursuit.rms);
  EXPECT_LT(line.seconds, 1.03 * pursuit.seconds);
}

TEST(FlyThrough, SlowsToWhatTheCornersAheadAllow) {
  MissionInputs in;
  const auto pass = [&](const Scenario& s) { return underway(s, in = {}).guidance().pass; };
  EXPECT_DOUBLE_EQ(pass(legs(60.0, {0, 0, 0, 0})), 10.0);  // straight on: at cruise
  const double gentle = pass(legs(60.0, {30, 0, 0, 0})), sharp = pass(legs(60.0, {90, 0, 0, 0}));
  EXPECT_GT(gentle, 5.0);
  EXPECT_LT(sharp, 2.5);
  EXPECT_LT(pass(legs(3.0, {0, 30, 0, 0, 0})), 0.9 * gentle);  // the turn has to fit the leg (the first point is too near to fly to)
  EXPECT_LT(pass(legs(5.0, {0, 180, 0, 0})), 7.0);          // in time to brake for the corner after it
  Scenario last = legs(60.0, {0});
  last.mission_end = "hold";
  EXPECT_DOUBLE_EQ(pass(last), 0.0);
  Scenario climb = legs(60.0, {0, 0, 0});
  climb.waypoints[0].z() -= 10.0;
  EXPECT_DOUBLE_EQ(pass(climb), 0.0);  // there may be height left to gain at the point
}

TEST(FlyThrough, CommandsStayWithinTheLimitsFromAnyState) {
  MissionInputs in;
  const Mission mission = underway(legs(20.0, {90, -135, 30, 0}), in);
  ASSERT_GE(mission.guidance().pass, 0.0);
  Rng rng(5);
  for (int i = 0; i < 2000; ++i) {
    NavState nav;
    nav.p = Vec3(rng.normal(60.0), rng.normal(60.0), -40.0 + rng.normal(20.0));
    nav.v = Vec3(rng.normal(12.0), rng.normal(12.0), rng.normal(4.0));
    const Vec3 a = mission.accelCommand(nav, 0.1);
    ASSERT_TRUE(a.allFinite());
    ASSERT_LE(a.head<2>().norm(), 4.0 + 1e-9);
    ASSERT_LE(std::abs(a.z()), 3.0 + 1e-9);
  }
}

TEST(FlyThrough, FliesPlainLegsOnceAZoneAppearsAndIsRefusedWhereItIsNotSupported) {
  Scenario s = legs(60.0, {20, 20, 0});
  MissionInputs in;
  Mission mission = underway(s, in);
  ASSERT_GE(mission.guidance().pass, 0.0);
  Zone zone;
  zone.center = Vec2(500.0, 0.0);
  zone.radius = 20.0;
  s.no_fly_zones.push_back(zone);
  mission.updateScenario(s);
  in.t = 0.2;
  mission.tick(in);
  EXPECT_LT(mission.guidance().pass, 0.0);  // legs are routed around zones

  for (const char* refused : {"airframe=vtol", "agents=3"}) {
    Config c = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/nominal.cfg");
    c.set("trajectory=flythrough");
    c.set(refused);
    EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error) << refused;
  }
}

TEST(FlyThrough, APlanReplacedInTheAirStartsWhereTheDroneIs) {
  Scenario s = legs(60.0, {90, 0, 0});
  MissionInputs in;
  Mission mission = underway(s, in);
  in.nav.p = s.waypoints[0] + Vec3(0.0, 30.0, 0.0);  // half way along the second leg
  mission.setWaypoints({s.waypoints[1], s.waypoints[2]}, {1, 1});
  in.t = 0.2;
  mission.tick(in);  // the plan above was set before this position was known
  const Vec3 next(200.0, 30.0, -s.altitude);
  mission.setWaypoints({next, s.waypoints[2]}, {1, 1});  // somewhere else: from here
  in.t = 0.3;
  mission.tick(in);
  EXPECT_LT((mission.guidance().origin - in.nav.p).norm(), 1e-9);
  const Vec3 start = mission.guidance().origin;
  in.nav.p.x() += 20.0;
  in.t = 0.4;
  mission.tick(in);
  mission.setWaypoints({next, s.waypoints[1], s.waypoints[2]}, {1, 1, 1});  // more after the same target: the same leg
  in.t = 0.5;
  mission.tick(in);
  EXPECT_EQ(mission.guidance().origin, start);
}

TEST(FlyThrough, IsTheDefaultOfOneMultirotorOnASurveyOnly) {
  const auto trajectory = [](const std::string& line) {
    Config c = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/nominal.cfg");
    if (!line.empty()) c.set(line);
    return Scenario::fromConfig(c).trajectory;
  };
  EXPECT_EQ(trajectory(""), "flythrough");
  EXPECT_EQ(trajectory("trajectory=waypoints"), "waypoints");
  EXPECT_EQ(trajectory("airframe=vtol"), "waypoints");  // these would be refused
  EXPECT_EQ(trajectory("agents=3"), "waypoints");
}

// The live station auctions even a single drone its lanes, and replaces the plan as each one is won.
TEST(FlyThrough, LosesNoTimeOnASurveyThatIsAuctionedLaneByLane) {
  const auto seconds = [](const std::string& trajectory) {
    LiveSession live("name = auctioned\ntrajectory = " + trajectory + "\n", 1);
    while (live.world().result().lanes_done < 6 && !live.finished()) live.advance(0.5);
    return live.time();
  };
  const double through = seconds("flythrough"), stops = seconds("waypoints");
  EXPECT_LT(through, 1.02 * stops) << stops;
}
