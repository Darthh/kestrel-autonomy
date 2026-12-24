#pragma once

#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/nav.hpp"

// Kestrel's plug-in interface for mission behaviour, version 1.
//
// A skill is a piece of autonomy someone else wrote: a search pattern, a loiter, a learned
// policy. It sees only what the vehicle estimates about itself, and it can only *ask* for
// motion. Every request passes through the same layers as Kestrel's own survey: the
// contingency branches of the behavior tree above it (emergency landing, return home on
// geofence, lost link, battery, navigation or safety-monitor grounds) and the runtime safety
// monitor below it (fence, no-fly zones, terrain). So a skill can be swapped in without being
// trusted, which is the idea behind open autonomy architectures such as the Navy's A-GRA and
// autonomy SDKs that host third-party behaviours. The vehicle side of the interface is
// Mission; team-level tasking (the lane auction in kestrel_swarm) sits above it.
namespace kestrel::api {

constexpr int kVersion = 1;

// What a skill may see. Estimates only, never the truth.
struct VehicleView {
  double t = 0.0;
  Vec3 position = Vec3::Zero();  // estimated, NED from the home pad, m
  Vec3 velocity = Vec3::Zero();
  double sigma_h = 0.0;          // m, horizontal 1-sigma of the estimate
  double battery = 100.0;        // %
  double altitude = 40.0;        // m, the mission's cruise altitude
  bool carrying = false;         // a slung load is on the hook
  Vec3 load_offset = Vec3::Zero();  // where it hangs relative to the vehicle, NED, m (cable-angle sensor)
};

// What a skill may ask for.
struct Request {
  enum class Kind { Goto, Hold, Done };
  Kind kind = Kind::Hold;
  Vec3 target = Vec3::Zero();    // Goto: where to fly (NED)
  Vec3 velocity = Vec3::Zero();  // Goto: the target's own velocity, fed forward (a drifting datum)
  bool route = true;             // let the planner route around no-fly zones and known jammers
  bool release = false;          // open the hook and drop a slung load
  std::string status;            // logged when it changes
};

class Skill {
 public:
  virtual ~Skill() = default;
  virtual Request tick(const VehicleView& view) = 0;  // 10 Hz while the skill has control
  // A copy with the same progress, for sim checkpoints (instant rewind in the live station).
  // A skill that returns null still flies; rewinding its session replays from the start.
  virtual std::unique_ptr<Skill> clone() const { return nullptr; }
};

// Builds a skill from the scenario's `skill_args`; throws std::invalid_argument on bad args.
using Factory = std::function<std::unique_ptr<Skill>(const std::vector<double>& args)>;

// Plug-ins register a factory under a name; a scenario picks it with `skill = <name>`.
// Returns false if the name is taken or the plug-in was built against another API version.
bool registerSkill(const std::string& name, Factory factory, int api_version = kVersion);
// Throws std::invalid_argument for an unknown name or bad arguments.
std::unique_ptr<Skill> makeSkill(const std::string& name, const std::vector<double>& args);
std::vector<std::string> skillNames();

// A plug-in as a shared library, loaded with `kestrel_sim --plugin FILE`. It includes this header,
// links nothing of Kestrel's, and has in one of its files (examples/figure_eight.cpp):
//
//   KESTREL_PLUGIN(add) {
//     add("my_skill", [](const std::vector<double>& args) { return std::make_unique<MySkill>(args); });
//   }
//
// It runs with all the rights of the program that loads it, so load only code you trust. No scenario
// file can load one.
using AddSkill = std::function<void(const std::string& name, Factory factory)>;

// What the two sides must agree on before a C++ object may cross from one to the other.
struct PluginBuild {
  int version;                   // kVersion
  unsigned view_size, request_size;
  const char* library;           // the C++ standard library, and its debug mode
};
#ifndef KESTREL_CXX_LIBRARY  // a test builds a plug-in that says something else
#if defined(_MSC_VER)
#define KESTREL_CXX_TEXT_(x) #x
#define KESTREL_CXX_TEXT(x) KESTREL_CXX_TEXT_(x)
#define KESTREL_CXX_LIBRARY "Visual C++, iterator debug level " KESTREL_CXX_TEXT(_ITERATOR_DEBUG_LEVEL)
#elif defined(_LIBCPP_VERSION)
#define KESTREL_CXX_LIBRARY "libc++"
#else
#define KESTREL_CXX_LIBRARY "libstdc++"
#endif
#endif
constexpr PluginBuild kPluginBuild{kVersion, sizeof(VehicleView), sizeof(Request), KESTREL_CXX_LIBRARY};

#ifdef _WIN32
#define KESTREL_PLUGIN_EXPORT extern "C" __declspec(dllexport)
#else
#define KESTREL_PLUGIN_EXPORT extern "C" __attribute__((visibility("default")))
#endif
// NOLINTBEGIN(bugprone-macro-parentheses): the argument names a parameter
#define KESTREL_PLUGIN(add)                                                                                           \
  static void kestrelPluginSkills(const kestrel::api::AddSkill&);                                                     \
  KESTREL_PLUGIN_EXPORT const kestrel::api::PluginBuild* kestrel_plugin_build() { return &kestrel::api::kPluginBuild; } \
  KESTREL_PLUGIN_EXPORT void kestrel_plugin_add(const kestrel::api::AddSkill* skills) { kestrelPluginSkills(*skills); } \
  static void kestrelPluginSkills(const kestrel::api::AddSkill& add)
// NOLINTEND(bugprone-macro-parentheses)

}  // namespace kestrel::api
