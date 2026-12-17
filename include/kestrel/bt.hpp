#pragma once

#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace kestrel::bt {

enum class Status { Idle, Running, Success, Failure };

// One node's progress: what a copied tree needs to carry on where the original was.
struct NodeState {
  Status status = Status::Idle;
  bool entering = true;
  std::size_t cursor = 0;  // a sequence's running child
};

class Node {
 public:
  explicit Node(std::string name) : name_(std::move(name)) {}
  virtual ~Node() = default;
  Node(const Node&) = delete;
  Node& operator=(const Node&) = delete;

  Status tick();
  // Halts this subtree so its next tick starts fresh.
  virtual void reset() { status_ = Status::Idle; }

  const std::string& name() const { return name_; }
  Status status() const { return status_; }
  virtual const std::vector<std::unique_ptr<Node>>* children() const { return nullptr; }
  virtual const char* kind() const = 0;  // fallback | sequence | condition | action

  // The subtree's progress, depth first, and back onto a subtree of the same shape (a copied
  // Mission builds a fresh tree, since the callbacks capture the mission, then restores this).
  void saveState(std::vector<NodeState>& out) const;
  void restoreState(const std::vector<NodeState>& in, std::size_t& next);

 protected:
  virtual std::size_t cursor() const { return 0; }
  virtual void setCursor(std::size_t) {}
  virtual Status onTick() = 0;
  // True on the first tick after the node was idle or finished.
  bool entering() const { return entering_; }

 private:
  std::string name_;
  Status status_ = Status::Idle;
  bool entering_ = true;
};

class Composite : public Node {
 public:
  using Node::Node;
  void add(std::unique_ptr<Node> child) { children_.push_back(std::move(child)); }
  void reset() override;
  const std::vector<std::unique_ptr<Node>>* children() const override { return &children_; }

 protected:
  std::vector<std::unique_ptr<Node>> children_;
};

// Ticks children in order and resumes from the running child on the next tick.
class Sequence : public Composite {
 public:
  using Composite::Composite;
  void reset() override;
  const char* kind() const override { return "sequence"; }

 protected:
  Status onTick() override;
  std::size_t cursor() const override { return current_; }
  void setCursor(std::size_t c) override { current_ = c; }

 private:
  std::size_t current_ = 0;
};

// Reactive priority selector: re-checks children from the first (highest priority)
// every tick, and halts lower-priority children when a higher one takes over.
class Fallback : public Composite {
 public:
  using Composite::Composite;
  const char* kind() const override { return "fallback"; }

 protected:
  Status onTick() override;
};

class Condition : public Node {
 public:
  Condition(std::string name, std::function<bool()> fn) : Node(std::move(name)), fn_(std::move(fn)) {}
  const char* kind() const override { return "condition"; }

 protected:
  Status onTick() override { return fn_() ? Status::Success : Status::Failure; }

 private:
  std::function<bool()> fn_;
};

class Action : public Node {
 public:
  // fn receives `entering`, so an action can capture its goal on the first tick.
  Action(std::string name, std::function<Status(bool)> fn) : Node(std::move(name)), fn_(std::move(fn)) {}
  const char* kind() const override { return "action"; }

 protected:
  Status onTick() override { return fn_(entering()); }

 private:
  std::function<Status(bool)> fn_;
};

// "Root > ReturnToHome > FlyHome": the chain of running nodes from the root.
std::string activePath(const Node& root);

// The whole tree as JSON, each node with its last status, for the ground station's tree view:
// {"name":"Root","kind":"fallback","status":"running","children":[...]}.
std::string describe(const Node& root);

template <class T, class... Children>
std::unique_ptr<T> composite(std::string name, std::unique_ptr<Children>... children) {
  auto node = std::make_unique<T>(std::move(name));
  (node->add(std::move(children)), ...);
  return node;
}

}  // namespace kestrel::bt
