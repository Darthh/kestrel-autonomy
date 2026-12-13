// kestrel_live: the LiveSession behind a small C interface, compiled to WebAssembly for the
// live ground station (dashboard/live). Strings returned stay valid until the next call.
// Commands return 0 on success, or 1 with the reason in kl_error().
#include <emscripten/emscripten.h>

#include <exception>
#include <memory>
#include <string>

#include "kestrel/live.hpp"

namespace {
std::unique_ptr<kestrel::LiveSession> session;
std::string out, error;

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
EMSCRIPTEN_KEEPALIVE const char* kl_export() {
  out = session ? session->exportConfig() : "";
  return out.c_str();
}
EMSCRIPTEN_KEEPALIVE const char* kl_tree(int agent) {
  if (guarded([&] { out = session->tree(agent); })) out = "null";
  return out.c_str();
}
EMSCRIPTEN_KEEPALIVE int kl_zone(const char* key, double north, double east, double radius) {
  return guarded([&] { session->addZone(key, north, east, radius); });
}
EMSCRIPTEN_KEEPALIVE int kl_end_zone(const char* key, int index) { return guarded([&] { session->endZone(key, index); }); }
EMSCRIPTEN_KEEPALIVE int kl_fail(int agent) { return guarded([&] { session->failAgent(agent); }); }
EMSCRIPTEN_KEEPALIVE int kl_outage(const char* key, double seconds) { return guarded([&] { session->outage(key, seconds); }); }
EMSCRIPTEN_KEEPALIVE int kl_wind(double speed, double from_deg) { return guarded([&] { session->setWind(speed, from_deg); }); }
EMSCRIPTEN_KEEPALIVE int kl_rewind(double target) { return guarded([&] { session->rewind(target); }); }
}
