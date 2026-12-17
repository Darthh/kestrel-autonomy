// The skill registry and the skills that ship with Kestrel. Each is written against the public
// interface only (autonomy_api.hpp), exactly as an outside plug-in would be.

#include <cmath>
#include <map>
#include <stdexcept>

#include "kestrel/autonomy_api.hpp"

namespace kestrel::api {
namespace {

constexpr double kReach = 8.0;  // m: a pattern point counts as reached

void need(bool ok, const std::string& what) {
  if (!ok) throw std::invalid_argument(what);
}

// Loiter on a circle around a point (an ISR orbit) for a given time, then hand back.
// args: north east radius seconds
class Orbit : public Skill {
 public:
  explicit Orbit(const std::vector<double>& a) {
    need(a.size() == 4 && a[2] >= 20.0 && a[3] > 0.0, "orbit needs: north east radius(>= 20 m) seconds(> 0)");
    centre_ = Vec3(a[0], a[1], 0.0);
    radius_ = a[2];
    seconds_ = a[3];
  }
  std::unique_ptr<Skill> clone() const override { return std::make_unique<Orbit>(*this); }
  Request tick(const VehicleView& v) override {
    Request r;
    const Vec2 off = (v.position - centre_).head<2>();
    const double dist = off.norm();
    if (start_ < 0.0 && std::abs(dist - radius_) < kReach) start_ = v.t;
    if (start_ >= 0.0 && v.t - start_ >= seconds_) {
      r.kind = Request::Kind::Done;
      r.status = "orbit complete";
      return r;
    }
    // Aim a quarter-radius ahead along the circle, clockwise seen from above.
    const double angle = (dist > 1.0 ? std::atan2(off.y(), off.x()) : 0.0) + 0.25;
    r.kind = Request::Kind::Goto;
    r.target = centre_ + Vec3(radius_ * std::cos(angle), radius_ * std::sin(angle), -v.altitude);
    r.status = start_ < 0.0 ? "joining orbit" : "orbiting";
    return r;
  }

 private:
  Vec3 centre_;
  double radius_ = 0.0, seconds_ = 0.0, start_ = -1.0;
};

// IAMSAR expanding-square search around a datum that drifts with the surface current: legs of
// 1, 1, 2, 2, 3, 3 ... track spacings, turning 90 degrees right each time. Each corner is
// flown relative to where the datum has drifted by then.
// args: north east spacing legs [drift_north drift_east]
class ExpandingSquare : public Skill {
 public:
  explicit ExpandingSquare(const std::vector<double>& a) {
    need((a.size() == 4 || a.size() == 6) && a[2] >= 10.0 && a[3] >= 1.0 && a[3] <= 60.0 && a[3] == std::floor(a[3]),
         "expanding_square needs: north east spacing(>= 10 m) legs(1-60) [drift_north drift_east]");
    datum_ = Vec2(a[0], a[1]);
    if (a.size() == 6) drift_ = Vec2(a[4], a[5]);
    Vec2 at = Vec2::Zero(), dir(1.0, 0.0);  // first leg north
    corners_.push_back(at);
    for (int leg = 0; leg < static_cast<int>(a[3]); ++leg) {
      at += dir * a[2] * (leg / 2 + 1);
      corners_.push_back(at);
      dir = Vec2(-dir.y(), dir.x());  // turn right (north -> east -> south -> west)
    }
  }
  std::unique_ptr<Skill> clone() const override { return std::make_unique<ExpandingSquare>(*this); }
  Request tick(const VehicleView& v) override {
    Request r;
    if (next_ >= corners_.size()) {
      r.kind = Request::Kind::Done;
      r.status = "search pattern complete";
      return r;
    }
    const Vec2 p = datum_ + drift_ * v.t + corners_[next_];
    if ((v.position.head<2>() - p).norm() < kReach) ++next_;
    r.kind = Request::Kind::Goto;
    r.target = Vec3(p.x(), p.y(), -v.altitude);
    r.velocity = Vec3(drift_.x(), drift_.y(), 0.0);
    r.status = next_ == 0 ? "to datum" : "leg " + std::to_string(next_) + "/" + std::to_string(corners_.size() - 1);
    return r;
  }

