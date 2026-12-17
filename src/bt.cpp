#include "kestrel/bt.hpp"

#include <stdexcept>

namespace kestrel::bt {

Status Node::tick() {
  entering_ = status_ != Status::Running;
  status_ = onTick();
  return status_;
}

void Node::saveState(std::vector<NodeState>& out) const {
  out.push_back({status_, entering_, cursor()});
  if (const auto* kids = children()) {
    for (const auto& child : *kids) child->saveState(out);
  }
}

void Node::restoreState(const std::vector<NodeState>& in, std::size_t& next) {
  if (next >= in.size()) throw std::logic_error("behavior tree state does not fit this tree");
  const NodeState& mine = in[next++];
  status_ = mine.status;
  entering_ = mine.entering;
  setCursor(mine.cursor);
  if (const auto* kids = children()) {
    for (const auto& child : *kids) child->restoreState(in, next);
  }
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

std::string describe(const Node& root) {
  static const char* const kStatus[] = {"idle", "running", "success", "failure"};
  std::string out = "{\"name\":\"";
  for (const char c : root.name()) {
    if (c == '"' || c == '\\') out += '\\';
    out += c;
  }
  out += std::string("\",\"kind\":\"") + root.kind() + "\",\"status\":\"" + kStatus[static_cast<int>(root.status())] + "\"";
  if (const auto* kids = root.children()) {
    out += ",\"children\":[";
    for (std::size_t i = 0; i < kids->size(); ++i) out += (i ? "," : "") + describe(*(*kids)[i]);
    out += "]";
  }
  return out + "}";
}

}  // namespace kestrel::bt
