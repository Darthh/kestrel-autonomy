#pragma once

// SHA-256 (FIPS 180-4), for MAVLink 2 message signing. Small and one-shot; checked against the
// NIST test vectors in tests/test_mavlink.cpp.

#include <array>
#include <cstddef>
#include <cstdint>

namespace kestrel {

std::array<std::uint8_t, 32> sha256(const std::uint8_t* data, std::size_t size);

}  // namespace kestrel
