#include "kestrel/nav_flight.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>

#include "kestrel/buildings.hpp"
#include "kestrel/config.hpp"
#include "kestrel/fmcw.hpp"
#include "kestrel/json.hpp"
#include "kestrel/mission.hpp"

namespace kestrel {
namespace {

constexpr double kForever = std::numeric_limits<double>::infinity();
constexpr double kFresh = 1.5;  // s: an aid counts as in use this long after it last corrected the estimate

std::string num(double x, int digits = 2) {
  if (!std::isfinite(x)) return "null";
  char buf[48];
  std::snprintf(buf, sizeof buf, "%.*f", digits, x);
  return buf;
}
std::string place(const Vec3& p) { return "[" + num(p.x()) + "," + num(p.y()) + "," + num(-p.z()) + "]"; }

// Open or close a list of outages at t.
void close(std::vector<Window>& windows, double t, bool shut) {
  if (shut == inAny(windows, t)) return;
  if (shut) windows.push_back({t, kForever});
  else for (Window& w : windows) if (w.contains(t)) w.end = t;
}

}  // namespace

Scenario NavFlight::read(const std::string& config, std::shared_ptr<const AtlasSite> site) {
  Scenario s = Scenario::fromConfig(Config::parse(config, "nav"));
  s.site = std::move(site);
  return s;
}

NavFlight::NavFlight(const std::string& config, std::shared_ptr<const AtlasSite> site, std::uint64_t seed) : sim_(read(config, std::move(site)), seed) {}

bool NavFlight::advance(double seconds) {
  const double until = sim_.time() + seconds;
  while (sim_.time() < until - 1e-9) {
    if (!sim_.step()) return false;
  }
  return true;
}

bool NavFlight::on(const std::string& name) const {
  const Scenario& s = sim_.scenario();
  const double t = sim_.time();
  if (name == "gps") return !inAny(s.gps_outages, t);
  if (name == "uwb") return !s.uwb_anchors.empty();
  if (name == "vo") return !inAny(s.vo_outages, t);
  if (name == "flow") return s.optical_flow;
  if (name == "terrain") return s.terrain_nav;
  if (name == "map") return s.map_nav;
  if (name == "spoof") return inAny(s.altimeter_spoofs, t);
  return s.altimeter_check;
}

bool NavFlight::use(const std::string& name, bool on) {
  Scenario s = sim_.scenario();
  const double t = sim_.time();
  if (name == "gps") close(s.gps_outages, t, !on);
  else if (name == "vo") close(s.vo_outages, t, !on);
  else if (name == "flow") s.optical_flow = on;
  else if (name == "terrain") s.terrain_nav = on;
  else if (name == "map") s.map_nav = on;
  else if (name == "spoof") close(s.altimeter_spoofs, t, on);
  else if (name == "check") s.altimeter_check = on;
  else return false;
  sim_.updateScenario(s);
  return true;
}

bool NavFlight::go(const Vec2& spot, double height) {
  const Vec3 goal(spot.x(), spot.y(), -height);
  Mission& m = sim_.mission();
  if (!m.steerable() || !m.allows(goal)) return false;
  m.steer({true, goal, Vec3::Zero(), true});
  return true;
}

void NavFlight::resume() { sim_.mission().release(); }

std::string NavFlight::state(std::size_t line) const {
  const TruthState& x = sim_.truth();
  const NavState& e = sim_.navigation().state();
  const Mission& m = sim_.mission();
  const AgentStatus a = sim_.status();
  const double t = sim_.time();
  const Mat3 R = x.q.toRotationMatrix();
  std::string o = "{\"t\":" + num(t) + ",\"over\":" + (sim_.done() ? "true" : "false") + ",\"outcome\":" + jsonString(sim_.done() ? sim_.outcome() : "") +
                  ",\"truth\":" + place(x.p) + ",\"estimate\":" + place(e.p) + ",\"velocity\":" + place(x.v);
  o += ",\"yaw\":" + num(std::atan2(R(1, 0), R(0, 0)), 4) + ",\"pitch\":" + num(-std::asin(std::clamp<double>(R(2, 0), -1.0, 1.0)), 4) +
       ",\"roll\":" + num(std::atan2(R(2, 1), R(2, 2)), 4);
  o += ",\"sigma\":" + num(Mission::horizontalSigma(sim_.navigation().cov().block<3, 3>(0, 0))) + ",\"battery\":" + num(sim_.battery(), 1) +
       ",\"height\":" + num(a.height, 1) + ",\"ground\":" + num(sim_.terrain().height(x.p.x(), x.p.y()), 1) + ",\"steered\":" + (m.steered() ? "true" : "false") +
       ",\"next\":" + std::to_string(m.nextWaypoint()) + ",\"flying\":" + (m.steerable() ? "true" : "false");

  // Each aid: whether it is on, whether it is in use now, and a word on why not.
  const auto aid = [&](const std::string& name, double last, const std::string& why) {
    return ",\"" + name + "\":{\"on\":" + (on(name) ? "true" : "false") + ",\"used\":" + (last >= 0.0 && t - last < kFresh ? "true" : "false") + ",\"why\":" + jsonString(why) + "}";
  };
  o += aid("gps", a.gps_used ? a.aids.gps : -1.0, a.gps && !a.gps_used ? "awaiting accepted fix" : "");
  if (!sim_.scenario().uwb_anchors.empty()) o += aid("uwb", a.aids.uwb, "");
  o += aid("vo", a.aids.vo, "");
  o += aid("flow", a.aids.flow, "");
  o += aid("terrain", a.aids.terrain, t - a.aids.terrain_tried < kFresh ? "searching" : "");
  o += aid("map", a.aids.map, a.aids.map_reason);
  o += std::string(",\"spoof\":") + (on("spoof") ? "true" : "false") + ",\"check\":" + (on("check") ? "true" : "false");

  if (const RadarAltimeter* radar = sim_.radar()) {
    o += ",\"radar\":{\"height\":" + num(radar->last().height, 1) + ",\"echoes\":[";
    bool first = true;
    for (const auto& echo : radar->last().echoes) {
      o += (first ? "[" : ",[") + num(echo.range, 1) + "," + num(echo.snr, 1) + "," + num(echo.real, 3) + "]";
      first = false;
    }
    o += "]}";
  }
  o += ",\"route\":[";
  for (std::size_t i = 0; i < m.route().size(); ++i) o += (i ? "," : "") + place(m.route()[i]);
  o += "],\"goal\":" + (m.steerable() ? place(m.routeEnd()) : std::string("null")) + ",\"events\":[";
  const std::vector<Event> events = sim_.result().events;
  for (std::size_t i = line; i < events.size(); ++i) {
    o += (i > line ? "," : "") + std::string("[") + num(events[i].t, 1) + "," + jsonString(events[i].kind) + "," + jsonString(events[i].detail) + "]";
  }
  return o + "]}";
}

const std::vector<double>& NavFlight::blocks() {
  const Buildings* found = sim_.mapped();
  if (found == shown_ && !blocks_.empty()) return blocks_;
  shown_ = found;
  blocks_ = {found ? static_cast<double>(found->list().size()) : 0.0};
  if (found == nullptr) return blocks_;
  for (const Building& b : found->list()) {
    blocks_.insert(blocks_.end(), {b.base, b.top, static_cast<double>(b.ring.size())});
    for (const Vec2& p : b.ring) blocks_.insert(blocks_.end(), {static_cast<double>(p.x()), static_cast<double>(p.y())});
  }
  return blocks_;
}

}  // namespace kestrel
