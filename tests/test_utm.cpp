#include <gtest/gtest.h>

#include <cmath>
#include <sstream>

#include "kestrel/utm.hpp"

using namespace kestrel;

namespace {

Intent line(Vec3 from, Vec3 to, double t0, double t1, double h = 10.0, double v = 5.0) {
  Intent in;
  in.path = {{t0, from}, {t1, to}};
  in.h_margin = h;
  in.v_margin = v;
  return in;
}

}  // namespace

TEST(Utm, GeoOriginRoundTrips) {
  const GeoOrigin o{32.7767, -117.2283, 4.0};
  const Vec3 p(1234.5, -876.5, -60.0);
  const auto g = o.toGeo(p);
  EXPECT_NEAR(g[2], 64.0, 1e-9);
  EXPECT_LT((o.toNed(g[0], g[1], g[2]) - p).norm(), 1e-6);
  EXPECT_NEAR(o.toNed(32.7767 + 1.0 / 60.0, -117.2283, 4.0).x(), 1855.3, 1.0);  // a minute of latitude
}

TEST(Utm, HeadOnConflictStartsWhereTheMarginsMeet) {
  // Closing at 20 m/s from 1000 m apart, 20 m of summed margin: intrusion at (1000 - 20) / 20 s.
  const Intent a = line({0, 0, -40}, {1000, 0, -40}, 0.0, 100.0);
  const Intent b = line({1000, 0, -40}, {0, 0, -40}, 0.0, 100.0);
  EXPECT_NEAR(firstConflict(a, b), 49.0, 1e-9);
  EXPECT_NEAR(firstConflict(b, a), 49.0, 1e-9);
}

TEST(Utm, CrossingConflictUsesTheClosestPointOfApproach) {
  // Perpendicular tracks crossing at (500, 0); b passes 15 s after a: miss 150 m at 10 m/s each.
  const Intent a = line({0, 0, -40}, {1000, 0, -40}, 0.0, 100.0);
  const Intent b = line({500, -650, -40}, {500, 350, -40}, 0.0, 100.0);
  EXPECT_TRUE(std::isnan(firstConflict(a, b)));
  Intent wide = b;
  wide.h_margin = 100.0;  // summed 110 m > 150 / sqrt(2) = 106 m, the closest approach
  EXPECT_FALSE(std::isnan(firstConflict(a, wide)));
  // Fifteen seconds of timing slack puts them at the crossing together.
  EXPECT_FALSE(std::isnan(firstConflict(a, b, 15.0)));
}

TEST(Utm, HeightAndTimeSeparateIntents) {
  const Intent a = line({0, 0, -40}, {1000, 0, -40}, 0.0, 100.0);
  EXPECT_TRUE(std::isnan(firstConflict(a, line({0, 0, -50.1}, {1000, 0, -50.1}, 0.0, 100.0))));
  EXPECT_FALSE(std::isnan(firstConflict(a, line({0, 0, -49.9}, {1000, 0, -49.9}, 0.0, 100.0))));
  const Intent later = line({0, 0, -40}, {1000, 0, -40}, 200.0, 300.0);
  EXPECT_TRUE(std::isnan(firstConflict(a, later)));
  EXPECT_FALSE(std::isnan(firstConflict(a, later, 200.0)));
  // A climb through the other's height conflicts only while it is inside the band.
  const Intent climb = line({500, 0, 0}, {500, 0, -100}, 0.0, 100.0);
  const Intent hover = line({500, 0, -50}, {500, 0, -50}, 0.0, 100.0);
  EXPECT_NEAR(firstConflict(hover, climb), 40.0, 1e-9);
}

TEST(Utm, DeconflictionKeepsTheFirstFilerAndMovesTheRest) {
  const auto plan = [](std::size_t i, double alt, double delay) {
    // Flights 0 and 1 fly the same line; flight 2 is far away.
    const double e = i == 2 ? 5000.0 : 0.0;
    return line({0, e, -alt}, {1000, e, -alt}, delay, delay + 100.0, 10.0, 5.0);
  };
  DeconflictParams p;
  p.time_buffer = 0.0;
  const auto d = deconflict({40.0, 40.0, 40.0}, plan, {}, p);
  ASSERT_EQ(d.size(), 3u);
  EXPECT_FALSE(d[0].changed);
  EXPECT_TRUE(d[1].changed && d[1].approved);
  EXPECT_EQ(d[1].delay, 0.0);
  EXPECT_EQ(d[1].altitude, 55.0);  // the nearest layer up is clear
  EXPECT_FALSE(d[2].changed);

  // Traffic filling every height for the first minute: the second flight must wait.
  Intent wall = line({0, 0, -70}, {1000, 0, -70}, 0.0, 160.0, 10.0, 60.0);
  const auto w = deconflict({40.0}, plan, {wall}, p);
  EXPECT_TRUE(w[0].approved && w[0].changed);
  EXPECT_GT(w[0].delay, 0.0);
  p.max_delay = 30.0;
  const auto rejected = deconflict({40.0}, plan, {wall}, p);
  EXPECT_FALSE(rejected[0].approved);
  EXPECT_FALSE(rejected[0].changed);
}

