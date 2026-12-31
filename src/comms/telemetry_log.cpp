#include "kestrel/telemetry_log.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <stdexcept>

namespace kestrel {
namespace {

// shortcut: raw host byte order, which is little-endian on every target Kestrel builds for
// (x86-64, ARM, WebAssembly); add byte swapping if a big-endian target ever appears.
template <class T>
void put(std::ostream& out, T v) {
  out.write(reinterpret_cast<const char*>(&v), sizeof v);
}

void putString(std::ostream& out, const std::string& s) {
  put(out, static_cast<std::uint32_t>(s.size()));
  out.write(s.data(), static_cast<std::streamsize>(s.size()));
}

template <class T>
T get(std::istream& in) {
  T v{};
  if (!in.read(reinterpret_cast<char*>(&v), sizeof v)) throw std::runtime_error("telemetry log is truncated");
  return v;
}

std::string getString(std::istream& in) {
  const auto n = get<std::uint32_t>(in);
  if (n > (1u << 24)) throw std::runtime_error("telemetry log is corrupt");
  std::string s(n, '\0');
  if (n > 0 && !in.read(&s[0], n)) throw std::runtime_error("telemetry log is truncated");
  return s;
}

std::string show(double v) {
  char buf[32];
  std::snprintf(buf, sizeof buf, "%.9g", v);
  return buf;
}

std::string show(const Event& e) { return show(e.t) + " " + e.kind + " " + e.detail; }

}  // namespace

void writeLogHeader(std::ostream& out, const std::vector<std::string>& columns) {
  out.write("KLOG", 4);
  put(out, kLogVersion);
  put(out, static_cast<std::uint32_t>(columns.size()));
  for (const auto& c : columns) putString(out, c);
}

void writeLogRecord(std::ostream& out, const LogRecord& r) {
  put(out, r.step);
  out.write(reinterpret_cast<const char*>(r.values.data()), static_cast<std::streamsize>(r.values.size() * sizeof(double)));
  putString(out, r.mode);
  putString(out, r.behavior);
  put(out, static_cast<std::uint32_t>(r.events.size()));
  for (const Event& e : r.events) {
    put(out, e.t);
    putString(out, e.kind);
    putString(out, e.detail);
  }
}

TelemetryLog readLog(std::istream& in) {
  char magic[4];
  if (!in.read(magic, 4) || std::memcmp(magic, "KLOG", 4) != 0) throw std::runtime_error("not a Kestrel telemetry log");
  const auto version = get<std::uint32_t>(in);
  if (version != kLogVersion) throw std::runtime_error("telemetry log version " + std::to_string(version) + " is not supported");
  TelemetryLog log;
  const auto n = get<std::uint32_t>(in);
  if (n > 4096) throw std::runtime_error("telemetry log is corrupt");
  for (std::uint32_t i = 0; i < n; ++i) log.columns.push_back(getString(in));
  while (in.peek() != std::char_traits<char>::eof()) {
    LogRecord r;
    r.step = get<std::uint32_t>(in);
    r.values.resize(n);
    for (double& v : r.values) v = get<double>(in);
    r.mode = getString(in);
    r.behavior = getString(in);
    const auto events = get<std::uint32_t>(in);
    for (std::uint32_t k = 0; k < events; ++k) {
      Event e;
      e.t = get<double>(in);
      e.kind = getString(in);
      e.detail = getString(in);
      r.events.push_back(std::move(e));
    }
    log.records.push_back(std::move(r));
  }
  return log;
}

Divergence firstDivergence(const TelemetryLog& a, const TelemetryLog& b, double tolerance) {
  if (a.columns != b.columns) throw std::runtime_error("the logs have different columns");
  const auto differ = [tolerance](double x, double y) {
    if (std::isnan(x) || std::isnan(y)) return std::isnan(x) != std::isnan(y);
    return !(std::abs(x - y) <= tolerance);
  };
  const std::size_t common = std::min(a.records.size(), b.records.size());
  for (std::size_t k = 0; k < common; ++k) {
    const LogRecord& x = a.records[k];
    const LogRecord& y = b.records[k];
    const double t = x.values.empty() ? 0.0 : x.values[0];
    if (x.step != y.step) return {true, k, t, "step", std::to_string(x.step), std::to_string(y.step)};
    for (std::size_t c = 0; c < a.columns.size(); ++c) {
      if (differ(x.values[c], y.values[c])) return {true, k, t, a.columns[c], show(x.values[c]), show(y.values[c])};
    }
    if (x.mode != y.mode) return {true, k, t, "mode", x.mode, y.mode};
    if (x.behavior != y.behavior) return {true, k, t, "behavior", x.behavior, y.behavior};
    for (std::size_t e = 0; e < std::max(x.events.size(), y.events.size()); ++e) {
      const std::string ex = e < x.events.size() ? show(x.events[e]) : "(none)";
      const std::string ey = e < y.events.size() ? show(y.events[e]) : "(none)";
      if (e >= x.events.size() || e >= y.events.size() || differ(x.events[e].t, y.events[e].t) ||
          x.events[e].kind != y.events[e].kind || x.events[e].detail != y.events[e].detail) {
        return {true, k, t, "event", ex, ey};
      }
    }
  }
  if (a.records.size() != b.records.size()) {
    return {true, common, 0.0, "records", std::to_string(a.records.size()), std::to_string(b.records.size())};
  }
  return {};
}

}  // namespace kestrel
