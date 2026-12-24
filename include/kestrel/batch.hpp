#pragma once

#include <algorithm>
#include <atomic>
#include <charconv>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <mutex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <unordered_set>
#include <vector>

namespace kestrel {

inline std::uint64_t parseSeed(const std::string& text) {
  std::uint64_t seed = 0;
  const auto end = text.data() + text.size();
  const auto result = std::from_chars(text.data(), end, seed);
  if (result.ec != std::errc{} || result.ptr != end) throw std::runtime_error("invalid seed '" + text + "'");
  return seed;
}

// "1-20" or "1,4,9" (or a mix) -> the seeds in order.
inline std::vector<std::uint64_t> parseSeeds(const std::string& spec) {
  std::vector<std::uint64_t> seeds;
  std::unordered_set<std::uint64_t> seen;
  if (spec.empty() || spec.back() == ',') throw std::runtime_error("seeds need a nonempty list, such as 1-20 or 1,4,9");
  std::istringstream in(spec);
  for (std::string item; std::getline(in, item, ',');) {
    const auto dash = item.find('-');
    const std::uint64_t a = parseSeed(item.substr(0, dash));
    const std::uint64_t b = dash == std::string::npos ? a : parseSeed(item.substr(dash + 1));
    if (b < a || b - a > 1000000) throw std::runtime_error("bad seed range '" + item + "'");
    for (std::uint64_t k = a;; ++k) {
      if (!seen.insert(k).second) throw std::runtime_error("duplicate seed " + std::to_string(k));
      seeds.push_back(k);
      if (k == b) break;  // stop before incrementing UINT64_MAX
    }
  }
  return seeds;
}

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
