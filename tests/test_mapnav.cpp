#include <gtest/gtest.h>

#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <memory>
#include <string>
#include <tuple>
#include <vector>

#include "kestrel/mapnav.hpp"

using namespace kestrel;

TEST(MapNav, FindsTheTruePositionFromAWrongPriorWithHonestUncertainty) {
  const GroundTexture ground(11);
  const MapCameraSpec cam;
  Rng rng(5);
  int accepted = 0;
  double nees = 0.0, worst = 0.0;
  constexpr int kTrials = 200;
  for (int i = 0; i < kTrials; ++i) {
    const Vec2 truth(rng.uniform() * 1000.0 - 500.0, rng.uniform() * 1000.0 - 500.0);
    const double sigma = 5.0 + 30.0 * rng.uniform();
    const Vec2 prior = truth + Vec2(rng.normal(sigma), rng.normal(sigma));
    const MapImage img = renderMapImage(ground, cam, truth, 40.0 + rng.normal(0.3), rng.normal(0.02), rng);
    const MapFix fix = matchMap(ground, img, prior, Mat2::Identity() * sq(sigma));
    if (!fix.ok) continue;
    ++accepted;
    const Vec2 e = fix.position - truth;
    nees += e.dot(fix.cov.inverse() * e);
    worst = std::max(worst, e.norm());
  }
  std::printf("map matches accepted %d/%d, mean NEES %.2f (2 is ideal), worst %.2f m\n", accepted, kTrials,
              nees / std::max(accepted, 1), worst);
  EXPECT_GE(accepted, kTrials * 9 / 10);
  EXPECT_LT(worst, 5.0);  // no false match: every accepted fix is near the truth
  EXPECT_GT(nees / accepted, 1.0);
  EXPECT_LT(nees / accepted, 3.0);
}

TEST(MapNav, RefusesFeaturelessGround) {
  Zone lake;
  lake.center = Vec2(0.0, 0.0);
  lake.radius = 250.0;
  const GroundTexture ground(11, {lake});
  const MapCameraSpec cam;
  Rng rng(6);
  for (int i = 0; i < 20; ++i) {
    const Vec2 truth(rng.uniform() * 200.0 - 100.0, rng.uniform() * 200.0 - 100.0);
    const MapImage img = renderMapImage(ground, cam, truth, 40.0, 0.0, rng);
    const MapFix fix = matchMap(ground, img, truth, Mat2::Identity() * 100.0);
    EXPECT_FALSE(fix.ok) << "accepted a fix over water at " << truth.transpose();
  }
}

TEST(MapNav, RefusesAnImageTurnedByALargeHeadingError) {
  const GroundTexture ground(11);
  const MapCameraSpec cam;
  Rng rng(7);
  int accepted_bad = 0;
  for (int i = 0; i < 20; ++i) {
    const Vec2 truth(rng.uniform() * 600.0, rng.uniform() * 600.0);
    const MapImage img = renderMapImage(ground, cam, truth, 40.0, 0.6, rng);  // 34 degrees off
    const MapFix fix = matchMap(ground, img, truth, Mat2::Identity() * 400.0);
    if (fix.ok && (fix.position - truth).norm() > 5.0) ++accepted_bad;
  }
  EXPECT_EQ(accepted_bad, 0);
}

namespace {

// A 2 km synthetic atlas site at Mission Bay's latitude: the photo's grey level is its column,
// the water mask its row, and the ground rises 10 m per height sample eastward.
std::string writeSyntheticSite() {
  const auto folder = std::filesystem::temp_directory_path() / "kestrel_synthetic_site";
  std::filesystem::create_directories(folder);
  const double lat = 32.77, lon = -117.22, r = 6378137.0, deg = kPi / 180.0;
  const double x = r * lon * deg, y = r * std::asinh(std::tan(lat * deg)), half = 1000.0 / std::cos(lat * deg);
  std::ofstream(folder / "site.json") << "{\n  \"base\": [" << lat << ", " << lon << "],\n  \"bounds3857\": [" << std::setprecision(17)
                                      << x - half << ", " << y - half << ", " << x + half << ", " << y + half
                                      << "],\n  \"samples\": 5,\n  \"minM\": 0,\n  \"maxM\": 40\n}\n";
  std::string grey, water, heights;
  for (int row = 0; row < 256; ++row) {
    for (int col = 0; col < 256; ++col) {
      grey.push_back(static_cast<char>(col));
      water.push_back(static_cast<char>(row));
    }
  }
  for (int row = 0; row < 5; ++row) {
    for (int col = 0; col < 5; ++col) heights += std::string{static_cast<char>(col * 100 % 256), static_cast<char>(col * 100 / 256)};  // col * 10 m, little-endian
  }
  std::ofstream(folder / "aerial.gray", std::ios::binary) << grey;
  std::ofstream(folder / "water.gray", std::ios::binary) << water;
  std::ofstream(folder / "height.i16", std::ios::binary) << heights;
  return folder.string();
}

}  // namespace

