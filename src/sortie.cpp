#include "kestrel/sortie.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>

#include "kestrel/math.hpp"
#include "kestrel/touchdown.hpp"

namespace kestrel::sortie {
namespace {

constexpr double kDegrees = kPi / 180;

// Illustrative motors and batteries, by the ids of pilot-model.ts's drones.
struct Profile {
  double mass, arm, rotor_radius;
  double roll_inertia, yaw_inertia;
  double motor_tau, thrust_to_weight;
  double drain_hover, drain_speed2;
};
constexpr std::array<Profile, 9> kProfiles = {{
    {0.72, 0.145, 0.075, 0.0045, 0.008, 0.024, 3.5, 0.138889, 0.00005144},  // Scout
    {0.42, 0.112, 0.063, 0.0016, 0.003, 0.016, 4.5, 0.205, 0.000063},       // Swift, light racing quad
    {1.32, 0.205, 0.11, 0.015, 0.027, 0.043, 2.65, 0.062, 0.000035},        // Atlas, camera platform
    {0.92, 0.19, 0.12, 0.006, 0.011, 0.03, 3.0, 0.037, 0.00003},            // Mavic 3T, 920 g folding quad, about 45 min hover
    {3.2, 0.3, 0.19, 0.045, 0.08, 0.05, 3.0, 0.14, 0.00006},                // 15-inch fiber FPV carrying its spool, about 12 min
    {1.32, 0.205, 0.11, 0.015, 0.027, 0.043, 2.65, 0.001, 0.0},             // MQ-9 stand-in: stable response, fuel for about 27 h
    {1.8, 0.25, 0.13, 0.024, 0.041, 0.05, 2.6, 0.007, 0.000001},            // SHARK, the same hover-capable proxy as the Reaper
    {0.95, 0.16, 0.089, 0.006, 0.01, 0.022, 4.0, 0.16, 0.00005},            // Wild Hornets FPV, illustrative practice quad
    {1.8, 0.25, 0.13, 0.024, 0.041, 0.05, 2.6, 0.0023, 0.0},                // V-BAT, the SHARK's proxy with fuel for about 12 h
}};

constexpr double kDelay = 30.0;         // s from the confirmed mark to the hit
constexpr double kSearchRadius = 1200;  // m round the middle of a search area in which the launcher stands
constexpr double kNear = 60.0;          // m, a mark this close to it counts
constexpr double kSharp = 14.0;         // pixels long that it must be in the picture to be told from a truck
constexpr double kHome = 250.0;         // m from the base at which the V-BAT lands itself

// Where the launcher may stand: open ground beside trees, 4 to 10 km behind the front. All of it is made up. strike.test.ts checks
// the spots against the map.
struct Area {
  const char* name;
  double x, y;
  std::array<std::array<double, 2>, 6> spots;
};
constexpr std::array<Area, 5> kAreas = {{
    {"Orikhovo-Vasylivka", 9900, 5200, {{{10123, 4738}, {9784, 6310}, {9401, 5875}, {10223, 4200}, {9125, 4557}, {8831, 4990}}}},
    {"Bohdanivka", 10400, -1300, {{{10947, -926}, {9376, -1449}, {10310, -1938}, {9932, -1423}, {10860, -1421}, {11091, -2118}}}},
    {"Dubovo-Vasylivka", 12300, 2300, {{{12856, 2015}, {12840, 2626}, {11925, 1833}, {12703, 1545}, {11254, 1913}, {12530, 3126}}}},
    {"Zaliznianske", 13200, 7200, {{{12787, 7362}, {13412, 6559}, {13072, 8092}, {13480, 7678}, {14068, 7894}, {13523, 7194}}}},
    {"Minkivka", 7900, 7900, {{{7019, 7415}, {7712, 7335}, {7712, 8007}, {8399, 8205}, {8137, 7777}, {8276, 8780}}}},
}};

double clampTo(double v, double low, double high) { return std::max(low, std::min(high, v)); }
template <class List>
std::size_t pick(const List& from, double share) {
  return std::min(from.size() - 1, static_cast<std::size_t>(share * static_cast<double>(from.size())));
}

}  // namespace

static_assert(sizeof(State) % sizeof(double) == 0 && offsetof(State, profile) == 41 * sizeof(double), "kFields names every field in order");

Flight::Flight(const Ground& ground) : ground_(ground) {
  s.drag = 1;
  s.since = -1;
}

void Flight::reset(double x, double y, double yaw, double height) {
  s.x = x;
  s.y = y;
  s.agl = std::max(height, s.altitude);
  const std::optional<double> roof = ground_.roof(x, y);
  s.above_roof = roof.has_value();
  s.z = (roof ? *roof : ground_.height(x, y)) + s.agl + kSkid;
  s.yaw = yaw;
  s.battery = 100;
  s.voltage = 4.1;
  s.pitch = s.roll = s.vx = s.vy = s.vz = s.v = 0;
  s.trip = s.time = s.wind_x = s.wind_y = s.power = 0;
  s.over = s.burns = 0;
  s.since = -1;
  outcome_.clear();
  s.grounded = s.agl == 0;
  s.rolling = s.touch = 0;

  const Profile& p = kProfiles[std::min(kProfiles.size() - 1, static_cast<std::size_t>(s.profile))];
  RotorSpec spec;
  spec.mass = p.mass;
  spec.arm = p.arm;
  spec.rotor_radius = p.rotor_radius;
  spec.inertia = {p.roll_inertia, p.roll_inertia, p.yaw_inertia};
  spec.motor_tau = p.motor_tau;
  spec.thrust_to_weight = p.thrust_to_weight;
  quad_ = Rotorcraft(spec);
  quad_.settle(yaw);
  // Initialise an airborne start at steady hover without charging the flight clock.
  for (int i = 0; i < 60; ++i) quad_.step(-gravityNed(), yaw, 1, 1, kTick);
  BatterySpec battery;
  battery.drain_hover = p.drain_hover;
  battery.drain_speed2 = p.drain_speed2;
  pack_ = Battery(battery);

  // Whoever begins the mission again has still to reach the search area.
  s.arrived = s.until = 0;
  note_.clear();
  guide();
}

void Flight::end(const std::string& why) {
  s.over = 1;
  outcome_ = why;
}
// The flight is over, and what is left of it lies here.
void Flight::lose(const std::string& why, bool burns) {
  end(why);
  s.since = 0;
  s.burns = burns;
}

void Flight::step(const Sticks& sticks) {
  if (s.since >= 0) {  // time goes on after a crash
    s.since += kTick;
    s.time += kTick;
  }
  if (s.over == 0) fly(sticks);
  if (phase() != Phase::None) hunt();
}

void Flight::fly(Sticks sticks) {
  if (s.grounded != 0) {
    if (sticks.lift <= 0.05) return;
    s.grounded = 0;
  }
  if (sticks.lift > 0.05) s.rolling = 0;
  // With nothing left to run on, it comes down where it is.
  const bool empty = s.battery <= 0;
  if (empty) sticks = {0, 0, -1, 0};
  const Mode mode = empty ? Mode::Normal : static_cast<Mode>(static_cast<int>(s.mode));
  const Limits& m = s.limits[static_cast<std::size_t>(mode)];
  const double c = std::cos(s.yaw), sn = std::sin(s.yaw);
  const double input = std::max(1.0, std::hypot(sticks.forward, sticks.right));
  const double east = (sticks.forward * sn + sticks.right * c) / input, north = (sticks.forward * c - sticks.right * sn) / input;
  // Westerly mean plus correlated gusts, weak near the surface.
  const double t = s.time, wind = s.wind * clampTo(std::log1p(s.agl * 5) / std::log(51.0), 0.2, 1.4);
  s.wind_x = wind * (1 + 0.18 * std::sin(t * 0.71) + 0.07 * std::sin(t * 2.1));
  s.wind_y = wind * (0.19 * std::sin(t * 1.1) + 0.08 * std::sin(t * 3.4));
  const double ax = s.vx - s.wind_x, ay = s.vy - s.wind_y, air = std::hypot(ax, ay);
  const double drag = (0.088 + 0.0074 * air) * s.drag, drag_z = s.vz * (0.18 + 0.034 * std::abs(s.vz));
  double tx = 0, ty = 0, up = kGravity;
  if (s.rolling != 0) {
    const double brake = std::min(1.0, (s.span > 0 ? 4 : 7) / std::max(s.v, 0.1));
    s.vx -= s.vx * brake * kTick;
    s.vy -= s.vy * brake * kTick;
  } else if (mode == Mode::Fpv) {
    const double lean = std::hypot(east, north), angle = lean * m.tilt * kDegrees;
    const double collective = kGravity * (1 + sticks.lift * (sticks.lift > 0 ? 1.6 : 0.92));
    const double k = collective * std::sin(angle) / std::max(1e-6, lean);
    tx = east * k;
    ty = north * k;
    up = collective * std::cos(angle);
  } else {
    // The landing help slows the descent over the last metres. FPV has none.
    const double target = sticks.lift * (sticks.lift > 0 ? m.climb : std::min(m.descent, flareSink(s.agl)));
    up = kGravity + clampTo((target - s.vz) * 3.1 + drag_z, -6, 10);
    tx = (m.speed * east - s.vx) * 1.65 + drag * ax;
    ty = (m.speed * north - s.vy) * 1.65 + drag * ay;
    const double factor = std::max(1.0, std::hypot(tx, ty) / (up * std::tan(m.tilt * kDegrees)));
    tx /= factor;
    ty /= factor;
  }
  // Kestrel's rotor model uses north, east, down. The yaw stick becomes a heading error for its 2.5/s yaw loop.
  quad_.step({ty, tx, -up}, s.yaw + m.yaw * kDegrees * sticks.turn / 2.5, 1, groundEffectGain(s.agl + kSkid, quad_.spec().rotor_radius), kTick);
  const auto& r = quad_.attitude();
  const Vec3 a = quad_.thrust();
  const double load = pack_.spec().drain_hover * std::pow(a.norm() / kGravity, 1.5) + pack_.spec().drain_speed2 * air * air;
  pack_.step(load, kTick);
  s.yaw = yawOf(r);
  s.pitch = std::atan2(-r(2, 0), std::hypot(r(0, 0), r(1, 0)));
  s.roll = std::atan2(r(2, 1), r(2, 2));
  s.battery = pack_.usable();
  s.voltage = pack_.voltage(load);
  s.power = a.norm() / kGravity;
  if (s.rolling == 0) {
    s.vx += (a.y() - drag * ax) * kTick;
    s.vy += (a.x() - drag * ay) * kTick;
    s.vz += (-a.z() - kGravity - drag_z) * kTick;
  }
  s.v = std::hypot(s.vx, s.vy);

  const double old_x = s.x, old_y = s.y, old_z = s.z;
  const bool over_roof = s.above_roof != 0;
  // At the edge of the map it can go no further.
  s.x = clampTo(s.x + s.vx * kTick, -kHalf, kHalf);
  s.y = clampTo(s.y + s.vy * kTick, -kHalf, kHalf);
  if (std::abs(s.x) >= kHalf) s.vx = 0;
  if (std::abs(s.y) >= kHalf) s.vy = 0;
  s.z += s.vz * kTick;
  // Approaching a roof from the side below its eaves is an impact, never a snap upwards through the building. Use the roof for landing
  // flare too.
  const std::optional<double> roof = ground_.roof(s.x, s.y);
  const bool above = roof && old_z >= *roof + kSkid - 1e-5;
  s.above_roof = above;
  const double floor = (above ? *roof : ground_.height(s.x, s.y)) + kSkid;
  // On its wheels it follows the ground, unless that drops away as at the edge of a roof.
  s.z = s.rolling != 0 && s.z - floor < 0.3 ? floor : std::max(floor, s.z);
  s.agl = s.z - floor;
  if (s.agl > 0) s.rolling = 0;
  s.trip += std::hypot(s.x - old_x, s.y - old_y, s.z - old_z);
  s.time += kTick;
  const std::string hit = ground_.collision(s.x, s.y, s.z);
  if (!hit.empty()) {
    if (std::hypot(s.v, s.vz) >= kBump) return lose(hit, true);
    // A slow aircraft is pushed back, unless it began inside.
    if (!ground_.collision(old_x, old_y, old_z).empty()) return;
    s.x = old_x;
    s.y = old_y;
    s.z = old_z;
    s.vx *= -0.4;
    s.vy *= -0.4;
    s.vz *= -0.4;
    return;
  }
  if (s.agl > 0) return;
  if (s.rolling == 0) touchDown(old_x, old_y, over_roof);
  if (s.over != 0 || s.v > 0.4) return;
  s.rolling = 0;
  s.grounded = 1;
  s.vx = s.vy = s.vz = s.v = 0;
  if (empty) return lose("Battery empty", false);
  // The practice mission ends on the pad.
  if (s.mission != 0 && phase() == Phase::None && !above && std::hypot(kPadX - s.x, kPadY - s.y) <= kPadRadius) end("Landed on the pad");
}

void Flight::touchDown(double old_x, double old_y, bool over_roof) {
  const bool above = s.above_roof != 0;
  const auto rise = [this](double x, double y) { return ground_.height(s.x + x, s.y + y) - ground_.height(s.x - x, s.y - y); };
  // Ground that comes up under it counts as well.
  const double rising = above || over_roof ? 0 : std::max(0.0, ground_.height(s.x, s.y) - ground_.height(old_x, old_y)) / kTick;
  const double slope = s.span > 0 && !above ? std::hypot(rise(4, 0), rise(0, 4)) / 8 : 0;
  s.touch = -s.vz + rising;
  const std::string fault =
      touchdownFault({s.touch, s.v, std::hypot(s.pitch, s.roll), slope}, s.span > 0 ? 1.25 * s.limits[0].speed : kBump);
  if (!above && ground_.water(s.x, s.y)) return lose("Lost in the water", !fault.empty());
  if (!fault.empty()) return lose(fault, true);
  s.rolling = 1;
  s.vz = 0;
}

void Flight::say(const std::string& note, double seconds) {
  note_ = note;
  s.until = s.time + seconds;
}

void Flight::seek(double area, double spot, double heading) {
  area_ = pick(kAreas, area);
  const Area& a = kAreas[area_];
  const auto& at = a.spots[pick(a.spots, spot)];
  s.phase = static_cast<double>(Phase::Search);
  s.area_x = a.x;
  s.area_y = a.y;
  s.launcher_x = at[0];
  s.launcher_y = at[1];
  s.launcher_yaw = heading * 2 * kPi;
  s.marked = s.arrived = s.tracking = s.until = 0;
  note_.clear();
  guide();
}

bool Flight::mark(const std::optional<Vec2>& at, double pixels) {
  if (phase() != Phase::Search) return true;
  if (!at) {
    say("Point the cross at the ground to mark it.");
    return true;
  }
  if (std::hypot(at->x() - s.launcher_x, at->y() - s.launcher_y) > kNear) {
    say("No launcher there. Keep looking.");
    return false;
  }
  if (pixels < kSharp) {
    say("Something is there. Zoom in until you can tell what it is.");
    return true;
  }
  s.phase = static_cast<double>(Phase::Inbound);
  s.marked = s.time;
  s.tracking = 1;
  guide();
  say("Confirmed: SA-11 Buk. Position sent, HIMARS is firing. Keep the camera on it.", 8);
  return true;
}

void Flight::hunt() {
  if (phase() == Phase::Search && s.arrived == 0 && std::hypot(s.area_x - s.x, s.area_y - s.y) < kSearchRadius + 1800) {
    s.arrived = 1;
    say("The launcher is within 1.2 km of the middle of the circle. Zoom to about 4× in infrared (I) and sweep the fields: its engine glows.", 10);
  }
  if (phase() == Phase::Inbound && s.marked + kDelay - s.time <= 0) {
    s.phase = static_cast<double>(Phase::Home);
    say("Direct hit. The Buk is destroyed. Bring the V-BAT home.", 10);
  }
  if (phase() == Phase::Home && s.over == 0 && std::hypot(kPadX - s.x, kPadY - s.y) < kHome) end("Back at base");
  guide();
}

// How long it is to the hit, and how far and which way it is to where the task leads.
void Flight::guide() {
  const Phase now = phase();
  s.left = now == Phase::Inbound || now == Phase::Home ? s.marked + kDelay - s.time : std::numeric_limits<double>::infinity();
  const double x = now == Phase::Home ? kPadX : now == Phase::Inbound ? s.launcher_x : s.area_x;
  const double y = now == Phase::Home ? kPadY : now == Phase::Inbound ? s.launcher_y : s.area_y;
  s.range = std::hypot(x - s.x, y - s.y);
  s.turn = wrapPi(std::atan2(x - s.x, y - s.y) - s.yaw);
}

const char* Flight::area() const { return kAreas[area_].name; }

std::string Flight::task() const {
  switch (phase()) {
    case Phase::None: return "";
    case Phase::Home: return "Return to Lazurnyi Field";
    case Phase::Inbound: return "HIMARS impact";
    case Phase::Search: break;
  }
  return s.arrived != 0 ? "Find the Buk" : "Fly to the search area";
}

}  // namespace kestrel::sortie
