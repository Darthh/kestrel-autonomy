#include "kestrel/mavlink.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>

#include "kestrel/sha256.hpp"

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
    case SysStatus::kId: return 124;
    case MissionRequestList::kId: return 132;
    case MissionCount::kId: return 221;
    case MissionClearAll::kId: return 232;
    case MissionAck::kId: return 153;
    case MissionRequestInt::kId: return 196;
    case MissionItemInt::kId: return 38;
    case CommandAck::kId: return 143;
    case Attitude::kId: return 39;
    case GlobalPositionInt::kId: return 104;
    case LandingTarget::kId: return 200;
    case CommandLong::kId: return 152;
    case HilActuatorControls::kId: return 47;
    case HilSensor::kId: return 108;
    case HilGps::kId: return 124;
    case HilStateQuaternion::kId: return 4;
    default: return -1;
  }
}

namespace {

// The 6 signature bytes for `frame` (everything up to and including the CRC, link ID and timestamp).
std::array<std::uint8_t, 6> signature(const std::array<std::uint8_t, 32>& key, const std::uint8_t* frame, std::size_t size) {
  std::vector<std::uint8_t> m(key.begin(), key.end());
  m.insert(m.end(), frame, frame + size);
  const auto h = sha256(m.data(), m.size());
  std::array<std::uint8_t, 6> sig{};
  std::copy(h.begin(), h.begin() + 6, sig.begin());
  return sig;
}

}  // namespace

std::uint64_t signingTime() {
  constexpr std::int64_t kEpoch2015 = 1420070400;  // 2015-01-01 00:00 UTC in Unix seconds
  const auto us = std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
  return static_cast<std::uint64_t>(std::max<std::int64_t>(0, us / 10 - kEpoch2015 * 100000));
}

std::vector<std::uint8_t> encode(const Frame& frame, Signing* signing) {
  std::size_t len = frame.payload.size();
  while (len > 1 && frame.payload[len - 1] == 0) --len;  // keep at least one byte
  if (len > 255) len = 255;
  std::vector<std::uint8_t> out{kStx, static_cast<std::uint8_t>(len), static_cast<std::uint8_t>(signing ? 1 : 0), 0, frame.seq,
                                frame.sysid, frame.compid, static_cast<std::uint8_t>(frame.msgid),
                                static_cast<std::uint8_t>(frame.msgid >> 8), static_cast<std::uint8_t>(frame.msgid >> 16)};
  out.insert(out.end(), frame.payload.begin(), frame.payload.begin() + static_cast<std::ptrdiff_t>(len));
  std::uint16_t crc = crcX25(out.data() + 1, out.size() - 1);
  const std::uint8_t extra = static_cast<std::uint8_t>(crcExtra(frame.msgid));
  crc = crcX25(&extra, 1, crc);
  out.push_back(static_cast<std::uint8_t>(crc));
  out.push_back(static_cast<std::uint8_t>(crc >> 8));
  if (signing) {
    const std::uint64_t ts = ++signing->timestamp;
    // Our own stream too, so a frame of ours reflected back by someone holds no newer timestamp: a replay.
    signing->streams[std::uint32_t(frame.sysid) << 16 | std::uint32_t(frame.compid) << 8 | signing->link_id] = ts;
    out.push_back(signing->link_id);
    for (int i = 0; i < 6; ++i) out.push_back(static_cast<std::uint8_t>(ts >> (8 * i)));
    const auto sig = signature(signing->key, out.data(), out.size());
    out.insert(out.end(), sig.begin(), sig.end());
  }
  return out;
}

const char* Signing::check(const Frame& frame) {
  if (frame.wire.size() < 13) return "unsigned";
  const std::size_t signed_size = frame.wire.size() - 6;  // frame, link ID, timestamp
  const auto sig = signature(key, frame.wire.data(), signed_size);
  std::uint8_t diff = 0;  // constant time, so the comparison does not leak how many bytes matched
  for (std::size_t i = 0; i < 6; ++i) diff |= static_cast<std::uint8_t>(sig[i] ^ frame.wire[signed_size + i]);
  if (diff != 0) return "bad signature";
  const std::uint8_t link = frame.wire[signed_size - 7];
  std::uint64_t ts = 0;
  for (std::size_t i = 0; i < 6; ++i) ts |= std::uint64_t(frame.wire[signed_size - 6 + i]) << (8 * i);
  const std::uint32_t stream = std::uint32_t(frame.sysid) << 16 | std::uint32_t(frame.compid) << 8 | link;
  const auto last = streams.find(stream);
  if (last == streams.end() ? ts + 6000000 < timestamp : ts <= last->second) return "replay";  // 6e6: one minute
  streams[stream] = ts;
  timestamp = std::max(timestamp, ts);
  return nullptr;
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
            std::vector<std::uint8_t>(buf_.begin() + kHeader, buf_.begin() + static_cast<std::ptrdiff_t>(kHeader + len)), {}};
    if ((incompat & 1) != 0) f.wire.assign(buf_.begin(), buf_.begin() + static_cast<std::ptrdiff_t>(total));
    buf_.erase(buf_.begin(), buf_.begin() + static_cast<std::ptrdiff_t>(total));
    return f;
  }
  return std::nullopt;
}

