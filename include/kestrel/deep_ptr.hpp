#pragma once

#include <memory>
#include <stdexcept>
#include <type_traits>
#include <utility>

namespace kestrel {

// A unique_ptr that copies what it points to, so the structure holding it can be copied for a
// sim checkpoint: polymorphic types through their clone(), others through their copy
// constructor. A clone() that returns null means "cannot be copied" and the copy throws.
template <class T>
class DeepPtr : public std::unique_ptr<T> {
 public:
  DeepPtr() = default;
  DeepPtr(std::unique_ptr<T> p) noexcept : std::unique_ptr<T>(std::move(p)) {}  // NOLINT(google-explicit-constructor)
  DeepPtr(const DeepPtr& other) : std::unique_ptr<T>(other ? copy(*other) : nullptr) {}
  DeepPtr(DeepPtr&&) noexcept = default;
  DeepPtr& operator=(DeepPtr other) noexcept {
    std::unique_ptr<T>::operator=(std::move(other));
    return *this;
  }
  ~DeepPtr() = default;

 private:
  static std::unique_ptr<T> copy(const T& x) {
    if constexpr (std::is_polymorphic_v<T>) {
      auto c = x.clone();
      if (!c) throw std::logic_error("this object cannot be copied for a checkpoint");
      return c;
    } else {
      return std::make_unique<T>(x);
    }
  }
};

}  // namespace kestrel
