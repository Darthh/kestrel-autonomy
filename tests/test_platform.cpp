#include <gtest/gtest.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <set>
#include <string>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/platform.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/swarm.hpp"
#include "kestrel/terrain.hpp"

using namespace kestrel;

namespace {

Platform make(const std::string& kind, double speed, std::vector<Vec3> route) {
  Platform p;
  p.kind = kind;
  p.type = *platformKind(kind);
  p.side = "red";
  p.speed = speed;
  p.route = std::move(route);
  p.p = p.route.front();
  if (p.route.size() > 1) p.heading = std::atan2(p.route[1].y() - p.route[0].y(), p.route[1].x() - p.route[0].x());  // as parsed
  return p;
}

void drive(Platform& p, double seconds, const Terrain& terrain) {
  for (int k = 0; k < static_cast<int>(std::lround(seconds / 0.01)); ++k) p.step(0.01, terrain);
}

Scenario parse(std::vector<std::string> kvs) {
  Config c;
  for (const auto& kv : kvs) c.set(kv);
  return Scenario::fromConfig(c);
}

// A 65 x 65 elevation grid, 10 m apart, flat but for a 200 m ridge from 150 to 250 m east.
std::vector<std::string> ridge() {
  std::string grid = "elevation_grid=";
  for (int j = 0; j < 65; ++j) {
    for (int i = 0; i < 65; ++i) grid += (i >= 47 && i <= 57 ? "200 " : "0 ");
  }
  return {"elevation_step=10", grid};
}

}  // namespace

TEST(Platform, DrivesItsRouteThroughCornersAndHoldsAtTheEnd) {
  const Terrain flat;
  Platform tank = make("tank", 10.0, {Vec3(0, 0, 0), Vec3(100, 0, 0), Vec3(100, 50, 0)});
  drive(tank, 5.0, flat);
  EXPECT_NEAR(tank.p.x(), 50.0, 1e-6);
  EXPECT_NEAR(tank.v.x(), 10.0, 1e-6);
  EXPECT_NEAR(tank.heading, 0.0, 1e-9);
  tank.step(6.0, flat);  // a long step carries the distance left past the corner
  EXPECT_NEAR(tank.p.x(), 100.0, 1e-6);
  EXPECT_NEAR(tank.p.y(), 10.0, 1e-6);
  drive(tank, 10.0, flat);
  EXPECT_TRUE(tank.p.isApprox(Vec3(100, 50, 0)));
  EXPECT_EQ(tank.v.norm(), 0.0);
  EXPECT_NEAR(tank.heading, kPi / 2, 1e-9);  // still facing east, the way it last drove
}

TEST(Platform, AGroundPlatformKeepsToTheTerrainAndSlowsUphill) {
  // Rising 0.3 m per metre north: full speed east along the slope, 1 - 0.75 * 0.3 / 0.6 of it north.
  std::vector<double> grid(65 * 65);
  for (int j = 0; j < 65; ++j) {
    for (int i = 0; i < 65; ++i) grid[static_cast<std::size_t>(j * 65 + i)] = 0.3 * 10.0 * (j - 32);
  }
  const Terrain ramp(0.0, 0, grid, 10.0);
  Platform east = make("apc", 10.0, {Vec3(0, 0, 0), Vec3(0, 200, 0)});
  Platform north = make("apc", 10.0, {Vec3(0, 0, 0), Vec3(200, 0, 0)});
  drive(east, 4.0, ramp);
  drive(north, 4.0, ramp);
  EXPECT_NEAR(east.p.y(), 40.0, 1e-6);
  EXPECT_NEAR(north.p.x(), 0.625 * 40.0, 1e-3);
  EXPECT_NEAR(north.p.z(), -0.3 * north.p.x(), 1e-6);
  EXPECT_NEAR(north.v.z(), -0.3 * north.v.x(), 1e-6);  // climbing with the road, no jump on the first step
}

