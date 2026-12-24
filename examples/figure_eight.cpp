// A skill plug-in: fly a figure of eight round two points, a set number of times.
//
//   c++ -std=c++17 -O2 -shared -fPIC -I include -I /usr/include/eigen3 examples/figure_eight.cpp -o figure_eight.so
//   kestrel_sim my.cfg --plugin ./figure_eight.so      with   skill = figure_eight
//                                                             skill_args = 300 0 60 2
//
// The build makes it too (target figure_eight). Like every skill it only asks for motion: the
// behavior tree and the safety monitor decide whether it gets it.
#include <cmath>
#include <memory>
#include <stdexcept>
#include <vector>

#include "kestrel/autonomy_api.hpp"

namespace {

using namespace kestrel;

// args: north and east of the crossing, radius of each loop (m), times round
class FigureEight : public api::Skill {
 public:
  explicit FigureEight(const std::vector<double>& a) {
    if (a.size() != 4 || !(a[2] >= 20.0) || !(a[3] >= 1.0) || !std::isfinite(a[0] + a[1] + a[2] + a[3]))
      throw std::invalid_argument("figure_eight needs: north east radius(>= 20 m) times(>= 1)");
    crossing_ = Vec2(a[0], a[1]), radius_ = a[2], end_ = 2.0 * kPi * a[3];
  }
  std::unique_ptr<api::Skill> clone() const override { return std::make_unique<FigureEight>(*this); }
  api::Request tick(const api::VehicleView& v) override {
    api::Request r;
    // The point to chase moves on along the curve whenever the vehicle comes near it.
    while (at_ < end_ && (point(at_) - v.position.head<2>()).norm() < 0.25 * radius_) at_ += 0.05;
    if (at_ >= end_) {
      r.kind = api::Request::Kind::Done;
      r.status = "figure of eight complete";
      return r;
    }
    r.kind = api::Request::Kind::Goto;
    const Vec2 p = point(at_);
    r.target = Vec3(p.x(), p.y(), -v.altitude);
    r.status = "loop " + std::to_string(1 + static_cast<int>(at_ / kPi));
    return r;
  }

 private:
  // North loop, then south loop, through the crossing in between.
  Vec2 point(double a) const { return crossing_ + radius_ * Vec2(2.0 * std::sin(a), std::sin(2.0 * a)); }
  Vec2 crossing_ = Vec2::Zero();
  double radius_ = 0.0, end_ = 0.0, at_ = 0.0;
};

}  // namespace

KESTREL_PLUGIN(add) {
  add("figure_eight", [](const std::vector<double>& args) { return std::make_unique<FigureEight>(args); });
}
