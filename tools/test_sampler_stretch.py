"""Exercise the offline renderer and pad selection with simulated SD and transport."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
app = (root / "main/sampler/sampler_app.cpp").read_text()
views = app[app.index("static uint32_t stretch_target_frames("):app.index("struct chop_edge_t {")]
transport = app[app.index("static void preview_edit_transport(bool press)"):app.index("static void service_edit_beat_preview(")]
pad_order = app[app.index("static uint8_t display_order_to_pad(uint8_t order) {"):app.index("static uint8_t pad_display_number(uint8_t pad) {")]
service = app[app.index("static int retire_stale_stretches("):app.index("static void service_pending_session_save(void)\n{")]
grid = app[app.index("static constexpr const int32_t grid_y "):app.index("static constexpr const int32_t grid_cache_w ")]
source_policy = app[app.index("static bool source_is_backed("):app.index("static void draw_source_save(")]
save_state = app[app.index("enum class source_save_t"):app.index("static void answer_source_save(bool save);")]
save_response = app[app.index("static void answer_source_save(bool save)\n{"):app.index("static void write_u16_le(uint8_t* out, uint16_t value)\n{")]
source = r'''
#include <cassert>
#include <cmath>
#include <cstdio>
#include <vector>
#define M5UNIFIED_PC_BUILD 1
#include "main/sampler/sampler_pool.hpp"
#include "main/sampler/sampler_stretch.hpp"
namespace sampler_ns {
sample_slot_t sampler_pool_t::slot[def::pad::pad_count];
size_t available = 0;
size_t sampler_pool_t::freeBytes() { return available; }
bool loop_playing, performance_record_active, performance_record_finishing;
bool processing_screen_visible, ui_surface_exclusive, edit_timing_page, sample_grid_loop_active_mask;
int edit_pad = -1, recording_pad = -1, edit_param = 3;
unsigned bpm = 13000;
unsigned transport_bpm_x100() { return bpm; }
bool physical_input_pending() { return false; }
bool sound_priority_active() { return false; }
bool active_voice, tap_tempo_active, tempo_scope_pending;
bool sampler_cpu_has_active_voice() { return active_voice; }
struct sampler_music_player_t { static bool isPlaying() { return false; } };
int screens, closes;
void menu_close() { ++closes; }
void stop_all_audio(bool reset) { assert(!reset); loop_playing = false; }
void wait_ui_dirty_transfers() {}
void draw_wait_screen_frame(bool& drawn, uint8_t&, const char*, const char*, unsigned) {
  if (!drawn) { ++screens; drawn = true; }
}
struct {
  struct {
    int width() { return 320; }
    int height() { return 240; }
    void fillRect(int x, int y, int w, int h, unsigned) {
      assert(x >= 0 && x+w <= width() && y+h <= height() && w > 0);
    }
  } Display;
  void delay(int) {}
  unsigned millis() { return 0; }
  unsigned micros() { static unsigned us = 0; return us += 500; }
} M5;
namespace kp {
struct {
  bool mounted = false;
  bool isMounted() { return mounted; }
  int getFileSize(const char* path) {
    assert(mounted && path[0] == '/');
    return 100;
  }
} storage_sd;
}
void request_wave_draw() {}
int previews = 0;
enum class performance_page_t { sample, drum };
enum class mixer_part_t { beat };
performance_page_t edit_source_page = performance_page_t::sample;
bool edit_synth_page, sustain_enabled, edit_preview_source_reverse;
bool edit_preview_transport_active, edit_beat_preview_repeat_active;
unsigned edit_preview_source_start, edit_preview_source_end, edit_beat_preview_next_msec;
sample_slot_t& edit_sample_slot() { return sampler_pool_t::slot[edit_pad]; }
bool synth_sustain_parameters(const sample_slot_t&, unsigned, unsigned*, unsigned*, uint16_t*) {
  return sustain_enabled;
}
void stop_sample_grid_loop(int, bool = true) {}
void play_sample_sustain_voice(int, bool) { ++previews; }
void trigger_pad(int) { ++previews; }
int sample_loop_interval_ms(const sample_slot_t&) { return 0; }
int mixer_scaled_volume_q8(mixer_part_t, int) { return 0; }
struct sampler_audio_t {
  static void stop(int) {}
  static void release(int) {}
  static void play(...) { assert(false); }
};
char status[96];
void show_status_message(const char* msg, int, bool) { strcpy(status, msg); }
int pad_display_number(int i) { return i+1; }
void* temp_alloc(size_t bytes) { return malloc(bytes); }
char current_kit_path[96] = {};
bool save_ok, recording_processing_static_drawn;
int recording_processing_frame, failures, tempo_decision, commits;
enum class menu_action_t { beat_half_speed, beat_double_speed };
void menu_execute_action(menu_action_t) {}
void draw_recording_processing_frame(const char*) {}
bool save_source_project() { return save_ok; }
void draw_source_save(bool failed) { assert(failed); ++failures; }
void finish_tap_tempo(bool ok) { tempo_decision = ok ? 1 : -1; }
void draw_menu_header(bool) {}
void draw_menu(bool) {}
void commit_edit() { ++commits; }
void exit_edit(bool) {}
void draw_all() {}
void update_all_leds() {}
''' + pad_order + views + transport + service + grid + source_policy + save_state + save_response + r'''
}
int main() {
  using namespace sampler_ns;
  // Only the normal OK and Back tiles respond, including their outer pixels.
  for (int y = 0; y < 320; ++y) {
    for (int x = 0; x < 240; ++x) {
      int expected = -1;
      if (x >= fn_x && x < fn_x + fn_w) {
        const int row = (y - grid_y) / row_pitch;
        if (row >= 1 && row <= 2 && (y - grid_y) % row_pitch < cell_h) { expected = row; }
      }
      assert(source_save_button_at(x, y) == expected);
    }
  }
  std::vector<int16_t> pcm(192000);
  for (unsigned i = 0; i < pcm.size(); ++i) {
    pcm[i] = int(16000 * sin(6.283185307 * 440 * i / 48000));
  }
  const auto original = pcm;
  sample_asset_t asset{};
  auto& slot = sampler_pool_t::slot[0];
  slot.pcm = asset.pcm = pcm.data();
  slot.frames = asset.frames = pcm.size();
  asset.references = 1;
  slot.asset = &asset;
  slot.sample_rate = 48000;
  slot.source_bpm_x100 = 12000;
  strcpy(slot.file_path, "/sample.wav");
  uint32_t now = 0;
  auto tick = [&] { service_sample_stretch(now += 2500); };
  tick();
  tick();
  assert(!asset.stretched);
  kp::storage_sd.mounted = true;
  tick();
  assert(!asset.stretched);
  available = 5 * 1024 * 1024;
  tick();
  assert(asset.stretched && sample_playback_view(slot).pcm == pcm.data());
  loop_playing = true;
  const auto partial = asset.stretch_position;
  tick();
  assert(asset.stretch_position == partial);
  loop_playing = false;
  for (unsigned target : {10000, 13000, 6000, 24000}) {
    bpm = target;
    for (int i = 0; i < 500 && !stretch_ready(slot, bpm); ++i) { tick(); }
    auto view = sample_playback_view(slot);
    assert(view.pitch == 256 && view.pcm != pcm.data());
    assert(view.frames == unsigned(round(pcm.size() * 12000.0 / bpm)));
    unsigned cycles = 0;
    for (unsigned i = 1; i < view.frames; ++i) {
      if (view.pcm[i-1] <= 0 && view.pcm[i] > 0) { ++cycles; }
    }
    assert(std::abs(cycles * 48000.0 / view.frames - 440) < 1);
    assert(pcm == original);
  }
  // A second import must not evict the already playable first pad.
  auto* first_render = asset.stretched;
  auto second_pcm = original;
  sample_asset_t second_asset{};
  auto& second = sampler_pool_t::slot[1];
  second = slot;
  second.asset = &second_asset;
  second.pcm = second_asset.pcm = second_pcm.data();
  second_asset.references = 1;
  second_asset.frames = second.frames;
  second.source_bpm_x100 = 15000;
  strcpy(second.file_path, "/second.wav");
  stretch_preferred_pad = 1;
  for (int i = 0; i < 500 && !stretch_ready(second, bpm); ++i) {
    tick();
    assert(sample_playback_view(slot).pcm == first_render);
  }
  assert(stretch_ready(second, bpm) && sample_playback_view(second).pitch == 256);
  // When the preferred pad is too large, the smaller one still renders.
  bpm = 13000;
  available = 360000;
  for (int i = 0; i < 500 && !stretch_ready(slot, bpm); ++i) { tick(); }
  assert(stretch_ready(slot, bpm) && !second_asset.stretched);
  available = 5 * 1024 * 1024;
  for (int i = 0; i < 500 && !stretch_ready(second, bpm); ++i) { tick(); }
  assert(stretch_ready(slot, bpm) && stretch_ready(second, bpm));
  bpm = 24000;
  for (int i = 0; i < 500; ++i) { tick(); }
  assert(stretch_ready(slot, bpm) && stretch_ready(second, bpm));
  assert(sample_playback_view(second).frames == 120000);
  slot.start_frame = 4800;
  slot.end_frame = 48000;
  auto view = sample_playback_view(slot);
  assert(view.pcm == asset.stretched + 2400 && view.frames == 21600);
  assert(view.offset(960) == 480);
  slot.beat_sync_enabled = false;
  assert(sample_playback_view(slot).pcm == pcm.data() + 4800);
  tick();
  assert(!asset.stretched && asset.bytes() == pcm.size() * 2);
  assert(stretch_ready(second, bpm));
  second.beat_sync_enabled = false;
  tick();
  assert(!second_asset.stretched);
  // An unavailable SD pad must not block a factory sound, even when preferred.
  kp::storage_sd.mounted = false;
  strcpy(slot.file_path, "builtin:Fall_01.wav");
  slot.beat_sync_enabled = second.beat_sync_enabled = true;
  for (unsigned target : {13000, 10000}) {
    bpm = target;
    for (int i = 0; i < 500 && !stretch_ready(slot, bpm); ++i) { tick(); }
    assert(stretch_ready(slot, bpm) && !second_asset.stretched);
    assert(sample_playback_view(slot).pitch == 256);
  }
  auto* builtin_render = asset.stretched;
  kp::storage_sd.mounted = true;
  for (int i = 0; i < 500 && !stretch_ready(second, bpm); ++i) { tick(); }
  assert(stretch_ready(second, bpm) && asset.stretched == builtin_render);
  slot.beat_sync_enabled = second.beat_sync_enabled = false;
  tick();
  assert(!asset.stretched && !second_asset.stretched);

  // Simulate the voice read step on an unsaved recording and a synced pad.
  slot.start_frame = slot.end_frame = 0;
  slot.file_path[0] = 0;
  kp::storage_sd.mounted = false;
  for (unsigned source : {0u, 12000u}) {
    slot.source_bpm_x100 = source;
    for (bool sync : {false, true}) {
      slot.beat_sync_enabled = sync;
      bpm = source ? 13000 : 0;
      for (unsigned pitch : {128, 192, 271, 384, 512}) {
        slot.pitch_q8 = pitch;
        for (int i = 0; i < 1000 && !stretch_ready(slot, bpm); ++i) { tick(); }
        assert(stretch_ready(slot, bpm));
        const auto shifted = sample_playback_view(slot);
        const double duration = source && sync ? 4.0 * 120 / 130 : 4.0;
        const double actual = shifted.frames * 256.0 / shifted.pitch / 48000;
        assert(std::abs(actual - duration) <= 2.0 / 48000);
        unsigned cycles = 0;
        int previous = 0;
        for (uint64_t pos = 0; pos < uint64_t(shifted.frames) * 256; pos += shifted.pitch) {
          const int sample = shifted.pcm[pos >> 8];
          if (previous <= 0 && sample > 0) { ++cycles; }
          previous = sample;
        }
        assert(std::abs(cycles / actual - 440.0 * pitch / 256) < 2);
        assert(sample_playback_pitch(slot) == (source && sync ? 277 : 256));
      }
    }
  }
  // Speed and pitch cancel exactly, so the voice can read the original PCM.
  bpm = 24000;
  assert(sample_playback_view(slot).pcm == pcm.data());
  assert(sample_playback_view(slot).pitch == 512);
  tick();  // Tempo change debounce.
  tick();
  assert(!asset.stretched && original == pcm);

  // Encoder edits hold off work until Fn1. A cancelled audition must not
  // start later, even if a partially rendered buffer is still allocated.
  edit_pad = 0;
  slot.beat_sync_enabled = false;
  pitch_preview = pitch_preview_t::deferred;
  for (unsigned pitch : {271, 287, 304}) {
    slot.pitch_q8 = pitch;
    tick();
    assert(!asset.stretched && previews == 0);
  }
  assert(queue_pitch_preview());
  tick();
  assert(asset.stretched && !stretch_ready(slot, bpm));
  slot.hold_enabled = true;
  preview_edit_transport(false);
  assert(pitch_preview == pitch_preview_t::deferred);
  slot.hold_enabled = false;
  edit_synth_page = sustain_enabled = true;
  assert(queue_pitch_preview());
  preview_edit_transport(false);
  assert(pitch_preview == pitch_preview_t::deferred);
  edit_synth_page = sustain_enabled = false;
  const auto stopped = asset.stretch_position;
  tick();
  assert(asset.stretch_position == stopped && previews == 0);
  slot.pitch_q8 = 271;
  assert(queue_pitch_preview());
  preview_edit_transport(false); // One Shot survives a short tap.
  for (int i = 0; i < 500 && !previews; ++i) { tick(); }
  assert(previews == 1 && stretch_ready(slot, bpm));
  assert(sample_playback_view(slot).pitch == 271);
  const auto rendered = asset.stretched;
  assert(!queue_pitch_preview()); // Fn1 plays immediately from the cache.
  tick();
  assert(previews == 1 && asset.stretched == rendered);
  slot.pitch_q8 = 304;
  pitch_preview = pitch_preview_t::deferred;
  tick();
  assert(asset.stretched == rendered);
  available = 0;
  assert(queue_pitch_preview());
  tick();
  assert(previews == 1 && pitch_preview == pitch_preview_t::deferred);
  available = 5 * 1024 * 1024;
  assert(queue_pitch_preview());
  tick();
  edit_pad = -1;
  for (int i = 0; i < 500 && !stretch_ready(slot, bpm); ++i) { tick(); }
  assert(previews == 1 && stretch_ready(slot, bpm));
  slot.pitch_q8 = 256;
  tick();
  assert(!asset.stretched && original == pcm);

  // Do not render intermediate BPM values or a pending section choice.
  slot.beat_sync_enabled = second.beat_sync_enabled = true;
  slot.source_bpm_x100 = 12000;
  bpm = 11000;
  kp::storage_sd.mounted = true;
  tap_tempo_active = true;
  tick(); tick();
  tap_tempo_active = false;
  tempo_scope_pending = true;
  tick(); tick();
  tempo_scope_pending = false;
  assert(!asset.stretched && !second_asset.stretched);
  auto finish = [&] {
    for (unsigned ms = 0; tempo_lock.active() && ms < 5000; ms += 5) {
      assert(processing_screen_visible);
      service_tempo_pitch_lock(ms);
    }
    assert(!tempo_lock.active() && !processing_screen_visible);
  };
  loop_playing = true;
  begin_tempo_pitch_lock();
  assert(screens == 1 && !loop_playing && tempo_lock.total == 2);
  service_tempo_pitch_lock(5);
  assert(asset.stretch_position && !stretch_ready(slot, bpm));
  assert(!second_asset.stretched && closes == 0);
  finish();
  assert(closes == 1 && stretch_ready(slot, bpm) && stretch_ready(second, bpm));
  begin_tempo_pitch_lock();
  assert(screens == 1 && closes == 2 && !tempo_lock.active());
  // First pad fails SD validation. The remaining pad must still complete.
  strcpy(slot.file_path, "/first.wav");
  strcpy(second.file_path, "builtin:test");
  kp::storage_sd.mounted = false;
  bpm = 13500;
  begin_tempo_pitch_lock();
  finish();
  assert(!asset.stretched && stretch_ready(second, bpm));
  assert(!strcmp(status, "NO LOCK P9"));
  available = 0;
  bpm = 14000;
  begin_tempo_pitch_lock();
  finish();
  assert(!asset.stretched && !second_asset.stretched && !strcmp(status, "NO LOCK P9-10"));
  active_voice = true;
  begin_tempo_pitch_lock();
  finish();
  assert(tempo_lock.failed && closes == 5);
  active_voice = false;
  assert(original == pcm);

  second.beat_sync_enabled = false;
  slot.file_path[0] = 0;
  assert(tempo_needs_source_save(bpm));
  assert(!tempo_needs_source_save(slot.source_bpm_x100));
  slot.beat_sync_enabled = false;
  assert(!tempo_needs_source_save(bpm));
  slot.source_bpm_x100 = 0;
  assert(!pitch_needs_source_save(slot, 256));
  slot.pitch_q8 = 271;
  assert(pitch_needs_source_save(slot, 256));
  strcpy(slot.file_path, "builtin:Kick");
  assert(!pitch_needs_source_save(slot, 256));
  strcpy(slot.file_path, "/sampler/session/pad01.wav");
  assert(pitch_needs_source_save(slot, 256));
  kp::storage_sd.mounted = true;
  assert(!pitch_needs_source_save(slot, 256));
  strcpy(slot.file_path, "ktkit:1");
  strcpy(current_kit_path, "/sampler/kits/test.ktkit");
  assert(!pitch_needs_source_save(slot, 256));
  slot.file_path[0] = 0;
  edit_pad = 0;
  edit_original_pitch = 242;
  source_save = source_save_t::preview;
  ui_surface_exclusive = true;
  answer_source_save(true);
  assert(failures == 1 && source_save_active() && !processing_screen_visible);
  answer_source_save(false);
  assert(!source_save_active() && !ui_surface_exclusive && slot.pitch_q8 == 242);
  source_save = source_save_t::tempo;
  answer_source_save(false);
  assert(tempo_decision == -1);
  save_ok = true;
  source_save = source_save_t::tempo;
  answer_source_save(true);
  assert(tempo_decision == 1 && !source_save_active());
  source_save = source_save_t::commit;
  answer_source_save(true);
  assert(commits == 1 && !source_save_active());
  available = 5 * 1024 * 1024;
  strcpy(slot.file_path, "/sampler/projects/test_assets/pad01.wav");
  slot.hold_enabled = false;
  source_save = source_save_t::preview;
  answer_source_save(true);
  assert(pitch_preview == pitch_preview_t::requested);
  for (int i = 0; i < 500 && previews == 1; ++i) { tick(); }
  assert(previews == 2 && stretch_ready(slot, bpm));
  slot.hold_enabled = true;
  source_save = source_save_t::preview;
  answer_source_save(true);
  assert(previews == 2 && pitch_preview == pitch_preview_t::idle);
  slot.pitch_q8 = 256;
  tick(); // Resume the idle worker after the tempo change.
  tick();
  assert(!asset.stretched);
}
'''
with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "test"
    subprocess.run(["c++", "-std=c++17", "-I", str(root), "-x", "c++", "-", "-o", str(binary)],
                   input=source, text=True, check=True)
    subprocess.run([str(binary)], check=True)
print("PASS: offline stretch pitch, timing, SD, memory, playback, cancellation, tempo batches and project save confirmation")
