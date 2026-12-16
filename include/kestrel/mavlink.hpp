#pragma once

// A small MAVLink v2 codec (https://mavlink.io/en/guide/serialization.html), hand-written for
// the handful of messages the PX4 simulator protocol and a ground station need. Each message
// lists its fields in wire order (by type size, extensions last); one generic writer and one
// reader do the rest. Checked byte for byte against pymavlink in tools/tests/test_mavlink.py.

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <optional>
#include <type_traits>
#include <vector>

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
};

// One v2 frame, unsigned; trailing zero bytes of the payload are cut, as the spec asks.
std::vector<std::uint8_t> encode(const Frame& frame);

// Stream parser. Skips bytes until a start byte, and drops a frame (resyncing one byte on) whose
// CRC is wrong, whose message it does not know (no CRC_EXTRA to check it with) or whose
// incompatibility flags it does not support. A signed frame is read; its signature is not checked.
class Parser {
 public:
  void feed(const std::uint8_t* data, std::size_t size) { buf_.insert(buf_.end(), data, data + size); }
  std::optional<Frame> next();  // the next good frame in what was fed, if a whole one is there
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

constexpr std::uint32_t kCommandLong = 76;  // known to the parser (PX4 sends one), not decoded

template <class M>
std::vector<std::uint8_t> encode(M msg, std::uint8_t seq, std::uint8_t sysid, std::uint8_t compid) {
  Writer w;
  msg.fields(w);
  return encode(Frame{seq, sysid, compid, M::kId, std::move(w.out)});
}

template <class M>
std::optional<M> decode(const Frame& frame) {
  if (frame.msgid != M::kId) return std::nullopt;
  M msg;
  Reader r{frame.payload};
  msg.fields(r);
  return msg;
}

}  // namespace kestrel::mavlink
