#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <functional>
#include <string>

#include "kestrel/commander.hpp"

using namespace kestrel::commander;

namespace {

// The drawn area is 100 to 600 m north and 300 m west to 300 m east.
const Rect kDrawn{100, -300, 600, 300};

struct Case {
  const char* text;
  std::function<void(Order&)> expect;
};
const std::vector<Case>& cases() {
  static const std::vector<Case> all = {
    {"survey the north half, avoid the jammer, be back with 30% battery within 20 minutes", [](Order& o) { o.goal = "search"; o.area = Rect{350, -300, 600, 300}; o.minutes = 20; o.reserve = 30; o.unread = {"avoid the jammer"}; }},
    {"Survey the NORTHERN half of the map in half an hour with 4 drones at 200 feet", [](Order& o) { o.goal = "search"; o.area = Rect{350, -300, 600, 300}; o.minutes = 30; o.count = 4; o.alt = 61; }},
    {"Monitor the north-east quarter for an hour and a half. Keep 25 percent battery in reserve.", [](Order& o) { o.goal = "monitor"; o.area = Rect{350, 0, 600, 300}; o.minutes = 90; o.reserve = 25; }},
    {"map the terrain, 95% coverage, no more than twenty-five minutes", [](Order& o) { o.goal = "terrain"; o.minutes = 25; o.coverage = 95; }},
    {"maintain 90% coverage of the whole area for 1 hour 15 minutes with a team of five", [](Order& o) { o.goal = "maintain"; o.area = Rect{100, -300, 600, 300}; o.minutes = 75; o.coverage = 90; o.count = 5; }},
    {"keep the west half covered", [](Order& o) { o.goal = "maintain"; o.area = Rect{100, -300, 600, 0}; }},
    {"search and rescue in the centre of the survey area", [](Order& o) { o.goal = "rescue"; o.area = Rect{225, -150, 475, 150}; }},
    {"search the south half for missing hikers", [](Order& o) { o.goal = "rescue"; o.area = Rect{100, -300, 350, 300}; }},
    {"inspect the structure with a single drone, no lower than 50 m", [](Order& o) { o.goal = "inspect"; o.count = 1; o.alt = 50; }},
    {"Please could you search 90% of the map with two aircraft, returning at 25% battery?", [](Order& o) { o.goal = "search"; o.coverage = 90; o.reserve = 25; o.count = 2; }},
    {"send three drones to sweep the SE corner; reserve 35%", [](Order& o) { o.goal = "search"; o.area = Rect{100, 0, 350, 300}; o.reserve = 35; o.count = 3; }},
    {"return when the battery is at 30%", [](Order& o) { o.reserve = 30; }},
    {"quarter of an hour, altitude 60", [](Order& o) { o.minutes = 15; o.alt = 60; }},
    {"", [](Order& ) {}},
    {"   ", [](Order& ) {}},
    {"wibble wobble", [](Order& o) { o.unread = {"wibble wobble"}; }},
    {"search the lagoon", [](Order& o) { o.goal = "search"; o.unread = {"lagoon"}; }},
    {"launch now", [](Order& o) { o.unread = {"launch now"}; }},
    {"do not survey the north half", [](Order& o) { o.unread = {"do not survey the north half"}; }},
    {"don’t take more than 20 minutes", [](Order& o) { o.unread = {"don't take more than 20 minutes"}; }},
    {"do not, under any circumstances, survey the north half", [](Order& o) { o.unread = {"do not", "under any circumstances", "survey the north half"}; }},
    {"avoid the jammer, the north half, then search for 20 minutes", [](Order& o) { o.goal = "search"; o.minutes = 20; o.unread = {"avoid the jammer", "the north half"}; }},
    {"survey the south half but not the centre", [](Order& o) { o.goal = "search"; o.area = Rect{100, -300, 350, 300}; o.unread = {"not the centre"}; }},
    {"if the wind drops, search the north half", [](Order& o) { o.unread = {"if the wind drops", "search the north half"}; }},
    {"watch out for the jammer", [](Order& o) { o.unread = {"watch out for the jammer"}; }},
    {"search for 15 minutes, be back within 20 minutes", [](Order& o) { o.goal = "search"; o.clashes = {"Start return by: “15 minutes” or “20 minutes”"}; }},
    {"search for 20 minutes, back in 20 min", [](Order& o) { o.goal = "search"; o.minutes = 20; }},
    {"survey the north half and the south half", [](Order& o) { o.goal = "search"; o.clashes = {"Area: “north half” or “south half”"}; }},
    {"search and monitor the area", [](Order& o) { o.clashes = {"Objective: “monitor” or “search”"}; }},
    {"search at 60 m spacing", [](Order& o) { o.goal = "search"; o.unread = {"at 60 m spacing"}; }},
    {"search at 10 m/s", [](Order& o) { o.goal = "search"; o.unread = {"at 10 m/s"}; }},
    {"search for at least 20 minutes", [](Order& o) { o.goal = "search"; o.unread = {"at least 20 minutes"}; }},
    {"search below 60 m", [](Order& o) { o.goal = "search"; o.unread = {"below 60 m"}; }},
    {"start in 20 minutes", [](Order& o) { o.unread = {"start in 20 minutes"}; }},
    {"launch with 80% battery", [](Order& o) { o.unread = {"launch with 80% battery"}; }},
    {"use at most 30% battery", [](Order& o) { o.unread = {"at most 30% battery"}; }},
    {"search with 30% battery used", [](Order& o) { o.goal = "search"; o.unread = {"with 30% battery used"}; }},
    {"10-20 minutes with one or two drones", [](Order& o) { o.unread = {"10-20 minutes with one or two drones"}; }},
    {"search the north and east halves", [](Order& o) { o.goal = "search"; o.unread = {"north and east halves"}; }},
    {"search the north-east half", [](Order& o) { o.goal = "search"; o.unread = {"north-east half"}; }},
    {"search for -5 minutes with 99 drones at 9,000 m", [](Order& o) { o.goal = "search"; o.minutes = -5; o.count = 99; o.alt = 9000; }},
  };
  return all;
}

}  // namespace

