// The camera's front end for Python: on frames from any camera, and what a flight's camera saw last.
#include <pybind11/eigen.h>
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <algorithm>
#include <cmath>
#include <memory>
#include <optional>
#include <stdexcept>

#include "kestrel/camera_flight.hpp"

namespace py = pybind11;
using namespace kestrel;

namespace {

using Grey = py::array_t<std::uint8_t, py::array::c_style | py::array::forcecast>;
template <int Columns>
using Table = Eigen::Matrix<double, Eigen::Dynamic, Columns, Columns == 1 ? Eigen::ColMajor : Eigen::RowMajor>;

GreyImage image(const Grey& a) {
  if (a.ndim() != 2 || a.shape(0) < 64 || a.shape(1) < 64) throw std::invalid_argument("an image is a grey array of at least 64 x 64");
  return {static_cast<int>(a.shape(1)), static_cast<int>(a.shape(0)), {a.data(), a.data() + a.size()}};
}

std::vector<Vec2> list(const Table<2>& points) {
  std::vector<Vec2> out;
  for (Eigen::Index i = 0; i < points.rows(); ++i) out.emplace_back(points.row(i));
  return out;
}

// What a flight on camera frames runs (CameraNav and matchMap), on frames, a map and an elevation map from anywhere.
class FrameReplay {
 public:
  FrameReplay(double focal, const Vec2& centre, int width, int height, const Grey& map, const Grey& water, double span,
              const std::vector<double>& heights, double step, double vignette, double mount_error, double gyro_sigma)
      : terrain_(0.0, 0, heights, step) {
    if (map.ndim() != 2 || map.shape(0) != map.shape(1) || map.shape(0) < 2) throw std::invalid_argument("the map must be square, north up");
    if (water.ndim() != 2 || water.shape(0) != water.shape(1) || water.shape(0) < 2) throw std::invalid_argument("the water mask must be square");
    if (!(focal > 0.0) || !(span > 0.0)) throw std::invalid_argument("focal and span must be positive");
    auto site = std::make_shared<AtlasSite>();
    site->size = static_cast<int>(map.shape(0));
    site->grey.assign(map.data(), map.data() + map.size());
    site->water.assign(water.data(), water.data() + water.size());
    site->span = span;
    ground_.emplace(0, std::vector<Zone>{}, 0, site, 0.0);
    spec_.lens = Lens{width, height, focal, centre.x(), centre.y(), 0.0};
    spec_.readout = 0.0;
    spec_.vignette = vignette;
    spec_.mount_error = mount_error;
    nav_.emplace(spec_, site, gyro_sigma);
  }

  py::object look(double t, const Grey& frame, const Vec3& p, const Mat3& attitude, const Vec3& v, double position_sigma, const Vec3& turned, double dt) {
    GreyImage picture = image(frame);
    if (picture.width != spec_.lens.width || picture.height != spec_.lens.height) throw std::invalid_argument("the frame does not have the lens's size");
    if (dt > 0.0) nav_->turn(turned / dt, dt);
    const auto& found = nav_->look(t, picture, state(p, attitude, v), position_sigma, terrain_);
    return found ? py::object(py::make_tuple(found->v, found->cov, nav_->tracks().size())) : py::none();
  }

  py::dict match(const Vec3& p, const Mat3& attitude, const Mat2& cov) const {
    const MapFix fix = matchMap(*ground_, nav_->overhead(state(p, attitude, Vec3::Zero()), terrain_, kOverheadCell), p.head<2>(), cov, kOtherCapture);
    py::dict d;
    d["ok"] = fix.ok;
    d["position"] = fix.position;
    d["cov"] = fix.cov;
    d["peak"] = fix.peak;
    d["runner_up"] = fix.runner_up;
    d["reason"] = fix.reason;
    return d;
  }

  std::string reason() const { return nav_->reason(); }

 private:
  static NavState state(const Vec3& p, const Mat3& attitude, const Vec3& v) {
    NavState x;
    x.p = p;
    x.v = v;
    x.q = Quat(attitude);
    return x;
  }
  Terrain terrain_;
  FrameSpec spec_;
  std::optional<GroundTexture> ground_;
  std::optional<CameraNav> nav_;
};

}  // namespace

