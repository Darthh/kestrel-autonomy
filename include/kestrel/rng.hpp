#pragma once

#include <cstdint>
#include <random>

#include "kestrel/math.hpp"

namespace kestrel {

// Seeded Gaussian source. std::normal_distribution is implementation-defined, so it
// draws different numbers on MSVC and libstdc++; Box-Muller over mt19937_64 does not.
class Rng {
 public:
  explicit Rng(std::uint64_t seed) : seed_(seed), gen_(seed) {}

  // Derivation never consumes a draw, so adding an instrument cannot perturb the others.
  Rng stream(std::uint64_t channel) const { return Rng(seed_ ^ (0x9e3779b97f4a7c15ULL * channel)); }

  double uniform() { return static_cast<double>(gen_() >> 11) * 0x1.0p-53; }

  double normal() {
    if (has_spare_) {
      has_spare_ = false;
      return spare_;
    }
    double u1 = uniform();
    while (u1 <= 0.0) u1 = uniform();
    const double u2 = uniform();
    const double r = std::sqrt(-2.0 * std::log(u1));
    spare_ = r * std::sin(2.0 * kPi * u2);
    has_spare_ = true;
    return r * std::cos(2.0 * kPi * u2);
  }

  double normal(double sigma) { return sigma * normal(); }

  // Braced initialisation evaluates left to right, so the draw order is fixed.
  Vec3 normal3(double sigma) {
    return Vec3{Scalar(normal(sigma)), Scalar(normal(sigma)), Scalar(normal(sigma))};
  }

 private:
  std::uint64_t seed_;
  std::mt19937_64 gen_;
  double spare_ = 0.0;
  bool has_spare_ = false;
};

}  // namespace kestrel
