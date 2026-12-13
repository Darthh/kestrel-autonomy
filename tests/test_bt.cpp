#include <gtest/gtest.h>

#include "kestrel/bt.hpp"

using namespace kestrel::bt;

namespace {

struct Counter {
  int ticks = 0;
  int entries = 0;
};

// Runs for `duration` ticks, then succeeds. Counts how often it was (re)started.
std::unique_ptr<Action> timed(const std::string& name, int duration, Counter& c) {
  return std::make_unique<Action>(name, [&c, duration](bool entering) {
    if (entering) {
      ++c.entries;
      c.ticks = 0;
    }
    return ++c.ticks >= duration ? Status::Success : Status::Running;
  });
}

}  // namespace

TEST(BehaviorTree, SequenceResumesTheRunningChild) {
  Counter a, b;
  auto seq = composite<Sequence>("Seq", timed("A", 2, a), timed("B", 3, b));
  EXPECT_EQ(seq->tick(), Status::Running);  // A 1/2
  EXPECT_EQ(seq->tick(), Status::Running);  // A done, B 1/3
  EXPECT_EQ(seq->tick(), Status::Running);  // B 2/3
  EXPECT_EQ(seq->tick(), Status::Success);  // B 3/3
  EXPECT_EQ(a.entries, 1);
  EXPECT_EQ(b.entries, 1);
}

TEST(BehaviorTree, SequenceStopsAtTheFirstFailure) {
  bool second_ran = false;
  auto seq = composite<Sequence>("Seq", std::make_unique<Condition>("No", [] { return false; }),
                                 std::make_unique<Action>("X", [&](bool) {
                                   second_ran = true;
                                   return Status::Success;
                                 }));
  EXPECT_EQ(seq->tick(), Status::Failure);
  EXPECT_FALSE(second_ran);
}

TEST(BehaviorTree, FallbackPreemptsThenRestartsLowerPriorityWork) {
  bool alarm = false;
  Counter work, rth;
  auto root = composite<Fallback>(
      "Root",
      composite<Sequence>("Safety", std::make_unique<Condition>("Alarm", [&] { return alarm; }), timed("Rth", 2, rth)),
      composite<Sequence>("Mission", timed("Work", 100, work)));

  root->tick();
  root->tick();
  EXPECT_EQ(activePath(*root), "Root > Mission > Work");

  alarm = true;
  EXPECT_EQ(root->tick(), Status::Running);
  EXPECT_EQ(activePath(*root), "Root > Safety > Rth");
  EXPECT_EQ(root->children()->at(1)->status(), Status::Idle);  // the mission was halted

  alarm = false;  // the safety branch already started, so it finishes what it began
  EXPECT_EQ(root->tick(), Status::Success);

  root->tick();
  EXPECT_EQ(activePath(*root), "Root > Mission > Work");
  EXPECT_EQ(work.entries, 2);  // restarted from scratch, not resumed
}

TEST(BehaviorTree, DescribeListsEveryNodeWithItsKindAndStatus) {
  Counter a, b;
  auto root = composite<Fallback>("Root", std::make_unique<Condition>("Never", [] { return false; }),
                                  composite<Sequence>("Work", timed("A", 1, a), timed("B", 3, b)));
  root->tick();  // Never fails, A succeeds, B runs
  EXPECT_EQ(describe(*root),
            "{\"name\":\"Root\",\"kind\":\"fallback\",\"status\":\"running\",\"children\":["
            "{\"name\":\"Never\",\"kind\":\"condition\",\"status\":\"failure\"},"
            "{\"name\":\"Work\",\"kind\":\"sequence\",\"status\":\"running\",\"children\":["
            "{\"name\":\"A\",\"kind\":\"action\",\"status\":\"success\"},"
            "{\"name\":\"B\",\"kind\":\"action\",\"status\":\"running\"}]}]}");
  EXPECT_EQ(activePath(*root), "Root > Work > B");
}
