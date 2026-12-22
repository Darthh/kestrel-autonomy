#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <mutex>
#include <vector>

#include <Eigen/Core>

namespace kestrel {

// A software camera for a city of triangles: color, depth, a class and an object for every pixel,
// the same on every machine and without a graphics card. Coordinates are metres east, north and up.
enum class Label : std::uint8_t { Sky, Ground, Water, Building, Boat, Bridge, Tree, Car, Person, Drone };

enum class Surface : std::uint8_t {
  Plain,   // its own color
  Photo,   // the aerial photo above it, tinted by its color
  Facade,  // a wall with rows of windows, varied by object
  Leaves,  // its own color, mottled
};

// Triangles in columns, one entry each (nine corners' coordinates, three color channels).
struct RenderMesh {
  std::vector<float> corners;
  std::vector<std::uint8_t> color;
  std::vector<std::uint8_t> label, surface;
  std::vector<std::int32_t> object;
  std::vector<float> base;  // height a facade counts its floors from
  std::vector<float> bays;  // empty, or four each: a facade's bay and floor in metres and the shares of them that are window, 0 to vary by object
  std::size_t size() const { return label.size(); }
  void append(const RenderMesh& other);
  void check() const;  // throws std::invalid_argument when the columns disagree
};

struct PinholeCamera {
  Eigen::Vector3d eye = Eigen::Vector3d::Zero();
  // Rows are the image's right, down and forward directions in the world.
  Eigen::Matrix3d axes = Eigen::Matrix3d::Identity();
  double fx = 500.0, fy = 500.0, cx = 320.0, cy = 240.0;
  int width = 640, height = 480;
};

struct Daylight {
  Eigen::Vector3f sun = Eigen::Vector3f(-0.48f, -0.36f, 0.8f);  // unit vector toward it; below the horizon at night
  float haze = 12000.0f;                                      // m over which the view fades by a factor e
  bool shadows = true;
};

struct Picture {
  int width = 0, height = 0;
  std::vector<std::uint8_t> rgb;     // height x width x 3
  std::vector<float> depth;          // m along the camera's axis, infinity for the sky
  std::vector<std::uint8_t> label;   // Label
  std::vector<std::int32_t> object;  // the triangle's object, 0 for ground, water and sky
};

class RenderScene {
 public:
  // A square of ground `side` metres wide about the origin: heights in rows from the north-west
  // corner, and a mask (over 127 is water) in rows the same way.
  RenderScene(double side, std::vector<float> heights, int samples, std::vector<std::uint8_t> water, int water_samples);
  void add(const RenderMesh& mesh);
  // One of tiles x tiles aerial photos in rows from the north-west, pixels x pixels x 3.
  void setPhoto(int tiles, int row, int column, int pixels, const std::uint8_t* rgb);
  void dropPhoto(int row, int column);
  double ground(double x, double y) const;

  // `extra` holds what moves: people, vehicles, other drones. Safe to call from several threads.
  Picture render(const PinholeCamera& camera, const Daylight& light, const RenderMesh& extra = {}, unsigned threads = 0) const;

 private:
  struct Chunk {
    std::uint32_t first = 0, count = 0;  // triangles
    Eigen::Vector3f low, high;
  };
  struct Photo {
    int pixels = 0;
    std::vector<std::vector<std::uint8_t>> levels;  // each half the size of the one before
  };
  struct Shadow {
    Eigen::Vector3f sun = Eigen::Vector3f::Zero();
    Eigen::Vector2f middle = Eigen::Vector2f::Constant(1e9f);
    float half = 0.0f;
    Eigen::Matrix3f axes = Eigen::Matrix3f::Identity();
    std::vector<float> depth;
  };
  void sort(const RenderMesh& mesh, RenderMesh& sorted, std::vector<Chunk>& chunks) const;
  Eigen::Vector3f photoAt(float x, float y, float footprint) const;
  bool waterAt(float x, float y) const;
  std::shared_ptr<const Shadow> shadowFor(const Eigen::Vector3f& sun, const Eigen::Vector2f& focus, unsigned threads) const;

  double side_;
  std::vector<float> heights_;
  int samples_;
  std::vector<std::uint8_t> water_;
  int water_samples_;
  RenderMesh solid_;            // the ground and everything added, chunk by chunk
  std::vector<Chunk> chunks_;
  int tiles_ = 0;
  std::vector<Photo> photos_;
  mutable std::mutex shadow_lock_;
  mutable std::shared_ptr<const Shadow> shadow_;
};

}  // namespace kestrel
