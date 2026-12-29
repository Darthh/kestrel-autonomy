// kestrel_bench: cost of each filter operation and proof that the hot loop never allocates.
//
//   kestrel_bench [--json]
//
// Allocations are counted by replacing the global operator new in this executable only.

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <new>
#include <string>
#include <vector>

#include "kestrel/nav_filter.hpp"

namespace {
std::atomic<long> g_allocations{0};
}  // namespace

void* operator new(std::size_t n) {
  ++g_allocations;
  if (void* p = std::malloc(n ? n : 1)) return p;
  throw std::bad_alloc();
}
void* operator new(std::size_t n, std::align_val_t a) {
  ++g_allocations;
  const std::size_t align = static_cast<std::size_t>(a);
#ifdef _MSC_VER
  if (void* p = _aligned_malloc(n ? n : 1, align)) return p;
#else
  if (void* p = std::aligned_alloc(align, ((n ? n : 1) + align - 1) / align * align)) return p;
#endif
  throw std::bad_alloc();
}
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete(void* p, std::align_val_t) noexcept {
#ifdef _MSC_VER
  _aligned_free(p);
#else
  std::free(p);
#endif
}
void operator delete(void* p, std::size_t, std::align_val_t a) noexcept { operator delete(p, a); }

using namespace kestrel;
using Clock = std::chrono::steady_clock;

namespace {

struct Result {
  std::string filter, op;
  double micros;
  long allocations;
  int calls, accepted, expected;
};

template <class F>
Result measure(const NavFilter& warm, const std::string& op, int reps, F&& body, bool expect = true) {
  body(*warm.clone());
  Clock::duration elapsed{};
  long allocations = 0;
  int accepted = 0;
  for (int i = 0; i < reps; ++i) {
    // Every observation sees the same prior. Copying the checkpoint is outside both counters.
    auto f = warm.clone();
    const long before = g_allocations.load();
    const auto t0 = Clock::now();
    const bool ok = body(*f);
    elapsed += Clock::now() - t0;
    allocations += g_allocations.load() - before;
    accepted += ok;
  }
  return {warm.name(), op, std::chrono::duration<double, std::micro>(elapsed).count() / reps,
          allocations, reps, accepted, expect ? reps : 0};
}

}  // namespace

int main(int argc, char** argv) {
  const bool json = argc > 1 && std::strcmp(argv[1], "--json") == 0;
  std::vector<Result> results;
  for (const char* kind : {"eskf", "ieskf", "ukf", "iekf"}) {
    NavState x0;
    x0.p = Vec3(0, 0, -40);
    x0.v = Vec3(8, 2, 0);
    auto f = makeFilter(kind, FilterParams{}, x0, defaultStartCov());
    const Vec3 accel(0.2, -0.1, -9.8), gyro(0.01, -0.02, 0.05);
    const int reps = std::string(kind) == "ukf" ? 500 : 5000;
    for (int i = 0; i < 48; ++i) f->predict(accel, gyro, 0.005);
    const Measurement vo_late = voMeasurement(nav::predict(Sensor::Vo, f->state(), f->params()), 0.1, 16);
    for (int i = 0; i < 16; ++i) f->predict(accel, gyro, 0.005);
    const Measurement gps = gpsMeasurement(f->state().p, 1.5, 3.0);
    const Measurement outlier = gpsMeasurement(f->state().p + Vec3(100, 0, 0), 1.5, 3.0);
    const Measurement vo = voMeasurement(nav::predict(Sensor::Vo, f->state(), f->params()), 0.1, 0);
    const Measurement drag = dragMeasurement(Vec2(nav::predict(Sensor::Drag, f->state(), f->params())), 0.08);
    results.push_back(measure(*f, "predict (200 Hz)", reps, [&](NavFilter& state) {
      state.predict(accel, gyro, 0.005);
      return true;
    }));
    results.push_back(measure(*f, "GPS update", reps, [&](NavFilter& state) { return state.update(gps); }));
    results.push_back(measure(*f, "VO update", reps, [&](NavFilter& state) { return state.update(vo); }));
    results.push_back(measure(*f, "VO update, 80 ms late", reps / 5, [&](NavFilter& state) { return state.update(vo_late); }));
    results.push_back(measure(*f, "drag update", reps, [&](NavFilter& state) { return state.update(drag); }));
    results.push_back(measure(*f, "GPS rejection", reps, [&](NavFilter& state) { return state.update(outlier); }, false));
  }

  if (json) {
    std::printf("[\n");
    for (std::size_t i = 0; i < results.size(); ++i) {
      const auto& r = results[i];
      std::printf("  {\"filter\": \"%s\", \"op\": \"%s\", \"us\": %.3f, \"allocations\": %ld, \"accepted\": %d, \"calls\": %d}%s\n",
                  r.filter.c_str(), r.op.c_str(), r.micros, r.allocations, r.accepted, r.calls, i + 1 < results.size() ? "," : "");
    }
    std::printf("]\n");
  } else {
    std::printf("%-6s %-24s %10s %12s %15s\n", "filter", "operation", "us/call", "allocations", "accepted/calls");
    for (const auto& r : results) std::printf("%-6s %-24s %10.2f %12ld %9d/%d\n", r.filter.c_str(), r.op.c_str(), r.micros, r.allocations, r.accepted, r.calls);
  }
  for (const auto& r : results) if (r.allocations || r.accepted != r.expected) return 1;
  return 0;
}
