#pragma once

// A small MAVLink v2 codec (https://mavlink.io/en/guide/serialization.html), hand-written for
// the handful of messages the PX4 simulator protocol and a ground station need. Each message
// lists its fields in wire order (by type size, extensions last); one generic writer and one
// reader do the rest. Checked byte for byte against pymavlink in tools/tests/test_mavlink.py.

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <functional>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

#include "kestrel/math.hpp"

namespace kestrel::mavlink {

constexpr std::uint8_t kStx = 0xFD;  // v2 start byte; v1 frames (0xFE) are not read

// CRC-16/MCRF4XX, the "X.25" checksum MAVLink uses (no final XOR).
std::uint16_t crcX25(const std::uint8_t* data, std::size_t size, std::uint16_t crc = 0xFFFF);
// The message's CRC_EXTRA (a hash of its definition), or -1 for a message this codec does not know.
int crcExtra(std::uint32_t msgid);

struct Frame {
  std::uint8_t seq = 0, sysid = 0, compid = 0;
  std::uint32_t msgid = 0;
  std::vector<std::uint8_t> payload;  // as received: trailing zeros may be cut
  std::vector<std::uint8_t> wire;     // the whole frame as received if it was signed, else empty
};

// MAVLink 2 message signing (https://mavlink.io/en/guide/message_signing.html). A signed frame
// carries 13 more bytes after the CRC: link ID, a 48-bit timestamp (10 us units since
// 2015-01-01 00:00 UTC) and the first 48 bits of SHA-256(key + frame + link ID + timestamp).
// It authenticates the sender; it does not encrypt.
struct Signing {
  std::array<std::uint8_t, 32> key{};
  std::uint8_t link_id = 0;
  std::uint64_t timestamp = 0;  // the newest sent or accepted; raise it to the clock (signingTime) as time passes
  std::map<std::uint32_t, std::uint64_t> streams;  // sysid << 16 | compid << 8 | link ID -> last timestamp accepted

  // Why a frame must be refused when signing is required ("unsigned", "bad signature", "replay"),
  // or nullptr if it is accepted. Accepting it records its stream's timestamp, as encode does for
  // what we send. A timestamp no newer than its stream's last (our own frames reflected back
  // included), or, for a new stream, over a minute behind ours, is a replay.
  // The spec lets unsigned RADIO_STATUS through; this codec does not read that message.
  const char* check(const Frame& frame);
};
std::uint64_t signingTime();  // now, in signing timestamp units, from the system clock
std::array<std::uint8_t, 32> readSigningKey(const std::string& path);  // a file with the key as 64 hex digits

// One v2 frame; trailing zero bytes of the payload are cut, as the spec asks. Signed when
// `signing` is given, with its timestamp advanced by one.
std::vector<std::uint8_t> encode(const Frame& frame, Signing* signing = nullptr);

// Stream parser. Skips bytes until a start byte, and drops a frame (resyncing one byte on) whose
// CRC is wrong, whose message it does not know (no CRC_EXTRA to check it with) or whose
// incompatibility flags it does not support. A signed frame is read; Signing::check verifies it.
class Parser {
 public:
  static constexpr std::size_t kMaxBuffer = 65536;
  void feed(const std::uint8_t* data, std::size_t size);
  std::optional<Frame> next();  // the next good frame in what was fed, if a whole one is there
  void clear() { buf_.clear(); }  // drop a partial frame, e.g. before a datagram from another sender
  std::size_t dropped() const { return dropped_; }

