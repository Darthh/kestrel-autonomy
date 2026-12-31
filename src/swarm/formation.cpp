#include "kestrel/formation.hpp"

#include <algorithm>
#include <cmath>

namespace kestrel {
namespace {

constexpr double kNear = 4.0;       // m from its place that costs the team no speed
constexpr double kFar = 15.0;       // m at which the reference waits for it
constexpr double kPull = 0.6;       // 1/s, from the distance to its place to velocity
constexpr double kAgree = 0.3;      // 1/s, from the others' progress to its own
constexpr double kCatchUp = 5.0;    // m/s at most on top of the reference's own motion

}  // namespace

Vec2 formationSlot(const FormationSpec& spec, int slot, int count) {
  const auto raw = [&](int i) {
    const int rank = (i + 1) / 2, side = i % 2 == 1 ? 1 : -1;  // 0, then right, left, right, ...
    if (spec.shape == "column") return Vec2(-i * spec.spacing, 0.0);
    if (spec.shape == "line") return Vec2(0.0, side * rank * spec.spacing);
    if (spec.shape == "circle") {
      if (count < 2) return Vec2(0.0, 0.0);
      const double radius = 0.5 * spec.spacing / std::sin(kPi / count), angle = 2.0 * kPi * i / count;
      return Vec2(radius * std::cos(angle), radius * std::sin(angle));
    }
    const double back = spec.spacing * std::sqrt(0.5);  // wedge: arms swept back 45 degrees
    return Vec2(-rank * back, side * rank * back);
  };
  Vec2 middle = Vec2::Zero();
  for (int i = 0; i < count; ++i) middle += raw(i) / count;
  return raw(slot) - middle;
}

FormationPilot::FormationPilot(int id, int team, FormationSpec spec) : spec_(std::move(spec)), id_(id), heard_(static_cast<std::size_t>(team)) {
  along_.push_back(0.0);
  for (std::size_t i = 1; i < spec_.route.size(); ++i) along_.push_back(along_.back() + (spec_.route[i] - spec_.route[i - 1]).norm());
  length_ = along_.back();
  // The outermost drone flies further round a corner: swing the shape over enough road that it can.
  double reach = 0.0;
  for (int i = 0; i < team; ++i) reach = std::max<double>(reach, formationSlot(spec_, i, team).norm());
  swing_ = std::max(20.0, 2.0 * reach);
}

Vec2 FormationPilot::at(double s) const {
  std::size_t leg = 1;
  while (leg + 1 < along_.size() && s > along_[leg]) ++leg;
  const Vec2 &a = spec_.route[leg - 1], &b = spec_.route[leg];
  return a + (b - a) * (std::clamp(s - along_[leg - 1], 0.0, along_[leg] - along_[leg - 1]) / (along_[leg] - along_[leg - 1]));
}

double FormationPilot::heading(double s) const {
  const auto course = [&](std::size_t leg) {
    const Vec2 d = spec_.route[leg] - spec_.route[leg - 1];
    return static_cast<double>(std::atan2(d.y(), d.x()));
  };
  std::size_t leg = 1;
  while (leg + 1 < along_.size() && s > along_[leg]) ++leg;
  const auto swung = [&](std::size_t corner, double from, double to) {  // half before the corner, half after
    const double half = 0.5 * std::min({swing_, along_[corner] - along_[corner - 1], along_[corner + 1] - along_[corner]});
    const double x = std::clamp((s - along_[corner] + half) / (2.0 * half), 0.0, 1.0);
    return from + wrapPi(to - from) * x * x * (3.0 - 2.0 * x);
  };
  if (leg > 1 && s < 0.5 * (along_[leg - 1] + along_[leg])) return swung(leg - 1, course(leg - 1), course(leg));
  if (leg + 1 < along_.size()) return swung(leg, course(leg), course(leg + 1));
  return course(leg);
}

void FormationPilot::hear(const Message& m) {
  Message& last = heard_[static_cast<std::size_t>(m.from)];
  if (m.t >= last.t) last = m;
}

Vec2 FormationPilot::fly(double t, double dt, const Vec2& at_now, bool here) {
  here_ = here;
  std::vector<int> team;  // everyone counted, in order
  double worst = behind_, ahead = 0.0;
  int others = 0;
  bool all_here = true;
  for (std::size_t j = 0; j < heard_.size(); ++j) {
    const int id = static_cast<int>(j);
    if (id == id_) {
      team.push_back(id);
      continue;
    }
    const Message& m = heard_[j];
    if (!counts(m, t)) {
      if (progress_ <= 0.0 && t - m.t <= kSilent) all_here = false;  // on its way up: wait for it at the start
      continue;
    }
    team.push_back(id);
    worst = std::max(worst, m.behind);
    // Where its reference is by now, if it has kept going.
    ahead += m.progress - progress_;
    ++others;
  }
  // Everyone keeps the place of their number. Whoever has a number too high for a smaller team fills a gap, so
  // that as few as possible move, and nobody has to cross the others. All who hear the same agree on it.
  count_ = static_cast<int>(team.size());
  slot_ = id_;
  if (id_ >= count_) {
    std::vector<int> gaps;
    for (int i = 0; i < count_; ++i) {
      if (std::find(team.begin(), team.end(), i) == team.end()) gaps.push_back(i);
    }
    const auto first = std::find_if(team.begin(), team.end(), [&](int id) { return id >= count_; });
    slot_ = gaps[static_cast<std::size_t>(std::find(first, team.end(), id_) - first)];
  }
  const auto placeAt = [&](double s) {
    const double h = heading(s);
    const Vec2 slot = formationSlot(spec_, slot_, count_);
    return Vec2(at(s) + Vec2(std::cos(h) * slot.x() - std::sin(h) * slot.y(), std::sin(h) * slot.x() + std::cos(h) * slot.y()));
  };
  const Vec2 before = placeAt(progress_);
  behind_ = (before - at_now).norm();
  if (!here) {
    slot_ = -1;
    return Vec2::Zero();
  }
  const double pace = all_here ? std::clamp((kFar - worst) / (kFar - kNear), 0.0, 1.0) : 0.0;
  const double rate = std::max(0.0, spec_.speed * pace + (others > 0 && pace > 0.0 ? kAgree * ahead / others : 0.0));
  const double step = std::min(rate * dt, length_ - progress_);
  progress_ += step;
  place_ = placeAt(progress_);
  Vec2 pull = kPull * (place_ - at_now);
  if (pull.norm() > kCatchUp) pull *= kCatchUp / pull.norm();
  return (place_ - before) / dt + pull;
}

}  // namespace kestrel
