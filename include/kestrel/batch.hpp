#pragma once

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <exception>
#include <mutex>
#include <thread>
#include <vector>

namespace kestrel {

// Calls fn(i) once for every i in [0, n) on up to `threads` std::threads (the caller's
// included), handing out indices in order as threads free up. Each call must touch only its
// own data: a run (AgentSim, runScenario) shares no mutable state with another, so seeds can
// run side by side and still match a one-thread run bit for bit. Once every call is done,
// rethrows the first exception any of them threw.
template <class Fn>
void parallelFor(std::size_t n, unsigned threads, Fn fn) {
  std::atomic<std::size_t> next{0};
  std::exception_ptr error;
  std::mutex error_mutex;
  auto work = [&] {
    for (std::size_t i = next++; i < n; i = next++) {
      try {
        fn(i);
      } catch (...) {
        const std::lock_guard<std::mutex> lock(error_mutex);
        if (!error) error = std::current_exception();
      }
    }
  };
  std::vector<std::thread> pool;
  const std::size_t count = std::min<std::size_t>(std::max(threads, 1u), n);
  for (std::size_t t = 1; t < count; ++t) pool.emplace_back(work);
  work();
  for (auto& t : pool) t.join();
  if (error) std::rethrow_exception(error);
}

}  // namespace kestrel