 private:
  std::vector<std::uint8_t> buf_;
  std::size_t dropped_ = 0;
};

// Little-endian field writer and reader. The reader gives zero past the end of a cut payload.
struct Writer {
  std::vector<std::uint8_t> out;
  template <class... T>
  void operator()(const T&... v) { (put(v), ...); }
  template <class T, std::size_t N>
  void put(const std::array<T, N>& a) { for (const T& x : a) put(x); }
  template <class T, std::enable_if_t<std::is_arithmetic_v<T>, int> = 0>
  void put(T v) {
    using U = std::conditional_t<sizeof(T) == 8, std::uint64_t, std::conditional_t<sizeof(T) == 4, std::uint32_t,
                                 std::conditional_t<sizeof(T) == 2, std::uint16_t, std::uint8_t>>>;
    U u;
    std::memcpy(&u, &v, sizeof(T));
    for (std::size_t i = 0; i < sizeof(T); ++i) out.push_back(static_cast<std::uint8_t>(u >> (8 * i)));
  }
};

struct Reader {
  const std::vector<std::uint8_t>& in;
  std::size_t pos = 0;
  template <class... T>
  void operator()(T&... v) { (get(v), ...); }
  template <class T, std::size_t N>
  void get(std::array<T, N>& a) { for (T& x : a) get(x); }
  template <class T, std::enable_if_t<std::is_arithmetic_v<T>, int> = 0>
  void get(T& v) {
    std::uint64_t u = 0;
    for (std::size_t i = 0; i < sizeof(T); ++i, ++pos) {
      if (pos < in.size()) u |= std::uint64_t(in[pos]) << (8 * i);
    }
    using U = std::conditional_t<sizeof(T) == 8, std::uint64_t, std::conditional_t<sizeof(T) == 4, std::uint32_t,
                                 std::conditional_t<sizeof(T) == 2, std::uint16_t, std::uint8_t>>>;
    const U narrow = static_cast<U>(u);
    std::memcpy(&v, &narrow, sizeof(T));
  }
};

struct Heartbeat {
  static constexpr std::uint32_t kId = 0;
  std::uint32_t custom_mode = 0;
  std::uint8_t type = 0, autopilot = 0, base_mode = 0, system_status = 0, mavlink_version = 3;
  template <class F> void fields(F& f) { f(custom_mode, type, autopilot, base_mode, system_status, mavlink_version); }
};

struct Attitude {
  static constexpr std::uint32_t kId = 30;
  std::uint32_t time_boot_ms = 0;
  float roll = 0, pitch = 0, yaw = 0, rollspeed = 0, pitchspeed = 0, yawspeed = 0;
  template <class F> void fields(F& f) { f(time_boot_ms, roll, pitch, yaw, rollspeed, pitchspeed, yawspeed); }
};

// A precision-landing camera's sighting: bearing in the image, and for a fiducial its position.
struct LandingTarget {
  static constexpr std::uint32_t kId = 149;
  std::uint64_t time_usec = 0;
  float angle_x = 0, angle_y = 0, distance = 0, size_x = 0, size_y = 0;  // rad, m, rad
  std::uint8_t target_num = 0, frame = 12;                               // MAV_FRAME_BODY_FRD
  float x = 0, y = 0, z = 0;                                              // extensions: m, in `frame`
  std::array<float, 4> q{1, 0, 0, 0};
  std::uint8_t type = 0, position_valid = 0;  // LANDING_TARGET_TYPE: 0 light beacon, 2 vision fiducial
  template <class F> void fields(F& f) {
    f(time_usec, angle_x, angle_y, distance, size_x, size_y, target_num, frame, x, y, z, q, type, position_valid);
  }
};

struct GlobalPositionInt {
  static constexpr std::uint32_t kId = 33;
  std::uint32_t time_boot_ms = 0;
  std::int32_t lat = 0, lon = 0, alt = 0, relative_alt = 0;  // degE7, mm
  std::int16_t vx = 0, vy = 0, vz = 0;                       // cm/s, NED
  std::uint16_t hdg = 0;                                     // cdeg
  template <class F> void fields(F& f) { f(time_boot_ms, lat, lon, alt, relative_alt, vx, vy, vz, hdg); }
};

struct HilActuatorControls {
  static constexpr std::uint32_t kId = 93;
  std::uint64_t time_usec = 0, flags = 0;
  std::array<float, 16> controls{};
  std::uint8_t mode = 0;  // MAV_MODE_FLAG; 128 = armed
  template <class F> void fields(F& f) { f(time_usec, flags, controls, mode); }
};

struct HilSensor {
  static constexpr std::uint32_t kId = 107;
  std::uint64_t time_usec = 0;
  float xacc = 0, yacc = 0, zacc = 0;     // m/s^2, body FRD, specific force
  float xgyro = 0, ygyro = 0, zgyro = 0;  // rad/s
  float xmag = 0, ymag = 0, zmag = 0;     // gauss
  float abs_pressure = 0, diff_pressure = 0;  // hPa
  float pressure_alt = 0, temperature = 0;    // m, deg C
  std::uint32_t fields_updated = 0;
  std::uint8_t id = 0;  // extension
  template <class F> void fields(F& f) {
    f(time_usec, xacc, yacc, zacc, xgyro, ygyro, zgyro, xmag, ymag, zmag, abs_pressure, diff_pressure, pressure_alt,
      temperature, fields_updated, id);
  }
};

struct HilGps {
  static constexpr std::uint32_t kId = 113;
  std::uint64_t time_usec = 0;
  std::int32_t lat = 0, lon = 0, alt = 0;      // degE7, mm MSL
  std::uint16_t eph = 0, epv = 0, vel = 0;     // cm, cm, cm/s
  std::int16_t vn = 0, ve = 0, vd = 0;         // cm/s
  std::uint16_t cog = 65535;                   // cdeg, 65535 unknown
  std::uint8_t fix_type = 0, satellites_visible = 0;
  std::uint8_t id = 0;     // extension
  std::uint16_t yaw = 0;   // extension, cdeg, 0 unknown
  template <class F> void fields(F& f) {
    f(time_usec, lat, lon, alt, eph, epv, vel, vn, ve, vd, cog, fix_type, satellites_visible, id, yaw);
  }
};

struct HilStateQuaternion {
  static constexpr std::uint32_t kId = 115;
  std::uint64_t time_usec = 0;
  std::array<float, 4> attitude_quaternion{1, 0, 0, 0};  // w x y z, body FRD to NED
  float rollspeed = 0, pitchspeed = 0, yawspeed = 0;
  std::int32_t lat = 0, lon = 0, alt = 0;
  std::int16_t vx = 0, vy = 0, vz = 0;
  std::uint16_t ind_airspeed = 0, true_airspeed = 0;
  std::int16_t xacc = 0, yacc = 0, zacc = 0;  // mG
  template <class F> void fields(F& f) {
    f(time_usec, attitude_quaternion, rollspeed, pitchspeed, yawspeed, lat, lon, alt, vx, vy, vz, ind_airspeed,
      true_airspeed, xacc, yacc, zacc);
  }
};

struct SysStatus {
  static constexpr std::uint32_t kId = 1;
  std::uint32_t sensors_present = 0, sensors_enabled = 0, sensors_health = 0;  // MAV_SYS_STATUS_SENSOR bits
  std::uint16_t load = 0, voltage_battery = 65535;  // permille, mV (65535: not sent)
  std::int16_t current_battery = -1;               // cA (-1: not measured)
  std::uint16_t drop_rate_comm = 0, errors_comm = 0, errors_count1 = 0, errors_count2 = 0, errors_count3 = 0, errors_count4 = 0;
  std::int8_t battery_remaining = -1;  // %
  template <class F> void fields(F& f) {
    f(sensors_present, sensors_enabled, sensors_health, load, voltage_battery, current_battery, drop_rate_comm, errors_comm,
      errors_count1, errors_count2, errors_count3, errors_count4, battery_remaining);
  }
};

// The mission protocol (https://mavlink.io/en/services/mission.html). mission_type 0 is the
// flight plan; 1 and 2 are the geofence and rally points.
struct MissionRequestList {
  static constexpr std::uint32_t kId = 43;
  std::uint8_t target_system = 0, target_component = 0, mission_type = 0;
  template <class F> void fields(F& f) { f(target_system, target_component, mission_type); }
};

struct MissionCount {
  static constexpr std::uint32_t kId = 44;
  std::uint16_t count = 0;
  std::uint8_t target_system = 0, target_component = 0, mission_type = 0;
  template <class F> void fields(F& f) { f(count, target_system, target_component, mission_type); }
};

struct MissionClearAll {
  static constexpr std::uint32_t kId = 45;
  std::uint8_t target_system = 0, target_component = 0, mission_type = 0;
  template <class F> void fields(F& f) { f(target_system, target_component, mission_type); }
};

struct MissionAck {
  static constexpr std::uint32_t kId = 47;
  std::uint8_t target_system = 0, target_component = 0, type = 0, mission_type = 0;  // type: MAV_MISSION_RESULT
  template <class F> void fields(F& f) { f(target_system, target_component, type, mission_type); }
};

struct MissionRequestInt {
  static constexpr std::uint32_t kId = 51;
  std::uint16_t seq = 0;
  std::uint8_t target_system = 0, target_component = 0, mission_type = 0;
  template <class F> void fields(F& f) { f(seq, target_system, target_component, mission_type); }
};

struct MissionItemInt {
  static constexpr std::uint32_t kId = 73;
  float param1 = 0, param2 = 0, param3 = 0, param4 = 0;
  std::int32_t x = 0, y = 0;  // degE7
  float z = 0;                // m, in `frame`
  std::uint16_t seq = 0, command = 0;
  std::uint8_t target_system = 0, target_component = 0, frame = 0, current = 0, autocontinue = 1, mission_type = 0;
  template <class F> void fields(F& f) {
    f(param1, param2, param3, param4, x, y, z, seq, command, target_system, target_component, frame, current, autocontinue,
      mission_type);
  }
};

struct CommandLong {
  static constexpr std::uint32_t kId = 76;
  float param1 = 0, param2 = 0, param3 = 0, param4 = 0, param5 = 0, param6 = 0, param7 = 0;
  std::uint16_t command = 0;
  std::uint8_t target_system = 0, target_component = 0, confirmation = 0;
  template <class F> void fields(F& f) {
    f(param1, param2, param3, param4, param5, param6, param7, command, target_system, target_component, confirmation);
  }
};

struct CommandAck {
  static constexpr std::uint32_t kId = 77;
  std::uint16_t command = 0;
  std::uint8_t result = 0;  // MAV_RESULT
  std::uint8_t progress = 0;
  std::int32_t result_param2 = 0;
  std::uint8_t target_system = 0, target_component = 0;
  template <class F> void fields(F& f) { f(command, result, progress, result_param2, target_system, target_component); }
};

// As COMMAND_LONG, with a position in degE7 or local 1e-4 m.
struct CommandInt {
  static constexpr std::uint32_t kId = 75;
  float param1 = 0, param2 = 0, param3 = 0, param4 = 0;
  std::int32_t x = 0, y = 0;
  float z = 0;
  std::uint16_t command = 0;
  std::uint8_t target_system = 0, target_component = 0, frame = 0, current = 0, autocontinue = 0;
  template <class F> void fields(F& f) {
    f(param1, param2, param3, param4, x, y, z, command, target_system, target_component, frame, current, autocontinue);
  }
};

// Live control (https://mavlink.io/en/services/offboard_control.html). type_mask bits say what to
// ignore: 1, 2, 4 the position, 8, 16, 32 the velocity, then acceleration, yaw and yaw rate.
struct SetPositionTargetLocalNed {
  static constexpr std::uint32_t kId = 84;
  std::uint32_t time_boot_ms = 0;
  float x = 0, y = 0, z = 0, vx = 0, vy = 0, vz = 0, afx = 0, afy = 0, afz = 0, yaw = 0, yaw_rate = 0;
  std::uint16_t type_mask = 0;
  std::uint8_t target_system = 0, target_component = 0, coordinate_frame = 1;  // 1 local NED, 8 body (velocity only)
  template <class F> void fields(F& f) {
    f(time_boot_ms, x, y, z, vx, vy, vz, afx, afy, afz, yaw, yaw_rate, type_mask, target_system, target_component, coordinate_frame);
  }
};

struct SetPositionTargetGlobalInt {
  static constexpr std::uint32_t kId = 86;
  std::uint32_t time_boot_ms = 0;
  std::int32_t lat_int = 0, lon_int = 0;
  float alt = 0, vx = 0, vy = 0, vz = 0, afx = 0, afy = 0, afz = 0, yaw = 0, yaw_rate = 0;
  std::uint16_t type_mask = 0;
  std::uint8_t target_system = 0, target_component = 0, coordinate_frame = 6;  // 5 sea level, 6 above home
  template <class F> void fields(F& f) {
    f(time_boot_ms, lat_int, lon_int, alt, vx, vy, vz, afx, afy, afz, yaw, yaw_rate, type_mask, target_system, target_component, coordinate_frame);
  }
};

// The parameter protocol (https://mavlink.io/en/services/parameter.html), all as 32-bit floats.
using ParamId = std::array<char, 16>;
struct ParamRequestRead {
  static constexpr std::uint32_t kId = 20;
  std::int16_t param_index = -1;
  std::uint8_t target_system = 0, target_component = 0;
  ParamId param_id{};
  template <class F> void fields(F& f) { f(param_index, target_system, target_component, param_id); }
};
struct ParamRequestList {
  static constexpr std::uint32_t kId = 21;
  std::uint8_t target_system = 0, target_component = 0;
  template <class F> void fields(F& f) { f(target_system, target_component); }
};
struct ParamValue {
  static constexpr std::uint32_t kId = 22;
  float param_value = 0;
  std::uint16_t param_count = 0, param_index = 0;
  ParamId param_id{};
  std::uint8_t param_type = 9;  // MAV_PARAM_TYPE_REAL32
  template <class F> void fields(F& f) { f(param_value, param_count, param_index, param_id, param_type); }
};
struct ParamSet {
  static constexpr std::uint32_t kId = 23;
  float param_value = 0;
  std::uint8_t target_system = 0, target_component = 0;
  ParamId param_id{};
  std::uint8_t param_type = 9;
  template <class F> void fields(F& f) { f(param_value, target_system, target_component, param_id, param_type); }
};

struct LocalPositionNed {
  static constexpr std::uint32_t kId = 32;
  std::uint32_t time_boot_ms = 0;
  float x = 0, y = 0, z = 0, vx = 0, vy = 0, vz = 0;
  template <class F> void fields(F& f) { f(time_boot_ms, x, y, z, vx, vy, vz); }
};
struct GpsRawInt {
  static constexpr std::uint32_t kId = 24;
  std::uint64_t time_usec = 0;
  std::int32_t lat = 0, lon = 0, alt = 0;
  std::uint16_t eph = 65535, epv = 65535, vel = 65535, cog = 65535;
  std::uint8_t fix_type = 0, satellites_visible = 255;
  template <class F> void fields(F& f) { f(time_usec, lat, lon, alt, eph, epv, vel, cog, fix_type, satellites_visible); }
};
struct HomePosition {
  static constexpr std::uint32_t kId = 242;
  std::int32_t latitude = 0, longitude = 0, altitude = 0;
  float x = 0, y = 0, z = 0;
  std::array<float, 4> q{1, 0, 0, 0};
  float approach_x = 0, approach_y = 0, approach_z = 0;
  template <class F> void fields(F& f) { f(latitude, longitude, altitude, x, y, z, q, approach_x, approach_y, approach_z); }
};
struct ExtendedSysState {
  static constexpr std::uint32_t kId = 245;
  std::uint8_t vtol_state = 0, landed_state = 0;  // 1 on the ground, 2 in the air, 3 taking off, 4 landing
  template <class F> void fields(F& f) { f(vtol_state, landed_state); }
};
struct AutopilotVersion {
  static constexpr std::uint32_t kId = 148;
  std::uint64_t capabilities = 0, uid = 0;
  std::uint32_t flight_sw_version = 0, middleware_sw_version = 0, os_sw_version = 0, board_version = 0;
  std::uint16_t vendor_id = 0, product_id = 0;
  template <class F> void fields(F& f) {
    f(capabilities, uid, flight_sw_version, middleware_sw_version, os_sw_version, board_version, vendor_id, product_id);
  }
};

// What a companion computer reads from PX4 and ArduPilot (companion.hpp).
struct EstimatorStatus {
  static constexpr std::uint32_t kId = 230;
  std::uint64_t time_usec = 0;
  float vel_ratio = 0, pos_horiz_ratio = 0, pos_vert_ratio = 0, mag_ratio = 0, hagl_ratio = 0, tas_ratio = 0;
  float pos_horiz_accuracy = 0, pos_vert_accuracy = 0;  // m
  std::uint16_t flags = 0;
  template <class F> void fields(F& f) {
    f(time_usec, vel_ratio, pos_horiz_ratio, pos_vert_ratio, mag_ratio, hagl_ratio, tas_ratio, pos_horiz_accuracy, pos_vert_accuracy, flags);
  }
};
struct EkfStatusReport {  // ArduPilot's own: each a ratio to its limit
  static constexpr std::uint32_t kId = 193;
  float velocity_variance = 0, pos_horiz_variance = 0, pos_vert_variance = 0, compass_variance = 0, terrain_alt_variance = 0;
  std::uint16_t flags = 0;
  float airspeed_variance = 0;  // extension
  template <class F> void fields(F& f) {
    f(velocity_variance, pos_horiz_variance, pos_vert_variance, compass_variance, terrain_alt_variance, flags, airspeed_variance);
  }
};
struct DistanceSensor {
  static constexpr std::uint32_t kId = 132;
  std::uint32_t time_boot_ms = 0;
  std::uint16_t min_distance = 0, max_distance = 0, current_distance = 0;  // cm
  std::uint8_t type = 0, id = 0, orientation = 0, covariance = 0;          // orientation 25: down
  float horizontal_fov = 0, vertical_fov = 0;                               // extensions
  std::array<float, 4> quaternion{};
  std::uint8_t signal_quality = 0;
  template <class F> void fields(F& f) {
    f(time_boot_ms, min_distance, max_distance, current_distance, type, id, orientation, covariance, horizontal_fov, vertical_fov,
      quaternion, signal_quality);
  }
};
struct StatusText {
  static constexpr std::uint32_t kId = 253;
  std::uint8_t severity = 0;
  std::array<char, 50> text{};
  std::uint16_t id = 0;  // extension
  std::uint8_t chunk_seq = 0;
  template <class F> void fields(F& f) { f(severity, text, id, chunk_seq); }
};

// MAV_CMD values Kestrel's own autopilot understands, in a mission or fence or as a command.
enum Cmd : std::uint16_t {
  kNavWaypoint = 16, kNavReturnToLaunch = 20, kNavLand = 21, kNavTakeoff = 22, kDoSetMode = 176, kDoChangeSpeed = 178, kDoReposition = 192,
  kMissionStart = 300, kArmDisarm = 400, kRequestMessage = 512, kFenceCornerIn = 5001, kFenceCornerOut = 5002, kFenceCircleIn = 5003,
  kFenceCircleOut = 5004
};
// DO_SET_MODE's param2 and param3, numbered as PX4 numbers its modes; HEARTBEAT's custom_mode holds
// the main mode in its third byte and the sub-mode in its fourth.
enum Mode : std::uint8_t { kModeAuto = 4, kModeOffboard = 6 };
enum AutoMode : std::uint8_t { kAutoReady = 1, kAutoTakeoff = 2, kAutoHold = 3, kAutoMission = 4, kAutoReturn = 5, kAutoLand = 6 };
enum MissionResult : std::uint8_t { kMissionAccepted = 0, kMissionUnsupportedFrame = 2, kMissionUnsupported = 3, kMissionInvalid = 5 };
enum Result : std::uint8_t { kAccepted = 0, kTemporarilyRejected = 1, kDenied = 2, kUnsupported = 3, kFailed = 4 };

template <class M>
std::vector<std::uint8_t> encode(M msg, std::uint8_t seq, std::uint8_t sysid, std::uint8_t compid, Signing* signing = nullptr) {
  Writer w;
  msg.fields(w);
  return encode(Frame{seq, sysid, compid, M::kId, std::move(w.out), {}}, signing);
}

template <class M>
std::optional<M> decode(const Frame& frame) {
  if (frame.msgid != M::kId) return std::nullopt;
  M msg;
  Reader r{frame.payload};
  msg.fields(r);
  return msg;
}

// An uploaded mission as Kestrel flies it: waypoints in local NED metres about the origin
// (lat0, lon0 at north = east = 0, flat earth), the takeoff height above home (0: none given), and
// what follows the last waypoint: rtl, land (at the NAV_LAND item's position) or hold (hover at
// the last waypoint, as PX4 does at the end of a mission). Positions are in a relative-altitude
// global frame (MAV_FRAME_GLOBAL_RELATIVE_ALT or _INT). Throws std::invalid_argument, with
// `result` set to the MAV_MISSION_RESULT, on an item Kestrel cannot fly.
struct FlightPlan {
  std::vector<Vec3> waypoints;
  double takeoff = 0.0;
  std::string end = "hold";
  bool terrain = false;  // the waypoints' heights are above the ground below, not above home
};
struct PlanError : std::invalid_argument {
  PlanError(std::uint8_t r, const std::string& what) : std::invalid_argument(what), result(r) {}
  std::uint8_t result;
};
FlightPlan toFlightPlan(const std::vector<MissionItemInt>& items, double lat0, double lon0);

// An uploaded geofence as the scenario key `fence_areas`: circles and polygons to stay inside or
// out of, at every height. Throws PlanError like toFlightPlan.
std::string toFenceAreas(const std::vector<MissionItemInt>& items, double lat0, double lon0);

// The vehicle's side of the mission protocol for one ground station link: upload (MISSION_COUNT,
// then MISSION_REQUEST_INT for each MISSION_ITEM_INT, then MISSION_ACK), download and clear, for
// the flight plan and the geofence; the rally list is always empty. An upload is checked with
// toFlightPlan or toFenceAreas before it is accepted. COMMAND_LONG and COMMAND_INT are decoded and
// handed to the caller, which acks them.
// shortcut: no retry timer on this side; a lost request stalls an upload until the ground station
// times out and starts again, which QGroundControl and pymavlink do.
class MissionServer {
 public:
  // Replies are signed with `signing` when given; checking what arrives is the caller's job.
  MissionServer(std::uint8_t sysid, std::uint8_t compid, Signing* signing = nullptr) : sysid_(sysid), compid_(compid), signing_(signing) {}
  struct Reply {
    std::vector<std::vector<std::uint8_t>> frames;  // encoded, to send back to the ground station
    std::optional<CommandLong> command;             // for the caller to act on and acknowledge
    std::uint8_t frame = 255;                       // of a COMMAND_INT (255: not one), with its position in degrees and metres
    std::array<double, 3> place{};
    bool uploaded = false;                          // a new mission was just accepted
    bool fenced = false;                            // a new geofence was, and is in force
  };
  // Puts an uploaded geofence into force before it is accepted (an empty one clears it), and throws
  // PlanError to refuse it. Without this, a fence that reads correctly is only stored.
  std::function<void(const std::vector<MissionItemInt>&)> use_fence;
  // Checks an uploaded plan further than that it reads correctly: throws PlanError to refuse it.
  std::function<void(const std::vector<MissionItemInt>&)> use_plan;
  // Handles one frame from the ground station; `seq` is the link's sequence counter.
  Reply handle(const Frame& frame, std::uint8_t& seq);
  const std::vector<MissionItemInt>& mission() const { return lists_[0]; }
  const std::vector<MissionItemInt>& fence() const { return lists_[1]; }

 private:
  std::uint8_t sysid_, compid_;
  Signing* signing_;
  std::array<std::vector<MissionItemInt>, 2> lists_;  // by mission_type: the plan, the geofence
  std::vector<MissionItemInt> incoming_;
  std::uint8_t incoming_type_ = 0;
  std::size_t expected_ = 0;  // items announced by the upload in progress (0: none in progress)
};

}  // namespace kestrel::mavlink
