#include <gtest/gtest.h>

#include <cmath>
#include <limits>

#include "kestrel/render.hpp"

using namespace kestrel;

namespace {

// A flat 400 m square with water over its eastern half.
RenderScene field() {
  std::vector<std::uint8_t> water(16 * 16, 0);
  for (std::size_t r = 0; r < 16; ++r)
    for (std::size_t c = 8; c < 16; ++c) water[r * 16 + c] = 255;
  return {400.0, std::vector<float>(21 * 21, 2.0f), 21, water, 16};
}

void quad(RenderMesh& m, const std::array<std::array<float, 3>, 4>& p, Label label, int object, Surface surface = Surface::Plain) {
  for (const std::size_t k : {0u, 1u, 2u, 0u, 2u, 3u}) m.corners.insert(m.corners.end(), p[k].begin(), p[k].end());
  for (int t = 0; t < 2; ++t) {
    m.color.insert(m.color.end(), {200, 120, 60});
    m.label.push_back(static_cast<std::uint8_t>(label));
    m.surface.push_back(static_cast<std::uint8_t>(surface));
    m.object.push_back(object);
    m.base.push_back(2.0f);
  }
}

// Looking north, level, 100 pixels wide with a 90 degree view.
PinholeCamera north(double x, double y, double z) {
  PinholeCamera c;
  c.eye = {x, y, z};
  c.axes << 1, 0, 0, 0, 0, -1, 0, 1, 0;
  c.fx = c.fy = 50.0;
  c.cx = 50.0, c.cy = 40.0;
  c.width = 100, c.height = 80;
  return c;
}

std::size_t pixel(int x, int y) { return static_cast<std::size_t>(y) * 100 + static_cast<std::size_t>(x); }

}  // namespace

TEST(Render, DepthLabelsAndObjectsFollowTheGeometry) {
  RenderScene s = field();
  RenderMesh wall;  // 20 m wide and 10 m tall, 50 m north of the camera
  quad(wall, {{{-110, 50, 2}, {-90, 50, 2}, {-90, 50, 12}, {-110, 50, 12}}}, Label::Building, 7, Surface::Facade);
  s.add(wall);
  RenderMesh person;  // in front of it
  quad(person, {{{-100.5f, 20, 2}, {-99.5f, 20, 2}, {-99.5f, 20, 4}, {-100.5f, 20, 4}}}, Label::Person, 9);
  const Picture p = s.render(north(-100, 0, 3), {}, person);
  // 0.1 radians either side of centre is the wall; the person is 2.5 pixels wide.
  EXPECT_EQ(p.label[pixel(45, 38)], static_cast<std::uint8_t>(Label::Building));
  EXPECT_EQ(p.object[pixel(45, 38)], 7);
  EXPECT_NEAR(p.depth[pixel(45, 38)], 50.0f, 1e-3f);
  EXPECT_EQ(p.label[pixel(50, 40)], static_cast<std::uint8_t>(Label::Person));
  EXPECT_NEAR(p.depth[pixel(50, 40)], 20.0f, 1e-3f);
  EXPECT_EQ(p.label[pixel(20, 10)], static_cast<std::uint8_t>(Label::Sky));
  EXPECT_TRUE(std::isinf(p.depth[pixel(20, 10)]));
  // Ground 1 m below: the ray 20 pixels down from the centre meets it at 1 / (20.5 / 50).
  EXPECT_EQ(p.label[pixel(20, 60)], static_cast<std::uint8_t>(Label::Ground));
  EXPECT_NEAR(p.depth[pixel(20, 60)], 50.0 / 20.5, 1e-3);
  EXPECT_EQ(s.render(north(100, 0, 3), {}).label[pixel(50, 60)], static_cast<std::uint8_t>(Label::Water));
  // Without the extra mesh, the wall behind the person is back.
  EXPECT_EQ(s.render(north(-100, 0, 3), {}).object[pixel(50, 40)], 7);
}

