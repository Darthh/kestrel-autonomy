// kestrel_bench: time and operator new calls in the filter and rotor hot loops.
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
#include "kestrel/rng.hpp"
#include "kestrel/rotor.hpp"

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
};

template <class F>
Result measure(const std::string& filter, const std::string& op, int reps, F&& body) {
  body();  // warm up
  const long before = g_allocations.load();
  const auto t0 = Clock::now();
  for (int i = 0; i < reps; ++i) body();
  const double us = std::chrono::duration<double, std::micro>(Clock::now() - t0).count() / reps;
  const long allocations = g_allocations.load() - before;  // read before building the result's strings
  return {filter, op, us, allocations};
}

}  // namespace

int main(int argc, char** argv) {
  const bool json = argc > 1 && std::strcmp(argv[1], "--json") == 0;
  std::vector<Result> results;
  for (int count : {4, 6}) {
    RotorSpec spec;
    spec.rotors = count;
    const char* kind = count == 4 ? "quad" : "hex";
    Rotorcraft direct(spec), controlled(spec);
    const std::vector<double> throttle(static_cast<std::size_t>(count), 0.5);
    results.push_back(measure(kind, "direct motors (200 Hz)", 20000, [&] { direct.stepRotors(throttle, 1.0, 1.0, 0.005); }));
    results.push_back(measure(kind, "controller (200 Hz)", 20000, [&] { controlled.step(-gravityNed(), 0.0, 1.0, 1.0, 0.005); }));
  }
  for (const char* kind : {"eskf", "ieskf", "ukf", "iekf"}) {
    NavState x0;
    x0.p = Vec3(0, 0, -40);
    x0.v = Vec3(8, 2, 0);
    auto f = makeFilter(kind, FilterParams{}, x0, defaultStartCov());
    Rng rng(1);
    const Vec3 accel(0.2, -0.1, -9.8), gyro(0.01, -0.02, 0.05);
    const int reps = std::string(kind) == "ukf" ? 2000 : 20000;
    for (int i = 0; i < 64; ++i) f->predict(accel, gyro, 0.005);  // fill the history
    const Measurement gps = gpsMeasurement(f->state().p, 1.5, 3.0);
    const Measurement vo = voMeasurement(nav::predict(Sensor::Vo, f->state(), f->params()), 0.1, 0);
    Measurement vo_late = vo;
    vo_late.delay_steps = 16;  // 80 ms at 200 Hz
    const Measurement drag = dragMeasurement(Vec2(nav::predict(Sensor::Drag, f->state(), f->params())), 0.08);
    results.push_back(measure(kind, "predict (200 Hz)", reps, [&] { f->predict(accel, gyro, 0.005); }));
    results.push_back(measure(kind, "GPS update", reps / 4, [&] { f->update(gps); }));
    results.push_back(measure(kind, "VO update", reps / 4, [&] { f->update(vo); }));
    results.push_back(measure(kind, "VO update, 80 ms late", reps / 20, [&] { f->update(vo_late); }));
    results.push_back(measure(kind, "drag update", reps / 4, [&] { f->update(drag); }));
  }

  if (json) {
    std::printf("[\n");
    for (std::size_t i = 0; i < results.size(); ++i) {
      std::printf("  {\"filter\": \"%s\", \"op\": \"%s\", \"us\": %.3f, \"allocations\": %ld}%s\n", results[i].filter.c_str(),
                  results[i].op.c_str(), results[i].micros, results[i].allocations, i + 1 < results.size() ? "," : "");
    }
    std::printf("]\n");
  } else {
    std::printf("%-6s %-24s %10s %12s\n", "model", "operation", "us/call", "new calls");
    for (const auto& r : results) std::printf("%-6s %-24s %10.2f %12ld\n", r.filter.c_str(), r.op.c_str(), r.micros, r.allocations);
  }
  long total = 0;
  for (const auto& r : results) total += r.allocations;
  return total == 0 ? 0 : 1;  // the hot loop must not allocate
}
