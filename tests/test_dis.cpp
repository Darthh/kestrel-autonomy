#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <limits>
#include <string>

#include "kestrel/dis.hpp"

using namespace kestrel;

namespace {

std::vector<std::uint8_t> bytes(std::string hex) {
  hex.erase(std::remove(hex.begin(), hex.end(), ' '), hex.end());
  std::vector<std::uint8_t> out;
  for (std::size_t i = 0; i < hex.size(); i += 2) out.push_back(static_cast<std::uint8_t>(std::stoul(hex.substr(i, 2), nullptr, 16)));
  return out;
}

dis::EntityState example() {
  dis::EntityState e;
  e.exercise = 3;
  e.timestamp = 0x12345678;
  e.id = {0x0102, 0x0304, 0x0506};
  e.type = dis::kUav;
  e.velocity = Vec3(1.0, -2.0, 0.5);
  e.location = Vec3(1.0, -2.0, 0.5);
  e.orientation = Vec3(0.25, 0.0, -1.0);
  e.appearance = 0x18;
  e.acceleration = Vec3(2.0, 0.0, 0.0);
  e.angular_velocity = Vec3(0.0, 0.0, 0.5);
  e.marking = "KESTREL1";
  e.capabilities = 0xA0B0C0D0;
  return e;
}

// Worked by hand from IEEE 1278.1-2012 section 7.2.2 (Entity State PDU), big-endian.
const char* kExampleHex =
    "07 03 01 01 12345678 0090 00 00"                      // header: version 7, exercise 3, PDU type 1, family 1, timestamp, length 144
    "0102 0304 0506 01 00"                                 // entity ID, force friendly, no variable parameters
    "01 02 00E1 32 00 00 00"                               // entity type 1.2.225.50.0.0.0
    "00 00 0000 00 00 00 00"                               // alternative entity type
    "3F800000 C0000000 3F000000"                           // linear velocity (float32)
    "3FF0000000000000 C000000000000000 3FE0000000000000"   // location (float64)
    "3E800000 00000000 BF800000"                           // psi theta phi
    "00000018"                                             // appearance
    "05 000000000000000000000000000000"                    // dead reckoning: algorithm 5, 15 bytes other parameters
    "40000000 00000000 00000000"                           // linear acceleration
    "00000000 00000000 3F000000"                           // angular velocity
    "01 4B455354 52454C31 000000"                          // marking: ASCII "KESTREL1"
    "A0B0C0D0";                                            // capabilities

}  // namespace

TEST(Dis, EntityStateMatchesHandCheckedBytes) {
  const auto b = dis::encode(example());
  ASSERT_EQ(b.size(), dis::kEntityStateSize);
  EXPECT_EQ(b, bytes(kExampleHex));
}

TEST(Dis, DecodesWhatItEncodes) {
  const auto b = bytes(kExampleHex);
  const auto e = dis::decode(b.data(), b.size());
  ASSERT_TRUE(e);
  const auto x = example();
  EXPECT_EQ(e->version, 7);
  EXPECT_EQ(e->exercise, 3);
  EXPECT_EQ(e->timestamp, x.timestamp);
  EXPECT_EQ(e->id.site, 0x0102);
  EXPECT_EQ(e->id.application, 0x0304);
  EXPECT_EQ(e->id.entity, 0x0506);
  EXPECT_EQ(e->type.country, 225);
  EXPECT_EQ(e->type.category, 50);
  EXPECT_EQ(e->velocity, x.velocity);
  EXPECT_EQ(e->location, x.location);
  EXPECT_EQ(e->orientation, x.orientation);
  EXPECT_EQ(e->appearance, x.appearance);
  EXPECT_EQ(e->dead_reckoning, 5);
  EXPECT_EQ(e->acceleration, x.acceleration);
  EXPECT_EQ(e->angular_velocity, x.angular_velocity);
  EXPECT_EQ(e->marking, "KESTREL1");
  EXPECT_EQ(e->capabilities, x.capabilities);
}

