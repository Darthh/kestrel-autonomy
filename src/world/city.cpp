#include "kestrel/city.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <stdexcept>

namespace kestrel {

namespace {

using Eigen::Vector2d;
using Eigen::Vector3d;
using Eigen::Vector3f;
using Color = std::array<std::uint8_t, 3>;

constexpr double kPi = 3.14159265358979323846;
constexpr std::size_t kSamples = 100 * CityMap::kTiles + 1;  // heights on each side of the square
constexpr std::size_t kShore = 400;                          // water cells on each side of a tile
constexpr std::size_t kFine = 103;                           // heights on each side of a tile's file: one more all round

// The next `records` of `each` numbers of a file. Every machine Kestrel runs on is little-endian, as the files are.
template <class T>
std::vector<T> take(std::string_view file, std::size_t& at, std::size_t records, std::size_t each = 1) {
  if (at > file.size() || records > (file.size() - at) / (sizeof(T) * each)) throw std::invalid_argument("incomplete city data");
  std::vector<T> out(records * each);
  if (!out.empty()) std::memcpy(out.data(), file.data() + at, out.size() * sizeof(T));
  at += out.size() * sizeof(T);
  return out;
}

void require(bool ok, const char* what) {
  if (!ok) throw std::invalid_argument(what);
}

// A whole number from an index, below a limit.
std::size_t whole(double v, std::size_t limit) {
  require(v >= 0.0 && v < static_cast<double>(limit), "landmark data does not match its index");
  return static_cast<std::size_t>(v);
}

// Between 0 and a limit, and 0 for NaN, so that it is safe to index with.
double within(double v, double high) { return std::max(0.0, std::min(v, high)); }

std::uint8_t channel(double v) { return static_cast<std::uint8_t>(within(v, 255.0)); }

Color pick(const std::vector<std::uint8_t>& colors, std::size_t i) { return {colors[3 * i], colors[3 * i + 1], colors[3 * i + 2]}; }

Vector3d raise(const Vector2d& p, double z) { return {p.x(), p.y(), z}; }

void addTriangle(RenderMesh& m, const Vector3f& a, const Vector3f& b, const Vector3f& c, Label label, const Color& color,
                 Surface surface = Surface::Plain, std::int32_t object = 0, float base = 0.0f) {
  for (const Vector3f* p : {&a, &b, &c}) m.corners.insert(m.corners.end(), p->data(), p->data() + 3);
  m.color.insert(m.color.end(), color.begin(), color.end());
  m.label.push_back(static_cast<std::uint8_t>(label));
  m.surface.push_back(static_cast<std::uint8_t>(surface));
  m.object.push_back(object);
  m.base.push_back(base);
}

void addQuad(RenderMesh& m, const Vector3d& a, const Vector3d& b, const Vector3d& c, const Vector3d& d, Label label, const Color& color,
             Surface surface = Surface::Plain, std::int32_t object = 0, float base = 0.0f) {
  const Vector3f p = a.cast<float>(), q = b.cast<float>(), r = c.cast<float>(), s = d.cast<float>();
  addTriangle(m, p, q, r, label, color, surface, object, base);
  addTriangle(m, p, r, s, label, color, surface, object, base);
}

// A hipped roof over four corners, its ridge along the long side.
void addHip(RenderMesh& m, std::array<Vector2d, 4> ring, double eave, double rise, Label label, std::int32_t object) {
  if ((ring[1] - ring[0]).norm() < (ring[2] - ring[1]).norm()) std::rotate(ring.begin(), ring.begin() + 1, ring.end());
  const auto& [a, b, c, d] = ring;
  const double inset = std::min(0.5, 0.5 * (c - b).norm() / std::max((b - a).norm(), 1e-6));
  const Vector2d west = (a + d) / 2, east = (b + c) / 2;
  const Vector3f r = raise(west + (east - west) * inset, eave + rise).cast<float>(), s = raise(west + (east - west) * (1 - inset), eave + rise).cast<float>();
  const Vector3f p = raise(a, eave).cast<float>(), q = raise(b, eave).cast<float>(), u = raise(c, eave).cast<float>(), v = raise(d, eave).cast<float>();
  for (const auto& t : {std::array{p, q, s}, {p, s, r}, {q, u, s}, {u, v, r}, {u, r, s}, {v, p, r}})
    addTriangle(m, t[0], t[1], t[2], label, {255, 255, 255}, Surface::Photo, object);
}

// The loops that cars and people follow on the tile round a point (streets.ts reads the same words the same way).
std::vector<StreetLoop> readStreets(const std::vector<std::uint16_t>& words, const Vector2d& middle) {
  std::vector<StreetLoop> loops;
  constexpr const char* kWrong = "street data does not match its index";
  require(!words.empty() && words.size() > 4 * static_cast<std::size_t>(words[0]), kWrong);
  const std::size_t count = words[0];
  std::size_t at = 1 + 4 * count;
  const auto metres = [&](std::size_t i) { return static_cast<double>(static_cast<std::int16_t>(words[i])); };
  for (std::size_t i = 0; i < count; ++i) {
    const std::size_t head = 1 + 4 * i, n = words[head + 1];
    require(n >= 2 && 4 * n <= words.size() - at, kWrong);
    StreetLoop loop{words[head] == 1, words[head + 2], words[head + 3] / 65536.0, {}, {0.0}};
    for (std::size_t k = at; k < at + 4 * n; k += 4)
      loop.points.emplace_back(metres(k) * 0.25 + middle.x(), metres(k + 1) * -0.25 + middle.y(), metres(k + 2) * 0.1);
    for (std::size_t k = 0; k < n; ++k) {
      const std::size_t j = (k + 1) % n;
      const double speed = (words[at + 4 * k + 3] / 10.0 + words[at + 4 * j + 3] / 10.0) / 2;
      const Vector3d step = loop.points[j] - loop.points[k];
      loop.times.push_back(loop.times.back() + std::hypot(step.x(), step.y()) / std::max(0.5, speed));
    }
    require(loop.times.back() > 0.0, kWrong);
    at += 4 * n;
    loops.push_back(std::move(loop));
  }
  require(at == words.size(), kWrong);
  return loops;
}

// Car bodies, then their cabins, which are darker.
void addCars(RenderMesh& m, const std::vector<Mover>& cars, const std::vector<std::uint8_t>& paint, std::int32_t number) {
  for (std::size_t i = 0; i < cars.size(); ++i)
    addBox(m, cars[i].at.head<2>(), 4.6, 1.9, cars[i].heading, cars[i].at.z() + 0.25, cars[i].at.z() + 0.95, Label::Car, pick(paint, i),
           number + static_cast<std::int32_t>(i));
  for (std::size_t i = 0; i < cars.size(); ++i) {
    Color dark = pick(paint, i);
    for (std::uint8_t& v : dark) v = static_cast<std::uint8_t>(v * 0.35);
    addBox(m, cars[i].at.head<2>(), 0.52 * 4.6, 0.88 * 1.9, cars[i].heading, cars[i].at.z() + 0.95, cars[i].at.z() + 1.5, Label::Car, dark,
           number + static_cast<std::int32_t>(i));
  }
}

}  // namespace

CityPart::CityPart(std::string_view file, std::size_t& at, const Counts& counts, const Vector2d& middle, double span) : middle_(middle), span_(span) {
  constexpr const char* kWrong = "city data does not match its index";
  for (std::size_t s = 0; s < kWords.size(); ++s) words_[s] = take<std::uint16_t>(file, at, counts[s], kWords[s]);
  std::size_t ring = 0, point = 0, triangle = 0;
  prisms_.reserve(count(Prisms));
  for (std::size_t i = 0; i < count(Prisms); ++i) {
    const unsigned head = word(Prisms, i, 0);
    const Prism p{head & 0x7fu, word(Prisms, i, 1), ring, point, triangle, height(Prisms, i, 2), height(Prisms, i, 3), ((head >> 8) & 0x7fu) / 10.0,
                  (head >> 15) != 0, (head & 0x80u) != 0};
    require(p.loops > 0 && p.loops <= count(Rings) - ring && p.faces <= count(Triangles) - triangle, kWrong);
    require(p.rise == 0.0 || word(Rings, ring, 0) == 4, kWrong);
    for (; ring < p.ring + p.loops; ++ring) {
      require(word(Rings, ring, 0) >= 3, kWrong);
      point += word(Rings, ring, 0);
    }
    require(point <= count(Points), kWrong);
    for (; triangle < p.triangle + p.faces; ++triangle)
      for (std::size_t k = 0; k < 3; ++k) require(word(Triangles, triangle, k) < point - p.point, kWrong);
    prisms_.push_back(p);
  }
  std::size_t deck = 0;
  for (std::size_t i = 0; i < count(Decks); ++i) deck += word(Decks, i, 0);
  require(ring == count(Rings) && point == count(Points) && triangle == count(Triangles) && deck == count(DeckPoints), kWrong);
}

Vector2d CityPart::place(Section s, std::size_t record) const {
  return {(word(s, record, 0) / 65535.0 - 0.5) * span_ + middle_.x(), (0.5 - word(s, record, 1) / 65535.0) * span_ + middle_.y()};
}

void CityPart::addPrisms(std::vector<Footprint>& out) const {
  for (const Prism& p : prisms_) {
    // The ridge in whole decimetres, so that parts of one height sort as equals.
    Footprint f{{}, {}, p.base, std::round(10 * (p.top + p.rise)) / 10, p.rise};
    std::size_t at = p.point;
    for (std::size_t r = 0; r < p.loops; ++r) {
      std::vector<Vector2d>& ring = r == 0 ? f.ring : f.holes.emplace_back();
      for (const std::size_t end = at + word(Rings, p.ring + r, 0); at < end; ++at) ring.push_back(place(Points, at));
    }
    if (f.top - f.base > 0.2) out.push_back(std::move(f));  // the simulator refuses a part with no height
  }
}

void CityPart::addDecks(std::vector<Footprint>& out) const {
  std::size_t at = 0;
  for (std::size_t i = 0; i < count(Decks); ++i) {
    const std::size_t n = word(Decks, i, 0);
    const double width = word(Decks, i, 1);
    for (std::size_t k = 0; k + 1 < n; k += 3) {
      const std::size_t end = std::min(n - 1, k + 3);
      const Vector2d a = place(DeckPoints, at + k), b = place(DeckPoints, at + end), along = b - a;
      const double length = along.norm();
      if (length < 1.0) continue;
      const Vector2d side = Vector2d(-along.y(), along.x()) / length * width / 2;
      double low = height(DeckPoints, at + k, 2), high = low;
      for (std::size_t j = k + 1; j <= end; ++j) {
        low = std::min(low, height(DeckPoints, at + j, 2));
        high = std::max(high, height(DeckPoints, at + j, 2));
      }
      out.push_back({{a + side, b + side, b - side, a - side}, {}, low - 1.6, high + 0.9, 0.0});  // with parapets
    }
    at += n;
  }
}

CityMap::CityMap(const std::array<int, 2>& size, int column, int row, std::string_view coarse)
    : size_(size[0], size[1]), middle_((column + kTiles / 2.0) * kTile - size[0] / 2.0, size[1] / 2.0 - (row + kTiles / 2.0) * kTile) {
  require(column >= 0 && row >= 0 && size[0] >= (column + kTiles) * kTile && size[1] >= (row + kTiles) * kTile, "the square reaches beyond its area");
  const auto cols = static_cast<std::size_t>(size[0] / 50 + 1), rows = static_cast<std::size_t>(size[1] / 50 + 1);
  std::size_t end = 0;
  const auto z = take<std::int16_t>(coarse, end, rows, cols);
  require(end == coarse.size(), "terrain data does not match its area");
  const auto at = [&](std::size_t r, std::size_t c) { return static_cast<double>(static_cast<float>(z[r * cols + c]) / 10.0f); };
  heights_.reserve(kSamples * kSamples);
  for (std::size_t i = 0; i < kSamples; ++i) {
    const double y = std::min(row * 20 + static_cast<double>(i) / 5, static_cast<double>(rows) - 1.001);
    const auto r = static_cast<std::size_t>(y);
    const double v = y - static_cast<double>(r);
    for (std::size_t j = 0; j < kSamples; ++j) {
      const double x = std::min(column * 20 + static_cast<double>(j) / 5, static_cast<double>(cols) - 1.001);
      const auto c = static_cast<std::size_t>(x);
      const double u = x - static_cast<double>(c);
      heights_.push_back(static_cast<float>((1 - v) * ((1 - u) * at(r, c) + u * at(r, c + 1)) + v * ((1 - u) * at(r + 1, c) + u * at(r + 1, c + 1))));
    }
  }
  water_.assign(kTiles * kShore * kTiles * kShore, 255);
}

void CityMap::readDistricts(std::string_view file) {
  constexpr std::size_t kHead = 2 + CityPart::kWords.size();
  std::size_t at = 0;
  const std::size_t count = take<std::uint32_t>(file, at, 1)[0];
  const auto heads = take<std::uint32_t>(file, at, count, kHead);
  std::vector<CityPart> found;
  for (std::size_t i = 0; i < count; ++i) {
    const std::uint32_t* head = &heads[i * kHead];
    CityPart::Counts counts{};
    std::copy_n(head + 2, counts.size(), counts.begin());
    const Vector2d middle = Vector2d((head[0] + 0.5) * 2 * kTile - size_.x() / 2, size_.y() / 2 - (head[1] + 0.5) * 2 * kTile) - middle_;
    CityPart part(file, at, counts, middle, 4 * kTile);
    if (middle.cwiseAbs().maxCoeff() < kSide / 2 + 2 * kTile) found.push_back(std::move(part));
  }
  require(at == file.size(), "city data does not match its index");
  parts_.insert(parts_.end(), found.begin(), found.end());
}

void CityMap::readTile(int row, int column, std::string_view file) {
  require(row >= 0 && column >= 0 && row < kTiles && column < kTiles, "the square has no such tile");
  CityPart::Counts counts{};
  std::size_t at = 0;
  const auto head = take<std::uint32_t>(file, at, counts.size() + 3);
  std::copy_n(head.begin(), counts.size(), counts.begin());
  const Vector2d middle((column + 0.5) * kTile - kSide / 2, kSide / 2 - (row + 0.5) * kTile);
  CityPart part(file, at, counts, middle, 2 * kTile);
  const auto streets = take<std::uint16_t>(file, at, head[counts.size()]);
  require(head[counts.size() + 1] == kFine && head[counts.size() + 2] == kShore, "a tile's ground has another size");
  const auto steps = take<std::int16_t>(file, at, kFine, kFine);
  const auto shore = take<std::uint8_t>(file, at, kShore, kShore);
  require(at == file.size(), "city data does not match its index");
  const std::vector<StreetLoop> loops = readStreets(streets, middle);
  loops_.insert(loops_.end(), loops.begin(), loops.end());
  parts_.push_back(std::move(part));
  // Each height is kept as the step from the one before it, and a row's first from the row above.
  const auto r0 = static_cast<std::size_t>(row), c0 = static_cast<std::size_t>(column);
  int first = 0;
  for (std::size_t r = 0; r < kFine; ++r) {
    int z = first += steps[r * kFine];
    for (std::size_t c = 1; c + 1 < kFine; ++c) {
      z += steps[r * kFine + c];
      if (r > 0 && r + 1 < kFine) heights_[(100 * r0 + r - 1) * kSamples + 100 * c0 + c - 1] = static_cast<float>(z / 10.0);
    }
  }
  for (std::size_t r = 0; r < kShore; ++r)
    std::copy_n(&shore[r * kShore], kShore, &water_[((r0 * kShore + r) * kTiles + c0) * kShore]);
}

void CityMap::readLandmarks(std::string_view file, double step, const std::vector<std::vector<double>>& materials, const std::vector<LandmarkModel>& models) {
  require(step > 0.0, "landmark data does not match its index");
  materials_.clear();
  marks_.clear();
  for (const auto& row : materials) {
    require(row.size() >= 4, "landmark data does not match its index");
    const auto at = [&row](std::size_t k) { return k < row.size() ? row[k] : 0.0; };
    // Curtain walls (2) and windows (3) have their own bays and floors; 5 shows the aerial photo, as roofs do.
    const bool wall = at(3) == 2 || at(3) == 3;
    Material m{{channel(at(0)), channel(at(1)), channel(at(2))}, at(3) == 5 ? Surface::Photo : wall ? Surface::Facade : Surface::Plain, {}};
    for (std::size_t k = 0; wall && k < 4; ++k) m.bays[k] = static_cast<float>(at(4 + k));
    materials_.push_back(m);
  }
  std::size_t end = 0;
  const auto words = take<std::int16_t>(file, end, file.size() / 2);
  std::size_t at = 0;
  const auto size = [&](const std::vector<LandmarkModel::Run>& runs) {
    std::size_t n = 0;
    for (const auto& run : runs) n += whole(run[0], words.size() + 1);
    return n;
  };
  for (const LandmarkModel& model : models) {
    Mark mark{model.label, {}};
    const bool here = (model.middle.head<2>() - middle_).cwiseAbs().maxCoeff() <= kSide / 2 + 500;
    // Adds the quads of some runs, whose words start at `from`, turned, scaled and moved to their place.
    const auto add = [&](const std::vector<LandmarkModel::Run>& runs, std::size_t from, double turn, double scale, const Vector3d& to) {
      const double c = scale * std::cos(turn), s = scale * std::sin(turn);
      const std::size_t n = size(runs);
      std::size_t q = 0;
      for (const auto& run : runs) {
        const std::size_t material = whole(run[1], materials_.size());
        for (const std::size_t stop = q + whole(run[0], n + 1); q < stop; ++q) {
          std::array<Vector3d, 4> p;
          for (std::size_t k = 0; k < 4; ++k) {
            Vector3d v;
            for (std::size_t axis = 0; axis < 3; ++axis)
              v[static_cast<Eigen::Index>(axis)] = (words[from + axis * n + q] + (k == 0 ? 0 : words[from + (3 * k + axis) * n + q])) / step;
            p[k] = Vector3d(v.x() * c - v.y() * s, v.x() * s + v.y() * c, v.z() * scale) + to + model.middle - raise(middle_, 0.0);
          }
          mark.quads.push_back({{p[0].cast<float>(), p[1].cast<float>(), p[2].cast<float>(), p[3].cast<float>()}, p[2] == p[3], material,
                                static_cast<float>(run[3] * scale + to.z() + model.middle.z())});
        }
      }
    };
    // Thirteen words a quad: the first corner, the steps to the other three, and where along its wall it starts.
    const auto claim = [&](const std::vector<LandmarkModel::Run>& runs) {
      const std::size_t from = at, n = size(runs);
      require(n <= (words.size() - at) / 13, "incomplete landmark data");
      at += 13 * n;
      return from;
    };
    const std::size_t own = claim(model.runs);
    std::vector<std::size_t> starts;
    starts.reserve(model.parts.size());
    for (const auto& runs : model.parts) starts.push_back(claim(runs));
    if (!here) continue;
    add(model.runs, own, 0.0, 1.0, Vector3d::Zero());
    for (const auto& [part, x, y, z, turn, scale] : model.placed) {
      const std::size_t k = whole(part, model.parts.size());
      add(model.parts[k], starts[k], turn * (kPi / 180), scale, {x, y, z});
    }
    marks_.push_back(std::move(mark));
  }
  require(at == words.size() && end == file.size(), "landmark data does not match its index");
}

double CityMap::ground(double x, double y) const {
  constexpr double n = kSamples - 1;
  const double c = within((x / kSide + 0.5) * n, n - 1e-6), r = within((0.5 - y / kSide) * n, n - 1e-6);
  const auto c0 = static_cast<std::size_t>(c), r0 = static_cast<std::size_t>(r);
  const double u = c - static_cast<double>(c0), v = r - static_cast<double>(r0);
  const float* z = &heights_[r0 * kSamples + c0];
  return (1 - v) * ((1 - u) * z[0] + u * z[1]) + v * ((1 - u) * z[kSamples] + u * z[kSamples + 1]);
}

bool CityMap::isWater(double x, double y) const {
  constexpr double n = kTiles * kShore;
  const auto c = static_cast<std::size_t>(within((x / kSide + 0.5) * n, n - 1)), r = static_cast<std::size_t>(within((0.5 - y / kSide) * n, n - 1));
  return water_[r * kTiles * kShore + c] > 127;
}

std::vector<Footprint> CityMap::footprints() const {
  std::vector<Footprint> out;
  for (const CityPart& part : parts_) part.addPrisms(out);
  for (const CityPart& part : parts_) part.addDecks(out);
  const auto outside = [](const Footprint& f) { return std::none_of(f.ring.begin(), f.ring.end(), [](const Vector2d& p) { return p.cwiseAbs().maxCoeff() < kSide / 2; }); };
  out.erase(std::remove_if(out.begin(), out.end(), outside), out.end());
  return out;
}

std::size_t CityMap::count(CityPart::Section s) const {
  std::size_t n = 0;
  for (const CityPart& part : parts_) n += part.count(s);
  return n;
}
std::size_t CityMap::buildings() const { return count(CityPart::Prisms); }

RenderMesh CityMap::mesh(const std::vector<std::uint8_t>& walls, const std::vector<double>& leaves, const std::vector<std::uint8_t>& paint) const {
  require(walls.size() == 3 * buildings() && leaves.size() == 7 * trees() && paint.size() == 3 * cars(), "the looks do not match the city");
  RenderMesh mesh;
  addBuildings(mesh, walls);
  addDecks(mesh);
  std::int32_t number = static_cast<std::int32_t>(buildings()) + 1;
  addLandmarks(mesh, number);
  number += static_cast<std::int32_t>(marks_.size());
  addTrees(mesh, leaves, number);
  number += static_cast<std::int32_t>(trees());
  std::vector<Mover> parked;
  parked.reserve(cars());
  for (const CityPart& part : parts_)
    for (std::size_t i = 0; i < part.count(CityPart::Cars); ++i)  // headings from the east, anticlockwise
      parked.push_back({raise(part.place(CityPart::Cars, i), part.height(CityPart::Cars, i, 2)), kPi / 2 - part.word(CityPart::Cars, i, 3) / 65536.0 * 2 * kPi});
  addCars(mesh, parked, paint, number);
  mesh.bays.resize(4 * mesh.size());
  return mesh;
}

// Walls first, then flat roofs, then hipped ones: where two share a plane, the camera keeps the first.
void CityMap::addBuildings(RenderMesh& mesh, const std::vector<std::uint8_t>& walls) const {
  const auto each = [this](const auto& draw) {
    std::size_t i = 0;
    for (const CityPart& part : parts_)
      for (const CityPart::Prism& p : part.prisms()) {
        if (!p.stand_in) draw(part, p, i);
        ++i;
      }
  };
  std::vector<Label> labels(buildings(), Label::Building);
  each([&](const CityPart& part, const CityPart::Prism& p, std::size_t i) {
    // A flat roof above two storeys has a parapet.
    const double edge = p.top + (!p.plain && p.rise == 0.0 && p.top - p.base > 6.5 ? 0.9 : 0.0);
    std::size_t end = p.point;
    for (std::size_t r = 0; r < p.loops; ++r) end += part.word(CityPart::Rings, p.ring + r, 0);
    std::vector<Vector2d> corners;
    corners.reserve(end - p.point);
    for (std::size_t k = p.point; k < end; ++k) corners.push_back(part.place(CityPart::Points, k));
    if (p.plain) {
      Vector2d middle = Vector2d::Zero();
      for (const Vector2d& c : corners) middle += c;
      middle /= static_cast<double>(corners.size());
      if (isWater(middle.x(), middle.y())) labels[i] = Label::Boat;
    }
    const Color color = p.plain ? Color{214, 214, 210} : pick(walls, i);
    std::size_t first = 0;
    for (std::size_t r = 0; r < p.loops; ++r) {
      const std::size_t n = part.word(CityPart::Rings, p.ring + r, 0);
      for (std::size_t k = 0; k < n; ++k) {
        const Vector2d &a = corners[first + k], &b = corners[first + (k + 1) % n];
        addQuad(mesh, raise(a, p.base), raise(b, p.base), raise(b, edge), raise(a, edge), labels[i], color, p.plain ? Surface::Plain : Surface::Facade,
                static_cast<std::int32_t>(i) + 1, static_cast<float>(p.base));
      }
      first += n;
    }
  });
  each([&](const CityPart& part, const CityPart::Prism& p, std::size_t i) {
    const bool tall = p.top - p.base > 25;  // tall towers lean in the photos, so their roofs are plain
    for (std::size_t t = p.triangle; t < p.triangle + p.faces; ++t) {
      std::array<Vector3f, 3> v;
      for (std::size_t k = 0; k < 3; ++k) v[k] = raise(part.place(CityPart::Points, p.point + part.word(CityPart::Triangles, t, k)), p.top).cast<float>();
      addTriangle(mesh, v[0], v[1], v[2], labels[i], tall ? Color{150, 148, 144} : Color{255, 255, 255}, tall ? Surface::Plain : Surface::Photo,
                  static_cast<std::int32_t>(i) + 1);
    }
  });
  each([&](const CityPart& part, const CityPart::Prism& p, std::size_t i) {
    if (p.rise == 0.0) return;
    std::array<Vector2d, 4> ring;
    for (std::size_t k = 0; k < 4; ++k) ring[k] = part.place(CityPart::Points, p.point + k);
    addHip(mesh, ring, p.top, p.rise, labels[i], static_cast<std::int32_t>(i) + 1);
  });
}

void CityMap::addDecks(RenderMesh& mesh) const {
  // The road, the underside, and two sides up to the parapets: which edges of the deck, and how far from its height.
  struct Sheet {
    bool a, b;  // on the left
    double low, high;
    Color color;
  };
  constexpr Color kConcrete{168, 166, 160};
  constexpr std::array<Sheet, 4> kSheets = {{{true, false, 0.0, 0.0, {92, 92, 94}}, {true, false, -1.6, -1.6, kConcrete}, {true, true, -1.6, 0.9, kConcrete},
                                             {false, false, -1.6, 0.9, kConcrete}}};
  for (const CityPart& part : parts_) {
    std::size_t at = 0;
    for (std::size_t i = 0; i < part.count(CityPart::Decks); at += part.word(CityPart::Decks, i, 0), ++i) {
      const std::size_t n = part.word(CityPart::Decks, i, 0);
      const double width = part.word(CityPart::Decks, i, 1);
      if (n < 2) continue;
      std::vector<Vector2d> line, left, right;
      for (std::size_t k = 0; k < n; ++k) line.push_back(part.place(CityPart::DeckPoints, at + k));
      for (std::size_t k = 0; k < n; ++k) {
        Vector2d step = line[std::min(n - 1, k + 1)] - line[k == 0 ? 0 : k - 1];
        if (k > 0 && k + 1 < n) step /= 2;
        step /= std::max(step.norm(), 1e-6);
        const Vector2d side = Vector2d(-step.y(), step.x()) * width / 2;
        left.push_back(line[k] + side);
        right.push_back(line[k] - side);
      }
      for (const Sheet& s : kSheets) {
        const std::vector<Vector2d>&a = s.a ? left : right, &b = s.b ? left : right;
        for (std::size_t k = 0; k + 1 < n; ++k) {
          const double z = part.height(CityPart::DeckPoints, at + k, 2), next = part.height(CityPart::DeckPoints, at + k + 1, 2);
          addQuad(mesh, raise(a[k], z + s.low), raise(a[k + 1], next + s.low), raise(b[k + 1], next + s.high), raise(b[k], z + s.high), Label::Bridge, s.color);
        }
      }
    }
  }
}

void CityMap::addLandmarks(RenderMesh& mesh, std::int32_t number) const {
  mesh.bays.resize(4 * mesh.size());
  for (const Mark& mark : marks_) {
    for (const std::size_t b : {1u, 2u})
      for (const Quad& q : mark.quads) {
        if (b == 2 && q.triangle) continue;
        const Material& m = materials_[q.material];
        addTriangle(mesh, q.corners[0], q.corners[b], q.corners[b + 1], mark.label, m.color, m.surface, number, q.foot);
        mesh.bays.insert(mesh.bays.end(), m.bays.begin(), m.bays.end());
      }
    ++number;
  }
}

// Crowns of six sides that meet at the top and above the trunk, then the trunks.
void CityMap::addTrees(RenderMesh& mesh, const std::vector<double>& leaves, std::int32_t number) const {
  struct Trunk {
    Vector2d spot;
    double low, high;
  };
  std::vector<Trunk> trunks;
  trunks.reserve(trees());
  for (const CityPart& part : parts_)
    for (std::size_t k = 0; k < part.count(CityPart::Trees); ++k) {
      const Vector2d spot = part.place(CityPart::Trees, k);
      const double tall = part.word(CityPart::Trees, k, 2) / 10.0, wide = part.word(CityPart::Trees, k, 3) / 10.0, floor = ground(spot.x(), spot.y());
      const bool palm = tall > 8 && wide < 2.6;
      const double foot = palm ? tall - 1.6 : 0.22 * tall, middle = palm ? tall - 0.8 : 0.6 * tall, r = palm ? std::max(wide, 1.9) * 1.25 : wide;
      const double* look = &leaves[7 * trunks.size()];
      const std::int32_t object = number + static_cast<std::int32_t>(trunks.size());
      trunks.push_back({spot, floor, floor + foot + 0.3});
      std::array<Vector3f, 6> rim;
      for (std::size_t s = 0; s < 6; ++s) {
        const double turn = static_cast<double>(s) * kPi / 3;
        rim[s] = raise(spot + Vector2d(std::cos(turn), std::sin(turn)) * (r * (0.8 + 0.4 * look[s])), floor + middle).cast<float>();
      }
      const Vector3f crown = raise(spot, floor + tall).cast<float>(), under = raise(spot, floor + foot).cast<float>();
      Color green = palm ? Color{92, 104, 56} : Color{66, 84, 46};
      for (std::uint8_t& v : green) v = channel(v * (0.8 + 0.45 * look[6]));
      for (std::size_t s = 0; s < 6; ++s) addTriangle(mesh, rim[s], rim[(s + 1) % 6], crown, Label::Tree, green, Surface::Leaves, object);
      for (std::size_t s = 0; s < 6; ++s) addTriangle(mesh, rim[(s + 1) % 6], rim[s], under, Label::Tree, green, Surface::Leaves, object);
    }
  for (std::size_t i = 0; i < trunks.size(); ++i)
    addBox(mesh, trunks[i].spot, 0.5, 0.5, 0.0, trunks[i].low, trunks[i].high, Label::Tree, {84, 72, 54}, number + static_cast<std::int32_t>(i));
}

std::vector<Mover> CityMap::movers(double t, bool walking) const {
  require(std::isfinite(t), "the time must be finite");
  std::vector<Mover> out;
  for (const StreetLoop& loop : loops_) {
    if (loop.walking != walking) continue;
    const std::size_t n = loop.points.size();
    const double round = loop.times.back();
    for (int m = 0; m < loop.movers; ++m) {
      const double share = t / round + loop.phase + static_cast<double>(m) / loop.movers, when = (share - std::floor(share)) * round;
      const auto after = static_cast<std::size_t>(std::upper_bound(loop.times.begin(), loop.times.end(), when) - loop.times.begin());
      const std::size_t k = std::min(after - 1, n - 1);  // the first time is 0, so one always comes before
      const Vector3d &a = loop.points[k], &b = loop.points[(k + 1) % n];
      out.push_back({a + (b - a) * ((when - loop.times[k]) / std::max(1e-6, loop.times[k + 1] - loop.times[k])), std::atan2(b.x() - a.x(), b.y() - a.y())});
    }
  }
  return out;
}

void CityMap::addStreet(RenderMesh& mesh, double t, const std::vector<std::uint8_t>& paint, const std::vector<std::uint8_t>& shirts) const {
  const std::vector<Mover> driving = movers(t, false), walking = movers(t, true);
  require(paint.size() == 3 * driving.size() && shirts.size() == 3 * walking.size(), "the looks do not match the street");
  addCars(mesh, driving, paint, 1'000'000);
  struct Piece {
    double deep, wide, low, high;
  };
  constexpr std::array<Piece, 3> kBody = {{{0.28, 0.36, 0.0, 0.85}, {0.26, 0.48, 0.85, 1.45}, {0.2, 0.18, 1.48, 1.74}}};  // legs, trunk, head
  for (std::size_t k = 0; k < kBody.size(); ++k)
    for (std::size_t i = 0; i < walking.size(); ++i) {
      const Mover& who = walking[i];
      addBox(mesh, who.at.head<2>(), kBody[k].deep, kBody[k].wide, who.heading, who.at.z() + kBody[k].low, who.at.z() + kBody[k].high, Label::Person,
             k == 0 ? Color{48, 54, 74} : k == 1 ? pick(shirts, i) : Color{176, 134, 108}, 2'000'000 + static_cast<std::int32_t>(i));
    }
}

void addBox(RenderMesh& mesh, const Vector2d& middle, double length, double width, double heading, double low, double high, Label label,
            const Color& color, std::int32_t object) {
  const Vector2d ahead = Vector2d(std::sin(heading), std::cos(heading)) * (length / 2), aside = Vector2d(std::cos(heading), -std::sin(heading)) * (width / 2);
  const std::array<Vector2d, 4> flat = {middle - ahead - aside, middle - ahead + aside, middle + ahead + aside, middle + ahead - aside};
  for (std::size_t k = 0; k < 4; ++k) {
    const Vector2d &a = flat[k], &b = flat[(k + 1) % 4];
    addQuad(mesh, raise(a, low), raise(b, low), raise(b, high), raise(a, high), label, color, Surface::Plain, object);
  }
  addQuad(mesh, raise(flat[0], high), raise(flat[1], high), raise(flat[2], high), raise(flat[3], high), label, color, Surface::Plain, object);
}

}  // namespace kestrel