TEST(Platform, AnAircraftFliesAtItsSpeedAndClimbsAtItsClimbRate) {
  const Terrain hills(50.0, 7);  // not followed in the air
  Platform jet = make("jet", 100.0, {Vec3(0, 0, -100), Vec3(0, 1000, -300)});
  drive(jet, 2.0, hills);
  EXPECT_NEAR(jet.p.y(), 200.0, 1e-6);
  EXPECT_NEAR(jet.p.z(), -100.0 - 2.0 * platformKind("jet")->max_climb, 1e-6);  // climbing at its limit
  drive(jet, 3.0, hills);
  EXPECT_TRUE(jet.p.isApprox(Vec3(0, 500, -300), 1e-9));  // level at the new height
  EXPECT_FALSE(platformKind("submarine"));
  EXPECT_TRUE(platformKind("helo")->air);
  EXPECT_EQ(platformKind("sam")->dis[3], 28);
}

TEST(Platform, AnAircraftTurnsNoFasterThanItsBankAllowsAndFliesByItsRoutePoints) {
  // East 6 km, then north: at most g tan(60 deg) / 150 rad/s, a turn radius of about 1.3 km.
  const Terrain flat;
  const Vec3 corner(0, 6000, -300), end(6000, 6000, -300);
  Platform jet = make("jet", 150.0, {Vec3(0, 0, -300), corner, end});
  const double rate = kGravity * std::tan(platformKind("jet")->max_bank) / 150.0, radius = 150.0 / rate;
  double nearest_corner = 1e9, worst_rate = 0.0;
  for (int k = 0; k < 6000; ++k) {  // 60 s
    const double was = jet.heading;
    jet.step(0.01, flat);
    worst_rate = std::max(worst_rate, std::abs(wrapPi(jet.heading - was)) / 0.01);
    nearest_corner = std::min(nearest_corner, (jet.p - corner).norm());
  }
  EXPECT_LE(worst_rate, rate * (1.0 + 1e-9));
  EXPECT_GT(nearest_corner, 0.25 * radius);  // it turned inside the corner, not over it
  EXPECT_LT(nearest_corner, radius);
  const Vec3 to = end - jet.p;
  EXPECT_NEAR(jet.heading, std::atan2(to.y(), to.x()), 0.01);  // turned onto the last point
  EXPECT_NEAR(jet.v.norm(), 150.0, 1e-6);
  for (int k = 0; k < 20000; ++k) jet.step(0.01, flat);  // past it: an aeroplane circles its last point
  for (int k = 0; k < 6000; ++k) {
    jet.step(0.01, flat);
    ASSERT_LT((jet.p - end).norm(), 2.0 * radius + 1.0);
  }
}

TEST(Platform, AHelicopterHoversAtTheEndAndALoopedRouteGoesRound) {
  const Terrain flat;
  Platform helo = make("helo", 40.0, {Vec3(0, 0, -60), Vec3(0, 600, -60)});
  drive(helo, 30.0, flat);
  EXPECT_TRUE(helo.p.isApprox(Vec3(0, 600, -60), 1e-9));
  EXPECT_EQ(helo.v.norm(), 0.0);
  Platform patrol = make("helo", 40.0, {Vec3(0, 0, -60), Vec3(0, 600, -60)});
  patrol.loop = true;
  const double radius = 40.0 * 40.0 / (kGravity * std::tan(platformKind("helo")->max_bank));  // about 280 m
  int laps = 0;
  std::size_t was = patrol.next;
  for (int k = 0; k < 18000; ++k) {  // three minutes
    patrol.step(0.01, flat);
    if (patrol.next == 1 && was == 0) ++laps;
    was = patrol.next;
    ASSERT_LT(std::abs(patrol.p.x()), 2.2 * radius);  // a racetrack about the line, turning at each end, never wandering off
  }
  EXPECT_GE(laps, 2);
  EXPECT_NEAR(patrol.v.norm(), 40.0, 1e-6);
  Platform tank = make("tank", 10.0, {Vec3(0, 0, 0), Vec3(0, 100, 0)});
  tank.loop = true;
  drive(tank, 15.0, flat);  // there and back, then out again
  EXPECT_NEAR(tank.p.y(), 50.0, 1e-6);
  Platform stuck = make("tank", 10.0, {Vec3(5, 5, 0), Vec3(5, 5, 0)});
  stuck.loop = true;
  stuck.step(1.0, flat);  // a looped route of no length ends the step instead of spinning
  EXPECT_TRUE(stuck.p.isApprox(Vec3(5, 5, 0)));
}

