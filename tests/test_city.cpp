#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <string>

#include "kestrel/city.hpp"

using namespace kestrel;

namespace {

constexpr double kPi = 3.14159265358979323846;

template <class T>
void put(std::string& file, std::initializer_list<int> values) {
  for (const int v : values) {
    const T word = static_cast<T>(v);
    file.append(reinterpret_cast<const char*>(&word), sizeof(T));
  }
}

// A position in a part that spreads over 2 km, as a word: metres east or south of its middle.
int spot(double m) { return static_cast<int>(std::lround((m / 2000.0 + 0.5) * 65535)); }

// An area of 10 x 9 km, level at 12 m, whose square starts one tile in from the west.
CityMap plain() {
  std::string coarse;
  for (int i = 0; i < 201 * 181; ++i) put<std::int16_t>(coarse, {120});
  return {{10000, 9000}, 1, 0, coarse};
}

// A tile with a house of 16 x 10 m under a hipped roof, a tower of 40 m with a courtyard, a plain block that
// stands in for a landmark, a boat, a palm, a car, a bridge of three points, and a street of 100 x 100 m.
std::string tile() {
  std::string f;
  put<std::uint32_t>(f, {4, 5, 20, 3, 1, 0, 1, 1, 3, 1 + 8 + 32, 103, 400});
  put<std::uint16_t>(f, {1 | 20 << 8, 0, 120, 150, 2, 2, 120, 520, 1 | 1 << 7 | 1 << 15, 0, 120, 220, 1 | 1 << 15, 1, 0, 20});
  put<std::uint16_t>(f, {4, 4, 4, 4, 4});
  const auto box = [&f](double x, double y, double w, double d) {
    for (const auto& [px, py] : {std::pair{x, y}, {x + w, y}, {x + w, y + d}, {x, y + d}}) put<std::uint16_t>(f, {spot(px), spot(py)});
  };
  box(0, 0, 16, 10);
  box(100, 0, 30, 30);
  box(110, 10, 10, 10);
  box(200, 0, 20, 20);
  box(-420, 0, 12, 4);
  put<std::uint16_t>(f, {0, 1, 4, 0, 4, 5, 0, 1, 2});
  put<std::uint16_t>(f, {spot(50), spot(50), 120, 20});
  put<std::uint16_t>(f, {spot(60), spot(50), 120, 0});
  put<std::uint16_t>(f, {3, 12});
  put<std::uint16_t>(f, {spot(-300), spot(100), 200, spot(-292), spot(100), 210, spot(-284), spot(100), 220});
  // Two loops round the same square, in quarters of a metre: two cars at 10 m/s, and one person at 1 m/s from halfway round.
  put<std::uint16_t>(f, {2, 0, 4, 2, 0, 1, 4, 1, 32768});
  for (const int speed : {100, 10}) put<std::uint16_t>(f, {0, 0, 120, speed, 400, 0, 120, speed, 400, 400, 120, speed, 0, 400, 120, speed});
  for (int r = 0; r < 103; ++r)  // level at 13 m, rising 1 m at each of the last two columns
    for (int c = 0; c < 103; ++c) put<std::int16_t>(f, {r == 0 && c == 0 ? 130 : c > 100 ? 10 : 0});
  for (int r = 0; r < 400; ++r)
    for (int c = 0; c < 400; ++c) f.push_back(static_cast<char>(c < 40 ? 255 : 0));  // its western 100 m are water
  return f;
}

CityMap town() {
  CityMap city = plain();
  city.readTile(4, 4, tile());  // its middle lies 500 m east and 500 m south of the origin
  return city;
}

RenderMesh drawn(const CityMap& city) {
  return city.mesh(std::vector<std::uint8_t>(3 * city.buildings(), 100), std::vector<double>(7 * city.trees(), 0.5), std::vector<std::uint8_t>(3 * city.cars(), 200));
}

std::ptrdiff_t triangles(const RenderMesh& m, std::int32_t object, Surface surface) {
  std::ptrdiff_t n = 0;
  for (std::size_t i = 0; i < m.size(); ++i) n += m.object[i] == object && m.surface[i] == static_cast<std::uint8_t>(surface);
  return n;
}

}  // namespace

