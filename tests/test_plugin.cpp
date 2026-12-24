#include <gtest/gtest.h>

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>

#include "../apps/plugin.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"

using namespace kestrel;

namespace {

std::string refusal(const std::filesystem::path& file) {
  try {
    loadPlugin(file);
  } catch (const std::runtime_error& e) {
    return e.what();
  }
  return "";
}

}  // namespace

TEST(Plugin, ASkillFromASharedLibraryFliesAMissionLikeABuiltInOne) {
  EXPECT_THROW(Scenario::fromConfig(Config::parse("skill = figure_eight\nskill_args = 250 0 60 1\n", "t")), std::runtime_error);  // not loaded yet
  EXPECT_EQ(loadPlugin(KESTREL_EXAMPLE_PLUGIN), std::vector<std::string>{"figure_eight"});
  const std::string flight = "skill = figure_eight\nskill_args = 250 0 60 1\nwind_speed = 0\n";
  const Scenario s = Scenario::fromConfig(Config::parse(flight, "t"));
  const RunResult run = runScenario(s, 1);
  EXPECT_EQ(run.outcome, "completed");
  const auto said = [&](const std::string& words) {
    return std::any_of(run.events.begin(), run.events.end(), [&](const Event& e) { return e.kind == "skill" && e.detail.find(words) != std::string::npos; });
  };
  EXPECT_TRUE(said("loop 1") && said("loop 2") && said("complete"));
  // Bad arguments come back across the library as an error, not a crash.
  EXPECT_THROW(Scenario::fromConfig(Config::parse("skill = figure_eight\nskill_args = 250 0 5 1\n", "t")), std::runtime_error);
  // The safety layers hold it like any other: the fence ends this one, whose loops reach past it.
  EXPECT_NE(runScenario(Scenario::fromConfig(Config::parse(flight + "fence_radius = 300\n", "t")), 1).outcome, "completed");
  // Loading it again finds the name taken.
  EXPECT_NE(refusal(KESTREL_EXAMPLE_PLUGIN).find("already is a skill named figure_eight"), std::string::npos);
}

TEST(Plugin, WhatIsNotAMatchingPluginIsRefusedWithAReason) {
  EXPECT_NE(refusal("no_such_plugin.so").find("no such file"), std::string::npos);
  EXPECT_NE(refusal(std::filesystem::temp_directory_path()).find("no such file"), std::string::npos);
  EXPECT_NE(refusal(KESTREL_OTHER_PLUGIN).find("was built with another library"), std::string::npos) << refusal(KESTREL_OTHER_PLUGIN);
  const auto junk = std::filesystem::temp_directory_path() / "kestrel_not_a_plugin.so";
  std::ofstream(junk) << "not a library";
  EXPECT_NE(refusal(junk).find("cannot be loaded"), std::string::npos);
  std::filesystem::remove(junk);
}
