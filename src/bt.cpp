#include "kestrel/bt.hpp"

namespace kestrel::bt {

Status Node::tick() {
  entering_ = status_ != Status::Running;
  status_ = onTick();
  return status_;
}

void Composite::reset() {
  Node::reset();
  for (auto& child : children_) child->reset();
}

void Sequence::reset() {
  Composite::reset();
  current_ = 0;
}

Status Sequence::onTick() {
  if (entering()) current_ = 0;
  while (current_ < children_.size()) {
    const Status s = children_[current_]->tick();
    if (s != Status::Success) return s;
    ++current_;
  }
  return Status::Success;
}

Status Fallback::onTick() {
  for (std::size_t i = 0; i < children_.size(); ++i) {
    const Status s = children_[i]->tick();
    if (s == Status::Failure) continue;
    for (std::size_t j = i + 1; j < children_.size(); ++j) children_[j]->reset();
    return s;
  }
  return Status::Failure;
}

std::string activePath(const Node& root) {
  std::string path = root.name();
  const Node* node = &root;
  while (const auto* kids = node->children()) {
    const Node* next = nullptr;
    for (const auto& child : *kids) {
      if (child->status() == Status::Running) {
        next = child.get();
        break;
      }
    }
    if (next == nullptr) break;
    path += " > " + next->name();
    node = next;
  }
  return path;
}

}  // namespace kestrel::bt
