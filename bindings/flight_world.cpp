// Python stepping API for independent policies and local software-in-the-loop processes.
#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
#include <pybind11/stl.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <deque>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/flight_faults.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/vo_queue.hpp"

namespace py = pybind11;
using namespace kestrel;

namespace {
using Triple = std::array<double, 3>;
using Matrix = py::array_t<double, py::array::c_style | py::array::forcecast>;
Triple xyz(const Vec3& v) { return {v.x(), v.y(), v.z()}; }
std::array<double, 4> wxyz(const Quat& q) { return {q.w(), q.x(), q.y(), q.z()}; }

struct Body {
  Rng rng;
  Vehicle vehicle;
  std::unique_ptr<NavFilter> nav;
  ImuSample imu{-gravityNed(), Vec3::Zero()};
  Vec3 gps;
  double gyro_hold = 0.0, baro_hold = 0.0, baro = 0.0, mag_yaw = 0.0;
  bool saturated = false;
  VoQueue vo{rng};
  std::deque<VoFrame> frames;

  Body(const Scenario& s, const Terrain& terrain, const Vec2& start, std::uint64_t seed)
      : rng(seed), vehicle(s.sensors, s.wind, terrain, rng, start), gps(vehicle.truth().p) {
    vehicle.setPayloadFraction(s.payload_fraction);
    vehicle.setMotors(s.thrust_to_weight, s.motor_tau);
    vehicle.setRotorModel(s.rotor_spec);
    vehicle.setGroundEffect(s.ground_effect);
    vehicle.setBattery({s.battery_start, s.battery_drain_hover, s.battery_drain_speed2,
                        s.battery_drain_wing, s.ambient_temp});
    NavState initial;
    initial.p = gps;  // known starting pad
    baro = -gps.z();
    MatN covariance = MatN::Identity() * 1e-4;
    covariance.block<3, 3>(9, 9) *= 25;
    nav = makeFilter(s.filter, simulationFilterParams(s), initial, covariance);
  }

  void advance(const Scenario& s, const std::vector<double>& u, bool motors, long long tick,
               FlightSamples due, const FlightFaults& faults) {
    const auto& spec = s.sensors;
    const double dt = 1.0 / spec.imu_rate;
    if (motors) {
      saturated |= std::any_of(u.begin(), u.end(), [](double value) { return value == 0 || value == 1; });
      imu = vehicle.stepRotors(u, dt);
    } else {
      Vec3 cmd = 1.8 * (Vec3(u[0], u[1], u[2]) - nav->state().v);
      if (cmd.norm() > 5) {
        saturated = true;
        cmd *= 5 / cmd.norm();
      }
      imu = vehicle.step(cmd, dt);
    }
    faults.applyGyro(s, imu.gyro, gyro_hold);
    nav->predict(imu.accel, imu.gyro, dt);
    if (due.gps && faults.gpsValid()) {
      gps = vehicle.gpsPosition() + faults.gps_offset;
      nav->update(gpsMeasurement(gps, spec.gps_sigma_h, spec.gps_sigma_v));
    }
    if (due.vo && faults.voValid())
      vo.capture(spec, tick, vehicle.voVelocity());
    vo.deliver(spec, tick, [&](const VoFrame& f) {
      nav->update(voMeasurement(f.velocity, spec.vo_sigma, f.lag));
    }, [&](const VoFrame& f) {
      frames.push_back(f);
      if (frames.size() > 512) frames.pop_front();
    });
    if (due.baro) {
      baro = faults.barometer(s, vehicle.baroAltitude(), baro_hold);
      nav->update(baroMeasurement(baro, spec.baro_sigma));
    }
    if (due.mag && faults.magValid()) {
      mag_yaw = wrapPi(vehicle.magYaw() + faults.mag_offset);
      nav->update(magMeasurement(mag_yaw, spec.mag_sigma));
    }
  }

