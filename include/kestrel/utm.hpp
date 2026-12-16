#pragma once

// Air traffic and UTM: replayed ADS-B traffic that drones hear through ADS-B In, ASTM F3411
// Remote ID broadcasts from each drone, and strategic deconfliction of planned flights before
// take-off (U-space / FAA UTM style). Positions are NED metres about a geodetic origin; the
// conflict test is BlueSky's state-based one (closest point of approach with an intrusion
// window), run per pair of planned legs.

#include <array>
#include <cstdint>
#include <functional>
#include <istream>
#include <limits>
#include <ostream>
#include <string>
#include <vector>

#include "kestrel/avoidance.hpp"
#include "kestrel/math.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

// Flat-earth (local tangent plane) conversion about one point: fine over the tens of
// kilometres a UTM scenario covers.
struct GeoOrigin {
  double lat = 0.0, lon = 0.0, alt = 0.0;  // degrees, degrees, m above mean sea level
  Vec3 toNed(double lat_deg, double lon_deg, double alt_msl) const;
  std::array<double, 3> toGeo(const Vec3& ned) const;  // lat, lon, alt MSL
};

// Manned traffic replayed from an OpenSky-style CSV (header names, any column order):
// time, icao24, callsign, lat, lon, geoaltitude (m MSL), velocity (m/s), heading (deg), vertrate (m/s).
class AdsbTraffic {
 public:
  struct Sample {
    double t = 0.0;
    Vec3 p = Vec3::Zero();  // NED
    Vec3 v = Vec3::Zero();  // NED
  };
  struct Aircraft {
    std::string icao24, callsign;
    std::vector<Sample> samples;  // in time order
  };

  static AdsbTraffic read(std::istream& csv, const GeoOrigin& origin);
  static AdsbTraffic load(const std::string& path, const GeoOrigin& origin);

  const std::vector<Aircraft>& aircraft() const { return aircraft_; }
  // Interpolated truth of aircraft k at time t; false outside its recorded span.
  bool state(std::size_t k, double t, Vec3& p, Vec3& v) const;

 private:
  std::vector<Aircraft> aircraft_;
};

// One drone's ADS-B In receiver: 1 Hz state messages from every aircraft in range, each lost
// with probability `drop`, with position noise (NACp-like) and altitude in 25 ft steps.
// Received aircraft become avoidance neighbours that never give way, dead-reckoned from the
// last message and dropped after kExpiry seconds without one.
class AdsbReceiver {
 public:
  struct Params {
    double range = 15000.0;  // m
    double drop = 0.1;       // probability a message is lost
    double sigma = 15.0;     // m, 1-sigma horizontal position noise (NACp 9: 95 % inside 30 m)
  };
  static constexpr double kExpiry = 10.0;          // s
  static constexpr double kAltitudeStep = 7.62;    // m, 25 ft
  static constexpr double kVelocitySigma = 1.0;    // m/s per axis
  static constexpr double kGrowth = 3.0;           // m/s, track sigma growth between messages

  AdsbReceiver(Params p, std::uint64_t seed) : p_(p), rng_(seed) {}
  void receive(double t, const Vec3& own, const AdsbTraffic& traffic);  // call at 1 Hz
  std::vector<Neighbour> neighbours(double t) const;
  int received() const { return received_; }
  int dropped() const { return dropped_; }

 private:
  struct Heard {
    double t = -1.0;
    Vec3 p = Vec3::Zero(), v = Vec3::Zero();
  };
  Params p_;
  Rng rng_;
  std::vector<Heard> heard_;
  int received_ = 0, dropped_ = 0;
};

