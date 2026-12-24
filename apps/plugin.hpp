#pragma once

// Loads a skill plug-in from a shared library (KESTREL_PLUGIN in kestrel/autonomy_api.hpp). Kept out
// of the core library, which also runs in the browser and on a microcontroller.
#include <cstring>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <dlfcn.h>
#endif

#include "kestrel/autonomy_api.hpp"

namespace kestrel {

// Registers the plug-in's skills and returns their names. The library stays loaded until the program
// ends, since its skills' code lives in it. Throws std::runtime_error if it is not a plug-in, was
// built differently from this program, or a name is taken.
inline std::vector<std::string> loadPlugin(const std::filesystem::path& file) {
  const std::string name = file.string();
  const auto refuse = [&](const std::string& why) { throw std::runtime_error("plug-in " + name + ": " + why); };
  std::error_code none;
  if (!std::filesystem::is_regular_file(file, none)) refuse("no such file");  // and never a search of the system's folders
  const auto path = std::filesystem::absolute(file);
#ifdef _WIN32
  const HMODULE library = LoadLibraryW(path.c_str());
  const auto find = [&](const char* symbol) { return reinterpret_cast<void*>(GetProcAddress(library, symbol)); };
  if (!library) refuse("cannot be loaded (Windows error " + std::to_string(GetLastError()) + ")");
#else
  void* const library = dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
  const auto find = [&](const char* symbol) { return dlsym(library, symbol); };
  if (!library) refuse(std::string("cannot be loaded: ") + dlerror());
#endif
  const auto build = reinterpret_cast<const api::PluginBuild* (*)()>(find("kestrel_plugin_build"));
  const auto add = reinterpret_cast<void (*)(const api::AddSkill*)>(find("kestrel_plugin_add"));
  if (!build || !add) refuse("has no KESTREL_PLUGIN");
  const api::PluginBuild theirs = *build(), &ours = api::kPluginBuild;
  if (theirs.version != ours.version)
    refuse("was built for skill interface " + std::to_string(theirs.version) + ", and this program has " + std::to_string(ours.version));
  if (theirs.view_size != ours.view_size || theirs.request_size != ours.request_size || std::strcmp(theirs.library, ours.library) != 0)
    refuse(std::string("was built with ") + theirs.library + ", and this program with " + ours.library + ": use the same compiler and settings");
  std::vector<std::string> names;
  const api::AddSkill take = [&](const std::string& skill, api::Factory factory) {
    if (!api::registerSkill(skill, std::move(factory))) refuse("there already is a skill named " + skill);
    names.push_back(skill);
  };
  add(&take);
  if (names.empty()) refuse("adds no skill");
  return names;
}

}  // namespace kestrel
