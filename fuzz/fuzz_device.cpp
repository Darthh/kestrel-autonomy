// libFuzzer target: arbitrary bytes into the HIL device's serial input (the firmware's
// trust boundary). It must never read or write out of bounds, whatever arrives.
#include <cstddef>
#include <cstdint>

#include "device.hpp"

extern "C" int LLVMFuzzerTestOneInput(const std::uint8_t* data, std::size_t size) {
  static kestrel::hil::Device device([](const std::uint8_t*, std::size_t, void*) {}, nullptr);
  for (std::size_t i = 0; i < size; ++i) device.receive(data[i]);
  device.receive(0);  // end any partial frame
  return 0;
}
