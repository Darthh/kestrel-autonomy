#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "kestrel/mapnav.hpp"
#include "kestrel/nav.hpp"
#include "kestrel/rng.hpp"
#include "kestrel/terrain.hpp"
#include "kestrel/vehicle.hpp"
#include "kestrel/visual_odometry.hpp"

// Flying on camera frames (camera_flight = 1). The frames are made at the drone's true pose from an aerial
// photo of 0.6 m per pixel. What flies the drone sees those pixels, its own estimate, a coarser map from
// another capture and an elevation map, and never the true pose or velocity.
namespace kestrel {

inline constexpr double kOverheadCell = 4.0;  // m per pixel of a camera frame laid out for the map, whose own are 4.4 m
// A camera frame against a map from another capture: peaks are lower and wider.
inline constexpr MapMatchSpec kOtherCapture{0.6, 0.1, 15.0, 3.0};

// A strapped-down camera that looks straight down through the airframe, image top forward.
struct FrameSpec {
  std::array<double, 6> moving_roof{};
  bool reject_moving = false;
  Lens lens{320, 240, 160.0, 159.5, 119.5, -0.08};  // 90 x 74 degrees, barrel distortion of 8 % at 45 degrees
  double readout = 0.010;        // s from the first row to the last (rolling shutter)
  double exposure = 0.002;       // s in full daylight; longer in less light, up to
  double longest = 0.015;        // s, beyond which the picture gets noisier instead
  double well = 8000.0;          // electrons in a white pixel in full daylight
  double read_noise = 8.0;       // electrons
  double vignette = 0.3;         // darker in the corners by this share
  double focal_error = 0.003;    // 1-sigma, calibration, as a share
  double mount_error = 0.1 * kPi / 180.0;  // rad, 1-sigma per axis, of the camera's calibrated direction in the airframe
};

// Camera axes in the airframe, as designed: x to the right wing, y aft, z down.
Mat3 cameraMount();

class PhotoCamera {
 public:
  PhotoCamera(const FrameSpec& spec, std::shared_ptr<const PhotoGround> photo, std::shared_ptr<const AtlasSite> site, double light,
              std::uint64_t seed);
  // The picture whose middle row is exposed at `t`. `rate` is the true body rate, rad/s.
  GreyImage shoot(double t, const TruthState& truth, const Vec3& rate, const Terrain& terrain);
  bool movingAt(const Vec2& p) const;
  double water() const { return water_; }  // share of the last picture that is water

 private:
  FrameSpec spec_;
  std::shared_ptr<const PhotoGround> photo_;
  std::shared_ptr<const AtlasSite> site_;
  double light_, gain_ = 1.0, water_ = 0.0;
  Lens lens_;    // the true one, not quite as calibrated
  Mat3 mount_;   // camera to body, likewise
  std::vector<Vec3> rays_;  // body frame, at the nodes of a coarse grid
  std::vector<float> noise_;
  Rng rng_;
  std::vector<bool> foreground_;
};

// What runs on the drone: frames in, body velocities and overhead pictures out.
class CameraNav {
 public:
  CameraNav(const FrameSpec& spec, std::shared_ptr<const AtlasSite> site, double gyro_sigma)
      : spec_(spec), site_(std::move(site)), gyro_sigma_(gyro_sigma) {}

  struct Velocity {
    Vec3 v = Vec3::Zero();  // m/s, body frame, half way between the two pictures
    Mat3 cov = Mat3::Identity();
  };
  // Each IMU sample, less the estimated bias.
  void turn(const Vec3& gyro, double dt);
  // The next frame, with the estimate, how sure it is of its position (m, 1-sigma) and the elevation map, which
  // together tell how far off the ground is.
  const std::optional<Velocity>& look(double t, const GreyImage& frame, const NavState& estimate, double position_sigma,
                                      const Terrain& terrain);
  // The latest frame laid out north-up on the ground for matchMap, `cell` m a pixel. Not a number where it did
  // not look.
  MapImage overhead(const NavState& estimate, const Terrain& terrain, double cell) const;

  struct Track {
    Vec2 from = Vec2::Zero(), to = Vec2::Zero();
    bool used = false;
  };
  struct Stats {
    int frames = 0, velocities = 0;
    double seconds = 0.0;  // of processing
  };
  int movingRejected() const { return moving_rejected_; }
  const GreyImage& frame() const { return frame_; }
  const std::vector<Track>& tracks() const { return tracks_; }
  const std::optional<Velocity>& velocity() const { return velocity_; }  // from the last frame
  const std::string& reason() const { return reason_; }                  // why it gave none
  const Stats& stats() const { return stats_; }

 private:
  struct Corner {
    Vec2 pixel;
    Vec3 point;  // in the camera's frame
  };
  std::vector<Corner> corners(const Pyramid& image, const NavState& estimate, double position_sigma, const Terrain& terrain) const;

  FrameSpec spec_;
  std::shared_ptr<const AtlasSite> site_;
  double gyro_sigma_;
  double last_t_ = -1.0;
  Quat turned_ = Quat::Identity();  // body, since the last frame, by the gyro
  Vec3 rate_ = Vec3::Zero(), last_rate_ = Vec3::Zero();  // the gyro now, and at the last frame
  int samples_ = 0, moving_rejected_ = 0;
  std::optional<Pyramid> before_;
  std::vector<Corner> corners_;
  GreyImage frame_;
  std::vector<Track> tracks_;
  std::optional<Velocity> velocity_;
  std::string reason_;
  Stats stats_;
};

}  // namespace kestrel
