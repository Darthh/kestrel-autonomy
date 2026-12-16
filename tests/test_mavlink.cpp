#include <gtest/gtest.h>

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
