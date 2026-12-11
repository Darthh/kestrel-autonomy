// kestrel_py: one simulated flight for Python, stepped a second at a time, for the
// Gymnasium environment in tools/kestrel_tools/contingency.py. Built with -DKESTREL_PYTHON=ON.
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <cmath>
#include <string>
#include <vector>

#include "kestrel/config.hpp"
#include "kestrel/simulation.hpp"

namespace py = pybind11;
using namespace kestrel;

namespace {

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
