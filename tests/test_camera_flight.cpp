#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>

#include "kestrel/camera_flight.hpp"

using namespace kestrel;

namespace {

// Smooth blobs, moved by (dx, dy) pixels.
GreyImage blobs(double dx, double dy) {
  const GroundTexture texture(3);
  GreyImage image{320, 240, {}};
  for (int r = 0; r < image.height; ++r) {
    for (int c = 0; c < image.width; ++c) image.pixels.push_back(static_cast<std::uint8_t>(std::clamp(255.0 * texture.map(r - dy, c - dx), 0.0, 255.0)));
  }
  return image;
}

}  // namespace

TEST(VisualOdometry, TheLensGoesBothWays) {
  const Lens lens = FrameSpec{}.lens;
  for (const Vec2& pixel : {Vec2(0, 0), Vec2(319, 239), Vec2(160, 20), Vec2(75.3, 201.7)}) {
    const Vec2 d = lens.direction(pixel);
    EXPECT_LT((lens.project(Vec3(3 * d.x(), 3 * d.y(), 3)) - pixel).norm(), 1e-3);
  }
}

TEST(VisualOdometry, FollowsCornersBetweenPixelsAndFindsNoneOnFlatGround) {
  const Pyramid a(blobs(0, 0)), b(blobs(3.3, -2.6));
  const auto corners = findCorners(a);
  ASSERT_GT(corners.size(), 60U);
  int found = 0;
  double worst = 0.0;
  const auto tracks = trackPoints(a, b, corners, corners);
  for (std::size_t i = 0; i < tracks.size(); ++i) {
    if (!tracks[i].ok) continue;
    ++found;
    worst = std::max(worst, (tracks[i].to - corners[i] - Vec2(3.3, -2.6)).norm());
  }
  EXPECT_GT(found, static_cast<int>(corners.size()) * 8 / 10);
  EXPECT_LT(worst, 0.35);
  EXPECT_TRUE(findCorners(Pyramid(GreyImage{320, 240, std::vector<std::uint8_t>(320 * 240, 120)})).empty());
}

TEST(VisualOdometry, SolvesTheVelocityThroughWrongTracksWithHonestNoise) {
  Rng rng(4);
  const Mat3 turn = expRot(Vec3(0.02, -0.03, 0.05));
  double nees = 0.0;
  constexpr int kTrials = 60;
  for (int trial = 0; trial < kTrials; ++trial) {
    const Vec3 v = rng.normal3(5.0);
    std::vector<Sighting> sightings;
    for (int i = 0; i < 120; ++i) {
      const Vec3 point(80 * (rng.uniform() - 0.5), 60 * (rng.uniform() - 0.5), 40 + 10 * rng.uniform());
      const Vec3 then = turn.transpose() * (point - v * 0.1);
      Vec2 seen = then.head<2>() / then.z() + Vec2(rng.normal(0.1), rng.normal(0.1)) / 160.0;
      if (i % 3 == 0) seen += Vec2(0.1 * rng.uniform() + 0.05, 0.05);  // a wrong track, or something that moves
      sightings.push_back({point, seen, 0.1, turn});
    }
    const VisualVelocity out = solveVelocity(sightings, 1e-5, 160.0);
    ASSERT_TRUE(out.ok) << out.reason;
    EXPECT_NEAR(out.inliers, 80, 6);
    EXPECT_LT((out.v - v).norm(), 0.6);
    nees += (out.v - v).dot(out.cov.ldlt().solve(out.v - v)) / kTrials;
  }
  EXPECT_LT(nees, 3.0);  // on the safe side: real tracks err together
  EXPECT_GT(nees, 0.1);
  EXPECT_FALSE(solveVelocity(std::vector<Sighting>(10, {Vec3(0, 0, 10), Vec2(0, 0), 0.1, Mat3::Identity()}), 1e-5, 160.0).ok);
}

// These need the decoded photos (python -m kestrel_tools.atlas mission-bay, run from tools/).
class CameraFlight : public ::testing::Test {
 protected:
  void SetUp() override {
    const std::string folder = atlasFolder("mission-bay");
    if (!std::filesystem::exists(folder + "/camera.gray") || !std::filesystem::exists(folder + "/aerial.gray"))
      GTEST_SKIP() << "Mission Bay photos not decoded";
    site = std::make_shared<const AtlasSite>(loadAtlasSite(folder));
    photo = std::make_shared<const PhotoGround>(loadPhotoGround(folder));
    terrain = Terrain(0.0, 1, site->elevationGrid(60.0), 60.0);
  }
  TruthState over(double north, double east, double height) const {
    TruthState x;
    x.p = Vec3(north, east, -terrain.height(north, east) - height);
    return x;
  }
  std::shared_ptr<const AtlasSite> site;
  std::shared_ptr<const PhotoGround> photo;
  Terrain terrain;
};