TEST(Scenario, PlatformsParseAndBadOnesAreRefused) {
  const Scenario s = parse({"agents=2", "platforms=tank red 5 100 0 200 0, sam blue 0 50 50, helo neutral 30 0 0 80 100 100 120"});
  ASSERT_EQ(s.platforms.size(), 3u);
  EXPECT_EQ(s.platforms[0].route.size(), 2u);
  EXPECT_TRUE(s.platforms[0].p.isApprox(Vec3(100, 0, 0)));
  EXPECT_EQ(s.platforms[1].missiles, platformKind("sam")->missiles);
  EXPECT_FALSE(s.platforms[1].tracked());  // blue: the drones' own side
  EXPECT_TRUE(s.platforms[2].route[1].isApprox(Vec3(100, 100, -120)));  // altitude up, NED down
  EXPECT_TRUE(parse({"agents=2", "platforms=none"}).platforms.empty());
  const Scenario looped = parse({"agents=2", "platforms=helo red 40 0 0 60 0 500 60 loop, tank red 5 0 0 0 100"});
  EXPECT_TRUE(looped.platforms[0].loop);
  EXPECT_FALSE(looped.platforms[1].loop);
  EXPECT_NEAR(looped.platforms[1].heading, kPi / 2, 1e-12);  // facing its first leg from the start
  for (const char* bad : {"platforms=boat red 5 0 0", "platforms=tank green 5 0 0", "platforms=tank red 30 0 0",
                                "platforms=tank red 5 0 0 100", "platforms=jet red 100 0 0 0", "platforms=tank red 5 0 0 fast",
                                "platforms=tank red 5", "platforms=tank red 5 0 0 loopy", "platforms=tank red 5 loop"}) {
    EXPECT_THROW(parse({"agents=2", bad}), std::runtime_error) << bad;
  }
  EXPECT_THROW(parse({"platforms=tank red 5 0 0"}), std::runtime_error);  // one drone: not a swarm
  EXPECT_NO_THROW(parse({"agents=2", "intruder=0 0 50 10 0 0", "platforms=jet red 100 0 0 50"}));  // both in the air picture
  EXPECT_THROW(parse({"agents=2", "mission_type=track", "ground_targets=2", "platforms=tank red 5 0 0"}), std::runtime_error);
  EXPECT_THROW(parse({"agents=2", "mission_type=track", "platforms=tank blue 5 0 0"}), std::runtime_error);  // nothing to track
  EXPECT_NO_THROW(parse({"agents=2", "platforms=jet red 100 0 0 50", "daa_sensor=radar"}));  // the jet is the intruder
}

TEST(SwarmWorld, PlatformsAreTheTrackedVehicles) {
  SwarmWorld world(parse({"agents=2", "duration=5", "mission_type=track",
                          "platforms=tank red 5 300 0 300 100, tank blue 5 200 0, jet neutral 100 0 -500 150 0 500 150"}),
                   1);
  while (world.time() < 2.0) world.step();
  const double t = world.time();
  ASSERT_EQ(world.platforms().size(), 3u);
  ASSERT_EQ(world.vehicles().size(), 1u);  // the red tank only
  EXPECT_EQ(world.vehicles()[0], world.platforms()[0].p.head<2>());
  EXPECT_NEAR(world.vehicles()[0].y(), 5.0 * t, 0.1);
  EXPECT_EQ(world.tracks().size(), 1u);
  EXPECT_TRUE(world.scenario().intruder.empty());  // aircraft are tracked as themselves, not written into the intruder key
  EXPECT_NEAR(world.platforms()[2].p.y(), -500.0 + 100.0 * t, 1.0);
}

