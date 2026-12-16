#include "kestrel/scene.hpp"
#include "kestrel/sensor_models.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace kestrel {

Hit traceBoxes(const std::vector<Box>& boxes, const Vec3& origin, const Vec3& direction,
               double length, double radius) {
  Hit closest{std::numeric_limits<double>::quiet_NaN(), -1};
  for (std::size_t i = 0; i < boxes.size(); ++i) {
    const auto& b = boxes[i];
    double enter = 0, leave = length;
    for (int j = 0; j < 3; ++j) {
      const double low = b.lower[j] - radius - origin[j], high = b.upper[j] + radius - origin[j];
      if (std::abs(direction[j]) < 1e-12) {
        if (low > 0 || high < 0) leave = -1;
      } else {
        const double a = low / direction[j], z = high / direction[j];
        enter = std::max(enter, std::min(a, z));
        leave = std::min(leave, std::max(a, z));
      }
      if (enter > leave) break;
    }
    if (enter <= leave && (closest.object < 0 || enter < closest.distance))
      closest = {enter, static_cast<int>(i) + 1};
  }
  return closest;
}

Hit traceScene(const Terrain& terrain, const std::vector<Box>& boxes, const Vec3& origin,
               const Vec3& direction, double length) {
  if (!(length > 0 && length <= 10000 && direction.allFinite() && origin.allFinite() && direction.norm() > 1e-9))
    throw std::invalid_argument("invalid ray or range");
  const Vec3 ray = direction.normalized();
  const auto hit = traceBoxes(boxes, origin, ray, length);
  const double ground = raycastTerrain(terrain, origin, ray, length);
  if (std::isfinite(ground) && (hit.object < 0 || ground < hit.distance)) return {ground, 0};
  return hit;
}
}  // namespace kestrel
