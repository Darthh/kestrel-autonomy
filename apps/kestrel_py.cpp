// kestrel_py: one simulated flight for Python, stepped a second at a time, for the
// Gymnasium environment in tools/kestrel_tools/contingency.py, and a batch of them stepped
// together on native threads for its vectorized version. Built with -DKESTREL_PYTHON=ON.
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#include "kestrel/autonomy_api.hpp"
#include "kestrel/batch.hpp"
#include "kestrel/config.hpp"
#include "kestrel/trainer.hpp"
#include "kestrel/simulation.hpp"

namespace py = pybind11;
void bindFlightWorld(py::module_& m);
void bindRender(py::module_& m);
void bindCamera(py::module_& m);
py::dict cameraView(const kestrel::CameraNav& nav);
void bindRollout(py::module_& m);
using namespace kestrel;

namespace {

// The registry only retains names. Python owns the factories and releases them
// at interpreter shutdown. Each simulated flight gets a fresh callable.
class PythonSkill final : public api::Skill {
 public:
  PythonSkill(const std::string& name, const std::vector<double>& args) {
    py::gil_scoped_acquire lock;
    auto factories = py::module_::import("kestrel_py").attr("_factories");
    step_ = factories[py::str(name)](args).cast<py::function>();
  }
  ~PythonSkill() override {
    py::gil_scoped_acquire lock;
    step_ = py::function();
  }
  api::Request tick(const api::VehicleView& v) override {
    py::gil_scoped_acquire lock;
    py::dict state;
    state["t"] = v.t;
    state["position"] = py::make_tuple(v.position.x(), v.position.y(), v.position.z());
    state["velocity"] = py::make_tuple(v.velocity.x(), v.velocity.y(), v.velocity.z());
    state["sigma_h"] = v.sigma_h;
    state["battery"] = v.battery;
    state["altitude"] = v.altitude;
    const auto reply = step_(state).cast<py::dict>();
    api::Request request;
    const auto kind = reply["kind"].cast<std::string>();
    if (kind == "done") {
      request.kind = api::Request::Kind::Done;
    } else if (kind == "goto") {
      const auto point = reply["target"].cast<std::vector<double>>();
      if (point.size() != 3) throw std::invalid_argument("target requires three NED coordinates");
      request.target = Vec3(point[0], point[1], point[2]);
      if (!request.target.allFinite()) throw std::invalid_argument("target must be finite");
      request.kind = api::Request::Kind::Goto;
    } else if (kind != "hold") {
      throw std::invalid_argument("kind must be hold, goto or done");
    }
    if (reply.contains("status")) request.status = reply["status"].cast<std::string>();
    return request;
  }

 private:
  py::function step_;
};

class Flight {
 public:
  Flight(const std::string& config, std::uint64_t seed)
      : scenario_(Scenario::fromConfig(Config::parse(config, "python"))), agent_(scenario_, seed) {}

  void setVio(py::function renderer) {
    if (agent_.time() != 0.0 || !py::hasattr(renderer, "predict_pose"))
      throw std::invalid_argument("set_vio needs a predictive stereo camera before launch");
    setCamera(std::move(renderer));
    agent_.enableVio();
  }

  py::dict vioState() const {
    if (!agent_.vio()) throw std::logic_error("call set_vio before launch");
    const auto& x = agent_.vio()->state();
    py::dict result;
    result["p"] = py::make_tuple(x.p.x(), x.p.y(), x.p.z());
    result["q"] = py::make_tuple(x.q.w(), x.q.x(), x.q.y(), x.q.z());
    result["v"] = py::make_tuple(x.v.x(), x.v.y(), x.v.z());
    result["updates"] = agent_.vioUpdates();
    return result;
  }

