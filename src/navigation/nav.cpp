#include "kestrel/nav.hpp"

#include <algorithm>
#include <limits>

namespace kestrel {

using namespace idx;

const char* toString(Sensor sensor) {
  switch (sensor) {
    case Sensor::Gps: return "gps";
    case Sensor::Baro: return "baro";
    case Sensor::Mag: return "mag";
    case Sensor::Vo: return "vo";
    case Sensor::Drag: return "drag";
    case Sensor::PositionFix: return "fix";
    case Sensor::Range: return "range";
    case Sensor::Mag3: return "mag3";
    case Sensor::TerrainHeight: return "terrain";
    case Sensor::Airspeed: return "airspeed";
    case Sensor::Flow: return "flow";
    case Sensor::Lidar: return "lidar";
    case Sensor::Anomaly: return "anomaly";
    case Sensor::GpsVelocity: return "gps_velocity";
    case Sensor::BodyVelocity: return "body_velocity";
  }
  return "unknown";
}

MatN defaultStartCov() {
  VecN sd;
  sd << 1.0, 1.0, 0.5, 0.05, 0.05, 0.05, 0.01, 0.01, 0.05, 0.05, 0.05, 0.05, 0.0035, 0.0035, 0.0035, 0.15, 0.15, 0.15, 0.02, 5.0, 5.0;
  return sd.cwiseAbs2().asDiagonal();
}

Measurement gpsMeasurement(const Vec3& position, Scalar sigma_h, Scalar sigma_v) {
  Measurement m;
  m.sensor = Sensor::Gps;
  m.z = position;
  m.R = MeasMat::Zero(3, 3);
  m.R.diagonal() << sq(sigma_h), sq(sigma_h), sq(sigma_v);
  return m;
}

Measurement gpsMeasurement(const Vec3& position, const Mat3& cov) {
  Measurement m;
  m.sensor = Sensor::Gps;
  m.z = position;
  m.R = cov;
  return m;
}

Measurement gpsVelocityMeasurement(const Vec3& velocity, Scalar sigma) {
  Measurement m;
  m.sensor = Sensor::GpsVelocity;
  m.z = velocity;
  m.R = MeasMat::Identity(3, 3) * sq(sigma);
  return m;
}

Measurement baroMeasurement(Scalar altitude, Scalar sigma) {
  Measurement m;
  m.sensor = Sensor::Baro;
  m.z = MeasVec::Constant(1, altitude);
  m.R = MeasMat::Constant(1, 1, sq(sigma));
  return m;
}

Measurement magMeasurement(Scalar yaw, Scalar sigma) {
  Measurement m;
  m.sensor = Sensor::Mag;
  m.z = MeasVec::Constant(1, yaw);
  m.R = MeasMat::Constant(1, 1, sq(sigma));
  return m;
}

Measurement voMeasurement(const Vec3& v_body, Scalar sigma, int delay_steps) {
  Measurement m;
  m.sensor = Sensor::Vo;
  m.z = v_body;
  m.R = MeasMat::Identity(3, 3) * sq(sigma);
  m.delay_steps = delay_steps;
  return m;
}

Measurement bodyVelocityMeasurement(const Vec3& v_body, const Mat3& cov, int delay_steps) {
  Measurement m;
  m.sensor = Sensor::BodyVelocity;
  m.z = v_body;
  m.R = cov;
  m.delay_steps = delay_steps;
  return m;
}

Measurement dragMeasurement(const Vec2& accel_xy, Scalar sigma, Scalar rotor_speed) {
  Measurement m;
  m.sensor = Sensor::Drag;
  m.z = accel_xy;
  m.R = MeasMat::Identity(2, 2) * sq(sigma);
  m.anchor.x() = rotor_speed - 1.0;
  return m;
}

Measurement positionFixMeasurement(const Vec2& north_east, const Mat2& cov) {
  Measurement m;
  m.sensor = Sensor::PositionFix;
  m.z = north_east;
  m.R = cov;
  return m;
}

Vec3 magneticFieldNed() {
  const Scalar inclination = 60.0 * kPi / 180.0;
  return Vec3(std::cos(inclination), 0.0, std::sin(inclination));
}

Measurement rangeMeasurement(const Vec3& anchor, const Mat3& anchor_cov, Scalar range, Scalar sigma,
                             const Vec3& own_position) {
  Measurement m;
  m.sensor = Sensor::Range;
  m.anchor = anchor;
  m.z = MeasVec::Constant(1, range);
  // The anchor's error along the line of sight adds to the ranging noise.
  const Vec3 d = own_position - anchor;
  const Vec3 u = d.norm() > 1e-6 ? Vec3(d.normalized()) : Vec3::UnitX();
  m.R = MeasMat::Constant(1, 1, sq(sigma) + u.dot(anchor_cov * u));
  return m;
}

Measurement mag3Measurement(const Vec3& field_body, Scalar sigma) {
  Measurement m;
  m.sensor = Sensor::Mag3;
  m.z = field_body;
  m.R = MeasMat::Identity(3, 3) * sq(sigma);
  return m;
}

Measurement terrainHeightMeasurement(Scalar height_agl, Scalar sigma, Scalar c, Scalar dn, Scalar de) {
  Measurement m;
  m.sensor = Sensor::TerrainHeight;
  m.z = MeasVec::Constant(1, height_agl);
  m.R = MeasMat::Constant(1, 1, sq(sigma));
  m.anchor = Vec3(c, dn, de);
  return m;
}

namespace nav {

void propagate(NavState& x, const Vec3& accel, const Vec3& gyro, Scalar dt, const FilterParams& params) {
  const Vec3 a_world = x.q.toRotationMatrix() * (accel - x.ba) + gravityNed();
  x.p += x.v * dt + 0.5 * a_world * dt * dt;
  x.v += a_world * dt;
  x.q = (x.q * expQuat((gyro - x.bg) * dt)).normalized();
  x.bvo *= std::exp(-dt / params.vo_bias_tau);
}

Transition transition(const NavState& x, const Vec3& accel, const Vec3& gyro, Scalar dt, const FilterParams& params) {
  const Mat3 R = x.q.toRotationMatrix();
  Transition t;
  t.dt = dt;
  t.phi = std::exp(-dt / params.vo_bias_tau);
  t.Fvth = -R * skew(accel - x.ba) * dt;
  t.Fvba = -R * dt;
  t.Fthth = expRot((gyro - x.bg) * dt).transpose();
  return t;
}

void applyTransitionRows(const Transition& t, MatN& M) {
  // One column at a time, as the matrix is stored: this is the hottest loop in the simulator.
  for (int j = 0; j < kNavDim; ++j) {
    auto c = M.col(j);
    const Vec3 v = c.segment<3>(V), th = c.segment<3>(TH);  // the rows that change but are still needed
    c.segment<3>(P) += t.dt * v;
    c.segment<3>(V) += t.Fvth * th + t.Fvba * c.segment<3>(BA);
    c.segment<3>(TH) = t.Fthth * th - t.dt * c.segment<3>(BG);
    c.segment<3>(BVO) *= t.phi;
  }
}

void propagateCovariance(const Transition& t, MatN& cov, const VecN& q) {
  applyTransitionRows(t, cov);  // F P
  // (F P) F': the same steps on whole columns, which saves transposing twice over.
  const Eigen::Matrix<Scalar, kNavDim, 3> v = cov.middleCols<3>(V), th = cov.middleCols<3>(TH);
  cov.middleCols<3>(P) += t.dt * v;
  cov.middleCols<3>(V) += th * t.Fvth.transpose() + cov.middleCols<3>(BA) * t.Fvba.transpose();
  cov.middleCols<3>(TH) = th * t.Fthth.transpose() - t.dt * cov.middleCols<3>(BG);
  cov.middleCols<3>(BVO) *= t.phi;
  cov.diagonal() += q;
}

MatN denseTransition(const Transition& t) {
  MatN F = MatN::Identity();
  F.block<3, 3>(P, V) = Mat3::Identity() * t.dt;
  F.block<3, 3>(V, TH) = t.Fvth;
  F.block<3, 3>(V, BA) = t.Fvba;
  F.block<3, 3>(TH, TH) = t.Fthth;
  F.block<3, 3>(TH, BG) = -Mat3::Identity() * t.dt;
  F.block<3, 3>(BVO, BVO) = Mat3::Identity() * t.phi;
  return F;
}

VecN processNoise(Scalar dt, const FilterParams& params) {
  const Scalar phi = std::exp(-dt / params.vo_bias_tau);
  VecN q = VecN::Zero();
  q.segment<3>(V).setConstant(sq(std::max(params.accel_noise, params.accel_scatter) * dt) + sq(params.accel_extra_noise) * dt);
  q.segment<3>(TH) = (sq(dt) * params.gyro_scatter.cwiseMax(params.gyro_noise).cwiseAbs2() + params.gyro_extra_noise.cwiseAbs2() * dt).eval();
  q.segment<3>(BA).setConstant(sq(params.accel_bias_rw) * dt);
  q.segment<3>(BG).setConstant(sq(params.gyro_bias_rw) * dt);
  q.segment<3>(BVO).setConstant(sq(params.vo_bias_sigma) * (1.0 - phi * phi));
  q(SC) = sq(params.scale_rw) * dt;
  q.segment<2>(W).setConstant(sq(params.wind_rw) * dt);
  return q;
}

namespace {

Vec3 airVelocityBody(const NavState& x) {
  const Vec3 wind(x.wind.x(), x.wind.y(), 0.0);
  return x.q.toRotationMatrix().transpose() * (x.v - wind);
}

// Drag per unit airspeed: the rotors' part, and the airframe's, which grows with speed (as in PX4's drag fusion).
Scalar dragGain(const FilterParams& params, const Vec3& anchor, const Vec3& air) { return params.drag_k * (1.0 + anchor.x()) + params.drag_k2 * air.norm(); }

}  // namespace

MeasVec predict(Sensor sensor, const NavState& x, const FilterParams& params, const Vec3& anchor, const Vec3& axis) {
  switch (sensor) {
    case Sensor::Gps: return x.p;
    case Sensor::GpsVelocity: return x.v;
    case Sensor::Baro: return MeasVec::Constant(1, -x.p.z());
    case Sensor::Mag: return MeasVec::Constant(1, yawOf(x.q.toRotationMatrix()));
    case Sensor::Vo: return x.scale * (x.q.toRotationMatrix().transpose() * x.v) + x.bvo;
    case Sensor::BodyVelocity: return x.q.toRotationMatrix().transpose() * x.v;
    case Sensor::Drag: return x.ba.head<2>() - dragGain(params, anchor, airVelocityBody(x)) * airVelocityBody(x).head<2>();
    case Sensor::PositionFix: return x.p.head<2>();
    case Sensor::Range: return MeasVec::Constant(1, (x.p - anchor).norm());
    case Sensor::Mag3: return x.q.toRotationMatrix().transpose() * magneticFieldNed();
    case Sensor::Anomaly:
      return MeasVec::Constant(1, anchor.x() + anchor.tail<2>().dot(x.p.head<2>()));
    case Sensor::TerrainHeight:
      return MeasVec::Constant(1, -x.p.z() - (anchor.x() + anchor.y() * x.p.x() + anchor.z() * x.p.y()));
    case Sensor::Airspeed: return MeasVec::Constant(1, airVelocityBody(x).x());
    case Sensor::Flow:  // flow de-rotated by the raw gyro, times the range d (anchor.x): the gyro bias leaks in as d * (bg_y, -bg_x)
      return (x.q.toRotationMatrix().transpose() * x.v).head<2>() - anchor.x() * Vec2(x.bg.y(), -x.bg.x());
    case Sensor::Lidar: {
      // Distance along the beam u = R axis to the plane height = c + dn n + de e.
      const Vec3 g(anchor.y(), anchor.z(), 1.0);
      return MeasVec::Constant(1, -(x.p.z() + anchor.x() + anchor.y() * x.p.x() + anchor.z() * x.p.y()) /
                                      g.dot(x.q.toRotationMatrix() * axis));
    }
  }
  return MeasVec();
}

MeasJac jacobian(Sensor sensor, const NavState& x, const FilterParams& params, const Vec3& anchor, const Vec3& axis) {
  const Mat3 Rt = x.q.toRotationMatrix().transpose();
  MeasJac H;
  switch (sensor) {
    case Sensor::Gps:
      H = MeasJac::Zero(3, kNavDim);
      H.block(0, P, 3, 3).setIdentity();
      break;
    case Sensor::GpsVelocity:
      H = MeasJac::Zero(3, kNavDim);
      H.block(0, V, 3, 3).setIdentity();
      break;
    case Sensor::Baro:
      H = MeasJac::Zero(1, kNavDim);
      H(0, P + 2) = -1.0;
      break;
    case Sensor::Mag: {
      // Central differences: the analytic ZYX form is easy to get wrong and this runs at 10 Hz.
      constexpr Scalar h = 1e-6;
      const Mat3 R = Rt.transpose();
      H = MeasJac::Zero(1, kNavDim);
      for (int i = 0; i < 3; ++i) {
        const Vec3 d = Vec3::Unit(i) * h;
        H(0, TH + i) = wrapPi(yawOf(R * expRot(d)) - yawOf(R * expRot(-d))) / (2.0 * h);
      }
      break;
    }
    case Sensor::Vo: {
      const Vec3 vb = Rt * x.v;
      H = MeasJac::Zero(3, kNavDim);
      H.block(0, V, 3, 3) = x.scale * Rt;
      H.block(0, TH, 3, 3) = x.scale * skew(vb);  // d(R'v)/dtheta for R_true = R Exp(theta)
      H.block(0, BVO, 3, 3).setIdentity();
      H.col(SC) = vb;
      break;
    }
    case Sensor::Drag: {
      const Vec3 air = airVelocityBody(x);
      Eigen::Matrix<Scalar, 2, 3> D = dragGain(params, anchor, air) * Mat3::Identity().topRows<2>();  // d(drag)/d(air)
      if (air.norm() > Scalar(1e-6)) D += params.drag_k2 / air.norm() * air.head<2>() * air.transpose();
      H = MeasJac::Zero(2, kNavDim);
      H.block(0, V, 2, 3) = -D * Rt;
      H.block(0, TH, 2, 3) = -D * skew(air);
      H.block(0, BA, 2, 2).setIdentity();
      H.block(0, W, 2, 2) = D * Rt.leftCols<2>();
      break;
    }
    case Sensor::PositionFix:
      H = MeasJac::Zero(2, kNavDim);
      H.block(0, P, 2, 2).setIdentity();
      break;
    case Sensor::Range: {
      const Vec3 d = x.p - anchor;
      H = MeasJac::Zero(1, kNavDim);
      if (d.norm() > 1e-9) H.block(0, P, 1, 3) = d.normalized().transpose();
      break;
    }
    case Sensor::Mag3:
      H = MeasJac::Zero(3, kNavDim);
      H.block(0, TH, 3, 3) = skew(Rt * magneticFieldNed());  // d(R'm)/dtheta for R_true = R Exp(theta)
      break;
    case Sensor::Anomaly:
      H = MeasJac::Zero(1, kNavDim);
      H.block(0, P, 1, 2) = anchor.tail<2>().transpose();
      break;
    case Sensor::TerrainHeight:
      H = MeasJac::Zero(1, kNavDim);
      H(0, P) = -anchor.y();
      H(0, P + 1) = -anchor.z();
      H(0, P + 2) = -1.0;
      break;
    case Sensor::Airspeed:
      H = MeasJac::Zero(1, kNavDim);
      H.block(0, V, 1, 3) = Rt.row(0);
      H.block(0, TH, 1, 3) = skew(airVelocityBody(x)).row(0);
      H.block(0, W, 1, 2) = -Rt.topLeftCorner<1, 2>();
      break;
    case Sensor::Flow:
      H = MeasJac::Zero(2, kNavDim);
      H.block(0, V, 2, 3) = Rt.topRows<2>();
      H.block(0, TH, 2, 3) = skew(Rt * x.v).topRows<2>();
      H(0, BG + 1) = -anchor.x();
      H(1, BG) = anchor.x();
      break;
    case Sensor::BodyVelocity:
      H = MeasJac::Zero(3, kNavDim);
      H.block(0, V, 3, 3) = Rt;
      H.block(0, TH, 3, 3) = skew(Rt * x.v);
      break;
    case Sensor::Lidar: {
      const Vec3 g(anchor.y(), anchor.z(), 1.0);
      const Scalar den = g.dot(Rt.transpose() * axis);
      const Scalar s = predict(sensor, x, params, anchor, axis)(0);
      H = MeasJac::Zero(1, kNavDim);
      H.block(0, P, 1, 3) = -g.transpose() / den;
      H.block(0, TH, 1, 3) = (s / den) * g.transpose() * Rt.transpose() * skew(axis);  // du/dtheta = -R [axis]x
      break;
    }
  }
  return H;
}

MeasVec residual(Sensor sensor, const MeasVec& z, const MeasVec& h) {
  MeasVec r = z - h;
  if (sensor == Sensor::Mag) r(0) = wrapPi(r(0));
  return r;
}

Scalar gate(int dim) {
  switch (dim) {
    case 1: return 10.83;
    case 2: return 13.82;
    default: return 16.27;
  }
}

Scalar faultGate(int dim) {
  // Exact quantiles: scipy.stats.chi2.isf(1e-5, k).
  static constexpr Scalar kTable[] = {19.51, 23.03, 25.90, 28.47, 30.86, 33.11, 35.26, 37.33,
                                      39.34, 41.30, 43.21, 45.08, 46.91, 48.72, 50.49, 52.24};
  if (dim < 1) return std::numeric_limits<Scalar>::infinity();
  return kTable[std::min(dim, 16) - 1];
}

NavState boxPlus(const NavState& x, const VecN& dx) {
  NavState out = x;
  out.p += dx.segment<3>(P);
  out.v += dx.segment<3>(V);
  out.q = (x.q * expQuat(dx.segment<3>(TH))).normalized();
  out.ba += dx.segment<3>(BA);
  out.bg += dx.segment<3>(BG);
  out.bvo += dx.segment<3>(BVO);
  out.scale += dx(SC);
  out.wind += dx.segment<2>(W);
  return out;
}

VecN boxMinus(const NavState& a, const NavState& b) {
  VecN d;
  d.segment<3>(P) = a.p - b.p;
  d.segment<3>(V) = a.v - b.v;
  d.segment<3>(TH) = logRot(b.q.toRotationMatrix().transpose() * a.q.toRotationMatrix());
  d.segment<3>(BA) = a.ba - b.ba;
  d.segment<3>(BG) = a.bg - b.bg;
  d.segment<3>(BVO) = a.bvo - b.bvo;
  d(SC) = a.scale - b.scale;
  d.segment<2>(W) = a.wind - b.wind;
  return d;
}

Scalar yawSigma(const NavState& x, const MatN& cov) {
  const MeasJac H = jacobian(Sensor::Mag, x, FilterParams{});
  return std::sqrt((H * cov * H.transpose())(0, 0));
}

}  // namespace nav
}  // namespace kestrel
