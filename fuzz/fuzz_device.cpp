// libFuzzer target: arbitrary bytes into the HIL device's serial input (the firmware's
// trust boundary). It must never read or write out of bounds, whatever arrives, and must
// still have an estimate afterwards.
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>

#include "device.hpp"

extern "C" int LLVMFuzzerTestOneInput(const std::uint8_t* data, std::size_t size) {
  static kestrel::hil::Device device([](const std::uint8_t*, std::size_t, void*) {}, nullptr);
  for (std::size_t i = 0; i < size; ++i) device.receive(data[i]);
  device.receive(0);  // end any partial frame
  if (!device.filter().state().p.allFinite() || !device.filter().cov().allFinite()) std::abort();
  return 0;
}
