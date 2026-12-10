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

TEST(Simulation, SameSeedReplaysBitForBit) {
  std::ostringstream a, b, c;
  runScenario(load("gps_glitch"), 42, &a);
  runScenario(load("gps_glitch"), 42, &b);
  runScenario(load("gps_glitch"), 43, &c);
  EXPECT_EQ(a.str(), b.str());
  EXPECT_NE(a.str(), c.str());
}
