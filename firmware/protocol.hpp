#pragma once

// Kestrel HIL wire protocol: every frame is [type][payload...][crc16 lo][crc16 hi], COBS-
// encoded and terminated by a 0x00 byte, so a receiver can always resynchronise on the next
// zero. Payload fields are little-endian IEEE-754 doubles. The host sends sensor frames; the
// device answers with estimate frames.

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace kestrel::hil {

enum class Frame : std::uint8_t {
  Imu = 1,       // dt, ax, ay, az, gx, gy, gz              (7 doubles)
  Gps = 2,       // n, e, d, sigma_h, sigma_v                (5)
  Baro = 3,      // altitude, sigma                          (2)
  Mag = 4,       // yaw, sigma                               (2)
  Vo = 5,        // vx, vy, vz (body), sigma, delay_steps    (5)
  Estimate = 16  // t, n, e, d, vn, ve, vd, qw, qx, qy, qz, pnn, pee, pdd  (14)
};

constexpr std::size_t kMaxPayload = 16 * sizeof(double);
constexpr std::size_t kMaxFrame = 1 + kMaxPayload + 2;
constexpr std::size_t kMaxEncoded = kMaxFrame + kMaxFrame / 254 + 2;

inline std::uint16_t crc16(const std::uint8_t* data, std::size_t n) {  // CRC-16/CCITT-FALSE
  std::uint16_t crc = 0xFFFF;
  for (std::size_t i = 0; i < n; ++i) {
    crc ^= static_cast<std::uint16_t>(data[i] << 8);
    for (int b = 0; b < 8; ++b) crc = static_cast<std::uint16_t>((crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1);
  }
  return crc;
}

// COBS encode `n` bytes; returns the encoded length (without the trailing 0x00).
inline std::size_t cobsEncode(const std::uint8_t* in, std::size_t n, std::uint8_t* out) {
  std::size_t code_at = 0, w = 1;
  std::uint8_t code = 1;
  for (std::size_t i = 0; i < n; ++i) {
    if (in[i] == 0) {
      out[code_at] = code;
      code_at = w++;
      code = 1;
    } else {
      out[w++] = in[i];
      if (++code == 0xFF) {
        out[code_at] = code;
        code_at = w++;
        code = 1;
      }
    }
  }
  out[code_at] = code;
  return w;
}

// COBS decode; returns the decoded length, or 0 if the input is malformed.
inline std::size_t cobsDecode(const std::uint8_t* in, std::size_t n, std::uint8_t* out) {
  std::size_t r = 0, w = 0;
  while (r < n) {
    const std::uint8_t code = in[r++];
    if (code == 0 || r + code - 1 > n) return 0;
    for (std::uint8_t i = 1; i < code; ++i) out[w++] = in[r++];
    if (code != 0xFF && r < n) out[w++] = 0;
  }
  return w;
}

// Builds a complete wire frame (encoded + 0x00). Returns its length.
inline std::size_t packFrame(Frame type, const double* values, std::size_t count, std::uint8_t* wire) {
  std::uint8_t raw[kMaxFrame];
  raw[0] = static_cast<std::uint8_t>(type);
  std::memcpy(raw + 1, values, count * sizeof(double));
  const std::size_t len = 1 + count * sizeof(double);
  const std::uint16_t crc = crc16(raw, len);
  raw[len] = static_cast<std::uint8_t>(crc & 0xFF);
  raw[len + 1] = static_cast<std::uint8_t>(crc >> 8);
  const std::size_t encoded = cobsEncode(raw, len + 2, wire);
  wire[encoded] = 0;
  return encoded + 1;
}

}  // namespace kestrel::hil
