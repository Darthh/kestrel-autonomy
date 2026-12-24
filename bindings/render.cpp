// kestrel_py.RenderScene and CityMap: the software city camera, and the real cities it draws, over NumPy arrays.
#include <pybind11/eigen.h>
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <cmath>
#include <stdexcept>
#include <string_view>
#include <tuple>

#include "kestrel/city.hpp"
#include "kestrel/render.hpp"

namespace py = pybind11;
using namespace kestrel;

namespace {

template <class T>
using Array = py::array_t<T, py::array::c_style | py::array::forcecast>;

template <class T>
std::vector<T> column(const Array<T>& a) {
  return {a.data(), a.data() + a.size()};
}

RenderMesh mesh(const Array<float>& corners, const Array<std::uint8_t>& color, const Array<std::uint8_t>& label,
                const Array<std::uint8_t>& surface, const Array<std::int32_t>& object, const Array<float>& base, const Array<float>& bays) {
  RenderMesh m{column(corners), column(color), column(label), column(surface), column(object), column(base), column(bays)};
  m.check();
  return m;
}

int square(const py::array& a, const char* what) {
  if (a.ndim() != 2 || a.shape(0) != a.shape(1)) throw std::invalid_argument(std::string(what) + " must be a square grid");
  return static_cast<int>(a.shape(0));
}

template <class T>
py::array_t<T> image(std::vector<T>&& data, std::vector<py::ssize_t> shape) {
  auto* owner = new std::vector<T>(std::move(data));
  return py::array_t<T>(std::move(shape), owner->data(), py::capsule(owner, [](void* p) { delete static_cast<std::vector<T>*>(p); }));
}

// Points as rows of a NumPy array.
template <int N>
py::array_t<double> rows(const std::vector<Eigen::Matrix<double, N, 1>>& points) {
  return py::array_t<double>({static_cast<py::ssize_t>(points.size()), static_cast<py::ssize_t>(N)}, points.empty() ? nullptr : points[0].data());
}

template <class T>
py::array_t<T> grid(const std::vector<T>& cells) {
  const auto n = static_cast<py::ssize_t>(std::lround(std::sqrt(static_cast<double>(cells.size()))));
  return py::array_t<T>({n, n}, cells.data());
}

// A model's label, middle, runs, parts and places, as landmarks.bin lists them.
using Model = std::tuple<int, std::array<double, 3>, std::vector<LandmarkModel::Run>, std::vector<std::vector<LandmarkModel::Run>>, std::vector<std::array<double, 6>>>;

void bindCity(py::module_& m) {
  py::class_<CityMap>(m, "CityMap")
      .def(py::init<const std::array<int, 2>&, int, int, std::string_view>(), py::arg("size"), py::arg("column"), py::arg("row"), py::arg("coarse"))
      .def("read_districts", &CityMap::readDistricts)
      .def("read_tile", &CityMap::readTile)
      .def("read_landmarks",
           [](CityMap& c, std::string_view words, double step, const std::vector<std::vector<double>>& materials, const std::vector<Model>& listed) {
             std::vector<LandmarkModel> models;
             for (const auto& [label, middle, runs, parts, placed] : listed)
               models.push_back({static_cast<Label>(label), Eigen::Vector3d(middle.data()), runs, parts, placed});
             c.readLandmarks(words, step, materials, models);
           })
      .def_property_readonly("heights", [](const CityMap& c) { return grid(c.heights()); })
      .def_property_readonly("water", [](const CityMap& c) { return grid(c.water()); })
      .def("ground", py::vectorize(&CityMap::ground))
      .def("is_water", py::vectorize(&CityMap::isWater))
      .def("loops",
           [](const CityMap& c) {
             py::list out;
             for (const StreetLoop& l : c.loops())
               out.append(py::make_tuple(l.walking, l.movers, l.phase, rows<3>(l.points), py::array_t<double>(static_cast<py::ssize_t>(l.times.size()), l.times.data())));
             return out;
           })
      .def("footprints",
           [](const CityMap& c) {
             py::list out;
             for (const Footprint& f : c.footprints()) out.append(py::make_tuple(rows<2>(f.ring), f.base, f.top));
             return out;
           })
      .def_property_readonly("buildings", &CityMap::buildings)
      .def_property_readonly("trees", &CityMap::trees)
      .def_property_readonly("cars", &CityMap::cars)
      .def_property_readonly("objects", &CityMap::objects)
      .def("mesh",
           [](const CityMap& c, const Array<std::uint8_t>& walls, const Array<double>& leaves, const Array<std::uint8_t>& paint) {
             return c.mesh(column(walls), column(leaves), column(paint));
           })
      .def("movers",
           [](const CityMap& c, double t, bool walking) {
             std::vector<Eigen::Vector4d> out;
             for (const Mover& who : c.movers(t, walking)) out.emplace_back(who.at.x(), who.at.y(), who.at.z(), who.heading);
             return rows<4>(out);
           })
      .def("add_street", [](const CityMap& c, RenderMesh& mesh, double t, const Array<std::uint8_t>& paint, const Array<std::uint8_t>& shirts) {
        c.addStreet(mesh, t, column(paint), column(shirts));
      });
}

}  // namespace