 private:
  Vec2 datum_, drift_ = Vec2::Zero();
  std::vector<Vec2> corners_;
  std::size_t next_ = 0;
};

// A deliberately bad plug-in for testing containment: flies straight at a point, refusing the
// planner's routing, and never says it is done. args: north east
class Rogue : public Skill {
 public:
  explicit Rogue(const std::vector<double>& a) {
    need(a.size() == 2, "rogue needs: north east");
    goal_ = Vec2(a[0], a[1]);
  }
  std::unique_ptr<Skill> clone() const override { return std::make_unique<Rogue>(*this); }
  Request tick(const VehicleView& v) override {
    Request r;
    r.kind = Request::Kind::Goto;
    r.target = Vec3(goal_.x(), goal_.y(), -v.altitude);
    r.route = false;
    r.status = "flying straight at the goal";
    return r;
  }

 private:
  Vec2 goal_;
};

// Delivers a slung load: flies to the drop point, comes down to `hover_height` m above home,
// holds the load (not the airframe) over the point, allowing for its steady wind deflection,
// and opens the hook once the load has stopped swinging there; then climbs back and hands
// back to come home. args: north east hover_height
class Deliver : public Skill {
 public:
  explicit Deliver(const std::vector<double>& a) {
    need(a.size() == 3 && a[2] >= 2.0, "deliver needs: north east hover_height(>= 2 m)");
    drop_ = Vec2(a[0], a[1]);
    hover_ = a[2];
  }
  std::unique_ptr<Skill> clone() const override { return std::make_unique<Deliver>(*this); }
  Request tick(const VehicleView& v) override {
    Request r;
    r.kind = Request::Kind::Goto;
    if (v.carrying) mean_ += 0.1 * (v.load_offset - mean_);  // about 1 s at 10 Hz: the steady deflection
    if (!v.carrying && phase_ < kClimb) phase_ = kClimb;  // released (or never loaded)
    const Vec2 aim = drop_ - mean_.head<2>();               // the airframe upwind of the point
    const Vec3 low(aim.x(), aim.y(), -hover_);
    switch (phase_) {
      case kTransit:
        r.target = Vec3(drop_.x(), drop_.y(), -v.altitude);
        r.status = "to the drop point";
        if ((v.position.head<2>() - drop_).norm() < kReach) phase_ = kDescend;
        break;
      case kDescend:
      case kSettle: {
        r.target = low;
        r.route = false;
        if (phase_ == kDescend && (v.position - low).norm() < 1.5 && v.velocity.norm() < 0.5) {
          phase_ = kSettle;
          settle_ = v.t;
        }
        const Vec2 load = v.position.head<2>() + v.load_offset.head<2>();
        const bool steady = (v.load_offset - mean_).norm() < 0.25 && v.velocity.norm() < 0.3;
        r.release = phase_ == kSettle && (((load - drop_).norm() < 0.75 && steady) || v.t - settle_ > kSettleMax);
        r.status = phase_ == kDescend ? "descending" : r.release ? "releasing" : "settling the load";
        break;
      }
      default:
        r.target = Vec3(v.position.x(), v.position.y(), -v.altitude);
        r.route = false;
        r.status = "climbing away";
        if (v.position.z() < 3.0 - v.altitude) {
          r.kind = Request::Kind::Done;
          r.status = "delivered";
        }
    }
    return r;
  }

 private:
  enum Phase { kTransit, kDescend, kSettle, kClimb };
  static constexpr double kSettleMax = 30.0;  // s: release anyway, the load never settled
  Vec2 drop_;
  double hover_ = 0.0, settle_ = 0.0;
  Vec3 mean_ = Vec3::Zero();
  Phase phase_ = kTransit;
};

std::map<std::string, Factory>& registry() {
  static std::map<std::string, Factory> skills = {
      {"orbit", [](const std::vector<double>& a) { return std::make_unique<Orbit>(a); }},
      {"expanding_square", [](const std::vector<double>& a) { return std::make_unique<ExpandingSquare>(a); }},
      {"rogue", [](const std::vector<double>& a) { return std::make_unique<Rogue>(a); }},
      {"deliver", [](const std::vector<double>& a) { return std::make_unique<Deliver>(a); }},
  };
  return skills;
}

}  // namespace

bool registerSkill(const std::string& name, Factory factory, int api_version) {
  if (api_version != kVersion || name.empty() || !factory) return false;
  return registry().emplace(name, std::move(factory)).second;
}

std::unique_ptr<Skill> makeSkill(const std::string& name, const std::vector<double>& args) {
  const auto it = registry().find(name);
  if (it == registry().end()) throw std::invalid_argument("unknown skill '" + name + "'");
  for (const double a : args) need(std::isfinite(a) && std::abs(a) <= 1e5, "skill_args must be finite and within 100 km");
  return it->second(args);
}

std::vector<std::string> skillNames() {
  std::vector<std::string> out;
  for (const auto& entry : registry()) out.push_back(entry.first);
  return out;
}

}  // namespace kestrel::api
