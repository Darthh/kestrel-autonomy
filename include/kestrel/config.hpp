#pragma once

#include <map>
#include <string>
#include <vector>

namespace kestrel {

// Flat `key = value` files. `#` starts a comment. Later assignments win.
class Config {
 public:
  static Config parse(const std::string& text, const std::string& origin = "<string>");
  static Config load(const std::string& path);

  // Applies a "key=value" override, e.g. from the command line.
  void set(const std::string& assignment);

  bool has(const std::string& key) const { return values_.count(key) > 0; }
  double number(const std::string& key, double fallback) const;
  std::string text(const std::string& key, const std::string& fallback) const;
  std::vector<double> numbers(const std::string& key) const;  // whitespace separated
  const std::map<std::string, std::string>& entries() const { return values_; }

 private:
  std::map<std::string, std::string> values_;
};

}  // namespace kestrel
