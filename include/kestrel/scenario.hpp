#pragma once

#include <array>
#include <cmath>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/buildings.hpp"
#include "kestrel/config.hpp"
#include "kestrel/daa.hpp"
#include "kestrel/formation.hpp"
#include "kestrel/landing_spot.hpp"
#include "kestrel/link_budget.hpp"
#include "kestrel/math.hpp"
#include "kestrel/planner.hpp"
#include "kestrel/platform.hpp"
#include "kestrel/sensor_faults.hpp"
#include "kestrel/sensors.hpp"
#include "kestrel/scene.hpp"
#include "kestrel/vehicle.hpp"

namespace kestrel {

struct AtlasSite;

struct Window {
  double start = 0.0;
  double end = 0.0;
  bool contains(double t) const { return t >= start && t < end; }
};

bool inAny(const std::vector<Window>& windows, double t);
// Start of the window containing t, or a negative number if none does.
double windowStart(const std::vector<Window>& windows, double t);

// Everything a run needs besides the random seed. Distances in metres, NED,
// relative to the home pad at the origin.
struct Scenario {
  std::string name = "unnamed";
  double duration = 600.0;      // s, hard stop
  double altitude = 40.0;       // m above home
  static constexpr double kWingBand = 20.0;
  static constexpr int kMaxAgents = 100, kMaxWings = 8;  // each wing needs a survey height of its own
  double wing_band = 0.0;       // m, assigned internally to each wing in a survey fleet
  double cruise_speed = 10.0;   // m/s
  std::array<double, 4> survey{100.0, -150.0, 400.0, 150.0};  // north0 east0 north1 east1
  std::vector<double> survey_priority;  // optional rectangle within the survey
  int survey_passes = 1;  // repeated sweeps, each unlocked by completing the last
  double survey_until = 0.0;  // absolute time to start recovery, zero disables
  double survey_spacing = 60.0;  // m between lawnmower rows
  double lane_length = 0.0;      // m: a team shares each row in pieces of at most this; 0 = whole rows
  double fence_radius = 800.0;   // m, circle around home

  double battery_start = 100.0;           // %
  double battery_drain_hover = 0.10;      // %/s
  double battery_drain_speed2 = 0.0005;   // %/s per (m/s)^2
  double battery_drain_wing = -1.0;       // %/s in wing flight; below 0, the built-in quad-plane estimate
  double battery_reserve = 12.0;          // % left after a return home
  double battery_critical = 6.0;          // % -> land where you are
  double ambient_temp = 20.0;             // deg C of the air and the battery pack at take-off

  double link_timeout = 3.0;    // s without a C2 heartbeat
  double nav_sigma_max = 25.0;  // m, horizontal 1-sigma before navigation counts as degraded

