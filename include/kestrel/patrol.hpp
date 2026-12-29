#pragma once

#include <array>
#include <cstdint>
#include <deque>
#include <limits>
#include <optional>
#include <string>
#include <vector>

// V-BAT Sim: a night patrol in metres (x east, y north), seconds and compass angles in radians. A cutter, its boats and helicopter,
// five kinds of vessels and a V-BAT that searches for them. Sources of the figures: docs/COMMAND.md.
namespace kestrel::patrol {

inline constexpr double kKnot = 1852.0 / 3600.0;
inline constexpr double kBox = 40000.0, kCell = 1000.0;  // m, the side of the search box and of one of its cells
inline constexpr int kCells = 40;                        // cells along a side
inline constexpr double kDeckAft = 40.0, kDeckHigh = 7.4;  // m, the flight deck behind the cutter's middle and above the sea

// What the V-BAT can do: m/s, m and s.
inline constexpr double kSlow = 45 * kKnot, kCruise = 54 * kKnot, kTop = 81 * kKnot;
inline constexpr double kFloor = 150.0, kCeiling = 3000.0, kClimb = 5.0, kEndurance = 12 * 3600.0, kBank = 0.6;

struct Point {
  double x = 0.0, y = 0.0;
};
struct Mover : Point {
  double heading = 0.0, speed = 0.0;
};
double apart(const Point& a, const Point& b);
double bearing(const Point& from, const Point& to);
Point ahead(const Point& p, double heading, double metres);
// Where to steer to meet something that moves, at a given speed. Falls back to where it is when it cannot be caught.
Point lead(const Point& from, const Mover& to, double speed);
// The patrol starts north of the Galápagos.
std::string position(const Point& p);
std::string compass(double heading);

enum class Kind { Skiff, Lpv, Panga, Longliner, Cargo };
struct Type {
  const char* id;
  double length, beam;
  double high;                     // m above the sea that something can fly into it
  double cruise, run;              // usual and top speed, m/s
  double radar, search, infrared;  // m at which the radar, the sea search and the infrared camera pick it up
  bool lit;                        // it carries lights, so the daylight camera sees it too
  bool smuggler;
  const char* look;
};
const Type& typeOf(Kind kind);

struct Vessel : Mover {
  Kind kind = Kind::Skiff;
  std::string name;  // what it broadcasts on AIS, if it does
  double course = 0.0;
  std::optional<double> alarmed;  // when it noticed that it is being watched
  std::optional<double> held;     // when it was boarded
  int bales = 0;
  bool disabled = false;  // its engines were shot out
  bool escaped = false;
  const Type& type() const { return typeOf(kind); }
};

enum class Status { Unknown, Suspect, Cleared, Held };
// What the crew of the drone knows about a vessel.
struct Track : Mover {
  std::string id;
  Vessel* vessel = nullptr;
  double seen = 0.0;  // when it was last seen, and by what
  std::string source;
  Status status = Status::Unknown;
  double known = 0.0;  // how far the camera has got with telling what it is, 0 to 1
  bool reported = false;  // that it runs
};

enum class UnitId { Interceptor, Boat, Helicopter };
enum class UnitState { Aboard, Going, Alongside, Returning };
struct Unit : Mover {
  UnitId id = UnitId::Interceptor;
  const char* name = "";
  double z = 0.0, top = 0.0, length = 0.0;
  UnitState state = UnitState::Aboard;
  Track* goal = nullptr;
  double wait = 0.0;   // s until it is off the ship
  double since = 0.0;  // s that it has spent alongside
  bool asked = false;  // it has asked for a new position
  bool helo() const { return id == UnitId::Helicopter; }
  bool free() const { return state == UnitState::Aboard || state == UnitState::Returning; }
};

struct Ping : Point {
  int n = 0;
  double at = 0.0;
  std::string label;
};
struct Bale : Point {
  bool marked = false;
};
enum class Tone { None, Good, Bad, New };
struct Line {
  double t;
  const char* from;
  std::string text;
  Tone tone;
};
struct Score {
  std::string label;
  int points;
};

enum class Alert { Suspect, Running, Overboard, Helicopter, Harmless };
enum class Auto { Hand, Point, Orbit, Search, Land };
enum class Phase { Deck, Launch, Flying, Landing, Crashed, Over };

// What the pilot's hands ask for, each from -1 to 1.
struct Hands {
  double turn = 0.0, climb = 0.0, throttle = 0.0;
};
struct Cutter : Mover {
  double length = 127.4, beam = 16.5, high = 18.0;
};
// Only a detached escort needs its own motion. The others hold station on Stone.
struct Scout : Cutter {
  int hull = 0;
  bool returning = false;
  double radar_due = 0;
  std::size_t leg = 0;
  Point destination;
  const char* name() const { return hull == 750 ? "Bertholf" : "Waesche"; }
};
struct Drone : Mover {
  double z = 0.0, pitch = 0.0, bank = 0.0;
  double want_z = 600.0, want_speed = kCruise;
  Auto autopilot = Auto::Hand;
  double airborne = 0.0, went = 0.0;
};
// The gimbal: compass direction and elevation of the view, its width in radians, and which picture it shows.
struct Camera {
  bool on = false, infrared = false;
  double az = 0.0, el = -0.12, width = 0.7;
  Track* lock = nullptr;
  double lost = 0.0;  // s since it last saw what it follows
};
struct Tally {
  int alerts = 0, wrong = 0, innocent = 0, heard = 0, reports = 0;
};

class Patrol {
 public:
  explicit Patrol(std::uint32_t seed = 1);
  Patrol(const Patrol&) = delete;  // tracks point to vessels
  Patrol& operator=(const Patrol&) = delete;

