#include "kestrel/mavlink.hpp"

namespace kestrel::mavlink {

std::uint16_t crcX25(const std::uint8_t* data, std::size_t size, std::uint16_t crc) {
  for (std::size_t i = 0; i < size; ++i) {
    std::uint8_t t = data[i] ^ static_cast<std::uint8_t>(crc & 0xFF);
    t ^= static_cast<std::uint8_t>(t << 4);
    crc = static_cast<std::uint16_t>((crc >> 8) ^ (t << 8) ^ (t << 3) ^ (t >> 4));
  }
  return crc;
}

int crcExtra(std::uint32_t msgid) {
  switch (msgid) {
    case Heartbeat::kId: return 50;
    case Attitude::kId: return 39;
    case GlobalPositionInt::kId: return 104;
    case kCommandLong: return 152;
    case HilActuatorControls::kId: return 47;
    case HilSensor::kId: return 108;
    case HilGps::kId: return 124;
    case HilStateQuaternion::kId: return 4;
    default: return -1;
  }
}

std::vector<std::uint8_t> encode(const Frame& frame) {
  std::size_t len = frame.payload.size();
  while (len > 1 && frame.payload[len - 1] == 0) --len;  // keep at least one byte
  if (len > 255) len = 255;
  std::vector<std::uint8_t> out{kStx, static_cast<std::uint8_t>(len), 0, 0, frame.seq, frame.sysid, frame.compid,
                                static_cast<std::uint8_t>(frame.msgid), static_cast<std::uint8_t>(frame.msgid >> 8),
                                static_cast<std::uint8_t>(frame.msgid >> 16)};
  out.insert(out.end(), frame.payload.begin(), frame.payload.begin() + static_cast<std::ptrdiff_t>(len));
  std::uint16_t crc = crcX25(out.data() + 1, out.size() - 1);
  const std::uint8_t extra = static_cast<std::uint8_t>(crcExtra(frame.msgid));
  crc = crcX25(&extra, 1, crc);
  out.push_back(static_cast<std::uint8_t>(crc));
  out.push_back(static_cast<std::uint8_t>(crc >> 8));
  return out;
}

std::optional<Frame> Parser::next() {
  constexpr std::size_t kHeader = 10;
  while (!buf_.empty()) {
    if (buf_[0] != kStx) {
      buf_.erase(buf_.begin());
      continue;
    }
    if (buf_.size() < kHeader) return std::nullopt;
    const std::size_t len = buf_[1];
    const std::uint8_t incompat = buf_[2];
    const std::size_t total = kHeader + len + 2 + ((incompat & 1) != 0 ? 13 : 0);
    if (buf_.size() < total) return std::nullopt;
    const std::uint32_t msgid = buf_[7] | (std::uint32_t(buf_[8]) << 8) | (std::uint32_t(buf_[9]) << 16);
    const int extra = crcExtra(msgid);
    bool ok = (incompat & ~1) == 0 && extra >= 0;
    if (ok) {
      std::uint16_t crc = crcX25(buf_.data() + 1, kHeader - 1 + len);
      const std::uint8_t e = static_cast<std::uint8_t>(extra);
      crc = crcX25(&e, 1, crc);
      ok = buf_[kHeader + len] == (crc & 0xFF) && buf_[kHeader + len + 1] == (crc >> 8);
    }
    if (!ok) {  // not a frame after all, or a damaged one: look for the next start byte
      ++dropped_;
      buf_.erase(buf_.begin());
      continue;
    }
    Frame f{buf_[4], buf_[5], buf_[6], msgid,
            std::vector<std::uint8_t>(buf_.begin() + kHeader, buf_.begin() + static_cast<std::ptrdiff_t>(kHeader + len))};
    buf_.erase(buf_.begin(), buf_.begin() + static_cast<std::ptrdiff_t>(total));
    return f;
  }
  return std::nullopt;
}

}  // namespace kestrel::mavlink