  py::dict sample() const {
    const auto& x = vehicle.truth();
    const auto& est = nav->state();
    using namespace pybind11::literals;
    return py::dict("p"_a=xyz(est.p), "v"_a=xyz(est.v), "attitude"_a=wxyz(est.q),
                    "truth"_a=xyz(x.p), "velocity"_a=xyz(x.v), "quaternion"_a=wxyz(x.q),
                    "gyro"_a=xyz(imu.gyro), "accel"_a=xyz(imu.accel), "gps"_a=xyz(gps),
                    "baro"_a=baro, "mag_yaw"_a=mag_yaw,
                    "saturated"_a=saturated, "charge"_a=vehicle.battery().charge(), "ground"_a=vehicle.onGround(),
                    "wind"_a=xyz(x.wind), "touchdown"_a=vehicle.touchdown().rel_speed);
  }
};

class World {
  Scenario s;
  Terrain terrain;
  int hz;
  bool enable_vo;
  long long ticks = 0;
  std::vector<std::unique_ptr<Body>> bodies;
  FlightFaults faults;
  std::string contact;
  std::vector<Vec3> before;
  mutable std::mutex mutex;

  // Never wait with the GIL held for a step that must reacquire it.
  auto access() const {
    std::unique_lock lock(mutex, std::try_to_lock);
    if (!lock) throw std::runtime_error("World already in use by another call");
    return lock;
  }

  double time() const { return static_cast<double>(ticks) / hz; }

  void advance(const std::vector<std::vector<double>>& commands, bool motors) {
    before.clear();
    for (const auto& b : bodies) before.push_back(b->vehicle.truth().p);
    faults.begin(s, time(), [&](auto apply) {
      for (auto& b : bodies) apply(b->vehicle);
    });
    ++ticks;
    const auto due = [this](double rate) {
      return std::floor(ticks * rate / hz) > std::floor((ticks - 1) * rate / hz);
    };
    const auto& spec = s.sensors;
    const FlightSamples samples{due(spec.gps_rate), due(spec.baro_rate), due(spec.mag_rate),
                                enable_vo && due(spec.vo_rate)};
    faults.sample(s, time(), samples);
    for (std::size_t i = 0; i < bodies.size(); ++i) {
      if (s.rotor_wakes) {
        auto others = before;
        others.erase(others.begin() + static_cast<std::ptrdiff_t>(i));
        bodies[i]->vehicle.setWakes(std::move(others));
      }
      bodies[i]->advance(s, commands[i], motors, ticks, samples, faults);
    }
    // Use relative motion through the entire step, including both endpoints.
    for (std::size_t i = 0; i < bodies.size(); ++i) {
      const Vec3 d = bodies[i]->vehicle.truth().p - before[i];
      const auto hit = traceBoxes(s.boxes, before[i], d.normalized(), d.norm(), s.rotor_spec.arm);
      if (hit.object > 0) contact = "vehicle " + std::to_string(i) + " hit object " + std::to_string(hit.object);
      if (s.buildings && s.buildings->touches(bodies[i]->vehicle.truth().p, s.rotor_spec.arm)) contact = "vehicle " + std::to_string(i) + " hit a building";
      for (std::size_t j = 0; j < i; ++j) {
        const Vec3 offset = before[i] - before[j];
        const Vec3 relative = d - (bodies[j]->vehicle.truth().p - before[j]);
        const double f = std::clamp(-offset.dot(relative) / std::max(1e-20, relative.squaredNorm()), 0.0, 1.0);
        if ((offset + f * relative).norm() <= 2 * s.rotor_spec.arm)
          contact = "vehicles " + std::to_string(i) + " and " + std::to_string(j) + " collided";
      }
    }
  }

