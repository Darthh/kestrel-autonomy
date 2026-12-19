#include <gtest/gtest.h>

#include <algorithm>
#include <array>
#include <cmath>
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

TEST(Platform, AnAircraftFliesItsRouteIn3DOverTheTerrain) {
  const Terrain hills(50.0, 7);
  Platform jet = make("jet", 100.0, {Vec3(0, 0, -100), Vec3(0, 1000, -300)});
  drive(jet, 5.0, hills);
  EXPECT_TRUE(jet.p.isApprox(Vec3(0, 0, -100) + 500.0 * Vec3(0, 1000, -200).normalized(), 1e-9));
  EXPECT_FALSE(platformKind("submarine"));
  EXPECT_TRUE(platformKind("helo")->air);
  EXPECT_EQ(platformKind("sam")->dis[3], 28);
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
  for (const char* bad : {"platforms=boat red 5 0 0", "platforms=tank green 5 0 0", "platforms=tank red 30 0 0",
                                "platforms=tank red 5 0 0 100", "platforms=jet red 100 0 0 0", "platforms=tank red 5 0 0 fast",
                                "platforms=tank red 5"}) {
    EXPECT_THROW(parse({"agents=2", bad}), std::runtime_error) << bad;
  }
  EXPECT_THROW(parse({"platforms=tank red 5 0 0"}), std::runtime_error);  // one drone: not a swarm
  EXPECT_THROW(parse({"agents=2", "intruder=0 0 50 10 0 0", "platforms=jet red 100 0 0 50"}), std::runtime_error);
  EXPECT_THROW(parse({"agents=2", "mission_type=track", "ground_targets=2", "platforms=tank red 5 0 0"}), std::runtime_error);
  EXPECT_THROW(parse({"agents=2", "mission_type=track", "platforms=tank blue 5 0 0"}), std::runtime_error);  // nothing to track
  EXPECT_NO_THROW(parse({"agents=2", "platforms=jet red 100 0 0 50", "daa_sensor=radar"}));  // the jet is the intruder
}

TEST(SwarmWorld, PlatformsAreTheTrackedVehiclesAndAnAircraftIsTheIntruder) {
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
  const std::vector<double>& intruder = world.scenario().intruder;
  ASSERT_EQ(intruder.size(), 6u);
  EXPECT_EQ(intruder[1], world.platforms()[2].p.y());
  EXPECT_NEAR(intruder[1], -500.0 + 100.0 * t, 1.0);
  EXPECT_NEAR(intruder[2], 150.0, 1e-9);
  EXPECT_NEAR(intruder[4], 100.0, 1e-6);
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