TEST(SwarmWorld, EveryDroneTracksEveryAircraftInTheAirPicture) {
  // The intruder key and two aircraft platforms, all within the drones' 1 km detect-and-avoid range.
  SwarmWorld world(parse({"agents=2", "duration=30", "intruder=300 -400 80 0 20 0",
                          "platforms=helo neutral 20 200 300 60 200 -300 60, jet red 100 400 -600 300 400 600 300"}),
                   2);
  while (world.step()) {
  }
  for (int i = 0; i < 2; ++i) {
    std::set<std::string> seen;
    for (const SwarmEvent& e : world.events()) {
      if (e.agent != i || e.kind != "intruder_tracked") continue;
      const auto open = e.detail.find('(');
      seen.insert(open == std::string::npos ? "intruder" : e.detail.substr(open));
    }
    EXPECT_EQ(seen, (std::set<std::string>{"intruder", "(helo1)", "(jet2)"})) << "drone " << i;
  }
  const SwarmResult r = world.result();
  ASSERT_TRUE(r.intruder_miss.has_value());
  EXPECT_LT(*r.intruder_miss, 1000.0);
  EXPECT_FALSE(world.events().empty());
}

TEST(SwarmWorld, ARedSamFiresItsMagazineOnlyAtDronesInLineOfSight) {
  // Three drones climb out and survey west of the pads; a SAM 450 m away to the north-east has
  // them in range from take-off, unless a ridge between stands in its radar's way.
  struct Shots {
    std::vector<SwarmEvent> launches, ends;
    int down = 0, left = -1;
    double east = -1e9;  // m, the farthest east any drone ended
  };
  auto run = [](const std::string& side, std::vector<std::string> kvs) {
    for (const char* kv : {"agents=3", "duration=60", "survey=100 -300 300 -100"}) kvs.emplace_back(kv);
    kvs.push_back("platforms=sam " + side + " 0 200 400");
    SwarmWorld world(parse(kvs), 3);
    while (world.step()) {
    }
    Shots s;
    for (const SwarmEvent& e : world.events()) {
      if (e.kind == "missile_inbound") s.launches.push_back(e);
      if (e.kind == "shot_down" || e.kind == "missile_missed") s.ends.push_back(e);
    }
    for (int i = 0; i < world.agents(); ++i) {
      s.down += world.shotDown(i) ? 1 : 0;
      s.east = std::max(s.east, world.agent(i).truth().p.y());
    }
    s.left = world.platforms()[0].missiles;
    return s;
  };
  const Shots open = run("red", {});
  ASSERT_EQ(open.launches.size(), 2u);  // its whole magazine
  EXPECT_EQ(open.left, 0);
  EXPECT_GE(open.launches[1].t - open.launches[0].t, platformKind("sam")->reload - 1e-9);
  ASSERT_EQ(open.ends.size(), 2u);
  for (std::size_t k = 0; k < 2; ++k) {
    EXPECT_EQ(open.ends[k].agent, open.launches[k].agent);
    EXPECT_GT(open.ends[k].t, open.launches[k].t);
    EXPECT_LT(open.ends[k].t - open.launches[k].t, 600.0 / platformKind("sam")->missile_speed + 0.01);
  }
  int hits = 0;
  for (const SwarmEvent& e : open.ends) hits += e.kind == "shot_down" ? 1 : 0;
  EXPECT_EQ(open.down, hits);
  const Shots masked = run("red", ridge());
  EXPECT_TRUE(masked.launches.empty());
  EXPECT_LT(masked.east, -50.0);  // all three flew out west, in range the whole time
  EXPECT_EQ(masked.left, 2);
  EXPECT_TRUE(run("blue", {}).launches.empty());
}

