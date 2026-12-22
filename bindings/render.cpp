// kestrel_py.RenderScene: the software city camera over NumPy arrays.
#include <pybind11/eigen.h>
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <stdexcept>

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

}  // namespace

void bindRender(py::module_& m) {
  py::class_<RenderMesh>(m, "RenderMesh")
      .def(py::init(&mesh), py::arg("corners"), py::arg("color"), py::arg("label"), py::arg("surface"), py::arg("object"), py::arg("base"), py::arg("bays") = Array<float>())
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