  // Navigation
  SensorSpec sensors;                     // filter assumptions; every field overridable by name
  bool sensor_mismatch = false;           // split simulated sensor truth (truth_*) from filter assumptions
  SensorSpec truth_sensors;               // used by truth generators when sensor_mismatch is enabled
  double truth_gnss_range_sigma = -1.0;   // m (< 0: use gnss_range_sigma)
  double truth_gnss_rate_sigma = -1.0;    // m/s (< 0: use gnss_rate_sigma)
  double truth_gnss_multipath = -1.0;     // m (< 0: use gnss_multipath)
  // Clock, jitter, processing delay, packet drop/duplicate, calibration step and correlated outage model.
  bool timing_model = false;
  double device_clock_bias = 0.0;         // s, sensor clock offset from true time
  double device_clock_drift = 0.0;        // s/s, sensor clock drift rate
  double sample_jitter = 0.0;             // s, 1-sigma capture interval jitter
  double cpu_delay = 0.0;                 // s, mean extra exponential processing delay on VO
  double vo_drop_prob = 0.0;              // probability a VO frame is dropped
  double vo_dup_prob = 0.0;               // probability a VO frame is duplicated with the same timestamp
  double calib_change_t = -1.0;           // s, hidden VO calibration shift time (< 0: off)
  double calib_vo_scale = 1.0;            // multiplier applied to VO velocity after calib_change_t
  double calib_vo_bias = 0.0;             // m/s, body-x offset added to VO velocity after calib_change_t
  std::vector<Window> correlated_outages; // windows where GPS and VO drop together
  WindSpec wind{4.0, 270.0, 0.8, 20.0};  // keys wind_speed, wind_from, wind_gust, wind_model (gm | dryden)
  std::string filter = "eskf";            // eskf | ieskf | ukf | iekf
  double imu_noise_scale = 1.0;           // the filters' four IMU noise terms, times this (kestrel_replay --imu-noise-scale)
  bool drag_aiding = true;                // fuse rotor-drag specific force (wind + velocity)
  bool spoof_monitor = true;              // run the GPS-free reference filter and CUSUM test
  bool mag_nav = false;
  std::vector<double> mag_grid, mag_truth_grid;  // nT, rows south to north, columns west to east
  double mag_step = 0.0, mag_height = 0.0;      // metres
  double mag_noise_nt = 2.0, mag_bias_nt = 0.0;
  bool terrain_nav = false;               // particle-filter terrain matching when GPS is out
  double terrain_amplitude = 0.0;         // m; 0 = flat ground
  // Optional base-relative elevation grid, south to north, west to east.
  // Hold `altitude` and every waypoint's height above the ground below instead of above the launch point.
  bool terrain_follow = false;
  std::vector<double> elevation_grid;
  double elevation_step = 0.0;
  double thrust_to_weight = 2.0;  // most rotor thrust, as a multiple of the unloaded weight
  double motor_tau = 0.04;        // s, motor spin-up time constant
  double payload_fraction = 0.0;  // fraction of empty mass, zero keeps the original model
  // Vehicle physics. Multirotors fly the rotor model; rotor_model = 0 is the simple one: a point mass with two lags.
  RotorSpec rotor_spec;
  WingSpec wing_spec;
  std::string profile_id = "generic", profile_source = "illustrative";
  std::string profile_status = "illustrative";
  std::vector<Box> boxes;
  // Real buildings round the flight. Drones crash into them, radio and cameras do not see through
  // them, lasers range to their roofs, and routes go between, round or over them.
  std::shared_ptr<const Buildings> buildings;
  bool buildings_surveyed = true;   // whether the drone knows them; otherwise its lidar has to find them (onboard_map)
  double building_clearance = 8.0;  // m kept from walls, roofs and the ground, on top of 3-sigma
  // In an emergency, fly to the best ground that the failure leaves time to reach and land there,
  // instead of straight down. The drone carries the height map, the buildings and ground_cover.
  bool safe_landing = false;
  std::vector<CoverBox> ground_cover;  // "water|road|people north0 east0 north1 east1, ..."
  // The ground station's antennas; the link uses whichever hears best. Empty: one 2 m above home.
  std::vector<Vec3> antennas;
  std::vector<Vec3> uwb_anchors;  // surveyed NED coordinates
  double uwb_sigma = 0.15, uwb_survey_sigma = 0.0, uwb_drop_prob = 0.0, uwb_nlos_bias = 2.0;
  int uwb_failed = 0;  // one-based, zero disables
  double uwb_fail_at = 0.0;
  std::array<double, 6> moving_roof{};  // initial north/east, north/east velocity, length, width
  bool reject_moving = false;
  bool gnss_specular = false;
  bool scene_vision = false;
  double light = 1.0;
  bool rotor_model = true;        // multirotors: six-degree-of-freedom rotors, mixer and inner loops (rotor.hpp)
  int rotors = 4;                 // 4 (quad X) or 6 (hex X), with rotor_model
  std::vector<std::pair<int, double>> motor_failures;  // "rotor@t, ...": that rotor loses thrust at t
  double motor_fail_efficiency = 0.0;  // share of thrust a failed rotor keeps
  // No ESC telemetry: a failed rotor goes unreported until the IMU-residual detector (fdi.hpp) isolates it.
  bool motor_fdi = false;
  // A load slung on a cable under a rotor-model multirotor (SlungLoad in vehicle.hpp), dropped
  // by the deliver skill; the controller damps its swing from a cable-angle sensor.
  double slung_mass = 0.0;        // kg; 0 = none
  double cable_length = 3.0;      // m
  double swing_damping = 0.5;     // damping ratio the controller adds to the swing; 0 = off
  // On with a multirotor's rotor_model, and off without it. rotor_spec.aero (rotor_aero) goes with them.
  bool ground_effect = false;     // extra rotor thrust near the surface
  bool rotor_wakes = false;       // in a fleet, rotor downwash pushes on vehicles below
  bool wing_aero = false;         // wing flight from lift and drag coefficients, with stall
  // Trajectory for the survey: straight legs between waypoints, or one minimum-snap
  // polynomial through them that the controller tracks with feed-forward.
  std::string trajectory = "waypoints";  // waypoints | minsnap | flythrough (the default of a file with one multirotor on a survey)
  // Absolute visual navigation: a nadir camera matched against a reference map when GPS is out.
  bool map_nav = false;
  std::vector<Zone> map_featureless;      // ground with no texture to match (water, snow)
  double map_change = 0.15;               // scene change since the map was made, 0 to 1
  // Opt-in sensors, all off by default.
  bool airspeed = false;                  // pitot true airspeed, fused in wing flight (makes wind observable there)
  std::vector<Window> airspeed_faults;    // iced pitot: reads airspeed_fault_scale x the truth
  double airspeed_fault_scale = 0.3;
  bool optical_flow = false;              // downward optical flow + rangefinder, fused as velocity over ground
  bool radar_velocity = false;            // velocity from a radar's Doppler shifts, in light or dark (rio.hpp)
  bool lidar = false;                     // swept fan of lidar beams: terrain-nav heights and look-ahead ground clearance
  int lidar_beams = 8;
  // A lidar that spins about the vertical and maps what the survey lacks, for routes and the safety
  // monitor to keep clear of (obstacle_map.hpp). It reaches lidar_range.
  bool onboard_map = false;
  bool lidar_odometry = false;     // velocity from laying each turn of that lidar over the last ones (lidar_odometry.hpp)
  bool lidar_motion_comp = false;  // interpolate pose at each firing time during mapping sweeps
  int lidar_rings = 13;            // its beams, one above the other, from 30 degrees below the level to 30 above
  int lidar_columns = 0;           // how often it fires in a turn; 0: 180 for lidar_odometry, 60 for the map alone
  // Precision landing: "irlock" (a beacon's bearing) or "apriltag" (a tag's bearing and distance)
  // seen by a downward camera on the landing spot, a pad or the deck. Empty: off.
  std::string landing_target;
  // "atlas:<site>": the camera and reference map are that ground-station atlas site's real
  // aerial photo, and the ground follows its elevation grid. Empty: the procedural texture.
  bool map_camera_alt = false;
  std::string map_source;
  // The camera's velocities and its matches with the map come from frames made of a sharper aerial photo of the
  // same place from another capture (camera_flight.hpp), and no longer from the models of either. Needs map_source.
  bool camera_flight = false;
  double camera_mount_error = 0.1;  // degrees, 1-sigma per axis: how well the camera's direction in the airframe is calibrated
  std::shared_ptr<const AtlasSite> site;  // or one that is already in memory; no key sets it
  // The altimeter is an FMCW radar (fmcw.hpp) instead of a laser. While a repeater is at work its false
  // echo moves away from the ground's at altimeter_spoof_rate. altimeter_check leaves out echoes that
  // are not the ground's; without it the strongest one counts.
  bool radar_altimeter = false;
  std::vector<Window> altimeter_spoofs;
  double altimeter_spoof_rate = 3.0;  // m/s
  bool altimeter_check = true;

