// The camera's front end for Python: on frames from any camera, and what a flight's camera saw last.
#include <pybind11/eigen.h>
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <algorithm>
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
  m.def("solve_velocity", [](const Table<3>& points, const Table<2>& seen, double dt, const Vec3& rate, double rate_sigma, double focal) -> py::object {
    if (points.rows() != seen.rows()) throw std::invalid_argument("one direction per point");
    std::vector<Sighting> sightings;
    for (Eigen::Index i = 0; i < points.rows(); ++i) sightings.push_back({points.row(i), seen.row(i), dt});
    const VisualVelocity v = solveVelocity(sightings, rate, rate_sigma, focal);
    return v.ok ? py::object(py::make_tuple(v.v, v.cov, v.inliers)) : py::none();
  }, py::arg("points"), py::arg("seen"), py::arg("dt"), py::arg("rate"), py::arg("rate_sigma"), py::arg("focal"),
     "The camera's velocity from tracked corners: (v, covariance, inliers), or None.");
}
