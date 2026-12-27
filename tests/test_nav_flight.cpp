// KestrelNav: a drone without GPS over a map from memory, with aids that are switched in flight, buildings that it does not know of,
// and the network that finds aircraft from above.
#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iterator>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/buildings.hpp"
#include "kestrel/fmcw.hpp"
#include "kestrel/mission.hpp"
#include "kestrel/nav_flight.hpp"
#include "kestrel/overhead.hpp"

using namespace kestrel;

namespace {

// Two kilometres of hills under a photo with detail at several scales, and a lake in the north-east.
std::shared_ptr<const AtlasSite> hills() {
  auto site = std::make_shared<AtlasSite>();
  site->span = 2000.0;
  site->size = 512;
  site->samples = 101;
  const GroundTexture ground(3);
  for (int row = 0; row < site->size; ++row) {
    for (int col = 0; col < site->size; ++col) {
      const double north = 1000.0 - (row + 0.5) * 2000.0 / site->size, east = (col + 0.5) * 2000.0 / site->size - 1000.0;
      site->grey.push_back(static_cast<std::uint8_t>(std::clamp(255.0 * ground.seen(north, east, 0.0), 0.0, 255.0)));
    }
  }
  for (int row = 0; row < 50; ++row) {
    for (int col = 0; col < 50; ++col) site->water.push_back(row < 20 && col > 30 ? 255 : 0);  // a coarser grid than the photo's
  }
  for (int row = 0; row < site->samples; ++row) {
    for (int col = 0; col < site->samples; ++col) site->heights.push_back(static_cast<std::int16_t>(200.0 * std::sin(0.11 * col) * std::cos(0.09 * row)));
  }
  return site;
}

const std::string kFlight =
    "duration = 400\naltitude = 80\ncruise_speed = 15\nfence_radius = 1500\nwaypoints = 500 0 90, 500 -500 90, 0 -500 90\nmission_end = land\n"
    "gps_outages = 0-400\noptical_flow = 1\nflow_max_range = 300\nflow_sigma = 0.004\nterrain_nav = 1\nmap_nav = 1\nradar_altimeter = 1\nrange_sigma = 1.5\n";

double missed(const NavFlight& f) { return (f.sim().truth().p - f.sim().navigation().state().p).head<2>().norm(); }
bool has(const NavFlight& f, const std::string& text) { return f.state(0).find(text) != std::string::npos; }

std::string file(const std::string& path) {
  std::ifstream in(std::string(KESTREL_SCENARIO_DIR) + "/../" + path, std::ios::binary);
  return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

}  // namespace

TEST(NavFlight, CrossesTheMapWithoutGps) {
  NavFlight f(kFlight, hills(), 2);
  double worst = 0.0;
  while (f.advance(1.0)) worst = std::max(worst, missed(f));
  EXPECT_EQ(f.sim().outcome(), "completed");
  EXPECT_LT(worst, 12.0);
  EXPECT_NEAR(f.sim().truth().p.y(), -500.0, 12.0);
  for (const char* kind : {"gps_lost", "map_nav_started", "terrain_nav_started"}) EXPECT_TRUE(has(f, kind)) << kind;
}

TEST(NavFlight, AidsGoOffAndOnInFlight) {
  NavFlight f(kFlight, hills(), 2);
  f.advance(40.0);
  for (const char* aid : {"vo", "flow", "terrain", "map"}) EXPECT_TRUE(has(f, "\"" + std::string(aid) + "\":{\"on\":true")) << aid;
  EXPECT_TRUE(has(f, "\"gps\":{\"on\":false"));
  for (const char* aid : {"vo", "flow", "terrain", "map", "check"}) EXPECT_TRUE(f.use(aid, false));
  EXPECT_FALSE(f.use("compass", false));
  f.advance(4.0);
  for (const char* aid : {"vo", "flow", "terrain", "map"}) EXPECT_TRUE(has(f, "\"" + std::string(aid) + "\":{\"on\":false,\"used\":false")) << aid;
  EXPECT_TRUE(has(f, "\"check\":false"));
  EXPECT_TRUE(f.use("gps", true));
  EXPECT_TRUE(f.use("vo", true));
  f.advance(4.0);
  EXPECT_TRUE(has(f, "\"gps\":{\"on\":true,\"used\":true"));
  EXPECT_TRUE(has(f, "\"vo\":{\"on\":true,\"used\":true"));
}

TEST(NavFlight, ARepeaterMovesTheAltimeterOnlyWithoutItsCheck) {
  for (const bool check : {true, false}) {
    NavFlight f(kFlight, hills(), 2);
    f.advance(35.0);
    f.use("check", check);
    f.use("spoof", true);
    f.advance(20.0);
    ASSERT_NE(f.sim().radar(), nullptr);
    const double off = f.sim().radar()->last().height - (-f.sim().truth().p.z() - f.sim().terrain().height(f.sim().truth().p.x(), f.sim().truth().p.y()));
    if (check) EXPECT_LT(std::abs(off), 10.0);
    else EXPECT_GT(off, 40.0);
    EXPECT_EQ(has(f, "altimeter_spoofed"), check);
  }
}

TEST(NavFlight, GoesWhereItIsSentAndBackToItsRoute) {
  NavFlight f(kFlight, hills(), 2);
  EXPECT_FALSE(f.go({200.0, 200.0}, 80.0)) << "on the pad";
  f.advance(40.0);
  EXPECT_FALSE(f.go({9000.0, 0.0}, 80.0)) << "past the fence";
  EXPECT_TRUE(f.go({200.0, 300.0}, 80.0));
  f.advance(60.0);
  EXPECT_TRUE(has(f, "\"steered\":true"));
  EXPECT_LT((f.sim().truth().p.head<2>() - Vec2(200.0, 300.0)).norm(), 12.0);
  f.resume();
  while (f.advance(1.0)) {
  }
  EXPECT_EQ(f.sim().outcome(), "completed");
}

TEST(NavFlight, FindsATowerThatIsNotOnItsMapAndGoesRoundIt) {
  // It stands across the first leg, higher than the drone flies.
  const std::string tower = "onboard_map = 1\nbuildings_surveyed = 0\nlidar_range = 100\nbuildings = -30 130 4 240 -25 280 -25 280 25 240 25\n";
  NavFlight f(kFlight + tower, hills(), 2);
  EXPECT_EQ(f.blocks(), std::vector<double>{0.0});
  double room = 1e9;
  while (f.advance(0.5)) room = std::min(room, f.sim().terrain().buildings()->clearance(f.sim().truth().p, 200.0));
  EXPECT_EQ(f.sim().outcome(), "completed");
  EXPECT_GT(room, 2.0);
  EXPECT_LT(room, 60.0) << "it passed the tower";
  ASSERT_GT(f.blocks()[0], 20.0);
  EXPECT_EQ(f.blocks()[3], 4.0) << "corners of the first block";
  EXPECT_TRUE(has(f, "obstacle_mapped"));
  EXPECT_THROW(NavFlight(kFlight + "buildings_surveyed = 0\n", hills(), 1), std::runtime_error) << "nothing would find them";
}

TEST(Overhead, FindsWhatTheTrainingFound) {
  const std::string net = file("dashboard/live/assets/nav/overhead.bin"), picture = file("tests/fixtures/overhead_north_island.rgb");
  ASSERT_EQ(picture.size(), 160U * 160U * 3U);
  std::vector<OverheadNet::Found> expected;
  std::ifstream list(std::string(KESTREL_SCENARIO_DIR) + "/../tests/fixtures/overhead_north_island.txt");
  for (OverheadNet::Found f; list >> f.kind >> f.score >> f.x >> f.y;) expected.push_back(f);
  ASSERT_FALSE(expected.empty());
  const auto found = OverheadNet(net).find(reinterpret_cast<const std::uint8_t*>(picture.data()), 160, 160, 0.5);
  for (const auto& e : expected) {
    if (e.score < 0.51) continue;
    const auto same = std::find_if(found.begin(), found.end(), [&](const auto& f) { return f.x == e.x && f.y == e.y; });
    ASSERT_NE(same, found.end()) << e.x << " " << e.y;
    EXPECT_EQ(same->kind, e.kind);
    EXPECT_NEAR(same->score, e.score, 2e-3);
  }
}

TEST(Overhead, RefusesADamagedNetwork) {
  const std::string net = file("dashboard/live/assets/nav/overhead.bin");
  EXPECT_THROW(OverheadNet(net.substr(0, net.size() - 1)), std::runtime_error);
  EXPECT_THROW(OverheadNet(net.substr(4)), std::runtime_error);
  EXPECT_THROW(OverheadNet(""), std::runtime_error);
}
