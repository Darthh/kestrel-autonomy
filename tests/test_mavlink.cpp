#include <gtest/gtest.h>

#include <cmath>
#include <string>

#include "kestrel/mavlink.hpp"

using namespace kestrel::mavlink;

namespace {

HilActuatorControls actuators() {
  HilActuatorControls m;
  m.time_usec = 123456789012ULL;
  m.flags = 1;
  for (std::size_t i = 0; i < 4; ++i) m.controls[i] = 0.25f * static_cast<float>(i + 1);
  m.mode = 129;
  return m;
}

std::vector<Frame> parseAll(const std::vector<std::uint8_t>& bytes, Parser& p) {
  std::vector<Frame> out;
  p.feed(bytes.data(), bytes.size());
  while (auto f = p.next()) out.push_back(*f);
  return out;
}

}  // namespace

TEST(Mavlink, CrcIsCrc16Mcrf4xx) {
  const std::string check = "123456789";
  EXPECT_EQ(crcX25(reinterpret_cast<const std::uint8_t*>(check.data()), check.size()), 0x6F91);
}

TEST(Mavlink, EveryMessageRoundTripsAndCutZerosComeBack) {
  HilSensor s;
  s.time_usec = 4000;
  s.zacc = -9.80665f;
  s.xmag = 0.21f;
  s.abs_pressure = 955.5f;
  s.fields_updated = 0x1BFF;  // id (the last byte) is 0, so the frame is cut short
  const auto bytes = encode(s, 7, 42, 1);
  EXPECT_EQ(bytes[1], 62);  // 65 bytes less the trailing zeros: fields_updated's top two bytes and id
  Parser p;
  const auto frames = parseAll(bytes, p);
  ASSERT_EQ(frames.size(), 1u);
  EXPECT_EQ(frames[0].seq, 7);
  EXPECT_EQ(frames[0].sysid, 42);
  const auto back = decode<HilSensor>(frames[0]);
  ASSERT_TRUE(back);
  EXPECT_EQ(back->time_usec, s.time_usec);
  EXPECT_EQ(back->zacc, s.zacc);
  EXPECT_EQ(back->abs_pressure, s.abs_pressure);
  EXPECT_EQ(back->fields_updated, s.fields_updated);
  EXPECT_EQ(back->id, 0);
  EXPECT_FALSE(decode<HilGps>(frames[0]));

  const auto a = decode<HilActuatorControls>(parseAll(encode(actuators(), 0, 1, 1), p).at(0));
  ASSERT_TRUE(a);
  EXPECT_EQ(a->time_usec, actuators().time_usec);
  EXPECT_EQ(a->controls, actuators().controls);
  EXPECT_EQ(a->mode, 129);

  HilGps g;
  g.lat = 473977420;
  g.lon = 85455940;
  g.alt = 488000;
  g.vd = -150;
  g.fix_type = 3;
  const auto gb = decode<HilGps>(parseAll(encode(g, 0, 1, 1), p).at(0));
  ASSERT_TRUE(gb);
  EXPECT_EQ(gb->lat, g.lat);
  EXPECT_EQ(gb->vd, g.vd);
  EXPECT_EQ(gb->cog, 65535);
  EXPECT_EQ(p.dropped(), 0u);
}

TEST(Mavlink, DropsCorruptedFramesAndResyncsOnTheNext) {
  std::vector<std::uint8_t> stream = {0x00, 0xFD, 0x13, 0xFE, 0x42};  // garbage, with a stray start byte
  for (int i = 0; i < 3; ++i) {
    auto f = encode(actuators(), static_cast<std::uint8_t>(i), 1, 1);
    if (i == 1) f[20] ^= 0x10;  // a flipped bit in the middle frame's payload
    stream.insert(stream.end(), f.begin(), f.end());
  }
  auto unknown = encode(Frame{0, 1, 1, 9999, {1, 2, 3}});  // a message the parser cannot check
  stream.insert(stream.end(), unknown.begin(), unknown.end());
  // Byte by byte, as a slow link delivers it.
  Parser p;
  std::vector<int> seqs;
  for (std::uint8_t b : stream) {
    p.feed(&b, 1);
    while (auto f = p.next()) seqs.push_back(f->seq);
  }
  EXPECT_EQ(seqs, (std::vector<int>{0, 2}));
  EXPECT_GE(p.dropped(), 2u);
}

