#include "kestrel/camera_flight.hpp"
#include "kestrel/slam.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <utility>

namespace kestrel {
namespace {

constexpr int kNode = 8;             // pixels between the rays that are traced; the ground between them is interpolated
constexpr double kMiddleGrey = 110.0;  // what the exposure control aims for
constexpr double kExposureStep = 0.2;  // share of the way it goes in a frame
constexpr double kWaveSpeed = 2.5;   // m/s, waves a few metres long
constexpr double kWaveLife = 4.0;    // s before a wave pattern has changed into another
constexpr double kLowest = 2.0;      // m above the ground, below which the camera is not used
constexpr double kNearestFrame = 0.02, kFurthestFrame = 0.5;  // s between two pictures that can be compared
constexpr double kShore = 0.05;      // share of water at a corner above which the map says it may move

// Here, and one step north, south, east and west.
constexpr std::array<std::array<double, 2>, 5> kAround{{{0, 0}, {1, 0}, {-1, 0}, {0, 1}, {0, -1}}};

// How far along `ray` from `from` the ground is, or nothing when it looks too near the horizon.
std::optional<double> groundAlong(const Terrain& terrain, const Vec3& from, const Vec3& ray) {
  if (ray.z() < 0.15 * ray.norm()) return std::nullopt;
  double s = std::max(0.0, -terrain.height(from.x(), from.y()) - from.z()) / ray.z();
  for (int i = 0; i < 6; ++i) {
    const Vec3 p = from + s * ray;
    s += 0.8 * (-terrain.height(p.x(), p.y()) - p.z()) / ray.z();
  }
  return s > 0.0 ? std::optional(s) : std::nullopt;
}

}  // namespace

Mat3 cameraMount() {
  Mat3 R;
  R << 0, -1, 0, 1, 0, 0, 0, 0, 1;
  return R;
}

Vec2 PhotoGround::pixel(double north, double east) const {
  const std::array<double, 6> terms{1.0, north, east, north * east, north * north, east * east};
  Vec2 out = Vec2::Zero();
  for (std::size_t i = 0; i < terms.size(); ++i) out += terms[i] * Vec2(column[i], row[i]);
  return out;
}

float PhotoGround::at(double x, double y, int level) const {
  const Level& im = levels[static_cast<std::size_t>(level)];
  const double scale = 1.0 / (1 << level);
  x = (x + 0.5) * scale - 0.5;
  y = (y + 0.5) * scale - 0.5;
  if (!(x >= 0.0 && y >= 0.0 && x < im.size - 1 && y < im.size - 1)) return -1.0F;
  const int c = static_cast<int>(x), r = static_cast<int>(y);
  const auto fx = static_cast<float>(x - c), fy = static_cast<float>(y - r);
  const std::uint8_t* p = &im.grey[static_cast<std::size_t>(r) * static_cast<std::size_t>(im.size) + static_cast<std::size_t>(c)];
  return (1 - fy) * ((1 - fx) * static_cast<float>(p[0]) + fx * static_cast<float>(p[1])) +
         fy * ((1 - fx) * static_cast<float>(p[im.size]) + fx * static_cast<float>(p[im.size + 1]));
}

PhotoCamera::PhotoCamera(const FrameSpec& spec, std::shared_ptr<const PhotoGround> photo, std::shared_ptr<const AtlasSite> site,
                         double light, std::uint64_t seed)
    : spec_(spec), photo_(std::move(photo)), site_(std::move(site)), light_(std::max(light, 1e-3)), lens_(spec_.lens), rng_(seed) {
  lens_.focal *= 1.0 + rng_.normal(spec_.focal_error);
  mount_ = cameraMount() * expRot(rng_.normal3(spec_.mount_error));
  for (int r = 0; r <= lens_.height; r += kNode) {
    for (int c = 0; c <= lens_.width; c += kNode) {
      const Vec2 d = lens_.direction(Vec2(c, r));
      rays_.push_back(mount_ * Vec3(d.x(), d.y(), 1.0));
    }
  }
  noise_.reserve(1U << 16U);
  while (noise_.size() < (1U << 16U)) noise_.push_back(static_cast<float>(rng_.normal()));
}

bool PhotoCamera::movingAt(const Vec2& p) const {
  if (foreground_.empty() || !p.allFinite()) return false;
  const int x = static_cast<int>(std::round(p.x())), y = static_cast<int>(std::round(p.y()));
  return x >= 0 && y >= 0 && x < lens_.width && y < lens_.height && foreground_[static_cast<std::size_t>(y * lens_.width + x)];
}

GreyImage PhotoCamera::shoot(double t, const TruthState& truth, const Vec3& rate, const Terrain& terrain) {
  const int w = lens_.width, h = lens_.height, columns = w / kNode + 1, rows = h / kNode + 1;
  const double exposure = std::min(spec_.exposure / light_, spec_.longest);
  // The photo's pixel that each node of the grid looks at when its row starts and ends its exposure, and how wet it is there.
  struct Node {
    Eigen::Array4f look = Eigen::Array4f::Zero();
    Eigen::Array4f roof = Eigen::Array4f::Zero();
    float wet = 0.0F;
    bool ok = false;
  };
  std::vector<Node> nodes(static_cast<std::size_t>(columns) * static_cast<std::size_t>(rows));
  const auto& roof = spec_.moving_roof;
  const Vec2 centre(roof[0] + t * roof[2], roof[1] + t * roof[3]);
  const double top = roof[4] > 0 ? terrain.height(centre.x(), centre.y()) + 2.0 : 0.0;
  const bool moving = roof[4] > 0 && -truth.p.z() > top;
  double smear = 0.0;
  water_ = 0.0;
  const double height = std::max(0.3, -truth.p.z() - terrain.height(truth.p.x(), truth.p.y()));
  const double pixel = height / lens_.focal;  // m on the ground
  for (int r = 0; r < rows; ++r) {
    const double middle = (static_cast<double>(r * kNode) / (h - 1) - 0.5) * spec_.readout;
    std::array<Vec3, 2> from;
    std::array<Mat3, 2> R;
    for (std::size_t k = 0; k < 2; ++k) {
      const double tau = middle + (k == 0 ? -0.5 : 0.5) * exposure;
      from[k] = truth.p + truth.v * tau;
      R[k] = (truth.q * expQuat(rate * tau)).toRotationMatrix();
    }
    for (int c = 0; c < columns; ++c) {
      const std::size_t i = static_cast<std::size_t>(r) * static_cast<std::size_t>(columns) + static_cast<std::size_t>(c);
      Node& node = nodes[i];
      std::array<Vec3, 2> hit;
      bool ok = true;
      for (std::size_t k = 0; k < 2; ++k) {
        const Vec3 ray = R[k] * rays_[i];
        const auto s = groundAlong(terrain, from[k], ray);
        ok = ok && s;
        hit[k] = from[k] + s.value_or(0.0) * ray;
        if (moving && ray.z() > 1e-6) {
          const double depth = (-top - from[k].z()) / ray.z();
          const double tau = middle + (k == 0 ? -0.5 : 0.5) * exposure;
          const Vec2 local = (from[k] + depth * ray).head<2>() - centre - tau * Vec2(roof[2], roof[3]);
          node.roof.segment<2>(static_cast<int>(2 * k)) = local.cast<float>().array();
        }
      }
      if (!ok) continue;
      node.ok = true;
      const Vec2 start = photo_->pixel(hit[0].x(), hit[0].y()), end = photo_->pixel(hit[1].x(), hit[1].y());
      node.look = {static_cast<float>(start.x()), static_cast<float>(start.y()), static_cast<float>(end.x()), static_cast<float>(end.y())};
      const double wet = site_->wetAt(hit[0].x(), hit[0].y());
      node.wet = wet > 0.0 ? static_cast<float>(wet) : 0.0F;
      water_ += node.wet / static_cast<float>(nodes.size());
      smear = std::max(smear, (hit[1] - hit[0]).head<2>().norm() / pixel);
    }
  }
  const int level = std::clamp(static_cast<int>(std::lround(std::log2(std::max(pixel / photo_->cell, 1.0)))), 0, static_cast<int>(photo_->levels.size()) - 1);
  const int looks = std::clamp(static_cast<int>(std::ceil(2.0 * smear)), 1, 8);

  // The photo's waves stand still, and a real sea's do not. Each stretch of water shows the photo's own waves
  // travelling downwind, faded into another stretch of them before they have gone far.
  const double age = t / kWaveLife - std::floor(t / kWaveLife);
  const double strength = 1.0 - std::abs(2.0 * age - 1.0);
  const Vec2 downwind = truth.wind.head<2>().norm() > 0.1 ? Vec2(truth.wind.head<2>().normalized()) : Vec2(1.0, 0.0);
  const Vec2 far = truth.p.head<2>() + kWaveSpeed * kWaveLife * downwind;
  const Vec2 drift = photo_->pixel(far.x(), far.y()) - photo_->pixel(truth.p.x(), truth.p.y());
  const Vec2 first = -(age - 0.5) * drift, second = -((age < 0.5 ? age + 0.5 : age - 0.5) - 0.5) * drift;

  const double collected = spec_.well * light_ * exposure / spec_.exposure;  // electrons in a white pixel
  GreyImage image{w, h, {}};
  image.pixels.resize(static_cast<std::size_t>(w) * static_cast<std::size_t>(h));
  if (moving) foreground_.assign(image.pixels.size(), false);
  else foreground_.clear();
  double sum = 0.0;
  auto at = static_cast<std::size_t>(rng_.uniform() * static_cast<double>(noise_.size()));
  for (int r = 0; r < h; ++r) {
    for (int c = 0; c < w; ++c) {
      const int nr = r / kNode, nc = c / kNode;
      const float fr = static_cast<float>(r % kNode) / kNode, fc = static_cast<float>(c % kNode) / kNode;
      const Node* n = &nodes[static_cast<std::size_t>(nr) * static_cast<std::size_t>(columns) + static_cast<std::size_t>(nc)];
      const Node &a = n[0], &b = n[1], &d = n[columns], &e = n[columns + 1];
      double grey = 200.0;  // haze at the horizon
      if (a.ok && b.ok && d.ok && e.ok) {
        const Eigen::Array4f g = (1 - fr) * ((1 - fc) * a.look + fc * b.look) + fr * ((1 - fc) * d.look + fc * e.look);
        const float wet = (1 - fr) * ((1 - fc) * a.wet + fc * b.wet) + fr * ((1 - fc) * d.wet + fc * e.wet);
        Eigen::Array4f local = Eigen::Array4f::Zero();
        if (moving) local = (1 - fr) * ((1 - fc) * a.roof + fc * b.roof) + fr * ((1 - fc) * d.roof + fc * e.roof);
        double total = 0.0;
        for (int k = 0; k < looks; ++k) {
          const float share = (static_cast<float>(k) + 0.5F) / static_cast<float>(looks);
          const double px = g[0] + share * (g[2] - g[0]), py = g[1] + share * (g[3] - g[1]);
          double value = photo_->at(px, py, level);
          if (wet > 0.0F && value >= 0.0) {
            const double old = photo_->at(px + first.x(), py + first.y(), level), fresh = photo_->at(px + second.x(), py + second.y(), level);
            if (old >= 0.0 && fresh >= 0.0) value += wet * (strength * old + (1.0 - strength) * fresh - value);
          }
          if (moving) {
            const double north = local[0] + share * (local[2] - local[0]), east = local[1] + share * (local[3] - local[1]);
            if (std::abs(north) <= roof[4] / 2 && std::abs(east) <= roof[5] / 2) {
              foreground_[static_cast<std::size_t>(r * w + c)] = true;
              value = 150.0 + 70.0 * std::sin(1.8 * north) * std::cos(2.1 * east) + 24.0 * std::sin(north + east);
            }
          }
          total += value >= 0.0 ? value : kMiddleGrey;
        }
        grey = total / looks;
      }
      const double off = (sq(c - lens_.cx) + sq(r - lens_.cy)) / (sq(lens_.cx) + sq(lens_.cy));
      const double electrons = grey / 255.0 * (1.0 - spec_.vignette * off) * collected;
      const double read = (electrons + std::sqrt(electrons + sq(spec_.read_noise)) * noise_[at & (noise_.size() - 1)]) / collected * 255.0 * gain_;
      at += 7;
      sum += read;
      image.pixels[static_cast<std::size_t>(r) * static_cast<std::size_t>(w) + static_cast<std::size_t>(c)] = static_cast<std::uint8_t>(std::clamp(read, 0.0, 255.0));
    }
  }
  gain_ = std::clamp(gain_ * (1.0 + kExposureStep * (kMiddleGrey * w * h / std::max(sum, 1.0) - 1.0)), 0.25, 8.0);
  return image;
}

void CameraNav::turn(const Vec3& gyro, double dt) {
  turned_ = (turned_ * expQuat(gyro * dt)).normalized();
  rate_ = gyro;
  ++samples_;
}

std::vector<CameraNav::Corner> CameraNav::corners(const Pyramid& image, const NavState& estimate, double position_sigma,
                                                  const Terrain& terrain) const {
  std::vector<Corner> out;
  const Mat3 R = estimate.q.toRotationMatrix() * cameraMount();
  for (const Vec2& pixel : findCorners(image)) {
    const Vec2 d = spec_.lens.direction(pixel);
    const Vec3 ray(d.x(), d.y(), 1.0), world = R * ray;
    const auto s = groundAlong(terrain, estimate.p, world);
    if (!s) continue;
    const Vec3 ground = estimate.p + *s * world;
    // Waves move. The map says where they are, as far as the drone knows where it is itself.
    if (std::any_of(kAround.begin(), kAround.end(), [&](const auto& d) {
          return site_->wetAt(ground.x() + position_sigma * d[0], ground.y() + position_sigma * d[1]) > kShore;
        })) continue;
    out.push_back({pixel, *s * ray});
  }
  return out;
}

const std::optional<CameraNav::Velocity>& CameraNav::look(double t, const GreyImage& frame, const NavState& estimate, double position_sigma,
                                                                const Terrain& terrain) {
  const auto started = std::chrono::steady_clock::now();
  const double dt = t - last_t_;
  const Mat3 turned = std::exchange(turned_, Quat::Identity()).toRotationMatrix();
  const Vec3 rate_before = std::exchange(last_rate_, rate_);
  const int samples = std::exchange(samples_, 0);
  ++stats_.frames;
  frame_ = frame;
  tracks_.clear();
  moving_rejected_ = 0;
  velocity_.reset();
  Pyramid now(frame);
  const double ground = terrain.height(estimate.p.x(), estimate.p.y()), height = -estimate.p.z() - ground;
  if (height < kLowest) {
    reason_ = "too low";
    before_.reset();
    corners_.clear();
  } else {
    if (!before_ || !(dt >= kNearestFrame && dt <= kFurthestFrame) || samples == 0) {
      reason_ = "first picture";
    } else {
      const Mat3 mount = cameraMount();
      const Mat3 turn = mount.transpose() * turned * mount;
      // Look for each corner where the estimate expects it.
      const Vec3 expected = mount.transpose() * (estimate.q.toRotationMatrix().transpose() * estimate.v);
      std::vector<Vec2> from, guess;
      for (const Corner& c : corners_) {
        from.push_back(c.pixel);
        guess.push_back(spec_.lens.project(turn.transpose() * c.point - expected * dt));
      }
      const auto found = trackPoints(*before_, now, from, guess);
      std::vector<bool> keep;
      if (spec_.reject_moving) {
        std::vector<Vec2> observed, predicted;
        for (std::size_t i = 0; i < found.size(); ++i) {
          if (!found[i].ok) continue;
          observed.push_back(found[i].to);
          predicted.push_back(guess[i]);
        }
        keep = rejectMovingPoints(observed, predicted, 3.0, 0.75);
      }
      std::size_t valid = 0;
      std::vector<Sighting> sightings;
      const auto after = [&](const Vec2& pixel) { return spec_.readout * (pixel.y() / (spec_.lens.height - 1) - 0.5); };  // s from the middle row
      for (std::size_t i = 0; i < found.size(); ++i) {
        if (!found[i].ok) continue;
        // A moving surface can fill most of the frame. Bound the consensus by the inertial prediction.
        const double pixel_limit = 1.5 + 2.0 * dt * spec_.lens.focal / height;
        if (spec_.reject_moving && (!keep[valid++] || (found[i].to - guess[i]).norm() > pixel_limit)) {
          ++moving_rejected_;
          continue;
        }
        // Each row is exposed at its own time, while the camera turns at the rate it had in that frame.
        const double before = after(from[i]), then = after(found[i].to);
        const Mat3 rows = expRot(-before * (mount.transpose() * rate_before)) * turn * expRot(then * (mount.transpose() * rate_));
        sightings.push_back({corners_[i].point, spec_.lens.direction(found[i].to), dt + then - before, rows});
        tracks_.push_back({from[i], found[i].to, false});
      }
      const VisualVelocity solved = solveVelocity(sightings, gyro_sigma_ * dt / std::sqrt(static_cast<double>(samples)), spec_.lens.focal);
      for (std::size_t i = 0; i < tracks_.size(); ++i) tracks_[i].used = solved.inlier[i] != 0;
      reason_ = solved.reason;
      if (solved.ok) {
        const Mat3 half = mount * expRot(0.5 * logRot(turn)).transpose();  // first camera to the body half way
        // The camera is mounted a little off from where it is taken to be: what it sees is turned by that much, and of the
        // airframe's own turning that much is left over.
        const double crooked = sq(spec_.mount_error) * (solved.v.squaredNorm() + sq(height) * std::max(rate_.squaredNorm(), rate_before.squaredNorm()));
        // The height of the ground gives the speed its scale, and is only as sure as the place it is looked up at.
        double uneven = 0.0;
        for (const auto& [north, east] : kAround) uneven = std::max(uneven, std::abs(terrain.height(estimate.p.x() + position_sigma * north, estimate.p.y() + position_sigma * east) - ground));
        const double common = crooked + sq(uneven / height) * solved.v.squaredNorm();
        velocity_ = Velocity{half * solved.v, half * solved.cov * half.transpose() + common * Mat3::Identity()};
        ++stats_.velocities;
      }
    }
    corners_ = corners(now, estimate, position_sigma, terrain);
    before_ = std::move(now);
  }
  last_t_ = t;
  stats_.seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count();
  return velocity_;
}

MapImage CameraNav::overhead(const NavState& estimate, const Terrain& terrain, double cell) const {
  constexpr int kSub = 3;  // looks per cell and axis
  const Mat3 to_camera = (estimate.q.toRotationMatrix() * cameraMount()).transpose();
  const double height = -estimate.p.z() - terrain.height(estimate.p.x(), estimate.p.y());
  const Lens& lens = spec_.lens;
  MapImage out;
  out.gsd = cell;
  out.pixels = std::clamp(static_cast<int>(lens.height / lens.focal * height / cell), 0, 64);
  if (frame_.pixels.empty()) out.pixels = 0;
  const double half = 0.5 * (out.pixels - 1);
  for (int r = 0; r < out.pixels; ++r) {
    for (int c = 0; c < out.pixels; ++c) {
      double sum = 0.0;
      for (int i = 0; i < kSub * kSub; ++i) {
        const int down = i / kSub, across = i % kSub;
        const double north = estimate.p.x() + (r - half + (down + 0.5) / kSub - 0.5) * cell;
        const double east = estimate.p.y() + (c - half + (across + 0.5) / kSub - 0.5) * cell;
        const Vec3 point = to_camera * (Vec3(north, east, -terrain.height(north, east)) - estimate.p);
        const Vec2 pixel = point.z() > 0.1 ? lens.project(point) : Vec2(-1.0, -1.0);
        const bool seen = pixel.x() >= 0.0 && pixel.y() >= 0.0 && pixel.x() < lens.width - 1 && pixel.y() < lens.height - 1;
        if (!seen) {
          sum = std::numeric_limits<double>::quiet_NaN();
          break;
        }
        const double off = (sq(pixel.x() - lens.cx) + sq(pixel.y() - lens.cy)) / (sq(lens.cx) + sq(lens.cy));
        const auto x = static_cast<std::size_t>(std::lround(pixel.x())), y = static_cast<std::size_t>(std::lround(pixel.y()));
        sum += frame_.pixels[y * static_cast<std::size_t>(lens.width) + x] / std::max(0.05, 1.0 - spec_.vignette * off);
      }
      out.values.push_back(sum / (255.0 * kSub * kSub));
    }
  }
  return out;
}

}  // namespace kestrel
