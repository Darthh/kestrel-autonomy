// kestrel_py.Pilot: the mission logic, 3-D routes and safety monitor the simulator flies, for a
// vehicle that navigates and controls itself. It takes the vehicle's own estimate and gives back
// the velocity to fly; tools/kestrel_tools/companion.py carries both over MAVLink.
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <array>
#include <memory>
#include <stdexcept>

#include "kestrel/mission.hpp"
#include "kestrel/safety.hpp"
#include "kestrel/simulation.hpp"
#include "kestrel/terrain.hpp"

namespace py = pybind11;
using namespace kestrel;

namespace {

using Triple = std::array<double, 3>;
Vec3 vec(const Triple& v) { return {v[0], v[1], v[2]}; }
py::tuple tuple(const Vec3& v) { return py::make_tuple(v.x(), v.y(), v.z()); }

class Pilot {
  Scenario s_;
  std::shared_ptr<Terrain> map_;
  Mission mission_;
  SafetyMonitor safety_;
  double next_tick_ = -1e9, last_ = -1e9;
  std::size_t told_ = 0;

 public:
  explicit Pilot(const std::string& config)
      : s_(Scenario::fromConfig(Config::parse(config, "plan"))),
        map_(std::make_shared<Terrain>(s_.terrain_amplitude, 7, s_.elevation_grid, s_.elevation_step)), mission_(s_), safety_(safetyLimits(s_)) {
    if (s_.airframe != "multirotor" || s_.agents != 1 || s_.ship || s_.mission_type != "survey")
      throw std::invalid_argument("a pilot flies one rotorcraft from a pad");
    if (!s_.safety_monitor) throw std::invalid_argument("a real flight keeps the safety monitor on");
    map_->setBuildings(s_.buildings);
    if (s_.buildings) mission_.setMap(map_);
    if (s_.terrain_follow) mission_.followTerrain(*map_);
    if (s_.safe_landing) mission_.setLandingMap(map_);
  }

  // The vehicle's estimate (NED about the pad) at t seconds, its 1-sigma position error and battery %.
  // `above` is its height over the ground if a rangefinder gives one; the surveyed map otherwise.
  py::dict tick(double t, const Triple& position, const Triple& velocity, double sigma, double battery, bool link, std::optional<double> above) {
    NavState nav;
    nav.p = vec(position);
    nav.v = vec(velocity);
    if (!std::isfinite(t) || t < last_ || !nav.p.allFinite() || !nav.v.allFinite() || !(sigma > 0.0 && sigma < 1e4) || !(battery >= 0.0 && battery <= 100.0))
      throw std::invalid_argument("the estimate must be finite and time must not go back");
    last_ = t;
    const double agl = above && std::isfinite(*above) ? *above : -nav.p.z() - map_->surface(nav.p.x(), nav.p.y());
    if (t >= next_tick_) {
      next_tick_ = t + 0.095;  // 10 Hz
      MissionInputs in;
      in.t = t;
      in.nav = nav;
      in.pos_cov = Mat3::Identity() * (0.5 * sigma * sigma);  // sigma is horizontal, over both axes
      in.link_ok = link;
      in.battery = battery;
      in.height_agl = agl;
      in.safety_blocked = safety_.blockedFor(t);
      mission_.tick(in);
    }
    const bool landing = mission_.guidance().mode == GuidanceMode::Land;
    const Vec3 wanted = mission_.accelCommand(nav, t);
    const Vec3 allowed = safety_.filter(wanted, nav, sigma, agl, !mission_.airborne() || landing, t);
    py::dict out;
    // The controller asks for 1.8 /s times its velocity error, so this is the velocity it steers to.
    out["velocity"] = tuple(nav.v + allowed / 1.8);
    out["mode"] = toString(mission_.guidance().mode);
    out["target"] = tuple(mission_.inNed(mission_.guidance().target));
    out["phase"] = mission_.activePath();
    out["finished"] = mission_.finished();
    out["outcome"] = mission_.outcome();
    out["held"] = safety_.overriding() ? safety_.reason() : std::string();
    py::list events;
    for (; told_ < mission_.events().size(); ++told_) {
      const Event& e = mission_.events()[told_];
      events.append(py::make_tuple(e.t, e.kind, e.detail));
    }
    out["events"] = events;
    return out;
  }
  void comeHome() { mission_.commandReturn(); }
  py::list waypoints() const {
    py::list out;
    for (const Vec3& p : mission_.waypoints()) out.append(tuple(p));
    return out;
  }
  double altitude() const { return s_.altitude; }
  double fence() const { return s_.fence_radius; }
  double speed() const { return s_.cruise_speed; }
};

}  // namespace

void bindPilot(py::module_& m) {
  py::class_<Pilot>(m, "Pilot")
      .def(py::init<const std::string&>(), py::arg("config"))
      .def("tick", &Pilot::tick, py::arg("t"), py::arg("position"), py::arg("velocity"), py::arg("sigma"), py::arg("battery"), py::arg("link") = true,
           py::arg("above") = std::nullopt)
      .def("come_home", &Pilot::comeHome)
      .def_property_readonly("waypoints", &Pilot::waypoints)
      .def_property_readonly("altitude", &Pilot::altitude)
      .def_property_readonly("fence", &Pilot::fence)
      .def_property_readonly("speed", &Pilot::speed);
}
