#include "kestrel/dis.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace kestrel::dis {

namespace {

constexpr double kA = 6378137.0;                 // m, WGS-84 semi-major axis
constexpr double kF = 1.0 / 298.257223563;       // WGS-84 flattening
constexpr double kE2 = kF * (2.0 - kF);          // first eccentricity squared
constexpr double kDeg = kPi / 180.0;
constexpr std::uint8_t kEntityStatePdu = 1, kEntityFamily = 1;

struct Writer {
  std::vector<std::uint8_t> b;
  void u8(std::uint8_t v) { b.push_back(v); }
  void u16(std::uint16_t v) { u8(static_cast<std::uint8_t>(v >> 8)), u8(static_cast<std::uint8_t>(v)); }
  void u32(std::uint32_t v) { u16(static_cast<std::uint16_t>(v >> 16)), u16(static_cast<std::uint16_t>(v)); }
  void u64(std::uint64_t v) { u32(static_cast<std::uint32_t>(v >> 32)), u32(static_cast<std::uint32_t>(v)); }
  void f32(double v) {
    const float f = static_cast<float>(v);
    std::uint32_t u;
    std::memcpy(&u, &f, 4);
    u32(u);
  }
  void f64(double v) {
    std::uint64_t u;
    std::memcpy(&u, &v, 8);
    u64(u);
  }
  void type(const EntityType& t) {
    u8(t.kind), u8(t.domain), u16(t.country), u8(t.category), u8(t.subcategory), u8(t.specific), u8(t.extra);
  }
};

struct Reader {
  const std::uint8_t* p;
  std::uint8_t u8() { return *p++; }
  std::uint16_t u16() { const std::uint16_t hi = u8(); return static_cast<std::uint16_t>(hi << 8 | u8()); }
  std::uint32_t u32() { const std::uint32_t hi = u16(); return hi << 16 | u16(); }
  std::uint64_t u64() { const std::uint64_t hi = u32(); return hi << 32 | u32(); }
  double f32() {
    const std::uint32_t u = u32();
    float f;
    std::memcpy(&f, &u, 4);
    return f;
  }
  double f64() {
    const std::uint64_t u = u64();
    double d;
    std::memcpy(&d, &u, 8);
    return d;
  }
  Vec3 f32x3() { const double x = f32(), y = f32(); return {x, y, f32()}; }
  Vec3 f64x3() { const double x = f64(), y = f64(); return {x, y, f64()}; }
  EntityType type() {
    EntityType t;
    t.kind = u8(), t.domain = u8(), t.country = u16(), t.category = u8(), t.subcategory = u8(), t.specific = u8(), t.extra = u8();
    return t;
  }
};

}  // namespace

std::vector<std::uint8_t> encode(const EntityState& e) {
  Writer w;
  w.b.reserve(kEntityStateSize);
  // Header.
  w.u8(e.version), w.u8(e.exercise), w.u8(kEntityStatePdu), w.u8(kEntityFamily);
  w.u32(e.timestamp);
  w.u16(static_cast<std::uint16_t>(kEntityStateSize));
  w.u8(0), w.u8(0);  // PDU status, padding
  // Body.
  w.u16(e.id.site), w.u16(e.id.application), w.u16(e.id.entity);
  w.u8(e.force);
  w.u8(0);  // variable parameter records
  w.type(e.type);
  w.type(e.alt_type);
  for (int i = 0; i < 3; ++i) w.f32(e.velocity[i]);
  for (int i = 0; i < 3; ++i) w.f64(e.location[i]);
  for (int i = 0; i < 3; ++i) w.f32(e.orientation[i]);
  w.u32(e.appearance);
  w.u8(e.dead_reckoning);
  for (int i = 0; i < 15; ++i) w.u8(0);  // other dead-reckoning parameters
  for (int i = 0; i < 3; ++i) w.f32(e.acceleration[i]);
  for (int i = 0; i < 3; ++i) w.f32(e.angular_velocity[i]);
  w.u8(1);  // marking character set: ASCII
  for (std::size_t i = 0; i < 11; ++i) w.u8(i < e.marking.size() ? static_cast<std::uint8_t>(e.marking[i]) : 0);
  w.u32(e.capabilities);
  return w.b;
}

