// kestrel_live: the LiveSession behind a small C interface, compiled to WebAssembly for the
// live ground station (dashboard/live). Strings returned stay valid until the next call.
// Commands return 0 on success, or 1 with the reason in kl_error().
#include <emscripten/emscripten.h>

#include <algorithm>
#include <array>
#include <cstdint>
#include <exception>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/city.hpp"
#include "kestrel/live.hpp"
#include "kestrel/patrol.hpp"
#include "kestrel/vehicle.hpp"

namespace {
std::unique_ptr<kestrel::LiveSession> session;
std::string out, error;
std::vector<double> solids;

// The pilot's quad is independent of the station's mission, recorder and time scale.
std::unique_ptr<kestrel::Rotorcraft> quad;
kestrel::Battery pack;
std::array<double, 8> response{};

// V-BAT Sim's night patrol, once kl_patrol_new has made one.
std::unique_ptr<kestrel::patrol::Patrol> patrol;
kestrel::patrol::Track* contact(int index) {
  return index >= 0 && static_cast<std::size_t>(index) < patrol->tracks.size() ? &patrol->tracks[static_cast<std::size_t>(index)] : nullptr;
}

template <typename F>
int guarded(F&& f) {
  if (!session) {
    error = "no session";
    return 1;
  }
  try {
    f();
    return 0;
  } catch (const std::exception& e) {
    error = e.what();
    return 1;
  }
}
}  // namespace

