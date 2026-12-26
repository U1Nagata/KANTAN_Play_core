"""Exercise Full launches against the firmware grid and deferred live dispatcher."""
import pathlib
import subprocess
import tempfile
from test_sampler_pcm_render import ROOT, function

app = (ROOT / "main/sampler/sampler_app.cpp").read_text()
code = r"""
#include <algorithm>
#include <cassert>
#include <cstdint>
namespace def::pad { constexpr int pad_count=1; }
enum class sampler_mode_t { mode_play, mode_rec };
enum class beat_format_t { none, audio, pattern };
enum class mixer_part_t { sampler };
auto current_mode=sampler_mode_t::mode_play;
auto beat_format=beat_format_t::audio;
uint32_t loop_length_msec=2000, loop_prev_pos_ms, edge, steps=16;
uint8_t loop_swing_amount=0;
bool loop_quantize_enabled=true, loop_playing=true, loop_length_fixed=true;
bool sample_whole_loop_active[1],sample_grid_loop_active[1],sample_voice_live[1];
bool loop_deferred_live_full[1],loop_deferred_live_pad[1];
uint32_t loop_deferred_live_pos_ms[1],loop_deferred_live_due_ms[1];
uint16_t loop_deferred_live_layer[1],sample_sounding_layer[1];
struct { uint32_t time; uint32_t millis(){return time;} } M5;
uint32_t performance_event_time(){return edge;}
uint32_t loop_pos_ms(uint32_t time){return time%loop_length_msec;}
uint32_t loop_quantize_steps(){return steps;}
int16_t data[48000];
struct {
  bool loop_enabled=true, loop_whole_sample=true, hold_enabled=false, reverse=false;
  uint32_t sample_rate=48000, frames=24000;
  uint16_t volume_q8=256,pitch=256,tune=4096;
  int16_t* pcm=data+100;
  bool isValid()const{return true;}
  uint32_t playFrames()const{return frames;}
  uint32_t playStart()const{return 0;}
} slot;
namespace sampler_pool_t { auto* slot=&::slot; }
auto sample_playback_view(const decltype(slot)& s){return s;}
auto sample_synth_pitch_scale_q12(const decltype(slot)& s){return s.tune;}
int mixer_scaled_volume_q8(mixer_part_t,int v){return v;}
uint32_t offset, attacks;
namespace sampler_audio_t {
bool play(int,const int16_t* pcm,uint32_t frames,uint32_t,bool loop,bool reverse,int,int,uint32_t start){
  assert(loop && pcm==slot.pcm && frames==slot.frames && reverse==slot.reverse);
  offset=start; ++attacks; return true;
}
void setVoicePitchScaleQ12(int,int){}
}
void choke_other_sample_pads(int){}
void arm_live_chop_override(int){}
void stop_sample_grid_loop(int,bool=true){sample_whole_loop_active[0]=false;}
void start_sample_grid_loop(int,uint32_t){assert(false);}
bool play_sample_sustain_voice(int,bool){return false;}
void play_sample_once(int){assert(false);}
static void trigger_pad(int,uint32_t=0);
"""
for name in (
    "uint32_t loop_base_grid_pos_ms(", "uint32_t loop_quantize_grid_pos_ms(",
    "uint32_t loop_quantize_grid_pos_ms(uint32_t index, uint32_t length_ms,\n                                          uint32_t steps)\n{",
    "bool loop_grid_transport_active(", "uint32_t loop_forward_distance_ms(",
    "bool loop_event_crossed(", "uint32_t beat_point_grid(",
    "void play_sample_whole_loop(", "void trigger_pad(int pad, uint32_t full_late_ms) {",
    "bool trigger_quantized_full_pad(",
):
    code += function(app, "static " + name) + "\n"

start = app.index("  for (int i = 0; !repeating && i < (int)def::pad::pad_count; ++i) {\n    if (loop_deferred_live_pad[i]")
code += "void dispatch(uint32_t pos){bool repeating=false;uint32_t now=pos;\n"
code += app[start:app.index("\n}", start)+2]
code += r"""
bool tap(uint32_t when,uint32_t latency=0){
  edge=when;M5.time=when+latency;loop_prev_pos_ms=loop_pos_ms(M5.time);
  return trigger_quantized_full_pad(0);
}
int main(){
  assert(tap(1000) && attacks==1 && offset==0);
  assert(tap(1070) && !sample_whole_loop_active[0]);
  assert(tap(1015) && offset==720 && attacks==2);
  assert(tap(1040) && tap(1016) && loop_deferred_live_pos_ms[0]==1125);
  dispatch(1124);assert(attacks==2);
  dispatch(1128);assert(attacks==3 && offset==144);
  assert(tap(1210) && tap(1990));dispatch(2);
  assert(attacks==4 && offset==96);
  assert(tap(5) && tap(1999,5) && offset==192);
  assert(tap(21) && tap(30) && tap(50));dispatch(126);
  assert(attacks==5 && !loop_deferred_live_pad[0]);
  slot.reverse=true;slot.pitch=128;slot.tune=4608;
  assert(tap(1010) && offset==270);
  assert(tap(1060));slot.frames=200;
  assert(tap(1010) && offset==70);
  assert(tap(1040));loop_swing_amount=100;
  assert(tap(1110) && loop_deferred_live_pos_ms[0]==loop_quantize_grid_pos_ms(9,2000,16));
  assert(tap(1120));loop_swing_amount=0;
  beat_format=beat_format_t::pattern;steps=64;
  assert(tap(1008) && loop_deferred_live_pos_ms[0]==1031);
  assert(tap(1010));loop_quantize_enabled=false;assert(!tap(1010));
  loop_quantize_enabled=true;loop_playing=false;assert(!tap(1010));
  loop_playing=true;beat_format=beat_format_t::none;assert(!tap(1010));
  beat_format=beat_format_t::audio;current_mode=sampler_mode_t::mode_rec;assert(!tap(1010));
  current_mode=sampler_mode_t::mode_play;slot.loop_whole_sample=false;assert(!tap(1010));
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = pathlib.Path(tmp) / "full.cpp"
    path.write_text(code)
    subprocess.run(["c++", "-std=c++17", str(path), "-o", str(path.with_suffix(""))], check=True)
    subprocess.run([str(path.with_suffix(""))], check=True)
print("PASS: Full grid launch, late cursor, swing, wrap, reverse, tuning, toggle and bypass")
