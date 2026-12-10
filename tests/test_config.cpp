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
