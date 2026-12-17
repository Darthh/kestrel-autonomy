#include <gtest/gtest.h>

#include <filesystem>
#include <stdexcept>

#include "kestrel/config.hpp"
#include "kestrel/scenario.hpp"

using namespace kestrel;

TEST(Config, ParsesValuesCommentsAndOverrides) {
  Config c = Config::parse("name = demo  # comment\n\nduration=120\nsurvey = 1 2 3 4\n");
  EXPECT_EQ(c.text("name", ""), "demo");
  EXPECT_DOUBLE_EQ(c.number("duration", 0.0), 120.0);
  EXPECT_EQ(c.numbers("survey"), (std::vector<double>{1.0, 2.0, 3.0, 4.0}));
  c.set("duration=60");
  EXPECT_DOUBLE_EQ(c.number("duration", 0.0), 60.0);
  EXPECT_DOUBLE_EQ(c.number("missing", 7.0), 7.0);
}

TEST(Config, RejectsMalformedInput) {
  EXPECT_THROW(Config::parse("just words"), std::runtime_error);
  EXPECT_THROW(Config::parse(" = 3"), std::runtime_error);
  EXPECT_THROW(Config::parse("x = abc").number("x", 0.0), std::runtime_error);
  EXPECT_THROW(Config::parse("x = 12abc").number("x", 0.0), std::runtime_error);
  Config c;
  EXPECT_THROW(c.set("no-equals-sign"), std::runtime_error);
}

TEST(Scenario, ParsesWindows) {
  const Scenario s = Scenario::fromConfig(Config::parse("gps_outages = 10-20, 30-45.5\nexpect_outcome = completed"));
  ASSERT_EQ(s.gps_outages.size(), 2u);
  EXPECT_DOUBLE_EQ(s.gps_outages[1].end, 45.5);
  EXPECT_TRUE(inAny(s.gps_outages, 15.0));
  EXPECT_FALSE(inAny(s.gps_outages, 25.0));
  EXPECT_FALSE(inAny(s.gps_outages, 20.0));  // end is exclusive
}

TEST(Scenario, RejectsTyposAndBadValues) {
  EXPECT_THROW(Scenario::fromConfig(Config::parse("gps_outage = 1-2")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("gps_outages = 20-10")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("survey = 1 2 3")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("cruise_speed = 0")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("cruise_speed = 71")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("wing_speed = 301")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("wing_bank = 10")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("wing_accel = 0")), std::runtime_error);
  // Helicopters and jets fly their own cruise: up to 70 m/s on rotors and 300 m/s on the wing.
  const Scenario jet = Scenario::fromConfig(Config::parse("airframe = vtol\nwing_speed = 250\nwing_bank = 60\nwing_accel = 6"));
  EXPECT_NEAR(jet.wingLateral(), 16.99, 0.01);
  EXPECT_NEAR(Scenario{}.wingLateral(), 6.87, 0.01);  // the default 35 degrees of bank
  EXPECT_THROW(Scenario::fromConfig(Config::parse("battery_critical = 50")), std::runtime_error);
}

TEST(Scenario, EveryShippedScenarioLoads) {
  int count = 0;
  for (const auto& entry : std::filesystem::directory_iterator(KESTREL_SCENARIO_DIR)) {
    if (entry.path().extension() != ".cfg") continue;
    EXPECT_NO_THROW(Scenario::fromConfig(Config::load(entry.path().string()))) << entry.path();
    ++count;
  }
  EXPECT_GE(count, 7);
}

TEST(Scenario, ParsesElectronicWarfareAndWindChanges) {
  const Scenario s = Scenario::fromConfig(Config::parse(
      "gps_jammers = 200 0 110, 50 50 30@20-80\nwind_changes = 12 270@120, 3 90@300\ncomm_jammers = 0 0 10@5"));
  ASSERT_EQ(s.gps_jammers.size(), 2u);
  EXPECT_FALSE(s.gps_jammers[1].activeAt(10.0));
  EXPECT_TRUE(s.gps_jammers[1].covers(Vec2(55, 50), 50.0));
  EXPECT_FALSE(s.gps_jammers[1].activeAt(80.0));
  ASSERT_EQ(s.wind_changes.size(), 2u);
  EXPECT_DOUBLE_EQ(s.wind_changes[1].from_deg, 90.0);
  EXPECT_TRUE(s.comm_jammers[0].activeAt(1e9));
  EXPECT_THROW(Scenario::fromConfig(Config::parse("gps_jammers = 0 0 10@80-20")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("wind_changes = 12@5")), std::runtime_error);
  EXPECT_THROW(Scenario::fromConfig(Config::parse("mission_type = track")), std::runtime_error);  // needs targets
}

TEST(Scenario, SortsWindChangesByTime) {
  const Scenario s = Scenario::fromConfig(Config::parse("wind_changes = 3 90@300, 12 270@120"));
  ASSERT_EQ(s.wind_changes.size(), 2u);
  EXPECT_DOUBLE_EQ(s.wind_changes[0].t, 120.0);
  EXPECT_DOUBLE_EQ(s.wind_changes[1].t, 300.0);
}

TEST(Scenario, RejectsValuesThatWouldBreakARun) {
  for (const char* bad : {"wind_from = nan", "battery_drain_hover = nan", "gps_outages = nan-50", "no_fly_zones = inf 0 50",
                          "survey_spacing = 1e-9", "no_fly_zones = 0 1e9 10", "vo_bias_tau = -10", "battery_drain_hover = -0.1",
                          "battery_reserve = 500\nbattery_critical = 400", "agents = 3\nagent_failures = 5@100",
                          "agent_failures = 1@-5", "ambient_temp = nan", "motor_tau = -0.1",
                          "thrust_to_weight = 1.2\npayload_fraction = 0.5"}) {
    EXPECT_THROW(Scenario::fromConfig(Config::parse(bad)), std::runtime_error) << bad;
  }
}

TEST(Scenario, ElevationGridCoversTheFullField) {
  std::string grid = "elevation_grid =";
  for (int i = 0; i < 65 * 65; ++i) grid += " 0";
  Config config;
  config.set(grid);
  config.set("elevation_step=500");
  EXPECT_EQ(Scenario::fromConfig(config).elevation_step, 500.0);
  config.set("elevation_step=501");
  EXPECT_THROW(Scenario::fromConfig(config), std::runtime_error);
}