py::dict cameraView(const CameraNav& nav) {
  const GreyImage& frame = nav.frame();
  Grey picture(std::vector<py::ssize_t>{frame.height, frame.width});
  std::copy(frame.pixels.begin(), frame.pixels.end(), picture.mutable_data());
  Table<5> tracks(static_cast<Eigen::Index>(nav.tracks().size()), 5);
  for (Eigen::Index i = 0; i < tracks.rows(); ++i) {
    const CameraNav::Track& t = nav.tracks()[static_cast<std::size_t>(i)];
    tracks.row(i) << t.from.x(), t.from.y(), t.to.x(), t.to.y(), t.used ? 1.0 : 0.0;
  }
  py::dict d;
  d["frame"] = picture;
  d["tracks"] = tracks;  // from x, y, to x, y, and whether it fits the motion
  d["velocity"] = nav.velocity() ? py::object(py::make_tuple(nav.velocity()->v, nav.velocity()->cov)) : py::none();  // body frame, covariance
  d["reason"] = nav.reason();
  d["frames"] = nav.stats().frames;
  d["velocities"] = nav.stats().velocities;
  d["seconds"] = nav.stats().seconds;
  return d;
}

void bindCamera(py::module_& m) {
  m.def("find_corners", [](const Grey& a, int cell) {
    if (cell < 4) throw std::invalid_argument("cell must be at least 4 pixels");
    const auto found = findCorners(Pyramid(image(a), 1), cell);
    Table<2> out(static_cast<Eigen::Index>(found.size()), 2);
    for (Eigen::Index i = 0; i < out.rows(); ++i) out.row(i) = found[static_cast<std::size_t>(i)];
    return out;
  }, py::arg("image"), py::arg("cell") = 20, "The best corner of each cell of an image, N x 2 (x, y).");
  m.def("track_points", [](const Grey& a, const Grey& b, const Table<2>& points, const Table<2>& guess) {
    if (points.rows() != guess.rows()) throw std::invalid_argument("one guess per point");
    const auto found = trackPoints(Pyramid(image(a)), Pyramid(image(b)), list(points), list(guess));
    Table<3> out(points.rows(), 3);
    for (Eigen::Index i = 0; i < out.rows(); ++i) {
      const Tracked& t = found[static_cast<std::size_t>(i)];
      out.row(i) << t.to.x(), t.to.y(), t.ok ? 1.0 : 0.0;
    }
    return out;
  }, py::arg("a"), py::arg("b"), py::arg("points"), py::arg("guess"), "Where points of image a are in image b: N x 3 (x, y, found).");
  m.def("solve_velocity", [](const Table<3>& points, const Table<2>& seen, double dt, const Mat3& turn, double turn_sigma, double focal) -> py::object {
    if (points.rows() != seen.rows()) throw std::invalid_argument("one direction per point");
    std::vector<Sighting> sightings;
    for (Eigen::Index i = 0; i < points.rows(); ++i) sightings.push_back({points.row(i), seen.row(i), dt, turn});
    const VisualVelocity v = solveVelocity(sightings, turn_sigma, focal);
    return v.ok ? py::object(py::make_tuple(v.v, v.cov, v.inliers)) : py::none();
  }, py::arg("points"), py::arg("seen"), py::arg("dt"), py::arg("turn"), py::arg("turn_sigma"), py::arg("focal"),
     "The camera's velocity from tracked corners: (v, covariance, inliers), or None.");
  py::class_<FrameReplay>(m, "FrameReplay", "The navigation of a flight on camera frames, on frames and a map from anywhere. The camera looks "
                                            "straight down with the image's top forward; positions are north, east, down.")
      .def(py::init<double, const Vec2&, int, int, const Grey&, const Grey&, double, const std::vector<double>&, double, double, double, double>(),
           py::arg("focal"), py::arg("centre"), py::arg("width"), py::arg("height"), py::arg("map"), py::arg("water"), py::arg("span"),
           py::arg("heights"), py::arg("step"), py::arg("vignette") = 0.0, py::arg("mount_error") = 0.0, py::arg("gyro_sigma") = 1e-4)
      .def("look", &FrameReplay::look, py::arg("t"), py::arg("frame"), py::arg("p"), py::arg("attitude"), py::arg("v"), py::arg("position_sigma"),
           py::arg("turned"), py::arg("dt"), "The next frame and the turn since the last one (rotation vector, body): (body velocity, covariance, tracks), or None.")
      .def("match", &FrameReplay::match, py::arg("p"), py::arg("attitude"), py::arg("cov"), "The latest frame against the map, around p.")
      .def_property_readonly("reason", &FrameReplay::reason);
}
