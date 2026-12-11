// libFuzzer target: arbitrary text through the scenario parser and validator. A
// std::runtime_error is the documented way to reject input; anything else (a crash,
// undefined behaviour, another exception type) is a finding.
#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <string>

#include "kestrel/config.hpp"
#include "kestrel/scenario.hpp"

extern "C" int LLVMFuzzerTestOneInput(const std::uint8_t* data, std::size_t size) {
  try {
    kestrel::Scenario::fromConfig(kestrel::Config::parse(std::string(reinterpret_cast<const char*>(data), size)));
  } catch (const std::runtime_error&) {
  }
  return 0;
}
