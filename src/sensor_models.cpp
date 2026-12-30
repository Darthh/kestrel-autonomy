#include "kestrel/sensor_models.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace kestrel {

std::optional<Vec3> anomalyAt(const std::vector<double>& grid, double step, const Vec2& position) {
  const auto n = static_cast<std::size_t>(std::sqrt(grid.size()));
  if (n < 2 || n * n != grid.size() || !(step > 0) || !position.allFinite()) return std::nullopt;
  const double centre = (static_cast<double>(n) - 1) / 2;
  const Vec2 uv = (position / step).array() + centre;
  if (uv.minCoeff() < 0 || uv.maxCoeff() > 2 * centre) return std::nullopt;
  const auto row = std::min(static_cast<std::size_t>(uv.x()), n - 2);
  const auto col = std::min(static_cast<std::size_t>(uv.y()), n - 2);
  const double u = uv.x() - static_cast<double>(row), v = uv.y() - static_cast<double>(col);
  const auto i = row * n + col;
  const double a = grid[i], b = grid[i + n] - a, c = grid[i + 1] - a;
  const double d = grid[i + n + 1] - a - b - c;
  return Vec3(a + b * u + c * v + d * u * v, (b + d * v) / step, (c + d * u) / step);
}

std::optional<Measurement> anomalyMeasurement(double reading, double sigma, const std::vector<double>& grid,
                                              double step, const Vec2& estimate) {
  const auto field = anomalyAt(grid, step, estimate);
  if (!field || !std::isfinite(reading) || !(sigma > 0) || !std::isfinite(sigma) ||
      field->tail<2>().norm() * step < sigma) return std::nullopt;
  Measurement m;
  m.sensor = Sensor::Anomaly;
  m.anchor = *field;
  m.anchor.x() -= estimate.dot(field->tail<2>());
  m.z = MeasVec::Constant(1, reading);
  m.R = MeasMat::Constant(1, 1, sigma * sigma);
  return m;
}

namespace {
constexpr double kNoReturn = std::numeric_limits<double>::quiet_NaN();
}

static double marchTerrain(const Terrain& terrain, const Vec3& origin, const Vec3& dir, double max_range) {
  // Above the ground (NED z less than minus the terrain height) the clearance is positive.
  const auto clearance = [&](double s) {
    const Vec3 q = origin + s * dir;
    return -q.z() - terrain.height(q.x(), q.y());
  };
  constexpr double kStep = 2.0;
  if (clearance(0.0) <= 0.0) return 0.0;
  for (int k = 0; k * kStep < max_range; ++k) {
    const double s = k * kStep;  // exact for whole steps, as the old running sum was
    const double next = std::min(s + kStep, max_range);
    if (clearance(next) > 0.0) continue;
    double lo = s, hi = next;
    for (int i = 0; i < 20; ++i) {
      const double mid = 0.5 * (lo + hi);
      (clearance(mid) > 0.0 ? lo : hi) = mid;
    }
    return 0.5 * (lo + hi);
  }
  return kNoReturn;
}

double raycastTerrain(const Terrain& terrain, const Vec3& origin, const Vec3& dir, double max_range) {
  if (terrain.buildings()) {
    const double wall = terrain.buildings()->raycast(origin, dir, max_range);
    if (std::isfinite(wall)) max_range = wall;  // the ground counts only if it comes first
    const double ground = marchTerrain(terrain, origin, dir, max_range);
    return std::isfinite(ground) ? ground : wall;
  }
  return marchTerrain(terrain, origin, dir, max_range);
}

double pitotAirspeed(const TruthState& x, double sigma, Rng& rng) {
  return (x.q.toRotationMatrix().transpose() * (x.v - x.wind)).x() + rng.normal(sigma);
}

FlowSample opticalFlow(const TruthState& x, const Vec3& body_rate, const Terrain& terrain, const SensorSpec& spec, Rng& rng) {
  const Mat3 R = x.q.toRotationMatrix();
  FlowSample f;
  const double d = raycastTerrain(terrain, x.p, R.col(2), spec.flow_max_range);
  if (!(d >= spec.flow_min_range)) return f;  // NaN (out of range) fails too
  const Vec3 vb = R.transpose() * x.v;
  f.range = d + rng.normal(spec.range_sigma);
  f.valid = f.range >= spec.flow_min_range;  // the sensor only knows its measured range
  f.flow = -vb.head<2>() / d - Vec2(body_rate.y(), -body_rate.x());
  f.flow += Vec2(rng.normal(spec.flow_sigma), rng.normal(spec.flow_sigma));
  return f;
}