TEST(Render, ThePictureIsTheSameWhateverTheThreadsAndShadowsFallAwayFromTheSun) {
  RenderScene s = field();
  RenderMesh tower;
  quad(tower, {{{-110, 0, 2}, {-90, 0, 2}, {-90, 0, 32}, {-110, 0, 32}}}, Label::Building, 1);
  s.add(tower);
  std::vector<std::uint8_t> grey(3 * 64 * 64, 128);
  s.setPhoto(1, 0, 0, 64, grey.data());
  PinholeCamera down;
  down.eye = {-100, 0, 150};
  down.axes << 1, 0, 0, 0, -1, 0, 0, 0, -1;
  down.fx = down.fy = 50.0, down.cx = 50.0, down.cy = 40.0, down.width = 100, down.height = 80;
  Daylight noon;
  noon.sun = Eigen::Vector3f(0.0f, -0.6f, 0.8f);  // from the south: shadows fall north
  const Picture one = s.render(down, noon, {}, 1), many = s.render(down, noon, {}, 8);
  EXPECT_EQ(one.rgb, many.rgb);
  EXPECT_EQ(one.object, many.object);
  const auto bright = [&](int x, int y) { return int(one.rgb[3 * pixel(x, y)]); };
  // 30 m tall and the sun 53 degrees up: about 22 m of shadow, 7 pixels, to the north (up).
  EXPECT_LT(bright(50, 36) + 15, bright(50, 46));
  EXPECT_NEAR(bright(50, 30), bright(50, 50), 12);
}

TEST(Render, CornersBehindTheCameraAreClippedAndBadInputIsRefused) {
  RenderScene s = field();
  RenderMesh floor;  // a slab from well behind the camera to well ahead of it
  quad(floor, {{{-120, -100, 2.5f}, {-80, -100, 2.5f}, {-80, 100, 2.5f}, {-120, 100, 2.5f}}}, Label::Bridge, 3);
  s.add(floor);
  const Picture p = s.render(north(-100, 0, 3.5), {});
  EXPECT_EQ(p.label[pixel(50, 70)], static_cast<std::uint8_t>(Label::Bridge));
  EXPECT_NEAR(p.depth[pixel(50, 70)], 50.0 / 30.5, 1e-3);

  RenderMesh bad = floor;
  bad.color.pop_back();
  EXPECT_THROW(s.add(bad), std::invalid_argument);
  bad = floor;
  bad.corners[4] = std::numeric_limits<float>::quiet_NaN();
  EXPECT_THROW(s.add(bad), std::invalid_argument);
  PinholeCamera c = north(0, 0, 10);
  c.axes(0, 0) = 2.0;
  EXPECT_THROW(s.render(c, {}), std::invalid_argument);
  c = north(0, 0, 10);
  c.width = 100000;
  EXPECT_THROW(s.render(c, {}), std::invalid_argument);
  EXPECT_THROW(RenderScene(400, std::vector<float>(10), 21, std::vector<std::uint8_t>(1), 1), std::invalid_argument);
}

TEST(Render, AWallWithItsOwnBaysHasItsWindowsThere) {
  RenderScene s = field();
  RenderMesh wall;  // 20 m wide, 50 m north: bays of 10 m, half of each window
  quad(wall, {{{-110, 50, 2}, {-90, 50, 2}, {-90, 50, 12}, {-110, 50, 12}}}, Label::Building, 7, Surface::Facade);
  wall.bays = {10, 10, 0.5f, 0.8f, 10, 10, 0.5f, 0.8f};
  RenderMesh plain;  // a mesh without the column may join one with it
  quad(plain, {{{-60, 50, 2}, {-50, 50, 2}, {-50, 50, 12}, {-60, 50, 12}}}, Label::Building, 8);
  s.add(plain);
  s.add(wall);
  const Picture p = s.render(north(-100, 0, 7), {});
  const auto red = [&](double east) { return static_cast<int>(p.rgb[3 * pixel(static_cast<int>(50 + east), 40)]); };
  // Windows sit from 2.5 to 7.5 m in each bay, and the wall between them.
  EXPECT_EQ(red(-5.5), red(4.5));
  EXPECT_EQ(red(-1.5), red(0.5));
  EXPECT_GT(red(0.5), red(4.5) + 30);
  wall.bays.pop_back();
  EXPECT_THROW(s.add(wall), std::invalid_argument);
  wall.bays = {10, 0, 0.5f, 0.8f, 10, 10, 0.5f, 0.8f};
  EXPECT_THROW(s.add(wall), std::invalid_argument);
}
