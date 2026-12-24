#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>
#include <vector>

#include <Eigen/Core>

#include "kestrel/render.hpp"

namespace kestrel {

// KestrelBeam's cities (dashboard/live/assets/beam/README.md): triangles for the software camera, solid
// parts for the simulators, and the traffic. Files come inflated. Coordinates are metres east, north and
// up. A file that is cut or does not match its index is refused with std::invalid_argument.

// Something solid between two heights. A hipped roof climbs `rise` metres to its ridge at `top`.
struct Footprint {
  std::vector<Eigen::Vector2d> ring;                // corners in order, not repeated
  std::vector<std::vector<Eigen::Vector2d>> holes;  // courtyards
  double base = 0.0, top = 0.0, rise = 0.0;
};

// The buildings on one square of a map, and what stands among them.
class CityPart {
 public:
  // The sections of a part in file order, and the 16-bit words a record of each takes.
  enum Section : std::size_t { Prisms, Rings, Points, Triangles, Trees, Lights, Cars, Decks, DeckPoints };
  static constexpr std::array<std::size_t, 9> kWords = {4, 1, 2, 3, 4, 3, 4, 2, 3};
  using Counts = std::array<std::uint32_t, kWords.size()>;

  // One building part or boat, and where its rings, points and triangles start.
  struct Prism {
    std::size_t loops, faces, ring, point, triangle;
    double base, top, rise;  // the walls end at top
    bool plain, stand_in;    // without windows; in place of a landmark, which has a model of its own
  };

  // Reads the part that starts at byte `at` of a file and moves `at` to its end. It spreads its positions
  // over `span` metres round its middle.
  CityPart(std::string_view file, std::size_t& at, const Counts& counts, const Eigen::Vector2d& middle, double span);

  const std::vector<Prism>& prisms() const { return prisms_; }
  std::size_t count(Section s) const { return words_[s].size() / kWords[s]; }
  std::uint16_t word(Section s, std::size_t record, std::size_t k) const { return words_[s][record * kWords[s] + k]; }
  double height(Section s, std::size_t record, std::size_t k) const { return static_cast<std::int16_t>(word(s, record, k)) / 10.0; }
  Eigen::Vector2d place(Section s, std::size_t record) const;
  // Adds everything solid over 0.2 m tall: the prisms, or the bridge decks in stretches of up to 24 m.
  void addPrisms(std::vector<Footprint>& out) const;
  void addDecks(std::vector<Footprint>& out) const;

 private:
  std::array<std::vector<std::uint16_t>, kWords.size()> words_;
  std::vector<Prism> prisms_;
  Eigen::Vector2d middle_;
  double span_;
};

// A landmark as the index of landmarks.bin lists it (tools/beam_landmarks/kit.py).
struct LandmarkModel {
  using Run = std::array<double, 5>;  // quads in a row: how many, material, level of detail, foot, smooth
  Label label = Label::Building;
  Eigen::Vector3d middle = Eigen::Vector3d::Zero();
  std::vector<Run> runs;
  std::vector<std::vector<Run>> parts;
  std::vector<std::array<double, 6>> placed;  // which part, where, turned by how many degrees and how large
};

// A closed loop along real streets that cars or people follow.
struct StreetLoop {
  bool walking = false;
  int movers = 0;
  double phase = 0.0;                   // 0 to 1: where the first mover starts
  std::vector<Eigen::Vector3d> points;
  std::vector<double> times;            // seconds to each point, and once round
};

struct Mover {
  Eigen::Vector3d at = Eigen::Vector3d::Zero();
  double heading = 0.0;  // radians clockwise from north
};

// A square of 8 x 8 tiles out of one of KestrelBeam's areas. Its middle is the origin.
class CityMap {
 public:
  static constexpr int kTiles = 8;
  static constexpr double kTile = 1000.0, kSide = kTiles * kTile;  // m

  // The square whose north-west tile is at this column and row of an area `size` metres east to west and
  // north to south. `coarse` is the area's height.i16.
  CityMap(const std::array<int, 2>& size, int column, int row, std::string_view coarse);
  void readDistricts(std::string_view file);                  // city.bin
  void readTile(int row, int column, std::string_view file);  // block-RRCC.bin, by its place in the square
  // The words of landmarks.bin and its index. A material is red, green, blue and kind, then a facade's bays.
  void readLandmarks(std::string_view file, double step, const std::vector<std::vector<double>>& materials, const std::vector<LandmarkModel>& models);

  // Rows from the north-west: 10 m apart, and a mask with 2.5 m cells (over 127 is water).
  const std::vector<float>& heights() const { return heights_; }
  const std::vector<std::uint8_t>& water() const { return water_; }
  double ground(double x, double y) const;
  bool isWater(double x, double y) const;
  const std::vector<StreetLoop>& loops() const { return loops_; }
  std::vector<Footprint> footprints() const;  // those with a corner in the square: buildings, then bridges

  std::size_t buildings() const;
  std::size_t trees() const { return count(CityPart::Trees); }
  std::size_t cars() const { return count(CityPart::Cars); }
  // Objects are numbered from 1: buildings, landmarks, trees, then parked cars. This is the next number.
  std::int32_t objects() const { return static_cast<std::int32_t>(1 + buildings() + marks_.size() + trees() + cars()); }
  // Everything that stands still. The caller draws the looks: a color for each building's walls, seven shares
  // from 0 to 1 for each tree (how far its crown reaches six ways, and its shade) and a color for each car.
  RenderMesh mesh(const std::vector<std::uint8_t>& walls, const std::vector<double>& leaves, const std::vector<std::uint8_t>& paint) const;

  // Every car, or everyone on foot, at a time in seconds. The place of a mover in the list never changes.
  std::vector<Mover> movers(double t, bool walking) const;
  // Adds them all, with a color for each car and each shirt. Cars are numbered from 1,000,000, people from 2,000,000.
  void addStreet(RenderMesh& mesh, double t, const std::vector<std::uint8_t>& paint, const std::vector<std::uint8_t>& shirts) const;

 private:
  struct Quad {
    std::array<Eigen::Vector3f, 4> corners;
    bool triangle;  // its last two corners are one
    std::size_t material;
    float foot;
  };
  struct Material {
    std::array<std::uint8_t, 3> color;
    Surface surface;
    std::array<float, 4> bays;
  };
  struct Mark {
    Label label;
    std::vector<Quad> quads;
  };
  std::size_t count(CityPart::Section s) const;
  void addBuildings(RenderMesh& mesh, const std::vector<std::uint8_t>& walls) const;
  void addDecks(RenderMesh& mesh) const;
  void addLandmarks(RenderMesh& mesh, std::int32_t number) const;
  void addTrees(RenderMesh& mesh, const std::vector<double>& leaves, std::int32_t number) const;

  Eigen::Vector2d size_, middle_;  // of the area, and where in it the square lies
  std::vector<float> heights_;
  std::vector<std::uint8_t> water_;
  std::vector<CityPart> parts_;
  std::vector<StreetLoop> loops_;
  std::vector<Material> materials_;
  std::vector<Mark> marks_;
};

// An upright box: five faces of a thing that stands or moves on the ground. Heading is clockwise from north, radians.
void addBox(RenderMesh& mesh, const Eigen::Vector2d& middle, double length, double width, double heading, double low, double high, Label label,
            const std::array<std::uint8_t, 3>& color, std::int32_t object);

}  // namespace kestrel