TEST(Scenario, PlatformTypesSetTheirOwnSpeedAndDisIdentity) {
  const Scenario s = parse({"agents=2", "platform_types=t90 tank speed 16 dis 1.1.0.1.2.3.0, fast jet speed 300",
                            "platforms=t90 red 16 0 0 100 0, fast neutral 300 0 0 100 100 0 100, tank red 5 0 0"});
  ASSERT_EQ(s.platforms.size(), 3u);
  const PlatformKind& t90 = s.platforms[0].spec();
  EXPECT_EQ(s.platforms[0].kind, "t90");
  EXPECT_EQ(t90.max_speed, 16.0);
  EXPECT_EQ(t90.dis, (std::array<int, 7>{1, 1, 0, 1, 2, 3, 0}));
  EXPECT_TRUE(s.platforms[0].tracked());  // still a ground vehicle, like its base
  EXPECT_TRUE(s.platforms[1].spec().air);
  EXPECT_EQ(s.platforms[1].spec().dis[2], -1);  // country still by side
  EXPECT_EQ(s.platforms[2].spec().max_speed, platformKind("tank")->max_speed);  // the built-in kind is untouched
  for (const char* bad : {"platform_types=tank tank speed 10", "platform_types=x boat", "platform_types=x tank wings 3",
                          "platform_types=x tank speed", "platform_types=x tank speed 500", "platform_types=x tank dis 1.2.0.1.0.0.0",
                          "platform_types=x tank dis 1.1.0.1", "platform_types=x tank dis 1.1.0.1.0.0.0.0", "platform_types=x tank dis 1.1.0.300.0.0.0",
                          "platform_types=x tank, x apc"}) {
    EXPECT_THROW(parse({"agents=2", bad}), std::runtime_error) << bad;
  }
  EXPECT_THROW(parse({"agents=2", "platform_types=t90 tank speed 16", "platforms=t90 red 17 0 0"}), std::runtime_error);  // over its top speed
}

TEST(Scenario, AUnitHoldsItsFormationThroughATurn) {
  // A wedge of three tanks, 20 m apart, driving east then north: facing east, the right is south.
  Scenario s = parse({"agents=2", "units=wedge 3 20 tank red 5 0 0 0 100 100 100"});
  ASSERT_EQ(s.platforms.size(), 3u);
  EXPECT_EQ(s.platforms[0].leader, -1);
  EXPECT_EQ(s.platforms[1].leader, 0);
  EXPECT_TRUE(s.platforms[1].p.isApprox(Vec3(-20, -20, 0)));  // behind and to the right
  EXPECT_TRUE(s.platforms[2].p.isApprox(Vec3(20, -20, 0)));   // behind and to the left
  const Terrain flat;
  std::vector<Platform>& unit = s.platforms;
  auto advance = [&](double seconds) {
    for (int k = 0; k < static_cast<int>(std::lround(seconds / 0.01)); ++k) {
      unit[0].step(0.01, flat);
      for (std::size_t m = 1; m < unit.size(); ++m) unit[m].follow(unit[0], 0.01, flat);
    }
  };
  advance(10.0);
  EXPECT_TRUE(unit[1].p.isApprox(unit[0].p + Vec3(-20, -20, 0), 1e-9));  // in place on the straight
  advance(50.0);  // round the corner, then halted at the end
  EXPECT_TRUE(unit[0].p.isApprox(Vec3(100, 100, 0)));
  EXPECT_TRUE(unit[1].p.isApprox(Vec3(80, 120, 0), 1e-9));  // facing north now, the right is east
  EXPECT_TRUE(unit[2].p.isApprox(Vec3(80, 80, 0), 1e-9));
  EXPECT_EQ(unit[1].v.norm(), 0.0);
  EXPECT_NEAR(unit[2].heading, 0.0, 1e-9);  // facing the leader's way at the halt

  const Scenario column = parse({"agents=2", "units=column 3 30 apc blue 4 0 0 100 0, line 3 25 tank red 4 500 0 600 0"});
  ASSERT_EQ(column.platforms.size(), 6u);
  EXPECT_TRUE(column.platforms[2].p.isApprox(Vec3(-60, 0, 0)));
  EXPECT_TRUE(column.platforms[4].p.isApprox(Vec3(500, 25, 0)));
  EXPECT_TRUE(column.platforms[5].p.isApprox(Vec3(500, -25, 0)));
  EXPECT_EQ(column.platforms[5].leader, 3);
  for (const char* bad : {"units=wedge 1 20 tank red 5 0 0", "units=wedge 13 20 tank red 5 0 0", "units=vee 3 20 tank red 5 0 0",
                          "units=wedge 3 2 tank red 5 0 0", "units=wedge 3 20 jet red 100 0 0 50", "units=wedge 3 20",
                          "units=wedge 2.5 20 tank red 5 0 0"}) {
    EXPECT_THROW(parse({"agents=2", bad}), std::runtime_error) << bad;
  }
  EXPECT_THROW(parse({"agents=2", "mission_type=track", "units=wedge 7 20 tank red 5 0 0"}), std::runtime_error);  // over 6 vehicles

  SwarmWorld world(parse({"agents=2", "duration=5", "mission_type=track", "units=line 3 30 tank red 5 300 0 300 100"}), 1);
  while (world.time() < 2.0) world.step();
  ASSERT_EQ(world.vehicles().size(), 3u);  // every member is a tracked vehicle
  EXPECT_NEAR(world.vehicles()[1].x(), 300.0 - 30.0, 1e-6);  // facing east, the right is south
  EXPECT_NEAR(world.vehicles()[1].y(), world.vehicles()[0].y(), 1e-6);  // abreast of the leader
}

