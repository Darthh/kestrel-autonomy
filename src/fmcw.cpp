#include "kestrel/fmcw.hpp"

#include <algorithm>
#include <cmath>
#include <complex>

namespace kestrel {
namespace {

constexpr double kWave = 0.0697;       // m, at 4.3 GHz
constexpr double kChirpTime = 0.005;   // s from one chirp to the next
constexpr int kPoints = 40;            // of the ground that echo in one look
constexpr double kBeam = 0.7;          // tangent of the half-angle of the beam (35 degrees)
constexpr double kSnr100 = 45.0;       // dB of the average ground from 100 m
constexpr double kSoil = 4.0;          // dB, 1-sigma: how well the ground reflects changes from place to place
constexpr double kRepeater = 7.0, kRepeaterSpread = 3.0;  // dB that a repeater is stronger than the average ground
constexpr double kEdge = 0.063;        // the near edge of an echo is 12 dB below its peak
constexpr int kGap = 2;                // bins that may fade within one echo
// The points right below fade now and then, and then the echo starts further out: measured with Radar.MeasuresHeightAndLosesNoLook.
constexpr double kFade = 0.992, kRough = 0.3;
constexpr double kShort = 15.0;        // m: from so near the ground's echo is as short as a repeater's, but a repeater's is never the nearer
constexpr double kLeast = 13.0;        // dB: weaker than this is noise
// Fitted to simulated looks by logistic regression: tail, flicker, excess and a constant.
// Radar.TheEchoCheckIsAsGoodAsAFreshFit (tests/test_fmcw.cpp) fits them again.
constexpr std::array<double, 4> kWeights{1.013, 11.80, -4.558, 3.379};

double expected(double range) { return kSnr100 - 20.0 * std::log10(range / 100.0); }

}  // namespace

const RadarAltimeter::Look& RadarAltimeter::look(double height, const Vec3& v, std::optional<double> late, bool check) {
  using Complex = std::complex<double>;
  static thread_local std::array<std::array<Complex, kBins>, kChirps> beat;
  for (auto& chirp : beat) {
    for (Complex& c : chirp) c = std::sqrt(0.5) * Complex(rng_.normal(), rng_.normal());
  }
  // An echo is a tone. Under a Hann window its spectrum touches the bins within two of its range.
  const auto add = [&](double range, double amplitude, double phase, double closing) {
    const double at = range / kBin;
    for (int c = 0; c < kChirps; ++c) {
      const Complex tone = std::polar(amplitude, phase + 4.0 * kPi / kWave * closing * kChirpTime * c + kPi * at);
      for (int k = std::max(0, static_cast<int>(std::ceil(at - 2.0))); k <= std::min(kBins - 1, static_cast<int>(at + 2.0)); ++k) {
        const double d = k - at, one = 1.0 - d * d;
        const double w = std::abs(d) < 1e-6 ? 1.0 : (std::abs(one) < 1e-6 ? 0.5 : std::sin(kPi * d) / (kPi * d * one));
        beat[static_cast<std::size_t>(c)][static_cast<std::size_t>(k)] += (k % 2 == 0 ? w : -w) * tone;
      }
    }
  };
  height = std::max(height, 0.5);
  const auto wander = [&](double& dB, double sigma) { dB = 0.95 * dB + rng_.normal(sigma * std::sqrt(1.0 - sq(0.95))); };
  wander(soil_, kSoil);
  const double ground = std::pow(10.0, (expected(height) + soil_) / 20.0) / std::sqrt(0.25 * kPoints);
  for (int i = 0; i < kPoints; ++i) {
    const double out = kBeam * std::sqrt(rng_.uniform()), way = 2.0 * kPi * rng_.uniform(), slant = std::sqrt(1.0 + sq(out));
    const Vec3 to(out * std::cos(way) / slant, out * std::sin(way) / slant, 1.0 / slant);
    // Weaker towards the edge of the beam and with range.
    const double a = ground * std::exp(-2.0 * sq(out / kBeam)) / sq(slant) * std::sqrt(-std::log(1.0 - rng_.uniform()));
    add(height * slant + std::abs(rng_.normal(0.4)), a, 2.0 * kPi * rng_.uniform(), v.dot(to));
  }
  if (late) {
    wander(boost_, kRepeaterSpread);
    add(height + *late, std::pow(10.0, (expected(height) + kRepeater + boost_) / 20.0), 2.0 * kPi * rng_.uniform(), v.z());
  }

  std::array<double, kBins> power{};
  for (std::size_t k = 0; k < power.size(); ++k) {
    for (const auto& chirp : beat) power[k] += std::norm(chirp[k]) / kChirps;
    look_.profile[k] = static_cast<float>(10.0 * std::log10(power[k]));
  }
  look_.echoes.clear();
  std::array<double, kBins> left = power;
  while (look_.echoes.size() < 3) {
    const auto peak = static_cast<int>(std::max_element(left.begin(), left.end()) - left.begin());
    const auto at = [&](int k) { return power[static_cast<std::size_t>(std::clamp(k, 0, kBins - 1))]; };
    Echo e;
    e.snr = 10.0 * std::log10(at(peak));
    if (left[static_cast<std::size_t>(peak)] <= 0.0 || e.snr < kLeast) break;
    // Its near edge, which is the ground straight below, 1.4 bins into the slope of the window.
    int edge = peak;
    for (int k = peak - 1; k >= 0 && k >= edge - 1 - kGap; --k) {
      if (at(k) > kEdge * at(peak)) edge = k;
    }
    const double low = edge > 0 ? at(edge - 1) : 0.0, high = at(edge);
    e.range = (edge + 1.4 - (high - kEdge * at(peak)) / std::max(high - low, 1e-9)) * kBin * kFade - kRough;
    e.range = std::max(0.0, e.range);
    double tail = 0.0, mean = 0.0, square = 0.0;
    const int from = peak + 3, to = from + std::max(3, peak / 8);
    for (int k = from; k < to; ++k) tail += at(k) / (to - from);
    for (const auto& chirp : beat) {
      const double a = std::abs(chirp[static_cast<std::size_t>(peak)]);
      mean += a / kChirps;
      square += a * a / kChirps;
    }
    e.f = {std::log10(tail / at(peak)), std::sqrt(std::max(0.0, square - mean * mean)) / mean, 0.1 * (e.snr - expected(std::max(e.range, 1.0)))};
    e.real = 1.0 / (1.0 + std::exp(-(kWeights[0] * e.f[0] + kWeights[1] * e.f[1] + kWeights[2] * e.f[2] + kWeights[3])));
    if (e.range < kShort) e.real = 1.0;
    look_.echoes.push_back(e);
    std::fill(left.begin() + std::max(0, edge - 2), left.begin() + std::min(kBins, peak + 4 + peak / 4), 0.0);  // the rest of the same echo
  }
  look_.height = std::numeric_limits<double>::quiet_NaN();
  for (const Echo& e : look_.echoes) {
    if (!check) {
      look_.height = e.range;
      break;
    }
    if (e.real >= 0.5 && !(look_.height < e.range)) look_.height = e.range;
  }
  return look_;
}

}  // namespace kestrel
