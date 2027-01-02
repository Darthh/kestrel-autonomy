#include "kestrel/scenario.hpp"

#include "kestrel/autonomy_api.hpp"
#include "kestrel/imu_model.hpp"
#include "kestrel/safety.hpp"

#include <algorithm>
#include <cmath>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <utility>

namespace kestrel {
namespace {

// "60-300, 400-420" -> two windows. "none" or empty -> no windows.
std::vector<Window> parseWindows(const Config& config, const std::string& key) {
  std::vector<Window> windows;
  const std::string spec = config.text(key, "");
  if (spec.empty() || spec == "none") return windows;
  std::istringstream items(spec);
  std::string item;
  while (std::getline(items, item, ',')) {
    const auto dash = item.find('-', item.find_first_not_of(" \t") + 1);
    if (dash == std::string::npos) {
      throw std::runtime_error("config key '" + key + "': expected start-end, got '" + item + "'");
    }
    Config pair;
    pair.set("start=" + item.substr(0, dash));
    pair.set("end=" + item.substr(dash + 1));
    Window w{pair.number("start", 0.0), pair.number("end", 0.0)};
    if (w.start < 0.0 || w.end <= w.start) {
      throw std::runtime_error("config key '" + key + "': window '" + item + "' must have 0 <= start < end");
    }
    windows.push_back(w);
  }
  return windows;
}

constexpr double kMaxDistance = 1e5;  // m: keeps grids, row counts and int casts bounded

// "in 0 0 0 400 400 400 400 0, out 100 100 100 150 150 150, in_circle 0 0 500": areas to stay inside
// or out of, by their corners (north east ...) or as a circle (north east radius).
std::vector<Zone> parseAreas(const std::string& spec) {
  std::vector<Zone> areas;
  std::istringstream items(spec);
  std::string item;
  while (std::getline(items, item, ',')) {
    std::istringstream words(item);
    std::string kind, rest;
    words >> kind;
    std::getline(words, rest);
    Config parts;
    parts.set("v=" + rest);
    const auto v = parts.numbers("v");
    const bool circle = kind == "in_circle" || kind == "out_circle";
    if (!(circle ? v.size() == 3 && v[2] > 0.0 : (kind == "in" || kind == "out") && v.size() >= 6 && v.size() <= 256 && v.size() % 2 == 0) ||
        std::any_of(v.begin(), v.end(), [](double x) { return std::abs(x) > kMaxDistance; }) || areas.size() >= 32) {
      throw std::runtime_error("config key 'fence_areas': expected up to 32 of 'in|out north east ...' (3 to 128 corners) or 'in_circle|out_circle north east radius', got '" + item + "'");
    }
    Zone z;
    if (circle) {
      z.center = Vec2(v[0], v[1]);
      z.radius = v[2];
      z.keep_in = kind == "in_circle";
    } else {
      std::vector<Vec2> ring;
      for (std::size_t i = 0; i < v.size(); i += 2) ring.emplace_back(v[i], v[i + 1]);
      z = areaZone(std::move(ring), kind == "in");
    }
    areas.push_back(std::move(z));
  }
  return areas;
}

// "water 0 0 50 200, road -10 0 0 200": what covers the ground, by two opposite corners (north east).
std::vector<CoverBox> parseCover(const std::string& spec) {
  std::vector<CoverBox> cover;
  std::istringstream items(spec);
  std::string item;
  while (std::getline(items, item, ',')) {
    std::istringstream words(item);
    std::string kind, rest;
    words >> kind;
    std::getline(words, rest);
    Config parts;
    parts.set("v=" + rest);
    const auto v = parts.numbers("v");
    CoverBox box;
    for (const Cover known : {Cover::Road, Cover::People, Cover::Water}) {
      if (kind == toString(known)) box.kind = known;
    }
    if (box.kind == Cover::Open || v.size() != 4 || v[0] == v[2] || v[1] == v[3] || cover.size() >= 20000 ||
        std::any_of(v.begin(), v.end(), [](double x) { return std::abs(x) > kMaxDistance; })) {
      throw std::runtime_error("config key 'ground_cover': expected up to 20000 of 'water|road|people north0 east0 north1 east1', got '" + item + "'");
    }
    box.low = Vec2(std::min(v[0], v[2]), std::min(v[1], v[3]));
    box.high = Vec2(std::max(v[0], v[2]), std::max(v[1], v[3]));
    cover.push_back(box);
  }
  return cover;
}

// "250 0 70, 300 100 40@150, 0 0 50@20-80" -> circles; the second appears at t = 150 s, the
// third exists from 20 s to 80 s.
std::vector<Zone> parseZones(const Config& config, const std::string& key) {
  std::vector<Zone> zones;
  const std::string spec = config.text(key, "");
  if (spec.empty() || spec == "none") return zones;
  std::istringstream items(spec);
  std::string item;
  while (std::getline(items, item, ',')) {
    const auto at = item.find('@');
    Config parts;
    parts.set("v=" + item.substr(0, at));
    const auto v = parts.numbers("v");
    if (v.size() != 3 || v[2] <= 0.0 || std::abs(v[0]) > kMaxDistance || std::abs(v[1]) > kMaxDistance || v[2] > kMaxDistance) {
      throw std::runtime_error("config key '" + key + "': expected 'north east radius[@t]', got '" + item + "'");
    }
    Zone z;
    z.center = Vec2(v[0], v[1]);
    z.radius = v[2];
    if (at != std::string::npos) {
      const std::string when = item.substr(at + 1);
      const auto dash = when.find('-', when.find_first_not_of(" \t") + 1);
      Config times;
      times.set("from=" + when.substr(0, dash));
      if (dash != std::string::npos) times.set("until=" + when.substr(dash + 1));
      z.active_from = times.number("from", 0.0);
      z.active_until = times.number("until", z.active_until);
      if (!(z.active_from >= 0.0 && z.active_until > z.active_from)) {
        throw std::runtime_error("config key '" + key + "': '" + item + "' needs 0 <= start < end");
      }
    }
    zones.push_back(z);
  }
  return zones;
}

// "12 270@120, 3 90@300" -> the mean wind becomes 12 m/s from 270 degrees at 120 s, then 3 m/s from 90.
std::vector<Scenario::WindChange> parseWindChanges(const Config& config) {
  std::vector<Scenario::WindChange> out;
  std::istringstream items(config.text("wind_changes", ""));
  std::string item;
  while (std::getline(items, item, ',')) {
    if (item.find_first_not_of(" \t") == std::string::npos || item.find("none") != std::string::npos) continue;
    const auto at = item.find('@');
    Config parts;
    parts.set("v=" + item.substr(0, at));
    const auto v = parts.numbers("v");
    if (at == std::string::npos || v.size() != 2) throw std::runtime_error("wind_changes entries look like 'speed from_deg@t'");
    Config when;
    when.set("t=" + item.substr(at + 1));
    out.push_back({when.number("t", 0.0), v[0], v[1]});
    if (out.back().t < 0.0 || v[0] < 0.0 || v[0] > 15.0) throw std::runtime_error("wind_changes: need t >= 0 and speed in [0, 15] m/s");
  }
  // The simulator applies the last change whose time has passed, so keep them in time order.
  std::stable_sort(out.begin(), out.end(), [](const auto& a, const auto& b) { return a.t < b.t; });
  return out;
}

void require(bool ok, const std::string& message) {
  if (!ok) throw std::runtime_error("invalid scenario: " + message);
}

// A whole number within [lo, hi]. Checked as a double first: casting an out-of-range
// double to int is undefined behaviour.
int integer(const Config& c, const std::string& key, int fallback, int lo, int hi) {
  const double v = c.number(key, fallback);
  require(v >= lo && v <= hi && v == std::floor(v), key + " must be a whole number in [" + std::to_string(lo) + ", " + std::to_string(hi) + "]");
  return static_cast<int>(v);
}

using SensorField = double SensorSpec::*;
const std::pair<const char*, SensorField> kSensorKeys[] = {
    {"accel_noise", &SensorSpec::accel_noise},     {"gyro_noise", &SensorSpec::gyro_noise},
    {"accel_bias0", &SensorSpec::accel_bias0},     {"gyro_bias0", &SensorSpec::gyro_bias0},
    {"accel_bias_rw", &SensorSpec::accel_bias_rw}, {"gyro_bias_rw", &SensorSpec::gyro_bias_rw},
    {"gps_sigma_h", &SensorSpec::gps_sigma_h},     {"gps_sigma_v", &SensorSpec::gps_sigma_v},
    {"gps_vel_sigma", &SensorSpec::gps_vel_sigma},
    {"baro_sigma", &SensorSpec::baro_sigma},       {"mag_sigma", &SensorSpec::mag_sigma},
    {"vo_sigma", &SensorSpec::vo_sigma},           {"vo_bias_sigma", &SensorSpec::vo_bias_sigma},
    {"vo_rate", &SensorSpec::vo_rate},
    {"vo_bias_tau", &SensorSpec::vo_bias_tau},     {"vo_scale_sigma", &SensorSpec::vo_scale_sigma},
    {"vo_delay", &SensorSpec::vo_delay},           {"drag_k", &SensorSpec::drag_k},
    {"drag_sigma", &SensorSpec::drag_sigma},       {"range_sigma", &SensorSpec::range_sigma},
    {"airspeed_sigma", &SensorSpec::airspeed_sigma}, {"flow_sigma", &SensorSpec::flow_sigma},
    {"flow_min_range", &SensorSpec::flow_min_range}, {"flow_max_range", &SensorSpec::flow_max_range},
    {"terrain_map_error", &SensorSpec::terrain_map_error}, {"terrain_map_length", &SensorSpec::terrain_map_length},
    {"terrain_map_cell", &SensorSpec::terrain_map_cell}, {"terrain_map_shift", &SensorSpec::terrain_map_shift},
    {"radar_rate", &SensorSpec::radar_rate},       {"radar_range", &SensorSpec::radar_range},
    {"radar_sigma", &SensorSpec::radar_sigma},     {"radar_angle_sigma", &SensorSpec::radar_angle_sigma},
    {"radar_mount_error", &SensorSpec::radar_mount_error},
    {"lidar_range", &SensorSpec::lidar_range},     {"lidar_sigma", &SensorSpec::lidar_sigma},
    {"lidar_mount_error", &SensorSpec::lidar_mount_error},
    {"target_rate", &SensorSpec::target_rate},     {"target_latency", &SensorSpec::target_latency},
    {"target_fov", &SensorSpec::target_fov},       {"target_range", &SensorSpec::target_range},
    {"target_noise", &SensorSpec::target_noise},   {"target_detect", &SensorSpec::target_detect},
    {"accel_scale", &SensorSpec::accel_scale},     {"gyro_scale", &SensorSpec::gyro_scale},
    {"imu_misalign", &SensorSpec::imu_misalign},   {"imu_warmup", &SensorSpec::imu_warmup},
    {"accel_temp", &SensorSpec::accel_temp},       {"gyro_temp", &SensorSpec::gyro_temp},
    {"vib_accel", &SensorSpec::vib_accel},         {"vib_gyro", &SensorSpec::vib_gyro},
    {"vib_freq", &SensorSpec::vib_freq},           {"accel_range", &SensorSpec::accel_range},
};

}  // namespace

std::vector<Lane> surveyLanes(const Scenario& s) {
  if (s.mission_type == "formation") return {};
  const auto [n0, e0, n1, e1] = s.survey;
  const int rows = static_cast<int>(std::floor(std::abs(e1 - e0) / s.survey_spacing + 1e-9)) + 1;
  const double step = e1 >= e0 ? s.survey_spacing : -s.survey_spacing;
  std::vector<Lane> lanes;
  // A narrow priority box between rows promotes the nearest row on each side
  // within half a lane spacing. All rows remain eligible for reassignment.
  const auto& p = s.survey_priority;
  for (int pass = 0; pass < s.survey_passes; ++pass) {
    for (int r = 0; r < rows; ++r) {
      const double e = e0 + r * step;
      const bool focus = !p.empty() && (e >= p[1] - s.survey_spacing / 2 || r == rows - 1) &&
                         e <= p[3] + s.survey_spacing / 2;
      const int preferred = s.survey_passes > 1 ? (r + pass) % s.agents : -1;
      // A large team shares each row in pieces, or there would be fewer rows than drones.
      const int pieces = s.lane_length > 0.0 ? std::max(1, static_cast<int>(std::ceil(std::abs(n1 - n0) / s.lane_length - 1e-9))) : 1;
      for (int k = 0; k < pieces; ++k) {
        const double a = n0 + (n1 - n0) * k / pieces, b = n0 + (n1 - n0) * (k + 1) / pieces;
        lanes.push_back({Vec3(a, e, -s.altitude), Vec3(b, e, -s.altitude), focus ? 4.0 : 1.0, pass, preferred});
      }
    }
  }
  return lanes;
}

bool inAny(const std::vector<Window>& windows, double t) { return windowStart(windows, t) >= 0.0; }

double windowStart(const std::vector<Window>& windows, double t) {
  for (const auto& w : windows) {
    if (w.contains(t)) return w.start;
  }
  return -1.0;
}

// "index@t, ..." pairs, such as agent_failures or motor_failures; each index in [0, hi].
static std::vector<std::pair<int, double>> indexedTimes(const Config& c, const std::string& key, const std::string& what, int hi) {
  std::vector<std::pair<int, double>> out;
  std::istringstream items(c.text(key, ""));
  std::string item;
  while (std::getline(items, item, ',')) {
    const auto at = item.find('@');
    if (item.find_first_not_of(" \t") == std::string::npos) continue;
    require(at != std::string::npos, key + " entries look like " + what + "@t");
    Config f;
    f.set(key + " " + what + "=" + item.substr(0, at));
    f.set("t=" + item.substr(at + 1));
    out.emplace_back(integer(f, key + " " + what, 0, 0, hi), f.number("t", 0.0));
  }
  return out;
}

Scenario Scenario::fromConfig(const Config& c) {
  std::set<std::string> known = {
      "mag_nav", "mag_grid", "mag_truth_grid", "mag_step", "mag_height", "mag_noise_nt", "mag_bias_nt",
      "airframes", "elevation_grid", "elevation_step", "payload_fraction",
      "survey_priority", "survey_passes", "survey_until",
      "name", "seed", "description", "duration", "altitude", "cruise_speed", "survey", "survey_spacing", "lane_length",
      "imu_profile", "imu_noise_scale", "fence_radius", "battery_start", "battery_drain_hover", "battery_drain_speed2", "battery_reserve",
      "battery_critical", "link_timeout", "nav_sigma_max", "wind_speed", "wind_from", "wind_gust", "filter",
      "drag_aiding", "spoof_monitor", "terrain_nav", "terrain_follow", "terrain_amplitude", "gps_outages", "gps_blend_s", "vo_outages",
      "link_losses", "gps_glitches", "gps_glitch_offset", "gps_spoofs", "gps_spoof_rate", "gyro_stuck",
      "gnss_pseudorange", "gnss_satellites", "gnss_range_sigma", "raim", "sat_fault_prn", "sat_faults", "sat_fault_bias",
      "sat_fault_rate", "gnss_tight", "gnss_rate_sigma", "gnss_orbits", "gnss_multipath", "gnss_multipath_tau",
      "gnss_canyons", "gnss_canyon_keep", "gnss_scene_visibility", "gnss_sky_seed", "gnss_reacquire",
      "gnss_reflection_prob", "gnss_reflection_bias", "gnss_specular", "gnss_jamming", "gps_jammers_known",
      "sensor_mismatch", "truth_gnss_range_sigma", "truth_gnss_rate_sigma", "truth_gnss_multipath",
      "timing_model", "device_clock_bias", "device_clock_drift", "sample_jitter", "cpu_delay",
      "vo_drop_prob", "vo_dup_prob", "calib_change_t", "calib_vo_scale", "calib_vo_bias", "correlated_outages",
      "gyro_stuck_axis", "gyro_offsets", "gyro_offset", "nav_channels", "faulty_channels", "baro_frozen", "baro_biases", "baro_bias", "mag_disturbances", "mag_disturbance", "mag_outages", "sensor_faults", "gps_velocity", "backup_yaw",
      "no_fly_zones", "fence_areas", "path_planning", "safety_monitor", "airframe", "wing_speed", "wing_bank", "wing_accel", "home", "agents",
      "agent_returns", "agent_failures", "battery_swap", "comm_drop", "comm_range", "sar_targets", "camera_fov", "detect_prob", "false_alarm_rate", "camera", "camera_range", "threats", "threat_margin", "esm_sigma", "esm_range", "sam_radar", "sam_blink", "sam_cue",
      "gps_jammers", "gps_spoofers", "comm_jammers", "air_defenses", "ew_routing", "jam_cost", "nav_aware_routing", "wind_changes", "coop_localization",
      "coop_range", "coop_sigma", "collision_avoidance", "avoid_radius", "mission_type", "formation", "formation_spacing", "formation_speed", "formation_route", "ground_targets",
      "target_speed", "tasking", "association", "road_spacing", "road_prediction", "contingency", "contingency_weights", "map_nav", "map_featureless", "map_change", "map_source", "map_camera_alt", "camera_flight", "camera_mount_error", "ship", "ship_speed", "ship_heading", "sea_state",
      "deck_window", "deck_beacon", "ship_turn_rate", "deck_broadcast_drop", "deck_glare_prob", "skill", "skill_args", "target_walk", "target_drift", "comm_latency", "comm_bandwidth", "comm_relay", "relay_hold", "radio_terrain", "link_budget", "link_tx_dbm", "link_freq_mhz", "link_exponent", "link_fade_db", "video_mbps", "avoid_predict", "battery_drain_wing", "ambient_temp", "intruder", "platform_types", "platforms", "units", "daa_sensor", "daa_fov", "daa_range", "air_tracker", "well_clear", "daa_alerts", "thrust_to_weight", "motor_tau",
      "rotor_model", "rotors", "motor_failures", "motor_fail_efficiency", "motor_fdi", "slung_mass", "cable_length", "swing_damping", "ground_effect", "rotor_wakes", "wind_model", "wing_aero",
      "profile_id", "profile_source", "profile_status", "profile_schema", "mass_kg", "inertia", "arm_m", "cg_m", "rotor_radius_m", "rotor_aero", "rotor_climb_k", "rotor_glide_k", "rotor_ct", "rotor_lift", "rotor_merit", "rotor_height_m", "body_cda",
      "yaw_moment", "battery_wh", "hover_w", "efficiency", "wing_area_per_mass", "wing_cd0", "wing_cl_max",
      "atmosphere", "site_elevation", "sea_pressure", "visibility", "rain_mm_h", "wind_zone", "ridge_lift", "scene_vision", "light", "scene_boxes", "buildings", "building_clearance", "safe_landing", "ground_cover", "antennas",
      "uwb_anchors", "uwb_sigma", "uwb_survey_sigma", "uwb_drop_prob", "uwb_nlos_bias", "uwb_failed", "uwb_fail_at", "moving_roof", "reject_moving",
      "utm_flights", "adsb_traffic", "adsb_drop", "adsb_sigma", "utm_origin", "utm_deconflict", "utm_time_buffer",
      "utm_traffic_margin", "trajectory", "waypoints", "mission_end", "airspeed", "airspeed_faults", "airspeed_fault_scale", "optical_flow", "radar_velocity", "lidar", "lidar_beams", "onboard_map", "lidar_odometry", "lidar_motion_comp", "lidar_rings", "lidar_columns", "landing_target",
      "radar_altimeter", "altimeter_spoofs", "altimeter_spoof_rate", "altimeter_check", "buildings_surveyed"};
  for (const auto& [key, field] : kSensorKeys) {
    known.insert(key);
    known.insert(std::string("truth_") + key);
  }
  for (const auto& [key, value] : c.entries()) {
    if (key.rfind("expect_", 0) == 0) continue;
    if (!known.count(key)) throw std::runtime_error("unknown scenario key '" + key + "'");
  }

  Scenario s;
  s.name = c.text("name", s.name);
  s.duration = c.number("duration", s.duration);
  s.altitude = c.number("altitude", s.altitude);
  s.cruise_speed = c.number("cruise_speed", s.cruise_speed);
  if (c.has("survey")) {
    const auto v = c.numbers("survey");
    require(v.size() == 4, "survey needs four numbers: north0 east0 north1 east1");
    s.survey = {v[0], v[1], v[2], v[3]};
  }
  if (c.has("survey_priority")) {
    s.survey_priority = c.numbers("survey_priority");
    const auto& p = s.survey_priority;
    const auto& a = s.survey;
    require(p.size() == 4 && a[0] <= p[0] && p[0] < p[2] && p[2] <= a[2] &&
                a[1] <= p[1] && p[1] < p[3] && p[3] <= a[3],
            "survey_priority needs a rectangle within the survey");
  }
  s.survey_passes = integer(c, "survey_passes", 1, 1, 4);
  s.survey_until = c.number("survey_until", 0.0);
  require(s.survey_until == 0.0 || (s.survey_until >= 10.0 && s.survey_until < s.duration),
          "survey_until needs time for recovery before duration");
  s.survey_spacing = c.number("survey_spacing", s.survey_spacing);
  s.fence_radius = c.number("fence_radius", s.fence_radius);
  s.battery_start = c.number("battery_start", s.battery_start);
  s.battery_drain_hover = c.number("battery_drain_hover", s.battery_drain_hover);
  s.battery_drain_speed2 = c.number("battery_drain_speed2", s.battery_drain_speed2);
  s.battery_drain_wing = c.number("battery_drain_wing", s.battery_drain_wing);
  require(!c.has("battery_drain_wing") || s.battery_drain_wing >= 0.0, "battery_drain_wing must not be negative");
  s.battery_reserve = c.number("battery_reserve", s.battery_reserve);
  s.battery_critical = c.number("battery_critical", s.battery_critical);
  s.ambient_temp = c.number("ambient_temp", s.ambient_temp);
  require(s.ambient_temp >= -40.0 && s.ambient_temp <= 60.0, "ambient_temp must be in [-40, 60] deg C");
  s.link_timeout = c.number("link_timeout", s.link_timeout);
  s.nav_sigma_max = c.number("nav_sigma_max", s.nav_sigma_max);

  const auto imu_profile = c.text("imu_profile", "default");
  require(imu_profile == "default" || imu_profile == "rotors" || imu_profile == "mems", "imu_profile must be default, rotors or mems");
  if (imu_profile == "rotors") useRotorS(s.sensors);
  if (imu_profile == "mems") useMems(s.sensors);
  for (const auto& [key, field] : kSensorKeys) s.sensors.*field = c.number(key, s.sensors.*field);
  s.truth_sensors = s.sensors;
  bool any_truth_sensor = false;
  for (const auto& [key, field] : kSensorKeys) {
    const std::string tkey = std::string("truth_") + key;
    if (c.has(tkey)) {
      require(field != &SensorSpec::vo_rate && field != &SensorSpec::drag_sigma, tkey + " changes nothing: " + key + " is only the filter's");
      any_truth_sensor = true;
      s.truth_sensors.*field = c.number(tkey, s.truth_sensors.*field);
      require(s.truth_sensors.*field >= 0.0, tkey + " must not be negative");
    }
  }
  s.sensor_mismatch = c.number("sensor_mismatch", 0.0) != 0.0;
  if (c.has("truth_gnss_range_sigma")) {
    any_truth_sensor = true;
    s.truth_gnss_range_sigma = c.number("truth_gnss_range_sigma", s.truth_gnss_range_sigma);
    require(s.truth_gnss_range_sigma > 0.0 && s.truth_gnss_range_sigma <= 20.0, "truth_gnss_range_sigma must be in (0, 20] m");
  }
  if (c.has("truth_gnss_rate_sigma")) {
    any_truth_sensor = true;
    s.truth_gnss_rate_sigma = c.number("truth_gnss_rate_sigma", s.truth_gnss_rate_sigma);
    require(s.truth_gnss_rate_sigma > 0.0 && s.truth_gnss_rate_sigma <= 5.0, "truth_gnss_rate_sigma must be in (0, 5] m/s");
  }
  if (c.has("truth_gnss_multipath")) {
    any_truth_sensor = true;
    s.truth_gnss_multipath = c.number("truth_gnss_multipath", s.truth_gnss_multipath);
    require(s.truth_gnss_multipath >= 0.0 && s.truth_gnss_multipath <= 10.0, "truth_gnss_multipath must be in [0, 10] m");
  }
  require(s.sensor_mismatch || !any_truth_sensor, "truth_* overrides need sensor_mismatch = 1");
  require(s.truth_sensors.vo_bias_tau > 0.0, "truth_vo_bias_tau must be positive");
  require(s.truth_sensors.vo_delay >= 0.0 && s.truth_sensors.vo_delay <= 1.0, "truth_vo_delay must be in [0, 1] s");
  s.timing_model = c.number("timing_model", 0.0) != 0.0;
  const bool any_timing = c.has("device_clock_bias") || c.has("device_clock_drift") || c.has("sample_jitter") ||
                          c.has("cpu_delay") || c.has("vo_drop_prob") || c.has("vo_dup_prob") ||
                          c.has("calib_change_t") || c.has("calib_vo_scale") || c.has("calib_vo_bias") ||
                          c.has("correlated_outages");
  require(s.timing_model || !any_timing,
          "clock, jitter, delay, drop/dup, calibration and correlated outage keys need timing_model = 1");
  s.device_clock_bias = c.number("device_clock_bias", s.device_clock_bias);
  s.device_clock_drift = c.number("device_clock_drift", s.device_clock_drift);
  s.sample_jitter = c.number("sample_jitter", s.sample_jitter);
  s.cpu_delay = c.number("cpu_delay", s.cpu_delay);
  s.vo_drop_prob = c.number("vo_drop_prob", s.vo_drop_prob);
  s.vo_dup_prob = c.number("vo_dup_prob", s.vo_dup_prob);
  s.calib_change_t = c.number("calib_change_t", s.calib_change_t);
  s.calib_vo_scale = c.number("calib_vo_scale", s.calib_vo_scale);
  s.calib_vo_bias = c.number("calib_vo_bias", s.calib_vo_bias);
  s.correlated_outages = parseWindows(c, "correlated_outages");
  require(std::abs(s.device_clock_bias) <= 10.0, "device_clock_bias must be in [-10, 10] s");
  require(std::abs(s.device_clock_drift) <= 0.01, "device_clock_drift must be in [-0.01, 0.01] s/s");
  require(s.sample_jitter >= 0.0 && s.sample_jitter <= 0.2, "sample_jitter must be in [0, 0.2] s");
  require(s.cpu_delay >= 0.0 && s.cpu_delay <= 0.5, "cpu_delay must be in [0, 0.5] s");
  require(s.vo_drop_prob >= 0.0 && s.vo_drop_prob <= 1.0, "vo_drop_prob must be in [0, 1]");
  require(s.vo_dup_prob >= 0.0 && s.vo_dup_prob <= 1.0, "vo_dup_prob must be in [0, 1]");
  require(s.calib_vo_scale > 0.0 && s.calib_vo_scale <= 5.0, "calib_vo_scale must be in (0, 5]");
  require(std::abs(s.calib_vo_bias) <= 10.0, "calib_vo_bias must be in [-10, 10] m/s");
  s.imu_noise_scale = c.number("imu_noise_scale", s.imu_noise_scale);
  require(s.imu_noise_scale >= 1.0 && s.imu_noise_scale <= 1000.0, "imu_noise_scale must be in [1, 1000]");
  s.wind.speed = c.number("wind_speed", s.wind.speed);
  s.wind.from_deg = c.number("wind_from", s.wind.from_deg);
  s.wind.gust = c.number("wind_gust", s.wind.gust);
  s.filter = c.text("filter", s.filter);
  s.drag_aiding = c.number("drag_aiding", 1.0) != 0.0;
  s.spoof_monitor = c.number("spoof_monitor", 1.0) != 0.0;
  s.terrain_nav = c.number("terrain_nav", 0.0) != 0.0;
  s.terrain_amplitude = c.number("terrain_amplitude", s.terrain_amplitude);
  s.terrain_follow = c.number("terrain_follow", 0.0) != 0.0;
  s.map_nav = c.number("map_nav", 0.0) != 0.0;
  s.map_featureless = parseZones(c, "map_featureless");
  s.map_change = c.number("map_change", s.map_change);
  s.map_source = c.text("map_source", "");
  s.map_camera_alt = integer(c, "map_camera_alt", 0, 0, 1) != 0;
  require(!s.map_camera_alt || !s.map_source.empty(), "map_camera_alt needs an atlas map_source");
  s.camera_flight = integer(c, "camera_flight", 0, 0, 1) != 0;
  require(!s.camera_flight || !s.map_source.empty(), "camera_flight needs an atlas map_source");
  s.camera_mount_error = c.number("camera_mount_error", s.camera_mount_error);
  require(s.camera_mount_error >= 0.0 && s.camera_mount_error <= 5.0, "camera_mount_error must be in [0, 5] degrees");
  s.airspeed = c.number("airspeed", 0.0) != 0.0;
  s.airspeed_faults = parseWindows(c, "airspeed_faults");
  s.airspeed_fault_scale = c.number("airspeed_fault_scale", s.airspeed_fault_scale);
  s.optical_flow = c.number("optical_flow", 0.0) != 0.0;
  s.radar_velocity = integer(c, "radar_velocity", 0, 0, 1) != 0;
  s.lidar = c.number("lidar", 0.0) != 0.0;
  s.lidar_beams = integer(c, "lidar_beams", s.lidar_beams, 1, 32);
  s.onboard_map = integer(c, "onboard_map", 0, 0, 1) != 0;
  s.lidar_odometry = integer(c, "lidar_odometry", 0, 0, 1) != 0;
  s.lidar_motion_comp = integer(c, "lidar_motion_comp", 0, 0, 1) != 0;
  s.lidar_rings = integer(c, "lidar_rings", s.lidar_rings, 2, 128);
  s.lidar_columns = integer(c, "lidar_columns", s.lidar_columns, 0, 2048);
  s.landing_target = c.text("landing_target", "");
  s.radar_altimeter = integer(c, "radar_altimeter", 0, 0, 1) != 0;
  s.altimeter_spoofs = parseWindows(c, "altimeter_spoofs");
  s.altimeter_spoof_rate = c.number("altimeter_spoof_rate", s.altimeter_spoof_rate);
  require(s.altimeter_spoof_rate > 0.0 && s.altimeter_spoof_rate <= 100.0, "altimeter_spoof_rate must be in (0, 100] m/s");
  s.altimeter_check = integer(c, "altimeter_check", 1, 0, 1) != 0;
  require(s.radar_altimeter || s.altimeter_spoofs.empty(), "altimeter_spoofs needs radar_altimeter = 1");
  s.buildings_surveyed = integer(c, "buildings_surveyed", 1, 0, 1) != 0;
  require(s.buildings_surveyed || s.onboard_map, "buildings_surveyed = 0 needs onboard_map = 1 to find them");
  // The site name becomes a folder name: letters, digits and hyphens only.
  require(s.map_source.empty() || (s.map_source.size() > 6 && s.map_source.rfind("atlas:", 0) == 0 &&
                                   s.map_source.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-", 6) == std::string::npos),
          "map_source must be atlas:<site>, a lower-case atlas folder name");

  s.gps_outages = parseWindows(c, "gps_outages");
  s.vo_outages = parseWindows(c, "vo_outages");
  s.link_losses = parseWindows(c, "link_losses");
  s.gps_glitches = parseWindows(c, "gps_glitches");
  s.gps_glitch_offset = c.number("gps_glitch_offset", s.gps_glitch_offset);
  s.gps_spoofs = parseWindows(c, "gps_spoofs");
  s.gps_spoof_rate = c.number("gps_spoof_rate", s.gps_spoof_rate);
  s.gnss_pseudorange = c.number("gnss_pseudorange", 0.0) != 0.0;
  s.gnss_satellites = integer(c, "gnss_satellites", s.gnss_satellites, 4, 16);
  s.gnss_range_sigma = c.number("gnss_range_sigma", s.gnss_range_sigma);
  require(s.gnss_range_sigma > 0.0 && s.gnss_range_sigma <= 20.0, "gnss_range_sigma must be in (0, 20] m");
  s.raim = c.number("raim", 1.0) != 0.0;
  s.sat_fault_prn = integer(c, "sat_fault_prn", s.sat_fault_prn, 0, s.gnss_satellites);
  s.sat_faults = parseWindows(c, "sat_faults");
  s.sat_fault_bias = c.number("sat_fault_bias", s.sat_fault_bias);
  s.sat_fault_rate = c.number("sat_fault_rate", s.sat_fault_rate);
  s.gnss_tight = c.number("gnss_tight", 0.0) != 0.0;
  s.gnss_rate_sigma = c.number("gnss_rate_sigma", s.gnss_rate_sigma);
  s.gnss_orbits = c.number("gnss_orbits", 0.0) != 0.0;
  s.gnss_multipath = c.number("gnss_multipath", s.gnss_multipath);
  s.gnss_multipath_tau = c.number("gnss_multipath_tau", s.gnss_multipath_tau);
  s.gnss_canyons = parseWindows(c, "gnss_canyons");
  s.gnss_canyon_keep = integer(c, "gnss_canyon_keep", s.gnss_canyon_keep, 1, 16);
  s.gnss_scene_visibility = c.number("gnss_scene_visibility", 0.0) != 0.0;
  s.gnss_sky_seed = static_cast<std::uint64_t>(integer(c, "gnss_sky_seed", static_cast<int>(s.gnss_sky_seed), 0, 1000000000));
  s.gnss_reacquire = c.number("gnss_reacquire", s.gnss_reacquire);
  s.gnss_reflection_prob = c.number("gnss_reflection_prob", s.gnss_reflection_prob);
  s.gnss_reflection_bias = c.number("gnss_reflection_bias", s.gnss_reflection_bias);
  require(s.gnss_pseudorange || (!s.gnss_tight && !s.gnss_orbits && s.gnss_multipath == 0.0 && s.gnss_canyons.empty() &&
                                 !s.gnss_scene_visibility && s.gnss_reacquire == 0.0 && s.gnss_reflection_prob == 0.0 &&
                                 s.gnss_reflection_bias == 0.0 && !c.has("gnss_sky_seed") &&
                                 s.truth_gnss_range_sigma < 0.0 && s.truth_gnss_rate_sigma < 0.0 && s.truth_gnss_multipath < 0.0),
          "gnss_tight, gnss_orbits, gnss_multipath, gnss_canyons, gnss_scene_visibility and truth_gnss_* need gnss_pseudorange = 1");
  require(s.gnss_reacquire >= 0.0 && s.gnss_reacquire <= 60.0, "gnss_reacquire must be in [0, 60] s");
  require(s.gnss_reflection_prob >= 0.0 && s.gnss_reflection_prob <= 1.0, "gnss_reflection_prob must be in [0, 1]");
  require(s.gnss_reflection_bias >= 0.0 && s.gnss_reflection_bias <= 200.0, "gnss_reflection_bias must be in [0, 200] m");
  require(s.gnss_rate_sigma > 0.0 && s.gnss_rate_sigma <= 5.0, "gnss_rate_sigma must be in (0, 5] m/s");
  require(s.gnss_multipath >= 0.0 && s.gnss_multipath <= 10.0, "gnss_multipath must be in [0, 10] m");
  require(s.gnss_multipath_tau > 0.0 && s.gnss_multipath_tau <= 3600.0, "gnss_multipath_tau must be in (0, 3600] s");
  s.gps_velocity = integer(c, "gps_velocity", 0, 0, 1) != 0;
  require(!s.gps_velocity || !s.gnss_tight, "gnss_tight fuses range rates already: leave gps_velocity out");
  require(s.sensors.gps_vel_sigma > 0.0, "gps_vel_sigma must be positive");
  s.backup_yaw = integer(c, "backup_yaw", 0, 0, 1) != 0;
  require(!s.backup_yaw || s.gps_velocity, "backup_yaw needs gps_velocity = 1");
  s.gyro_stuck = parseWindows(c, "gyro_stuck");
  s.gyro_stuck_axis = integer(c, "gyro_stuck_axis", s.gyro_stuck_axis, 0, 2);
  s.gyro_offsets = parseWindows(c, "gyro_offsets");
  s.gyro_offset = c.number("gyro_offset", s.gyro_offset);
  require(std::abs(s.gyro_offset) <= 10.0, "gyro_offset must be within 10 rad/s");
  s.nav_channels = integer(c, "nav_channels", s.nav_channels, 1, 3);
  s.faulty_channels = integer(c, "faulty_channels", s.faulty_channels, 1, s.nav_channels);
  s.baro_frozen = parseWindows(c, "baro_frozen");
  s.baro_biases = parseWindows(c, "baro_biases");
  s.baro_bias = c.number("baro_bias", s.baro_bias);
  s.mag_disturbances = parseWindows(c, "mag_disturbances");
  s.mag_disturbance = c.number("mag_disturbance", s.mag_disturbance);
  s.mag_outages = parseWindows(c, "mag_outages");
  s.no_fly_zones = parseZones(c, "no_fly_zones");
  for (Zone& z : parseAreas(c.text("fence_areas", ""))) s.no_fly_zones.push_back(std::move(z));
  s.path_planning = c.number("path_planning", 1.0) != 0.0;
  s.safety_monitor = c.number("safety_monitor", 1.0) != 0.0;
  s.airframe = c.text("airframe", s.airframe);
  s.wing_speed = c.number("wing_speed", s.wing_speed);
  s.wing_bank = c.number("wing_bank", s.wing_bank);
  s.wing_accel = c.number("wing_accel", s.wing_accel);
  if (c.has("home")) {
    const auto v = c.numbers("home");
    require(v.size() == 2, "home needs two numbers: north east");
    s.home = {v[0], v[1]};
  }
  s.ship = c.number("ship", 0.0) != 0.0;
  s.ship_speed = c.number("ship_speed", s.ship_speed);
  s.ship_heading = c.number("ship_heading", s.ship_heading);
  s.ship_turn_rate = c.number("ship_turn_rate", s.ship_turn_rate);
  require(std::abs(s.ship_turn_rate) <= 10.0, "ship_turn_rate must be in [-10, 10] deg/s");
  s.sea_state = c.number("sea_state", s.sea_state);
  s.deck_window = c.number("deck_window", 1.0) != 0.0;
  s.deck_beacon = c.number("deck_beacon", 1.0) != 0.0;
  s.deck_broadcast_drop = c.number("deck_broadcast_drop", s.deck_broadcast_drop);
  s.deck_glare_prob = c.number("deck_glare_prob", s.deck_glare_prob);
  require(s.deck_broadcast_drop >= 0.0 && s.deck_broadcast_drop <= 1.0, "deck_broadcast_drop must be in [0, 1]");
  require(s.deck_glare_prob >= 0.0 && s.deck_glare_prob <= 1.0, "deck_glare_prob must be in [0, 1]");
  s.sar_targets = integer(c, "sar_targets", s.sar_targets, 0, 100);
  s.camera_fov = c.number("camera_fov", s.camera_fov);
  s.detect_prob = c.number("detect_prob", s.detect_prob);
  s.camera = c.text("camera", s.camera);
  s.camera_range = c.number("camera_range", s.camera_range);
  s.threats = c.text("threats", s.threats);
  s.threat_margin = c.number("threat_margin", s.threat_margin);
  s.esm_sigma = c.number("esm_sigma", s.esm_sigma);
  s.esm_range = c.number("esm_range", s.esm_range);
  if (c.has("sam_radar")) s.sam_radar = c.numbers("sam_radar");
  if (c.has("sam_blink")) s.sam_blink = c.numbers("sam_blink");
  s.sam_cue = c.number("sam_cue", s.sam_cue);
  s.false_alarm_rate = c.number("false_alarm_rate", s.false_alarm_rate);
  s.lane_length = c.number("lane_length", s.lane_length);
  s.agents = integer(c, "agents", s.agents, 1, Scenario::kMaxAgents);
  s.sensor_faults = parseSensorFaults(c.text("sensor_faults", "none"), s.agents);
  if (c.has("airframes")) {
    std::istringstream frames(c.text("airframes", ""));
    std::string frame;
    while (frames >> frame) {
      require(frame == "multirotor" || frame == "vtol" || frame == "tailsitter", "unknown survey airframe");
      s.airframes.push_back(frame);
    }
    require(static_cast<int>(s.airframes.size()) == s.agents, "provide one airframe per agent");
  }
  s.payload_fraction = c.number("payload_fraction", 0.0);
  s.thrust_to_weight = c.number("thrust_to_weight", s.thrust_to_weight);
  s.motor_tau = c.number("motor_tau", s.motor_tau);
  require(s.thrust_to_weight <= 10.0, "thrust_to_weight must be at most 10");
  require(s.motor_tau >= 0.0 && s.motor_tau <= 1.0, "motor_tau must be in [0, 1] s");
  require(s.payload_fraction >= 0 && s.payload_fraction <= 0.5, "payload_fraction must be in [0, 0.5]");
  require(s.thrust_to_weight > 1.05 * (1.0 + s.payload_fraction), "thrust_to_weight must lift the payload with 5 % to spare");
  s.mag_nav = c.number("mag_nav", 0.0) != 0.0;
  s.mag_step = c.number("mag_step", 0.0);
  s.mag_height = c.number("mag_height", s.altitude);
  s.mag_noise_nt = c.number("mag_noise_nt", s.mag_noise_nt);
  s.mag_bias_nt = c.number("mag_bias_nt", 0.0);
  if (c.has("mag_grid")) s.mag_grid = c.numbers("mag_grid");
  if (c.has("mag_truth_grid")) s.mag_truth_grid = c.numbers("mag_truth_grid");
  if (s.mag_nav || c.has("mag_grid") || c.has("mag_truth_grid")) {
    const auto side = static_cast<std::size_t>(std::sqrt(s.mag_grid.size()));
    require(side >= 3 && side <= 257 && side * side == s.mag_grid.size() && side % 2 == 1,
            "mag_grid needs an odd square from 3x3 to 257x257");
    require(!c.has("mag_truth_grid") || s.mag_truth_grid.size() == s.mag_grid.size(),
            "mag_truth_grid must match mag_grid");
    for (const auto* grid : {&s.mag_grid, &s.mag_truth_grid})
      for (double value : *grid) require(std::abs(value) <= 100000, "invalid anomaly in nT");
    require(s.mag_step >= 1 && s.mag_step <= 10000 && s.mag_height >= 0 && s.mag_height <= 10000,
            "invalid anomaly grid step or height");
    require(s.mag_noise_nt >= 0.01 && s.mag_noise_nt <= 10000 && std::abs(s.mag_bias_nt) <= 100000,
            "invalid magnetic noise or bias in nT");
  }
  if (c.has("elevation_grid")) {
    s.elevation_grid = c.numbers("elevation_grid");
    s.elevation_step = c.number("elevation_step", 0.0);
    require(s.elevation_grid.size() == 65 * 65 && s.elevation_step >= 1 && s.elevation_step <= 500,
            "elevation_grid needs 65 x 65 samples and elevation_step in [1, 500] m");
    for (const double h : s.elevation_grid) require(std::abs(h) <= 5000, "invalid grid height");
    require(s.elevation_grid[32 * 65 + 32] == 0.0, "centre elevation must be relative to base");
  }
  s.comm_drop = c.number("comm_drop", s.comm_drop);
  s.comm_range = c.number("comm_range", s.comm_range);
  s.comm_latency = c.number("comm_latency", s.comm_latency);
  s.comm_bandwidth = c.number("comm_bandwidth", s.comm_bandwidth);
  s.comm_relay = c.number("comm_relay", 0.0) != 0.0;
  s.relay_hold = c.number("relay_hold", 0.0) != 0.0;
  s.radio_terrain = c.number("radio_terrain", 0.0) != 0.0;
  s.link_budget = c.number("link_budget", 0.0) != 0.0;
  s.link.tx_dbm = c.number("link_tx_dbm", s.link.tx_dbm);
  s.link.freq_mhz = c.number("link_freq_mhz", s.link.freq_mhz);
  s.link.exponent = c.number("link_exponent", s.link.exponent);
  s.link.fade_db = c.number("link_fade_db", s.link.fade_db);
  s.link.video_mbps = c.number("video_mbps", s.link.video_mbps);
  require(s.link_budget || !(c.has("link_tx_dbm") || c.has("link_freq_mhz") || c.has("link_exponent") || c.has("link_fade_db") || c.has("video_mbps")),
          "link_tx_dbm, link_freq_mhz, link_exponent, link_fade_db and video_mbps need link_budget = 1");
  require(!s.link_budget || !c.has("comm_range"), "with link_budget the radio's range comes from the budget: leave out comm_range");
  require(s.link.tx_dbm >= -10.0 && s.link.tx_dbm <= 50.0, "link_tx_dbm must be in [-10, 50]");
  require(s.link.freq_mhz >= 100.0 && s.link.freq_mhz <= 10000.0, "link_freq_mhz must be in [100, 10000]");
  require(s.link.exponent >= 2.0 && s.link.exponent <= 4.0, "link_exponent must be in [2, 4]");
  require(s.link.fade_db >= 0.0 && s.link.fade_db <= 12.0, "link_fade_db must be in [0, 12]");
  require(s.link.video_mbps >= 0.0 && s.link.video_mbps <= 50.0, "video_mbps must be in [0, 50]");
  if (s.link_budget) s.comm_range = halfDeliveryRange(s.link);  // relays plan their splits on it
  s.avoid_predict = c.number("avoid_predict", 0.0) != 0.0;
  s.gps_jammers = parseZones(c, "gps_jammers");
  s.gps_spoofers = parseZones(c, "gps_spoofers");
  s.gnss_jamming = integer(c, "gnss_jamming", 0, 0, 1) != 0;
  s.gps_jammers_known = integer(c, "gps_jammers_known", 1, 0, 1) != 0;
  require(s.gps_jammers_known || s.gnss_jamming, "gps_jammers_known = 0 needs gnss_jamming = 1: a jammer is found by how loud it is");
  s.comm_jammers = parseZones(c, "comm_jammers");
  s.air_defenses = parseZones(c, "air_defenses");
  s.ew_routing = c.number("ew_routing", 1.0) != 0.0;
  s.jam_cost = c.number("jam_cost", s.jam_cost);
  s.nav_aware_routing = integer(c, "nav_aware_routing", 0, 0, 2);
  s.wind_changes = parseWindChanges(c);
  s.coop_localization = c.number("coop_localization", 1.0) != 0.0;
  s.coop_range = c.number("coop_range", s.coop_range);
  s.coop_sigma = c.number("coop_sigma", s.coop_sigma);
  s.collision_avoidance = c.number("collision_avoidance", 1.0) != 0.0;
  s.avoid_radius = c.number("avoid_radius", s.avoid_radius);
  s.mission_type = c.text("mission_type", s.mission_type);
  s.ground_targets = integer(c, "ground_targets", s.ground_targets, 0, 6);
  s.target_speed = c.number("target_speed", s.target_speed);
  s.tasking = c.text("tasking", s.tasking);
  s.association = c.text("association", s.association);
  s.road_spacing = c.number("road_spacing", s.road_spacing);
  s.road_prediction = c.number("road_prediction", 1.0) != 0.0;
  s.skill = c.text("skill", s.skill);
  if (c.has("skill_args")) s.skill_args = c.numbers("skill_args");
  s.target_walk = c.number("target_walk", s.target_walk);
  require(s.target_walk >= 0.0 && s.target_walk <= 3.0, "target_walk must be in [0, 3] m/s");
  if (c.has("target_drift")) {
    const auto v = c.numbers("target_drift");
    require(v.size() == 2 && std::abs(v[0]) <= 5.0 && std::abs(v[1]) <= 5.0, "target_drift needs north east, each within 5 m/s");
    s.target_drift = {v[0], v[1]};
  }
  s.contingency = c.text("contingency", s.contingency);
  if (c.has("intruder")) {
    s.intruder = c.numbers("intruder");
    require(s.intruder.size() == 6 && s.intruder[2] > 0.0 && std::hypot(s.intruder[3], s.intruder[4]) <= 100.0 && s.intruder[5] >= 0.0,
            "intruder needs north east altitude v_north v_east start: altitude above 0, speed up to 100 m/s, start from 0 s");
  }
  // Platform types, "name base field value ...": a built-in kind with some figures replaced.
  std::map<std::string, PlatformKind> types;
  {
    std::istringstream entries(c.text("platform_types", ""));
    std::string item;
    while (std::getline(entries, item, ',')) {
      std::istringstream in(item);
      std::string name, base;
      if (!(in >> name) || name == "none") continue;
      in >> base;
      const PlatformKind* k = platformKind(base);
      require(k != nullptr && platformKind(name) == nullptr && types.count(name) == 0,
              "platform_types entries are 'name base field value ...': a new name, then tank, apc, sam, jet or helo: '" + item + "'");
      PlatformKind t = *k;
      t.name = name;
      auto number = [&](const std::string& what, const std::string& text, double lo, double hi) {
        std::istringstream v(text);
        double x = 0.0;
        require(static_cast<bool>(v >> x) && v.eof() && x >= lo && x <= hi,
                "platform_types: " + what + " must be a number in [" + std::to_string(static_cast<long>(lo)) + ", " +
                    std::to_string(static_cast<long>(hi)) + "] in '" + item + "'");
        return x;
      };
      for (std::string field, value; in >> field;) {
        require(static_cast<bool>(in >> value), "platform_types: " + field + " needs a value in '" + item + "'");
        if (field == "speed") {
          t.max_speed = number(field, value, 0.0, 400.0);
        } else if (field == "dis") {
          std::istringstream parts(value);
          std::string part;
          std::size_t j = 0;
          for (; j < 7 && std::getline(parts, part, '.'); ++j) t.dis[j] = static_cast<int>(number("each dis field", part, 0.0, j == 2 ? 65535.0 : 255.0));
          require(j == 7 && parts.peek() == std::char_traits<char>::eof() && t.dis[0] == 1 && t.dis[1] == (t.air ? 2 : 1),
                  "platform_types: dis is kind.domain.country.category.subcategory.specific.extra, a platform (1) in its base's domain (1 land, 2 air): '" + item + "'");
        } else {
          require(false, "platform_types: unknown field '" + field + "' (speed or dis)");
        }
      }
      types[name] = t;
    }
  }
  {
    // "kind side speed north east ... [loop]"
    auto parsePlatform = [&](std::string item) {
      Platform p;
      const auto end = item.find_last_not_of(" \t\r");
      const auto word = end == std::string::npos ? end : item.find_last_of(" \t", end) + 1;
      if (end != std::string::npos && item.compare(word, end - word + 1, "loop") == 0) {
        p.loop = true;
        item.erase(word);
      }
      std::istringstream in(item);
      in >> p.kind;
      const auto custom = types.find(p.kind);
      const PlatformKind* k = custom != types.end() ? &custom->second : platformKind(p.kind);
      require(k != nullptr, "platforms: unknown kind '" + p.kind + "' (tank, apc, sam, jet, helo or a platform_types name)");
      std::vector<double> v;
      in >> p.side >> p.speed;
      for (double x = 0.0; in >> x;) v.push_back(x);
      const std::size_t dims = k->air ? 3 : 2;
      require(in.eof() && (p.side == "blue" || p.side == "red" || p.side == "neutral") && p.speed >= 0.0 &&
                  p.speed <= k->max_speed && !v.empty() && v.size() % dims == 0,
              "platforms entries are 'kind side speed north east ...' ('north east altitude ...' in the air), side blue, red or neutral, a " +
                  p.kind + " at 0 to " + std::to_string(static_cast<long>(k->max_speed)) + " m/s: '" + item + "'");
      for (std::size_t j = 0; j < v.size(); j += dims) {
        require(std::abs(v[j]) <= kMaxDistance && std::abs(v[j + 1]) <= kMaxDistance && (dims == 2 || (v[j + 2] > 0.0 && v[j + 2] <= 15000.0)),
                "platforms: route points within 100 km of home, altitudes in (0, 15000] m");
        p.route.emplace_back(v[j], v[j + 1], dims == 3 ? -v[j + 2] : 0.0);
      }
      p.p = p.route.front();
      if (p.route.size() > 1) p.heading = std::atan2(p.route[1].y() - p.route[0].y(), p.route[1].x() - p.route[0].x());
      p.type = *k;
      p.missiles = k->missiles;
      return p;
    };
    auto blank = [](const std::string& item) {
      std::istringstream in(item);
      std::string first;
      return !(in >> first) || first == "none";
    };
    std::istringstream entries(c.text("platforms", ""));
    for (std::string item; std::getline(entries, item, ',');) {
      if (!blank(item)) s.platforms.push_back(parsePlatform(item));
    }
    // Units, "formation count spacing kind side speed north east ... [loop]": a leader drives the
    // route and the others hold their places in the formation (platform.hpp).
    std::istringstream units(c.text("units", ""));
    for (std::string item; std::getline(units, item, ',');) {
      if (blank(item)) continue;
      std::istringstream in(item);
      std::string formation, rest;
      double count = 0.0, spacing = 0.0;
      in >> formation >> count >> spacing;
      std::getline(in, rest);
      require(!in.bad() && (formation == "column" || formation == "line" || formation == "wedge") && count >= 2.0 && count <= 12.0 &&
                  count == std::floor(count) && spacing >= 5.0 && spacing <= 500.0,
              "units entries are 'formation count spacing kind side speed north east ...': column, line or wedge, 2 to 12 "
              "vehicles, 5 to 500 m apart: '" + item + "'");
      const Platform lead = parsePlatform(rest);
      require(!lead.spec().air, "units are ground formations: '" + item + "'");
      const int index = static_cast<int>(s.platforms.size());
      s.platforms.push_back(lead);
      for (int k = 1; k < static_cast<int>(count); ++k) {
        Platform member = lead;
        const int rank = (k + 1) / 2;  // pairs of places, one each side
        const double side = k % 2 == 1 ? 1.0 : -1.0;
        member.slot = formation == "column" ? Vec2(-k * spacing, 0.0)
                      : formation == "line" ? Vec2(0.0, side * rank * spacing)
                                            : Vec2(-rank * spacing, side * rank * spacing);
        member.leader = index;
        member.loop = false;
        const Vec2 forward(std::cos(lead.heading), std::sin(lead.heading)), right(-forward.y(), forward.x());
        member.p.head<2>() = lead.p.head<2>() + member.slot.x() * forward + member.slot.y() * right;
        member.route = {member.p};
        s.platforms.push_back(member);
      }
    }
    require(s.platforms.size() <= 50, "platforms: at most 50");
  }
  const bool aircraft = std::any_of(s.platforms.begin(), s.platforms.end(), [](const Platform& p) { return p.spec().air; });
  s.daa_sensor = c.text("daa_sensor", s.daa_sensor);
  require(s.daa_sensor == "ideal" || s.daa_sensor == "radar", "daa_sensor must be ideal or radar");
  s.air_tracker = c.text("air_tracker", s.air_tracker);
  require(s.air_tracker == "line" || s.air_tracker == "imm", "air_tracker must be line or imm");
  require(!(c.has("daa_sensor") || c.has("well_clear") || c.has("daa_alerts") || c.has("air_tracker")) || !s.intruder.empty() || aircraft,
          "daa_sensor, air_tracker, well_clear and daa_alerts need an intruder");
  require(!(c.has("daa_fov") || c.has("daa_range")) || s.daa_sensor == "radar", "daa_fov and daa_range need daa_sensor = radar");
  if (c.has("daa_fov")) {
    const auto v = c.numbers("daa_fov");
    require(v.size() == 2 && v[0] > 0.0 && v[0] <= 180.0 && v[1] > 0.0 && v[1] <= 90.0,
            "daa_fov needs azimuth and elevation half-angles: (0, 180] and (0, 90] deg");
    s.daa_fov = {v[0], v[1]};
  }
  s.daa_range = c.number("daa_range", s.daa_range);
  require(s.daa_range > 0.0 && s.daa_range <= 20000.0, "daa_range must be in (0, 20000] m");
  if (c.has("well_clear")) {
    s.well_clear = c.numbers("well_clear");
    require((s.well_clear.size() == 2 || s.well_clear.size() == 3) && s.well_clear[0] > 0.0 && s.well_clear[1] > 0.0 &&
                (s.well_clear.size() == 2 || s.well_clear[2] >= 0.0),
            "well_clear needs horizontal and vertical distances above 0 m, and optionally a tau from 0 s");
  }
  if (const std::string alerts = c.text("daa_alerts", ""); alerts == "do365") {
    s.daa_alerts = do365Alerter();
  } else if (!alerts.empty()) {
    std::istringstream levels(alerts);
    for (std::string item; std::getline(levels, item, ',');) {
      std::istringstream in(item);
      WellClear wc;
      in >> wc.horizontal >> wc.vertical >> wc.tau >> wc.lookahead;
      const WellClear& before = s.daa_alerts.empty() ? wc : s.daa_alerts.back();
      require(!in.fail() && (in >> std::ws).eof() && wc.horizontal > 0.0 && wc.vertical > 0.0 && wc.tau >= 0.0 && wc.lookahead > 0.0 &&
                  wc.horizontal <= before.horizontal && wc.vertical <= before.vertical && wc.tau <= before.tau && wc.lookahead <= before.lookahead,
              "daa_alerts levels are 'horizontal vertical tau alert-time' in m and s, none larger than the level before: '" + item + "'");
      s.daa_alerts.push_back(wc);
    }
    require(s.daa_alerts.size() == 3, "daa_alerts needs do365, or preventive, corrective and warning levels");
  }
  {
    std::istringstream flights(c.text("utm_flights", ""));
    std::string item;
    while (std::getline(flights, item, ',')) {
      std::istringstream in(item);
      std::vector<double> v;
      double x = 0.0;
      while (in >> x) v.push_back(x);
      if (v.empty() && in.eof()) continue;
      require(in.eof() && v.size() == 8 && v[6] > 0.0 && v[6] <= 150.0 && v[7] >= 0.0,
              "utm_flights entries are 'home_n home_e survey_n0 survey_e0 survey_n1 survey_e1 altitude takeoff', altitude in (0, 150] m, takeoff >= 0 s");
      s.utm_flights.push_back({{v[0], v[1]}, {v[2], v[3], v[4], v[5]}, v[6], v[7]});
    }
  }
  s.adsb_traffic = c.text("adsb_traffic", "");
  s.adsb_drop = c.number("adsb_drop", s.adsb_drop);
  s.adsb_sigma = c.number("adsb_sigma", s.adsb_sigma);
  require(s.adsb_drop >= 0.0 && s.adsb_drop < 1.0, "adsb_drop must be in [0, 1)");
  require(s.adsb_sigma >= 0.0 && s.adsb_sigma <= 1000.0, "adsb_sigma must be in [0, 1000] m");
  if (c.has("utm_origin")) {
    const auto v = c.numbers("utm_origin");
    require(v.size() == 3 && std::abs(v[0]) < 85.0 && std::abs(v[1]) <= 180.0, "utm_origin needs lat lon alt_msl, |lat| < 85");
    s.utm_origin = {v[0], v[1], v[2]};
  }
  s.utm_deconflict = c.number("utm_deconflict", 1.0) != 0.0;
  s.utm_time_buffer = c.number("utm_time_buffer", s.utm_time_buffer);
  require(s.utm_time_buffer >= 0.0 && s.utm_time_buffer <= 300.0, "utm_time_buffer must be in [0, 300] s");
  if (c.has("utm_traffic_margin")) {
    const auto v = c.numbers("utm_traffic_margin");
    require(v.size() == 2 && v[0] > 0.0 && v[1] > 0.0, "utm_traffic_margin needs horizontal and vertical margins above 0 m");
    s.utm_traffic_margin = {v[0], v[1]};
  }
  if (c.has("contingency_weights")) s.contingency_weights = c.numbers("contingency_weights");
  s.agent_returns = indexedTimes(c, "agent_returns", "agent", Scenario::kMaxAgents - 1);
  s.agent_failures = indexedTimes(c, "agent_failures", "agent", Scenario::kMaxAgents - 1);
  s.battery_swap = c.number("battery_swap", s.battery_swap);
  require(s.battery_swap >= 0.0 && s.battery_swap <= 3600.0, "battery_swap must be in [0, 3600] s");
  s.rotor_model = c.number("rotor_model", 1.0) != 0.0;
  const double rotors_fly = s.rotor_model && s.airframe == "multirotor" ? 1.0 : 0.0;
  s.rotors = integer(c, "rotors", s.rotors, 4, 6);
  s.motor_failures = indexedTimes(c, "motor_failures", "rotor", 5);
  s.motor_fail_efficiency = c.number("motor_fail_efficiency", s.motor_fail_efficiency);
  s.motor_fdi = c.number("motor_fdi", 0.0) != 0.0;
  s.slung_mass = c.number("slung_mass", s.slung_mass);
  s.cable_length = c.number("cable_length", s.cable_length);
  s.swing_damping = c.number("swing_damping", s.swing_damping);
  s.ground_effect = c.number("ground_effect", rotors_fly) != 0.0;
  s.rotor_wakes = c.number("rotor_wakes", rotors_fly) != 0.0;
  s.wing_aero = c.number("wing_aero", 0.0) != 0.0;
  // One multirotor on a survey follows its lines. What cannot do that yet flies at one waypoint after another.
  const bool holds_lines = s.airframe == "multirotor" && s.agents == 1 && s.mission_type == "survey";
  s.trajectory = c.text("trajectory", holds_lines ? "flythrough" : "waypoints");
  {  // "north east height, ..."
    std::istringstream items(c.text("waypoints", ""));
    std::string item;
    while (std::getline(items, item, ',')) {
      Config f;
      f.set("waypoints=" + item);
      const auto v = f.numbers("waypoints");
      require(v.size() == 3 && std::abs(v[0]) <= kMaxDistance && std::abs(v[1]) <= kMaxDistance && v[2] > 0.0 && v[2] <= 1000.0,
              "waypoints entries look like 'north east height': within 100 km of home, height in (0, 1000] m");
      s.waypoints.emplace_back(v[0], v[1], -v[2]);
    }
  }
  s.mission_end = c.text("mission_end", s.mission_end);
  const std::string wind_model = c.text("wind_model", "gm");
  require(wind_model == "gm" || wind_model == "dryden", "wind_model must be gm or dryden");
  s.wind.dryden = wind_model == "dryden";
  auto bounded = [&](const std::string& key, double fallback, double lo, double hi) {
    const double val = c.number(key, fallback);
    require(val >= lo && val <= hi, key + " outside allowed range");
    return val;
  };
  require(c.number("profile_schema", 1) == 1, "unknown profile schema");
  s.profile_id = c.text("profile_id", s.profile_id);
  s.profile_source = c.text("profile_source", s.profile_source);
  s.profile_status = c.text("profile_status", s.profile_status);
  require(s.profile_status == "illustrative" || s.profile_status == "calibrated" ||
          s.profile_status == "independently_validated", "invalid profile_status");
  require(s.profile_status == "illustrative" || (!s.profile_source.empty() && s.profile_source != "illustrative"),
          "measured profiles require a source");
  RotorSpec& r = s.rotor_spec;
  r.rotors = s.rotors;
  const double aero = c.number("rotor_aero", 1.0);
  require(aero == 0.0 || aero == 1.0 || aero == 2.0, "rotor_aero must be 0 (none), 1 (blade elements) or 2 (RotorPy's rotors)");
  r.aero = rotors_fly != 0.0 && aero != 0.0;
  r.rotorpy = r.aero && aero == 2.0;
  r.climb_k = bounded("rotor_climb_k", r.climb_k, 0.0, 10.0);
  r.glide_k = bounded("rotor_glide_k", r.glide_k, 0.0, 1.0);
  require(r.rotorpy || (r.climb_k == 0.0 && r.glide_k == 0.0), "rotor_climb_k and rotor_glide_k need rotor_aero = 2");
  // What two real multirotors of this size showed (models/euroc_drag.cfg 0.159, models/px4_log_quad.cfg 0.162),
  // beside the airframe's own drag in body_cda. The simple model's 0.35 stands for both.
  if (r.aero && !c.has("drag_k")) {
    s.sensors.drag_k = 0.16;
    if (!c.has("truth_drag_k")) s.truth_sensors.drag_k = 0.16;
  }
  r.mass = bounded("mass_kg", r.mass, 0.01, 200.0);
  r.arm = bounded("arm_m", r.arm, 0.01, 5.0);
  r.rotor_radius = bounded("rotor_radius_m", r.rotor_radius, 0.005, 2.0);
  r.yaw_moment = bounded("yaw_moment", r.yaw_moment, 0.0001, 0.5);
  r.propeller.ct = bounded("rotor_ct", r.propeller.ct, 0.001, 0.1);
  r.propeller.lift = bounded("rotor_lift", r.propeller.lift, 0.05, 5.0);
  r.rotor_height = bounded("rotor_height_m", r.rotor_height * r.arm / RotorSpec{}.arm, -1.0, 1.0);
  r.body_cda *= sq(r.arm / RotorSpec{}.arm);  // the default airframe's, scaled to this one's size
  if (c.has("body_cda")) {
    const auto values = c.numbers("body_cda");
    require(values.size() == 3 && *std::min_element(values.begin(), values.end()) >= 0.0 && *std::max_element(values.begin(), values.end()) <= 10.0,
            "body_cda needs three drag areas in [0, 10] m^2: along the nose, sideways, down");
    r.body_cda = Vec3(values[0], values[1], values[2]);
  }
  if (c.has("inertia")) {
    const auto values = c.numbers("inertia");
    require(values.size() == 3, "inertia needs three principal moments");
    r.inertia = Vec3(values[0], values[1], values[2]);
    require(r.inertia.minCoeff() >= 1e-6 && r.inertia.maxCoeff() <= 1000.0 &&
            2.0 * r.inertia.maxCoeff() <= r.inertia.sum(), "nonphysical inertia");
  }
  if (c.has("cg_m")) {
    const auto values = c.numbers("cg_m");
    require(values.size() == 2, "cg_m needs two offsets");
    r.cg = Vec2(values[0], values[1]);
    require(r.cg.norm() < 0.4 * r.arm, "cg_m too far from the rotor hub");
  }
  if (c.has("battery_wh") || c.has("hover_w") || c.has("efficiency")) {
    const double wh = bounded("battery_wh", 0.0, 0.1, 1e6);
    const double power = bounded("hover_w", 0.0, 0.1, 1e6);
    s.battery_drain_hover = 100.0 * power / (3600.0 * wh * bounded("efficiency", 1.0, 0.05, 1.0));
  }
  r.merit = c.number("rotor_merit", 0.0);
  require(r.merit >= 0.0 && r.merit < 1.0, "rotor_merit must be in [0, 1)");
  require(r.merit == 0.0 || r.aero, "rotor_merit needs rotor_aero");
  if (r.merit > 0.0 && !c.has("battery_drain_speed2")) {
    // The way home is planned on what cruising costs beside a hover. Where it costs less, plan on a hover.
    RotorSpec flown = r;
    flown.drag_k = s.sensors.drag_k;
    const double cruise = std::max(1.0, s.cruise_speed);
    s.battery_drain_speed2 = s.battery_drain_hover * std::max(0.0, levelFlight(flown, cruise).power - 1.0) / sq(cruise);
  }
  WingSpec& wing = s.wing_spec;
  wing.area_per_mass = bounded("wing_area_per_mass", wing.area_per_mass, 0.001, 2.0);
  wing.cd0 = bounded("wing_cd0", wing.cd0, 0.001, 1.0);
  wing.cl_max = bounded("wing_cl_max", wing.cl_max, 0.1, 4.0);
  s.gps_blend_s = bounded("gps_blend_s", 0.0, 0.0, 10.0);
  Weather& w = s.wind.weather;
  w.enabled = integer(c, "atmosphere", 0, 0, 1) != 0;
  w.temperature = s.ambient_temp;
  w.elevation = bounded("site_elevation", 0.0, -500.0, 8000.0);
  w.sea_pressure = bounded("sea_pressure", w.sea_pressure, 80000.0, 110000.0);
  w.visibility = bounded("visibility", w.visibility, 1.0, 1e6);
  w.rain = bounded("rain_mm_h", 0.0, 0.0, 300.0);
  w.ridge = bounded("ridge_lift", 0.0, 0.0, 1.0);
  if (c.has("wind_zone")) {
    const auto v = c.numbers("wind_zone");
    require(v.size() == 6 && v[2] > 0 && v[2] <= kMaxDistance, "wind_zone needs N E radius dN dE dDown");
    w.centre = Vec2(v[0], v[1]);
    w.radius = v[2];
    w.local = Vec3(v[3], v[4], v[5]);
    require(w.local.norm() <= 30.0, "wind zone too strong");
  }
  if (c.has("scene_boxes")) {
    const auto b = c.numbers("scene_boxes");
    require(b.size() % 6 == 0 && b.size() <= 6 * 512, "expected at most 512 boxes of six NED coordinates");
    for (std::size_t i = 0; i < b.size(); i += 6) {
      Box box{Vec3(b[i], b[i+1], b[i+2]), Vec3(b[i+3], b[i+4], b[i+5])};
      require((box.lower.array() < box.upper.array()).all() && box.lower.cwiseAbs().maxCoeff() <= kMaxDistance &&
              box.upper.cwiseAbs().maxCoeff() <= kMaxDistance, "invalid scene box bounds");
      s.boxes.push_back(box);
    }
  }
  if (c.has("antennas")) {
    const auto v = c.numbers("antennas");
    require(!v.empty() && v.size() % 3 == 0 && v.size() <= 24, "antennas needs a north, an east and a height for each of up to 8");
    for (size_t i = 0; i < v.size(); i += 3) {
      require(std::abs(v[i]) <= kMaxDistance && std::abs(v[i + 1]) <= kMaxDistance && std::abs(v[i + 2]) <= 5000.0,
              "antennas must be within the map");
      s.antennas.emplace_back(v[i], v[i + 1], -v[i + 2]);
    }
  }
  s.building_clearance = c.number("building_clearance", s.building_clearance);
  require(s.building_clearance >= 0.0 && s.building_clearance <= 200.0, "building_clearance must be in [0, 200] m");
  if (c.has("buildings")) {
    // Each building is: base, top, corners, then north and east of every corner.
    const auto b = c.numbers("buildings");
    std::vector<Building> list;
    for (std::size_t i = 0; i < b.size();) {
      require(i + 3 <= b.size() && b[i + 2] >= 3.0 && b[i + 2] <= 512.0 && b[i + 2] == std::floor(b[i + 2]),
              "buildings needs a base, a top and 3 to 512 corners for each");
      Building one;
      one.base = b[i];
      one.top = b[i + 1];
      const auto corners = static_cast<std::size_t>(b[i + 2]);
      i += 3;
      require(i + 2 * corners <= b.size(), "buildings ends in the middle of a footprint");
      for (std::size_t k = 0; k < corners; ++k, i += 2) {
        require(std::abs(b[i]) <= kMaxDistance && std::abs(b[i + 1]) <= kMaxDistance, "building corners must be within 100 km of home");
        one.ring.emplace_back(b[i], b[i + 1]);
      }
      require(one.top > one.base && std::abs(one.base) <= 5000.0 && std::abs(one.top) <= 5000.0, "a building's top must be above its base");
      list.push_back(std::move(one));
      require(list.size() <= 10000, "at most 10000 buildings");
    }
    require(!s.ship, "buildings do not go with a ship");
    try {
      s.buildings = std::make_shared<const Buildings>(std::move(list));
    } catch (const std::invalid_argument& e) {
      require(false, e.what());
    }
  }
  s.gnss_specular = integer(c, "gnss_specular", 0, 0, 1) != 0;
  require(!s.gnss_specular || (s.gnss_scene_visibility && s.buildings), "gnss_specular needs gnss_scene_visibility and buildings");
  if (c.has("uwb_anchors")) {
    const auto v = c.numbers("uwb_anchors");
    require(!v.empty() && v.size() % 3 == 0 && v.size() <= 48, "uwb_anchors needs 1 to 16 north east height triples");
    for (std::size_t i = 0; i < v.size(); i += 3) {
      require(std::abs(v[i]) <= kMaxDistance && std::abs(v[i + 1]) <= kMaxDistance && std::abs(v[i + 2]) <= 5000,
              "uwb_anchors must be within the map");
      s.uwb_anchors.emplace_back(v[i], v[i + 1], -v[i + 2]);
    }
    s.uwb_sigma = bounded("uwb_sigma", s.uwb_sigma, 0.01, 10.0);
    s.uwb_survey_sigma = bounded("uwb_survey_sigma", 0.0, 0.0, 10.0);
    s.uwb_drop_prob = bounded("uwb_drop_prob", 0.0, 0.0, 1.0);
    s.uwb_nlos_bias = bounded("uwb_nlos_bias", s.uwb_nlos_bias, 0.0, 100.0);
    s.uwb_failed = integer(c, "uwb_failed", 0, 0, static_cast<int>(s.uwb_anchors.size()));
    s.uwb_fail_at = bounded("uwb_fail_at", 0.0, 0.0, s.duration);
    require(!c.has("uwb_fail_at") || s.uwb_failed > 0, "uwb_fail_at needs a failed anchor number");
  }
  if (c.has("moving_roof")) {
    const auto v = c.numbers("moving_roof");
    require(s.camera_flight && v.size() == 6 && std::abs(v[0]) <= kMaxDistance && std::abs(v[1]) <= kMaxDistance &&
                std::hypot(v[2], v[3]) <= 100.0 && v[4] > 0 && v[4] <= 100.0 && v[5] > 0 && v[5] <= 100.0,
            "moving_roof needs camera_flight and north east vn ve length width (m, m/s)");
    std::copy(v.begin(), v.end(), s.moving_roof.begin());
  }
  s.reject_moving = integer(c, "reject_moving", 0, 0, 1) != 0;
  require(!s.reject_moving || s.camera_flight, "reject_moving needs camera_flight");
  s.safe_landing = integer(c, "safe_landing", 0, 0, 1) != 0;
  s.ground_cover = parseCover(c.text("ground_cover", ""));
  s.scene_vision = integer(c, "scene_vision", 0, 0, 1) != 0;
  s.light = bounded("light", 1.0, 0.0, 1.0);

  require(s.duration > 0.0 && s.duration <= 14400.0, "duration must be in (0, 14400] s");
  // The trajectory is solved from stop to stop, in a time that grows with the cube of the length: 10 km takes a second.
  if (s.trajectory == "minsnap") {
    double longest = s.waypoints.empty() ? std::abs(s.survey[2] - s.survey[0]) : 0.0;  // lanes run north to south
    for (std::size_t i = 1; i < s.waypoints.size(); ++i) longest = std::max(longest, static_cast<double>((s.waypoints[i] - s.waypoints[i - 1]).norm()));
    require(longest <= 10000.0, "trajectory = minsnap takes lanes and legs of at most 10 km");
  }

  // A key that does nothing without another is refused, so that nobody studies a setting that is not in force.
  const auto need = [&](bool on, const char* owner, std::initializer_list<const char*> keys) {
    for (const char* key : keys) {
      const std::string value = c.text(key, "");
      require(on || value.find_first_not_of(" 0.") == std::string::npos, std::string(key) + " needs " + owner + " = 1");
    }
  };
  need(!s.uwb_anchors.empty(), "uwb_anchors", {"uwb_sigma", "uwb_survey_sigma", "uwb_drop_prob", "uwb_nlos_bias", "uwb_failed", "uwb_fail_at"});
  need(s.gnss_scene_visibility, "gnss_scene_visibility", {"gnss_reacquire", "gnss_reflection_prob", "gnss_reflection_bias"});
  need(s.gnss_pseudorange, "gnss_pseudorange", {"sat_faults", "gnss_jamming"});
  need(s.airspeed, "airspeed", {"airspeed_faults"});
  need(s.ship, "ship", {"ship_turn_rate", "deck_broadcast_drop", "deck_glare_prob"});
  need(s.onboard_map || s.lidar_odometry, "onboard_map or lidar_odometry", {"lidar_motion_comp", "lidar_rings", "lidar_columns"});

  require(s.altitude >= 5.0, "altitude must be at least 5 m");
  if (s.safety_monitor) {
    double lowest = s.altitude;
    for (const Vec3& w : s.waypoints) lowest = std::min(lowest, -w.z());
    for (const auto& f : s.utm_flights) lowest = std::min(lowest, f.altitude);
    require(lowest >= kLowestPlan, "altitude and waypoint heights must be at least 8.5 m with the safety monitor on");
  }
  require(s.cruise_speed > 0.0 && s.cruise_speed <= 70.0, "cruise_speed must be in (0, 70] m/s");
  require(s.survey_spacing > 0.0, "survey_spacing must be positive");
  require(s.survey_passes == 1 || (s.skill.empty() && s.mission_type == "survey" && s.agents > 1 &&
              (1 + std::abs(s.survey[1] - s.survey[3]) / s.survey_spacing) * s.survey_passes <= 256),
          "repeated passes need a lane survey team and at most 256 lanes");
  for (const double v : s.survey) require(std::abs(v) <= kMaxDistance, "survey corners must be within 100 km of home");
  require(std::abs(s.survey[0] - s.survey[2]) <= 1000.0 * s.survey_spacing && std::abs(s.survey[1] - s.survey[3]) <= 1000.0 * s.survey_spacing,
          "survey_spacing is too small for the survey: at most 1000 rows");
  require(std::abs(s.home[0]) <= kMaxDistance && std::abs(s.home[1]) <= kMaxDistance, "home must be within 100 km of the origin");
  require(s.fence_radius <= kMaxDistance, "fence_radius must be at most 100 km");
  require(s.battery_drain_hover >= 0.0 && s.battery_drain_speed2 >= 0.0, "battery drains must not be negative");
  require(s.battery_reserve >= 0.0 && s.battery_reserve <= 100.0 && s.battery_critical >= 0.0,
          "battery_reserve and battery_critical must be in [0, 100]");
  for (const auto& [key, field] : kSensorKeys) require(s.sensors.*field >= 0.0, std::string(key) + " must not be negative");
  require(s.sensors.vo_bias_tau > 0.0, "vo_bias_tau must be positive");
  require(s.rotors == 4 || s.rotors == 6, "rotors must be 4 or 6");
  require(s.motor_failures.empty() || (s.rotor_model && s.airframe == "multirotor" && s.agents == 1),
          "motor_failures need rotor_model on a single multirotor");
  for (const auto& [rotor, at] : s.motor_failures) {
    require(rotor < s.rotors && at >= 0.0, "motor_failures entries need an existing rotor and t >= 0");
  }
  require(s.motor_fail_efficiency >= 0.0 && s.motor_fail_efficiency < 1.0, "motor_fail_efficiency must be in [0, 1)");
  require(s.slung_mass >= 0.0 && s.slung_mass <= 5.0, "slung_mass must be in [0, 5] kg");
  require(s.cable_length >= 0.5 && s.cable_length <= 30.0, "cable_length must be in [0.5, 30] m");
  require(s.swing_damping >= 0.0 && s.swing_damping <= 2.0, "swing_damping must be in [0, 2]");
  require(s.slung_mass == 0.0 || (s.rotor_model && s.airframe == "multirotor" && s.agents == 1 && !s.ship),
          "slung_mass needs rotor_model on a single multirotor flying from a pad");
  require(!s.motor_fdi || (s.rotor_model && s.airframe == "multirotor" && s.agents == 1), "motor_fdi needs rotor_model on a single multirotor");
  require(s.trajectory == "waypoints" || s.trajectory == "minsnap" || s.trajectory == "flythrough", "trajectory must be waypoints, minsnap or flythrough");
  require(s.trajectory != "flythrough" || (s.airframe == "multirotor" && s.agents == 1 && s.mission_type == "survey"), "trajectory = flythrough is for a single multirotor flying a survey");
  require(s.mission_end == "rtl" || s.mission_end == "land" || s.mission_end == "hold", "mission_end must be rtl, land or hold");
  require((s.waypoints.empty() && s.mission_end == "rtl") ||
              (s.agents == 1 && s.mission_type == "survey" && s.skill.empty() && s.trajectory != "minsnap" && !s.ship),
          "waypoints and mission_end are for a single vehicle flying legs from a pad: no swarm, track mission, skill, minsnap or ship");
  require(s.trajectory != "minsnap" || s.airframe == "multirotor", "a minsnap trajectory is for a multirotor");
  require(!s.wing_aero || s.airframe != "multirotor", "wing_aero needs a vtol or tailsitter airframe");
  for (const auto& [agent, at] : s.agent_returns) {
    require(agent < s.agents && at >= 0.0, "agent_returns entries need an existing agent and t >= 0");
  }
  for (const auto& [agent, at] : s.agent_failures) {
    require(agent < s.agents && at >= 0.0, "agent_failures entries need an existing agent and t >= 0");
  }
  require(s.battery_swap == 0.0 || (s.agents > 1 && s.mission_type == "survey" && s.skill.empty() && !s.ship), "battery_swap is for a team flying survey lanes from pads");
  require(s.fence_radius > 0.0, "fence_radius must be positive");
  require(!s.safe_landing || (!s.ship && std::all_of(s.airframes.begin(), s.airframes.end(), [](const std::string& a) { return a == "multirotor"; }) &&
                              (s.airframe == "multirotor" || !s.airframes.empty())),
          "safe_landing is for multirotors over land");
  require(s.battery_start > 0.0 && s.battery_start <= 100.0, "battery_start must be in (0, 100]");
  require(s.battery_critical < s.battery_reserve, "battery_critical must be below battery_reserve");
  require(s.link_timeout > 0.0, "link_timeout must be positive");
  require(s.nav_sigma_max > 0.0, "nav_sigma_max must be positive");
  require(s.filter == "eskf" || s.filter == "ieskf" || s.filter == "ukf" || s.filter == "iekf",
          "filter must be eskf, ieskf, ukf or iekf");
  require(s.gyro_stuck_axis >= 0 && s.gyro_stuck_axis <= 2, "gyro_stuck_axis must be 0, 1 or 2");
  require(s.sensors.vo_rate >= 2.0 && s.sensors.vo_rate <= s.sensors.imu_rate, "vo_rate must be from 2 Hz to imu_rate");
  require(s.sensors.vo_delay >= 0.0 && s.sensors.vo_delay <= 0.3, "vo_delay must be in [0, 0.3] s");
  require(s.terrain_amplitude >= 0.0 && s.terrain_amplitude <= 30.0, "terrain_amplitude must be in [0, 30] m");
  require(s.map_change >= 0.0 && s.map_change <= 1.0, "map_change must be in [0, 1]");
  require(s.airspeed_fault_scale >= 0.0 && s.airspeed_fault_scale <= 2.0, "airspeed_fault_scale must be in [0, 2]");
  require(s.sensors.flow_max_range > s.sensors.flow_min_range, "flow_max_range must exceed flow_min_range");
  for (const double range : {s.sensors.lidar_range, s.truth_sensors.lidar_range}) {
    require(range > 0.0 && range <= 10000.0, "lidar_range and truth_lidar_range must be in (0, 10000] m");
  }
  for (const SensorSpec& lidar : {s.sensors, s.truth_sensors}) {
    require(lidar.lidar_mount_error >= 0.0 && lidar.lidar_mount_error <= 10.0, "lidar_mount_error must be in [0, 10] degrees");
  }
  require(!s.lidar_odometry || s.sensors.lidar_sigma > 0.0, "lidar_odometry needs a lidar_sigma above 0");
  for (const SensorSpec& map : {s.sensors, s.truth_sensors}) {
    require(map.terrain_map_error >= 0.0 && map.terrain_map_error <= 100.0, "terrain_map_error must be in [0, 100] m");
    require(map.terrain_map_length >= 10.0 && map.terrain_map_length <= 100000.0, "terrain_map_length must be in [10, 100000] m");
    require(map.terrain_map_cell >= 0.0 && map.terrain_map_cell <= 1000.0, "terrain_map_cell must be in [0, 1000] m");
    require(map.terrain_map_shift >= 0.0 && map.terrain_map_shift <= 500.0, "terrain_map_shift must be in [0, 500] m");
  }
  // The filter learns what the map has wrong as a height error, and needs one stated to have room for what the posts miss.
  require(s.sensors.terrain_map_cell == 0.0 || s.sensors.terrain_map_error > 0.0, "terrain_map_cell needs a terrain_map_error above 0: a map with gaps has a height error too");
  require(!s.gnss_tight || !s.terrain_nav || s.sensors.terrain_map_error == 0.0, "terrain_nav cannot learn a terrain_map_error together with gnss_tight");
  for (const SensorSpec& radar : {s.sensors, s.truth_sensors}) {
    require(radar.radar_rate >= 1.0 && radar.radar_rate <= radar.imu_rate, "radar_rate must be from 1 Hz to imu_rate");
    require(radar.radar_range > 1.0 && radar.radar_range <= 1000.0, "radar_range must be in (1, 1000] m");
    require(radar.radar_sigma > 0.0 && radar.radar_sigma <= 5.0, "radar_sigma must be in (0, 5] m/s");
    require(radar.radar_angle_sigma >= 0.0 && radar.radar_angle_sigma <= 20.0, "radar_angle_sigma must be in [0, 20] degrees");
    require(radar.radar_mount_error >= 0.0 && radar.radar_mount_error <= 10.0, "radar_mount_error must be in [0, 10] degrees");
  }
  // shortcut: flow, radar and lidar raycast against the terrain only; add the deck and sea if a ship scenario needs them.
  require(!s.ship || (!s.optical_flow && !s.radar_velocity && !s.lidar && !s.onboard_map && !s.lidar_odometry), "optical_flow, radar_velocity, lidar, onboard_map and lidar_odometry see terrain, not a ship's deck or the sea");
  require(!s.onboard_map || s.airframe == "multirotor", "onboard_map needs a multirotor: a wing cannot stop for what it has just seen");
  require(s.landing_target.empty() || s.landing_target == "irlock" || s.landing_target == "apriltag",
          "landing_target must be irlock or apriltag");
  for (const SensorSpec& camera : {s.sensors, s.truth_sensors}) {
    require(camera.target_rate > 0.0 && camera.target_rate <= 100.0, "target_rate must be in (0, 100] Hz");
    require(camera.target_latency >= 0.0 && camera.target_latency <= 0.2, "target_latency must be in [0, 0.2] s");
    require(camera.target_fov > 5.0 && camera.target_fov < 170.0, "target_fov must be in (5, 170) degrees");
    require(camera.target_range > 0.0 && camera.target_range <= 200.0, "target_range must be in (0, 200] m");
    require(camera.target_noise >= 0.0 && camera.target_noise <= 5.0, "target_noise must be in [0, 5] degrees");
    require(camera.target_detect > 0.0 && camera.target_detect <= 1.0, "target_detect must be in (0, 1]");
  }
  if (!s.skill.empty()) {
    try {
      api::makeSkill(s.skill, s.skill_args);  // built only to check the name and its arguments
    } catch (const std::invalid_argument& e) {
      require(false, e.what());
    }
    require(s.agents == 1 && s.mission_type == "survey", "a skill flies a single-vehicle mission");
  }
  require(s.ship_speed >= 0.0 && s.ship_speed <= 15.0, "ship_speed must be in [0, 15] m/s");
  require(s.sea_state >= 0.0 && s.sea_state <= 6.0, "sea_state must be in [0, 6]");
  require(s.elevation_grid.empty() || (!s.ship && s.terrain_amplitude == 0.0), "choose one surface model");
  require(!s.terrain_follow || !s.ship, "terrain_follow needs land under the flight");
  require(!s.terrain_follow || s.trajectory != "minsnap", "a minsnap trajectory does not slow down for terrain_follow");
  require(!s.ship || (s.terrain_amplitude == 0.0 && s.agents == 1), "a ship scenario is a single vehicle at sea (no terrain)");
  require(s.wind.speed >= 0.0 && s.wind.speed <= 15.0, "wind_speed must be in [0, 15] m/s");
  require(s.airframe == "multirotor" || s.airframe == "vtol" || s.airframe == "tailsitter",
          "airframe must be multirotor, vtol or tailsitter");
  require(s.jam_cost >= 0.0 && s.jam_cost <= 100.0, "jam_cost must be in [0, 100]");
  require(s.coop_range > 0.0 && s.coop_sigma > 0.0, "coop_range and coop_sigma must be positive");
  require(s.avoid_radius > 0.0 && s.avoid_radius <= 100.0, "avoid_radius must be in (0, 100] m");
  require(s.mission_type == "survey" || s.mission_type == "track" || s.mission_type == "formation", "mission_type must be survey, track or formation");
  if (s.mission_type == "formation") {
    FormationSpec& f = s.formation;
    f.shape = c.text("formation", f.shape);
    f.spacing = c.number("formation_spacing", f.spacing);
    f.speed = c.number("formation_speed", 0.75 * s.cruise_speed);
    require(f.shape == "wedge" || f.shape == "line" || f.shape == "column" || f.shape == "circle", "formation must be wedge, line, column or circle");
    require(f.spacing >= 20.0 && f.spacing <= 500.0, "formation_spacing must be in [20, 500] m: closer, and collision avoidance pulls it apart");
    require(f.speed > 0.0 && f.speed <= 0.9 * s.cruise_speed, "formation_speed must leave a tenth of cruise_speed to catch up with");
    std::istringstream points(c.text("formation_route", ""));
    for (std::string point; std::getline(points, point, ',');) {
      Config one;
      one.set("formation_route=" + point);
      const auto v = one.numbers("formation_route");
      require(v.size() == 2 && std::abs(v[0]) <= kMaxDistance && std::abs(v[1]) <= kMaxDistance, "formation_route points are 'north east', within 100 km");
      f.route.emplace_back(v[0], v[1]);
    }
    require(f.route.size() >= 2, "formation_route needs two points or more, 'north east, north east, ...'");
    for (std::size_t i = 1; i < f.route.size(); ++i) require((f.route[i] - f.route[i - 1]).norm() >= 50.0, "formation_route points must be 50 m apart or more");
    require(s.agents > 1 && s.skill.empty() && !s.ship && s.no_fly_zones.empty() && !s.buildings && !s.onboard_map &&
                std::all_of(s.airframes.begin(), s.airframes.end(), [](const std::string& a) { return a == "multirotor"; }) && (s.airframe == "multirotor" || !s.airframes.empty()),
            "a formation is for a team of multirotors over open ground: no zones or buildings in its way");
  } else {
    for (const char* key : {"formation", "formation_spacing", "formation_speed", "formation_route"}) require(!c.has(key), std::string(key) + " needs mission_type = formation");
  }
  const auto vehicles = std::count_if(s.platforms.begin(), s.platforms.end(), [](const Platform& p) { return p.tracked(); });
  require(s.platforms.empty() || s.agents >= 2, "platforms need a swarm (agents >= 2)");
  require(s.ground_targets == 0 || vehicles == 0, "use ground_targets or non-blue ground platforms, not both");
  require(s.mission_type != "track" || s.ground_targets > 0 || vehicles > 0, "a track mission needs ground_targets or non-blue ground platforms");
  require(s.mission_type != "track" || vehicles <= 6, "a track mission follows at most 6 ground vehicles");
  require(s.target_speed >= 0.0 && s.target_speed <= 20.0, "target_speed must be in [0, 20] m/s");
  require(s.tasking == "eig" || s.tasking == "nearest", "tasking must be eig or nearest");
  require(s.association == "gnn" || s.association == "jpda", "association must be gnn or jpda");
  require(s.road_spacing == 0.0 || (s.road_spacing >= 20.0 && s.road_spacing <= 5000.0), "road_spacing must be 0 or in [20, 5000] m");
  require(s.contingency == "rules" || s.contingency == "learned" || s.contingency == "shielded" || s.contingency == "external",
          "contingency must be rules, learned, shielded or external");
  require((s.contingency != "learned" && s.contingency != "shielded") || s.contingency_weights.size() == 6,
          "a learned contingency policy needs six contingency_weights");
  require(s.agents >= 1 && s.agents <= Scenario::kMaxAgents, "agents must be in [1, 100]");
  require(s.agents <= Scenario::kMaxWings || (s.airframes.empty() ? s.airframe == "multirotor"
                                                                  : std::all_of(s.airframes.begin(), s.airframes.end(), [](const std::string& a) { return a == "multirotor"; })),
          "more than 8 drones must all be multirotors: each wing needs a survey height of its own");
  require(s.lane_length == 0.0 || (s.lane_length >= 30.0 && s.agents > 1), "lane_length is for a team, and at least 30 m");
  require(s.sar_targets >= 0 && s.sar_targets <= 100, "sar_targets must be in [0, 100]");
  require(s.camera_fov > 10.0 && s.camera_fov < 170.0, "camera_fov must be in (10, 170) degrees");
  require(s.camera == "nadir" || s.camera == "gimbal", "camera must be nadir or gimbal");
  require(s.camera == "nadir" || (s.mission_type == "track" && s.agents >= 2), "camera = gimbal points at tracks: a swarm track mission");
  require(s.camera_range > 0.0 && s.camera_range <= 20000.0, "camera_range must be in (0, 20000] m");
  require(s.threats == "none" || s.threats == "known" || s.threats == "emitters", "threats must be none, known or emitters");
  require(s.threats == "none" || s.agents >= 2, "threats = known or emitters is for a swarm (agents >= 2)");
  require(s.threats != "emitters" || !s.sam_radar.empty(), "threats = emitters needs radars to hear: set sam_radar");
  require(s.esm_sigma > 0.0 && s.esm_sigma <= 45.0 && s.esm_range > 0.0 && s.esm_range <= 100000.0,
          "esm_sigma must be in (0, 45] degrees and esm_range in (0, 100000] m");
  require(s.sam_radar.empty() || (s.sam_radar.size() == 2 && s.sam_radar[0] > 0.0 && s.sam_radar[0] <= 100000.0 && s.sam_radar[1] >= 0.5 && s.sam_radar[1] <= 60.0),
          "sam_radar is 'range scan': a range in (0, 100000] m and a turn of 0.5 to 60 s");
  require(s.sam_radar.empty() || std::any_of(s.platforms.begin(), s.platforms.end(), [](const Platform& p) { return p.side == "red" && p.spec().radar_range > 0.0; }),
          "sam_radar needs a red air defence among the platforms");
  require(s.sam_blink.empty() || (s.sam_blink.size() == 2 && s.sam_blink[0] > 0.0 && s.sam_blink[1] > 0.0), "sam_blink is 'on off', both in seconds");
  require(s.sam_cue >= 0.0 && s.sam_cue <= 100000.0, "sam_cue must be in [0, 100000] m");
  require(s.sam_radar.empty() ? s.sam_blink.empty() && s.sam_cue == 0.0 : s.sam_blink.empty() || s.sam_cue == 0.0,
          "sam_blink or sam_cue, not both, switches the radars of sam_radar");
  require(s.threat_margin >= 0.0 && s.threat_margin <= 5000.0, "threat_margin must be in [0, 5000] m");
  require(s.detect_prob > 0.0 && s.detect_prob <= 1.0, "detect_prob must be in (0, 1]");
  require(s.comm_drop >= 0.0 && s.comm_drop < 1.0, "comm_drop must be in [0, 1)");
  require(s.comm_latency >= 0.0 && s.comm_latency <= 10.0, "comm_latency must be in [0, 10] s");
  require(s.comm_bandwidth == 0.0 || (s.comm_bandwidth >= 1.0 && s.comm_bandwidth <= 100.0),
          "comm_bandwidth must be 0 (unlimited) or in [1, 100] messages per second");
  // The relay finds its teammates by their position beacons and passes on their claims.
  require(!s.relay_hold || (s.comm_relay && s.collision_avoidance), "relay_hold needs comm_relay and collision_avoidance");
  require(s.wing_speed >= 14.0 && s.wing_speed <= 300.0, "wing_speed must be in [14, 300] m/s");
  require(s.wing_bank >= 20.0 && s.wing_bank <= 70.0, "wing_bank must be in [20, 70] degrees");
  require(s.wing_accel >= 0.5 && s.wing_accel <= 10.0, "wing_accel must be in [0.5, 10] m/s^2");
  return s;
}

}  // namespace kestrel
