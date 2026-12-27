#include "kestrel/sensor_faults.hpp"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <sstream>
#include <stdexcept>

namespace kestrel {
namespace {

using Sensor = SensorFault::Sensor;
using Kind = SensorFault::Kind;

constexpr const char* kSensors[] = {"accel", "gyro", "gps", "baro", "mag", "vo", "range"};
constexpr const char* kKinds[] = {"out", "stuck", "bias", "drift", "noise", "scale", "spikes"};
constexpr double kSpikeChance = 0.05;

template <std::size_t N>
int indexOf(const char* const (&names)[N], const std::string& name) {
  const auto it = std::find(std::begin(names), std::end(names), name);
  return it == std::end(names) ? -1 : static_cast<int>(it - std::begin(names));
}

}  // namespace

std::vector<SensorFault> parseSensorFaults(const std::string& text, int agents) {
  std::vector<SensorFault> out;
  if (text == "none") return out;
  std::istringstream items(text);
  std::string item;
  while (std::getline(items, item, ',')) {
    const auto fail = [&](const std::string& why) {
      throw std::runtime_error("sensor_faults: " + why + " in '" + item + "'; an entry is '[agent:]sensor[.axis] kind start-end [amount]'");
    };
    std::istringstream in(item);
    std::string sensor, kind, rest;
    SensorFault f{};
    char dash = 0;
    if (!(in >> sensor >> kind >> f.start >> dash >> f.end) || dash != '-') fail("cannot read the sensor, kind and times");
    if (const auto colon = sensor.find(':'); colon != std::string::npos) {
      const std::string agent = sensor.substr(0, colon);
      sensor.erase(0, colon + 1);
      if (agent.empty() || agent.size() > 3 || agent.find_first_not_of("0123456789") != std::string::npos || std::stoi(agent) >= agents) fail("no such drone");
      f.agent = std::stoi(agent);
    }
    const auto dot = sensor.find('.');
    f.axis = -1;
    if (dot != std::string::npos) {
      const std::string axis = sensor.substr(dot + 1);
      sensor.resize(dot);
      if (axis != "x" && axis != "y" && axis != "z") fail("the axis must be x, y or z");
      f.axis = axis[0] - 'x';
    }
    const int s = indexOf(kSensors, sensor), k = indexOf(kKinds, kind);
    if (s < 0) fail("no such sensor (accel, gyro, gps, baro, mag, vo, range)");
    if (k < 0) fail("no such kind (out, stuck, bias, drift, noise, scale, spikes)");
    f.sensor = static_cast<Sensor>(s);
    f.kind = static_cast<Kind>(k);
    if (!(f.start >= 0.0 && f.end > f.start)) fail("needs 0 <= start < end");
    const bool single = f.sensor == Sensor::Baro || f.sensor == Sensor::Mag || f.sensor == Sensor::Range;
    if (single && f.axis >= 0) fail("that sensor reads one number and has no axes");
    const bool wants = f.kind != Kind::Out && f.kind != Kind::Stuck;
    if (wants && !(in >> f.amount && std::isfinite(f.amount))) fail("needs an amount");
    if (f.kind == Kind::Out && f.axis >= 0) fail("a sensor goes out as a whole");
    if (f.kind == Kind::Out && (f.sensor == Sensor::Accel || f.sensor == Sensor::Gyro)) fail("an IMU that stops repeats its last reading: use stuck");
    if ((f.kind == Kind::Noise || f.kind == Kind::Spikes) && f.amount < 0.0) fail("the amount must not be negative");
    if (in >> rest) fail("unexpected '" + rest + "'");
    out.push_back(f);
  }
  return out;
}

bool FaultySensors::apply(const std::vector<SensorFault>& faults, Sensor sensor, double t, Vec3& reading, int n) {
  bool stuck = false, gives = true;
  auto& held = held_[static_cast<std::size_t>(sensor)];
  for (const SensorFault& f : faults) {
    if (f.sensor != sensor || !f.active(t)) continue;
    if (f.kind == Kind::Out) gives = false;
    if (f.kind == Kind::Stuck) {
      stuck = true;
      if (!held) held = reading;
    }
    const Vec3 frozen = held.value_or(reading);
    const int first = f.axis < 0 ? 0 : f.axis, last = f.axis < 0 ? n - 1 : f.axis;
    for (int i = first; i <= last; ++i) {
      Scalar& x = reading(i);
      switch (f.kind) {
        case Kind::Out: break;
        case Kind::Stuck: x = frozen(i); break;
        case Kind::Bias: x += f.amount; break;
        case Kind::Drift: x += f.amount * (t - f.start); break;
        case Kind::Noise: x += rng_.normal(f.amount); break;
        case Kind::Scale: x *= f.amount; break;
        case Kind::Spikes:
          if (rng_.uniform() < kSpikeChance) x += rng_.uniform() < 0.5 ? -f.amount : f.amount;
          break;
      }
    }
  }
  if (!stuck) held.reset();
  return gives;
}

}  // namespace kestrel
