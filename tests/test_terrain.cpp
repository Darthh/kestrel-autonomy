#include <gtest/gtest.h>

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
