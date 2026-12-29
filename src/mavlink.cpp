#include "kestrel/mavlink.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <stdexcept>
#include <utility>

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
    case CommandInt::kId: return 158;
    case SetPositionTargetLocalNed::kId: return 143;
    case SetPositionTargetGlobalInt::kId: return 5;
    case ParamRequestRead::kId: return 214;
    case ParamRequestList::kId: return 159;
    case ParamValue::kId: return 220;
    case ParamSet::kId: return 168;
    case LocalPositionNed::kId: return 185;
    case GpsRawInt::kId: return 24;
    case HomePosition::kId: return 104;
    case ExtendedSysState::kId: return 130;
    case AutopilotVersion::kId: return 178;
    case EstimatorStatus::kId: return 163;
    case EkfStatusReport::kId: return 71;
    case DistanceSensor::kId: return 85;
    case StatusText::kId: return 83;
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

std::array<std::uint8_t, 32> readSigningKey(const std::string& path) {
  std::ifstream in(path);
  std::string hex;
  in >> hex;
  if (hex.rfind("\xEF\xBB\xBF", 0) == 0) hex.erase(0, 3);  // a UTF-8 byte-order mark, as Windows PowerShell 5 writes
  if (hex.size() != 64 || hex.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos) {
    throw std::invalid_argument("--signing-key wants a file holding the 32-byte key as 64 hex digits: " + path);
  }
  std::array<std::uint8_t, 32> key{};
  for (std::size_t i = 0; i < key.size(); ++i) key[i] = static_cast<std::uint8_t>(std::stoi(hex.substr(2 * i, 2), nullptr, 16));
  return key;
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
  const int extra_int = crcExtra(frame.msgid);
  if (extra_int < 0) throw std::invalid_argument("unknown MAVLink message id: " + std::to_string(frame.msgid));
  const std::uint8_t extra = static_cast<std::uint8_t>(extra_int);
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

void Parser::feed(const std::uint8_t* data, std::size_t size) {
  if (size >= kMaxBuffer) {
    dropped_ += buf_.size() + (size - kMaxBuffer);
    buf_.assign(data + (size - kMaxBuffer), data + size);
    return;
  }
  if (buf_.size() + size > kMaxBuffer) {
    const std::size_t excess = buf_.size() + size - kMaxBuffer;
    buf_.erase(buf_.begin(), buf_.begin() + static_cast<std::ptrdiff_t>(excess));
    dropped_ += excess;
  }
  buf_.insert(buf_.end(), data, data + size);
}

std::optional<Frame> Parser::next() {
  constexpr std::size_t kHeader = 10;
  std::size_t pos = 0;
  const auto trim = [&]() {
    if (pos > 0) buf_.erase(buf_.begin(), buf_.begin() + static_cast<std::ptrdiff_t>(pos));
  };
  while (pos < buf_.size()) {
    if (buf_[pos] != kStx) {
      ++pos;
      continue;
    }
    const std::size_t avail = buf_.size() - pos;
    if (avail < kHeader) {
      trim();
      return std::nullopt;
    }
    const std::size_t len = buf_[pos + 1];
    const std::uint8_t incompat = buf_[pos + 2];
    const std::size_t total = kHeader + len + 2 + ((incompat & 1) != 0 ? 13 : 0);
    if (avail < total) {
      trim();
      return std::nullopt;
    }
    const std::uint32_t msgid = buf_[pos + 7] | (std::uint32_t(buf_[pos + 8]) << 8) | (std::uint32_t(buf_[pos + 9]) << 16);
    const int extra = crcExtra(msgid);
    bool ok = (incompat & ~1) == 0 && extra >= 0;
    if (ok) {
      std::uint16_t crc = crcX25(buf_.data() + pos + 1, kHeader - 1 + len);
      const std::uint8_t e = static_cast<std::uint8_t>(extra);
      crc = crcX25(&e, 1, crc);
      ok = buf_[pos + kHeader + len] == (crc & 0xFF) && buf_[pos + kHeader + len + 1] == (crc >> 8);
    }
    if (!ok) {  // not a frame after all, or a damaged one: look for the next start byte
      ++dropped_;
      ++pos;
      continue;
    }
    const auto begin = buf_.begin() + static_cast<std::ptrdiff_t>(pos);
    Frame f{buf_[pos + 4], buf_[pos + 5], buf_[pos + 6], msgid,
            std::vector<std::uint8_t>(begin + kHeader, begin + static_cast<std::ptrdiff_t>(kHeader + len)), {}};
    if ((incompat & 1) != 0) f.wire.assign(begin, begin + static_cast<std::ptrdiff_t>(total));
    pos += total;
    trim();
    return f;
  }
  trim();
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
    const bool terrain = it.frame == 10 || it.frame == 11;              // MAV_FRAME_GLOBAL_TERRAIN_ALT, _INT
    const bool relative = terrain || it.frame == 3 || it.frame == 6;  // MAV_FRAME_GLOBAL_RELATIVE_ALT, _INT
    const bool positioned = it.command == kNavWaypoint || (it.command == kNavLand && (it.x != 0 || it.y != 0));
    if ((positioned || it.command == kNavTakeoff) && !relative) {
      throw PlanError(kMissionUnsupportedFrame, at + "positions need a height above home (frame 3 or 6) or above the terrain (10 or 11)");
    }
    Vec3 p((it.x * 1e-7 - lat0) * rad * kEarthRadius, (it.y * 1e-7 - lon0) * rad * kEarthRadius * std::cos(lat0 * rad), -it.z);
    switch (it.command) {
      case kNavTakeoff:
        if (!plan.waypoints.empty()) throw PlanError(kMissionInvalid, at + "the takeoff comes before the waypoints");
        if (!(it.z > 0.0f)) throw PlanError(kMissionInvalid, at + "takeoff height must be above 0");
        plan.takeoff = it.z;
        continue;
      case kNavWaypoint:
        if (it.param1 > 0.0f) throw PlanError(kMissionUnsupported, at + "waiting at a waypoint is not supported");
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
    if (!plan.waypoints.empty() && plan.terrain != terrain) throw PlanError(kMissionUnsupportedFrame, at + "heights above home and above the terrain cannot be mixed");
    plan.terrain = terrain;
    plan.waypoints.push_back(p);
  }
  return plan;
}

std::string toFenceAreas(const std::vector<MissionItemInt>& items, double lat0, double lon0) {
  constexpr double kEarthRadius = 6378137.0;
  const double rad = kPi / 180.0;
  std::string areas;
  const auto number = [](double v) {
    char buf[32];
    std::snprintf(buf, sizeof buf, " %.2f", v);
    return std::string(buf);
  };
  const auto local = [&](const MissionItemInt& it) {
    return number((it.x * 1e-7 - lat0) * rad * kEarthRadius) + number((it.y * 1e-7 - lon0) * rad * kEarthRadius * std::cos(lat0 * rad));
  };
  int count = 0;
  for (std::size_t i = 0; i < items.size();) {
    const MissionItemInt& it = items[i];
    if (++count > 32) throw PlanError(kMissionInvalid, "a fence has at most 32 areas");
    const std::string at = "fence item " + std::to_string(i) + ": ";
    if (it.frame != 0 && it.frame != 3 && it.frame != 5 && it.frame != 6) throw PlanError(kMissionUnsupportedFrame, at + "positions need a global frame");
    areas += areas.empty() ? "" : ", ";
    if (it.command == kFenceCircleIn || it.command == kFenceCircleOut) {
      if (!(it.param1 > 0.0f && it.param1 <= 1e5f)) throw PlanError(kMissionInvalid, at + "a circle needs a radius");
      areas += (it.command == kFenceCircleIn ? "in_circle" : "out_circle") + local(it) + number(it.param1);
      ++i;
    } else if (it.command == kFenceCornerIn || it.command == kFenceCornerOut) {
      const auto corners = static_cast<std::size_t>(it.param1 >= 3.0f && it.param1 <= 128.0f ? it.param1 : 0.0f);
      if (corners == 0 || i + corners > items.size()) throw PlanError(kMissionInvalid, at + "a polygon has 3 to 128 corners");
      areas += it.command == kFenceCornerIn ? "in" : "out";
      for (std::size_t k = 0; k < corners; ++k, ++i) {
        if (items[i].command != it.command || items[i].param1 != it.param1) throw PlanError(kMissionInvalid, at + "its corners are interrupted");
        areas += local(items[i]);
      }
    } else {
      throw PlanError(kMissionUnsupported, at + "command " + std::to_string(it.command) + " is not supported");
    }
  }
  return areas;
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
    q.mission_type = incoming_type_;
    send(q);
  };
  // Take a list into use and answer for it. One that is refused leaves the old list in place.
  auto adopt = [&](std::uint8_t type, std::vector<MissionItemInt> items) -> std::uint8_t {
    try {
      if (type == 0) {
        toFlightPlan(items, 0.0, 0.0);  // only to check it
        if (use_plan) use_plan(items);
      } else {
        toFenceAreas(items, 0.0, 0.0);
        if (use_fence) use_fence(items);
      }
    } catch (const PlanError& e) {
      return e.result;
    }
    lists_[type] = std::move(items);
    (type == 0 ? r.uploaded : r.fenced) = true;
    return kMissionAccepted;
  };
  auto ours = [&](std::uint8_t target) { return target == sysid_ || target == 0; };

  if (auto count = decode<MissionCount>(frame); count && ours(count->target_system)) {
    expected_ = 0;
    incoming_.clear();
    if (count->mission_type > 1) {
      ack(count->count == 0 ? kMissionAccepted : kMissionUnsupported, count->mission_type);  // no rally points
    } else if (count->count == 0) {
      ack(adopt(count->mission_type, {}), count->mission_type);
    } else {
      expected_ = count->count;
      incoming_type_ = count->mission_type;
      request(0);
    }
  } else if (auto item = decode<MissionItemInt>(frame); item && ours(item->target_system) && expected_ > 0) {
    if (item->mission_type == incoming_type_ && item->seq == incoming_.size()) incoming_.push_back(*item);
    if (incoming_.size() < expected_) {
      request(incoming_.size());  // the next one, or again the one needed after a repeat or a skip
    } else {
      expected_ = 0;
      ack(adopt(incoming_type_, std::exchange(incoming_, {})), incoming_type_);
    }
  } else if (auto list = decode<MissionRequestList>(frame); list && ours(list->target_system)) {
    MissionCount c;
    c.count = list->mission_type < 2 ? static_cast<std::uint16_t>(lists_[list->mission_type].size()) : 0;
    c.mission_type = list->mission_type;
    send(c);
  } else if (auto want = decode<MissionRequestInt>(frame); want && ours(want->target_system)) {
    if (want->mission_type < 2 && want->seq < lists_[want->mission_type].size()) {
      send(lists_[want->mission_type][want->seq]);
    } else {
      ack(13, want->mission_type);  // MAV_MISSION_INVALID_SEQUENCE
    }
  } else if (auto clear = decode<MissionClearAll>(frame); clear && ours(clear->target_system)) {
    std::uint8_t result = kMissionAccepted;
    if (clear->mission_type == 0 || clear->mission_type == 255) result = adopt(0, {});  // 255: every list
    if (clear->mission_type == 1 || clear->mission_type == 255) result = std::max(result, adopt(1, {}));
    ack(result, clear->mission_type);
  } else if (auto command = decode<CommandLong>(frame); command && ours(command->target_system)) {
    r.command = *command;
  } else if (auto place = decode<CommandInt>(frame); place && ours(place->target_system)) {
    CommandLong c;
    c.target_system = place->target_system, c.target_component = place->target_component;
    c.param5 = static_cast<float>(place->x), c.param6 = static_cast<float>(place->y), c.param7 = place->z;
    c.param1 = place->param1, c.param2 = place->param2, c.param3 = place->param3, c.param4 = place->param4;
    c.command = place->command;
    r.command = c;
    r.frame = place->frame;
    r.place = {place->x * 1e-7, place->y * 1e-7, place->z};
  }
  return r;
}

}  // namespace kestrel::mavlink
