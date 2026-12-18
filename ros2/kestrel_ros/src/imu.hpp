#pragma once

#include <optional>

namespace kestrel_ros {
// A late or repeated sample must not move the next prediction's start time backwards.
template <class T>
T imuInterval(T stamp, std::optional<T>& last) {
  if (last && stamp <= *last) return 0;
  const T dt = last ? stamp - *last : 0;
  last = stamp;
  return dt;
}
}  // namespace kestrel_ros
