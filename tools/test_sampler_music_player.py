#!/usr/bin/env python3
"""Run the SD player task one tick at a time. Use real WAV decoding and mock Helix."""
from pathlib import Path
import subprocess
import tempfile

from test_sampler_mp3_gapless import PREAMBLE

src = Path(__file__).resolve().parents[1] / "main/sampler"
player = (src / "sampler_music_player.cpp").read_text()
player = player[player.index('namespace sampler_ns {'):player.rindex('} // namespace sampler_ns')]
player = player.replace('  for (;;) {\n    if (player_task_exit)', '  {\n    if (player_task_exit)')
mock = PREAMBLE.split('namespace sampler_ns {')[0].replace('struct storage_t {', r'''
struct storage_t {
  bool beginStorage(){return true;}
  void endStorage(){}
  bool openReadStream(const char*,storage_read_stream_t* s){
    s->size=s->bytes.size();s->position=0;return true;
  }
  void closeReadStream(storage_read_stream_t*){}
''')
test = mock + r'''
#include "sampler_music_player.hpp"
#include "sampler_sd_browser.hpp"
#include "sampler_mp3_header.hpp"
#include <cmath>
#define ARDUINO 1
#define M5_LOGW(...)
#define heap_caps_malloc(n,caps) malloc(n)
#define vTaskDelete(arg) return
#define vTaskDelay(n)
#define xTaskCreatePinnedToCore(fn,name,n,arg,pri,handle,core) *handle=(void*)1
using TaskHandle_t=void*;
struct {void delay(int){} uint32_t millis(){return 1;}} M5;
constexpr int MAX_NCHAN=2, MAX_NGRAN=2, MAX_NSAMP=576;
constexpr int ERR_MP3_INDATA_UNDERFLOW=-1, ERR_MP3_MAINDATA_UNDERFLOW=-2, ERR_MP3_NONE=0;
using HMP3Decoder = int*;
HMP3Decoder MP3InitDecoder(){return new int(0);}
void MP3FreeDecoder(HMP3Decoder d){delete d;}
struct MP3FrameInfo {int bitsPerSample=16,nChans=1,samprate=48000,outputSamps=1152,bitrate=128000;};
void MP3GetLastFrameInfo(HMP3Decoder,MP3FrameInfo*){}
int MP3Decode(HMP3Decoder,unsigned char** p,int* left,int16_t* pcm,int){
  assert(*left>=384); *p+=384; *left-=384; std::fill_n(pcm,1152,123);return 0;
}
int read_source_tempo(kanplay_ns::storage_read_stream_t*){assert(false);return 0;}
std::string normalize_japanese_display_text(const char* s){return s;}
namespace sampler_audio_t {
constexpr int sample_rate=48000;
unsigned buffered=0;
bool playing=false;
unsigned deckStreamPlayedFrames(){return 0;}
unsigned deckStreamWritableFrames(){return 96000-buffered;}
unsigned deckStreamBufferedFrames(){return buffered;}
unsigned deckStreamUnderruns(){return 0;}
unsigned enqueueDeckStream(const int16_t* p,unsigned frames){
  assert(p[0]==123 && p[1]==123);buffered+=frames;return frames;
}
void setDeckStreamPlaying(bool b){playing=b;}
void attachDeckStream(int16_t*,unsigned){buffered=0;playing=false;}
void detachDeckStream(){}
}
''' + player + r'''
}
int main(){
  using namespace sampler_ns;
  namespace deck=sampler_audio_t;
  using P=sampler_music_player_t;
  using S=P::state_t;
  auto tick=[](){player_task(nullptr);};
  strcpy(current_path,"/sampler/music/old.mp3");
  strcpy(current_title,"old");
  duration_frames=480000;source_bpm_x100=11500;track_selected=true;player_state=S::ready;
  for(int kind=0;kind<4;++kind){
    auto& data=file_stream.bytes;
    data.clear();
    if(kind==0){
      const unsigned char wav[]={'R','I','F','F',44,0,0,0,'W','A','V','E','f','m','t',' ',
        16,0,0,0,1,0,1,0,128,187,0,0,0,119,1,0,2,0,16,0,'d','a','t','a',8,0,0,0,123,0,123,0,123,0,123,0};
      data.assign(wav,wav+sizeof(wav));
    } else if(kind==1) {
      data.resize(384*20);
      for(int i=0;i<20;i++) memcpy(data.data()+384*i,"\xff\xfb\x94\x00",4);
    }
    assert(P::load(kind==1?"/other/曲.MP3":"/take.wav",true));
    if(kind!=3){
      for(int i=0;i<30;++i)tick();
      if(kind==2) assert(P::state()==S::error);
      else {
        assert(P::isPlaying() && deck::playing && !P::keyAnalysisPending());
        P::playPause();tick();assert(P::state()==S::paused && !deck::playing);
        P::playPause();tick();assert(P::isPlaying());
        deck::buffered=0;tick();assert(!P::isPlaying() && !deck::playing);
        P::playPause();for(int i=0;i<30;++i)tick();assert(P::isPlaying());
      }
    }
    restoring_track=true;tick();
    assert(P::hasTrack() && !strcmp(P::path(),"/sampler/music/old.mp3"));
    assert(P::state()==S::ready && P::sourceBpmX100()==11500 && P::durationSeconds()==10);
    assert(!deck::playing && !source_open && !restoring_track);
  }
}
'''
with tempfile.TemporaryDirectory() as d:
    exe = str(Path(d) / 'test')
    subprocess.run(['c++','-std=c++17','-I',str(src),'-x','c++','-','-o',exe],
                   input=test,text=True,check=True)
    subprocess.run([exe],check=True)
print('PASS: SD playback, pause, EOF, replay, invalid file, immediate Back and track restore')