  void setCamera(py::function renderer) {
    // The callback belongs to Flight and is never copied on a worker thread.
    camera_ = std::move(renderer);
    agent_.setCamera([this](double t, const TruthState& x, double quality) -> std::optional<Vec3> {
      py::gil_scoped_acquire lock;
      if (agent_.vio()) camera_.attr("predict_pose")(t, vioState());
      py::object result = camera_(t, py::make_tuple(x.p.x(), x.p.y(), x.p.z()),
                                 py::make_tuple(x.q.w(), x.q.x(), x.q.y(), x.q.z()), quality);
      if (result.is_none()) return std::nullopt;
      const auto v = result.cast<std::array<double, 3>>();
      return Vec3(v[0], v[1], v[2]);
    });
  }

  void estimate(double stamp, const std::array<double, 3>& p, const std::array<double, 3>& v,
                const std::array<double, 4>& q, double sigma, bool healthy) {
    NavState x;
    x.p = Vec3(p.data());
    x.v = Vec3(v.data());
    x.q = Quat(q[0], q[1], q[2], q[3]);
    agent_.externalEstimate(stamp, x, sigma, healthy);
  }

  void recordSensors() {
    SensorTap tap;
    tap.imu = [this](double t, const ImuSample& z) {
      imu_.push_back({t, z.accel.x(), z.accel.y(), z.accel.z(), z.gyro.x(), z.gyro.y(), z.gyro.z()});
    };
    tap.velocity = [this](double t, const Vec3& z) { vo_.push_back({t, z.x(), z.y(), z.z()}); };
    agent_.setSensorTap(std::move(tap));
  }

  py::tuple measurements() {
    auto batch = py::make_tuple(imu_, vo_);
    imu_.clear();
    vo_.clear();
    return batch;
  }

  py::tuple estimatedPose() const {
    const auto& x = agent_.navigation().state();
    return py::make_tuple(py::make_tuple(x.p.x(), x.p.y(), x.p.z()),
                          py::make_tuple(x.q.w(), x.q.x(), x.q.y(), x.q.z()));
  }

  bool visualFix(double north, double east, double sigma) {
    return agent_.fuseVisualFix(Vec2(north, east), sigma);
  }

  // Advances up to `seconds` of simulated time; false once the flight is over.
  bool advance(double seconds) {
    const double until = agent_.time() + seconds;
    while (agent_.time() < until - 1e-9) {
      if (!agent_.step()) return false;
    }
    return !agent_.done();
  }

  std::vector<double> features() const {
    const auto& f = agent_.mission().contingencyFeatures();
    return {f.begin(), f.end()};
  }

  void requestReturn(const std::string& why) { agent_.mission().requestReturn(why); }

  // Share of the survey's waypoints reached so far.
  double progress() const {
    const auto& wps = agent_.mission().waypoints();
    return wps.empty() ? 0.0 : static_cast<double>(agent_.mission().nextWaypoint()) / static_cast<double>(wps.size());
  }

  py::dict result() const {
    const RunResult r = agent_.result();
    int reached = 0;
    for (const Event& e : r.events) reached += e.kind == "waypoint" ? 1 : 0;
    py::dict d;
    d["outcome"] = r.outcome;
    d["end_time"] = r.end_time;
    d["waypoints_reached"] = reached;
    d["waypoints_total"] = static_cast<int>(r.waypoints.size());
    d["landing_error"] = r.landing_error;
    d["battery"] = agent_.battery();
    return d;
  }

  // Where the drone really is: position, attitude (w, x, y, z) and velocity.
  py::tuple truth() const {
    const TruthState& x = agent_.truth();
    return py::make_tuple(py::make_tuple(x.p.x(), x.p.y(), x.p.z()), py::make_tuple(x.q.w(), x.q.x(), x.q.y(), x.q.z()),
                          py::make_tuple(x.v.x(), x.v.y(), x.v.z()));
  }

  // camera_flight: the latest frame and what came of it.
  py::object camera() const {
    if (agent_.cameraNav() == nullptr) return py::none();
    return cameraView(*agent_.cameraNav());
  }

  double time() const { return agent_.time(); }
  bool done() const { return agent_.done(); }