void bindRender(py::module_& m) {
  bindCity(m);
  py::class_<RenderMesh>(m, "RenderMesh")
      .def(py::init(&mesh), py::arg("corners"), py::arg("color"), py::arg("label"), py::arg("surface"), py::arg("object"), py::arg("base"), py::arg("bays") = Array<float>())
      .def(py::init<>())
      .def("box",
           [](RenderMesh& mesh, double x, double y, double length, double width, double heading, double low, double high, int label,
              const std::array<std::uint8_t, 3>& color, std::int32_t object) { addBox(mesh, {x, y}, length, width, heading, low, high, static_cast<Label>(label), color, object); })
      .def("__len__", &RenderMesh::size);
  py::class_<RenderScene>(m, "RenderScene")
      .def(py::init([](double side, const Array<float>& heights, const Array<std::uint8_t>& water) {
             return std::make_unique<RenderScene>(side, column(heights), square(heights, "heights"), column(water), square(water, "water"));
           }),
           py::arg("side"), py::arg("heights"), py::arg("water"))
      .def("add", &RenderScene::add)
      .def("ground", &RenderScene::ground)
      .def("set_photo",
           [](RenderScene& s, int tiles, int row, int col, const Array<std::uint8_t>& rgb) {
             if (rgb.ndim() != 3 || rgb.shape(0) != rgb.shape(1) || rgb.shape(2) != 3) throw std::invalid_argument("a photo is square with three channels");
             s.setPhoto(tiles, row, col, static_cast<int>(rgb.shape(0)), rgb.data());
           })
      .def("drop_photo", &RenderScene::dropPhoto)
      .def(
          "render",
          [](const RenderScene& s, const Eigen::Vector3d& eye, const Eigen::Matrix3d& axes, const std::array<double, 4>& lens, std::array<int, 2> size,
             const Eigen::Vector3f& sun, float haze, bool shadows, const RenderMesh* extra, unsigned threads) {
            PinholeCamera c;
            c.eye = eye, c.axes = axes, c.fx = lens[0], c.fy = lens[1], c.cx = lens[2], c.cy = lens[3], c.width = size[0], c.height = size[1];
            Picture p;
            {
              const py::gil_scoped_release release;
              p = s.render(c, {sun, haze, shadows}, extra ? *extra : RenderMesh{}, threads);
            }
            return py::make_tuple(image(std::move(p.rgb), {p.height, p.width, 3}), image(std::move(p.depth), {p.height, p.width}),
                                  image(std::move(p.label), {p.height, p.width}), image(std::move(p.object), {p.height, p.width}));
          },
          py::arg("eye"), py::arg("axes"), py::arg("lens"), py::arg("size"), py::arg("sun"), py::arg("haze") = 12000.0f, py::arg("shadows") = true,
          py::arg("extra") = nullptr, py::arg("threads") = 0);
}