TEST(SwarmWorld, DronesThatKnowWhereTheSamIsStayOutOfItsReach) {
  // A tank and a SAM drive slowly east 900 m north of the pads, the tank inside the SAM's 600 m
  // reach. Told where the SAM is, the drones keep 700 m plus its drift away, as a moving no-fly
  // zone, and watch the tank through a gimbal from outside; told nothing, they fly in to track it.
  auto run = [](const char* threats) {
    SwarmWorld world(parse({"agents=2", "duration=400", "mission_type=track", "altitude=100", "camera=gimbal", "camera_fov=20",
                            "platforms=tank red 2 850 50 850 300, sam red 2 900 0 900 250", std::string("threats=") + threats}),
                     4);
    double closest = 1e9;
    while (world.step()) {
      const Vec3 sam = world.platforms()[1].p;
      for (int i = 0; i < world.agents(); ++i) {
        if (world.alive(i) && world.agent(i).mission().airborne()) closest = std::min(closest, (world.agent(i).truth().p - sam).head<2>().norm());
      }
    }
    int launches = 0;
    for (const SwarmEvent& e : world.events()) launches += e.kind == "missile_inbound" ? 1 : 0;
    return std::make_pair(closest, launches);
  };
  const auto [kept, quiet] = run("known");
  EXPECT_GT(kept, platformKind("sam")->radar_range + 100.0);  // reach plus the margin, never entered
  EXPECT_EQ(quiet, 0);
  const auto [flew_in, fired] = run("none");
  EXPECT_LT(flew_in, platformKind("sam")->radar_range);
  EXPECT_GT(fired, 0);
  for (const char* bad : {"threats=maybe", "camera=zoom", "camera_range=0", "threat_margin=-1"}) {
    EXPECT_THROW(parse({"agents=2", "mission_type=track", "platforms=tank red 2 0 0", bad}), std::runtime_error) << bad;
  }
  EXPECT_THROW(parse({"agents=2", "camera=gimbal"}), std::runtime_error);  // a survey has no track to point at
  EXPECT_THROW(parse({"threats=known"}), std::runtime_error);              // one drone: not a swarm
}
