#include <gtest/gtest.h>

#include <string>

#include "kestrel/config.hpp"
#include "kestrel/nav_filter.hpp"
#include "kestrel/perception.hpp"
#include "kestrel/scenario.hpp"
#include "kestrel/simulation.hpp"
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
  // No ground is as high as what is said to be over all of it.
  const Terrain posts(0.0, 1, {0, 4, 1, 9, 2, 30, 5, 0, 3}, 50.0);
  for (const Terrain* land : {&terrain, &posts}) {
    double top = 0.0;
    for (double north = -1000.0; north <= 1000.0; north += 12.5)
      for (double east = -1000.0; east <= 1000.0; east += 12.5) top = std::max(top, land->height(north, east));
    EXPECT_GT(top, 5.0);
    EXPECT_FALSE(land->under(top));
    EXPECT_TRUE(land->under(200.0));
  }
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

namespace {

SensorSpec roughMap(double error, double cell = 0.0, double shift = 0.0) {
  SensorSpec spec;
  spec.terrain_map_error = error;
  spec.terrain_map_cell = cell;
  spec.terrain_map_shift = shift;
  return spec;
}

}  // namespace

TEST(TerrainMap, IsRightAtHomeAndAsWrongElsewhereAsItSays) {
  const Terrain ground(20.0, 7);
  const SensorSpec spec = roughMap(2.4);
  const Vec2 home(120.0, -40.0);
  double far = 0.0, near = 0.0;
  int n = 0;
  for (std::uint64_t seed = 1; seed <= 40; ++seed) {
    const Terrain map = ground.mapped(spec, spec, home, seed);
    EXPECT_NEAR(map.height(home.x(), home.y()), ground.height(home.x(), home.y()), 1e-9);
    const auto wrong = [&](double north, double east) { return map.height(north, east) - ground.height(north, east); };
    for (double north = 1000.0; north < 5000.0; north += 400.0) {
      far += sq(wrong(north, 700.0));
      near += sq(wrong(north, 700.0) - wrong(north + 15.0, 700.0));
      ++n;
    }
  }
  EXPECT_NEAR(std::sqrt(far / n), ground.mapped(spec, spec, home, 1).unsure(), 0.5);
  EXPECT_LT(std::sqrt(near / n), 0.6);  // 15 m on, it is almost the same mistake
  EXPECT_EQ(ground.unsure(), 0.0);
}

TEST(TerrainMap, HoldsTheGroundAtItsPostsAndCurvesBetweenThem) {
  const Terrain ground(20.0, 7);
  const SensorSpec spec = roughMap(0.0, 30.0);
  const Terrain map = ground.mapped(spec, spec, Vec2::Zero(), 1);
  EXPECT_NEAR(map.height(210.0, -90.0), ground.height(210.0, -90.0), 1e-9);
  double off = 0.0, between = 0.0;
  int n = 0;
  for (double north = -900.0; north < 900.0; north += 37.0) {
    for (double east = -900.0; east < 900.0; east += 41.0, ++n) {
      off += sq(map.height(north, east) - ground.height(north, east));
      between += sq(map.planeAt(north, east, 2.0).between);
    }
  }
  EXPECT_LT(std::sqrt(off / n), 1.0);
  EXPECT_GT(std::sqrt(between / off), 0.5);  // what it states about that is about right
  EXPECT_LT(std::sqrt(between / off), 2.0);
}

TEST(TerrainMap, TheSameMistakeReadTenTimesIsNoSurer) {
  EXPECT_NEAR(repeatedErrorSigma(2.0, 100.0, 10000.0), 2.0, 1e-9);  // far apart, each reading is a new one
  // n readings on the way over a stretch say as much together as one reading each two lengths.
  EXPECT_NEAR(repeatedErrorSigma(2.0, 100.0, 1.0) / std::sqrt(200.0), 2.0, 0.02);
}

TEST(TerrainNav, FindsTheTrackOnAMapThatIsTooHigh) {
  const Terrain ground(20.0, 7);
  const SensorSpec spec = roughMap(4.0);
  int inside = 0;
  for (std::uint64_t seed = 1; seed <= 10; ++seed) {
    const Terrain map = ground.mapped(spec, spec, Vec2::Zero(), seed);
    TerrainNav tan(map, 400, seed);
    Rng rng(seed + 50);
    Vec2 truth(100.0, -50.0);
    tan.start(truth + Vec2(25.0, -20.0), Mat2::Identity() * sq(40.0));
    for (int i = 0; i < 600; ++i) {
      truth += Vec2(0.7, 0.7);
      tan.predict(Vec2(0.7, 0.7), 0.3);
      tan.update(ground.height(truth.x(), truth.y()) + rng.normal(0.5), 0.8);
    }
    const Vec2 e = tan.mean() - truth;
    inside += e.dot((tan.covariance() + Mat2::Identity()).inverse() * e) < 13.8;  // 99.9 %
  }
  EXPECT_GE(inside, 9);
}

