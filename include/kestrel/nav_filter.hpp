#pragma once

#include <array>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/nav.hpp"

namespace kestrel {

// One receiver epoch for tightly coupled GNSS (gnss.hpp's model): per satellite its line of
// sight, its pseudorange and pseudorange rate relative to the satellite's own range and range
// rate to the origin (rho = -u.p + clock bias, rate = -u.v + clock drift), and their 1-sigma noise.
struct GnssEpoch {
  static constexpr int kMaxSats = 16;
  int count = 0;
  std::array<int, kMaxSats> prn{};
  std::array<Vec3, kMaxSats> los;
  std::array<Scalar, kMaxSats> range{}, range_sigma{}, rate{}, rate_sigma{};  // rate_sigma 0: no rate
};

// What RAIM made of an epoch's ranges, tested against the filter's prediction.
struct GnssCheck {
  bool ok = false;          // false: the ranges disagree and no single satellite explains it; none fused
  int used = 0;             // satellites fused
  int excluded_prn = -1;    // the satellite left out, if any
  Scalar test = 0, threshold = 0;  // innovation chi-square of the ranges used, and its 1e-5 threshold
  Scalar held_out_nis = 0;  // the excluded satellite's own innovation NIS
};

// Common driver for every navigation filter. It owns the state and covariance, gates
// measurements, and handles latency: it keeps the last few IMU steps (state, covariance,
// IMU sample, measurements applied) so a delayed measurement can be applied at the time it
// was taken and the filter replayed forward to now. All storage is allocated once in the
// constructor; predict() and update() never allocate.
class NavFilter {
 public:
  NavFilter(const FilterParams& params, const NavState& x0, const MatN& P0);
  virtual ~NavFilter() = default;
  NavFilter& operator=(const NavFilter&) = delete;

  virtual const char* name() const = 0;
  // A deep copy: state, covariance and the replay history (sim checkpoints).
  virtual std::unique_ptr<NavFilter> clone() const = 0;

  void predict(const Vec3& accel, const Vec3& gyro, Scalar dt);
  // Returns false (and leaves the state alone) if the innovation fails its 99.9 % gate
  // or the measurement is older than the history or cannot be recorded for replay.
  bool update(const Measurement& m);
  // Normalized innovation squared against the current state, without applying anything.
  virtual Scalar testNis(const Measurement& m) const = 0;
  // Replaces state and covariance (for example with an independent solution) and clears history.
  void reset(const NavState& x, const MatN& P);
  // After a gyro axis fails: model its rate as unknown (extra process noise) and widen the
  // attitude uncertainty so the aiding sensors can pull attitude back.
  void degradeGyroAxis(int axis, Scalar rate_sigma);
  // The IMU as a whole reads wrong: lean on the aiding sensors, and forget how sure the state was.
  void degradeImu(Scalar accel_sigma, Scalar rate_sigma);
  // What the IMU's readings scatter by, as measured in flight; zero goes back to the noise it was built with.
  void setImuScatter(Scalar accel, const Vec3& gyro) { params_.accel_scatter = accel, params_.gyro_scatter = gyro; }
  // Adds variance to the position and velocity, here and in the history.
  void doubtMotion(Scalar position_sigma, Scalar velocity_sigma);
  void doubtHeading(Scalar sigma);

  // Tightly coupled GNSS. enableClock() adds receiver clock bias (m) and drift (m/s) states and
  // their cross-covariance with the 21 navigation errors, kept here so every filter variant
  // shares them: each still propagates and corrects its own state as before, while the clock
  // follows a random-walk drift model, the cross-covariance follows the ESKF error transition,
  // and every update carries over to the clock through it. Allocates; nothing changes until called.
  void enableClock(Scalar bias_sigma, Scalar drift_sigma, Scalar bias_rw, Scalar drift_rw);
  const Vec2& clock() const { return c_; }
  const Mat2& clockCov() const { return Pcc_; }
  // RAIM on the innovations of the epoch's ranges against the prediction (chi-square at a 1e-5
  // false-alarm rate, so it works with any number of satellites, even fewer than four); if the
  // test fails, the one satellite (of three or more) whose exclusion passes best is left out, or
  // the epoch is refused. Then each range and rate used is fused in turn (rates gated one by one).
  // `hold_out` (a PRN, or -1) stays out, and its NIS says whether it agrees again. With `raim`
  // false every range is fused untested.
  GnssCheck updateGnss(GnssEpoch epoch, int hold_out = -1, bool raim = true);

  // Heights against a terrain map that is itself wrong. enableMapError() adds the map's height error under the drone
  // (m, + where the map is too high) as one more state beside the 21, with its cross-covariance, for every filter
  // variant alike. It stays much the same over `length` metres of the way, with `sigma` in the long run, so the heights
  // teach the filter what it is, and what then fixes the position is the shape of the ground. TerrainHeight and Lidar
  // measurements are fused with it here, linearly. Nothing changes until called.
  // shortcut: not together with enableClock(), whose states would need a cross-covariance with this one.
  void enableMapError(Scalar sigma, Scalar length);
  Scalar mapError() const { return map_.error; }
  Scalar mapErrorSigma() const { return std::sqrt(map_.var); }

  const NavState& state() const { return x_; }
  const MatN& cov() const { return P_; }
  const FilterParams& params() const { return params_; }
  Scalar lastNis() const { return last_nis_; }

