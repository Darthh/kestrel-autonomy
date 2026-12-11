// Bare-metal entry point for a Cortex-M7 board (Teensy 4.x class: double-precision FPU,
// 1 MB RAM). The board support package provides the two UART functions; the weak versions
// here only let the image link in CI, where it is built to prove the filter fits.
#include <cstddef>
#include <cstdint>

#include "device.hpp"

extern "C" __attribute__((weak)) int kestrel_uart_read() { return -1; }  // next byte, or -1 if none
extern "C" __attribute__((weak)) void kestrel_uart_write(const std::uint8_t*, std::size_t) {}

int main() {
  static kestrel::hil::Device device([](const std::uint8_t* bytes, std::size_t n, void*) { kestrel_uart_write(bytes, n); }, nullptr);
  for (;;) {
    const int byte = kestrel_uart_read();
    if (byte >= 0) device.receive(static_cast<std::uint8_t>(byte));
  }
}