TEST(City, ATilesOwnGroundAndShoreReplaceTheCoarseOnes) {
  const CityMap city = town();
  EXPECT_NEAR(city.ground(-500, -500), 12.0, 1e-5);
  EXPECT_NEAR(city.ground(500, -500), 13.0, 1e-5);
  EXPECT_NEAR(city.ground(1000, -500), 14.0, 1e-5);  // the step in the last column of the square
  EXPECT_NEAR(city.ground(995, -500), 13.5, 1e-5);
  EXPECT_TRUE(city.isWater(-500, -500));  // open sea until a tile says otherwise
  EXPECT_TRUE(city.isWater(99, -500));
  EXPECT_FALSE(city.isWater(101, -500));
  // Beyond the square its edge goes on, and no place at all is no crash.
  EXPECT_NEAR(city.ground(1e9, -1e9), 12.0, 1e-5);
  EXPECT_NEAR(city.ground(NAN, NAN), 12.0, 1e-5);
  EXPECT_TRUE(city.isWater(NAN, INFINITY));
}

TEST(City, TheCameraDrawsEveryKindOfThingAsItsOwnObject) {
  const CityMap city = town();
  const RenderMesh m = drawn(city);
  // Prisms are 1 to 4, then the tree and the car.
  EXPECT_EQ(city.objects(), 7);
  EXPECT_EQ(triangles(m, 1, Surface::Facade), 8);
  EXPECT_EQ(triangles(m, 1, Surface::Photo), 6);  // the hipped roof
  EXPECT_EQ(triangles(m, 2, Surface::Facade), 16);  // the tower's walls and its courtyard's
  EXPECT_EQ(triangles(m, 2, Surface::Plain), 2);    // over 25 m tall, so its roof is plain
  EXPECT_EQ(std::count(m.object.begin(), m.object.end(), 3), 0);  // a landmark has a model of its own
  EXPECT_EQ(triangles(m, 4, Surface::Plain), 8);
  EXPECT_EQ(triangles(m, 5, Surface::Leaves), 12);
  EXPECT_EQ(triangles(m, 5, Surface::Plain), 10);
  EXPECT_EQ(triangles(m, 6, Surface::Plain), 20);
  EXPECT_EQ(std::count(m.label.begin(), m.label.end(), static_cast<std::uint8_t>(Label::Bridge)), 4 * 2 * 2);
  float house = 0, tower = 0;
  for (std::size_t i = 0; i < m.size(); ++i) {
    if (m.object[i] == 4) EXPECT_EQ(m.label[i], static_cast<std::uint8_t>(Label::Boat));  // a plain part over water
    for (std::size_t k = 2; k < 9; k += 3) {
      if (m.object[i] == 1) house = std::max(house, m.corners[9 * i + k]);
      if (m.object[i] == 2) tower = std::max(tower, m.corners[9 * i + k]);
    }
  }
  EXPECT_FLOAT_EQ(house, 17.0f);   // walls to 15 m and a ridge 2 m above them
  EXPECT_FLOAT_EQ(tower, 52.9f);   // and a parapet
  EXPECT_THROW(city.mesh({}, {}, {}), std::invalid_argument);
}

TEST(City, TheSimulatorsMeetEverythingSolid) {
  const std::vector<Footprint> solid = town().footprints();
  ASSERT_EQ(solid.size(), 5u);
  EXPECT_NEAR(solid[0].ring[0].x(), 500, 0.02);
  EXPECT_NEAR(solid[0].ring[2].y(), -510, 0.02);
  EXPECT_DOUBLE_EQ(solid[0].top, 17.0);
  EXPECT_DOUBLE_EQ(solid[0].rise, 2.0);
  ASSERT_EQ(solid[1].holes.size(), 1u);
  EXPECT_NEAR(solid[1].holes[0][0].x(), 610, 0.02);
  EXPECT_DOUBLE_EQ(solid[2].top, 22.0);  // the stand-in for a landmark
  // The deck, 12 m wide from north to south, 1.6 m thick with parapets of 0.9 m.
  EXPECT_NEAR(solid[4].ring[0].y() - solid[4].ring[3].y(), 12.0, 0.02);
  EXPECT_DOUBLE_EQ(solid[4].base, 18.4);
  EXPECT_DOUBLE_EQ(solid[4].top, 22.9);
}

