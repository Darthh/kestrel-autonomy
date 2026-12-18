// The device firmware built for a desktop: frames in on stdin, estimate frames out on
// stdout. CI uses this host build to exercise the same device code.
#include <cstdio>

#include "device.hpp"

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

int main() {
#ifdef _WIN32
  _setmode(_fileno(stdin), _O_BINARY);
  _setmode(_fileno(stdout), _O_BINARY);
#endif
  kestrel::hil::Device device([](const std::uint8_t* bytes, std::size_t n, void*) { std::fwrite(bytes, 1, n, stdout); }, nullptr);
  unsigned char chunk[4096];
  std::size_t n;
  while ((n = std::fread(chunk, 1, sizeof chunk, stdin)) > 0) {
    for (std::size_t i = 0; i < n; ++i) device.receive(chunk[i]);
  }
  std::fflush(stdout);
  std::fprintf(stderr, "frames accepted %ld rejected %ld\n", device.framesAccepted(), device.framesRejected());
  return 0;
}