 private:
  Scenario scenario_;
  py::function camera_;
  std::vector<std::array<double, 7>> imu_;
  std::vector<std::array<double, 4>> vo_;
  AgentSim agent_;
};

// N flights in one object: reset and stepped together on the native thread pool with the
// GIL released, observations returned as NumPy arrays. Flights share no state, so every
// flight matches the same flight run alone, bit for bit, at any thread count.
class Batch {
 public:
  Batch(std::size_t n, unsigned threads)
      : flights_(n), threads_(threads > 0 ? threads : std::max(1u, std::thread::hardware_concurrency())) {
    if (n == 0) throw std::invalid_argument("a batch needs at least one flight");
  }

  // A fresh flight in each listed slot (replacing what flew there).
  void reset(const std::vector<std::size_t>& slots, const std::vector<std::string>& configs,
             const std::vector<std::uint64_t>& seeds) {
    if (configs.size() != slots.size() || seeds.size() != slots.size()) {
      throw std::invalid_argument("slots, configs and seeds must have the same length");
    }
    std::vector<std::size_t> sorted = slots;
    std::sort(sorted.begin(), sorted.end());
    if (std::adjacent_find(sorted.begin(), sorted.end()) != sorted.end()) throw std::invalid_argument("a slot is listed twice");
    if (!sorted.empty() && sorted.back() >= flights_.size()) throw std::out_of_range("slot out of range");
    py::gil_scoped_release release;
    parallelFor(slots.size(), threads_, [&](std::size_t k) { flights_[slots[k]] = std::make_unique<Flight>(configs[k], seeds[k]); });
  }

  // Every flight: action 1 turns it home (0 carries on), then `seconds` of flight. Returns
  // (features N x 6, survey progress N, still flying N).
  py::tuple step(const py::array_t<std::int64_t, py::array::c_style | py::array::forcecast>& actions, double seconds) {
    const std::size_t n = flights_.size();
    if (actions.ndim() != 1 || static_cast<std::size_t>(actions.shape(0)) != n) {
      throw std::invalid_argument("actions needs one entry per flight");
    }
    const std::int64_t* a = actions.data();
    for (std::size_t i = 0; i < n; ++i) {
      if (a[i] != 0 && a[i] != 1) throw std::invalid_argument("actions must be 0 or 1");
      if (!flights_[i]) throw std::logic_error("reset every slot before stepping");
    }
    constexpr std::size_t kF = Mission::kContingencyFeatures;
    py::array_t<double> features({n, kF});
    py::array_t<double> progress(static_cast<py::ssize_t>(n));
    py::array_t<bool> running(static_cast<py::ssize_t>(n));
    double* f = features.mutable_data();
    double* p = progress.mutable_data();
    bool* r = running.mutable_data();
    {
      py::gil_scoped_release release;
      parallelFor(n, threads_, [&](std::size_t i) {
        Flight& flight = *flights_[i];
        if (a[i] == 1) flight.requestReturn("environment");
        r[i] = flight.advance(seconds);
        p[i] = flight.progress();
        const auto x = flight.features();
        std::copy(x.begin(), x.end(), f + i * kF);
      });
    }
    return py::make_tuple(features, progress, running);
  }

  py::dict result(std::size_t slot) const {
    if (slot >= flights_.size() || !flights_[slot]) throw std::out_of_range("no flight in that slot");
    return flights_[slot]->result();
  }

  std::size_t size() const { return flights_.size(); }

 private:
  std::vector<std::unique_ptr<Flight>> flights_;
  unsigned threads_;
};

}  // namespace