TEST(City, TrafficFollowsItsStreetsAndKeepsItsOrder) {
  const CityMap city = town();
  // The cars start opposite each other. After 5 s the first is 50 m along the north side, bound east.
  auto cars = city.movers(5.0, false);
  ASSERT_EQ(cars.size(), 2u);
  EXPECT_NEAR(cars[0].at.x(), 550, 1e-9);
  EXPECT_NEAR(cars[0].at.y(), -500, 1e-9);
  EXPECT_NEAR(cars[0].at.z(), 12, 1e-9);
  EXPECT_NEAR(cars[0].heading, kPi / 2, 1e-9);
  EXPECT_NEAR(cars[1].at.x(), 550, 1e-9);
  EXPECT_NEAR(cars[1].at.y(), -600, 1e-9);
  // Time may run backwards, and comes round again.
  cars = city.movers(-5.0, false);
  EXPECT_NEAR(cars[0].at.x(), 500, 1e-9);
  EXPECT_NEAR(cars[0].at.y(), -550, 1e-9);
  EXPECT_NEAR(city.movers(5.0 + 40 * 7, false)[0].at.x(), 550, 1e-6);
  const auto people = city.movers(0.0, true);
  ASSERT_EQ(people.size(), 1u);
  EXPECT_NEAR(people[0].at.x(), 600, 1e-9);  // halfway round
  RenderMesh street;
  city.addStreet(street, 5.0, std::vector<std::uint8_t>(6, 100), std::vector<std::uint8_t>(3, 50));
  EXPECT_NO_THROW(street.check());
  EXPECT_EQ(street.size(), 2u * 20 + 30);
  EXPECT_EQ(street.object[10], 1'000'001);
  EXPECT_EQ(street.object.back(), 2'000'000);
  EXPECT_THROW(city.addStreet(street, 5.0, {}, {}), std::invalid_argument);
  EXPECT_THROW(city.movers(NAN, false), std::invalid_argument);
}

TEST(City, ALandmarksPartsAreTurnedScaledAndPlaced) {
  // One quad of 2 x 1 m in steps of 1/10 m, standing at the model's middle and again turned by 90 degrees at twice the size.
  std::string words;
  for (int copy = 0; copy < 2; ++copy) put<std::int16_t>(words, {10, 0, 0, 20, 0, 0, 20, 0, 10, 0, 0, 10, 0});
  LandmarkModel model;
  model.label = Label::Bridge;
  model.middle = {1100, 520, 5};  // of the area, whose middle is 0 m east and 500 m north of the square's
  model.runs = {{1, 0, 0, 0.5, 0}};
  model.parts = {{{1, 1, 0, 0.5, 0}}};
  model.placed = {{0, 10, 0, 3, 90, 2}};
  const std::vector<std::vector<double>> materials = {{10, 20, 30, 0}, {40, 50, 60, 3, 4, 3, 0.5, 0.6}};
  CityMap city = plain();
  city.readLandmarks(words, 10, materials, {model});
  EXPECT_EQ(city.objects(), 2);
  const RenderMesh m = drawn(city);
  EXPECT_NO_THROW(m.check());
  ASSERT_EQ(m.size(), 4u);
  const double x = 1100, y = 520 - 500;
  EXPECT_NEAR(m.corners[0], x + 1, 1e-3);
  EXPECT_NEAR(m.corners[3], x + 3, 1e-3);
  EXPECT_NEAR(m.corners[8], 5 + 1, 1e-3);
  // The first halves of all quads come before the second ones.
  EXPECT_NEAR(m.corners[9], x + 10, 1e-3);
  EXPECT_NEAR(m.corners[10], y + 2, 1e-3);
  EXPECT_NEAR(m.corners[13], y + 6, 1e-3);
  EXPECT_NEAR(m.corners[17], 5 + 3 + 2, 1e-3);
  EXPECT_EQ(m.surface[0], static_cast<std::uint8_t>(Surface::Plain));
  EXPECT_EQ(m.surface[1], static_cast<std::uint8_t>(Surface::Facade));
  EXPECT_FLOAT_EQ(m.base[1], 5 + 3 + 1);
  EXPECT_FLOAT_EQ(m.bays[4], 4.0f);
  // What lies outside the square is left out, but still read.
  LandmarkModel far = model;
  far.middle.x() = -4600;
  city.readLandmarks(words, 10, materials, {far});
  EXPECT_EQ(city.objects(), 1);
  // An index that does not match its words.
  const auto refused = [&](const std::string& data, double step, LandmarkModel wrong) { EXPECT_THROW(plain().readLandmarks(data, step, materials, {std::move(wrong)}), std::invalid_argument); };
  refused(words.substr(0, words.size() - 2), 10, model);
  refused(words + "ab", 10, model);
  refused(words, 0, model);
  LandmarkModel wrong = model;
  wrong.runs[0][1] = 2;
  refused(words, 10, wrong);
  wrong = model;
  wrong.runs[0][0] = -1;
  refused(words, 10, wrong);
  wrong = model;
  wrong.placed[0][0] = 1;
  refused(words, 10, wrong);
}

