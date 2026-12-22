#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <vector>

#include "kestrel/buildings.hpp"
#include "kestrel/nav.hpp"
#include "kestrel/rng.hpp"

namespace kestrel {

class Terrain;

// Radio line of sight from a to b (NED, m): the terrain stays out of 60 % of the first Fresnel
// zone at this wavelength (0.125 m is 2.4 GHz), and no building stands between. No diffraction, path loss or vegetation, so a
// blocked path is simply lost; link_budget (link_budget.hpp) gives a knife-edge loss instead.
bool radioClear(const Terrain& terrain, const Vec3& a, const Vec3& b, double wavelength = 0.125);

// A plane fitted to the terrain around a point: height ~ c + dn * north + de * east. `misfit`
// is how far the terrain curves away from it over the fitting half-width (m, RMS).
struct TerrainPlane {
  double c = 0.0, dn = 0.0, de = 0.0, misfit = 0.0;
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
  // Central differences over +-half_width: the slope seen across that area, not just at the point.
  TerrainPlane planeAt(double north, double east, double half_width) const;

 private:
  struct Wave {
    double kn = 0.0, ke = 0.0, phase = 0.0, amp = 0.0;
  };
  std::array<Wave, 8> waves_{};
  double amplitude_ = 0.0;
  double offset_ = 0.0;
  std::vector<double> grid_;
  double step_ = 0.0;
  std::shared_ptr<const Buildings> buildings_;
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
  bool active_ = false;
};

}  // namespace kestrel
