#include "kestrel/patrol.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <sstream>
#include <utility>

#include "kestrel/json.hpp"
#include "kestrel/math.hpp"
#include "kestrel/touchdown.hpp"

namespace kestrel::patrol {
namespace {

constexpr double kTurn = 2 * kPi;
constexpr double kMile = 1852.0;
constexpr double kOverhead = kDeckHigh + 45;  // m above the sea at which it comes to the cutter to land, over the mast
constexpr double kGone = 52000;               // m, further out than this a smuggler has got away
constexpr double kOrbit = 1800;
constexpr double kHeard = 1000;  // a smuggler hears the drone's propeller within this many metres
constexpr double kWidest = 0.7, kClosest = 0.018;  // rad, the camera's pictures

constexpr const char* kStone = "Stone";
constexpr const char* kVbat = "V-BAT";
const char* nameOf(const Unit& u) { return u.helo() ? "Helicopter" : "Boat"; }

constexpr std::array<Type, 5> kTypes = {{
    {"skiff", 12, 2.6, 2, 18 * kKnot, 34 * kKnot, 11000, 14000, 18000, false, true,
     "Open skiff, about 12 m. Three outboards, four people, fuel drums and wrapped bales. No lights, no AIS."},
    {"lpv", 15, 2.8, 1.5, 10 * kKnot, 13 * kKnot, 3500, 8000, 10000, false, true,
     "Low-profile vessel, about 15 m. Hull awash, small cabin, hot exhaust at the stern. No lights, no AIS."},
    {"panga", 8, 2, 2, 3 * kKnot, 3 * kKnot, 8000, 12000, 16000, true, false,
     "Open skiff, about 8 m. One outboard, two people hauling a net. One lamp, no AIS."},
    {"longliner", 24, 6.4, 9, 6 * kKnot, 6 * kKnot, 22000, 24000, 26000, true, false,
     "Longliner, about 24 m. Deck lights on, crew working the lines."},
    {"cargo", 200, 32, 26, 16 * kKnot, 16 * kKnot, 40000, 35000, 40000, true, false,
     "Container ship, about 200 m. Navigation lights on, steady course."},
}};

constexpr std::array<const char*, 5> kAlerts = {"suspect vessel, send a boat", "it is running", "packages overboard",
                                                "request the helicopter", "harmless, stand down"};
constexpr std::array<const char*, 4> kStatuses = {"unknown", "suspect", "cleared", "held"};
constexpr std::array<const char*, 3> kUnits = {"lri", "oth", "helo"};
constexpr std::array<const char*, 4> kStates = {"aboard", "going", "alongside", "returning"};
constexpr std::array<const char*, 5> kAutos = {"hand", "point", "orbit", "search", "land"};
constexpr std::array<const char*, 6> kPhases = {"deck", "launch", "flying", "landing", "crashed", "over"};
constexpr std::array<const char*, 4> kTones = {"", "good", "bad", "new"};
template <class Names, class E>
const char* nameIn(const Names& names, E value) {
  return names[static_cast<std::size_t>(value)];
}

double clampTo(double v, double low, double high) { return std::max(low, std::min(high, v)); }
long rounded(double v) { return static_cast<long>(std::floor(v + 0.5)); }
void put(Point& at, const Point& p) {
  at.x = p.x;
  at.y = p.y;
}
std::string format(const char* how, double v) {
  char text[48];
  std::snprintf(text, sizeof text, how, v);
  return text;
}
std::string count(long n) { return std::to_string(n); }

}  // namespace

double apart(const Point& a, const Point& b) { return std::hypot(a.x - b.x, a.y - b.y); }
double bearing(const Point& from, const Point& to) { return std::atan2(to.x - from.x, to.y - from.y); }
Point ahead(const Point& p, double heading, double metres) {
  return {p.x + std::sin(heading) * metres, p.y + std::cos(heading) * metres};
}

Point lead(const Point& from, const Mover& to, double speed) {
  const double dx = to.x - from.x, dy = to.y - from.y;
  const double vx = std::sin(to.heading) * to.speed, vy = std::cos(to.heading) * to.speed;
  const double a = vx * vx + vy * vy - speed * speed, b = 2 * (dx * vx + dy * vy), c = dx * dx + dy * dy;
  const double root = b * b - 4 * a * c;
  if (std::abs(a) < 1e-6 || root < 0) return to;
  double soonest = std::numeric_limits<double>::infinity();
  for (const double sign : {-1.0, 1.0}) {
    const double at = (-b + sign * std::sqrt(root)) / (2 * a);
    if (at > 0) soonest = std::min(soonest, at);
  }
  if (std::isinf(soonest)) return to;
  soonest = std::min(1800.0, soonest);
  return {to.x + vx * soonest, to.y + vy * soonest};
}

std::string position(const Point& p) {
  const auto part = [](double degrees, const char* wide, char plus, char minus) {
    const long tenths = rounded(std::abs(degrees) * 600);
    return format(wide, std::floor(static_cast<double>(tenths) / 600)) + "°" + format("%04.1f", static_cast<double>(tenths % 600) / 10)
           + "′" + (degrees < 0 ? minus : plus);
  };
  return part(1.52 + p.y / 110574, "%02.0f", 'N', 'S') + " " + part(-91.04 + p.x / 111280, "%03.0f", 'E', 'W');
}

std::string compass(double heading) {
  const double round = std::fmod(std::fmod(heading, kTurn) + kTurn, kTurn);
  return format("%03.0f", static_cast<double>(rounded(round * (180 / kPi)) % 360)) + "°";
}

const Type& typeOf(Kind kind) { return kTypes[static_cast<std::size_t>(kind)]; }

Patrol::Patrol(std::uint32_t seed) : seed_(seed) {
  cutter.heading = drone.heading = drone.pitch = camera.az = kPi / 2;
  cutter.speed = 12 * kKnot;
  vessels.reserve(6);  // tracks point to them
  const auto north = [this] { return wrapPi((random() - 0.5) * 1.2); };
  place(Kind::Skiff, 11000, 16000, north());
  place(Kind::Lpv, 8000, 13000, north());
  place(Kind::Panga, 6000, 15000, random() * kTurn);
  place(Kind::Panga, 9000, 17000, random() * kTurn);
  place(Kind::Longliner, 7000, 16000, random() * kTurn, "ESTRELLA DEL SUR");
  place(Kind::Cargo, 12000, 18000, 4.4 + random() * 0.6, "PACIFIC MERIT");
  const auto unit = [this](UnitId id, const char* name, double knots, double length) {
    Unit& u = units[static_cast<std::size_t>(id)];
    u.id = id;
    u.name = name;
    u.top = knots * kKnot;
    u.length = length;
  };
  unit(UnitId::Interceptor, "Long Range Interceptor", 40, 10.7);
  unit(UnitId::Boat, "Over the Horizon boat", 40, 7.9);
  unit(UnitId::Helicopter, "MH-65 helicopter", 140, 11.6);
  board();
}

// Mulberry32: every seed is another night.
double Patrol::random() {
  seed_ += 0x6d2b79f5u;
  std::uint32_t v = (seed_ ^ (seed_ >> 15u)) * (1u | seed_);
  v = (v + (v ^ (v >> 7u)) * (61u | v)) ^ v;
  return static_cast<double>(v ^ (v >> 14u)) / 4294967296.0;
}

void Patrol::place(Kind kind, double near, double far, double course, const char* name) {
  const Type& type = typeOf(kind);
  for (int tries = 0;; ++tries) {
    const double heading = random() * kTurn;
    const Point at = ahead(cutter, heading, near + random() * (far - near));
    // Not on top of each other, and a smuggler comes past the cutter instead of leaving the box at once.
    if (tries < 200 && (std::any_of(vessels.begin(), vessels.end(), [&](const Vessel& v) { return apart(v, at) < 4500; })
                        || std::abs(wrapPi(course - bearing(cutter, at))) < (type.smuggler ? 1.9 : 1.0)))
      continue;
    Vessel v;
    put(v, at);
    v.kind = kind;
    v.name = name;
    v.heading = v.course = course;
    v.speed = type.cruise;
    v.bales = kind == Kind::Skiff ? 5 : 0;
    vessels.push_back(std::move(v));
    return;
  }
}

void Patrol::say(const char* from, std::string text, Tone tone) { radio.push_back({t, from, std::move(text), tone}); }

// What is on the ship moves with it.
void Patrol::board() {
  if (phase == Phase::Deck) {
    put(drone, deck());
    drone.z = kStands;
    drone.heading = cutter.heading;
  }
  for (Unit& u : units) {
    if (u.state != UnitState::Aboard && !(u.state == UnitState::Going && u.wait > 0)) continue;
    put(u, ahead(cutter, cutter.heading, u.helo() ? -kDeckAft : -72));
    u.z = u.helo() ? kDeckHigh + 2 : 0;
    u.heading = cutter.heading;
    u.speed = cutter.speed;
  }
}

void Patrol::launch() {
  if (phase != Phase::Deck) return;
  phase = Phase::Launch;
  drone.went = t;
  if (!began_) began_ = t;
  say(kStone, "Green deck. V-BAT is cleared to launch.");
}

void Patrol::land() {
  if (phase != Phase::Flying) return;
  if (drone.autopilot == Auto::Land) return steer(Auto::Hand);
  searching = false;
  camera.on = false;
  camera.lock = nullptr;
  steer(Auto::Land);
  say(kStone, "Flight deck is clear. Bring it home.");
}

// A full tank, on its tail on the flight deck.
void Patrol::ready() {
  phase = Phase::Deck;
  drone.pitch = kPi / 2;
  drone.bank = drone.speed = drone.airborne = 0;
  drone.want_z = 600;
  drone.want_speed = kCruise;
  drone.autopilot = Auto::Hand;
  board();
}

void Patrol::lose(const std::string& why, const Mover* on) {
  phase = Phase::Crashed;
  wreck = {t, why, on};
  searching = false;
  camera.on = false;
  camera.lock = nullptr;
  drone.autopilot = Auto::Hand;
  drone.speed = 0;
  say(kStone, why + ". We are getting another V-BAT on deck.", Tone::Bad);
}

void Patrol::goOn() {
  if (phase != Phase::Over) return;
  phase = before_;
  over_due_ = std::numeric_limits<double>::infinity();
}

void Patrol::step(double dt, const Hands& hands) {
  if (phase == Phase::Over) return;
  t += dt;
  for (Vessel& v : vessels) sail(v, dt);
  steam(dt);
  if (scout.hull) sweep(dt);
  fly(dt, hands);
  board();
  for (Unit& u : units)
    if (u.state != UnitState::Aboard) send(u, dt);
  relieve();
  if (phase == Phase::Flying || phase == Phase::Landing) {
    sense();
    film(dt);
  }
  if (!std::all_of(vessels.begin(), vessels.end(), [](const Vessel& v) { return !v.type().smuggler || v.held || v.escaped; })) return;
  if (over_due_ == 0) over_due_ = t + 8;
  if (t > over_due_ && phase != Phase::Crashed) {
    before_ = phase;
    phase = Phase::Over;
  }
}

void Patrol::sail(Vessel& v, double dt) {
  const Type& type = v.type();
  double speed = type.cruise, heading = v.course;
  if (v.alarmed) {
    const double since = t - *v.alarmed;
    speed = type.run;
    heading += 0.45 * std::sin(since / 11);
    if (v.bales && !v.disabled && !v.held && since > 30 + 14 * (5 - v.bales)) {
      --v.bales;
      bales.push_back({{v.x, v.y}, false});
    }
  }
  if (v.disabled || v.held) speed = 0;
  v.speed += clampTo(speed - v.speed, -1.6 * dt, 0.9 * dt);
  v.heading = wrapPi(v.heading + clampTo(wrapPi(heading - v.heading), -0.2 * dt, 0.2 * dt));
  put(v, ahead(v, v.heading, v.speed * dt));
  if (type.smuggler && !v.escaped && !v.held && std::hypot(v.x, v.y) > kGone) {
    v.escaped = true;
    const Track* track = trackOf(v);
    say(kStone, (track ? track->id : "A smuggler we never found") + " has left the area. We lost that one.", Tone::Bad);
  }
}

// The first thing that comes close makes a smuggler run from it.
void Patrol::alarm(Vessel& v, const Point& from, bool by_drone) {
  if (v.alarmed || !v.type().smuggler || v.held) return;
  v.alarmed = t;
  v.course = wrapPi(bearing(from, v));
  if (by_drone) ++tally.heard;
  const Track* track = trackOf(v);
  if (track && t - track->seen < 20)
    say(kVbat, track->id + (by_drone ? " heard us and is running. Stay higher or farther off." : " has seen the boats and is running."), Tone::Bad);
}

// The cutter patrols, and closes on the nearest suspect once there is one.
void Patrol::steam(double dt) {
  const Track* nearest = nullptr;
  for (const Track& k : tracks)
    if (k.status == Status::Suspect && (!nearest || apart(k, cutter) < apart(*nearest, cutter))) nearest = &k;
  // A drone on its way off the deck or onto it needs a steady ship.
  const bool steady = phase == Phase::Launch || phase == Phase::Landing;
  const double heading = steady ? cutter.heading : nearest ? bearing(cutter, *nearest) : kPi / 2;
  const double knots = !nearest ? 12 : apart(*nearest, cutter) < 1500 ? 5 : scout.returning ? 22 : 28;
  cutter.heading = wrapPi(cutter.heading + clampTo(wrapPi(heading - cutter.heading), -0.03 * dt, 0.03 * dt));
  cutter.speed += clampTo(knots * kKnot - cutter.speed, -0.15 * dt, 0.15 * dt);
  put(cutter, ahead(cutter, cutter.heading, cutter.speed * dt));
}

// Keep these offsets in sync with ESCORTS in vbat-model.ts.
Point Patrol::station() const {
  return ahead(ahead(cutter, cutter.heading, -178), cutter.heading + kPi / 2, scout.hull == 750 ? 132 : -132);
}

void Patrol::dispatch(int hull) {
  if (phase == Phase::Over) return;
  if (hull == 0) {
    if (!scout.hull || scout.returning) return;
    scout.returning = true;
    scout.destination = station();
    say(scout.name(), "Returning to formation.");
    return;
  }
  if (scout.hull || (hull != 750 && hull != 751)) return;
  scout.hull = hull;
  put(scout, station());
  scout.heading = cutter.heading;
  scout.speed = cutter.speed;
  // Start on the outward leg so the departing ship clears the guide.
  scout.destination = ahead(scout, cutter.heading + (hull == 750 ? 1 : -1) * kPi / 2, 3000);
  say(scout.name(), "Leaving formation to search. We will report radar contacts.", Tone::Good);
}

void Patrol::sweep(double dt) {
  auto& s = scout;
  if (s.returning) {
    s.destination = station();
    if (apart(s, s.destination) < 18 && std::abs(wrapPi(s.heading - cutter.heading)) < 0.18) {
      say(s.name(), "Back in formation.", Tone::Good);
      s = Scout{};
      return;
    }
  } else if (apart(s, s.destination) < 320) {
    // Parallel sweeps 6 km apart across the patrol box. Begin on the assigned flank.
    constexpr std::array<double, 6> rows = {3000, 9000, 15000, -3000, -9000, -15000};
    const auto row = s.leg / 2;
    s.destination = {(s.leg % 4 == 0 || s.leg % 4 == 3) ? 17000.0 : -17000.0,
                     rows[row] * (s.hull == 750 ? -1 : 1)};
    s.leg = (s.leg + 1) % (rows.size() * 2);
  }
  // Match the guide's velocity as the distance closes, even when recalled mid-turn.
  const double range = apart(s, s.destination);
  const double max_speed = 28 * kKnot;
  Point target = s.destination;
  double speed = 24 * kKnot;
  if (s.returning) {
    target = ahead(target, cutter.heading, 48 * cutter.speed);
    speed = std::min(max_speed, apart(s, target) / 48);
    if (range < 300) speed = std::max(speed, std::min(3.0, cutter.speed * 0.75));
  }
  const double error = wrapPi(bearing(s, target) - s.heading);
  s.heading = wrapPi(s.heading + clampTo(error, -0.03 * dt, 0.03 * dt));
  if (std::abs(error) > 0.8) speed = std::min(speed, 6.0);
  s.speed += clampTo(speed - s.speed, -0.22 * dt, 0.15 * dt);
  put(s, ahead(s, s.heading, s.speed * dt));

  if (s.returning || t < s.radar_due) return;
  s.radar_due = t + 2.5;
  for (Vessel& v : vessels) {
    if (v.held || v.escaped || apart(v, s) > v.type().radar) continue;
    fix(v, s.name());
  }
  // Credit only the range at which the lowest-profile vessel can be detected.
  for (std::size_t k = 0; k < covered.size(); ++k) {
    if (covered[k]) continue;
    const std::size_t column = k % kCells, row = k / kCells;
    const Point cell{(static_cast<double>(column) + 0.5) * kCell - kBox / 2, kBox / 2 - (static_cast<double>(row) + 0.5) * kCell};
    if (apart(cell, s) < typeOf(Kind::Lpv).radar) covered[k] = 1;
  }
}

// Fly by hand, to a point, round the selected contact, or along the search pattern.
void Patrol::steer(Auto autopilot, const Point* to) {
  if (phase != Phase::Flying || (autopilot == Auto::Orbit && !selected)) return;
  if (to) goal = *to;
  drone.autopilot = autopilot;
}

void Patrol::search(bool on) {
  if (phase != Phase::Flying) return;
  searching = on;
  if (!on) {
    if (drone.autopilot == Auto::Search) steer(Auto::Hand);
    return say(kVbat, "Sea search off.");
  }
  if (legs_.empty()) {
    // An expanding square round where the drone is, with legs 12 km apart.
    Point at{clampTo(drone.x, -6000, 6000), clampTo(drone.y, -6000, 6000)};
    for (int k = 0; k < 9; ++k) {
      const int round = k / 2 + 1;
      at = ahead(at, cutter.heading + k * kPi / 2, 9000.0 * round);
      legs_.push_back(at);
    }
  }
  steer(Auto::Search);
  drone.want_speed = std::max(drone.want_speed, 70 * kKnot);
  say(kVbat, "Sea search on. Flying an expanding square.");
}

void Patrol::takeOff(double dt) {
  Drone& d = drone;
  const double off = std::max(0.0, t - d.went - 3);  // the engine runs up first
  const double up = d.z < kDeckHigh + 45 ? std::min(5.0, off * 1.2) : 3.5;
  // Off its tail and onto the wing within 12 seconds.
  const double tilt = clampTo((off - 11) / 12, 0, 1);
  d.pitch = (kPi / 2) * (1 - tilt * tilt * (3 - 2 * tilt));
  d.speed = cutter.speed * (1 - tilt) + kCruise * tilt;
  d.z += up * dt;
  put(d, ahead(d, d.heading, d.speed * dt));
  if (tilt >= 1) {
    phase = Phase::Flying;
    say(kVbat, "On the wing. The search box is yours.");
    for (Vessel& v : vessels)
      if (!v.name.empty()) fix(v, "AIS");
  }
  d.airborne = off;
}

void Patrol::fly(double dt, const Hands& hands) {
  Drone& d = drone;
  if (phase == Phase::Launch) return takeOff(dt);
  if (phase == Phase::Crashed) {
    if (wreck.on) put(d, ahead(d, wreck.on->heading, wreck.on->speed * dt));
    if (t - wreck.since < kFlyAgain) return;
    ready();
    return launch();
  }
  if (phase == Phase::Landing) return settle(dt);
  if (phase != Phase::Flying) return;
  d.airborne += dt;
  if (hands.turn != 0) d.autopilot = Auto::Hand;
  // The autopilot stops at its floor. Who still holds the key down there goes on, slowly, into the sea.
  const bool low = d.z < kFloor + 5;
  d.want_z = clampTo(d.want_z + hands.climb * (low ? 20 : 60) * dt, low ? -20 : kFloor, kCeiling);
  d.want_speed = clampTo(d.want_speed + hands.throttle * 6 * dt, kSlow, kTop);
  const auto circle = [&d](const Point& centre, double radius) {
    return bearing(d, centre) - kPi / 2 + clampTo((apart(centre, d) - radius) / radius * 1.6, -1, kPi / 2);
  };
  std::optional<double> heading;
  if (d.autopilot == Auto::Search) {
    if (apart(d, legs_[leg_]) < 600) leg_ = (leg_ + 1) % legs_.size();
    goal = legs_[leg_];
    heading = bearing(d, goal);
  } else if (d.autopilot == Auto::Point) {
    heading = circle(goal, 700);
  } else if (d.autopilot == Auto::Orbit) {
    if (selected) heading = circle(reckon(*selected), kOrbit);
    else d.autopilot = Auto::Hand;
  } else if (d.autopilot == Auto::Land) {
    const Point pad = deck();
    const double left = apart(d, pad);
    const bool high = d.z > kOverhead + 8;
    d.want_z = kOverhead;
    d.want_speed = left < 1500 ? kSlow : 70 * kKnot;
    heading = high && left < 1500 ? circle(pad, 700) : bearing(d, pad);
    if (left < 200 && !high) {
      phase = Phase::Landing;
      drift_ = ahead({}, d.heading, d.speed);
      return;
    }
  }
  const double bank = heading ? clampTo(wrapPi(*heading - d.heading) * 1.4, -kBank, kBank) : hands.turn * kBank;
  d.bank += clampTo(bank - d.bank, -0.9 * dt, 0.9 * dt);
  d.speed += clampTo(d.want_speed - d.speed, -1.2 * dt, 1.2 * dt);
  d.heading = wrapPi(d.heading + 9.81 * std::tan(d.bank) / d.speed * dt);
  const double climb = clampTo((d.want_z - d.z) * 0.25, d.autopilot == Auto::Land ? -8 : -kClimb, kClimb);
  d.pitch += clampTo(0.04 + climb / d.speed - d.pitch, -0.3 * dt, 0.3 * dt);
  d.z += climb * dt;
  put(d, ahead(d, d.heading, d.speed * dt));
  for (Vessel& v : vessels)
    if (v.type().smuggler && std::hypot(apart(v, d), d.z) < kHeard) alarm(v, d, true);
  if (d.z > 30 || strike() || d.z > 0.5) return;
  d.z = 0;
  lose("Lost in the water");
}

// Whether it flew into a ship.
bool Patrol::strike() {
  const auto hits = [this](const Mover& ship, double length, double beam, double high) {
    const double off = apart(ship, drone), angle = bearing(ship, drone) - ship.heading;
    return drone.z < high && std::abs(off * std::cos(angle)) < length / 2 && std::abs(off * std::sin(angle)) < beam / 2;
  };
  if (hits(cutter, cutter.length, cutter.beam, cutter.high)) {
    lose("Hit the cutter", &cutter);
    return true;
  }
  for (const Vessel& v : vessels) {
    if (!hits(v, v.type().length, v.type().beam, v.type().high)) continue;
    lose("Hit a ship", &v);
    return true;
  }
  return false;
}

// Up on its tail, over the flight deck of the moving ship, and down onto it.
void Patrol::settle(double dt) {
  Drone& d = drone;
  const Point pad = deck();
  const double left = apart(d, pad);
  // It can always still stop at 2 m/s².
  const Point closing = ahead(ahead({}, bearing(d, pad), std::min({kSlow, 2 * std::sqrt(left), 0.8 * left})), cutter.heading, cutter.speed);
  const double off = apart(closing, drift_), pull = std::min(1.0, 4 * dt / (off > 0 ? off : 1.0));
  drift_.x += (closing.x - drift_.x) * pull;
  drift_.y += (closing.y - drift_.y) * pull;
  d.x += drift_.x * dt;
  d.y += drift_.y * dt;
  d.speed = std::hypot(drift_.x, drift_.y);
  d.airborne += dt;
  d.bank -= clampTo(d.bank, -0.9 * dt, 0.9 * dt);
  d.pitch = std::min(kPi / 2, d.pitch + kPi / 18 * dt);
  if (d.pitch > 1.4) d.heading = wrapPi(d.heading + clampTo(wrapPi(cutter.heading - d.heading), -0.5 * dt, 0.5 * dt));
  d.z += left < 2 && d.pitch > 1.5 ? -std::min(kClimb, flareSink(d.z - kStands)) * dt : clampTo(kOverhead - d.z, -kClimb * dt, kClimb * dt);
  if (d.z > kStands) return;
  ready();
  say(kStone, "On deck. We are refuelling it, launch when you like.", Tone::Good);
}

Track* Patrol::trackOf(const Vessel& v) {
  const auto at = std::find_if(tracks.begin(), tracks.end(), [&v](const Track& k) { return k.vessel == &v; });
  return at == tracks.end() ? nullptr : &*at;
}

Point Patrol::reckon(const Track& k) const { return ahead(k, k.heading, k.speed * std::min(600.0, t - k.seen)); }

Track& Patrol::fix(Vessel& v, const std::string& source) {
  Track* track = trackOf(v);
  const bool found = !track;
  if (!track) {
    track = &tracks.emplace_back();
    track->id = "T-" + format("%02.0f", static_cast<double>(tracks.size()));
    track->vessel = &v;
  }
  static_cast<Mover&>(*track) = v;
  track->seen = t;
  track->source = source;
  if (found && scout.hull && source == scout.name())
    say(scout.name(), "New contact " + track->id + ", " + position(v) + ", " + (v.name.empty() ? "no AIS" : v.name) + ".", Tone::New);
  else if (found)
    say(kVbat, (v.name.empty() ? source : "AIS") + ": new contact " + track->id + ", " + compass(bearing(drone, v)) + ", "
                   + format("%.1f", apart(drone, v) / kMile) + " NM, " + (v.name.empty() ? "no AIS" : v.name) + ".", Tone::New);
  return *track;
}

void Patrol::sense() {
  const Drone& d = drone;
  if (t >= radar_due_) {
    radar_due_ = t + 2.5;  // one turn of the antenna
    for (Vessel& v : vessels)
      if (apart(v, d) < (v.name.empty() ? v.type().radar : 60000) && random() < 0.85) fix(v, v.name.empty() ? "Radar" : "AIS");
  }
  if (!searching || t < search_due_) return;
  search_due_ = t + 4;
  const auto forward = [&d](const Point& p) { return std::abs(wrapPi(bearing(d, p) - d.heading)) < kPi / 2; };
  for (Vessel& v : vessels)
    if (apart(v, d) < v.type().search && forward(v) && random() < 0.45) fix(v, "Sea search");
  const double reach = typeOf(Kind::Lpv).search;  // the box counts as searched where even the hardest target would show
  for (std::size_t k = 0; k < covered.size(); ++k) {
    const std::size_t row = k / kCells, column = k % kCells;
    const Point cell{(static_cast<double>(column) + 0.5) * kCell - kBox / 2, kBox / 2 - (static_cast<double>(row) + 0.5) * kCell};
    if (!covered[k] && apart(cell, d) < reach && forward(cell)) covered[k] = 1;
  }
}

double Patrol::slant(const Point& p) const { return std::hypot(apart(p, drone), drone.z); }

bool Patrol::visible(const Vessel& v) const {
  return slant(v) < (camera.infrared || v.type().lit ? v.type().infrared : 2600);
}

double Patrol::span(const Vessel& v) const { return v.type().length / (2 * slant(v) * std::tan(camera.width / 2)); }

double Patrol::share() const {
  return static_cast<double>(std::count(covered.begin(), covered.end(), std::uint8_t{1})) / static_cast<double>(covered.size());
}

void Patrol::lock(Track* track) {
  if (phase == Phase::Deck || phase == Phase::Crashed) return;
  camera.lock = track;
  camera.lost = 0;
  if (!track) return;
  selected = track;
  camera.on = true;
  aim(reckon(*track));
}
void Patrol::follow(Track* track) {
  lock(track);
  if (track) camera.width = clampTo(90 / slant(reckon(*track)), kClosest, kWidest);
}
void Patrol::select(Track* track) {
  selected = track;
  if (camera.lock) follow(track);
}
void Patrol::look(double side, double up) {
  camera.lock = nullptr;
  camera.az = wrapPi(camera.az + side);
  camera.el = clampTo(camera.el + up, -1.5, 0.1);
}
void Patrol::zoom(double by) { camera.width = clampTo(camera.width * by, kClosest, kWidest); }
void Patrol::toggleCamera() {
  camera.on = !camera.on;
  if (!camera.on || camera.lock) return;
  camera.az = drone.heading;
  camera.el = -0.12;
}
void Patrol::toggleInfrared() {
  camera.infrared = !camera.infrared;
  camera.on = true;
}

void Patrol::aim(const Point& p) {
  camera.az = bearing(drone, p);
  camera.el = -std::atan2(drone.z, apart(drone, p));
}

void Patrol::film(double dt) {
  if (!camera.on) return;
  if (Track* lock = camera.lock) {
    if (visible(*lock->vessel)) {
      camera.lost = 0;
      fix(*lock->vessel, "Camera");
      aim(*lock->vessel);
      study(*lock, dt);
      return;
    }
    aim(reckon(*lock));
    camera.lost += dt;
    if (camera.lost <= 6) return;
    camera.lock = nullptr;
    say(kVbat, lock->id + ": the camera lost it. " + (camera.infrared ? "Fly closer." : "Try infrared."), Tone::Bad);
    return;
  }
  // By hand: whatever lies near the middle of the picture and is large enough to notice.
  for (Vessel& v : vessels) {
    const double off = std::hypot(wrapPi(bearing(drone, v) - camera.az), -std::atan2(drone.z, apart(drone, v)) - camera.el);
    if (off < camera.width * 0.3 && visible(v) && span(v) > 0.006) study(fix(v, "Camera"), dt);
  }
}

void Patrol::study(Track& track, double dt) {
  if (track.known >= 1 || span(*track.vessel) < 0.06) return;
  track.known = std::min(1.0, track.known + dt / 3);
  if (track.known >= 1) say(kVbat, track.id + ": " + track.vessel->type().look, Tone::New);
}

const Ping* Patrol::ping() {
  if (phase != Phase::Flying) return nullptr;
  Track* track = camera.lock ? camera.lock : camera.on ? nullptr : selected;
  if (!track && !(camera.on && camera.el < -0.012)) {
    say(kVbat, "Nothing to ping. Point the camera at the sea or select a contact.");
    return nullptr;
  }
  const Point at = track ? reckon(*track) : ahead(drone, camera.az, std::min(25000.0, drone.z / std::tan(-camera.el)));
  bool packages = false;
  for (Bale& b : bales)
    if (!b.marked && apart(b, at) < 250) packages = b.marked = true;
  Track* hit = track;
  for (std::size_t i = 0; !hit && i < tracks.size(); ++i)
    if (apart(*tracks[i].vessel, at) < 300) hit = &tracks[i];
  if (hit && visible(*hit->vessel)) fix(*hit->vessel, "Camera");
  pings.push_back({at, static_cast<int>(pings.size()) + 1, t, hit ? hit->id : packages ? "Packages" : ""});
  const Ping& mark = pings.back();
  const std::string number = count(mark.n);
  say(kVbat, "Ping " + number + (mark.label.empty() ? "" : " on " + mark.label) + ": " + position(mark) + ".");
  const auto boat = std::find_if(units.begin(), units.end(), [hit](const Unit& u) { return hit && u.goal == hit && u.state == UnitState::Going; });
  if (boat != units.end()) say(nameOf(*boat), "Copy ping " + number + ", coming to " + compass(bearing(*boat, at)) + ".");
  else if (packages) say(kStone, "Ping " + number + " marked as evidence. We will pick it up.", Tone::Good);
  return &mark;
}

void Patrol::alert(Alert kind, Track* track) {
  if (!began_) return;
  if (!track) return say(kVbat, "Select a contact first.");
  const Vessel& vessel = *track->vessel;
  const std::string& id = track->id;
  ++tally.alerts;
  say(kVbat, "Alert on " + id + ": " + nameIn(kAlerts, kind) + ".");
  const auto wrong = [this](std::string text) {
    ++tally.wrong;
    say(kStone, std::move(text), Tone::Bad);
  };
  const auto going = [track](const Unit& u) { return u.goal == track; };
  if (track->status == Status::Held) return say(kStone, id + " is already in custody.");
  switch (kind) {
    case Alert::Suspect: {
      if (std::any_of(units.begin(), units.end(), [&](const Unit& u) { return going(u) && !u.helo(); }))
        return say(kStone, "Copy, " + id + " at " + position(reckon(*track)) + ". A boat is on it.");
      track->status = Status::Suspect;
      Unit* boat = nullptr;
      for (Unit& u : units)
        if (!u.helo() && u.free() && (!boat || apart(u, *track) < apart(*boat, *track))) boat = &u;
      if (!boat) return say(kStone, "Copy " + id + ". Both boats are out, so we are heading there ourselves.");
      sendTo(*boat, *track, 20);
      return say(kStone, "Copy " + id + ". Launching the " + boat->name + ". Keep eyes on it.", Tone::Good);
    }
    case Alert::Running:
      if (!vessel.alarmed || vessel.disabled) return wrong(id + " looks steady from here. Check again.");
      if (!track->reported) ++tally.reports;
      track->reported = true;
      return say(kStone, "Copy, " + id + " is running. Boats, full speed.", Tone::Good);
    case Alert::Overboard: {
      long near = 0;
      for (Bale& b : bales) {
        if (b.marked || apart(b, vessel) >= 6000) continue;
        b.marked = true;
        ++near;
      }
      if (!near) return wrong("We have nothing in the water near " + id + ".");
      ++tally.reports;
      return say(kStone, "Copy, " + count(near) + (near == 1 ? " package" : " packages") + " in the water. Marked as evidence.", Tone::Good);
    }
    case Alert::Helicopter: {
      Unit& helo = units[2];
      if (track->status != Status::Suspect) return wrong("Report " + id + " as a suspect first.");
      if (!helo.free()) return say(kStone, "The helicopter is already out.");
      sendTo(helo, *track, 45);
      return say(kStone, "Launching the helicopter to " + id + ".", Tone::Good);
    }
    case Alert::Harmless: {
      track->status = Status::Cleared;
      bool recalled = false;
      for (Unit& u : units) {
        if (!going(u)) continue;
        u.state = u.wait > 0 ? UnitState::Aboard : UnitState::Returning;
        u.goal = nullptr;
        u.wait = 0;
        recalled = true;
      }
      if (vessel.type().smuggler) ++tally.wrong;
      return say(kStone, "Copy, " + id + " is harmless." + (recalled ? " Recalling the crew." : ""));
    }
  }
}

// A crew needs `wait` seconds to get off the ship.
void Patrol::sendTo(Unit& u, Track& track, double wait) {
  if (u.state == UnitState::Aboard) u.wait = wait;
  u.state = UnitState::Going;
  u.goal = &track;
  u.asked = false;
}

// Suspects that were reported while both boats were out get the first one that is free.
void Patrol::relieve() {
  const auto waiting = std::find_if(tracks.begin(), tracks.end(), [this](const Track& k) {
    return k.status == Status::Suspect && !k.vessel->escaped
           && std::none_of(units.begin(), units.end(), [&k](const Unit& u) { return !u.helo() && u.goal == &k; });
  });
  const auto boat = std::find_if(units.begin(), units.end(), [](const Unit& u) { return !u.helo() && u.free(); });
  if (waiting == tracks.end() || boat == units.end()) return;
  sendTo(*boat, *waiting, 20);
  say(kStone, std::string("The ") + boat->name + " is free. Sending it to " + waiting->id + ".", Tone::Good);
}

void Patrol::goTo(Unit& u, const Point& to, double speed, double dt) {
  u.speed += clampTo(speed - u.speed, -4 * dt, 2.5 * dt);
  u.heading = wrapPi(u.heading + clampTo(wrapPi(bearing(u, to) - u.heading), -0.5 * dt, 0.5 * dt));
  put(u, ahead(u, u.heading, u.speed * dt));
}

void Patrol::send(Unit& u, double dt) {
  const bool helo = u.helo();
  const char* who = nameOf(u);
  if (u.wait > 0) {
    u.wait -= dt;
    if (u.wait <= 0) say(who, "Away from the ship" + (u.goal ? ", heading for " + u.goal->id : std::string()) + ".");
    return;
  }
  if (helo) u.z += clampTo((u.state == UnitState::Alongside ? 35 : 120) - u.z, -8 * dt, 6 * dt);
  if (!u.goal) {
    goTo(u, cutter, u.top * 0.8, dt);
    if (apart(u, cutter) < 120) u.state = UnitState::Aboard;
    return;
  }
  Track& track = *u.goal;
  Vessel& v = *track.vessel;
  // At night, from the water, a boat sees a dark hull only from close by.
  const bool sees = apart(u, v) < (helo ? 6000 : v.kind == Kind::Lpv ? 1200 : 2500);
  if (sees) fix(v, who);
  if (sees && apart(u, v) < (helo ? 4000 : 2500)) alarm(v, u, false);
  if (u.state == UnitState::Alongside) return board(u, track, dt);
  if (u.state != UnitState::Going) return;
  Mover target = track;
  put(target, reckon(track));
  if (!sees && t - track.seen > 25 && apart(u, target) < 400) {
    if (!u.asked) say(who, "At the last position of " + track.id + ". Nothing here. Ping it again.", Tone::Bad);
    u.asked = true;
  } else if (t - track.seen < 5) {
    u.asked = false;
  }
  // Boats save the engines until someone reports that the target runs.
  const double speed = u.asked ? 8 * kKnot : helo || track.reported ? u.top : std::min(u.top, (sees ? 38 : 34) * kKnot);
  goTo(u, sees && apart(u, v) < 300 ? v : lead(u, target, speed), sees ? std::min(speed, v.speed + std::max(3.0, apart(u, v) / 12)) : speed, dt);
  if (!sees || apart(u, v) >= (helo ? 150 : 30)) return;
  u.state = UnitState::Alongside;
  u.since = 0;
}

// Beside a vessel, at its speed, until its crew is held.
void Patrol::board(Unit& u, Track& track, double dt) {
  Vessel& v = *track.vessel;
  const bool helo = u.helo();
  const char* who = nameOf(u);
  const double side = (helo ? 45 : v.type().beam / 2 + 2.4) * (u.id == UnitId::Boat ? -1 : 1), ease = 1 - std::exp(-1.2 * dt);
  const Point beside = ahead(ahead(v, v.heading + kPi / 2, side), v.heading, -1);
  u.x += (beside.x - u.x) * ease;
  u.y += (beside.y - u.y) * ease;
  u.heading = wrapPi(u.heading + wrapPi(v.heading - u.heading) * ease);
  u.speed = v.speed;
  const double before = u.since;
  u.since += dt;
  const auto passed = [before, &u](double at) { return before < at && u.since >= at; };
  const auto home = [](Unit& o) {
    o.state = UnitState::Returning;
    o.goal = nullptr;
  };
  if (v.held) {
    if (helo) home(u);
    return;
  }
  if (!v.type().smuggler) {
    if (!passed(helo ? 10 : 45)) return;
    ++tally.innocent;
    track.status = Status::Cleared;
    track.known = 1;
    say(who, track.id + " is " + (v.kind == Kind::Cargo ? "a cargo ship on its route" : "only fishing") + ". Wasted trip. Heading back.", Tone::Bad);
    for (Unit& o : units) {
      if (o.goal != &track) continue;
      home(o);
      o.wait = 0;
    }
    return;
  }
  if (helo) {
    if (passed(4)) say(who, "Over " + track.id + ". Hailing it to stop.");
    if (passed(14) && !v.disabled) say(who, "It will not stop. Warning shots across the bow.");
    if (passed(26) && !v.disabled) {
      v.disabled = true;
      say(who, "Engines disabled. " + track.id + " is dead in the water.", Tone::Good);
    }
    return;
  }
  if (passed(3)) say(who, "Alongside " + track.id + ". Boarding team is going across.");
  // A crew that runs has to be shouldered to a stop first. The time needed drops when the helicopter stops it, so compare, do not wait
  // for a crossing.
  if (u.since < (v.disabled || v.speed < 8 ? 20 : 50)) return;
  v.held = t;
  track.status = Status::Held;
  track.known = 1;
  say(who, track.id + (v.kind == Kind::Skiff ? " secured. Four people detained, about " + count(800 + 200 * v.bales) : std::string(" secured. Three people detained, about 2,700"))
               + " kg of cocaine aboard.", Tone::Good);
}

std::string Patrol::advice() const {
  if (phase == Phase::Launch) return "It climbs on its tail, then tips over onto its wing.";
  if (phase == Phase::Landing) return "It stands up on its tail and comes down on the flight deck.";
  if (phase == Phase::Deck) return "On deck with a full tank. Launch again (L).";
  if (phase != Phase::Flying) return "";
  if (drone.want_z < 15) return "You are flying into the sea. Climb (Q).";
  if (drone.autopilot == Auto::Land) return "Flying home to the Stone by itself. Press L again to call it off.";
  for (const Unit& u : units)
    if (u.asked && u.goal) return std::string("The ") + (u.helo() ? "helicopter" : "boat") + " cannot find " + u.goal->id + ". Track it (T), then ping it (P).";
  const Track* hunted = nullptr;
  for (const Track& k : tracks) {
    if (k.status != Status::Suspect) continue;
    if (!hunted) hunted = &k;
    if (k.vessel->alarmed && !k.reported && !k.vessel->disabled && t - k.seen < 30)
      return k.id + " is running. Alert the ship (2) and request the helicopter (4).";
  }
  if (selected && std::any_of(bales.begin(), bales.end(), [this](const Bale& b) { return !b.marked && apart(b, *selected) < 6000; }))
    return "They are throwing packages overboard. Alert the ship (3).";
  if (selected && selected->status == Status::Unknown) {
    const std::string& id = selected->id;
    if (selected->known >= 1) return "What is " + id + "? Report it as a suspect (1) or as harmless (5).";
    if (camera.lock != selected) return "Point the camera at " + id + " with Track (T).";
    if (!visible(*selected->vessel))
      return camera.infrared ? id + " is too far off. Orbit it (O) to get closer." : "Nothing but dark water. Switch to infrared (I).";
    if (span(*selected->vessel) >= 0.06) return "Hold it in view.";
    return camera.width > kClosest * 1.05 ? "Zoom in until you can tell what it is." : "Orbit it (O) to get closer.";
  }
  int smugglers = 0;
  for (const Track& k : tracks) {
    if (k.status == Status::Unknown && k.vessel->name.empty()) return k.id + " sends no AIS. Select it to take a look.";
    if (k.status != Status::Unknown && k.vessel->type().smuggler) ++smugglers;
  }
  if (hunted && t - hunted->seen > 20) return "Nobody sees " + hunted->id + " now. Track it (T) so that the boat can find it.";
  if (smugglers < 2) {
    if (!searching) return "Start the sea search (V).";
    return drone.autopilot == Auto::Search ? "The sea search is running. Speed up time while it looks." : "Press Sea search (V) twice to go back to the pattern.";
  }
  return hunted ? "Keep " + hunted->id + " in view until the boarding team has it." : "Nothing left to do out here. Land on the Stone (L).";
}

std::vector<Score> Patrol::score() const {
  int held = 0, smugglers = 0;
  double last = 0;
  for (const Vessel& v : vessels) {
    if (!v.type().smuggler) continue;
    ++smugglers;
    if (!v.held) continue;
    ++held;
    last = std::max(last, *v.held - began_.value_or(0));
  }
  const int minutes = static_cast<int>(rounded(last / 60)), quiet = smugglers - tally.heard;
  const auto marked = static_cast<int>(std::count_if(bales.begin(), bales.end(), [](const Bale& b) { return b.marked; }));
  const std::string of = " of " + count(smugglers);
  return {{"Smuggling boats stopped: " + count(held) + of, 300 * held},
          {"Time from launch: " + (held == 2 ? count(minutes) + " min" : "not finished"), held == 2 ? std::max(0, 200 - 2 * minutes) : 0},
          {"Never heard your drone: " + count(quiet) + of, 50 * quiet},
          {"Useful reports: " + count(tally.reports), 25 * tally.reports},
          {"Packages marked: " + count(marked) + " of " + count(static_cast<long>(bales.size())), 10 * marked},
          {"Wrong alerts: " + count(tally.wrong), -10 * tally.wrong},
          {"Innocent boats boarded: " + count(tally.innocent), -100 * tally.innocent}};
}

std::string Patrol::state(std::size_t line) const {
  std::ostringstream o;
  o.precision(10);
  o << std::boolalpha;
  const auto indexOf = [this](const Track* track) {
    for (std::size_t i = 0; i < tracks.size(); ++i)
      if (&tracks[i] == track) return static_cast<int>(i);
    return -1;
  };
  const auto place = [&o](const Point& p) { o << "\"x\":" << p.x << ",\"y\":" << p.y; };
  const auto mover = [&](const Mover& m) {
    place(m);
    o << ",\"heading\":" << m.heading << ",\"speed\":" << m.speed;
  };
  // Items between commas, each written by `write`.
  const auto list = [&o](const char* name, const auto& items, const auto& write) {
    o << ",\"" << name << "\":[";
    bool first = true;
    for (const auto& item : items) {
      o << (first ? "" : ",");
      first = false;
      write(item);
    }
    o << "]";
  };
  const auto object = [&](const char* name, const auto& items, const auto& write) {
    list(name, items, [&](const auto& item) {
      o << "{";
      write(item);
      o << "}";
    });
  };
  o << "{\"t\":" << t << ",\"phase\":\"" << nameIn(kPhases, phase) << "\",\"wreck\":{\"since\":" << wreck.since << ",\"why\":" << jsonString(wreck.why)
    << "},\"cutter\":{";
  mover(cutter);
  o << ",\"length\":" << cutter.length << ",\"beam\":" << cutter.beam << "},\"scout\":";
  if (scout.hull) {
    o << "{";
    mover(scout);
    o << ",\"hull\":" << scout.hull << ",\"returning\":" << scout.returning << ",\"destination\":{";
    place(scout.destination);
    o << "}}";
  } else {
    o << "null";
  }
  o << ",\"drone\":{";
  mover(drone);
  o << ",\"z\":" << drone.z << ",\"pitch\":" << drone.pitch << ",\"bank\":" << drone.bank << ",\"auto\":\"" << nameIn(kAutos, drone.autopilot)
    << "\",\"airborne\":" << drone.airborne << ",\"fuel\":" << kEndurance - drone.airborne << "},\"camera\":{\"on\":" << camera.on << ",\"infrared\":" << camera.infrared
    << ",\"az\":" << camera.az << ",\"el\":" << camera.el << ",\"width\":" << camera.width << ",\"zoom\":" << kWidest / camera.width
    << ",\"lock\":" << indexOf(camera.lock);
  // How far off what it looks at lies, and where: 0 and nothing above the horizon.
  const bool down = camera.el < -0.012;
  const Point target = camera.lock ? Point(*camera.lock) : down ? ahead(drone, camera.az, drone.z / std::tan(-camera.el)) : Point{};
  o << ",\"range\":" << (camera.lock ? slant(target) : down ? drone.z / std::sin(-camera.el) : 0)
    << ",\"place\":" << jsonString(camera.lock || down ? position(target) : "") << "}";
  object("vessels", vessels, [&](const Vessel& v) {
    mover(v);
    o << ",\"kind\":\"" << v.type().id << "\",\"name\":" << jsonString(v.name) << ",\"length\":" << v.type().length << ",\"beam\":" << v.type().beam
      << ",\"smuggler\":" << v.type().smuggler << ",\"alarmed\":" << v.alarmed.has_value() << ",\"held\":" << v.held.has_value();
  });
  object("tracks", tracks, [&](const Track& k) {
    const Point now = reckon(k);
    mover(k);
    o << ",\"id\":\"" << k.id << "\",\"vessel\":" << k.vessel - vessels.data() << ",\"seen\":" << k.seen << ",\"source\":" << jsonString(k.source)
      << ",\"status\":\"" << nameIn(kStatuses, k.status) << "\",\"known\":" << k.known << ",\"look\":" << jsonString(k.known >= 1 ? k.vessel->type().look : "")
      << ",\"visible\":" << visible(*k.vessel) << ",\"span\":" << span(*k.vessel) << ",\"now\":{";
    place(now);
    o << "}";
  });
  object("units", units, [&](const Unit& u) {
    mover(u);
    o << ",\"z\":" << u.z << ",\"id\":\"" << nameIn(kUnits, u.id) << "\",\"length\":" << u.length << ",\"state\":\"" << nameIn(kStates, u.state)
      << "\",\"wait\":" << u.wait << ",\"goal\":" << indexOf(u.goal);
  });
  object("pings", pings, [&](const Ping& p) {
    place(p);
    o << ",\"n\":" << p.n << ",\"at\":" << p.at;
  });
  object("bales", bales, place);
  object("radio", std::vector<Line>(radio.begin() + static_cast<std::ptrdiff_t>(std::min(line, radio.size())), radio.end()), [&](const Line& l) {
    o << "\"t\":" << l.t << ",\"from\":\"" << l.from << "\",\"text\":" << jsonString(l.text) << ",\"tone\":\"" << nameIn(kTones, l.tone) << "\"";
  });
  object("score", phase == Phase::Over ? score() : std::vector<Score>{}, [&](const Score& s) { o << "\"label\":" << jsonString(s.label) << ",\"points\":" << s.points; });
  o << ",\"searching\":" << searching << ",\"goal\":{";
  place(goal);
  o << "},\"selected\":" << indexOf(selected) << ",\"alerts\":" << tally.alerts << ",\"share\":" << share() << ",\"advice\":" << jsonString(advice()) << ",\"covered\":\"";
  for (const std::uint8_t c : covered) o << (c ? '1' : '0');
  o << "\"}";
  return o.str();
}

}  // namespace kestrel::patrol
