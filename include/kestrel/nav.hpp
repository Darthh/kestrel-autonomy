#pragma once

#include "kestrel/math.hpp"

// Navigation model shared by every filter: nominal state, error-state layout,
// strapdown propagation, process noise and measurement models.
namespace kestrel {

using Vec2 = Eigen::Vector2d;
using Mat2 = Eigen::Matrix2d;

// Error-state layout: dp, dv, dtheta (body frame), dba, dbg, dbvo, dscale, dwind(N, E).
namespace idx {
constexpr int P = 0, V = 3, TH = 6, BA = 9, BG = 12, BVO = 15, SC = 18, W = 19;
}
constexpr int kNavDim = 21;
using VecN = Eigen::Matrix<double, kNavDim, 1>;
using MatN = Eigen::Matrix<double, kNavDim, kNavDim>;

// Nominal state. q rotates body (FRD) into world (NED).
struct NavState {
  Vec3 p = Vec3::Zero();     // position, m
  Vec3 v = Vec3::Zero();     // velocity, m/s
  Quat q = Quat::Identity();
  Vec3 ba = Vec3::Zero();    // accelerometer bias, m/s^2
  Vec3 bg = Vec3::Zero();    // gyro bias, rad/s
  Vec3 bvo = Vec3::Zero();   // visual-odometry velocity bias (body frame), m/s
  double scale = 1.0;        // visual-odometry scale factor
  Vec2 wind = Vec2::Zero();  // horizontal wind (north, east), m/s
};

struct FilterParams {
  double accel_noise = 0.05;
  double gyro_noise = 0.002;
  double accel_bias_rw = 2e-4;
  double gyro_bias_rw = 2e-5;
  double vo_bias_sigma = 0.15;
  double vo_bias_tau = 200.0;
  double scale_rw = 2e-4;   // 1/sqrt(s): lets the scale estimate move slowly
  double wind_rw = 0.08;    // m/s/sqrt(s): gusts and slow wind changes (simulator matches it to the gusts)
  double drag_k = 0.35;     // 1/s
  Vec3 gyro_extra_noise = Vec3::Zero();  // rad/s per axis, added after a gyro axis fails
  int iterations = 1;       // > 1 turns the ESKF update into an iterated (Gauss-Newton) update
  int history = 64;         // IMU steps kept for delayed measurements (0.32 s at 200 Hz)
};

enum class Sensor { Gps, Baro, Mag, Vo, Drag, PositionFix, Range, Mag3, TerrainHeight };
const char* toString(Sensor sensor);

// Measurement vectors are at most 3-D. Fixed maximum sizes keep them off the heap.
constexpr int kMaxMeas = 3;
using MeasVec = Eigen::Matrix<double, Eigen::Dynamic, 1, 0, kMaxMeas, 1>;
using MeasMat = Eigen::Matrix<double, Eigen::Dynamic, Eigen::Dynamic, 0, kMaxMeas, kMaxMeas>;
using MeasJac = Eigen::Matrix<double, Eigen::Dynamic, kNavDim, 0, kMaxMeas, kNavDim>;
using GainMat = Eigen::Matrix<double, kNavDim, Eigen::Dynamic, 0, kNavDim, kMaxMeas>;

struct Measurement {
  Sensor sensor = Sensor::Gps;
  MeasVec z;
  MeasMat R;
  int delay_steps = 0;  // how many IMU steps ago it was taken; 0 = now
  Vec3 anchor = Vec3::Zero();  // Range: the point ranged to (a neighbour's estimated position);
                               // TerrainHeight: the local terrain plane (c, dh/dn, dh/de)
};

// Earth's field direction in NED (unit vector), at a mid-latitude 60 degree inclination.
Vec3 magneticFieldNed();

// Start-up covariance for the default sensor models: the simulator's start uncertainty with
// its default SensorSpec, and where the firmware, the ROS node and the benchmark start.
MatN defaultStartCov();

Measurement gpsMeasurement(const Vec3& position, double sigma_h, double sigma_v);
Measurement baroMeasurement(double altitude, double sigma);
Measurement magMeasurement(double yaw, double sigma);
Measurement voMeasurement(const Vec3& v_body, double sigma, int delay_steps);
// Horizontal body-frame specific force averaged over the update interval.
Measurement dragMeasurement(const Vec2& accel_xy, double sigma);
Measurement positionFixMeasurement(const Vec2& north_east, const Mat2& cov);
// Distance to `anchor`, whose own position uncertainty `anchor_cov` is folded into the noise.
Measurement rangeMeasurement(const Vec3& anchor, const Mat3& anchor_cov, double range, double sigma,
                             const Vec3& own_position);
// The 3-axis magnetometer's unit field vector in the body frame. Unlike a yaw angle it is
// defined at any attitude, including a tail-sitter's nose-up hover.
Measurement mag3Measurement(const Vec3& field_body, double sigma);
// Laser height above the ground, against the terrain plane height = c + dn * north + de * east
// fitted around the estimate (the map is linearised by the caller, so this model needs no map).
Measurement terrainHeightMeasurement(double height_agl, double sigma, double c, double dn, double de);

// The non-identity blocks of the error-state transition F (Sola 2017, eq. 269).
struct Transition {
  double dt = 0.0;
  double phi = 1.0;  // VO-bias decay
  Mat3 Fvth;         // dv / dtheta
  Mat3 Fvba;         // dv / dba
  Mat3 Fthth;        // dtheta / dtheta
};

namespace nav {

void propagate(NavState& x, const Vec3& accel, const Vec3& gyro, double dt, const FilterParams& params);
Transition transition(const NavState& x, const Vec3& accel, const Vec3& gyro, double dt, const FilterParams& params);
// M <- F M using only F's non-zero blocks: about 25x cheaper than a dense 21x21 product.
void applyTransitionRows(const Transition& t, MatN& M);
// P <- F P F' + Q.
void propagateCovariance(const Transition& t, MatN& cov, const VecN& q);
MatN denseTransition(const Transition& t);  // reference implementation for tests
VecN processNoise(double dt, const FilterParams& params);

MeasVec predict(Sensor sensor, const NavState& x, const FilterParams& params, const Vec3& anchor = Vec3::Zero());
MeasJac jacobian(Sensor sensor, const NavState& x, const FilterParams& params, const Vec3& anchor = Vec3::Zero());
MeasVec residual(Sensor sensor, const MeasVec& z, const MeasVec& h);  // wraps angles
double gate(int dim);  // 99.9 % chi-square quantile

NavState boxPlus(const NavState& x, const VecN& dx);
VecN boxMinus(const NavState& a, const NavState& b);  // a "minus" b in the error-state space
double yawSigma(const NavState& x, const MatN& cov);

}  // namespace nav
}  // namespace kestrel