FlightPlan toFlightPlan(const std::vector<MissionItemInt>& items, double lat0, double lon0) {
  constexpr double kEarthRadius = 6378137.0;
  const double rad = kPi / 180.0;
  FlightPlan plan;
  for (std::size_t i = 0; i < items.size(); ++i) {
    const MissionItemInt& it = items[i];
    const std::string at = "item " + std::to_string(i) + ": ";
    if (plan.end != "hold") throw PlanError(kMissionInvalid, at + "nothing may follow a land or return-to-launch item");
    const bool relative = it.frame == 3 || it.frame == 6;  // MAV_FRAME_GLOBAL_RELATIVE_ALT, _INT
    const bool positioned = it.command == kNavWaypoint || (it.command == kNavLand && (it.x != 0 || it.y != 0));
    if ((positioned || it.command == kNavTakeoff) && !relative) {
      throw PlanError(kMissionUnsupportedFrame, at + "positions need a relative-altitude global frame (3 or 6)");
    }
    Vec3 p((it.x * 1e-7 - lat0) * rad * kEarthRadius, (it.y * 1e-7 - lon0) * rad * kEarthRadius * std::cos(lat0 * rad), -it.z);
    switch (it.command) {
      case kNavTakeoff:
        if (!plan.waypoints.empty()) throw PlanError(kMissionInvalid, at + "the takeoff comes before the waypoints");
        if (!(it.z > 0.0f)) throw PlanError(kMissionInvalid, at + "takeoff height must be above 0");
        plan.takeoff = it.z;
        continue;
      case kNavWaypoint:
        break;
      case kNavLand:
        plan.end = "land";
        if (!positioned) continue;  // land where the last waypoint is
        p.z() = plan.waypoints.empty() ? -plan.takeoff : plan.waypoints.back().z();  // fly there at the last height
        break;
      case kNavReturnToLaunch:
        plan.end = "rtl";
        continue;
      default:
        throw PlanError(kMissionUnsupported, at + "command " + std::to_string(it.command) + " is not supported");
    }
    if (!(p.z() < 0.0)) throw PlanError(kMissionInvalid, at + "waypoint height must be above 0");
    plan.waypoints.push_back(p);
  }
  return plan;
}

MissionServer::Reply MissionServer::handle(const Frame& frame, std::uint8_t& seq) {
  Reply r;
  auto send = [&](auto msg) {
    msg.target_system = frame.sysid;
    msg.target_component = frame.compid;
    r.frames.push_back(encode(msg, seq++, sysid_, compid_, signing_));
  };
  auto ack = [&](std::uint8_t type, std::uint8_t mission_type) {
    MissionAck a;
    a.type = type;
    a.mission_type = mission_type;
    send(a);
  };
  auto request = [&](std::size_t n) {
    MissionRequestInt q;
    q.seq = static_cast<std::uint16_t>(n);
    send(q);
  };
  auto ours = [&](std::uint8_t target) { return target == sysid_ || target == 0; };

  if (auto count = decode<MissionCount>(frame); count && ours(count->target_system)) {
    expected_ = 0;
    incoming_.clear();
    if (count->mission_type != 0) {
      ack(count->count == 0 ? kMissionAccepted : kMissionUnsupported, count->mission_type);  // no geofence or rally points
    } else if (count->count == 0) {
      mission_.clear();
      r.uploaded = true;
      ack(kMissionAccepted, 0);
    } else {
      expected_ = count->count;
      request(0);
    }
  } else if (auto item = decode<MissionItemInt>(frame); item && ours(item->target_system) && expected_ > 0) {
    if (item->mission_type == 0 && item->seq == incoming_.size()) incoming_.push_back(*item);
    if (incoming_.size() < expected_) {
      request(incoming_.size());  // the next one, or again the one needed after a repeat or a skip
    } else {
      expected_ = 0;
      try {
        toFlightPlan(incoming_, 0.0, 0.0);  // only to check it
        mission_ = std::move(incoming_);
        r.uploaded = true;
        ack(kMissionAccepted, 0);
      } catch (const PlanError& e) {
        ack(e.result, 0);
      }
      incoming_.clear();
    }
  } else if (auto list = decode<MissionRequestList>(frame); list && ours(list->target_system)) {
    MissionCount c;
    c.count = list->mission_type == 0 ? static_cast<std::uint16_t>(mission_.size()) : 0;
    c.mission_type = list->mission_type;
    send(c);
  } else if (auto want = decode<MissionRequestInt>(frame); want && ours(want->target_system)) {
    if (want->mission_type == 0 && want->seq < mission_.size()) {
      send(mission_[want->seq]);
    } else {
      ack(13, want->mission_type);  // MAV_MISSION_INVALID_SEQUENCE
    }
  } else if (auto clear = decode<MissionClearAll>(frame); clear && ours(clear->target_system)) {
    if (clear->mission_type == 0) {
      mission_.clear();
      r.uploaded = true;
    }
    ack(kMissionAccepted, clear->mission_type);
  } else if (auto command = decode<CommandLong>(frame); command && ours(command->target_system)) {
    r.command = *command;
  }
  return r;
}

}  // namespace kestrel::mavlink
