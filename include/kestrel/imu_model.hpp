#pragma once

#include <algorithm>
#include <array>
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

// The default noise plus what an autopilot's IMU adds to it on a real airframe (ImuErrors below).
// Bosch's BMI088 page gives the drift with temperature (0.2 mg/K, 0.015 deg/s/K) and the range
// (24 g); 1 % is TDK's sensitivity error for the ICM-20602. The gyro vibration is what
// the real S500 log in docs/REFERENCE.md shows, and the accelerometer's is well inside the 30 m/s^2
// ArduPilot calls acceptable. Alignment and warm-up are assumptions.
inline void useMems(SensorSpec& spec) {
  spec.accel_scale = spec.gyro_scale = 0.01;
  spec.imu_misalign = 0.5;
  spec.accel_temp = 0.0002 * kGravity;
  spec.gyro_temp = 0.015 * kPi / 180.0;
  spec.imu_warmup = 20.0;
  spec.vib_accel = 10.0;
  spec.vib_gyro = 1.0;
  spec.accel_range = 24.0 * kGravity;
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

// The errors of one IMU that its noise figures leave out: scale and alignment of each axis, bias
// that drifts as the board warms up, the rotors' vibration, and saturation. The sensor samples at
// 8 times the output rate and averages, as an autopilot's driver does, so most of the vibration
// at twice the rotors' speed goes; at their speed it stays in the readings, as in real logs, and
// what it does to the estimate comes from aliasing and from clipped peaks shifting the average.
// The gyro never saturates here: changing to wing flight turns the simple vehicle within one tick,
// far beyond any gyro's range, and a clipped reading would lose that turn for good.
// shortcut: the airframe itself does not shake, so there is no coning or sculling; needed if the
// vibration should also move the vehicle.
class ImuErrors {
 public:
  // Takes a copy of its owner's stream and only seeds its own from it, so that switching the
  // errors on leaves every other draw of the flight alike.
  ImuErrors(const SensorSpec& spec, Rng rng) : spec_(spec) {
    rng = Rng(static_cast<std::uint64_t>(rng.uniform() * 0x1.0p53));
    const auto axes = [&](double scale) {
      const double tilt = spec.imu_misalign * kPi / 180.0;
      Mat3 m = Mat3::Identity();
      for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) m(i, j) += rng.normal(i == j ? scale : tilt);
      return m;
    };
    accel_axes_ = axes(spec.accel_scale);
    gyro_axes_ = axes(spec.gyro_scale);
    accel_temp_ = rng.normal3(spec.accel_temp);
    gyro_temp_ = rng.normal3(spec.gyro_temp);
    for (Rotor& r : rotors_) {
      r.speed = 1.0 + rng.normal(0.03);
      for (int h = 0; h < 2; ++h) {
        // Unit variance per axis over the rotors, a fifth of it at the blade-pass frequency.
        const double share = std::sqrt((h == 0 ? 0.8 : 0.2) * 2.0 / static_cast<double>(rotors_.size()));
        r.accel[h] = rng.normal3(share * spec.vib_accel);
        r.gyro[h] = rng.normal3(share * spec.vib_gyro);
        r.phase[h] = 2.0 * kPi * rng.uniform();
      }
    }
  }

  // `reading` as this IMU gives it. `thrust`: the rotors' thrust over the weight; a rotor's speed
  // goes with its root, and the force of its imbalance with the speed squared.
  ImuSample apply(const ImuSample& reading, double thrust, double dt) {
    constexpr double kWarmupTau = 300.0;  // s
    t_ += dt;
    const double warmed = spec_.imu_warmup * -std::expm1(-t_ / kWarmupTau);
    const Vec3 accel = accel_axes_ * reading.accel + warmed * accel_temp_;
    const Vec3 gyro = gyro_axes_ * reading.gyro + warmed * gyro_temp_;
    const double turn = 2.0 * kPi * spec_.vib_freq * std::sqrt(std::max(0.0, thrust)) * dt / kOversample;
    ImuSample sum{Vec3::Zero(), Vec3::Zero()};
    for (int k = 0; k < kOversample; ++k) {
      Vec3 a = accel, g = gyro;
      for (Rotor& r : rotors_) {
        r.angle = std::fmod(r.angle + turn * r.speed, 2.0 * kPi);
        for (int h = 0; h < 2; ++h) {
          const double s = thrust * std::sin((h + 1) * r.angle + r.phase[h]);
          a += s * r.accel[h];
          g += s * r.gyro[h];
        }
      }
      if (spec_.accel_range > 0.0) a = a.cwiseMin(spec_.accel_range).cwiseMax(-spec_.accel_range).eval();
      sum.accel += a;
      sum.gyro += g;
    }
    return {sum.accel / kOversample, sum.gyro / kOversample};
  }

 private:
  static constexpr int kOversample = 8;
  struct Rotor {
    double speed = 1.0, angle = 0.0;
    std::array<Vec3, 2> accel, gyro;  // amplitude at the rotor's speed and at twice it
    std::array<double, 2> phase{};
  };

  SensorSpec spec_;
  Mat3 accel_axes_, gyro_axes_;
  Vec3 accel_temp_, gyro_temp_;  // per deg C
  std::array<Rotor, 4> rotors_;
  double t_ = 0.0;
};

}  // namespace kestrel