TEST(MapNav, AtlasSiteSamplesThePhotoWhereTheGroundStationDrawsIt) {
  const auto folder = writeSyntheticSite();
  const AtlasSite site = loadAtlasSite(folder);
  ASSERT_EQ(site.size, 256);
  // Pixel centres: column = u * 256 - 0.5, u = 0.5 + east / 2000 m (to within the ellipsoid's 0.5 %).
  for (const double e : {-800.0, 0.0, 800.0}) {
    EXPECT_NEAR(255.0 * site.greyAt(300.0, e), (0.5 + e / 2000.0) * 256.0 - 0.5, 0.5) << "east " << e;
  }
  for (const double n : {-800.0, 0.0, 800.0}) {  // row 0 is the north edge
    EXPECT_NEAR(255.0 * site.wetAt(n, -300.0), (0.5 - n / 2000.0) * 256.0 - 0.5, 1.0) << "north " << n;
  }
  EXPECT_TRUE(std::isnan(site.greyAt(0.0, 1100.0)));  // beyond the photo
  EXPECT_NEAR(site.heightAt(0.0, 0.0), 20.0, 0.1);   // samples at pixel centres: column 2 of 5
  const std::vector<double> grid = site.elevationGrid(10.0);
  ASSERT_EQ(grid.size(), 65u * 65u);
  EXPECT_EQ(grid[32 * 65 + 32], 0.0);                 // relative to the launch point
  EXPECT_NEAR(grid[32 * 65 + 33], 0.25, 0.05);         // 10 m east: 10 m per 400 m sample
  EXPECT_NEAR(grid[33 * 65 + 32], 0.0, 0.05);          // the next row is 10 m north, as high

  // The camera sees the photo on land; on water it sees a surface the photo does not show.
  const GroundTexture ground(11, {}, 0, std::make_shared<const AtlasSite>(site));
  EXPECT_NEAR(ground.seen(900.0, 500.0, 0.0) - ground.seen(900.0, -500.0, 0.0), 0.5, 0.05);   // dry north
  EXPECT_LT(std::abs(ground.seen(-990.0, 500.0, 0.0) - ground.seen(-990.0, -500.0, 0.0)), 0.05);  // wet south
  EXPECT_NEAR(site.water_grey, 0.5, 0.01);

  const auto alternate = folder + "/observation.gray";
  std::ofstream(alternate, std::ios::binary) << "small";
  EXPECT_THROW(loadAtlasSite(folder, true), std::runtime_error);
  std::ofstream(alternate, std::ios::binary) << std::string(site.grey.size(), ' ');
  const GroundTexture winter(11, {}, 0, std::make_shared<const AtlasSite>(loadAtlasSite(folder, true)));
  EXPECT_DOUBLE_EQ(winter.map(900, 500), ground.map(900, 500));
  EXPECT_LT(winter.seen(900, 500, 0), ground.seen(900, 500, 0) - .4);
  std::filesystem::remove(alternate);
}

