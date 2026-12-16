#include <gtest/gtest.h>

#include "kestrel/nav_filter.hpp"
#include "kestrel/terrain.hpp"

using namespace kestrel;

TEST(Terrain, IsZeroAtHomeAndHasTheRequestedRelief) {
  const Terrain terrain(20.0, 7);
  EXPECT_NEAR(terrain.height(0.0, 0.0), 0.0, 1e-12);
  double sum = 0.0, sum_sq = 0.0;
  int n = 0;
  for (double north = -1000.0; north <= 1000.0; north += 25.0) {
    for (double east = -1000.0; east <= 1000.0; east += 25.0) {
      const double h = terrain.height(north, east);
      sum += h;
      sum_sq += h * h;
      ++n;
    }
  }
  const double sd = std::sqrt(sum_sq / n - sq(sum / n));
  EXPECT_NEAR(sd, 10.0, 3.0);  // amplitude / 2
  EXPECT_EQ(Terrain().height(123.0, -45.0), 0.0);
}

TEST(TerrainNav, ConvergesOnTheTrueTrackFromAWrongStart) {
  const Terrain terrain(20.0, 7);
  TerrainNav tan(terrain, 400, 3);
  Rng rng(4);
  Vec2 truth(100.0, -50.0);
  tan.start(truth + Vec2(25.0, -20.0), Mat2::Identity() * sq(40.0));
  const Vec2 velocity(7.0, 7.0);  // m/s, 10 Hz updates
  for (int i = 0; i < 600; ++i) {
    truth += velocity * 0.1;
    tan.predict(velocity * 0.1, 0.3);
    tan.update(terrain.height(truth.x(), truth.y()) + rng.normal(0.5), 0.8);
  }
  EXPECT_LT((tan.mean() - truth).norm(), 10.0);
  EXPECT_TRUE(tan.converged());
}

TEST(Terrain, PlaneFitsTheLocalSlopeAndReportsCurvature) {
  const Terrain terrain(20.0, 7);
  const double n = 140.0, e = -60.0, h = 1e-3;
  const TerrainPlane fine = terrain.planeAt(n, e, h);
  EXPECT_NEAR(fine.dn, (terrain.height(n + h, e) - terrain.height(n - h, e)) / (2 * h), 1e-6);
  EXPECT_NEAR(fine.c + fine.dn * n + fine.de * e, terrain.height(n, e), 1e-9);
  EXPECT_LT(fine.misfit, 1e-4);                     // a plane is exact over a millimetre
  EXPECT_GT(terrain.planeAt(n, e, 30.0).misfit, 0.05);  // and not over 30 m of hills
  EXPECT_EQ(Terrain().planeAt(n, e, 10.0).misfit, 0.0);
}

TEST(TerrainNav, ALaserHeightPullsTheEstimateAlongTheSlope) {
  // On the steepest nearby spot, the vehicle is truly 10 m uphill of where the filter thinks.
  // The laser reads less height than predicted, so the update moves the estimate uphill.
  const Terrain terrain(20.0, 7);
  Vec2 at(0.0, 0.0), grad(0.0, 0.0);
  for (double n = -300.0; n <= 300.0; n += 20.0) {
    for (double e = -300.0; e <= 300.0; e += 20.0) {
      const TerrainPlane p = terrain.planeAt(n, e, 10.0);
      if (Vec2(p.dn, p.de).norm() > grad.norm()) at = Vec2(n, e), grad = Vec2(p.dn, p.de);
    }
  }
  ASSERT_GT(grad.norm(), 0.1);
  NavState x;
  x.p = Vec3(at.x(), at.y(), -50.0);
  const Vec2 uphill = grad.normalized();
  const Vec3 truth = x.p + Vec3(10.0 * uphill.x(), 10.0 * uphill.y(), 0.0);
  const TerrainPlane plane = terrain.planeAt(at.x(), at.y(), 10.0);
  const double laser = -truth.z() - terrain.height(truth.x(), truth.y());
  MatN P = defaultStartCov();
  P(0, 0) = P(1, 1) = sq(10.0);
  auto f = makeFilter("eskf", FilterParams{}, x, P);
  ASSERT_TRUE(f->update(terrainHeightMeasurement(laser, std::hypot(0.1, plane.misfit), plane.c, plane.dn, plane.de)));
  EXPECT_GT((f->state().p - x.p).head<2>().dot(uphill), 2.0);
  EXPECT_LT(f->cov()(0, 0) + f->cov()(1, 1), 2.0 * sq(10.0));
}

TEST(Terrain, RadioNeedsLineOfSightAndFresnelClearance) {
  std::vector<double> grid(65 * 65, 0.0);
  for (int row = 0; row < 65; ++row) grid[static_cast<std::size_t>(row * 65 + 42)] = 30.0;  // a 30 m ridge 200 m east
  const Terrain ridge(0.0, 7, grid, 20.0);
  const Vec3 mast(0.0, 0.0, -2.0);
  EXPECT_TRUE(radioClear(Terrain(), mast, Vec3(0.0, 600.0, -40.0)));
  EXPECT_FALSE(radioClear(ridge, mast, Vec3(0.0, 400.0, -40.0)));                   // the ridge is in the way
  EXPECT_TRUE(radioClear(ridge, Vec3(0.0, 0.0, -50.0), Vec3(0.0, 400.0, -50.0)));   // 20 m over it
  EXPECT_FALSE(radioClear(ridge, Vec3(0.0, 0.0, -31.0), Vec3(0.0, 400.0, -31.0)));  // 1 m over it: inside the Fresnel zone
  EXPECT_TRUE(radioClear(ridge, Vec3(0.0, 0.0, -31.0), Vec3(0.0, 100.0, -31.0)));   // both short of the ridge
}
