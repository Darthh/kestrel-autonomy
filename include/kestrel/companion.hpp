#pragma once

#include <cstdint>
#include <functional>
#include <limits>
#include <optional>
#include <string>
#include <vector>

#include "kestrel/mavlink.hpp"
#include "kestrel/pilot.hpp"

namespace kestrel {

// Kestrel as the pilot of a real autopilot: its missions, 3-D routes and safety monitor, over
// MAVLink. PX4 or ArduCopter keep flying the aircraft: they navigate, hold it level and drive the
// motors. Kestrel reads their position and sends velocities. The person with the transmitter
// stays in charge:
//
// - Kestrel never arms the aircraft and never takes control: the mission starts when the person
//   selects Offboard (PX4) or Guided (ArduCopter).
// - Any other flight mode stops Kestrel at once. It does not switch back.
// - If the position goes stale or its accuracy is unknown, it goes quiet, and the autopilot's own
//   failsafe for lost offboard control takes over.
// - At the end, or on any return, it stops over the launch point and orders a landing.
//
// No clock and no socket in here: every call takes the time in seconds, and frames go out
// through `send`. apps/kestrel_pilot.cpp is the program around it.
class Companion {
 public:
  using Send = std::function<void(const std::vector<std::uint8_t>&)>;
  using Say = std::function<void(const std::string&)>;

  // With `key`, everything sent is signed and anything not signed with the same key is ignored.
  Companion(const std::string& plan, Send send, Say say, std::uint8_t sysid = 1, const std::array<std::uint8_t, 32>* key = nullptr);

  bool take(const mavlink::Frame& frame, double now);  // a frame from the link; true if the aircraft's autopilot sent it
  bool step(double now);                               // one turn of the loop, 20 a second; false once the flight is over
  void heartbeat(double now);                          // once a second; asks again for telemetry that does not come

  // Before the flight.
  std::string missing(double now) const;              // what the aircraft has not reported, "" if nothing
  std::vector<std::string> checks(double now) const;  // what is wrong with starting this plan now, as sentences
  std::string summary(double now) const;
  // Arm, climb and hand over control, as a person would. For simulators only. Call it repeatedly; true once done.
  bool takeoff(double wall, double height);

  bool known() const { return system_.has_value(); }  // an autopilot has been heard
  bool done() const { return done_; }
  bool surveyed() const { return surveyed_; }
  const Vec3& position() const { return position_; }  // in the autopilot's own local frame
  const Pilot& pilot() const { return pilot_; }

 private:
  static constexpr double kNever = -std::numeric_limits<double>::infinity();
  struct Reading {
    double value = 0.0, when = kNever;
    std::optional<double> at(double now, double age) const { return now - when <= age ? std::optional(value) : std::nullopt; }
  };

  template <class M>
  void post(const M& m);
  void command(std::uint16_t number, float p1 = 0, float p2 = 0, float p3 = 0, float p4 = 0, float p5 = 0, float p6 = 0, float p7 = 0);
  void fly(const Vec3& velocity);
  void orderLanding(double now);
  void askForTelemetry();
  void noteSigma(double value, double least, double now);
  bool inControl() const;  // the person has the aircraft in the mode that listens to us
  std::optional<double> sigma(double now) const;
  std::optional<double> battery(double now) const;
  std::optional<double> range(double now) const;

  Pilot pilot_;
  Send send_;
  Say say_;
  std::optional<mavlink::Signing> signing_;
  std::uint8_t sysid_, seq_ = 0;

  std::optional<std::uint8_t> system_;
  std::uint8_t component_ = 0, kind_ = 0, type_ = 0;  // MAV_AUTOPILOT, MAV_TYPE
  std::uint32_t mode_ = 0;
  bool armed_ = false;
  std::optional<int> gps_;  // GPS_FIX_TYPE
  float sea_ = 0.0f;  // m, the launch point's height above sea level
  Vec3 position_ = Vec3::Zero(), velocity_ = Vec3::Zero();
  double position_t_ = kNever, beat_t_ = kNever;
  Reading sigma_, battery_, range_;

  std::optional<Vec3> pad_;  // where the plan's origin is in the autopilot's frame
  double started_ = 0.0, asked_ = kNever;
  std::optional<double> landing_t_;  // when the mission chose to land
  double ordered_t_ = kNever;        // when the autopilot was last told to
  bool flying_ = false, had_control_ = false, landing_ = false, surveyed_ = false, done_ = false;
  bool obeyed_ = false;  // since the landing order, the aircraft has left the mode that listens to us
};

// Where kestrel_pilot connects: udpin:HOST:PORT (listens; also udp:), udpout:HOST:PORT,
// tcp:HOST:PORT, or a serial port such as /dev/ttyUSB0 or COM7.
struct LinkAddress {
  enum class Kind { UdpIn, UdpOut, Tcp, Serial } kind = Kind::Serial;
  std::string host;  // or the serial device
  int port = 0;
  bool local() const;  // a serial port, or a socket that only this computer can reach
};
LinkAddress parseLinkAddress(const std::string& text);  // throws std::invalid_argument

}  // namespace kestrel