 public:
  World(const std::string& config, std::uint64_t seed, const std::vector<std::array<double, 2>>& pads, int rate, bool visual_odometry)
      : s(flightScenario(Config::parse(config, "world"), rate, "World", visual_odometry)),
        terrain(s.terrain_amplitude, 7, s.elevation_grid, s.elevation_step), hz(rate), enable_vo(visual_odometry) {
    if (pads.empty() || pads.size() > 32 || s.airframe != "multirotor" || s.rotors != 4)
      throw std::invalid_argument("expected 1..32 quadrotors");
    terrain.setBuildings(s.buildings);
    if (pads.size() > 1 && !s.motor_failures.empty())
      throw std::invalid_argument("World motor_failures require one quadrotor");
    for (const auto& pad : pads) {
      const Vec2 start(pad[0], pad[1]);
      if (!start.allFinite() || start.norm() > 100000) throw std::invalid_argument("invalid pad");
      auto b = std::make_unique<Body>(s, terrain, start, seed++);
      const Vec3 p = b->vehicle.truth().p;
      if (traceBoxes(s.boxes, p, Vec3::Zero(), 0, s.rotor_spec.arm).object > 0 || (s.buildings && s.buildings->touches(p, s.rotor_spec.arm)))
        throw std::invalid_argument("pad inside obstacle");
      for (const auto& prev : bodies)
        if ((prev->vehicle.truth().p - p).norm() <= 2 * s.rotor_spec.arm)
          throw std::invalid_argument("overlapping pads");
      bodies.push_back(std::move(b));
    }
  }
  double elapsed() const {
    const auto guard = access();
    return time();
  }
  std::string collision() const {
    const auto guard = access();
    return contact;
  }
  py::list voFrames() const {
    const auto guard = access();
    using namespace pybind11::literals;
    py::list result;
    for (const auto& b : bodies) {
      py::list frames;
      for (const auto& f : b->frames) {
        frames.append(py::dict("capture_s"_a=double(f.capture)/hz, "reported_s"_a=f.reported,
                               "delivery_s"_a=f.status == "dropped" ? py::none() : py::cast(double(f.delivery)/hz),
                               "lag_ticks"_a=f.lag, "status"_a=f.status));
      }
      result.append(frames);
    }
    return result;
  }
  py::list events() const {
    const auto guard = access();
    using namespace pybind11::literals;
    py::list result;
    for (const auto& e : faults.events) {
      auto row = py::dict("key"_a=e.key, "requested_s"_a=e.requested_s, "applied_s"_a=e.applied_s, "active"_a=e.active);
      if (e.rotor >= 0) row["rotor"] = e.rotor;
      result.append(row);
    }
    return result;
  }
  py::list sample() const {
    const auto guard = access();
    return rows();
  }
  py::list rows() const {
    py::list result;
    for (const auto& b : bodies) {
      auto row = b->sample();
      row["time_s"] = time();
      row["gps_valid"] = !inAny(s.gps_outages, time());
      row["mag_valid"] = !inAny(s.mag_outages, time());
      row["mag_disturbance"] = inAny(s.mag_disturbances, time()) ? s.mag_disturbance : 0.0;
      row["baro_frozen"] = faults.baroFrozen();
      row["baro_bias"] = faults.baroBias(s);
      result.append(row);
    }
    return result;
  }
  void run(const std::vector<std::vector<double>>& actions, int count, bool motors) {
    if (!contact.empty()) throw std::runtime_error("world stopped on contact");
    if (actions.size() != bodies.size() || count < 1 || count > hz)
      throw std::invalid_argument("one action per vehicle, 1 tick through 1 second per step");
    for (const auto& row : actions) {
      if (row.size() != (motors ? 4u : 3u)) throw std::invalid_argument("expected 4 thrusts or 3 velocities");
      for (double u : row)
        if (!std::isfinite(u) || (motors ? u < 0 || u > 1 : std::abs(u) > 20))
          throw std::invalid_argument("thrust outside [0,1] or velocity outside +/-20 m/s");
    }
    py::gil_scoped_release release;
    for (auto& b : bodies) b->saturated = false;
    for (int i = 0; i < count && contact.empty(); ++i) advance(actions, motors);
  }
  py::list step(const std::vector<std::vector<double>>& actions, int count, bool motors) {
    const auto guard = access();
    run(actions, count, motors);
    return rows();
  }
  py::array_t<double> stepArray(const Matrix& actions, int count, bool motors) {
    const auto guard = access();
    const auto u = actions.unchecked<2>();
    if (u.shape(0) != static_cast<py::ssize_t>(bodies.size()) || u.shape(1) != (motors ? 4 : 3))
      throw std::invalid_argument("expected one row of 4 thrusts or 3 velocities per vehicle");
    std::vector<std::vector<double>> commands(bodies.size());
    for (py::ssize_t i = 0; i < u.shape(0); ++i) commands[i].assign(&u(i, 0), &u(i, 0) + u.shape(1));
    py::array_t<double> state({static_cast<int>(bodies.size()), 19});
    run(commands, count, motors);
    double* out = state.mutable_data();
    for (const auto& b : bodies) {
      const auto& x = b->nav->state();
      for (double v : {x.p.x(), x.p.y(), x.p.z(), x.v.x(), x.v.y(), x.v.z(), x.q.w(), x.q.x(), x.q.y(), x.q.z(),
                       b->imu.gyro.x(), b->imu.gyro.y(), b->imu.gyro.z(), b->imu.accel.x(), b->imu.accel.y(),
                       b->imu.accel.z(), b->vehicle.battery().charge(), double(b->vehicle.onGround()), double(b->saturated)})
        *out++ = v;
    }
    return state;
  }
  void trace(std::size_t index, const std::vector<Triple>& beams, double range, const Triple& offset,
             double* ranges, int* labels) const {
    const auto guard = access();
    py::gil_scoped_release release;
    const auto& x = bodies.at(index)->vehicle.truth();
    const Vec3 origin = x.p + x.q * Vec3(offset[0], offset[1], offset[2]);
    for (const auto& d : beams) {
      const auto hit = traceScene(terrain, s.boxes, origin, x.q * Vec3(d[0], d[1], d[2]), range);
      *ranges++ = hit.distance;
      *labels++ = hit.object;
    }
  }
  auto scan(std::size_t index, const std::vector<Triple>& beams, double range, const Triple& offset) const {
    std::vector<double> ranges(beams.size());
    std::vector<int> labels(beams.size());
    trace(index, beams, range, offset, ranges.data(), labels.data());
    return std::make_pair(std::move(ranges), std::move(labels));
  }
  auto scanArray(std::size_t index, const Matrix& directions, double range, const Triple& offset) const {
    const auto d = directions.unchecked<2>();
    if (d.shape(1) != 3) throw std::invalid_argument("expected N x 3 directions");
    // Own the inputs across the GIL release, even if a different thread resizes the source.
    std::vector<Triple> beams(d.shape(0));
    for (py::ssize_t i = 0; i < d.shape(0); ++i) beams[i] = {d(i, 0), d(i, 1), d(i, 2)};
    py::array_t<double> ranges(d.shape(0));
    py::array_t<int> labels(d.shape(0));
    trace(index, beams, range, offset, ranges.mutable_data(), labels.mutable_data());
    return std::make_pair(std::move(ranges), std::move(labels));
  }
};
}  // namespace