  // Sensor outages and attacks
  std::vector<Window> gps_outages;
  double gps_blend_s = 0.0;  // decay time for a returning GPS correction in the controller only
  std::vector<Window> vo_outages;
  std::vector<Window> link_losses;
  std::vector<Window> gps_glitches;  // GPS reports a position offset north by gps_glitch_offset
  double gps_glitch_offset = 80.0;
  std::vector<Window> gps_spoofs;    // GPS position walks east at gps_spoof_rate
  double gps_spoof_rate = 0.5;       // m/s

  // GNSS at the pseudorange level (gnss_pseudorange = 1): the receiver solves position from
  // gnss_satellites ranges with RAIM, instead of reporting a position with Gaussian noise.
  bool gnss_pseudorange = false;
  int gnss_satellites = 8;
  double gnss_range_sigma = 1.0;     // m per pseudorange
  bool raim = true;                  // receiver autonomous integrity monitoring (fault detection and exclusion)
  int sat_fault_prn = 0;             // the faulty satellite, 0 = none
  std::vector<Window> sat_faults;    // when its range is wrong
  double sat_fault_bias = 0.0;       // m, a step at the start of each window
  double sat_fault_rate = 0.0;       // m/s, a ramp from the start of each window
  // Tightly coupled (gnss_tight = 1): the navigation filter fuses each pseudorange and
  // pseudorange rate itself, with receiver clock bias and drift states, and RAIM tests its
  // innovations, so it keeps navigating with fewer than four satellites.
  bool gnss_tight = false;
  double gnss_rate_sigma = 0.05;     // m/s per pseudorange rate (tight mode)
  bool gnss_orbits = false;          // satellites move along circular orbits instead of standing still
  double gnss_multipath = 0.0;       // m, 1-sigma multipath at zenith, growing as 1/sin(elevation)
  double gnss_multipath_tau = 30.0;  // s, its correlation time
  std::vector<Window> gnss_canyons;  // windows when only the gnss_canyon_keep highest satellites are in view
  int gnss_canyon_keep = 3;
  // Physical scene visibility (gnss_scene_visibility = 1): rays against terrain, buildings and boxes,
  // independent per-satellite RNG streams, optional reacquisition delay and NLOS reflection delay.
  bool gnss_scene_visibility = false;
  std::uint64_t gnss_sky_seed = 5;   // constellation seed (5 matches the baseline sky)
  double gnss_reacquire = 0.0;       // s of continuous direct LOS before a re-emerging satellite is used
  double gnss_reflection_prob = 0.0; // probability a blocked satellite arrives as a positive-biased NLOS range
  double gnss_reflection_bias = 0.0; // m, mean excess path length of an NLOS reflection

