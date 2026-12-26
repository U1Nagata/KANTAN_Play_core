// SPDX-License-Identifier: MIT
// Included inside sampler_ns, after the file type and built-in label helpers.
static bool sd_menu_accepts_file(sd_browser::kind_t kind, const std::string& dir,
                                 const std::string& name)
{
  switch (kind) {
  case sd_browser::sample: return is_sampler_file_name(name);
  case sd_browser::beat: return is_beat_file_name(name);
  case sd_browser::player:
  case sd_browser::music: return is_audio_file_name(name);
  case sd_browser::project: return has_lower_suffix(name, ".ktproj") || has_lower_suffix(name, ".json");
  case sd_browser::synth:
    return synth_file_kind == synth_file_kind_t::kantan_synth
      ? has_lower_suffix(name, ".ktsynth") : is_audio_file_name(name);
  case sd_browser::kit: {
    if (has_lower_suffix(name, ".json")) return !kit_dialog_is_beat;
    if (!has_lower_suffix(name, ".ktkit")) return false;
    ktkit_kind_t actual;
    return ktkit_read_kind((dir + "/" + name).c_str(), actual)
        && actual == (kit_dialog_is_beat ? ktkit_kind_t::beat : ktkit_kind_t::sampler);
  }
  default: return false;
  }
}

static void append_menu_presets(sd_browser::kind_t kind)
{
  if (kind == sd_browser::project) {
    for (const auto& project : builtin_projects) {
      kit_wav_list.push_back({project.id, 0});
    }
  } else if (kind == sd_browser::synth && synth_file_kind == synth_file_kind_t::kantan_synth) {
    const size_t first = kit_wav_list.size();
    for (const auto& source : builtin_ktsynths) {
      kit_wav_list.push_back({std::string("builtin:") + source.name, 0});
    }
    sort_builtin_menu_files(kit_wav_list.size() - first, first);
  } else if (kind == sd_browser::beat && include_beat_presets) {
    for (const auto& entry : beat_catalog) {
      if (entry.available()) kit_wav_list.push_back({std::string("pattern:") + entry.name, 0});
    }
    for (size_t i = 0; i < builtin_audio_beat_count; ++i) {
      kit_wav_list.push_back({std::string("builtin:") + builtin_audio_beats[i].file, 0});
    }
  }
}

static bool read_sd_menu(sd_browser::kind_t kind, const std::string& path)
{
  if (!sd_browser::valid_dir(kind, path)) return false;
  std::vector<kp::file_info_string_t> files, folders;
  if (kp::storage_sd.getFileList(files, path.c_str(), "") < 0
      || (!files.empty() && files.front().filename.empty())
      || kp::storage_sd.getDirectoryList(folders, path.c_str()) < 0) return false;
  const bool root = path == sd_browser::roots[kind];
  kit_wav_list.clear();
  snprintf(kit_wav_dir, sizeof(kit_wav_dir), "%s", path.c_str());
  if (!root) kit_wav_list.push_back({"..", 0});
  // Both lists are sorted by storage_sd. Keep presets at the root only.
  kit_wav_list.reserve(folders.size() + files.size() + 1);
  for (const auto& folder : folders) {
    const auto& name = folder.filename;
    if (!sd_browser::valid_name(name)) continue;
    if ((kind == sd_browser::project || kind == sd_browser::kit)
        && has_lower_suffix(name, "_assets")) continue;
    kit_wav_list.push_back({name + "/", 0});
  }
  if (root) append_menu_presets(kind);
  for (auto& file : files) {
    if (sd_browser::valid_name(file.filename) && sd_menu_accepts_file(kind, path, file.filename))
      kit_wav_list.push_back(std::move(file));
  }
  if (kind != sd_browser::player && last_sd_folder[kind] != path) {
    last_sd_folder[kind] = path;
    save_sampler_folder_settings();
  }
  return true;
}

static void open_sd_menu(sd_browser::kind_t kind, bool mounted)
{
  sd_menu_kind = kind;
  if (mounted) {
    const auto& saved = last_sd_folder[kind];
    // Start near recordings, but keep the entire card accessible via "..".
    const char* initial = kind == sd_browser::player ? "/sampler"
      : saved.empty() && kind <= sd_browser::kit ? sampler_sd_folders[kind] : saved.c_str();
    if (initial[0] && read_sd_menu(kind, initial)) return;
    if (read_sd_menu(kind, sd_browser::roots[kind])) return;
  }
  kit_wav_list.clear();
  kit_wav_dir[0] = 0;
  append_menu_presets(kind);
}

static bool navigate_sd_menu(bool back)
{
  if (!sd_menu_active()) return false;
  const std::string dir = kit_wav_dir;
  if (!back && menu_cursor >= kit_wav_list.size()) return true;
  const std::string row = back ? ".." : kit_wav_list[menu_cursor].filename;
  const bool up = row == "..";
  if (up && dir == sd_browser::roots[sd_menu_kind]) return false;
  if (!sd_browser::folder(row)) {
    if (row.find(':') == std::string::npos && sd_browser::join(dir, row).size() >= sd_browser::capacity(sd_menu_kind)) {
      show_status_message(sampler_menu_is_japanese() ? "パスが長すぎます" : "Path too long", 1600, true);
      return true;
    }
    return false;
  }
  const size_t slash = dir.rfind('/');
  const std::string path = up ? dir.substr(0, slash ? slash : 1)
                              : sd_browser::join(dir, row.substr(0, row.size()-1));
  if (!sd_browser::valid_dir(sd_menu_kind, path)) {
    show_status_message(sampler_menu_is_japanese() ? "パスが長すぎます" : "Path too long", 1600, true);
    return true;
  }
  clear_menu_preview();
  if (!read_sd_menu(sd_menu_kind, path)) {
    if (!back) {
      show_status_message(sampler_menu_is_japanese() ? "フォルダを開けません" : "Folder unavailable", 1600, true);
      return true;
    }
    return false;
  }
  menu_cursor = 0;
  if (up) {
    const auto previous = dir.substr(slash + 1) + "/";
    for (size_t i = 0; i < kit_wav_list.size(); ++i) {
      if (kit_wav_list[i].filename == previous) { menu_cursor = i; break; }
    }
    if (kit_wav_list.empty()) { menu_back(); return true; }
  } else if (kit_wav_list.size() > 1) {
    menu_cursor = 1;
  }
  menu_sound_navigate(up ? 2 : 1);
  draw_menu_page_transition(up ? -1 : 1);
  draw_menu_keypad();
  return true;
}
