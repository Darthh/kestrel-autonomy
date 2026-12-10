#include "kestrel/eskf.hpp"

namespace kestrel {

namespace {
constexpr int P = 0, V = 3, TH = 6, BA = 9, BG = 12, BVO = 15;
}  // namespace

Eskf::Eskf(const EskfParams& params, const NavState& x0, const MatN& P0)
    : params_(params), x_(x0), P_(P0) {}

void Eskf::predict(const Vec3& accel, const Vec3& gyro, double dt) {
  const Mat3 R = x_.q.toRotationMatrix();
  const Vec3 a = accel - x_.ba;
  const Vec3 w = gyro - x_.bg;
  const Vec3 a_world = R * a + gravityNed();
  const double phi = std::exp(-dt / params_.vo_bias_tau);

  x_.p += x_.v * dt + 0.5 * a_world * dt * dt;
  x_.v += a_world * dt;
  x_.q = (x_.q * expQuat(w * dt)).normalized();
  x_.bvo *= phi;

  MatN F = MatN::Identity();
  F.block<3, 3>(P, V) = Mat3::Identity() * dt;
  F.block<3, 3>(V, TH) = -R * skew(a) * dt;
  F.block<3, 3>(V, BA) = -R * dt;
  F.block<3, 3>(TH, TH) = expRot(w * dt).transpose();
  F.block<3, 3>(TH, BG) = -Mat3::Identity() * dt;
  F.block<3, 3>(BVO, BVO) = Mat3::Identity() * phi;

  // Velocity noise is isotropic, so rotating it into the world frame leaves it diagonal.
  VecN q = VecN::Zero();
  q.segment<3>(V).setConstant(sq(params_.accel_noise * dt));
  q.segment<3>(TH).setConstant(sq(params_.gyro_noise * dt));
  q.segment<3>(BA).setConstant(sq(params_.accel_bias_rw) * dt);
  q.segment<3>(BG).setConstant(sq(params_.gyro_bias_rw) * dt);
  q.segment<3>(BVO).setConstant(sq(params_.vo_bias_sigma) * (1.0 - phi * phi));

  P_ = F * P_ * F.transpose();
  P_.diagonal() += q;
}

template <int M>
bool Eskf::update(const Eigen::Matrix<double, M, 1>& residual, const Eigen::Matrix<double, M, N>& H,
                  const Eigen::Matrix<double, M, M>& R, double gate) {
  const Eigen::Matrix<double, N, M> PHt = P_ * H.transpose();
  const Eigen::Matrix<double, M, M> S = H * PHt + R;
  const Eigen::Matrix<double, M, M> S_inv = S.inverse();
  last_nis_ = residual.dot(S_inv * residual);
  if (!(last_nis_ <= gate)) return false;  // also rejects NaN

  const Eigen::Matrix<double, N, M> K = PHt * S_inv;
  const MatN I_KH = MatN::Identity() - K * H;
  P_ = I_KH * P_ * I_KH.transpose() + K * R * K.transpose();  // Joseph form keeps P positive definite
  P_ = 0.5 * (P_ + P_.transpose());
  x_ = boxPlus(x_, K * residual);
  return true;
}

bool Eskf::updateGpsPosition(const Vec3& z, double sigma_h, double sigma_v) {
  Eigen::Matrix<double, 3, N> H = Eigen::Matrix<double, 3, N>::Zero();
  H.block<3, 3>(0, P) = Mat3::Identity();
  const Mat3 R = Vec3(sq(sigma_h), sq(sigma_h), sq(sigma_v)).asDiagonal();
  return update<3>(z - x_.p, H, R, kGate3);
}

bool Eskf::updateBaroAltitude(double altitude, double sigma) {
  Eigen::Matrix<double, 1, N> H = Eigen::Matrix<double, 1, N>::Zero();
  H(0, P + 2) = -1.0;  // altitude is -down
  const Eigen::Matrix<double, 1, 1> r(altitude + x_.p.z());
  const Eigen::Matrix<double, 1, 1> R(sq(sigma));
  return update<1>(r, H, R, kGate1);
}

bool Eskf::updateMagYaw(double yaw, double sigma) {
  const Eigen::Matrix<double, 1, 1> r(wrapPi(yaw - yawOf(x_.q.toRotationMatrix())));
  const Eigen::Matrix<double, 1, 1> R(sq(sigma));
  return update<1>(r, yawJacobian(x_), R, kGate1);
}

bool Eskf::updateVoVelocity(const Vec3& v_body, double sigma) {
  const Mat3 R = Mat3::Identity() * sq(sigma);
  return update<3>(v_body - voModel(x_), voJacobian(x_), R, kGate3);
}

double Eskf::yawSigma() const {
  const Eigen::Matrix<double, 1, N> H = yawJacobian(x_);
  return std::sqrt((H * P_ * H.transpose())(0, 0));
}

Vec3 Eskf::voModel(const NavState& x) {
  return x.q.toRotationMatrix().transpose() * x.v + x.bvo;
}

Eigen::Matrix<double, 3, Eskf::N> Eskf::voJacobian(const NavState& x) {
  const Mat3 Rt = x.q.toRotationMatrix().transpose();
  Eigen::Matrix<double, 3, N> H = Eigen::Matrix<double, 3, N>::Zero();
  H.block<3, 3>(0, V) = Rt;
  H.block<3, 3>(0, TH) = skew(Rt * x.v);  // d(R^T v)/dtheta for R_true = R Exp(theta)
  H.block<3, 3>(0, BVO) = Mat3::Identity();
  return H;
}

Eigen::Matrix<double, 1, Eskf::N> Eskf::yawJacobian(const NavState& x) {
  // Central differences: the analytic ZYX form is easy to get wrong and this runs at 10 Hz.
  constexpr double h = 1e-6;
  const Mat3 R = x.q.toRotationMatrix();
  Eigen::Matrix<double, 1, N> H = Eigen::Matrix<double, 1, N>::Zero();
  for (int i = 0; i < 3; ++i) {
    const Vec3 d = Vec3::Unit(i) * h;
    H(0, TH + i) = wrapPi(yawOf(R * expRot(d)) - yawOf(R * expRot(-d))) / (2.0 * h);
  }
  return H;
}

NavState Eskf::boxPlus(const NavState& x, const VecN& dx) {
  NavState out = x;
  out.p += dx.segment<3>(P);
  out.v += dx.segment<3>(V);
  out.q = (x.q * expQuat(dx.segment<3>(TH))).normalized();
  out.ba += dx.segment<3>(BA);
  out.bg += dx.segment<3>(BG);
  out.bvo += dx.segment<3>(BVO);
  // The covariance reset Jacobian (I - [dtheta/2]x) is second order for small corrections; omitted.
  return out;
}

}  // namespace kestrel