  bool gps_velocity = false;  // the receiver also gives its velocity (gps_vel_sigma), and the filters fuse it
  bool backup_yaw = false;    // a second heading from the IMU and GPS velocity alone (yaw_estimator.hpp), for when the compass fails

  // Redundant navigation: that many sets of IMU, barometer and magnetometer, each feeding a filter
  // of its own. The drone flies on one and changes over when it fails. GPS, cameras and radio are shared.
  int nav_channels = 1;     // 1 to 3
  int faulty_channels = 1;  // how many of the sets the gyro and barometer faults below hit

  // Sensor faults
  std::vector<Window> gyro_stuck;  // one gyro axis freezes at its last reading
  int gyro_stuck_axis = 2;         // the axis of either gyro fault
  std::vector<Window> gyro_offsets;  // that axis reads gyro_offset too high: live, so never "stuck"
  double gyro_offset = 0.05;       // rad/s
  std::vector<Window> baro_frozen;  // barometer repeats its last reading
  std::vector<Window> baro_biases;  // barometer reads baro_bias too high
  double baro_bias = 15.0;
  std::vector<Window> mag_disturbances;  // magnetometer yaw offset by mag_disturbance
  double mag_disturbance = 0.35;
  std::vector<Window> mag_outages;  // no magnetometer; from take-off, the drone does not know its heading

  // Any sensor failing in any way, beside the special cases above: see sensor_faults.hpp. The IMU, barometer
  // and compass faults hit the first `faulty_channels` sets.
  std::vector<SensorFault> sensor_faults;