// One ASTM F3411-22a broadcast, as the Basic ID, Location/Vector, System and Operator ID
// messages carry it, at their encoded resolutions. Built from the drone's own estimate.
struct RemoteIdMessage {
  double t = 0.0;               // s, simulation time
  std::string uas_id;           // serial number (ID type 1, ANSI/CTA-2063-A)
  int ua_type = 2;              // 2 = helicopter or multirotor
  int status = 1;               // 1 ground, 2 airborne, 3 emergency
  double lat = 0.0, lon = 0.0;  // degrees, 1e-7 resolution
  double geodetic_alt = 0.0;    // m MSL, 0.5 m resolution
  double height = 0.0;          // m above take-off, 0.5 m resolution
  int track = 0;                // degrees clockwise from true north, 0-359
  double speed = 0.0;           // m/s ground speed, 0.25 m/s resolution
  double vertical_speed = 0.0;  // m/s up, 0.5 m/s resolution
  int h_accuracy = 0;           // enum: 12 < 1 m, 11 < 3 m, 10 < 10 m, 9 < 30 m, ... (95 %)
  int v_accuracy = 0;           // enum: 6 < 1 m, 5 < 3 m, 4 < 10 m, 3 < 25 m, 2 < 45 m, 1 < 150 m
  int speed_accuracy = 0;       // enum: 4 < 0.3 m/s, 3 < 1, 2 < 3, 1 < 10 m/s
  int timestamp = 0;            // tenths of a second since the start of the hour
  double operator_lat = 0.0, operator_lon = 0.0;
  std::string operator_id;
  double truth_error = 0.0;     // m, horizontal; simulation only, not part of the message
};

int horizontalAccuracy(double r95);  // m -> F3411 enum
int verticalAccuracy(double r95);
int speedAccuracy(double r95);
// pos/vel: the drone's estimate (NED); h_sigma, v_sigma, speed_sigma: its 1-sigma uncertainty.
RemoteIdMessage remoteId(double t, const std::string& uas_id, const std::string& operator_id, const GeoOrigin& origin,
                         const Vec3& home, const Vec3& pos, const Vec3& vel, double h_sigma, double v_sigma,
                         double speed_sigma, bool airborne);
void writeRemoteIdCsv(std::ostream& o, const std::vector<RemoteIdMessage>& messages);

// A planned 4-D route: NED positions with the times they are to be reached, inside a tube
// h_margin wide (each side) and v_margin tall (each way).
struct Intent {
  struct Point {
    double t = 0.0;
    Vec3 p = Vec3::Zero();
  };
  std::vector<Point> path;
  double h_margin = 0.0, v_margin = 0.0;
};

// The earliest time two intents' tubes overlap, both on their legs at that moment; NaN if
// they never do. Per pair of legs, BlueSky's detection: horizontal intrusion while the
// horizontal distance is under the summed margins (a quadratic in time), vertical while
// the height difference is, conflict where both windows and the legs' common time overlap.
double firstConflict(const Intent& a, const Intent& b);
// The same, with b's timing anywhere within +-time_buffer of its plan (5 s steps): flights
// fly early or late by wind and climb rates.
double firstConflict(const Intent& a, const Intent& b, double time_buffer);

struct Deconfliction {
  double delay = 0.0;       // s added to the filed take-off time
  double altitude = 0.0;    // m, approved cruise height above home
  bool approved = true;     // false: no slot within the maximum delay
  bool changed = false;     // delayed or re-altituded
  int conflicts = 0;        // intents (flights or traffic) the filed plan conflicted with
};

struct DeconflictParams {
  double time_buffer = 30.0;    // s
  double layer = 15.0;          // m between candidate cruise heights
  double min_alt = 20.0, max_alt = 120.0;  // m above home (120 m: 400 ft)
  double delay_step = 30.0;     // s
  double max_delay = 900.0;     // s
};

// First come, first served, in filing order (flight 0 first). plan(i, altitude, delay) is flight
// i's intent at a cruise height above home and a delay after its filed take-off time. A flight
// keeps its filed plan if that is clear of every earlier approved flight and of the traffic;
// otherwise it gets the smallest delay, and at that delay the nearest height, that is clear.
using PlanFn = std::function<Intent(std::size_t flight, double altitude, double delay)>;
std::vector<Deconfliction> deconflict(const std::vector<double>& filed_altitudes, const PlanFn& plan,
                                      const std::vector<Intent>& traffic, const DeconflictParams& p);

}  // namespace kestrel