extern "C" {

EMSCRIPTEN_KEEPALIVE int kl_create(const char* config, int seed) {
  try {
    session = std::make_unique<kestrel::LiveSession>(config, static_cast<std::uint64_t>(seed));
    return 0;
  } catch (const std::exception& e) {
    error = e.what();
    return 1;
  }
}
EMSCRIPTEN_KEEPALIVE const char* kl_error() { return error.c_str(); }
EMSCRIPTEN_KEEPALIVE void kl_advance(double seconds) {
  if (session) session->advance(seconds);
}
EMSCRIPTEN_KEEPALIVE double kl_time() { return session ? session->time() : 0.0; }
EMSCRIPTEN_KEEPALIVE int kl_finished() { return session && session->finished() ? 1 : 0; }
EMSCRIPTEN_KEEPALIVE const char* kl_state() {
  out = session ? session->state() : "{}";
  return out.c_str();
}
EMSCRIPTEN_KEEPALIVE const char* kl_layers() {
  out = session ? session->layers() : "{}";
  return out.c_str();
}
EMSCRIPTEN_KEEPALIVE const char* kl_export_at(double at) {
  out = session ? session->exportConfig(at) : "";
  return out.c_str();
}
EMSCRIPTEN_KEEPALIVE const char* kl_export() { return kl_export_at(-1); }
EMSCRIPTEN_KEEPALIVE const char* kl_tree(int agent) {
  if (guarded([&] { out = session->tree(agent); })) out = "null";
  return out.c_str();
}
EMSCRIPTEN_KEEPALIVE int kl_zone(const char* key, double north, double east, double radius) {
  return guarded([&] { session->addZone(key, north, east, radius); });
}
EMSCRIPTEN_KEEPALIVE int kl_end_zone(const char* key, int index) { return guarded([&] { session->endZone(key, index); }); }
EMSCRIPTEN_KEEPALIVE int kl_recall(int agent) { return guarded([&] { session->recallAgent(agent); }); }
EMSCRIPTEN_KEEPALIVE int kl_fail(int agent) { return guarded([&] { session->failAgent(agent); }); }
EMSCRIPTEN_KEEPALIVE int kl_outage(const char* key, double seconds) { return guarded([&] { session->outage(key, seconds); }); }
EMSCRIPTEN_KEEPALIVE int kl_wind(double speed, double from_deg) { return guarded([&] { session->setWind(speed, from_deg); }); }
EMSCRIPTEN_KEEPALIVE int kl_rewind(double target) { return guarded([&] { session->rewind(target); }); }

// Everything solid in a part of a city (city.hpp), from the words of its sections and how many records each has. The
// part spreads over `span` metres round (x, y). Returns how many there are, then for each its base, top, rise and
// number of rings, and for each ring its number of corners and their places. Null for a part that is damaged.
EMSCRIPTEN_KEEPALIVE const double* kl_footprints(const char* words, int bytes, const std::uint32_t* counts, double span, double x, double y) {
  try {
    kestrel::CityPart::Counts sizes{};
    std::copy_n(counts, sizes.size(), sizes.begin());
    std::size_t end = 0;
    const kestrel::CityPart part({words, static_cast<std::size_t>(bytes)}, end, sizes, {x, y}, span);
    std::vector<kestrel::Footprint> found;
    part.addPrisms(found);
    part.addDecks(found);
    solids = {static_cast<double>(found.size())};
    const auto add = [](const std::vector<Eigen::Vector2d>& ring) {
      solids.push_back(static_cast<double>(ring.size()));
      for (const auto& p : ring) solids.insert(solids.end(), {p.x(), p.y()});
    };
    for (const kestrel::Footprint& f : found) {
      solids.insert(solids.end(), {f.base, f.top, f.rise, static_cast<double>(1 + f.holes.size())});
      add(f.ring);
      for (const auto& hole : f.holes) add(hole);
    }
    return solids.data();
  } catch (const std::exception& e) {
    error = e.what();
    return nullptr;
  }
}

EMSCRIPTEN_KEEPALIVE void kl_pilot_reset(double yaw, int profile) {
  kestrel::RotorSpec spec;
  kestrel::BatterySpec battery;
  // Illustrative quads. Profile indices are shared with pilot-model.mjs.
  spec.mass = 0.72;
  spec.arm = 0.145;
  spec.rotor_radius = 0.075;
  spec.inertia = {0.0045, 0.0045, 0.008};
  spec.motor_tau = 0.024;
  spec.thrust_to_weight = 3.5;
  battery.drain_hover = 0.138889;
  battery.drain_speed2 = 0.00005144;
  if (profile == 1) {  // Swift, light racing quad
    spec.mass = 0.42;
    spec.arm = 0.112;
    spec.rotor_radius = 0.063;
    spec.inertia = {0.0016, 0.0016, 0.003};
    spec.motor_tau = 0.016;
    spec.thrust_to_weight = 4.5;
    battery.drain_hover = 0.205;
    battery.drain_speed2 = 0.000063;
  } else if (profile == 2) {  // Atlas, camera platform
    spec.mass = 1.32;
    spec.arm = 0.205;
    spec.rotor_radius = 0.11;
    spec.inertia = {0.015, 0.015, 0.027};
    spec.motor_tau = 0.043;
    spec.thrust_to_weight = 2.65;
    battery.drain_hover = 0.062;
    battery.drain_speed2 = 0.000035;
  } else if (profile == 3) {  // Mavic 3T, 920 g folding quad, about 45 min hover
    spec.mass = 0.92;
    spec.arm = 0.19;
    spec.rotor_radius = 0.12;
    spec.inertia = {0.006, 0.006, 0.011};
    spec.motor_tau = 0.03;
    spec.thrust_to_weight = 3.0;
    battery.drain_hover = 0.037;
    battery.drain_speed2 = 0.00003;
  } else if (profile == 4) {  // 15-inch fiber FPV carrying its spool, about 12 min
    spec.mass = 3.2;
    spec.arm = 0.3;
    spec.rotor_radius = 0.19;
    spec.inertia = {0.045, 0.045, 0.08};
    spec.motor_tau = 0.05;
    spec.thrust_to_weight = 3.0;
    battery.drain_hover = 0.14;
    battery.drain_speed2 = 0.00006;
  } else if (profile == 5) {  // MQ-9 stand-in: stable response, fuel for about 27 h
    spec.mass = 1.32;
    spec.arm = 0.205;
    spec.rotor_radius = 0.11;
    spec.inertia = {0.015, 0.015, 0.027};
    spec.motor_tau = 0.043;
    spec.thrust_to_weight = 2.65;
    battery.drain_hover = 0.001;
    battery.drain_speed2 = 0.0;
  } else if (profile == 6) {  // SHARK, the same hover-capable proxy as the Reaper
    spec.mass = 1.8;
    spec.arm = 0.25;
    spec.rotor_radius = 0.13;
    spec.inertia = {0.024, 0.024, 0.041};
    spec.motor_tau = 0.05;
    spec.thrust_to_weight = 2.6;
    battery.drain_hover = 0.007;
    battery.drain_speed2 = 0.000001;
  } else if (profile == 7) {  // Wild Hornets FPV, illustrative practice quad
    spec.mass = 0.95;
    spec.arm = 0.16;
    spec.rotor_radius = 0.089;
    spec.inertia = {0.006, 0.006, 0.01};
    spec.motor_tau = 0.022;
    spec.thrust_to_weight = 4.0;
    battery.drain_hover = 0.16;
    battery.drain_speed2 = 0.00005;
  } else if (profile == 8) {  // V-BAT, the same hover-capable proxy as the SHARK, fuel for about 12 h
    spec.mass = 1.8;
    spec.arm = 0.25;
    spec.rotor_radius = 0.13;
    spec.inertia = {0.024, 0.024, 0.041};
    spec.motor_tau = 0.05;
    spec.thrust_to_weight = 2.6;
    battery.drain_hover = 0.0023;
    battery.drain_speed2 = 0.0;
  }
  quad = std::make_unique<kestrel::Rotorcraft>(spec);
  quad->settle(yaw);
  // Initialise an airborne start at steady hover without charging the flight clock.
  for (int i = 0; i < 60; ++i) quad->step(-kestrel::gravityNed(), yaw, 1, 1, 1.0 / 120);
  pack = kestrel::Battery(battery);
}

// Input and output are local east, north, up. Kestrel's rotor model uses north, east, down.
EMSCRIPTEN_KEEPALIVE const double* kl_pilot_step(double east, double north, double up, double yaw,
                                                double clearance, double airspeed, double dt) {
  if (!quad) return nullptr;
  const double gain = kestrel::groundEffectGain(clearance, quad->spec().rotor_radius);
  quad->step({north, east, -up}, yaw, 1, gain, dt);
  const auto& r = quad->attitude();
  const auto& a = quad->thrust();
  const double load = pack.spec().drain_hover * std::pow(a.norm() / kestrel::kGravity, 1.5)
                    + pack.spec().drain_speed2 * airspeed * airspeed;
  pack.step(load, dt);
  response = {a.y(), a.x(), -a.z() - kestrel::kGravity, kestrel::yawOf(r),
              std::atan2(-r(2, 0), std::hypot(r(0, 0), r(1, 0))), std::atan2(r(2, 1), r(2, 2)),
              pack.usable(), pack.voltage(load)};
  return response.data();
}

// V-BAT Sim (patrol.hpp). Contacts go by their index in the state's list.
EMSCRIPTEN_KEEPALIVE void kl_patrol_new(double seed) { patrol = std::make_unique<kestrel::patrol::Patrol>(static_cast<std::uint32_t>(seed)); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_step(double dt, double turn, double climb, double throttle) { patrol->step(dt, {turn, climb, throttle}); }
EMSCRIPTEN_KEEPALIVE const char* kl_patrol_state(int line) {
  out = patrol->state(static_cast<std::size_t>(line));
  return out.c_str();
}
EMSCRIPTEN_KEEPALIVE void kl_patrol_launch() { patrol->launch(); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_land() { patrol->land(); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_go_on() { patrol->goOn(); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_search() { patrol->search(!patrol->searching); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_orbit() {
  using kestrel::patrol::Auto;
  patrol->steer(patrol->drone.autopilot == Auto::Orbit ? Auto::Hand : Auto::Orbit);
}
EMSCRIPTEN_KEEPALIVE void kl_patrol_point(double x, double y) {
  const kestrel::patrol::Point goal{x, y};
  patrol->steer(kestrel::patrol::Auto::Point, &goal);
}
EMSCRIPTEN_KEEPALIVE void kl_patrol_camera() { patrol->toggleCamera(); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_infrared() { patrol->toggleInfrared(); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_look(double side, double up) { patrol->look(side, up); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_zoom(double by) { patrol->zoom(by); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_track() { patrol->follow(patrol->camera.lock ? nullptr : patrol->selected); }
EMSCRIPTEN_KEEPALIVE void kl_patrol_select(int index) { patrol->select(contact(index)); }
EMSCRIPTEN_KEEPALIVE int kl_patrol_ping() { return patrol->ping() ? 1 : 0; }
EMSCRIPTEN_KEEPALIVE void kl_patrol_alert(int kind) { patrol->alert(static_cast<kestrel::patrol::Alert>(kind), patrol->selected); }
}
