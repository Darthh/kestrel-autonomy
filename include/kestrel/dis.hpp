#pragma once

// DIS, the Distributed Interactive Simulation protocol (IEEE 1278.1-2012, protocol version 7),
// which military simulations such as VBS4, MAK VR-Forces and AFSIM speak: Entity State PDUs
// only, and the geodesy that puts Kestrel's local NED frame on the WGS-84 earth (DIS positions
// are geocentric, earth-centred earth-fixed, and orientations are Euler angles from that frame).

#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

#include "kestrel/math.hpp"
#include "kestrel/utm.hpp"

namespace kestrel::dis {

struct EntityId {
  std::uint16_t site = 1, application = 1, entity = 0;
  bool operator<(const EntityId& o) const {
    return std::array<int, 3>{site, application, entity} < std::array<int, 3>{o.site, o.application, o.entity};
  }
};

struct EntityType {
  std::uint8_t kind = 0, domain = 0;
  std::uint16_t country = 0;
  std::uint8_t category = 0, subcategory = 0, specific = 0, extra = 0;
};

// SISO-REF-010 (Enumerations for Simulation Interoperability): kind 1 platform, domain 2 air,
// country 225 United States, category 50 unmanned air vehicle; subcategory and specific left 0.
constexpr EntityType kUav{1, 2, 225, 50, 0, 0, 0};
constexpr std::uint8_t kPlatform = 1, kLand = 1, kAir = 2;  // SISO-REF-010 kind and domains
constexpr std::uint8_t kFriendly = 1, kOpposing = 2, kNeutral = 3;  // force ID
constexpr std::uint8_t kDrmFvw = 5;  // dead reckoning: fixed orientation, constant world-frame velocity and acceleration
constexpr std::size_t kEntityStateSize = 144;  // bytes, with no variable parameter (articulation) records

struct EntityState {
  std::uint8_t version = 7, exercise = 1;
  std::uint32_t timestamp = 0;
  EntityId id;
  std::uint8_t force = kFriendly;
  EntityType type, alt_type;
  Vec3 velocity = Vec3::Zero();     // m/s, ECEF (sent as 32-bit floats)
  Vec3 location = Vec3::Zero();     // m, ECEF
  Vec3 orientation = Vec3::Zero();  // rad: psi, theta, phi (32-bit floats)
  std::uint32_t appearance = 0;
  std::uint8_t dead_reckoning = kDrmFvw;
  Vec3 acceleration = Vec3::Zero();      // m/s^2, ECEF (32-bit floats)
  Vec3 angular_velocity = Vec3::Zero();  // rad/s, body (32-bit floats)
  std::string marking;                   // up to 11 ASCII characters
  std::uint32_t capabilities = 0;
};

// Big-endian, 144 bytes. Variable parameter records are never sent.
std::vector<std::uint8_t> encode(const EntityState& e);
// Nothing unless the datagram is a whole Entity State PDU (versions 5 to 7 share its layout)
// with finite numbers; variable parameter records are skipped.
std::optional<EntityState> decode(const std::uint8_t* data, std::size_t size);
// A relative timestamp: units of 3600 s / 2^31 past the hour, low bit 0.
std::uint32_t timestamp(double seconds);
double seconds(std::uint32_t timestamp);  // past the hour

// WGS-84.
Vec3 geodeticToEcef(double lat_deg, double lon_deg, double height);
std::array<double, 3> ecefToGeodetic(const Vec3& ecef);  // lat, lon, height
Mat3 nedToEcef(double lat_deg, double lon_deg);           // rotates a vector from local NED to ECEF

// Kestrel's NED frame on the earth: a point through GeoOrigin's flat-earth latitude and longitude
// (as Remote ID places it), then WGS-84 with the origin's altitude taken as height above the
// ellipsoid.
// shortcut: no geoid (MSL taken as the ellipsoid, up to ~100 m apart); add an EGM96 table when a
// federation mixes MSL altitudes with these.
Vec3 toEcef(const GeoOrigin& origin, const Vec3& ned);
Vec3 toNed(const GeoOrigin& origin, const Vec3& ecef);
// DIS Euler angles (psi, theta, phi: z-y-x from ECEF to body) of a body-to-NED attitude at a point.
Vec3 eulerAngles(const Quat& body_to_ned, double lat_deg, double lon_deg);

}  // namespace kestrel::dis