  // Autonomy
  std::vector<Zone> no_fly_zones;  // "north east radius[@t], ..."; @t = appears at t seconds
  bool path_planning = true;       // route legs around no-fly zones
  bool safety_monitor = true;      // runtime assurance layer between controller and vehicle
  std::string airframe = "multirotor";  // multirotor | vtol | tailsitter
  double wing_speed = 18.0;        // m/s, VTOL cruise in wing flight
  double wing_bank = 35.0;         // degrees, steepest coordinated bank in wing flight
  double wing_accel = 2.0;         // m/s^2, fastest speed change along track in wing flight
  double wingLateral() const { return kGravity * std::tan(wing_bank * kPi / 180.0); }  // m/s^2 of turn
  std::array<double, 2> home{0.0, 0.0};  // launch pad (north, east)
  // Ship operations: launch from and recover to the deck of a ship that starts at `home` and
  // steams at ship_speed along ship_heading, its deck moving with the sea state (0 to 6).
  bool ship = false;
  double ship_speed = 5.0;         // m/s
  double ship_heading = 90.0;      // degrees clockwise from north
  double ship_turn_rate = 0.0;     // deg/s manoeuvre turn rate (0 = straight line)
  double sea_state = 3.0;
  bool deck_window = true;         // descend only into a predicted quiet spell; wave off if it ends
  bool deck_beacon = true;         // ship-relative position fixes within kBeaconRange of the deck
  double deck_broadcast_drop = 0.0; // probability a deck-state broadcast is dropped
  double deck_glare_prob = 0.0;    // probability glare/occlusion hides a deck beacon fix

  // Electronic warfare: circles "north east radius[@t0[-t1]], ...". Inside a GPS jammer the
  // receiver loses lock; inside a spoofer its fix walks east at gps_spoof_rate from the moment
  // the vehicle entered; a radio jammer blocks swarm messages to or from a vehicle inside it.
  std::vector<Zone> gps_jammers;
  // GPS jammers by signal strength (jamming.hpp): the circle is where a receiver in the open loses its fix. Outside it the
  // fix gets rough, and behind a hill the drone may come much closer. Needs gnss_pseudorange.
  bool gnss_jamming = false;
  bool gps_jammers_known = true;  // 0: nobody tells the drones where they are; they have to work it out (JammerFinder)
  std::vector<Zone> gps_spoofers;
  std::vector<Zone> comm_jammers;
  // Simulated air defense: a vehicle flying inside one draws a missile that downs it
  // kMissileFlight seconds later, wherever it has flown by then.
  std::vector<Zone> air_defenses;
  bool ew_routing = true;          // transit legs avoid known GPS jammers when the detour is worth it
  double jam_cost = 3.0;           // extra cost per metre inside a known jammer, in metres
  int nav_aware_routing = 0;  // 1 penalizes featureless ground, 2 compares the detour with the shorter route
  struct WindChange {
    double t, speed, from_deg;
  };
  std::vector<WindChange> wind_changes;  // "speed from_deg@t, ...": the mean wind changes at t

  // Search and rescue: people to find with the downward camera
  int sar_targets = 0;
  double camera_fov = 80.0;       // degrees, full cone
  double detect_prob = 0.85;      // per frame
  // Track missions: "nadir" looks straight down; "gimbal" points the camera at the drone's tasked
  // track, seeing at detect_prob out to half camera_range and fading to nothing at camera_range.
  std::string camera = "nadir";
  double camera_range = 1000.0;   // m
  // Threat awareness (swarm): "known" gives every drone the position and reach of each red air
  // defence (an intelligence feed); it keeps out of each by threat_margin, as moving no-fly zones,
  // and a track mission looks from outside them. "emitters": they start knowing nothing, hear the
  // radars of sam_radar out to esm_range, and share bearings good to esm_sigma by radio; each keeps
  // out of where it has worked out they are. "none": the drones know nothing of them.
  std::string threats = "none";
  double esm_sigma = 3.0;     // deg, 1-sigma of a bearing
  double esm_range = 3000.0;  // m
  double threat_margin = 100.0;   // m beyond an air defence's reach
  double false_alarm_rate = 0.05; // false detections per frame

