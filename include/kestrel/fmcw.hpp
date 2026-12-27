#pragma once

#include <array>
#include <cstdint>
#include <limits>
#include <optional>
#include <vector>

#include "kestrel/math.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

// A frequency-modulated radar altimeter, and a repeater that plays its chirps back late, so that the
// ground seems further down than it is. It sweeps 100 MHz at 4.3 GHz. An echo from r metres beats
// against the chirp that is going out at a frequency that grows with r, so the spectrum of the beat is
// a profile of the echoes by range.
class RadarAltimeter {
 public:
  static constexpr int kBins = 256, kChirps = 8;  // of a profile, and in one look
  static constexpr double kBin = 1.5;             // m: the speed of light over twice the sweep
  struct Echo {
    double range = 0.0, snr = 0.0;  // m to its near edge, dB
    // What tells the ground from a repeater: its echo trails off over the ranges at the edge of the
    // beam, it flickers as its many points add up differently each chirp, and it is no stronger than
    // its range allows. The echo's tail (dB / 10), flicker (0 steady to about 0.5) and excess (dB / 10).
    std::array<double, 3> f{};
    double real = 1.0;  // the chance that it is the ground
  };
  struct Look {
    std::array<float, kBins> profile{};  // dB above the noise
    std::vector<Echo> echoes;            // the strongest first
    double height = std::numeric_limits<double>::quiet_NaN();  // m, or none that it believes
  };

  explicit RadarAltimeter(std::uint64_t seed) : rng_(seed) {}
  // One look down from `height` m at velocity v. A repeater adds `late` m to the range. With `check`
  // the altimeter takes the nearest echo that it believes is the ground, without it the strongest.
  const Look& look(double height, const Vec3& v, std::optional<double> late, bool check);
  const Look& last() const { return look_; }

 private:
  Rng rng_;
  double soil_ = 0.0, boost_ = 0.0;  // dB: how the ground here and the repeater differ from the average
  Look look_;
};

}  // namespace kestrel