TEST(City, CutAndDamagedFilesAreRefused) {
  const std::string whole = tile();
  const std::size_t ground = whole.size() - 2 * 103 * 103 - 400 * 400;
  CityMap empty = plain();
  for (std::size_t n = 0; n < whole.size(); n += n < ground ? 1 : 9973)
    EXPECT_THROW(empty.readTile(4, 4, std::string_view(whole).substr(0, n)), std::invalid_argument) << n << " bytes";
  EXPECT_THROW(empty.readTile(4, 4, whole + "x"), std::invalid_argument);
  EXPECT_THROW(empty.readTile(8, 0, whole), std::invalid_argument);
  EXPECT_TRUE(empty.loops().empty() && empty.buildings() == 0);
  // Any one word wrong: refused, or still a city that can be drawn. The sanitizer job watches the bounds.
  int refused = 0;
  for (std::size_t n = 0; n + 1 < ground; n += 2) {
    std::string bad = whole;
    bad[n] = '\xff';
    bad[n + 1] = '\x7f';
    try {
      CityMap city = plain();
      city.readTile(4, 4, bad);
      drawn(city).check();
      city.footprints();
      city.movers(1.0, false);
    } catch (const std::invalid_argument&) {
      ++refused;
    }
  }
  EXPECT_GT(refused, 40);
  EXPECT_THROW(CityMap({10000, 9000}, 1, 0, "short"), std::invalid_argument);
  EXPECT_THROW(CityMap({10000, 9000}, 3, 0, ""), std::invalid_argument);
}

TEST(City, TheSkylineComesFromTheDistrictsRoundTheSquare) {
  // Two districts of 2 km: one under the square, and one with the same block 6 km from its middle.
  std::string file;
  put<std::uint32_t>(file, {2, 2, 2, 1, 1, 3, 1, 0, 0, 0, 0, 0, 3 + 3, 2, 1, 1, 3, 1, 0, 0, 0, 0, 0});
  for (int k = 0; k < 2; ++k) put<std::uint16_t>(file, {1, 1, 0, 300, 3, 32768, 32768, 33000, 32768, 33000, 33000, 0, 1, 2});
  CityMap city({20000, 9000}, 0, 0, [] {
    std::string coarse;
    for (int i = 0; i < 401 * 181; ++i) put<std::int16_t>(coarse, {0});
    return coarse;
  }());
  city.readDistricts(file);
  EXPECT_EQ(city.buildings(), 1u);
  ASSERT_EQ(city.footprints().size(), 1u);
  EXPECT_NEAR(city.footprints()[0].ring[0].x(), 1000, 0.1);
  for (std::size_t n = 0; n < file.size(); ++n) EXPECT_THROW(city.readDistricts(std::string_view(file).substr(0, n)), std::invalid_argument);
}
