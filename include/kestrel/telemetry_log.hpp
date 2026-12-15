#pragma once

#include <cstddef>
#include <cstdint>
#include <istream>
#include <ostream>
#include <string>
#include <vector>

#include "kestrel/mission.hpp"

namespace kestrel {

// A compact binary log of a run: one record per 10 Hz telemetry row, holding the CSV's
// numeric columns (truth, estimate, covariance, sensor flags) plus the filter's whole
// covariance diagonal, the guidance mode, the active behavior and the events since the
// previous record. Little-endian, with a versioned header:
//
//   "KLOG", u32 version, u32 column count, each column name
//   per record: u32 step, f64 per column, mode, behavior, u32 event count, each (f64 t, kind, detail)
//
// Strings are a u32 length and the bytes. kestrel_sim --log writes one beside telemetry.csv;
// kestrel_logdiff finds where two of them part.
constexpr std::uint32_t kLogVersion = 1;

struct LogRecord {
  std::uint32_t step = 0;  // IMU step the row was taken at
  std::vector<double> values;  // one per column
  std::string mode, behavior;
  std::vector<Event> events;
};

struct TelemetryLog {
  std::vector<std::string> columns;
  std::vector<LogRecord> records;
};

void writeLogHeader(std::ostream& out, const std::vector<std::string>& columns);
void writeLogRecord(std::ostream& out, const LogRecord& record);
// Throws std::runtime_error on a wrong magic, an unknown version or a truncated file.
TelemetryLog readLog(std::istream& in);

// The first record and field where two logs differ: a value by more than `tolerance` (NaN
// equals NaN), or the mode, behavior or events at all. found is false if they agree.
struct Divergence {
  bool found = false;
  std::size_t record = 0;
  double t = 0.0;
  std::string field, a, b;
};
Divergence firstDivergence(const TelemetryLog& a, const TelemetryLog& b, double tolerance);

}  // namespace kestrel
