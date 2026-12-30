#pragma once

#include <optional>

#include "kestrel/nav.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensors.hpp"
#include "kestrel/terrain.hpp"
#include "kestrel/vehicle.hpp"

// Opt-in sensors beyond the core set: pitot airspeed, downward optical flow with its
// rangefinder, and a swept lidar fan. Each reads the truth and the terrain only, and draws its
// noise from the Rng it is given, so a scenario that leaves them off replays unchanged.
namespace kestrel {

// Bilinear anomaly and horizontal gradients in nT, nT/m at a local NED position.
std::optional<Vec3> anomalyAt(const std::vector<double>& grid, double step, const Vec2& position);
std::optional<Measurement> anomalyMeasurement(double reading, double sigma, const std::vector<double>& grid,
                                              double step, const Vec2& estimate);

// Distance along the unit ray `dir` (world NED) from `origin` to the terrain, or NaN if the
// ground is not reached within max_range. Marches in 2 m steps, then bisects the last one: the
// terrain's shortest wavelength is 90 m, so a step cannot jump a ridge.
double raycastTerrain(const Terrain& terrain, const Vec3& origin, const Vec3& dir, double max_range);

// Pitot-static true airspeed: the air-relative velocity along the body x axis, plus noise.
double pitotAirspeed(const TruthState& x, double sigma, Rng& rng);

struct FlowSample {
  bool valid = false;        // range inside [flow_min_range, flow_max_range]
  Vec2 flow = Vec2::Zero();  // rad/s, line-of-sight rate of the ground point on the camera axis (body x, y)
  double range = 0.0;        // m, flow rangefinder along body z (the camera axis)
};

// Downward optical flow (camera along body z) and its rangefinder. A ground point at distance d
// on the axis moves across the image at -v_xy / d - (w_y, -w_x), with v the body-frame velocity
// and w the body rate (the true rate, so the sensor's own de-rotation is left to the filter).
FlowSample opticalFlow(const TruthState& x, const Vec3& body_rate, const Terrain& terrain, const SensorSpec& spec, Rng& rng);

// Unit direction of lidar beam i of n in the body frame: a fan in the x-z plane from straight
// down to 15 degrees below the nose.
Vec3 lidarBeam(int i, int n);
// Range along beam i, plus noise; NaN when nothing is within spec.lidar_range.
double lidarRange(const TruthState& x, const Terrain& terrain, int i, int n, const SensorSpec& spec, Rng& rng);

Measurement airspeedMeasurement(double airspeed, Scalar sigma);
// The flow de-rotated with the raw gyro sample and scaled by the range: the body-frame velocity
// over the ground (x, y), less range x the gyro bias, which the filter estimates (the range
// rides along as the measurement's anchor). Range and gyro noise scale with it, so they join the noise.
Measurement flowMeasurement(const FlowSample& f, const Vec3& gyro, const SensorSpec& spec);
// A lidar range against the terrain plane fitted where the beam hit, modelled as the distance
// along the beam (attitude included, so the error a tilted beam carries is shared by every beam,
// not counted again on each). The plane's misfit joins the noise. Nothing if the beam, by the
// estimate x, meets the plane at a grazing angle.
std::optional<Measurement> lidarMeasurement(double range, const Vec3& axis, const TerrainPlane& plane, Scalar sigma,
                                            const NavState& x);

// What the filter has to be told about a velocity sensor whose direction in the airframe is known to `sigma`
// (rad per axis) and which measures `rate` times a second. A crooked mount turns the velocity to the same side
// all flight and leaves its size alone, but the filter takes each measurement's noise for new. So the error is
// stated as if it stayed the same for a minute, about a leg of a survey (as is done for GNSS multipath).
Mat3 crookedMountNoise(const Vec3& v_body, double sigma, double rate);

// Non-repetitive solid-state LiDAR rosette beam direction (Livox-style) in body frame.
Vec3 rosetteBeam(int index, int total, double fov_h_deg = 70.4, double fov_v_deg = 77.2);
// Beam dropout probability due to visibility extinction and rain (0..1).
double lidarDropoutProb(double range_m, double visibility_m, double rain_mm_h);

}  // namespace kestrel