 protected:
  NavFilter(const NavFilter&) = default;  // for clone(); protected so a filter is never sliced
  virtual void propagate(const Vec3& accel, const Vec3& gyro, Scalar dt) = 0;
  virtual bool correct(const Measurement& m) = 0;
  bool accept(Scalar nis, int dim);
  // correct(), plus the clock's share of the update when the clock states are on.
  bool apply(const Measurement& m);
  void advance(const Vec3& accel, const Vec3& gyro, Scalar dt);  // propagate(), plus the clock
  void fuseEpoch(const GnssEpoch& e);  // the ranges and rates, sequentially, no RAIM
  bool fuseHeight(const Measurement& m);  // against a map with an error

  FilterParams params_;
  NavState x_;
  MatN P_;
  Scalar last_nis_ = 0.0;

 private:
  void widen(const VecN& sigma);  // the history too, or the next delayed update rewinds to the narrower covariance
  struct Step {
    NavState x;  // state before this IMU step
    MatN P;
    Vec3 accel = Vec3::Zero();
    Vec3 gyro = Vec3::Zero();
    Scalar dt = 0.0;
    std::size_t first = 0, last = 0;
  };
  std::vector<Step> ring_;
  // Share slots across steps so coincident sensor updates can use the quiet steps' space.
  // Indices (zero ends a list) keep checkpoint copies independent.
  struct Update {
    Measurement measurement;
    std::size_t next = 0;
  };
  std::vector<Update> updates_;
  std::size_t free_ = 1;
  void recycle(Step& step);
  void remember(Step& step, const Measurement& m);
  std::size_t next_ = 0;
  std::size_t size_ = 0;

  // Clock states (tightly coupled GNSS), and their history beside ring_ for delayed updates.
  Vec2 c_ = Vec2::Zero();  // bias m, drift m/s
  Mat2 Pcc_ = Mat2::Zero();
  Eigen::Matrix<Scalar, kNavDim, 2> Pxc_ = Eigen::Matrix<Scalar, kNavDim, 2>::Zero();
  Scalar bias_rw_ = 0, drift_rw_ = 0;
  struct ClockStep {
    Vec2 c;
    Mat2 Pcc;
    Eigen::Matrix<Scalar, kNavDim, 2> Pxc;
    GnssEpoch epoch;  // fused after this step (count 0: none)
  };
  std::vector<ClockStep> clock_ring_;

  struct MapError {
    Scalar error = 0, var = 0;
    VecN cross = VecN::Zero();  // with the navigation errors
  };
  MapError map_;
  Scalar map_sigma_ = 0, map_length_ = 1;  // map_sigma_ 0: off
  std::vector<MapError> map_ring_;         // beside ring_, like the clock's
};

// Error-state Kalman filter (Sola 2017). With params.iterations > 1 the update is iterated
// (Gauss-Newton), which re-linearises the measurement around each new estimate.
class Eskf final : public NavFilter {
 public:
  using NavFilter::NavFilter;
  std::unique_ptr<NavFilter> clone() const override { return std::make_unique<Eskf>(*this); }
  const char* name() const override { return params_.iterations > 1 ? "ieskf" : "eskf"; }
  Scalar testNis(const Measurement& m) const override;

 protected:
  void propagate(const Vec3& accel, const Vec3& gyro, Scalar dt) override;
  bool correct(const Measurement& m) override;
};

// Error-state unscented Kalman filter: sigma points are drawn in the 21-D error space and
// mapped onto the state with boxPlus, so attitude never leaves the rotation group.
class Ukf final : public NavFilter {
 public:
  using NavFilter::NavFilter;
  std::unique_ptr<NavFilter> clone() const override { return std::make_unique<Ukf>(*this); }
  const char* name() const override { return "ukf"; }
  Scalar testNis(const Measurement& m) const override;

 protected:
  void propagate(const Vec3& accel, const Vec3& gyro, Scalar dt) override;
  bool correct(const Measurement& m) override;

 private:
  struct Innovation {
    MeasVec r;
    MeasMat S;
    GainMat Pxz;
  };
  Innovation innovation(const Measurement& m) const;
};

// Right-invariant EKF (Barrau & Bonnabel 2017), the "imperfect" form with IMU biases. Attitude,
// velocity and position errors live on SE_2(3) in the world frame, where their transition is
// [I 0 0; g^x dt I 0; g^x dt^2/2 I dt I]: it depends on neither the IMU sample nor the estimate,
// so a poor estimate cannot create information along unobservable directions. Corrections are
// applied with the SE_2(3) exponential. cov() stays in the ESKF layout for every consumer; the
// filter converts to invariant coordinates at the current estimate, which is lossless.
class Iekf final : public NavFilter {
 public:
  using NavFilter::NavFilter;
  std::unique_ptr<NavFilter> clone() const override { return std::make_unique<Iekf>(*this); }
  const char* name() const override { return "iekf"; }
  Scalar testNis(const Measurement& m) const override;

 protected:
  void propagate(const Vec3& accel, const Vec3& gyro, Scalar dt) override;
  bool correct(const Measurement& m) override;
};

namespace nav {
// d(ESKF error)/d(invariant error) at x, and its inverse.
MatN fromInvariant(const NavState& x);
MatN toInvariant(const NavState& x);
// Invariant-error transition over one IMU step. Only the bias columns depend on the estimate
// and the IMU sample; the SE_2(3) block is the same everywhere.
MatN invariantTransition(const NavState& x, const Vec3& accel, const Vec3& gyro, Scalar dt, const FilterParams& params);
// x corrected by an invariant error: R+ = Exp(dtheta) R, v+ = Exp(dtheta) v + Jl dv, likewise p.
NavState invariantRetract(const NavState& x, const VecN& xi);
}  // namespace nav

// "eskf", "ieskf" (3 iterations), "ukf" or "iekf". Throws std::invalid_argument otherwise.
std::unique_ptr<NavFilter> makeFilter(const std::string& kind, FilterParams params, const NavState& x0,
                                      const MatN& P0);

}  // namespace kestrel