std::optional<EntityState> decode(const std::uint8_t* data, std::size_t size) {
  if (size < kEntityStateSize || data[0] < 5 || data[0] > 7 || data[2] != kEntityStatePdu) return std::nullopt;
  Reader r{data};
  EntityState e;
  e.version = r.u8();
  e.exercise = r.u8();
  r.p += 2;
  e.timestamp = r.u32();
  const std::size_t length = r.u16();
  r.p += 2;
  e.id.site = r.u16(), e.id.application = r.u16(), e.id.entity = r.u16();
  e.force = r.u8();
  const std::size_t records = r.u8();
  if (length < kEntityStateSize + 16 * records || length > size) return std::nullopt;
  e.type = r.type();
  e.alt_type = r.type();
  e.velocity = r.f32x3();
  e.location = r.f64x3();
  e.orientation = r.f32x3();
  e.appearance = r.u32();
  e.dead_reckoning = r.u8();
  r.p += 15;
  e.acceleration = r.f32x3();
  e.angular_velocity = r.f32x3();
  r.p += 1;  // character set
  for (int i = 0; i < 11; ++i) {
    const char c = static_cast<char>(r.u8());
    if (c == 0) break;
    e.marking += c;
  }
  r.p = data + 140;
  e.capabilities = r.u32();
  if (!e.velocity.allFinite() || !e.location.allFinite() || !e.orientation.allFinite() || !e.acceleration.allFinite() ||
      !e.angular_velocity.allFinite()) {
    return std::nullopt;
  }
  return e;
}

std::uint32_t timestamp(double s) {
  const double past_hour = s - 3600.0 * std::floor(s / 3600.0);
  const auto units = static_cast<std::uint32_t>(std::min(past_hour / 3600.0 * 2147483648.0, 2147483647.0));
  return units << 1;
}

double seconds(std::uint32_t ts) { return static_cast<double>(ts >> 1) * 3600.0 / 2147483648.0; }

Vec3 geodeticToEcef(double lat_deg, double lon_deg, double h) {
  const double lat = lat_deg * kDeg, lon = lon_deg * kDeg;
  const double n = kA / std::sqrt(1.0 - kE2 * std::sin(lat) * std::sin(lat));
  return {(n + h) * std::cos(lat) * std::cos(lon), (n + h) * std::cos(lat) * std::sin(lon), (n * (1.0 - kE2) + h) * std::sin(lat)};
}

std::array<double, 3> ecefToGeodetic(const Vec3& x) {
  // Fixed-point iteration on latitude: millimetre-exact after a few rounds away from the poles.
  const double p = std::hypot(x.x(), x.y());
  if (p < 1e-6) return {std::copysign(90.0, x.z()), 0.0, std::abs(x.z()) - kA * std::sqrt(1.0 - kE2)};
  double lat = std::atan2(x.z(), p * (1.0 - kE2)), h = 0.0;
  for (int i = 0; i < 6; ++i) {
    const double n = kA / std::sqrt(1.0 - kE2 * std::sin(lat) * std::sin(lat));
    h = p / std::cos(lat) - n;
    lat = std::atan2(x.z(), p * (1.0 - kE2 * n / (n + h)));
  }
  return {lat / kDeg, std::atan2(x.y(), x.x()) / kDeg, h};
}

Mat3 nedToEcef(double lat_deg, double lon_deg) {
  const double sl = std::sin(lat_deg * kDeg), cl = std::cos(lat_deg * kDeg);
  const double so = std::sin(lon_deg * kDeg), co = std::cos(lon_deg * kDeg);
  Mat3 r;
  r << -sl * co, -so, -cl * co,  //
      -sl * so, co, -cl * so,    //
      cl, 0.0, -sl;
  return r;
}

Vec3 toEcef(const GeoOrigin& origin, const Vec3& ned) {
  const auto g = origin.toGeo(ned);
  return geodeticToEcef(g[0], g[1], g[2]);
}

Vec3 toNed(const GeoOrigin& origin, const Vec3& ecef) {
  const auto g = ecefToGeodetic(ecef);
  return origin.toNed(g[0], g[1], g[2]);
}

Vec3 eulerAngles(const Quat& body_to_ned, double lat_deg, double lon_deg) {
  const Mat3 r = nedToEcef(lat_deg, lon_deg) * body_to_ned.toRotationMatrix();  // body to ECEF = Rz(psi) Ry(theta) Rx(phi)
  return {std::atan2(r(1, 0), r(0, 0)), std::asin(std::clamp(-r(2, 0), -1.0, 1.0)), std::atan2(r(2, 1), r(2, 2))};
}

}  // namespace kestrel::dis