  void step(double dt, const Hands& hands = {});

  void launch();
  void land();  // back to the cutter, or, asked again, back to the pilot's hands
  void goOn();  // the night goes on after the debrief
  void steer(Auto autopilot, const Point* goal = nullptr);
  void search(bool on);
  void dispatch(int hull);  // 750 or 751 to sweep, 0 to recall
  void select(Track* track);
  void lock(Track* track);
  void follow(Track* track);            // lock on, with about 90 m of sea across the picture
  void look(double side, double up);    // turn the gimbal by hand, which lets go of what it follows
  void zoom(double by);
  void toggleCamera();
  void toggleInfrared();
  // Put a mark on the sea for everyone: on the locked contact, or where the camera looks.
  const Ping* ping();
  // Tell the cutter something about a contact.
  void alert(Alert kind, Track* track);

  // The flight deck, and how high the middle of the drone is when it stands there.
  Point deck() const { return ahead(cutter, cutter.heading, -kDeckAft); }
  static constexpr double kStands = kDeckHigh + 1.38;
  Track* trackOf(const Vessel& v);
  Track& fix(Vessel& v, const std::string& source);
  Point reckon(const Track& k) const;  // where a contact should be by now
  double slant(const Point& p) const;  // the drone's metres to a point on the sea
  bool visible(const Vessel& v) const;  // whether the camera could make it out at all, in the picture it now shows
  double span(const Vessel& v) const;   // the share of the picture's width that it fills
  double share() const;                 // of the box that the sea search has covered
  std::string advice() const;           // one line of help for what comes next
  std::vector<Score> score() const;     // the debrief, one row each
  // Everything the page draws, as JSON, with the radio's lines from number `line` on.
  std::string state(std::size_t line) const;

  double t = 0.0;
  Phase phase = Phase::Deck;
  Cutter cutter;
  Scout scout;
  Drone drone;
  Camera camera;
  std::vector<Vessel> vessels;
  std::deque<Track> tracks;  // a deque, so that a new one does not move the others
  std::array<Unit, 3> units;
  std::vector<Ping> pings;
  std::vector<Bale> bales;
  std::vector<Line> radio;
  bool searching = false;
  std::vector<std::uint8_t> covered = std::vector<std::uint8_t>(static_cast<std::size_t>(kCells) * kCells, 0);
  Point goal;
  Track* selected = nullptr;
  Tally tally;
  // The V-BAT that was lost last: when, why, and the ship it lies on. It lies where the drone is.
  struct Wreck {
    double since = 0.0;
    std::string why;
    const Mover* on = nullptr;
  } wreck;

 private:
  double random();
  void place(Kind kind, double near, double far, double course, const char* name = "");
  void say(const char* from, std::string text, Tone tone = Tone::None);
  void board();
  void ready();
  void lose(const std::string& why, const Mover* on = nullptr);
  void sail(Vessel& v, double dt);
  void alarm(Vessel& v, const Point& from, bool by_drone);
  void steam(double dt);
  void sweep(double dt);
  Point station() const;
  void fly(double dt, const Hands& hands);
  void takeOff(double dt);
  void settle(double dt);
  bool strike();
  void sense();
  void film(double dt);
  void study(Track& track, double dt);
  void aim(const Point& p);
  void relieve();
  void send(Unit& u, double dt);
  void sendTo(Unit& u, Track& track, double wait);
  void goTo(Unit& u, const Point& to, double speed, double dt);
  void board(Unit& u, Track& track, double dt);

  std::uint32_t seed_;
  std::vector<Point> legs_;
  std::size_t leg_ = 0;
  double radar_due_ = 0.0, search_due_ = 0.0;
  double over_due_ = 0.0;  // 0 until the last smuggler is dealt with
  std::optional<double> began_;  // when the first V-BAT took off
  Phase before_ = Phase::Deck;   // what went on before the debrief
  Point drift_;                  // m/s east and north while it lands
};

}  // namespace kestrel::patrol
