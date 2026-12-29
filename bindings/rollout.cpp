// Kestrel's rotor model flown open loop over recorded flights, for tools/kestrel_tools/predict.py.
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#include "kestrel/batch.hpp"
#include "kestrel/config.hpp"
#include "kestrel/rollout.hpp"
#include "kestrel/scenario.hpp"

namespace py = pybind11;
using namespace kestrel;

namespace {
using Table = py::array_t<double, py::array::c_style | py::array::forcecast>;
constexpr int kState = 13;  // position, velocity, quaternion (w x y z), body rates

// The profile's airframe as Vehicle::setRotorModel completes it.
RotorSpec airframe(const std::string& profile) {
  const Scenario s = Scenario::fromConfig(Config::parse(profile, "profile"));
  RotorSpec spec = s.rotor_spec;
  spec.thrust_to_weight = s.thrust_to_weight;
  spec.motor_tau = s.motor_tau;
  spec.drag_k = s.sensors.drag_k;
  return spec;
}

// One prediction of `horizon` steps from each listed row of a recording: an array starts x horizon x 13.
py::array_t<double> predict(const std::string& profile, const Table& states, const Table& rotors, const std::vector<int>& starts,
                            int horizon, double dt, bool measured,
                            const std::array<double, 2>& trust, const std::array<double, 2>& balance) {
  const RotorSpec spec = airframe(profile);
  if (!(dt > 0.0 && dt <= 0.1) || horizon < 1) throw std::invalid_argument("dt must be in (0, 0.1] s and the horizon at least 1");
  if (states.ndim() != 2 || states.shape(1) != kState || rotors.ndim() != 2 || rotors.shape(1) != spec.rotors ||
      rotors.shape(0) != states.shape(0))
    throw std::invalid_argument("expected N x 13 states and N x rotors inputs");
  for (const int i : starts)
    if (i < 0 || static_cast<py::ssize_t>(i) + horizon > states.shape(0))
      throw std::out_of_range("a start leaves too few rows for the horizon");
  py::array_t<double> result({static_cast<py::ssize_t>(starts.size()), static_cast<py::ssize_t>(horizon), static_cast<py::ssize_t>(kState)});
  const double *x = states.data(), *u = rotors.data();
  std::vector<double> giving;  // the commands of the whole recording through the motor lag
  if (!measured) {
    giving.assign(u, u + rotors.size());
    const double follow = spec.motor_tau > 0.0 ? -std::expm1(-dt / spec.motor_tau) : 1.0;
    for (std::size_t i = static_cast<std::size_t>(spec.rotors); i < giving.size(); ++i) {
      const double before = giving[i - static_cast<std::size_t>(spec.rotors)];
      giving[i] = before + (giving[i] - before) * follow;
    }
  }
  double* to = result.mutable_data();
  {
    py::gil_scoped_release release;
    parallelFor(starts.size(), std::max(1u, std::thread::hardware_concurrency()), [&](std::size_t n) {
      const double* r = x + static_cast<std::ptrdiff_t>(starts[n]) * kState;
      Motion start;
      start.p = Vec3(r[0], r[1], r[2]);
      start.v = Vec3(r[3], r[4], r[5]);
      start.q = Quat(r[6], r[7], r[8], r[9]).normalized();
      start.w = Vec3(r[10], r[11], r[12]);
      std::vector<Motion> out(static_cast<std::size_t>(horizon));
      rollout(spec, start, u + static_cast<std::ptrdiff_t>(starts[n]) * spec.rotors, horizon, dt,
              Reading{measured, measured ? nullptr : giving.data() + static_cast<std::ptrdiff_t>(starts[n]) * spec.rotors, Vec2(trust[0], trust[1]), Vec2(balance[0], balance[1])}, out.data());
      double* w = to + static_cast<std::ptrdiff_t>(n) * horizon * kState;
      for (const Motion& m : out) {
        for (const double value : {m.p.x(), m.p.y(), m.p.z(), m.v.x(), m.v.y(), m.v.z(), m.q.w(), m.q.x(), m.q.y(), m.q.z(),
                                   m.w.x(), m.w.y(), m.w.z()})
          *w++ = value;
      }
    });
  }
  return result;
}
}  // namespace

void bindRollout(py::module_& m) {
  // How far the airframe leans (rad) and its shaft power over a hover's, flying level at a speed (m/s) in still air.
  m.def("level_flight", [](const std::string& profile, double speed) {
    const LevelFlight f = levelFlight(airframe(profile), speed);
    return py::make_tuple(f.tilt, f.power);
  }, py::arg("profile"), py::arg("speed"));
  m.def("predict", &predict, py::arg("profile"), py::arg("states"), py::arg("rotors"), py::arg("starts"), py::arg("horizon"),
        py::arg("dt"), py::arg("measured") = true, py::arg("trust") = std::array<double, 2>{1.0, 1.0},
        py::arg("balance") = std::array<double, 2>{0.0, 0.0});
}
