#pragma once

#include "kestrel/math.hpp"

// Navigation model shared by every filter: nominal state, error-state layout,
// strapdown propagation, process noise and measurement models.
namespace kestrel {

using Mat2 = Eigen::Matrix<Scalar, 2, 2>;

// Error-state layout: dp, dv, dtheta (body frame), dba, dbg, dbvo, dscale, dwind(N, E).
namespace idx {
constexpr int P = 0, V = 3, TH = 6, BA = 9, BG = 12, BVO = 15, SC = 18, W = 19;
}
constexpr int kNavDim = 21;
using VecN = Eigen::Matrix<Scalar, kNavDim, 1>;
using MatN = Eigen::Matrix<Scalar, kNavDim, kNavDim>;

// Nominal state. q rotates body (FRD) into world (NED).
struct NavState {
  Vec3 p = Vec3::Zero();     // position, m
  Vec3 v = Vec3::Zero();     // velocity, m/s
  Quat q = Quat::Identity();
  Vec3 ba = Vec3::Zero();    // accelerometer bias, m/s^2
  Vec3 bg = Vec3::Zero();    // gyro bias, rad/s
  Vec3 bvo = Vec3::Zero();   // visual-odometry velocity bias (body frame), m/s
  Scalar scale = 1.0;        // visual-odometry scale factor
  Vec2 wind = Vec2::Zero();  // horizontal wind (north, east), m/s
};

struct FilterParams {
  Scalar accel_noise = 0.05;
  Scalar gyro_noise = 0.002;
  Scalar accel_bias_rw = 2e-4;
  Scalar gyro_bias_rw = 2e-5;
  Scalar vo_bias_sigma = 0.15;
  Scalar vo_bias_tau = 200.0;
  Scalar scale_rw = 2e-4;   // 1/sqrt(s): lets the scale estimate move slowly
  Scalar wind_rw = 0.08;    // m/s/sqrt(s): gusts and slow wind changes (simulator matches it to the gusts)
  Scalar drag_k = 0.35;     // 1/s, rotor drag
  Scalar drag_k2 = 0.0;     // 1/m, the airframe's own drag, which grows with the square of airspeed
  Vec3 gyro_extra_noise = Vec3::Zero();  // rad/s per axis, added after a gyro axis fails
  Scalar accel_extra_noise = 0.0;        // m/s^2, added after the IMU as a whole is found wrong
  Scalar accel_scatter = 0.0;            // m/s^2 and rad/s per sample, measured in flight: used where it is more
  Vec3 gyro_scatter = Vec3::Zero();      // than the noise assumed above
  int iterations = 1;       // > 1 turns the ESKF update into an iterated (Gauss-Newton) update
  int history = 64;         // IMU steps kept for delayed measurements (0.32 s at 200 Hz)
  int peer_ranges = 0;     // simultaneous neighbour ranges in one coordination round
};

enum class Sensor { Gps, Baro, Mag, Vo, Drag, PositionFix, Range, Mag3, TerrainHeight, Airspeed, Flow, Lidar, Anomaly, GpsVelocity, BodyVelocity };
const char* toString(Sensor sensor);

// Measurement vectors are at most 3-D. Fixed maximum sizes keep them off the heap.
constexpr int kMaxMeas = 3;
using MeasVec = Eigen::Matrix<Scalar, Eigen::Dynamic, 1, 0, kMaxMeas, 1>;
using MeasMat = Eigen::Matrix<Scalar, Eigen::Dynamic, Eigen::Dynamic, 0, kMaxMeas, kMaxMeas>;
using MeasJac = Eigen::Matrix<Scalar, Eigen::Dynamic, kNavDim, 0, kMaxMeas, kNavDim>;
using GainMat = Eigen::Matrix<Scalar, kNavDim, Eigen::Dynamic, 0, kNavDim, kMaxMeas>;

struct Measurement {
  Sensor sensor = Sensor::Gps;
  MeasVec z;
  MeasMat R;
  int delay_steps = 0;  // how many IMU steps ago it was taken; 0 = now
  double capture_time = -1.0;  // s, true physical capture time (< 0: unset)
  double device_time = -1.0;   // s, sensor clock reading (includes bias and drift)
  double arrival_time = -1.0;  // s, when the packet reached the filter
  Vec3 anchor = Vec3::Zero();  // Range: the point ranged to (a neighbour's estimated position);
                               // TerrainHeight, Lidar: the local terrain plane (c, dh/dn, dh/de);
                               // Anomaly: local field (intercept, nT/m north, nT/m east)
                               // Flow: (range, 0, 0)
                               // Drag: (rotor speed above that of a hover, as a share of it, 0, 0)
  Vec3 axis = Vec3::Zero();    // Lidar: the beam's direction in the body frame
};

// Earth's field direction in NED (unit vector), at a mid-latitude 60 degree inclination.
Vec3 magneticFieldNed();

// Start-up covariance for the default sensor models: the simulator's start uncertainty with
// its default SensorSpec, and where the firmware, the ROS node and the benchmark start.
MatN defaultStartCov();

Measurement gpsMeasurement(const Vec3& position, Scalar sigma_h, Scalar sigma_v);
// A receiver solution with its full covariance (from the satellite geometry).
Measurement gpsMeasurement(const Vec3& position, const Mat3& cov);
// The receiver's velocity over the ground, from the satellites' Doppler shift.
Measurement gpsVelocityMeasurement(const Vec3& velocity, Scalar sigma);
Measurement baroMeasurement(Scalar altitude, Scalar sigma);
Measurement magMeasurement(Scalar yaw, Scalar sigma);
Measurement voMeasurement(const Vec3& v_body, Scalar sigma, int delay_steps);
// The velocity over the ground in the body frame, from a radar's Doppler shifts (rio.hpp) or a lidar's
// turns (lidar_odometry.hpp). Unlike the camera's it has a metric scale of its own.
Measurement bodyVelocityMeasurement(const Vec3& v_body, const Mat3& cov, int delay_steps = 0);
// Horizontal body-frame specific force averaged over the update interval.
// `rotor_speed` is a share of the speed in a hover: rotor drag grows with it.
Measurement dragMeasurement(const Vec2& accel_xy, Scalar sigma, Scalar rotor_speed = 1.0);
Measurement positionFixMeasurement(const Vec2& north_east, const Mat2& cov);
// Distance to `anchor`, whose own position uncertainty `anchor_cov` is folded into the noise.
Measurement rangeMeasurement(const Vec3& anchor, const Mat3& anchor_cov, Scalar range, Scalar sigma,
                             const Vec3& own_position);
// The 3-axis magnetometer's unit field vector in the body frame. Unlike a yaw angle it is
// defined at any attitude, including a tail-sitter's nose-up hover.
Measurement mag3Measurement(const Vec3& field_body, Scalar sigma);
// Laser height above the ground, against the terrain plane height = c + dn * north + de * east
// fitted around the estimate (the map is linearised by the caller, so this model needs no map).
Measurement terrainHeightMeasurement(Scalar height_agl, Scalar sigma, Scalar c, Scalar dn, Scalar de);

// The non-identity blocks of the error-state transition F (Sola 2017, eq. 269).
struct Transition {
  Scalar dt = 0.0;
  Scalar phi = 1.0;  // VO-bias decay
  Mat3 Fvth;         // dv / dtheta
  Mat3 Fvba;         // dv / dba
  Mat3 Fthth;        // dtheta / dtheta
};

namespace nav {

void propagate(NavState& x, const Vec3& accel, const Vec3& gyro, Scalar dt, const FilterParams& params);
Transition transition(const NavState& x, const Vec3& accel, const Vec3& gyro, Scalar dt, const FilterParams& params);
// M <- F M using only F's non-zero blocks: about 25x cheaper than a dense 21x21 product.
void applyTransitionRows(const Transition& t, MatN& M);
// P <- F P F' + Q.
void propagateCovariance(const Transition& t, MatN& cov, const VecN& q);
MatN denseTransition(const Transition& t);  // reference implementation for tests
VecN processNoise(Scalar dt, const FilterParams& params);

MeasVec predict(Sensor sensor, const NavState& x, const FilterParams& params, const Vec3& anchor = Vec3::Zero(),
                const Vec3& axis = Vec3::Zero());
MeasJac jacobian(Sensor sensor, const NavState& x, const FilterParams& params, const Vec3& anchor = Vec3::Zero(),
                 const Vec3& axis = Vec3::Zero());
MeasVec residual(Sensor sensor, const MeasVec& z, const MeasVec& h);  // wraps angles
Scalar gate(int dim);  // 99.9 % chi-square quantile
Scalar faultGate(int dim);  // chi-square quantile at RAIM's 1e-5 false-alarm rate, 1 to 16 degrees of freedom

NavState boxPlus(const NavState& x, const VecN& dx);
VecN boxMinus(const NavState& a, const NavState& b);  // a "minus" b in the error-state space
Scalar yawSigma(const NavState& x, const MatN& cov);

}  // namespace nav
}  // namespace kestrel
