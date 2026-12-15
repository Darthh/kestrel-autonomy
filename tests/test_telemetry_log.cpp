#include <gtest/gtest.h>

#include <algorithm>
#include <sstream>
#include <string>

#include "kestrel/config.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/telemetry_log.hpp"

using namespace kestrel;

namespace {

struct Logged {
  std::string csv, bytes;
};

Logged run(std::uint64_t seed) {
  const Scenario s = Scenario::fromConfig(Config::load(std::string(KESTREL_SCENARIO_DIR) + "/link_loss.cfg"));
  std::ostringstream csv, log;
  runScenario(s, seed, &csv, &log);
  return {csv.str(), log.str()};
}

TelemetryLog parse(const std::string& bytes) {
  std::istringstream in(bytes);
  return readLog(in);
}

std::size_t column(const TelemetryLog& log, const std::string& name) {
  return static_cast<std::size_t>(std::find(log.columns.begin(), log.columns.end(), name) - log.columns.begin());
}

}  // namespace

TEST(TelemetryLog, RoundTripsAndMatchesTheCsv) {
  const Logged run1 = run(1);
  const TelemetryLog log = parse(run1.bytes);
  ASSERT_EQ(log.columns.size(), 48u + kNavDim);
  // One record per CSV row, and the same numbers.
  std::istringstream csv(run1.csv);
  std::string line;
  std::getline(csv, line);  // header
  std::size_t rows = 0;
  while (std::getline(csv, line)) {
    if (rows == 50) {
      std::istringstream cells(line);
      std::string px;
      for (int c = 0; c < 2; ++c) std::getline(cells, px, ',');
      EXPECT_NEAR(log.records[rows].values[column(log, "px")], std::stod(px), 1e-4);
    }
    ++rows;
  }
  EXPECT_EQ(log.records.size(), rows);
  std::size_t events = 0;
  for (const auto& r : log.records) events += r.events.size();
  EXPECT_GT(events, 0u);
  // Writing what was read gives the same bytes.
  std::ostringstream again;
  writeLogHeader(again, log.columns);
  for (const auto& r : log.records) writeLogRecord(again, r);
  EXPECT_EQ(again.str(), run1.bytes);
  EXPECT_FALSE(firstDivergence(log, parse(run(1).bytes), 0.0).found);  // same seed, same log
  EXPECT_THROW(parse(run1.bytes.substr(0, run1.bytes.size() - 3)), std::runtime_error);
}

TEST(TelemetryLog, DiffFindsAPlantedDivergenceAtItsStep) {
  const TelemetryLog a = parse(run(1).bytes);
  TelemetryLog b = a;
  b.records[137].values[column(b, "ey")] += 0.01;
  b.records[300].behavior = "Root > Elsewhere";
  Divergence d = firstDivergence(a, b, 1e-3);
  ASSERT_TRUE(d.found);
  EXPECT_EQ(d.record, 137u);
  EXPECT_EQ(d.field, "ey");
  EXPECT_DOUBLE_EQ(d.t, a.records[137].values[0]);
  d = firstDivergence(a, b, 0.1);  // inside the tolerance: the behavior is next
  EXPECT_EQ(d.record, 300u);
  EXPECT_EQ(d.field, "behavior");
  // A different seed parts at once, somewhere.
  EXPECT_TRUE(firstDivergence(a, parse(run(2).bytes), 1e-9).found);
}
