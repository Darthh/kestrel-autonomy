#include "kestrel/pilot.hpp"

#include <cmath>
#include <stdexcept>

#include "kestrel/simulation.hpp"

namespace kestrel {

Pilot::Pilot(const std::string& plan)
    : s_(Scenario::fromConfig(Config::parse(plan, "plan"))),
      map_(std::make_shared<Terrain>(s_.terrain_amplitude, 7, s_.elevation_grid, s_.elevation_step)), mission_(s_), safety_(safetyLimits(s_)) {
  if (s_.airframe != "multirotor" || s_.agents != 1 || s_.ship || s_.mission_type != "survey")
    throw std::invalid_argument("a pilot flies one rotorcraft from a pad");
  if (s_.home[0] != 0.0 || s_.home[1] != 0.0) throw std::invalid_argument("the plan starts and ends at 0 0, where control is handed over: leave out home");
  if (!s_.safety_monitor) throw std::invalid_argument("a real flight keeps the safety monitor on");
  map_->setBuildings(s_.buildings);
  if (s_.buildings) mission_.setMap(map_);
  if (s_.terrain_follow) mission_.followTerrain(*map_);
  if (s_.safe_landing) mission_.setLandingMap(map_);
}

Pilot::Order Pilot::tick(double t, const Estimate& e) {
  if (!std::isfinite(t) || t < last_ || !e.p.allFinite() || !e.v.allFinite() || !(e.sigma > 0.0 && e.sigma < 1e4) || !(e.battery >= 0.0 && e.battery <= 100.0))
    throw std::invalid_argument("the estimate must be finite and time must not go back");
  last_ = t;
  NavState nav;
  nav.p = e.p;
  nav.v = e.v;
  const double agl = e.above && std::isfinite(*e.above) ? *e.above : -nav.p.z() - map_->surface(nav.p.x(), nav.p.y());
  if (t >= next_tick_) {
    next_tick_ = t + 0.095;  // 10 Hz
    MissionInputs in;
    in.t = t;
    in.nav = nav;
    in.pos_cov = Mat3::Identity() * (0.5 * e.sigma * e.sigma);
    in.link_ok = true;
    in.battery = e.battery;
    in.height_agl = agl;
    in.safety_blocked = safety_.blockedFor(t);
    mission_.tick(in);
  }
  Order out;
  out.land = mission_.guidance().mode == GuidanceMode::Land;
  const Vec3 wanted = mission_.accelCommand(nav, t);
  const Vec3 allowed = safety_.filter(wanted, nav, e.sigma, agl, !mission_.airborne() || out.land, t);
  out.velocity = nav.v + allowed / 1.8;  // the controller asks for 1.8 /s times its velocity error: this is what it steers to
  out.target = mission_.inNed(mission_.guidance().target);
  out.finished = mission_.finished();
  const auto& events = mission_.events();
  out.events.assign(events.begin() + static_cast<std::ptrdiff_t>(told_), events.end());
  told_ = events.size();
  return out;
}

}  // namespace kestrel