PYBIND11_MODULE(kestrel_py, m) {
  bindFlightWorld(m);
  bindRender(m);
  bindCamera(m);
  bindRollout(m);
  m.attr("API_VERSION") = api::kVersion;
  m.attr("_factories") = py::dict();
  m.def("skill_names", &api::skillNames);
  m.def("register_skill", [](const std::string& name, py::function factory, int version) {
    const bool accepted = api::registerSkill(name, [name](const std::vector<double>& args) {
      return std::make_unique<PythonSkill>(name, args);
    }, version);
    if (accepted) py::module_::import("kestrel_py").attr("_factories")[py::str(name)] = std::move(factory);
    return accepted;
  }, py::arg("name"), py::arg("factory"), py::arg("version"));
  m.doc() = "Kestrel's closed-loop flight simulation, one flight at a time";
  py::class_<Trainer>(m, "Trainer")
      .def(py::init([](double payload, bool hybrid, double friction, double grade, double roughness,
                       double lift_slope, double drag_zero, const std::string& weather) {
        TrainerSpec spec;
        spec.payload = payload;
        spec.lift_rotors = hybrid;
        spec.friction = friction;
        spec.grade = grade;
        spec.roughness = roughness;
        spec.lift_slope = lift_slope;
        spec.drag_zero = drag_zero;
        if (!weather.empty()) {
          const auto s = Scenario::fromConfig(Config::parse(weather));
          spec.weather = s.wind.weather;
          const double angle = s.wind.from_deg * kPi / 180;
          spec.wind = -s.wind.speed * Vec3(std::cos(angle), std::sin(angle), 0);
        }
        return Trainer(spec);
      }), py::arg("payload") = 0., py::arg("hybrid") = false, py::arg("friction") = 0.65,
          py::arg("grade") = 0., py::arg("roughness") = 0., py::arg("lift_slope") = 5.,
          py::arg("drag_zero") = 0.035, py::arg("weather") = "")
      .def("state", &Trainer::state)
      .def("reset", &Trainer::reset)
      .def("derivative", &Trainer::derivative)
      .def("advance", &Trainer::advance, py::call_guard<py::gil_scoped_release>())
      .def("loads", [](const Trainer& plane, const PlaneInput& input) {
        const auto l = plane.loads(input);
        py::dict d;
        d["alpha"] = l.alpha;
        d["beta"] = l.beta;
        d["lift_n"] = l.lift;
        d["rotor_n"] = l.assist;
        d["airspeed"] = l.airspeed;
        d["stalled"] = l.stalled;
        d["normal_n"] = l.normal;
        return d;
      })
      .def("landing", [](const Trainer& plane) {
        const auto& l = plane.landing();
        py::dict d;
        d["touchdowns"] = l.touchdowns;
        d["sink_mps"] = l.sink;
        d["hard_landing"] = l.hard;
        d["peak_g"] = l.peak_load;
        d["lateral_m"] = l.lateral;
        d["first_contact_n"] = l.touchdown_n;
        d["takeoff_m"] = l.takeoff_distance;
        d["rollout_m"] = l.rollout;
        d["bounces"] = std::max(0, l.touchdowns - 1);
        return d;
      });
  py::class_<Flight>(m, "Flight")
      .def(py::init<const std::string&, std::uint64_t>(), py::arg("config"), py::arg("seed"))
      .def("advance", &Flight::advance, py::arg("seconds"), py::call_guard<py::gil_scoped_release>())  // threads fly in parallel
      .def("set_camera", &Flight::setCamera)
      .def("estimate", &Flight::estimate, py::arg("stamp"), py::arg("position"), py::arg("velocity"),
           py::arg("quaternion"), py::arg("sigma"), py::arg("healthy") = true)
      .def("record_sensors", &Flight::recordSensors)
      .def("measurements", &Flight::measurements)
      .def("estimated_pose", &Flight::estimatedPose)
      .def("visual_fix", &Flight::visualFix)
      .def("progress", &Flight::progress)
      .def("features", &Flight::features)
      .def("request_return", &Flight::requestReturn, py::arg("why") = "requested")
      .def("result", &Flight::result)
      .def("truth", &Flight::truth)
      .def("camera", &Flight::camera)
      .def("time", &Flight::time)
      .def("set_vio", &Flight::setVio)
      .def("vio_state", &Flight::vioState)
      .def("done", &Flight::done);
  py::class_<Batch>(m, "Batch")
      .def(py::init<std::size_t, unsigned>(), py::arg("size"), py::arg("threads") = 0)
      .def("reset", &Batch::reset, py::arg("slots"), py::arg("configs"), py::arg("seeds"))
      .def("step", &Batch::step, py::arg("actions"), py::arg("seconds") = 1.0)
      .def("result", &Batch::result, py::arg("slot"))
      .def("__len__", &Batch::size);
}
