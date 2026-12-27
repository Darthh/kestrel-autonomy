#pragma once

#include <array>
#include <optional>
#include <string>

#include "kestrel/rotor.hpp"
#include "kestrel/vehicle.hpp"

// Ukraine Sim: an aircraft flown by hand over a map that the page keeps, and the V-BAT's mission: cross the front, find a Buk
// launcher, mark it for HIMARS, see it hit and come home. Metres from the middle of the map (x east, y north, z up), seconds, and
// radians clockwise from north.
namespace kestrel::sortie {

inline constexpr double kTick = 1.0 / 120.0;  // s in a step
inline constexpr double kHalf = 20000.0;      // m from the middle of the map to its edges
inline constexpr double kSkid = 0.2;          // m from the ground to the middle of an aircraft that stands on it

// The practice pad, where the V-BAT also starts. pilot-model.ts has it too, and strike.test.ts compares the two.
inline constexpr double kPadX = -10346.0, kPadY = 12600.0, kPadRadius = 12.0;

// What a flight needs of the ground.
class Ground {
 public:
  Ground() = default;
  Ground(const Ground&) = delete;
  Ground& operator=(const Ground&) = delete;
  virtual ~Ground() = default;
  virtual double height(double x, double y) const = 0;
  virtual std::optional<double> roof(double x, double y) const = 0;  // the flat roof under a point
  virtual bool water(double x, double y) const = 0;
  virtual std::string collision(double x, double y, double z) const = 0;  // what stands there, or ""
};

struct Limits {
  double speed, climb, descent;  // m/s
  double tilt, yaw;              // degrees, and degrees a second
};
enum class Mode { Normal, Sport, Fpv };
enum class Phase { None, Search, Inbound, Home };  // of the V-BAT's mission

// Everything the page reads, and what it sets, as doubles in memory that both share. It finds them by their place in kFields.
struct State {
  double x, y, z;
  double agl;  // m to the ground or the roof below
  double yaw, pitch, roll;
  double vx, vy, vz, v;
  double battery, voltage, power;
  double trip, time;
  double wind_x, wind_y;
  double grounded;    // it stands on the ground with its engine at rest
  double rolling;     // it has touched down and slides or rolls to a stop
  double above_roof;
  double touch;       // m/s at which it last touched down
  double over, burns, since;  // the flight has ended; and after a crash whether it burns, and seconds since (-1: no crash)
  // Set by the page.
  double wind, mode, mission;
  // The V-BAT's mission.
  double phase;
  double area_x, area_y;                       // the middle of the search area
  double launcher_x, launcher_y, launcher_yaw;
  double marked;         // when it was marked
  double left;           // s until the hit, or since then when negative
  double arrived;        // the V-BAT has reached the search area
  double tracking;       // the camera follows the launcher; the page may let go of it
  double until;          // when the last word from the operations centre fades
  double range, turn;    // to where the task leads: m, and radians clockwise from the nose
  // The aircraft, set by the page: its motors and battery, metres from wingtip to wingtip if it lands on wheels or a belly and not
  // straight down, its drag beside the quad's, and the height it loiters at.
  double profile, span, drag, altitude;
  Limits limits[3];
};
inline constexpr const char* kFields =
    "x y z agl yaw pitch roll vx vy vz v battery voltage power trip time windX windY grounded rolling aboveRoof touch over burns since "
    "wind mode mission phase areaX areaY launcherX launcherY launcherYaw marked left arrived tracking until range turn aircraft";

// Stick positions, each -1 to 1.
struct Sticks {
  double forward = 0.0, right = 0.0, lift = 0.0, turn = 0.0;
};

class Flight {
 public:
  explicit Flight(const Ground& ground);

  void reset(double x, double y, double yaw, double height);
  // One tick. Normal and Sport command the velocity over the ground, FPV the tilt and the collective around hover. All use the same
  // rotor lag, attitude, drag and contact.
  void step(const Sticks& sticks);

  // Begin the V-BAT's mission, with a launcher picked by three numbers from 0 to 1, or give it up.
  void seek(double area, double spot, double heading);
  void giveUp() { s.phase = static_cast<double>(Phase::None); }
  // Mark what the camera's cross lies on, or nothing when it is in the sky. `pixels` is how long a launcher there would be in the
  // picture. False if there is no launcher at that place.
  bool mark(const std::optional<Vec2>& at, double pixels);

  const std::string& outcome() const { return outcome_; }  // why the flight is over, or "" while it lasts
  const std::string& note() const { return note_; }        // the last word from the operations centre
  const char* area() const;                                // the name of the search area
  std::string task() const;                                // what the bar over the picture says

  State s{};

 private:
  Phase phase() const { return static_cast<Phase>(static_cast<int>(s.phase)); }
  void fly(Sticks sticks);
  void end(const std::string& why);
  void lose(const std::string& why, bool burns);
  void touchDown(double old_x, double old_y, bool over_roof);
  void say(const std::string& note, double seconds = 6.0);
  void hunt();
  void guide();

  const Ground& ground_;
  Rotorcraft quad_;
  Battery pack_;
  std::string outcome_, note_;
  std::size_t area_ = 0;
};

}  // namespace kestrel::sortie
