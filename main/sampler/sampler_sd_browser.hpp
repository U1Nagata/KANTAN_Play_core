// SPDX-License-Identifier: MIT
#pragma once
#include <cstring>
#include <string>

namespace sampler_ns::sd_browser {
enum kind_t { sample, beat, kit, project, music, synth, player, count };
inline constexpr const char* roots[count] = {
  "/sampler/samples", "/sampler/loops", "/sampler/kits",
  "/sampler/projects", "/sampler/music", "/sampler/samples", "/"
};
inline constexpr const char* keys[count] = {
  "sample", "beat", "kit", "project", "music", "synth", "player"
};
inline constexpr size_t path_capacity = 96;
inline bool valid_name(const std::string& name) {
  return !name.empty() && name.front() != '.' && name.find_first_of("/\\:") == std::string::npos;
}
inline constexpr size_t player_path_capacity = 384;
inline size_t capacity(kind_t kind) {
  return kind == player ? player_path_capacity : path_capacity;
}
inline std::string join(const std::string& dir, const std::string& name) {
  return dir == "/" ? dir + name : dir + "/" + name;
}
inline bool valid_dir(kind_t kind, const std::string& path) {
  if (kind == player && path == "/") return true;
  const size_t root = kind == player ? 0 : strlen(roots[kind]);
  if (path.empty()) return false;
  if (path.size() >= capacity(kind) || (root && path.compare(0, root, roots[kind]))) return false;
  for (size_t i = root; i < path.size();) {
    if (path[i++] != '/') return false;
    const size_t end = path.find('/', i);
    if (!valid_name(path.substr(i, end - i))) return false;
    i = end;
  }
  return true;
}
// '/' cannot occur in a basename. Keep directory rows distinct even if a
// folder is named like a supported file (e.g. Drums.wav).
inline bool folder(const std::string& row) {
  return row == ".." || (!row.empty() && row.back() == '/');
}
} // namespace sampler_ns::sd_browser