// Needs the decoded photo (python -m kestrel_tools.atlas mission-bay, run from tools/).
TEST(MapNav, MatchesMissionBayPhotoAndRefusesWaterAndUniformGround) {
  const std::string folder = atlasFolder("mission-bay");
  if (!std::filesystem::exists(folder + "/aerial.gray")) GTEST_SKIP() << "Mission Bay photo not decoded";
  const auto site = std::make_shared<const AtlasSite>(loadAtlasSite(folder));
  // The ground station's FieldSite.ground() at the same points (dashboard/live/geography.mjs).
  EXPECT_NEAR(site->heightAt(0.0, 0.0), 6.550, 0.002);
  EXPECT_NEAR(site->heightAt(500.0, -300.0), 4.865, 0.002);
  EXPECT_NEAR(site->heightAt(-1200.0, 900.0), 6.358, 0.002);
  EXPECT_NEAR(site->heightAt(2500.0, 2500.0), 93.970, 0.002);

  const GroundTexture real(11, {}, 3, site), procedural(11, {}, 3);
  const MapCameraSpec cam;
  const double height = 120.0, gsd = 2.0 * height * std::tan(0.5 * cam.fov_deg * kPi / 180.0) / cam.pixels;
  Rng rng(5);
  int textured = 0, textured_ok = 0, water = 0, water_ok = 0, uniform = 0, uniform_ok = 0, ok = 0, ok_procedural = 0, false_fixes = 0;
  double nees = 0.0, nees_procedural = 0.0;
  constexpr int kTrials = 400;
  for (int i = 0; i < kTrials; ++i) {
    const double reach = i % 2 == 0 ? 1500.0 : 400.0;  // half on Fiesta Island, with its bare fields
    const Vec2 truth(reach * (2.0 * rng.uniform() - 1.0), reach * (2.0 * rng.uniform() - 1.0));
    double driest = 1.0, wettest = 0.0, sum = 0.0, sum2 = 0.0;  // over the camera's footprint
    for (int r = 0; r < cam.pixels; ++r) {
      for (int k = 0; k < cam.pixels; ++k) {
        const Vec2 p = truth + gsd * Vec2(r - 0.5 * (cam.pixels - 1), k - 0.5 * (cam.pixels - 1));
        const double wet = site->wetAt(p.x(), p.y()), grey = site->greyAt(p.x(), p.y());
        driest = std::min(driest, wet);
        wettest = std::max(wettest, wet);
        sum += grey;
        sum2 += grey * grey;
      }
    }
    const double count = sq(cam.pixels), contrast = std::sqrt(std::max(0.0, sum2 / count - sq(sum / count)));
    const Vec2 prior = truth + Vec2(rng.normal(10.0), rng.normal(10.0));
    const double heading_error = rng.normal(0.02);
    const MapFix fix = matchMap(real, renderMapImage(real, cam, truth, height, heading_error, rng), prior, Mat2::Identity() * 100.0);
    const MapFix other = matchMap(procedural, renderMapImage(procedural, cam, truth, height, heading_error, rng), prior, Mat2::Identity() * 100.0);
    if (driest > 0.5) {
      ++water;
      water_ok += fix.ok;
    } else if (wettest < 0.5 && contrast < 0.02) {  // flatter than the camera's own noise
      ++uniform;
      uniform_ok += fix.ok;
    } else if (wettest < 0.5 && contrast > 0.04) {
      ++textured;
      textured_ok += fix.ok;
    }
    for (const auto& [f, sum_nees, count_ok] : {std::tie(fix, nees, ok), std::tie(other, nees_procedural, ok_procedural)}) {
      if (!f.ok) continue;
      ++count_ok;
      const Vec2 e = f.position - truth;
      sum_nees += e.dot(f.cov.inverse() * e);
      false_fixes += e.norm() > 15.0;
    }
  }
  std::printf("at %.0f m over Mission Bay: textured land %d/%d accepted, water %d/%d, uniform ground %d/%d; all %d/%d, "
              "NEES per axis %.2f; procedural texture %d/%d, NEES per axis %.2f; false fixes %d\n",
              height, textured_ok, textured, water_ok, water, uniform_ok, uniform, ok, kTrials, nees / 2.0 / std::max(ok, 1),
              ok_procedural, kTrials, nees_procedural / 2.0 / std::max(ok_procedural, 1), false_fixes);
  EXPECT_GE(water, 50);
  EXPECT_EQ(water_ok, 0);
  EXPECT_GE(uniform, 3);
  EXPECT_EQ(uniform_ok, 0);
  EXPECT_GE(textured_ok, textured * 6 / 10);
  EXPECT_GE(ok_procedural, kTrials * 95 / 100);
  EXPECT_EQ(false_fixes, 0);
  EXPECT_GT(nees / 2.0 / ok, 0.5);
  EXPECT_LT(nees / 2.0 / ok, 1.5);
}