TEST(Utm, ReadsOpenSkyStyleTrafficAndInterpolates) {
  const GeoOrigin o{32.7767, -117.2283, 0.0};
  std::istringstream csv(
      "time,icao24,callsign,lat,lon,geoaltitude,velocity,heading,vertrate,onground\n"
      "0,abc123,TEST1,32.7767,-117.2283,100,50,90,0,False\n"
      "10,abc123,TEST1,32.7767,-117.2229,100,50,90,0,False\n"
      "5,def456,,32.80,-117.20,,,,,False\n"  // OpenSky leaves unknown fields empty
      "6,def456,,32.80,-117.20,,,,,\r\n");
  const AdsbTraffic t = AdsbTraffic::read(csv, o);
  ASSERT_EQ(t.aircraft().size(), 1u);
  Vec3 p, v;
  ASSERT_TRUE(t.state(0, 5.0, p, v));
  EXPECT_NEAR(p.y(), 252.5, 1.0);
  EXPECT_NEAR(p.z(), -100.0, 1e-9);
  EXPECT_NEAR(v.y(), 50.0, 1e-9);
  EXPECT_FALSE(t.state(0, 10.5, p, v));

  std::istringstream missing("time,icao24,lat,lon\n0,a,1,2\n");
  EXPECT_THROW(AdsbTraffic::read(missing, o), std::runtime_error);
  std::istringstream backwards("time,icao24,lat,lon,geoaltitude,velocity,heading,vertrate\n5,a,1,2,3,4,5,6\n4,a,1,2,3,4,5,6\n");
  EXPECT_THROW(AdsbTraffic::read(backwards, o), std::runtime_error);
  // An aircraft that is nowhere would never come close to anyone.
  for (const char* row : {"0,a,nan,2,3,4,5,6", "0,a,1,2,3,inf,5,6", "nan,a,1,2,3,4,5,6"}) {
    std::istringstream nowhere(std::string("time,icao24,lat,lon,geoaltitude,velocity,heading,vertrate\n") + row + "\n");
    EXPECT_THROW(AdsbTraffic::read(nowhere, o), std::runtime_error) << row;
  }
}

TEST(Utm, AdsbInDropsQuantisesAndExpires) {
  const GeoOrigin o{32.7767, -117.2283, 0.0};
  std::ostringstream text;
  text << "time,icao24,lat,lon,geoaltitude,velocity,heading,vertrate\n";
  for (int k = 0; k <= 1000; ++k) text << k << ",abc123,32.7767,-117.2283,104,0,0,0\n";
  std::istringstream csv(text.str());
  const AdsbTraffic t = AdsbTraffic::read(csv, o);
  AdsbReceiver rx({15000.0, 0.2, 15.0}, 7);
  for (int k = 0; k <= 1000; ++k) rx.receive(k, Vec3::Zero(), t);
  EXPECT_NEAR(rx.dropped() / 1001.0, 0.2, 0.04);
  const auto nb = rx.neighbours(1000.0);
  ASSERT_EQ(nb.size(), 1u);
  EXPECT_NEAR(nb[0].p.z(), -106.68, 1e-9);  // 104 m reported in 25 ft steps: 14 x 7.62 m
  EXPECT_FALSE(nb[0].gives_way);
  EXPECT_TRUE(rx.neighbours(1000.0 + AdsbReceiver::kExpiry + 1.0).empty());

  AdsbReceiver far({500.0, 0.0, 15.0}, 7);
  far.receive(0.0, Vec3(1000.0, 0.0, 0.0), t);
  EXPECT_EQ(far.received(), 0);
}

TEST(Utm, RemoteIdEncodesF3411Fields) {
  const GeoOrigin o{32.7767, -117.2283, 3.0};
  const RemoteIdMessage m = remoteId(3725.37, "KSTRA0000000001", "OP-1", o, Vec3(10, 20, 0), Vec3(110, 20, -40.2),
                                     Vec3(0.0, -8.1, -1.3), 1.0, 1.0, 0.2, true);
  EXPECT_EQ(m.status, 2);
  EXPECT_EQ(m.track, 270);
  EXPECT_DOUBLE_EQ(m.speed, 8.0);
  EXPECT_DOUBLE_EQ(m.vertical_speed, 1.5);
  EXPECT_DOUBLE_EQ(m.height, 40.0);
  EXPECT_DOUBLE_EQ(m.geodetic_alt, 43.0);
  EXPECT_EQ(m.timestamp, 1253);  // 125.3 s past the hour
  EXPECT_EQ(m.h_accuracy, 11);   // 2.45 m (95 %) is under 3 m
  EXPECT_EQ(m.v_accuracy, 5);
  EXPECT_EQ(m.speed_accuracy, 3);
  EXPECT_NEAR(m.lat, o.toGeo(Vec3(110, 20, 0))[0], 1e-7);
  EXPECT_NEAR(m.operator_lat, o.toGeo(Vec3(10, 20, 0))[0], 1e-7);
  EXPECT_EQ(horizontalAccuracy(0.5), 12);
  EXPECT_EQ(horizontalAccuracy(25.0), 9);
  EXPECT_EQ(horizontalAccuracy(1e5), 0);
  EXPECT_EQ(remoteId(0, "x", "y", o, Vec3::Zero(), Vec3::Zero(), Vec3::Zero(), 1, 1, 1, false).status, 1);
}