TEST_F(CameraFlight, MeasuresItsVelocityOverLandWhileTurningAndNoneOverOpenWater) {
  const auto fly = [&](double north, double east, const Vec3& v, const Vec3& rate) {
    PhotoCamera camera(FrameSpec{}, photo, site, 1.0, 8);
    CameraNav nav(FrameSpec{}, site, 0.002);
    TruthState x = over(north, east, 120.0);
    x.v = v;
    x.wind = Vec3(0, 6, 0);
    std::vector<Vec3> errors;
    for (int n = 0; n <= 200; ++n) {
      if (n % 20 == 0) {
        NavState estimate;
        estimate.p = x.p + Vec3(2, -1, 0.5);
        estimate.q = x.q;
        estimate.v = x.v;
        const auto& seen = nav.look(n * 0.005, camera.shoot(n * 0.005, x, rate, terrain), estimate, 3.0, terrain);
        const Mat3 half = (x.q * expQuat(-0.05 * rate)).toRotationMatrix();
        if (seen) errors.push_back(seen->v - half.transpose() * v);
      }
      nav.turn(rate, 0.005);
      x.p += v * 0.005;
      x.q = x.q * expQuat(rate * 0.005);
    }
    return errors;
  };
  const auto land = fly(-150, 150, Vec3(8, 5, 1), Vec3(0.05, -0.1, 0.3));
  ASSERT_EQ(land.size(), 10U);  // every frame after the first
  for (const Vec3& e : land) EXPECT_LT(e.norm(), 0.8);
  // Waves run downwind over the middle of the bay. The map says it is water, so nothing is made of them.
  double wet = 1.0;
  for (int i = 0; i < 81; ++i) wet = std::min(wet, site->wetAt(500 + 30.0 * (i / 9 - 4), -1000 + 40.0 * (i % 9 - 4)));
  ASSERT_GT(wet, 0.9);
  EXPECT_TRUE(fly(500, -1000, Vec3(8, 0, 0), Vec3::Zero()).empty());
}

TEST_F(CameraFlight, FindsItsFramesOnAMapFromAnotherCapture) {
  const GroundTexture ground(11, {}, 3, site);
  Rng rng(5);
  int right = 0, wrong = 0;
  double squares = 0.0;
  constexpr int kTrials = 120;
  for (int i = 0; i < kTrials; ++i) {
    PhotoCamera camera(FrameSpec{}, photo, site, 1.0, 100 + static_cast<std::uint64_t>(i));
    TruthState x = over(1600 * (2 * rng.uniform() - 1), 1600 * (2 * rng.uniform() - 1), 120.0);
    x.q = expQuat(Vec3(0, 0, 2 * kPi * rng.uniform())) * expQuat(Vec3(rng.normal(0.1), rng.normal(0.1), 0));
    NavState estimate;
    estimate.p = x.p + Vec3(rng.normal(10), rng.normal(10), rng.normal(1));
    estimate.q = x.q * expQuat(rng.normal3(0.007));
    CameraNav nav(FrameSpec{}, site, 0.002);
    nav.look(0.0, camera.shoot(0.0, x, Vec3::Zero(), terrain), estimate, 10.0, terrain);
    const MapFix fix = matchMap(ground, nav.overhead(estimate, terrain, 4.0), estimate.p.head<2>(), Mat2::Identity() * 100.0, {0.6, 0.1, 15.0, 3.0});
    if (!fix.ok) continue;
    const double off = (fix.position - x.p.head<2>()).norm();
    (off < 15.0 ? right : wrong) += 1;
    if (off < 15.0) squares += sq(off);
  }
  std::printf("frames found on the other photo: %d of %d, %.1f m per axis; wrong places %d\n", right, kTrials, std::sqrt(squares / 2 / std::max(right, 1)), wrong);
  EXPECT_GE(right, kTrials / 3);  // the rest is water, uniform ground, or ground that has changed
  EXPECT_LE(wrong, 1);
  EXPECT_LT(std::sqrt(squares / 2 / right), 3.6);  // 3 m is stated
}
