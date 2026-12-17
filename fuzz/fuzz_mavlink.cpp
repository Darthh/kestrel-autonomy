// libFuzzer target: arbitrary bytes into the MAVLink parser (what PX4 or anything else on the
// simulator's TCP port can send), with every frame it accepts decoded as each message type.
#include <cstddef>
#include <cstdint>

#include "kestrel/mavlink.hpp"

using namespace kestrel::mavlink;

extern "C" int LLVMFuzzerTestOneInput(const std::uint8_t* data, std::size_t size) {
  Parser parser;
  Signing signing;
  // Fed in two pieces, so frames split across reads are exercised too.
  const std::size_t half = size / 2;
  for (const auto& [p, n] : {std::pair{data, half}, std::pair{data + half, size - half}}) {
    parser.feed(p, n);
    while (auto f = parser.next()) {
      (void)decode<Heartbeat>(*f);
      (void)decode<HilActuatorControls>(*f);
      (void)decode<HilSensor>(*f);
      (void)decode<HilGps>(*f);
      (void)decode<HilStateQuaternion>(*f);
      (void)encode(*f);
      (void)signing.check(*f);
    }
  }
  return 0;
}
