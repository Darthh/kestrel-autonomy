#pragma once

#include <cstddef>
#include <cstdint>

#include "kestrel/nav_filter.hpp"
#include "protocol.hpp"

namespace kestrel::hil {

// The device side of hardware-in-the-loop: feed it bytes from the serial port, and it runs
// the navigation filter on the sensor frames and hands back estimate frames to transmit.
// No heap use after construction, so the same code runs on a microcontroller.
class Device {
 public:
  // `emit` is called with each wire frame to send; `context` is passed through.
  using Emit = void (*)(const std::uint8_t* bytes, std::size_t n, void* context);
  Device(Emit emit, void* context, int estimate_every = 20);

  void receive(std::uint8_t byte);
  long framesAccepted() const { return accepted_; }
  long framesRejected() const { return rejected_; }
  const NavFilter& filter() const { return filter_; }

 private:
  void handle(const std::uint8_t* frame, std::size_t n);
  void sendEstimate();

  Emit emit_;
  void* context_;
  int estimate_every_;
  Eskf filter_;
  std::uint8_t buffer_[kMaxEncoded];
  std::size_t fill_ = 0;
  long imu_samples_ = 0;
  double t_ = 0.0;
  long accepted_ = 0, rejected_ = 0;
};

// Filter settings shared by the device and the desktop reference it is checked against.
FilterParams deviceParams();
NavState deviceStart();
MatN deviceStartCov();

}  // namespace kestrel::hil
