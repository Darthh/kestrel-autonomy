// kestrel_live: the LiveSession behind a small C interface, compiled to WebAssembly for the
// live ground station (dashboard/live). Strings returned stay valid until the next call.
// Commands return 0 on success, or 1 with the reason in kl_error().
#include <emscripten/emscripten.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <exception>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "kestrel/city.hpp"
#include "kestrel/commander.hpp"
#include "kestrel/fmcw.hpp"
#include "kestrel/live.hpp"
#include "kestrel/mapnav.hpp"
#include "kestrel/nav_flight.hpp"
#include "kestrel/overhead.hpp"
#include "kestrel/patrol.hpp"
#include "kestrel/rescue_picture.hpp"
#include "kestrel/sortie.hpp"

namespace {
std::unique_ptr<kestrel::LiveSession> session;
std::string out, error;
std::vector<double> solids;

// The ground of Ukraine Sim is the page's: Module.grounds has a Terrain (pilot-model.ts) for the address of every flight.
EM_JS_DEPS(ground, "$stringToUTF8");
EM_JS(double, page_height, (const void* f, double x, double y), { return Module.grounds.get(f).ground(x, y); });
EM_JS(double, page_roof, (const void* f, double x, double y), { return Module.grounds.get(f).roof?.(x, y) ?? NaN; });
EM_JS(int, page_land, (const void* f, double x, double y), { return Module.grounds.get(f).land(x, y); });
EM_JS(void, page_collision, (const void* f, double x, double y, double z, char* what, int size), {
  stringToUTF8(Module.grounds.get(f).collision(x, y, z), what, size);
});
class PageFlight : public kestrel::sortie::Ground {
 public:
  double height(double x, double y) const override { return page_height(this, x, y); }
  std::optional<double> roof(double x, double y) const override {
    const double z = page_roof(this, x, y);
    return std::isnan(z) ? std::nullopt : std::optional(z);
  }
  bool water(double x, double y) const override { return page_land(this, x, y) == 80; }
  std::string collision(double x, double y, double z) const override {
    std::array<char, 64> what{};
    page_collision(this, x, y, z, what.data(), static_cast<int>(what.size()));
    return what.data();
  }
  kestrel::sortie::Flight flight{*this};
};

// The rescue tracks of the station (-1) and of each aircraft.
std::map<int, kestrel::RescuePicture> pictures;

// V-BAT Sim's night patrol, once kl_patrol_new has made one.
std::unique_ptr<kestrel::patrol::Patrol> patrol;
kestrel::patrol::Track* contact(int index) {
  return index >= 0 && static_cast<std::size_t>(index) < patrol->tracks.size() ? &patrol->tracks[static_cast<std::size_t>(index)] : nullptr;
}

// KestrelNav: what the page hands over in bytes, the map the drone carries, its flight, and what finds aircraft in its camera.
std::vector<std::uint8_t> room;
std::shared_ptr<const kestrel::AtlasSite> nav_site;
std::unique_ptr<kestrel::NavFlight> nav;
std::unique_ptr<kestrel::OverheadNet> overhead;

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

// Mission Commander (commander.hpp): a typed order as JSON, and how many aircraft fly a survey, how high, how far apart and how often.
EMSCRIPTEN_KEEPALIVE const char* kl_order(const char* text, double south, double west, double north, double east) {
  out = kestrel::commander::readOrder(text, {south, west, north, east}).json();
  return out.c_str();
}
EMSCRIPTEN_KEEPALIVE const double* kl_sweep(const char* goal, double minutes, double coverage, double south, double west, double north, double east,
                                           double count, double alt, double visibility, double relief) {
  static kestrel::commander::Sweep sweep;
  sweep = kestrel::commander::sweepFor({goal, minutes, coverage}, {south, west, north, east}, count, alt, visibility, relief);
  return &sweep.count;
}

// Rescue tracks (rescue_picture.hpp) of the station, -1, or of an aircraft: a new picture, the reports of one moment and its end, and
// the tracks at a time.
EMSCRIPTEN_KEEPALIVE void kl_rescue_new(int local, double drift_n, double drift_e, double spread) {
  pictures.insert_or_assign(local, kestrel::RescuePicture({drift_n, drift_e}, spread));
}
EMSCRIPTEN_KEEPALIVE void kl_rescue_add(int local, int agent, int thermal, int id, double n, double e, double nn, double ne, double ee, int hits,
                                       double time, double last, double at, double received) {
  kestrel::RescuePicture::Report r;
  r.agent = agent;
  r.sensor = thermal ? kestrel::RescuePicture::Sensor::Thermal : kestrel::RescuePicture::Sensor::Optical;
  r.id = id;
  r.p = {n, e};
  r.cov << nn, ne, ne, ee;
  r.hits = hits;
  r.time = time;
  r.last = last;
  r.at = at;
  r.received = received;
  pictures.at(local).add(r);
}
EMSCRIPTEN_KEEPALIVE void kl_rescue_settle(int local, double t) { pictures.at(local).settle(t); }
EMSCRIPTEN_KEEPALIVE const char* kl_rescue_tracks(int local, double t) {
  out = pictures.at(local).json(t);
  return out.c_str();
}

// Ukraine Sim (sortie.hpp). A flight goes by its address. The page finds the fields of its state there by their place in
// kl_flight_fields, and answers for the ground under it.
EMSCRIPTEN_KEEPALIVE void* kl_flight_new() { return new PageFlight; }
EMSCRIPTEN_KEEPALIVE const char* kl_flight_fields() { return kestrel::sortie::kFields; }
EMSCRIPTEN_KEEPALIVE double* kl_flight_state(PageFlight* f) { return &f->flight.s.x; }
EMSCRIPTEN_KEEPALIVE void kl_flight_reset(PageFlight* f, double x, double y, double yaw, double height) { f->flight.reset(x, y, yaw, height); }
EMSCRIPTEN_KEEPALIVE void kl_flight_step(PageFlight* f, double forward, double right, double lift, double turn) {
  f->flight.step({forward, right, lift, turn});
}
EMSCRIPTEN_KEEPALIVE void kl_flight_seek(PageFlight* f, double area, double spot, double heading) { f->flight.seek(area, spot, heading); }
EMSCRIPTEN_KEEPALIVE void kl_flight_give_up(PageFlight* f) { f->flight.giveUp(); }
EMSCRIPTEN_KEEPALIVE int kl_flight_mark(PageFlight* f, int hit, double x, double y, double pixels) {
  return f->flight.mark(hit ? std::optional(kestrel::Vec2(x, y)) : std::nullopt, pixels) ? 1 : 0;
}
EMSCRIPTEN_KEEPALIVE const char* kl_flight_outcome(PageFlight* f) { return f->flight.outcome().c_str(); }
EMSCRIPTEN_KEEPALIVE const char* kl_flight_note(PageFlight* f) { return f->flight.note().c_str(); }
EMSCRIPTEN_KEEPALIVE const char* kl_flight_area(PageFlight* f) { return f->flight.area(); }
EMSCRIPTEN_KEEPALIVE const char* kl_flight_task(PageFlight* f) {
  out = f->flight.task();
  return out.c_str();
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
EMSCRIPTEN_KEEPALIVE void kl_patrol_dispatch(int hull) { patrol->dispatch(hull); }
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

// KestrelNav (nav_flight.hpp, overhead.hpp). The page writes large things into kl_room first.
EMSCRIPTEN_KEEPALIVE std::uint8_t* kl_room(int bytes) {
  room.assign(static_cast<std::size_t>(bytes), 0);
  return room.data();
}
// The map: square grids round the launch point, `span` metres wide. First the photo's grey, then the water, then the heights in
// decimetres (16 bits), with this many samples on a side.
EMSCRIPTEN_KEEPALIVE int kl_nav_site(int photo, int water, int heights, double span) {
  const auto square = [](int side) { return static_cast<std::size_t>(side) * static_cast<std::size_t>(side); };
  if (photo < 2 || water < 2 || heights < 3 || heights % 2 == 0 || !(span > 0.0) || room.size() != square(photo) + square(water) + 2 * square(heights)) {
    error = "the map does not have the size it says";
    return 1;
  }
  auto site = std::make_shared<kestrel::AtlasSite>();
  site->size = photo;
  site->samples = heights;
  site->span = span;
  const std::uint8_t* at = room.data();
  site->grey.assign(at, at + square(photo));
  at += square(photo);
  site->water.assign(at, at + square(water));
  at += square(water);
  site->heights.resize(square(heights));
  std::copy_n(at, 2 * square(heights), reinterpret_cast<std::uint8_t*>(site->heights.data()));
  nav_site = std::move(site);
  return 0;
}
EMSCRIPTEN_KEEPALIVE int kl_nav_new(const char* config, int seed) {
  try {
    nav = std::make_unique<kestrel::NavFlight>(config, nav_site, static_cast<std::uint64_t>(seed));
    return 0;
  } catch (const std::exception& e) {
    error = e.what();
    return 1;
  }
}
EMSCRIPTEN_KEEPALIVE int kl_nav_advance(double seconds) { return nav->advance(seconds) ? 1 : 0; }
EMSCRIPTEN_KEEPALIVE const char* kl_nav_state(int line) {
  out = nav->state(static_cast<std::size_t>(line));
  return out.c_str();
}
EMSCRIPTEN_KEEPALIVE int kl_nav_use(const char* name, int on) { return nav->use(name, on != 0) ? 1 : 0; }
EMSCRIPTEN_KEEPALIVE int kl_nav_go(double north, double east, double height) { return nav->go({north, east}, height) ? 1 : 0; }
EMSCRIPTEN_KEEPALIVE void kl_nav_resume() { nav->resume(); }
EMSCRIPTEN_KEEPALIVE const double* kl_nav_blocks() { return nav->blocks().data(); }
// The radar altimeter's last profile: RadarAltimeter::kBins numbers of 32 bits, dB above the noise.
EMSCRIPTEN_KEEPALIVE const float* kl_nav_profile() { return nav->sim().radar() ? nav->sim().radar()->last().profile.data() : nullptr; }
EMSCRIPTEN_KEEPALIVE int kl_overhead_load() {
  try {
    overhead = std::make_unique<kestrel::OverheadNet>(std::string(room.begin(), room.end()));
    return 0;
  } catch (const std::exception& e) {
    error = e.what();
    return 1;
  }
}
// Aircraft in the picture in kl_room: how many, then for each its class, score and place in pixels.
EMSCRIPTEN_KEEPALIVE const double* kl_overhead_find(int width, int height, double sure) {
  static std::vector<double> found;
  found = {0.0};
  if (!overhead || width < 8 || height < 8 || room.size() != 3 * static_cast<std::size_t>(width) * static_cast<std::size_t>(height)) return found.data();
  for (const auto& f : overhead->find(room.data(), width, height, sure)) {
    found.insert(found.end(), {static_cast<double>(f.kind), f.score, f.x, f.y});
    found[0] += 1.0;
  }
  return found.data();
}
}