// Level flight over hills with a map that has them 4 m too high, heights and velocity only. Each filter has to put that
// down to the map, and not to where it is.
TEST(MapError, EveryFilterLearnsHowFarTheMapIsOff) {
  const Terrain hills(20.0, 7);
  for (const char* kind : {"eskf", "ukf", "iekf"}) {
    for (const bool learns : {true, false}) {
      NavState x;
      x.p = Vec3(0.0, 0.0, -60.0);
      x.v = Vec3(10.0, 0.0, 0.0);
      MatN P = defaultStartCov();
      P(0, 0) = P(1, 1) = sq(5.0);
      auto f = makeFilter(kind, FilterParams{}, x, P);
      if (learns) f->enableMapError(4.0, 1e6);
      Vec3 truth = x.p;
      for (int k = 1; k <= 12000; ++k) {
        truth += x.v * 0.005;
        f->predict(-gravityNed(), Vec3::Zero(), 0.005);
        if (k % 20 == 0) {
          f->update(bodyVelocityMeasurement(x.v, 0.01 * Mat3::Identity(), 5));  // late, so that the filter flies it again
          f->update(baroMeasurement(-truth.z(), 0.4));
        }
        if (k % 40 == 0) {
          const TerrainPlane plane = hills.planeAt(f->state().p.x(), f->state().p.y(), 2.0);
          f->update(terrainHeightMeasurement(-truth.z() - hills.height(truth.x(), truth.y()), 0.5, plane.c + 4.0, plane.dn, plane.de));
        }
      }
      const double off = (f->state().p - truth).head<2>().norm();
      if (learns) {
        EXPECT_NEAR(f->mapError(), 4.0, 0.5) << kind;
        EXPECT_LT(f->mapErrorSigma(), 0.5) << kind;
        EXPECT_LT(off, 3.0) << kind;
      } else {
        EXPECT_GT(off, 5.0) << kind;  // it trusts the map, and is led away
      }
    }
  }
}

TEST(MapError, OfNothingChangesNothing) {
  NavState x;
  x.p = Vec3(3.0, -2.0, -40.0);
  MatN P = defaultStartCov();
  P(0, 1) = P(1, 0) = 0.3;
  auto plain = makeFilter("eskf", FilterParams{}, x, P), with = makeFilter("eskf", FilterParams{}, x, P);
  with->enableMapError(1e-9, 100.0);
  for (auto* f : {plain.get(), with.get()}) {
    for (int k = 0; k < 50; ++k) f->predict(-gravityNed() + Vec3(0.3, 0.1, 0.0), Vec3(0.0, 0.0, 0.1), 0.005);
    ASSERT_TRUE(f->update(terrainHeightMeasurement(30.5, 0.4, 10.0, 0.2, -0.1)));
    ASSERT_TRUE(f->update(baroMeasurement(40.2, 0.4)));
  }
  EXPECT_LT((plain->state().p - with->state().p).norm(), 1e-9);
  EXPECT_LT((plain->cov() - with->cov()).cwiseAbs().maxCoeff(), 1e-9);
}

TEST(TerrainMap, PlacesWhatTheCameraSeesByTheMapAndSaysHowSurely) {
  const Terrain ground(20.0, 7);
  const SensorSpec spec = roughMap(3.0);
  const Terrain map = ground.mapped(spec, spec, Vec2::Zero(), 5);
  CameraSpec look;
  look.half_angle = 1.0;
  look.detect_prob = 1.0;
  look.false_alarms = 0.0;
  look.bearing_sigma = 0.0;
  NavState x;
  x.p = Vec3(400.0, 300.0, -80.0);
  const MatN exact = MatN::Identity() * 1e-12;
  const Vec2 person(440.0, 300.0);  // 27 degrees off straight down
  SarCamera camera(look, {person}, 1);
  const auto told = camera.observe(x.p, x.q, x, exact, nullptr, &ground), by_map = camera.observe(x.p, x.q, x, exact, nullptr, &ground, &map);
  ASSERT_EQ(told.size(), 1u);
  ASSERT_EQ(by_map.size(), 1u);
  EXPECT_LT((told[0].position - person).norm(), 0.05);
  const double off = (by_map[0].position - person).norm();
  EXPECT_GT(off, 0.1);
  EXPECT_GT(std::sqrt(by_map[0].cov(0, 0)), 1.0);
  EXPECT_LT(off, 4.0 * std::sqrt(by_map[0].cov(0, 0)));
}

// The same hills and the same wrong map, once with the drone told how good its map is and once without.
TEST(TerrainMap, ADroneThatIsToldFindsHome) {
  Config c = Config::load(std::string(KESTREL_SCENARIO_DIR) + "/terrain_nav_rough_map.cfg");
  const RunResult told = runScenario(Scenario::fromConfig(c), 3);
  EXPECT_EQ(told.outcome, "completed");
  EXPECT_LT(told.landing_error.value_or(1e9), 100.0);
  c.set("sensor_mismatch=1");
  for (const char* key : {"terrain_map_error", "terrain_map_cell", "terrain_map_shift"}) {
    c.set(std::string("truth_") + key + "=" + c.text(key, "0"));
    c.set(std::string(key) + "=0");
  }
  const RunResult trusting = runScenario(Scenario::fromConfig(c), 3);
  EXPECT_GT(trusting.landing_error.value_or(0.0), 300.0);
}

TEST(TerrainMap, RefusesWhatTheFilterCannotLearn) {
  Config c;
  c.set("terrain_map_cell=30");
  EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error);  // a map with gaps and no error
  c.set("terrain_map_error=2");
  EXPECT_NO_THROW(Scenario::fromConfig(c));
  c.set("terrain_nav=1");
  c.set("gnss_pseudorange=1");
  c.set("gnss_tight=1");
  EXPECT_THROW(Scenario::fromConfig(c), std::runtime_error);
}
