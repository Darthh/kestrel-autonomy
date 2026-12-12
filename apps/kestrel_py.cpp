// kestrel_py: one simulated flight for Python, stepped a second at a time, for the
// Gymnasium environment in tools/kestrel_tools/contingency.py. Built with -DKESTREL_PYTHON=ON.
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <cmath>
#include <string>
#include <vector>

#include "kestrel/autonomy_api.hpp"
#include "kestrel/config.hpp"
#include "kestrel/simulation.hpp"

namespace py = pybind11;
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
    d["landing_error"] = std::hypot(r.final_position.x() - scenario_.home[0], r.final_position.y() - scenario_.home[1]);
    d["battery"] = agent_.battery();
    return d;
  }

  double time() const { return agent_.time(); }
  bool done() const { return agent_.done(); }

 private:
  Scenario scenario_;
  AgentSim agent_;
};

}  // namespace

PYBIND11_MODULE(kestrel_py, m) {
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
  py::class_<Flight>(m, "Flight")
      .def(py::init<const std::string&, std::uint64_t>(), py::arg("config"), py::arg("seed"))
      .def("advance", &Flight::advance, py::arg("seconds"), py::call_guard<py::gil_scoped_release>())  // threads fly in parallel
      .def("progress", &Flight::progress)
      .def("features", &Flight::features)
      .def("request_return", &Flight::requestReturn, py::arg("why") = "requested")
      .def("result", &Flight::result)
      .def("time", &Flight::time)
      .def("done", &Flight::done);
}