TEST(Dis, RejectsWhatIsNotAWholeEntityState) {
  auto b = bytes(kExampleHex);
  EXPECT_FALSE(dis::decode(b.data(), b.size() - 1));  // truncated
  auto other = b;
  other[2] = 2;  // Fire PDU
  EXPECT_FALSE(dis::decode(other.data(), other.size()));
  other = b;
  other[0] = 4;  // protocol version before the Entity State layout settled
  EXPECT_FALSE(dis::decode(other.data(), other.size()));
  other = b;
  other[19] = 1;  // claims an articulation record it does not carry
  EXPECT_FALSE(dis::decode(other.data(), other.size()));
  auto e = example();
  e.location.x() = std::numeric_limits<double>::quiet_NaN();
  const auto nan = dis::encode(e);
  EXPECT_FALSE(dis::decode(nan.data(), nan.size()));
  e = example();
  e.angular_velocity.z() = std::numeric_limits<double>::infinity();
  const auto inf_w = dis::encode(e);
  EXPECT_FALSE(dis::decode(inf_w.data(), inf_w.size()));
  // Version 6 shares the layout, and trailing variable parameter records are skipped.
  other = b;
  other[0] = 6;
  other[9] = 160;
  other[19] = 1;
  other.resize(160, 0);
  EXPECT_TRUE(dis::decode(other.data(), other.size()));
}

TEST(Dis, TimestampsCountPastTheHour) {
  EXPECT_EQ(dis::timestamp(0.0), 0u);
  EXPECT_EQ(dis::timestamp(1800.0), 0x80000000u);
  EXPECT_EQ(dis::timestamp(3600.0 + 900.0), 0x40000000u);
  EXPECT_NEAR(dis::seconds(dis::timestamp(1234.5)), 1234.5, 1e-5);
  EXPECT_EQ(dis::timestamp(3599.9999999) & 1u, 0u);  // relative: low bit clear
}

TEST(Dis, Wgs84) {
  EXPECT_LT((dis::geodeticToEcef(0.0, 0.0, 0.0) - Vec3(6378137.0, 0.0, 0.0)).norm(), 1e-6);
  const auto north = dis::ecefToGeodetic(dis::geodeticToEcef(90.0, 0.0, 125.0));
  EXPECT_NEAR(north[0], 90.0, 1e-9);
  EXPECT_NEAR(north[2], 125.0, 1e-6);
  EXPECT_NEAR(dis::geodeticToEcef(90.0, 0.0, 0.0).z(), 6356752.3142, 1e-3);  // semi-minor axis
  const auto g = dis::ecefToGeodetic(dis::geodeticToEcef(32.7767, -117.2283, 123.4));
  EXPECT_NEAR(g[0], 32.7767, 1e-10);
  EXPECT_NEAR(g[1], -117.2283, 1e-10);
  EXPECT_NEAR(g[2], 123.4, 1e-4);
  const GeoOrigin o{48.0, 37.5, 150.0};
  const Vec3 ned(1234.5, -876.5, -60.0);
  EXPECT_LT((dis::toNed(o, dis::toEcef(o, ned)) - ned).norm(), 1e-4);
  // The NED axes are orthonormal and down points at the earth's centre at the equator.
  const Mat3 r = dis::nedToEcef(32.0, -117.0);
  EXPECT_LT((r.transpose() * r - Mat3::Identity()).norm(), 1e-12);
  EXPECT_LT((dis::nedToEcef(0.0, 0.0).col(2) - Vec3(-1.0, 0.0, 0.0)).norm(), 1e-12);
}

TEST(Dis, EulerAnglesFromTheEcefFrame) {
  // Level, nose north at 0 N 0 E: the nose points along ECEF +z, pitched -90 degrees from it.
  Vec3 a = dis::eulerAngles(Quat::Identity(), 0.0, 0.0);
  EXPECT_NEAR(a.y(), -kPi / 2, 1e-9);
  // Level, nose east there: yawed 90 degrees, rolled -90.
  a = dis::eulerAngles(Quat(Eigen::AngleAxisd(kPi / 2, Vec3::UnitZ())), 0.0, 0.0);
  EXPECT_LT((a - Vec3(kPi / 2, 0.0, -kPi / 2)).norm(), 1e-9);
  // Anywhere: Rz(psi) Ry(theta) Rx(phi) rebuilds the body-to-ECEF rotation.
  const Quat q = Quat(Eigen::AngleAxisd(0.7, Vec3::UnitZ())) * Quat(Eigen::AngleAxisd(0.2, Vec3::UnitY())) * Quat(Eigen::AngleAxisd(-0.1, Vec3::UnitX()));
  a = dis::eulerAngles(q, 48.0, 37.5);
  const Mat3 rebuilt = (Eigen::AngleAxisd(a.x(), Vec3::UnitZ()) * Eigen::AngleAxisd(a.y(), Vec3::UnitY()) * Eigen::AngleAxisd(a.z(), Vec3::UnitX())).toRotationMatrix();
  EXPECT_LT((rebuilt - dis::nedToEcef(48.0, 37.5) * q.toRotationMatrix()).norm(), 1e-9);
}
