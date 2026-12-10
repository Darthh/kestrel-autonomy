#pragma once

#include <array>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/nav.hpp"

namespace kestrel {

// Common driver for every navigation filter. It owns the state and covariance, gates
// measurements, and handles latency: it keeps the last few IMU steps (state, covariance,
// IMU sample, measurements applied) so a delayed measurement can be applied at the time it
// was taken and the filter replayed forward to now. All storage is allocated once in the
// constructor; predict() and update() never allocate.
class NavFilter {
 public:
  NavFilter(const FilterParams& params, const NavState& x0, const MatN& P0);
  virtual ~NavFilter() = default;
  NavFilter(const NavFilter&) = delete;
  NavFilter& operator=(const NavFilter&) = delete;

  virtual const char* name() const = 0;

  void predict(const Vec3& accel, const Vec3& gyro, double dt);
  // Returns false (and leaves the state alone) if the innovation fails its 99.9 % gate
  // or the measurement is older than the history.
  bool update(const Measurement& m);
  // Normalized innovation squared against the current state, without applying anything.
  virtual double testNis(const Measurement& m) const = 0;
  // Replaces state and covariance (for example with an independent solution) and clears history.
  void reset(const NavState& x, const MatN& P);
  // After a gyro axis fails: model its rate as unknown (extra process noise) and widen the
  // attitude uncertainty so the aiding sensors can pull attitude back.
  void degradeGyroAxis(int axis, double rate_sigma);

  const NavState& state() const { return x_; }
  const MatN& cov() const { return P_; }
  const FilterParams& params() const { return params_; }
  double lastNis() const { return last_nis_; }

 protected:
  virtual void propagate(const Vec3& accel, const Vec3& gyro, double dt) = 0;
  virtual bool correct(const Measurement& m) = 0;
  bool accept(double nis, int dim);

  FilterParams params_;
  NavState x_;
  MatN P_;
  double last_nis_ = 0.0;

 private:
  static constexpr int kMeasPerStep = 6;
  struct Step {
    NavState x;  // state before this IMU step
    MatN P;
    Vec3 accel = Vec3::Zero();
    Vec3 gyro = Vec3::Zero();
    double dt = 0.0;
    std::array<Measurement, kMeasPerStep> applied;  // undelayed updates after this step
    int n_applied = 0;
  };
  std::vector<Step> ring_;
  std::size_t next_ = 0;
  std::size_t size_ = 0;
};

// Error-state Kalman filter (Sola 2017). With params.iterations > 1 the update is iterated
// (Gauss-Newton), which re-linearises the measurement around each new estimate.
class Eskf final : public NavFilter {
 public:
  using NavFilter::NavFilter;
  const char* name() const override { return params_.iterations > 1 ? "ieskf" : "eskf"; }
  double testNis(const Measurement& m) const override;

 protected:
  void propagate(const Vec3& accel, const Vec3& gyro, double dt) override;
  bool correct(const Measurement& m) override;
};

// Error-state unscented Kalman filter: sigma points are drawn in the 21-D error space and
// mapped onto the state with boxPlus, so attitude never leaves the rotation group.
class Ukf final : public NavFilter {
 public:
  using NavFilter::NavFilter;
  const char* name() const override { return "ukf"; }
  double testNis(const Measurement& m) const override;

 protected:
  void propagate(const Vec3& accel, const Vec3& gyro, double dt) override;
  bool correct(const Measurement& m) override;

 private:
  struct Innovation {
    MeasVec r;
    MeasMat S;
    GainMat Pxz;
  };
  Innovation innovation(const Measurement& m) const;
};

// "eskf", "ieskf" (3 iterations) or "ukf". Throws std::invalid_argument otherwise.
std::unique_ptr<NavFilter> makeFilter(const std::string& kind, FilterParams params, const NavState& x0,
                                      const MatN& P0);

}  // namespace kestrel
