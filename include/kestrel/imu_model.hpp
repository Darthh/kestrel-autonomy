#pragma once

#include <cmath>
#include <stdexcept>

#include "kestrel/rng.hpp"
#include "kestrel/sensors.hpp"

namespace kestrel {

// Independent implementation of the RotorS ADIS16448 model. Parameters, derivation
// and upstream version are linked in docs/RECORDINGS.md. SensorSpec and the filter
// use per-sample standard deviations at imu_rate, the source uses noise densities.
inline void useRotorS(SensorSpec& spec) {
  spec.rotors_imu = true;
  spec.accel_noise = 0.004 * std::sqrt(spec.imu_rate);
  spec.gyro_noise = (70.0 / 3600.0) * (kPi / 180.0) * std::sqrt(spec.imu_rate);
  spec.accel_bias0 = 0.196;
  spec.gyro_bias0 = 0.5 * kPi / 180.0;
  spec.accel_bias_rw = 0.006;
  spec.gyro_bias_rw = (8.0 / 3600.0) * (kPi / 180.0);
}

struct ImuOffset {
  Vec3 accel = Vec3::Zero();  // m/s^2
  Vec3 gyro = Vec3::Zero();   // rad/s
};

inline ImuOffset turnOn(const SensorSpec& spec, Rng& rng) {
  return {rng.normal3(spec.accel_bias0), rng.normal3(spec.gyro_bias0)};
}

// Exact first-order Gauss-Markov transition around a fixed turn-on offset.
// expm1 preserves the variance even on a short fractional sampling interval.
inline Vec3 correlatedBias(const Vec3& bias, const Vec3& offset, double tau, double rw, double dt, Rng& rng) {
  const double sigma = rw * std::sqrt(-0.5 * tau * std::expm1(-2.0 * dt / tau));
  return offset + std::exp(-dt / tau) * (bias - offset) + rng.normal3(sigma);
}

// Advance bias and draw sensor noise in a fixed order for paired simulations.
inline ImuOffset sampleRotorS(const SensorSpec& spec, const ImuOffset& offset, Vec3& ba, Vec3& bg, double dt, Rng& rng) {
  if (!(dt > 0.0) || !std::isfinite(dt)) throw std::invalid_argument("invalid IMU interval");
  ba = correlatedBias(ba, offset.accel, 300.0, spec.accel_bias_rw, dt, rng);
  bg = correlatedBias(bg, offset.gyro, 1000.0, spec.gyro_bias_rw, dt, rng);
  const double scale = 1.0 / std::sqrt(dt * spec.imu_rate);
  return {ba + rng.normal3(spec.accel_noise * scale), bg + rng.normal3(spec.gyro_noise * scale)};
}

struct ImuSample {
  Vec3 accel;  // specific force, body frame
  Vec3 gyro;   // angular rate, body frame
};

// What one IMU reads of the true specific force and rate; its bias then walks on. The draw order
// is part of every replay.
inline ImuSample measureImu(const SensorSpec& spec, const ImuOffset& turn_on, const ImuSample& ideal, Vec3& ba, Vec3& bg,
                            double dt, Rng& rng) {
  if (spec.rotors_imu) {
    const auto error = sampleRotorS(spec, turn_on, ba, bg, dt, rng);
    return {ideal.accel + error.accel, ideal.gyro + error.gyro};
  }
  const Vec3 accel = ideal.accel + ba + rng.normal3(spec.accel_noise);
  const Vec3 gyro = ideal.gyro + bg + rng.normal3(spec.gyro_noise);
  ba += rng.normal3(spec.accel_bias_rw * std::sqrt(dt));
  bg += rng.normal3(spec.gyro_bias_rw * std::sqrt(dt));
  return {accel, gyro};
}

}  // namespace kestrel