TEST(Commander, ReadsTypedOrdersAndHandsBackTheRest) {
  for (const Case& c : cases()) {
    SCOPED_TRACE(c.text);
    Order want;
    c.expect(want);
    const Order got = readOrder(c.text, kDrawn);
    EXPECT_EQ(got.goal, want.goal);
    EXPECT_EQ(got.area, want.area);
    EXPECT_EQ(got.minutes, want.minutes);
    EXPECT_EQ(got.coverage, want.coverage);
    EXPECT_EQ(got.reserve, want.reserve);
    EXPECT_EQ(got.count, want.count);
    EXPECT_EQ(got.alt, want.alt);
    EXPECT_EQ(got.unread, want.unread);
    EXPECT_EQ(got.clashes, want.clashes);
    const std::size_t set = got.goal.has_value() + got.area.has_value() + got.minutes.has_value() + got.coverage.has_value()
                            + got.reserve.has_value() + got.count.has_value() + got.alt.has_value();
    EXPECT_EQ(got.read.size(), set);
    EXPECT_EQ(got.read.size() + got.kept.size(), 7u);
  }
}

TEST(Commander, ShowsWhatItRead) {
  const Order o = readOrder("monitor the north-east quarter for an hour and a half with 4 drones at 200 feet, 25% battery left", kDrawn);
  const std::vector<std::pair<std::string, std::string>> want = {{"Objective", "Monitor area"}, {"Area", "North-east quarter"},
      {"Start return by", "90 min"}, {"Reserve", "25%"}, {"Team", "4 aircraft"}, {"Altitude", "61 m above base"}};
  EXPECT_EQ(o.read, want);
  EXPECT_EQ(o.kept, std::vector<std::string>{"Coverage goal"});
  EXPECT_EQ(o.json(),
            "{\"goal\":\"monitor\",\"area\":[350,0,600,300],\"minutes\":90,\"reserve\":25,\"count\":4,\"alt\":61,\"read\":[[\"Objective\",\"Monitor area\"],"
            "[\"Area\",\"North-east quarter\"],[\"Start return by\",\"90 min\"],[\"Reserve\",\"25%\"],[\"Team\",\"4 aircraft\"],[\"Altitude\",\"61 m above base\"]],"
            "\"kept\":[\"Coverage goal\"],\"unread\":[],\"clashes\":[]}");
}

TEST(Commander, TakesTheLongestTextThePageAllows) {
  std::string text;
  while (text.size() < 290) text += "at 60 m spacing and ";
  EXPECT_FALSE(readOrder(text, kDrawn).alt);
}

TEST(Commander, SweepsStayInsideTheRowLimit) {
  for (const char* goal : {"search", "monitor", "inspect", "rescue", "maintain", "terrain"})
    for (const double width : {30.0, 200.0, 600.0, 2400.0, 9000.0})
      for (const double visibility : {1.0, 0.35})
        for (const double relief : {0.0, 180.0}) {
          SCOPED_TRACE(testing::Message() << goal << " " << width << " m, visibility " << visibility << ", relief " << relief);
          const Sweep s = sweepFor({goal, 12, 95}, {0, 0, 500, width}, 3, 40, visibility, relief);
          EXPECT_LT(width / s.spacing, 48);
          EXPECT_GE(s.spacing, 20);
          EXPECT_GE(s.alt, relief + 40);
          const bool repeated = std::string(goal) == "monitor" || std::string(goal) == "maintain";
          EXPECT_TRUE(repeated ? s.passes >= 2 && s.passes <= 4 : s.passes == 1);
          EXPECT_EQ(s.count, std::string(goal) == "inspect" ? 1 : 3);
        }
}
