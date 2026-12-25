#include "kestrel/companion.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <iterator>
#include <stdexcept>
#include <utility>

namespace kestrel {

namespace {

namespace mav = mavlink;

constexpr std::uint8_t kPx4 = 12, kArduPilot = 3, kGeneric = 0, kNoAutopilot = 8;  // MAV_AUTOPILOT
constexpr std::uint8_t kGroundStation = 6, kOnboardController = 18;                // MAV_TYPE
constexpr std::uint8_t kOnboardComputer = 191;                                     // MAV_COMP_ID
constexpr std::uint8_t kRotorcraft[] = {2, 3, 4, 13, 14, 15, 29, 35, 43};            // MAV_TYPE: 3 to 12 rotors, helicopters, any multirotor
constexpr std::uint8_t kArmedFlag = 128, kActive = 4, kFacingDown = 25;
constexpr std::uint16_t kSetMessageInterval = 511;
constexpr std::uint16_t kVelocityOnly = 0b0000110111000111;  // ignore position, acceleration, yaw and yaw rate
constexpr std::uint32_t kGuided = 4;                         // ArduCopter's mode number

constexpr double kStale = 0.5;       // s without a position before going quiet
constexpr double kSlow = 5.0;        // s the once-a-second readings (accuracy, battery) stay good
constexpr double kOrderAgain = 2.0;  // s for the autopilot to take the landing order: its heartbeat comes once a second
constexpr double kSettle = 12.0;     // s at most to come to a stop over the landing point before landing
constexpr double kWorstSigma = 5.0;  // m of position error at which a mission is not started
constexpr float kNaN = std::numeric_limits<float>::quiet_NaN();

template <class... T>
std::string text(const char* format, T... values) {
  char out[200];
  std::snprintf(out, sizeof(out), format, values...);
  return out;
}

}  // namespace

Companion::Companion(const std::string& plan, Send send, Say say, std::uint8_t sysid, const std::array<std::uint8_t, 32>* key)
    : pilot_(plan), send_(std::move(send)), say_(std::move(say)), sysid_(sysid) {
  if (key) signing_.emplace().key = *key;
}

// --- the aircraft

template <class M>
void Companion::post(const M& m) {
  if (signing_) signing_->timestamp = std::max(signing_->timestamp, mav::signingTime());
  send_(mav::encode(m, seq_++, sysid_, kOnboardComputer, signing_ ? &*signing_ : nullptr));
}

bool Companion::take(const mav::Frame& frame, double now) {
  if (signing_) {
    signing_->timestamp = std::max(signing_->timestamp, mav::signingTime());
    if (signing_->check(frame)) return false;
  }
  const auto beat = mav::decode<mav::Heartbeat>(frame);
  if (beat && (beat->autopilot == kNoAutopilot || beat->type == kGroundStation)) return false;  // a ground station or a gimbal on the same link
  if (!system_) {
    if (!beat) return false;
    system_ = frame.sysid, component_ = frame.compid, kind_ = beat->autopilot, type_ = beat->type;
    askForTelemetry();
  }
  if (system_ != frame.sysid) return false;
  if (const auto d = mav::decode<mav::DistanceSensor>(frame)) {  // may be a sensor of its own on the link
    if (d->orientation == kFacingDown && d->current_distance > d->min_distance && d->current_distance < d->max_distance) range_ = {d->current_distance / 100.0, now};
    return frame.compid == component_;
  }
  if (frame.compid != component_) return false;  // a camera or a second computer aboard does not speak for the autopilot
  if (beat && beat->autopilot == kind_) {
    mode_ = beat->custom_mode, beat_t_ = now;
    armed_ = (beat->base_mode & kArmedFlag) != 0;
  } else if (const auto m = mav::decode<mav::LocalPositionNed>(frame)) {
    const Vec3 p(m->x, m->y, m->z), v(m->vx, m->vy, m->vz);
    if (p.allFinite() && v.allFinite()) {
      if (position_t_ != kNever && now - position_t_ > kStale) askForTelemetry();  // too slow to fly on: the request may have been lost
      position_ = p, velocity_ = v, position_t_ = now;
    }
  } else if (const auto s = mav::decode<mav::SysStatus>(frame)) {
    if (s->battery_remaining >= 0) battery_ = {std::min(100.0, static_cast<double>(s->battery_remaining)), now};
  } else if (const auto g = mav::decode<mav::GpsRawInt>(frame)) {
    gps_ = g->fix_type;
  } else if (const auto e = mav::decode<mav::EstimatorStatus>(frame)) {
    noteSigma(e->pos_horiz_accuracy, 0.1, now);
  } else if (const auto k = mav::decode<mav::EkfStatusReport>(frame)) {  // a ratio to its limit, so near 1 is already poor
    noteSigma(5.0 * k->pos_horiz_variance, 0.5, now);
  } else if (const auto a = mav::decode<mav::GlobalPositionInt>(frame)) {
    sea_ = static_cast<float>((a->alt - a->relative_alt) / 1e3);
  } else if (const auto t = mav::decode<mav::StatusText>(frame)) {
    say_("  aircraft: " + std::string(t->text.begin(), std::find(t->text.begin(), t->text.end(), '\0')));
  }
  return true;
}

void Companion::noteSigma(double value, double least, double now) {
  if (value >= 0.0 && value < 1e4) sigma_ = {std::max(least, value), now};
  else sigma_ = {};  // the autopilot says it does not know
}

std::optional<double> Companion::sigma(double now) const {
  const auto value = sigma_.at(now, kSlow);
  // Kestrel's own simulator reports no accuracy; a real autopilot does, or does not fly this.
  return !value && system_ && kind_ == kGeneric ? 1.0 : value;
}
std::optional<double> Companion::battery(double now) const { return battery_.at(now, kSlow); }
std::optional<double> Companion::range(double now) const { return range_.at(now, kStale); }

void Companion::askForTelemetry() {
  constexpr std::pair<std::uint32_t, float> kRates[] = {{mav::LocalPositionNed::kId, 30.0f}, {mav::SysStatus::kId, 1.0f}, {mav::GpsRawInt::kId, 1.0f},
                                                        {mav::EstimatorStatus::kId, 2.0f}, {mav::EkfStatusReport::kId, 2.0f}, {mav::DistanceSensor::kId, 10.0f}};
  for (const auto& [id, rate] : kRates) command(kSetMessageInterval, static_cast<float>(id), 1e6f / rate);
}

void Companion::command(std::uint16_t number, float p1, float p2, float p3, float p4, float p5, float p6, float p7) {
  mav::CommandLong c;
  c.param1 = p1, c.param2 = p2, c.param3 = p3, c.param4 = p4, c.param5 = p5, c.param6 = p6, c.param7 = p7;
  c.command = number, c.target_system = system_.value_or(0), c.target_component = component_;
  post(c);
}

bool Companion::inControl() const { return kind_ == kArduPilot ? mode_ == kGuided : (mode_ >> 16 & 0xFF) == mav::kModeOffboard; }

void Companion::fly(const Vec3& velocity) {
  mav::SetPositionTargetLocalNed m;
  m.vx = static_cast<float>(velocity.x()), m.vy = static_cast<float>(velocity.y()), m.vz = static_cast<float>(velocity.z());
  m.type_mask = kVelocityOnly, m.target_system = system_.value_or(0), m.target_component = component_;
  post(m);
}

void Companion::heartbeat(double now) {
  mav::Heartbeat h;
  h.type = kOnboardController, h.autopilot = kNoAutopilot, h.system_status = kActive;
  post(h);
  if (system_ && !missing(now).empty()) askForTelemetry();  // the first request may have been lost
}

// --- before the flight

std::string Companion::missing(double now) const {
  std::string out;
  const auto need = [&](bool there, const char* what) {
    if (!there) out += (out.empty() ? "" : " or ") + std::string(what);
  };
  need(system_.has_value(), "heartbeat");
  need(position_t_ != kNever, "local position");
  need(gps_.has_value(), "GPS status");
  need(battery(now).has_value(), "battery level");
  need(sigma(now).has_value(), "position accuracy");
  return out;
}

std::vector<std::string> Companion::checks(double now) const {
  std::vector<std::string> wrong;
  if (kind_ != kPx4 && kind_ != kArduPilot && kind_ != kGeneric) wrong.push_back(text("Autopilot type %d is not PX4 or ArduPilot.", kind_));
  if (std::find(std::begin(kRotorcraft), std::end(kRotorcraft), type_) == std::end(kRotorcraft))
    wrong.push_back(text("The aircraft says it is of type %d, not a rotorcraft.", type_));
  if (gps_.value_or(0) < 3) wrong.emplace_back("There is no 3D GPS fix.");
  if (const auto s = sigma(now); !s) wrong.emplace_back("The aircraft does not say how good its position is.");
  else if (*s > kWorstSigma) wrong.push_back(text("The position is only good to %.1f m.", *s));
  if (const auto b = battery(now); !b) wrong.emplace_back("The aircraft does not report its battery.");
  else if (*b < 50.0) wrong.push_back(text("The battery is at %.0f%%.", *b));
  double far = 0.0;
  for (const Vec3& p : pilot_.waypoints()) far = std::max(far, p.head<2>().norm());
  if (far + 20.0 > pilot_.fence()) wrong.push_back(text("The plan reaches %.0f m from launch, past the %.0f m fence.", far, pilot_.fence()));
  return wrong;
}

std::string Companion::summary(double now) const {
  double length = 0.0;
  Vec2 from = Vec2::Zero();
  for (const Vec3& p : pilot_.waypoints()) length += (p.head<2>() - from).norm(), from = p.head<2>();
  length += from.norm();
  const char* who = kind_ == kPx4 ? "PX4" : kind_ == kArduPilot ? "ArduPilot" : "a generic autopilot";
  return text("%s, battery %.0f%%, position good to %.1f m\n", who, battery(now).value_or(0.0), sigma(now).value_or(0.0)) +
         text("%d waypoints over %.0f m at %.0f m and %.0f m/s, fence %.0f m", static_cast<int>(pilot_.waypoints().size()), length, pilot_.altitude(),
              pilot_.speed(), pilot_.fence());
}

bool Companion::takeoff(double wall, double height) {
  const double up = -position_.z();
  const bool ardupilot = kind_ == kArduPilot;
  if (!ardupilot) fly(Vec3::Zero());
  if (armed_ && up > 0.8 * height && inControl()) return true;
  if (wall - asked_ <= 2.0) return false;
  asked_ = wall;
  const float mode = ardupilot ? static_cast<float>(kGuided) : static_cast<float>(mav::kModeOffboard);
  if (ardupilot && mode_ != kGuided) command(mav::kDoSetMode, 1, mode);
  else if (!armed_) command(mav::kArmDisarm, 1);
  // PX4 takes a height above sea level, ArduPilot one above home.
  else if (up < 0.8 * height) command(mav::kNavTakeoff, 0, 0, 0, kNaN, kNaN, kNaN, static_cast<float>(height) + (ardupilot ? 0.0f : sea_));
  else command(mav::kDoSetMode, 1, mode);
  return false;
}

// --- in flight

void Companion::orderLanding(double now) {
  command(mav::kNavLand, 0, 0, 0, kNaN, kNaN, kNaN, 0);
  ordered_t_ = now;
}

bool Companion::step(double now) {
  if (done_) return false;
  const auto good = sigma(now), charge = battery(now), above = range(now);
  const char* lost = now - position_t_ > kStale ? "position" : now - beat_t_ > 3.0 ? "heartbeat" : !good ? "position accuracy" : !charge ? "battery level" : nullptr;
  if (lost && !landing_) {
    if (flying_) say_(std::string("No ") + lost + " from the aircraft: going quiet, and the autopilot's failsafe takes over.");
    flying_ = false;
    return true;
  }
  if (had_control_ && !armed_) {
    done_ = true;
    say_(std::string("Landed and disarmed: ") + (surveyed_ ? "the plan is complete." : "the plan was not finished."));
    return false;
  }
  if (landing_) {
    if (!inControl()) obeyed_ = true;                 // the autopilot is landing, or a person has taken over
    else if (obeyed_) landing_ = obeyed_ = false;  // handed back in the air: finish from here
  }
  if (lost || !good || !charge) return true;  // the last two are in `lost`, which clang-tidy cannot see
  if (landing_) {
    // Until the autopilot takes the order, stand still in the mode that listens and order it again. After that these
    // are only what PX4 wants to see before a person can hand back.
    if (!obeyed_ || kind_ != kArduPilot) fly(Vec3::Zero());
    if (!obeyed_ && now - ordered_t_ >= kOrderAgain) {
      say_("The autopilot has not started to land: ordering it again.");
      orderLanding(now);
    }
    return true;
  }
  if (!inControl()) {
    if (flying_) say_("The pilot has control. Select Offboard or Guided to carry on.");
    flying_ = false;
    if (kind_ != kArduPilot) fly(Vec3::Zero());  // PX4 enters Offboard only when setpoints are already arriving
    return true;
  }
  if (!armed_) {
    fly(Vec3::Zero());
    return true;
  }
  if (!pad_) {
    // The plan starts from here: the point on the ground below where control was handed over. The ground is at the
    // autopilot's local origin, unless a rangefinder knows better.
    pad_ = Vec3(position_.x(), position_.y(), above ? position_.z() + *above : 0.0);
    started_ = now;
  }
  if (!flying_) {
    if (had_control_) pilot_.resume(), landing_t_.reset();  // a person or a failsafe has flown it since
    say_(had_control_ ? "Kestrel has control again." : "Kestrel has control.");
    flying_ = had_control_ = true;
  }
  const Vec3 p = position_ - *pad_;
  const Pilot::Order out = pilot_.tick(now - started_, {p, velocity_, *good, *charge, above});
  for (const Event& e : out.events) {
    surveyed_ |= e.kind == "survey_complete";
    if (e.kind != "behavior") say_(text("  %6.1f s  ", e.t) + e.kind + ' ' + e.detail);
  }
  if (!out.land && !out.finished) {
    fly(out.velocity);
    return true;
  }
  if (!landing_t_) landing_t_ = now;
  // A landing ordered on the move drifts, so stop first, over the point the mission chose: the launch
  // point, or right here in an emergency. The velocity is the mission's own, past the safety monitor.
  const bool still = (p - out.target).head<2>().norm() < 1.0 && velocity_.norm() < 0.4;
  if (out.land && !still && now - *landing_t_ < kSettle) {
    fly({out.velocity.x(), out.velocity.y(), 0.0});
    return true;
  }
  say_("Over the landing point: the autopilot lands from here.");
  orderLanding(now);
  landing_ = true, flying_ = false;
  return true;
}

// --- the link

bool LinkAddress::local() const {
  if (kind == Kind::Serial) return true;
  std::string h = host;
  std::transform(h.begin(), h.end(), h.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
  if (h == "localhost") return true;
  // 127.x.x.x in full: a name may start with the same characters.
  int parts = 0;
  for (std::size_t at = 0; at <= h.size(); ++parts) {
    const std::size_t dot = std::min(h.find('.', at), h.size());
    const std::string part = h.substr(at, dot - at);
    if (part.empty() || part.size() > 3 || part.find_first_not_of("0123456789") != std::string::npos || std::stoi(part) > 255) return false;
    if (parts == 0 && part != "127") return false;
    at = dot + 1;
  }
  return parts == 4;
}

LinkAddress parseLinkAddress(const std::string& text) {
  LinkAddress a;
  const std::size_t first = text.find(':'), last = text.rfind(':');
  if (first == std::string::npos) {
    if (text.empty()) throw std::invalid_argument("--connect wants a serial port or udpin:, udpout: or tcp: with a host and port");
    a.host = text;
    return a;
  }
  const std::string scheme = text.substr(0, first), port = text.substr(last + 1);
  if (scheme == "udpin" || scheme == "udp") a.kind = LinkAddress::Kind::UdpIn;
  else if (scheme == "udpout") a.kind = LinkAddress::Kind::UdpOut;
  else if (scheme == "tcp") a.kind = LinkAddress::Kind::Tcp;
  else throw std::invalid_argument("--connect does not know '" + scheme + ":'. Use udpin:, udpout:, tcp: or a serial port");
  if (last == first || last == first + 1 || port.empty() || port.size() > 5 || port.find_first_not_of("0123456789") != std::string::npos || std::stoi(port) > 65535)
    throw std::invalid_argument("--connect wants " + scheme + ":HOST:PORT");
  a.host = text.substr(first + 1, last - first - 1);
  a.port = std::stoi(port);
  return a;
}

}  // namespace kestrel