TEST(Mavlink, RejectsUnknownIncompatibilityFlagsAndReadsSignedFrames) {
  auto f = encode(Heartbeat{}, 0, 1, 1);
  auto flagged = f;
  flagged[2] = 0x02;
  Parser p;
  EXPECT_TRUE(parseAll(flagged, p).empty());
  // A signed frame: flag 0x01 and 13 signature bytes after the CRC, which covers the flag byte.
  auto signed_frame = f;
  signed_frame[2] = 0x01;
  signed_frame.resize(signed_frame.size() - 2);
  std::uint16_t crc = crcX25(signed_frame.data() + 1, signed_frame.size() - 1);
  const std::uint8_t extra = 50;
  crc = crcX25(&extra, 1, crc);
  signed_frame.push_back(static_cast<std::uint8_t>(crc));
  signed_frame.push_back(static_cast<std::uint8_t>(crc >> 8));
  signed_frame.insert(signed_frame.end(), 13, 0xAB);
  const auto frames = parseAll(signed_frame, p);
  ASSERT_EQ(frames.size(), 1u);
  EXPECT_TRUE(decode<Heartbeat>(frames[0]));
}

namespace {

// A ground station (system 255, component 190) talking to the vehicle (42, 1).
struct Gcs {
  MissionServer vehicle{42, 1};
  std::uint8_t seq = 0, gcs_seq = 0;
  MissionServer::Reply last;
  template <class M>
  std::vector<Frame> send(M msg) {
    Parser p;
    const auto bytes = encode(msg, gcs_seq++, 255, 190);
    p.feed(bytes.data(), bytes.size());
    last = vehicle.handle(*p.next(), seq);
    std::vector<Frame> out;
    for (const auto& b : last.frames) {
      Parser q;
      q.feed(b.data(), b.size());
      out.push_back(*q.next());
    }
    return out;
  }
};

MissionItemInt item(std::uint16_t seq, std::uint16_t command, double north, double east, float height) {
  MissionItemInt m;
  m.seq = seq;
  m.command = command;
  m.frame = 6;  // MAV_FRAME_GLOBAL_RELATIVE_ALT_INT
  m.target_system = 42;
  m.x = static_cast<std::int32_t>(std::lround((47.0 + north / 6378137.0 * 180.0 / kestrel::kPi) * 1e7));
  m.y = static_cast<std::int32_t>(std::lround((8.0 + east / (6378137.0 * std::cos(47.0 * kestrel::kPi / 180.0)) * 180.0 / kestrel::kPi) * 1e7));
  m.z = height;
  return m;
}

}  // namespace

TEST(Mavlink, MissionUploadIsRequestedItemByItemAndDownloadsBack) {
  Gcs g;
  MissionCount count;
  count.count = 3, count.target_system = 42;
  auto out = g.send(count);
  ASSERT_EQ(out.size(), 1u);
  auto req = decode<MissionRequestInt>(out[0]);
  ASSERT_TRUE(req);
  EXPECT_EQ(req->seq, 0);
  EXPECT_EQ(req->target_system, 255);
  EXPECT_EQ(req->target_component, 190);
  EXPECT_EQ(out[0].sysid, 42);

  const std::vector<MissionItemInt> plan = {item(0, kNavTakeoff, 0, 0, 20), item(1, kNavWaypoint, 100, 50, 30),
                                            item(2, kNavReturnToLaunch, 0, 0, 0)};
  out = g.send(plan[0]);
  EXPECT_EQ(decode<MissionRequestInt>(out.at(0))->seq, 1);
  out = g.send(plan[0]);  // a repeat (the request was lost): ask again for the one needed
  EXPECT_EQ(decode<MissionRequestInt>(out.at(0))->seq, 1);
  out = g.send(plan[2]);  // out of order
  EXPECT_EQ(decode<MissionRequestInt>(out.at(0))->seq, 1);
  out = g.send(plan[1]);
  EXPECT_EQ(decode<MissionRequestInt>(out.at(0))->seq, 2);
  EXPECT_FALSE(g.last.uploaded);
  out = g.send(plan[2]);
  auto ack = decode<MissionAck>(out.at(0));
  ASSERT_TRUE(ack);
  EXPECT_EQ(ack->type, kMissionAccepted);
  EXPECT_TRUE(g.last.uploaded);
  ASSERT_EQ(g.vehicle.mission().size(), 3u);

  const FlightPlan fp = toFlightPlan(g.vehicle.mission(), 47.0, 8.0);
  EXPECT_EQ(fp.takeoff, 20.0);
  EXPECT_EQ(fp.end, "rtl");
  ASSERT_EQ(fp.waypoints.size(), 1u);
  EXPECT_NEAR(fp.waypoints[0].x(), 100.0, 0.02);  // degE7 is 1 cm
  EXPECT_NEAR(fp.waypoints[0].y(), 50.0, 0.02);
  EXPECT_NEAR(fp.waypoints[0].z(), -30.0, 1e-6);

  MissionRequestList list;
  list.target_system = 42;
  out = g.send(list);
  EXPECT_EQ(decode<MissionCount>(out.at(0))->count, 3);
  MissionRequestInt want;
  want.seq = 1, want.target_system = 42;
  out = g.send(want);
  const auto back = decode<MissionItemInt>(out.at(0));
  ASSERT_TRUE(back);
  EXPECT_EQ(back->x, plan[1].x);
  EXPECT_EQ(back->z, plan[1].z);
  EXPECT_EQ(back->target_system, 255);
  want.seq = 3;
  EXPECT_EQ(decode<MissionAck>(g.send(want).at(0))->type, 13);  // MAV_MISSION_INVALID_SEQUENCE

  list.mission_type = 1;  // the geofence list is always empty
  EXPECT_EQ(decode<MissionCount>(g.send(list).at(0))->count, 0);
  MissionClearAll clear;
  clear.target_system = 42;
  EXPECT_EQ(decode<MissionAck>(g.send(clear).at(0))->type, kMissionAccepted);
  EXPECT_TRUE(g.vehicle.mission().empty());
}

