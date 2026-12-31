#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <vector>

#include "kestrel/buildings.hpp"
#include "kestrel/nav.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/sensors.hpp"

namespace kestrel {

class Terrain;

// Radio line of sight from a to b (NED, m): the terrain stays out of 60 % of the first Fresnel
// zone at this wavelength (0.125 m is 2.4 GHz), and no building stands between. No diffraction, path loss or vegetation, so a
// blocked path is simply lost; link_budget (link_budget.hpp) gives a knife-edge loss instead.
bool radioClear(const Terrain& terrain, const Vec3& a, const Vec3& b, double wavelength = 0.125);
// Whether a ray from receiver (NED) toward unit vector `los` clears terrain and buildings up to
// max_range. When hit_distance is given, receives the nearest hit distance (NaN if clear).
bool gnssLineOfSight(const Terrain& terrain, const Vec3& receiver, const Vec3& los, double max_range = 2000.0,
                     double* hit_distance = nullptr);

// A plane fitted to the terrain around a point: height ~ c + dn * north + de * east. `misfit`
// is how far the terrain curves away from it over the fitting half-width (m, RMS).
struct TerrainPlane {
  double c = 0.0, dn = 0.0, de = 0.0, misfit = 0.0;
  // Of a map, m, 1-sigma: how wrong the height may be because the whole of it lies a little off, and because
  // it only knows the ground at its posts.
  double shifted = 0.0, between = 0.0;
};

// Smooth procedural terrain: a sum of plane waves with random directions and wavelengths
// between 90 and 420 m. Heights are in metres up, and 0 at the home pad.
class Terrain {
 public:
  Terrain() = default;  // flat
  Terrain(double amplitude, std::uint64_t seed, const std::vector<double>& grid = {}, double step = 0.0);
  double height(double north, double east) const;
  // The ground, or the roof of a building standing on it: what a laser or a camera sees from above.
  double surface(double north, double east) const;
  void setBuildings(std::shared_ptr<const Buildings> buildings) { buildings_ = std::move(buildings); }
  const Buildings* buildings() const { return buildings_.get(); }
  bool flat() const { return amplitude_ == 0.0 && grid_.empty(); }
  // Whether a point this high (m up) is over all of the ground, wherever it is: height() need not be asked.
  bool under(double up) const { return up > highest_; }
  // Central differences over +-half_width: the slope seen across that area, not just at the point.
  TerrainPlane planeAt(double north, double east, double half_width) const;

  // This ground as a map has it: sampled at posts, the whole of it shifted, with a height error that is much
  // the same from one place to the next (the terrain_map_ figures of `made`). The map is right at `home`, where
  // the drone stood on it and set its height. `stated` is how good the map says it is.
  Terrain mapped(const SensorSpec& made, const SensorSpec& stated, const Vec2& home, std::uint64_t seed) const;
  // m, 1-sigma: how wrong its heights may be. 0 for the ground itself.
  double unsure() const { return std::sqrt(2.0) * error_; }  // its error here less that at home
  // m, over which its error stays much the same, and between its posts.
  double errorLength() const { return length_; }
  double cell() const { return stated_cell_; }

 private:
  struct Wave {
    double kn = 0.0, ke = 0.0, phase = 0.0, amp = 0.0;
  };
  std::array<Wave, 8> waves_{};
  double amplitude_ = 0.0;
  double offset_ = 0.0;
  double highest_ = 1e-6;  // m, no ground is higher; with a little to spare for rounding
  std::vector<double> grid_;  // side_ x side_ round the origin
  std::size_t side_ = 0;
  double step_ = 0.0;
  std::shared_ptr<const Buildings> buildings_;
  // A map only: the ground it is of, and what is wrong with it.
  std::shared_ptr<const Terrain> ground_;
  std::vector<Wave> wrong_;
  Vec2 off_ = Vec2::Zero();
  double cell_ = 0.0, datum_ = 0.0;
  double error_ = 0.0, length_ = 1.0, shift_ = 0.0, stated_cell_ = 0.0;  // as stated
};

// The noise to state for a map's height read every `step` metres of the way, when its error of `sigma` stays
// much the same over `length` metres: reading the same mistake ten times does not make it ten times surer.
double repeatedErrorSigma(double sigma, double length, double step);

// The surface a vehicle follows to keep its height above hilly ground: never below the ground, and
// no steeper than it can climb at speed, so it starts up before a steep hill and comes down after it.
class FollowSurface {
 public:
  // Covers the square `reach` metres around a centre; beyond it, the height at the edge.
  FollowSurface(const Terrain& ground, const Vec2& center, double reach, double max_slope);
  double height(const Vec2& p) const;  // m up from the launch datum
  Vec2 slope(const Vec2& p) const;     // m up for each metre north and east
  double reach() const { return reach_; }
  // The same buildings on flat ground, as tall as they stand above this surface.
  std::shared_ptr<const Terrain> flattened(const Buildings* buildings) const;

 private:
  double at(int i, int j) const { return heights_[static_cast<std::size_t>(i) * static_cast<std::size_t>(n_) + static_cast<std::size_t>(j)]; }
  // The cell under a point and the place in it, 0 to 1.
  std::pair<Eigen::Vector2i, Vec2> cellOf(const Vec2& p) const;
  Vec2 low_ = Vec2::Zero();
  double reach_ = 0.0, cell_ = 1.0, max_slope_ = 0.0;
  int n_ = 0;
  std::vector<double> heights_;
};

// Terrain-aided navigation: a particle filter over horizontal position. Particles move with
// the navigation filter's velocity and are weighted by how well the terrain height under
// them matches altitude minus laser range. With GPS gone it bounds horizontal drift over
// terrain with enough relief.
class TerrainNav {
 public:
  TerrainNav(const Terrain& terrain, int particles, std::uint64_t seed);
  void start(const Vec2& north_east, const Mat2& cov);
  void stop() { active_ = false; }
  bool active() const { return active_; }

  void predict(const Vec2& displacement, double sigma);
  // Each particle learns the map's own error as it goes (terrain.unsure()), so what counts is the shape of the
  // ground and not how high the map has it.
  void update(double measured_terrain_height, double sigma);

  Vec2 mean() const;
  Mat2 covariance() const;
  // Unimodal and tight enough to hand to the navigation filter as a position fix.
  bool converged(double max_sigma = 12.0) const;

 private:
  const Terrain& terrain_;
  Rng rng_;
  std::vector<Vec2> particles_;
  std::vector<double> weights_;
  std::vector<Vec2> scratch_;
  std::vector<double> wrong_, wrong_scratch_;  // m, the map's error where each particle is
  double wrong_var_ = 0.0, step_ = 0.0;        // m^2, alike for all of them; m moved since the last height
  bool active_ = false;
};

}  // namespace kestrel