  // Multi-vehicle search (kestrel_swarm)
  int agents = 1;
  std::vector<std::string> airframes;  // optional per-pad overrides in a simulated survey
  std::vector<std::pair<int, double>> agent_returns;  // agent@t requests a normal return through the mission tree
  std::vector<std::pair<int, double>> agent_failures;  // "agent@t, ...": agent drops out at t
  double battery_swap = 0.0;       // s on the pad to change the pack of a drone that came home for it, which then flies on; 0: it stays
  double comm_drop = 0.0;          // probability a broadcast is lost
  double comm_range = 1000.0;      // m
  bool radio_terrain = false;      // hills block the C2 link (from an antenna 2 m over home) and the swarm radio
  bool link_budget = false;        // radio by SNR: path loss, diffraction over hills, jammer burn-through, fading
  LinkSpec link;                   // link_tx_dbm, link_freq_mhz, link_exponent, link_fade_db, video_mbps
  double comm_latency = 0.0;       // s, delay of every message (with +-25 % jitter)
  double comm_bandwidth = 0.0;     // messages per second each vehicle may send; 0 = unlimited
  bool comm_relay = false;         // vehicles pass on each other's lane claims
  bool relay_hold = false;         // a multirotor flies between a silent teammate and the rest to relay
  bool coop_localization = true;   // fuse inter-vehicle ranges with better-localised neighbours
  double coop_range = 300.0;       // m, ranging radio reach
  double coop_sigma = 0.5;         // m, range noise
  bool avoid_predict = false;      // avoidance allows for its own velocity lag, and beacons carry each drone's heading to its target
  bool collision_avoidance = true; // reciprocal velocity obstacles between vehicles
  double avoid_radius = 12.0;      // m, separation to keep, on top of both vehicles' 3-sigma
  // A non-cooperative aircraft (no beacon, does not avoid), straight and level: north east
  // altitude v_north v_east, from a start time on. Drones see it only through a sensor track.
  std::vector<double> intruder;
  // Tanks, armoured vehicles, air-defence launchers and aircraft (platform.hpp), comma separated:
  // "kind side speed north east ..." on the ground, "kind side speed north east altitude ..." in
  // the air: a route of one or more points (m; altitude above home) driven or flown at speed
  // (m/s) and held at its end. Non-blue ground platforms are a track mission's vehicles, in place
  // of ground_targets; every aircraft is non-cooperative traffic each drone tracks and avoids,
  // besides the intruder below; red sam platforms fire on drones in range and line of sight.
  std::vector<Platform> platforms;
  // Red air defences see through a search radar (emitters.hpp) instead of perfectly: the range at
  // which one look sees a drone half the time, m, and s per turn. Empty: perfectly.
  std::vector<double> sam_radar;
  std::vector<double> sam_blink;  // s on the air, then s off it, over and over; empty: always on
  double sam_cue = 0.0;           // m: silent until a red ground platform sees a drone this close; 0: always on
  // Detect and avoid against the intruder (opt-in). daa_sensor "ideal": all-round, 1 km, 3 m noise;
  // "radar": a forward sector (daa_fov half-angles, deg), range-dependent error, and one-look
  // detection chance 0.5 at daa_range. well_clear: horizontal and vertical well-clear
  // distances, m, and optionally a modified-tau threshold, s; kept from the intruder and
  // scored as time out of well clear. Empty: avoid_radius only.
  std::string daa_sensor = "ideal";
  std::array<double, 2> daa_fov{110.0, 15.0};
  double daa_range = 2000.0;
  std::vector<double> well_clear;
  // How each drone tracks aircraft: "line", one straight-line filter, or "imm", which follows turns
  // too (imm.hpp) and has avoidance keep clear of the arc as well as the line (opt-in).
  std::string air_tracker = "line";
  // Graded alerts against every aircraft a drone tracks (opt-in, daa.hpp): do365, or a preventive,
  // a corrective and a warning volume, comma separated, each "horizontal vertical tau alert-time"
  // (m, m, s, s before losing it). They are logged and scored; what is flown stays as it was.
  Alerter daa_alerts;
  // Air traffic and UTM (kestrel_utm): several operators' single-drone flights, each
  // "home_n home_e survey_n0 survey_e0 survey_n1 survey_e1 altitude takeoff_s", strategically
  // deconflicted before take-off against each other and against replayed ADS-B traffic, which
  // the drones also hear through ADS-B In. Every drone broadcasts Remote ID.
  struct UtmFlight {
    std::array<double, 2> home{0.0, 0.0};
    std::array<double, 4> survey{0.0, 0.0, 0.0, 0.0};
    double altitude = 40.0;  // m above home, as filed
    double takeoff = 0.0;    // s, filed take-off time
  };
  std::vector<UtmFlight> utm_flights;
  std::string adsb_traffic;          // OpenSky-style CSV, relative to the scenario file
  double adsb_drop = 0.1;            // probability an ADS-B message is lost
  double adsb_sigma = 15.0;          // m, 1-sigma horizontal position noise of ADS-B reports
  std::array<double, 3> utm_origin{32.7767, -117.2283, 0.0};  // lat, lon, m MSL of north 0, east 0
  bool utm_deconflict = true;        // strategic deconfliction before take-off
  double utm_time_buffer = 30.0;     // s, timing uncertainty of a planned flight
  std::array<double, 2> utm_traffic_margin{300.0, 45.0};  // m, horizontal and vertical, around manned traffic
  // Tracking moving ground vehicles (mission_type = track): each vehicle is cued with a
  // rough position; drones are tasked to keep every track fresh.
  // formation: the team flies `formation.route` in a shape (formation.hpp).
  std::string mission_type = "survey";  // survey | track | formation
  FormationSpec formation;         // keys formation, formation_spacing, formation_speed, formation_route
  int ground_targets = 0;
  double target_speed = 4.0;       // m/s
  std::string tasking = "eig";     // eig (expected information gain) | nearest
  std::string association = "gnn";  // how the tracker pairs detections with tracks: gnn | jpda (tracking.hpp)
  double road_spacing = 0.0;        // m: the vehicles drive on a grid of roads this far apart; 0 = anywhere
  bool road_prediction = true;      // with roads, the tracker keeps each track on its road
  // Who decides when to give up on the survey and go home for battery or navigation reasons:
  // the behavior tree's hand-tuned rules, a learned linear policy over contingency features
  // (contingency_weights, one per feature), or an outside caller (the Python environment).
  // Geofence, lost link, safety-monitor and critical-battery rules always stay in force.
  // A plug-in skill (autonomy_api.hpp) flies the mission instead of the lawnmower survey.
  std::string skill;                    // empty: the survey; else orbit | expanding_square | rogue | a registered plug-in
  std::vector<double> skill_args;
  double target_walk = 0.0;  // m/s: people on land wander at this pace instead of waiting where they are
  std::array<double, 2> target_drift{0.0, 0.0};  // m/s north, east: people in the water drift with the current
  // A flight plan as waypoints (north, east as for home; height above the home pad; m) in place of the lawnmower
  // survey, such as a ground station uploads (kestrel_mavlink --autopilot), and what to do after
  // the last waypoint: rtl (fly home and land, as after a survey), land (where it is) or hold
  // (hover there until a ground station command or a contingency ends the flight).
  std::vector<Vec3> waypoints;
  std::string mission_end = "rtl";  // rtl | land | hold
  std::string contingency = "rules";  // rules | learned | shielded (learned, battery rule as a floor) | external
  std::vector<double> contingency_weights;

  // Throws std::runtime_error on unknown keys or invalid values. Keys starting with
  // `expect_` are test expectations (scoring.hpp) and are ignored here.
  static Scenario fromConfig(const Config& config);
};


// A survey row. It can be flown in either direction.
struct Lane {
  Vec3 a = Vec3::Zero();
  Vec3 b = Vec3::Zero();
  double weight = 1.0;
  int pass = 0;
  int preferred = -1;  // rotate the preferred aircraft on repeated sweeps
};

// Lawnmower rows of the scenario's survey rectangle, one lane per row.
std::vector<Lane> surveyLanes(const Scenario& s);

}  // namespace kestrel