TEST(Mavlink, MissionUploadRejectsWhatKestrelCannotFly) {
  auto upload = [](std::vector<MissionItemInt> items) {
    Gcs g;
    MissionCount count;
    count.count = static_cast<std::uint16_t>(items.size()), count.target_system = 42;
    auto out = g.send(count);
    for (const auto& it : items) out = g.send(it);
    return decode<MissionAck>(out.at(0))->type;
  };
  auto loiter = item(0, 17, 10, 10, 30);  // NAV_LOITER_UNLIM
  EXPECT_EQ(upload({loiter}), kMissionUnsupported);
  auto amsl = item(0, kNavWaypoint, 10, 10, 30);
  amsl.frame = 5;  // MAV_FRAME_GLOBAL_INT: heights above sea level
  EXPECT_EQ(upload({amsl}), kMissionUnsupportedFrame);
  EXPECT_EQ(upload({item(0, kNavLand, 10, 10, 0), item(1, kNavWaypoint, 20, 20, 30)}), kMissionInvalid);
  EXPECT_EQ(upload({item(0, kNavWaypoint, 10, 10, 0)}), kMissionInvalid);
  EXPECT_EQ(upload({item(0, kNavWaypoint, 10, 10, 30), item(1, kNavTakeoff, 0, 0, 20)}), kMissionInvalid);

  // A land item with a position flies there at the last height first; without one, lands at the last waypoint.
  const FlightPlan land = toFlightPlan({item(0, kNavWaypoint, 10, 10, 30), item(1, kNavLand, 50, -20, 0)}, 47.0, 8.0);
  EXPECT_EQ(land.end, "land");
  ASSERT_EQ(land.waypoints.size(), 2u);
  EXPECT_NEAR(land.waypoints[1].x(), 50.0, 0.02);
  EXPECT_NEAR(land.waypoints[1].z(), -30.0, 1e-6);
  EXPECT_EQ(toFlightPlan({item(0, kNavWaypoint, 10, 10, 30)}, 47.0, 8.0).end, "hold");
}

TEST(Mavlink, CommandsGoToTheCallerAndOtherSystemsAreIgnored) {
  Gcs g;
  CommandLong arm;
  arm.command = kArmDisarm, arm.param1 = 1.0f, arm.target_system = 42, arm.target_component = 1;
  EXPECT_TRUE(g.send(arm).empty());
  ASSERT_TRUE(g.last.command);
  EXPECT_EQ(g.last.command->command, kArmDisarm);
  EXPECT_EQ(g.last.command->param1, 1.0f);
  arm.target_system = 7;
  g.send(arm);
  EXPECT_FALSE(g.last.command);
  MissionCount count;
  count.count = 2, count.target_system = 7;
  EXPECT_TRUE(g.send(count).empty());
}
