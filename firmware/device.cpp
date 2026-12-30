#include "device.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace kestrel::hil {

FilterParams deviceParams() {
  FilterParams p;
  p.history = 20;  // 100 ms of delayed-measurement history: about 90 KB of RAM
  return p;
}

NavState deviceStart() { return NavState{}; }

MatN deviceStartCov() { return defaultStartCov(); }

Device::Device(Emit emit, void* context, int estimate_every)
    : emit_(emit), context_(context), estimate_every_(std::max(1, estimate_every)), filter_(deviceParams(), deviceStart(), deviceStartCov()) {}

void Device::receive(std::uint8_t byte) {
  if (byte != 0) {
    if (fill_ < sizeof buffer_) buffer_[fill_++] = byte;
    else fill_ = sizeof buffer_ + 1;  // overflow: drop until the next delimiter
    return;
  }
  std::uint8_t frame[kMaxEncoded];  // decoded output is never longer than the encoded input
  const std::size_t n = fill_ <= sizeof buffer_ ? cobsDecode(buffer_, fill_, frame) : 0;
  fill_ = 0;
  if (n < 3 || crc16(frame, n - 2) != static_cast<std::uint16_t>(frame[n - 2] | (frame[n - 1] << 8))) {
    ++rejected_;
    return;
  }
  ++accepted_;
  handle(frame, n - 2);
}

void Device::handle(const std::uint8_t* frame, std::size_t n) {
  double v[16] = {};
  const std::size_t count = (n - 1) / sizeof(double);
  if (count > 16 || (n - 1) % sizeof(double) != 0) return;  // malformed payload
  std::memcpy(v, frame + 1, count * sizeof(double));
  // A good CRC only proves the bytes arrived as sent: NaN, a number no sensor gives, a negative dt or
  // sigma, or an impossible delay would still poison the filter until reboot.
  for (std::size_t k = 0; k < count; ++k) {
    if (!(std::abs(v[k]) <= 1e6)) return;  // m, m/s, s
  }
  const auto sigma_ok = [](double s) { return s >= 1e-6; };  // its square still counts in single precision
  switch (static_cast<Frame>(frame[0])) {
    case Frame::Imu:
      if (count != 7 || !(v[0] > 0.0 && v[0] <= 0.1)) return;
      if (Vec3(v[1], v[2], v[3]).norm() > 2000.0 || Vec3(v[4], v[5], v[6]).norm() > 100.0) return;  // m/s^2 (200 g), rad/s
      filter_.predict(Vec3(v[1], v[2], v[3]), Vec3(v[4], v[5], v[6]), v[0]);
      t_ += v[0];
      if (++imu_samples_ % estimate_every_ == 0) sendEstimate();
      break;
    case Frame::Gps:
      if (count == 5 && sigma_ok(v[3]) && sigma_ok(v[4])) filter_.update(gpsMeasurement(Vec3(v[0], v[1], v[2]), v[3], v[4]));
      break;
    case Frame::Baro:
      if (count == 2 && sigma_ok(v[1])) filter_.update(baroMeasurement(v[0], v[1]));
      break;
    case Frame::Mag:
      if (count == 2 && sigma_ok(v[1])) filter_.update(magMeasurement(v[0], v[1]));
      break;
    case Frame::Vo:
      if (count == 5 && sigma_ok(v[3]) && v[4] >= 0.0 && v[4] <= filter_.params().history)
        filter_.update(voMeasurement(Vec3(v[0], v[1], v[2]), v[3], static_cast<int>(v[4])));
      break;
    default:
      break;
  }
}

void Device::sendEstimate() {
  const NavState& x = filter_.state();
  const MatN& P = filter_.cov();
  const double out[14] = {t_, x.p.x(), x.p.y(), x.p.z(), x.v.x(), x.v.y(), x.v.z(), x.q.w(), x.q.x(), x.q.y(), x.q.z(),
                          P(0, 0), P(1, 1), P(2, 2)};
  std::uint8_t wire[kMaxEncoded + 1];
  emit_(wire, packFrame(Frame::Estimate, out, 14, wire), context_);
}

}  // namespace kestrel::hil
