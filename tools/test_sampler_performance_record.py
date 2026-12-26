"""Exercise firmware capture, batching and WAV finalization with simulated SD writes."""
from pathlib import Path
import subprocess
import tempfile

src = Path(__file__).resolve().parents[1] / "main/sampler"
audio = (src / "sampler_audio.cpp").read_text()
app = (src / "sampler_app.cpp").read_text()


def part(source, first, end):
    start = source.index(first)
    return source[start:source.index(end, start)]


assert 'SD %lu ms / GAP' not in app
start = part(app, 'static bool begin_performance_recording(void)\n{', 'static void finish_performance_recording(void)\n{')
for blocking in ('ensure_sampler_sd_dirs', 'removeFile', 'write_performance_wav_header', 'malloc(', 'xTaskCreate'):
    assert blocking not in start
assert 'mediaGeneration()' in start

test = r'''
using TaskHandle_t = void*;
using TickType_t = unsigned;
constexpr int pdTRUE=1, portMAX_DELAY=-1;
unsigned pdMS_TO_TICKS(unsigned ms){return ms;}
void vTaskDelay(unsigned ms);
bool simulate=false;
void ulTaskNotifyTake(int,int){ if(!simulate) throw 1; simulate=false; }
void advance(unsigned ms);
#include <atomic>
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <vector>
struct { uint32_t now=0; uint32_t millis(){return now;} struct { void printf(const char*, ...) {} } Log; } M5;
void write_u16_le(uint8_t* dst, uint16_t x){ memcpy(dst,&x,2); }
void write_u32_le(uint8_t* dst, uint32_t x){ memcpy(dst,&x,4); }
struct sampler_audio_t {
 static constexpr unsigned sample_rate = 48000;
 static bool startOutputStreamCapture(int16_t*,uint32_t);
 static void stopOutputStreamCapture();
 static bool outputStreamCaptureOverflowed();
 static bool outputStreamCaptureActive();
 static uint32_t readOutputStreamCapture(int16_t*,uint32_t,uint32_t);
};
namespace kp {
struct {
 std::vector<uint8_t> data;
 int writes = 0;
 bool fail = false;
 uint32_t generation=1;
 uint32_t mediaGeneration(){return generation;}
 bool isMounted(){return true;}
 bool slow = false;
 bool closeRecording(){return true;}
 int appendRecording(const char*,const uint8_t* p,size_t n){
   if(fail) return -1;
   if(slow) advance(writes%40==0 ? 329 : 6);
   if(writes++) assert(data.size()%512==0);
   data.insert(data.end(),p,p+n);
   return n;
 }
 int saveFromMemoryToFile(const char*,const uint8_t* p,size_t n){
   data.assign(p,p+n); writes=0; return n;
 }
 int patchFromMemoryToFile(const char*,size_t,const uint8_t* p,size_t n){
   memcpy(data.data(),p,n); return n;
 }
 void removeFile(const char*){data.clear();}
} storage_sd;
}
struct sampler_music_player_t {static bool hasTrack(){return false;}};
void xTaskNotifyGive(TaskHandle_t){}
void request_header_draw(){}
'''
test += part(audio,'struct output_capture_t {','static inline uint32_t pitch_step_fp')
test += part(audio,'bool sampler_audio_t::startOutputStreamCapture','static inline void capture_output_frame')
test += part(audio,'static inline void capture_output_frame','\n}') + '\n}\n'
test += part(app,'static constexpr uint32_t performance_record_ring_frames','static bool loop_quantize_enabled')
test += part(app,'static bool write_performance_wav_header(const char* path, uint32_t data_bytes)\n{','static bool next_performance_record_path')
test += part(app,'static void finish_performance_recording(void)\n{','static bool save_pending_performance_recording')
test += part(app,'static bool write_performance_block(bool flush_tail)','static bool prepare_performance_recording(void)')
test += start
test += r'''
static int produced=0;
constexpr int duration=48000*60+123;
void advance(unsigned ms){
 M5.now+=ms;
 for(unsigned i=0;i<ms*48 && produced<duration;i++){
   int v=(produced++%30000)*65536;
   capture_output_frame(v,v);
 }
 if(produced==duration) sampler_audio_t::stopOutputStreamCapture();
}
void vTaskDelay(unsigned ms){advance(ms);}
int main(){
 static int16_t ring[performance_record_ring_frames], buf[performance_record_write_frames];
 performance_record_write_buffer=buf;
 auto& sd=kp::storage_sd;
 // Run the actual worker loop without any foreground service for a minute.
 // Inject 329 ms stalls during SD writes while the producer keeps running.
 performance_record_ring=ring;
 assert(!begin_performance_recording()); // different SD generation
 performance_record_media_generation=sd.generation;
 assert(begin_performance_recording());
 assert(performance_writer_busy && performance_record_active && sd.data.empty());
 simulate=sd.slow=true;
 try {performance_writer_entry(nullptr);} catch(int) {}
 assert(!performance_writer_busy && produced==duration);
 assert(!sampler_audio_t::outputStreamCaptureOverflowed());
 sd.slow=false;
 finish_performance_recording();
 while(performance_record_writer_step()){}
 assert(performance_record_done && sd.data.size()==44+duration*2);
 for(int i=0;i<duration;i++){
   int16_t v; memcpy(&v,sd.data.data()+44+2*i,2); assert(v==i%30000);
 }
 printf("Worker: %d frames intact with 329 ms stalls and no UI service\n",produced);
 performance_record_data_bytes=0;
 performance_record_done=false;
 // Simulate the UI getting one recording service slot every 5120 frames
 // (106.7 ms). The previous single-block service loses 1024 frames per slot.
 assert(sampler_audio_t::startOutputStreamCapture(ring,performance_record_ring_frames));
 performance_record_active=true;
 sd.data.clear();
 int full_at=0;
 for(int i=1;i<=48000*11;i++){
   capture_output_frame(0,0);
   if(sampler_audio_t::outputStreamCaptureOverflowed()){full_at=i;break;}
   if(i%5120==0)performance_record_writer_step();
 }
 assert(full_at>48000*9 && full_at<48000*11);
 printf("Single-block overflow at %.3f s\n",full_at/48000.);
 for(int frames:{1,4073,4074,4075,8170,96001,480000*6+123,110000,4096}){
   sd.fail=frames==4096;
   performance_record_data_bytes=0;
   performance_record_active=true;
   performance_record_done=false;
   sd.data.clear();
   assert(sampler_audio_t::startOutputStreamCapture(ring,performance_record_ring_frames));
   for(int i=0;i<frames;i++){
     int v=(i%30000)*65536;
     capture_output_frame(v,v);
     if(i%5120==0 && frames!=110000){
       M5.now+=107;
       drain_performance_recording();
     }
   }
   if(frames<4074) assert(sd.data.empty());
   finish_performance_recording();
   while(performance_record_writer_step()){}
   assert(performance_record_done);
   if(sd.fail){assert(performance_record_failed && performance_record_sd_error); continue;}
   if(frames==110000){
     assert(sampler_audio_t::outputStreamCaptureOverflowed());
     assert(!performance_record_failed && sd.data.size()==44+2*(performance_record_ring_frames-1));
     frames=performance_record_ring_frames-1;
   }
   assert(!performance_record_failed && sd.data.size()==44+2*frames);
   assert(sd.writes==(2*frames+44+8191)/8192);
   uint32_t bytes; memcpy(&bytes,sd.data.data()+40,4); assert(bytes==2*frames);
   for(int i=0;i<frames;i++){
     int16_t v; memcpy(&v,sd.data.data()+44+2*i,2); assert(v==i%30000);
   }
 }
}
'''
with tempfile.TemporaryDirectory() as tmp:
    exe = str(Path(tmp) / "rec")
    subprocess.run(["c++", "-std=c++17", "-x", "c++", "-", "-o", exe],
                   text=True, input=test, check=True)
    subprocess.run([exe], check=True)
print("PASS: performance recording PCM, ring wrap, aligned writes, stop tail and SD failure")
