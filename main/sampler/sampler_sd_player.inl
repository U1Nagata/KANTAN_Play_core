// SPDX-License-Identifier: MIT
// Included in sampler_ns. Playback shares the Music Track decoder, but not
// its tempo/key analysis, mixer mute or performance routing.
static void draw_sd_player(bool first)
{
  using player = sampler_music_player_t;
  using state = player::state_t;
  static uint32_t last_update = 0;
  static uint32_t last_second = 0;
  static int last_volume = -1, last_progress = -1;
  static state last_state = state::idle;
  const uint32_t now = M5.millis();
  if (!first && now - last_update < 150) return;
  last_update = now;
  const auto current = player::state();
  const uint32_t seconds = player::positionSeconds();
  const uint32_t duration = player::durationSeconds();
  const int volume = kp::system_registry->user_setting.getMasterVolume();
  const int progress = current == state::loading ? player::loadProgress() : 0;
  if (!first && current == last_state && last_second == seconds
   && volume == last_volume && progress == last_progress) return;
  const bool playing = current == state::playing;
  auto& d = M5.Display;
  constexpr uint32_t bg = 0x08080Cu, accent = 0x68E8CDu;
  display_spi_guard_t guard;
  d.startWrite();
  d.setTextSize(1);
  d.setFont(&fonts::efontJA_16_b);
  d.setTextDatum(m5gfx::textdatum_t::middle_center);
  const int cx = d.width()/2;
  if (first) {
    d.fillScreen(bg);
    d.setTextColor(accent, bg);
    d.drawString(sampler_menu_text("Music Player"), cx, 16);
    d.setTextColor(0xFFFFFFu, bg);
    const auto name = normalize_japanese_display_text(kit_wav_list[menu_cursor].filename);
    if (d.textWidth(name.c_str()) <= d.width()-12) {
      d.drawString(name.c_str(), cx, 54);
    } else {
      d.setTextDatum(m5gfx::textdatum_t::top_left);
      draw_beat_name_lines(d, name.c_str(), 6, 34, d.width()-12, 19, 2);
    }
    for (int i=1; i<=2; ++i) {
      const int y = grid_y + i*row_pitch;
      const auto color = i == 1 ? menu_back_bg : menu_exit_bg;
      d.fillRoundRect(fn_x, y, fn_w, cell_h, 6, color);
      draw_menu_label(d, i == 1 ? "Back" : "Exit", fn_x+fn_w/2, y+cell_h/2,
                      i == 1 ? menu_back_label_color : menu_exit_label_color, color);
    }
  }
  if (first || last_state != current) {
    d.fillRoundRect(fn_x, grid_y, fn_w, cell_h, 6, menu_ok_bg);
    draw_transport_icon(d, playing ? transport_icon_t::pause : transport_icon_t::play,
                        fn_x+fn_w/2, grid_y+cell_h/2, menu_ok_label_color);
  }
  d.setFont(&fonts::efontJA_16_b);
  d.setTextDatum(m5gfx::textdatum_t::middle_center);
  d.setTextSize(1);
  char line[48];
  if (first || last_state != current || progress != last_progress) {
    d.fillRect(0, 79, d.width(), 22, bg);
    d.setTextColor(current == state::error ? 0xFF6060u : accent, bg);
    snprintf(line, sizeof(line), "Loading %d%%", progress);
    d.drawString(playing ? "Playing" : current == state::paused ? "Paused"
      : current == state::error ? "Cannot play file"
      : current == state::loading ? line : "Stopped", cx, 90);
  }
  if (first || last_second != seconds || last_state != current) {
    d.fillRect(0, 108, d.width(), 39, bg);
    d.setTextColor(0xFFFFFFu, bg);
    snprintf(line, sizeof(line), "%u:%02u  /  %u:%02u", (unsigned)(seconds/60),
             (unsigned)(seconds%60), (unsigned)(duration/60), (unsigned)(duration%60));
    d.drawString(line, cx, 120);
    const int width = d.width()-24;
    d.fillRect(12, 140, width, 4, 0x253240u);
    if (duration) d.fillRect(12, 140, width*std::min(seconds,duration)/duration, 4, accent);
  }
  if (first || volume != last_volume) {
    d.fillRect(0, 178, fn_x-4, 40, bg);
    d.setTextColor(0xCAD8ECu, bg);
    snprintf(line, sizeof(line), "VOL  %d%%", volume);
    d.drawString(line, fn_x/2, 200);
  }
  d.endWrite();
  last_second = seconds;
  last_state = current;
  last_progress = progress;
  last_volume = volume;
}

static void close_sd_player_screen()
{
  if (!sd_player_screen) return;
  sampler_music_player_t::leavePlaybackOnly();
  sd_player_screen = false;
  ui_surface_exclusive = false;
  apply_mixer_part(mixer_part_t::music);
  M5.Display.fillScreen(0x08080Cu);
}

static void leave_sd_player()
{
  if (!sd_player_active) return;
  close_sd_player_screen();
  sampler_audio_t::setDeckSolo(false);
  sd_player_active = false;
}