Vec3 lidarBeam(int i, int n) {
  const double down = 0.5 * kPi, lowest = 15.0 * kPi / 180.0;
  const double e = n > 1 ? down - (down - lowest) * i / (n - 1) : down;  // depression below the nose
  return {std::cos(e), 0.0, std::sin(e)};
}

double lidarRange(const TruthState& x, const Terrain& terrain, int i, int n, const SensorSpec& spec, Rng& rng) {
  const double r = raycastTerrain(terrain, x.p, x.q.toRotationMatrix() * lidarBeam(i, n), spec.lidar_range);
  return std::isfinite(r) ? r + rng.normal(spec.lidar_sigma) : r;
}

Measurement airspeedMeasurement(double airspeed, Scalar sigma) {
  Measurement m;
  m.sensor = Sensor::Airspeed;
  m.z = MeasVec::Constant(1, airspeed);
  m.R = MeasMat::Constant(1, 1, sq(sigma));
  return m;
}

Measurement flowMeasurement(const FlowSample& f, const Vec3& gyro, const SensorSpec& spec) {
  const Vec2 v = -f.range * (f.flow + Vec2(gyro.y(), -gyro.x()));
  Measurement m;
  m.sensor = Sensor::Flow;
  m.z = v;
  m.R = MeasMat::Identity(2, 2) *
        (sq(f.range) * (sq(spec.flow_sigma) + sq(spec.gyro_noise)) + sq(spec.range_sigma / f.range) * v.squaredNorm());
  m.anchor = Vec3(f.range, 0.0, 0.0);
  return m;
}

std::optional<Measurement> lidarMeasurement(double range, const Vec3& axis, const TerrainPlane& plane, Scalar sigma,
                                            const NavState& x) {
  const double den = Vec3(plane.dn, plane.de, 1.0).dot(x.q.toRotationMatrix() * axis);  // cosine-like incidence
  if (den < 0.3) return std::nullopt;
  Measurement m;
  m.sensor = Sensor::Lidar;
  m.z = MeasVec::Constant(1, range);
  m.R = MeasMat::Constant(1, 1, sq(sigma) + sq(plane.misfit / den) + sq(plane.shifted / den));
  m.anchor = Vec3(plane.c, plane.dn, plane.de);
  m.axis = axis;
  return m;
}

Mat3 crookedMountNoise(const Vec3& v_body, double sigma, double rate) {
  constexpr double kMemory = 60.0;  // s
  return 2.0 * kMemory * rate * sq(sigma) * (v_body.squaredNorm() * Mat3::Identity() - v_body * v_body.transpose());
}

Vec3 rosetteBeam(int index, int total, double fov_h_deg, double fov_v_deg) {
  const double u = static_cast<double>(index) / static_cast<double>(std::max(1, total));
  const double theta = 2.0 * kPi * u * 13.0;
  const double petal = std::sin(2.0 * kPi * u * 3.0);
  const double az = 0.5 * fov_h_deg * (kPi / 180.0) * petal * std::cos(theta);
  const double el = 0.5 * fov_v_deg * (kPi / 180.0) * petal * std::sin(theta);
  return Vec3(std::cos(el) * std::cos(az), std::cos(el) * std::sin(az), -std::sin(el)).normalized();
}

double lidarDropoutProb(double range_m, double visibility_m, double rain_mm_h) {
  if (!(range_m > 0.0)) return 0.0;
  // Koschmieder extinction alpha = 3.912 / V plus illustrative rain attenuation.
  const double alpha = (visibility_m > 1.0 ? 3.912 / visibility_m : 0.0) + 0.002 * std::max(0.0, rain_mm_h);
  return std::clamp(1.0 - std::exp(-2.0 * alpha * range_m), 0.0, 1.0);
}

}  // namespace kestrel
