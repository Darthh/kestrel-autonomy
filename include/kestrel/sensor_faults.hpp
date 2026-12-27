#pragma once

#include <array>
#include <optional>
#include <string>
#include <vector>

#include "kestrel/math.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

// One way one sensor goes wrong for a while (scenario key sensor_faults).
struct SensorFault {
  enum class Sensor { Accel, Gyro, Gps, Baro, Mag, Vo, Range };
  // Out: no reading. Stuck: the reading at the start, over and over. Bias: off by `amount`. Drift: off by
  // `amount` more each second. Noise: that much more, 1 sigma. Scale: times `amount`. Spikes: one reading in
  // twenty is off by `amount`, up or down.
  enum class Kind { Out, Stuck, Bias, Drift, Noise, Scale, Spikes };
  Sensor sensor;
  int axis = -1;  // x, y or z of the sensor's reading, -1: all of it
  Kind kind;
  double start, end;  // s
  double amount = 0.0;
  int agent = -1;  // the one drone of a team that has it, -1: every drone
  bool active(double t) const { return t >= start && t < end; }
};

// "gyro.z bias 100-200 0.05, 2:gps out 60-90, ...": [agent:]sensor[.axis] kind start-end [amount]. Throws std::runtime_error.
std::vector<SensorFault> parseSensorFaults(const std::string& text, int agents = 1);

// One set of sensors under the scenario's faults: what each reads while stuck, and its own random numbers,
// which nothing draws from until a fault is at work.
class FaultySensors {
 public:
  explicit FaultySensors(std::uint64_t seed) : rng_(seed) {}
  // Changes a reading of n numbers in place. False if the sensor gives none.
  bool apply(const std::vector<SensorFault>& faults, SensorFault::Sensor sensor, double t, Vec3& reading, int n = 3);

 private:
  Rng rng_;
  std::array<std::optional<Vec3>, 7> held_;
};

}  // namespace kestrel
