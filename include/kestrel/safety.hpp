#pragma once

#include <memory>
#include <string>
#include <vector>

#include "kestrel/buildings.hpp"
#include "kestrel/nav.hpp"
#include "kestrel/planner.hpp"

namespace kestrel {

// Lowest height a flight under the monitor can be planned at: lower, and the error of the estimate keeps
// running it into min_agl until the mission gives up and comes home.
constexpr double kLowestPlan = 8.5;  // m

struct SafetyLimits {
  double fence_radius = 800.0;  // m
  Vec2 fence_center = Vec2::Zero();  // home, the same centre the mission measures from
  std::vector<Zone> zones;
  std::shared_ptr<const Buildings> buildings;  // surveyed, or none
  double min_agl = 8.0;         // m above ground, except while landing or taking off
  // Margins on top of 3-sigma position uncertainty. They are smaller than the mission's own
  // (fence buffer 15 m, zone margin 10 m) so the behavior tree always acts first and the
  // monitor only catches what the tree missed.
  double fence_margin = 2.0;    // m
  double zone_margin = 5.0;     // m
  double building_margin = 4.0; // m
  double brake_accel = 4.0;     // m/s^2
  double wing_lateral = 6.87;   // m/s^2, the wing's turn at its bank limit (35 degrees)
};

// Runtime assurance in the simplex style: a small, independent check that sits between the
// behavior tree's controller and the vehicle. If following the command for half a second and
// then braking hard would cross the fence, enter a no-fly zone, reach a building or descend into terrain, it
// substitutes the braking (and climbing) command itself. A wing in cruise cannot brake to a
// hover, so in wing flight the backup is a level turn at the bank limit, left or right, flown
// round a full loiter circle; if neither circle is safe it takes the turn itself. If the
// vehicle is already past a limit, only commands that would take it deeper are refused, so it
// can still leave or land. It knows nothing about the mission, so a bug in the tree cannot
// talk it out of its limits.
class SafetyMonitor {
 public:
  explicit SafetyMonitor(SafetyLimits limits) : limits_(std::move(limits)) {}
  void setLimits(SafetyLimits limits) { limits_ = std::move(limits); }  // in flight: what it is doing carries on
  void setWingMode(bool wing) { wing_ = wing; }  // wing (cruise) flight: turn away instead of braking

  Vec3 filter(const Vec3& accel_cmd, const NavState& nav, double sigma_h, double height_agl, bool near_ground, double t);

  // Someone else has flown in between: what it held back before then no longer counts.
  void resume() { overriding_ = false, reason_.clear(); }

  bool overriding() const { return overriding_; }
  const std::string& reason() const { return reason_; }
  int overrides() const { return overrides_; }      // number of separate interventions
  double blockedFor(double t) const { return overriding_ ? t - since_ : 0.0; }

 private:
  // turn: 0 brakes to a hover, +1 / -1 turns right / left at the bank limit. `broke_at` gets
  // how far into the prediction the first limit was crossed.
  std::string violation(const Vec3& accel, const NavState& nav, double sigma_h, double height_agl, bool near_ground,
                        double t, int turn, double* broke_at) const;

  SafetyLimits limits_;
  bool wing_ = false;
  int turn_ = 1;  // the wing backup's turn direction while overriding
  bool overriding_ = false;
  std::string reason_;
  int overrides_ = 0;
  double since_ = 0.0;
  double last_override_ = 0.0;
};

}  // namespace kestrel