void bindFlightWorld(py::module_& m) {
  py::class_<World>(m, "World")
      .def(py::init<const std::string&, std::uint64_t, const std::vector<std::array<double, 2>>&, int, bool>(),
           py::arg("config"), py::arg("seed"), py::arg("pads"), py::arg("hz") = 200, py::arg("visual_odometry") = false)
      .def("sample", &World::sample)
      .def("step", &World::step, py::arg("actions"), py::arg("ticks") = 1, py::arg("motors") = false)
      .def("step_array", &World::stepArray, py::arg("actions"), py::arg("ticks") = 1, py::arg("motors") = false,
           "Rows contain estimated p, v, attitude (wxyz), gyro, accel, charge, ground and saturated.")
      .def("scan_array", &World::scanArray, py::arg("index"), py::arg("directions"), py::arg("max_range") = 120.0,
           py::arg("offset") = Triple{0, 0, 0})
      .def("scan", &World::scan, py::arg("index"), py::arg("directions"), py::arg("max_range") = 120.0,
           py::arg("offset") = Triple{0, 0, 0})
      .def_property_readonly("time", &World::elapsed)
      .def_property_readonly("events", &World::events)
      .def_property_readonly("vo_frames", &World::voFrames)
      .def_property_readonly("collision", &World::collision);
}
