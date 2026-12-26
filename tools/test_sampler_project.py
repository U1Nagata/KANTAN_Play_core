"""Round-trip KTPROJ using the firmware's writer, reader, pools and Web validator."""
from pathlib import Path
import subprocess
import tempfile
import json
import zlib

root = Path(__file__).resolve().parents[1]
src = root / 'main/sampler'
include = next((root / '.pio/libdeps').glob('sampler*/ArduinoJson/src/ArduinoJson.h')).parent
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    projects = json.loads((root/'docs/sampler-ui/library/projects.json').read_text())
    names = [str(root/'docs/Sample_Sound'/item['file']) for item in projects]
    (work/'M5Unified.h').write_text('#include <cstdio>\n#include <cstdlib>\nstruct {void delay(int){}} M5;')
    (work/'file_manage.hpp').write_text(r'''
#include <cstdio>
#include <sys/stat.h>
#include <cstring>
namespace kanplay_ns {
struct storage_read_stream_t { FILE* f; size_t size; };
struct storage {
bool beginStorage(){return true;}
int getFileSize(const char*p){struct stat s;return stat(p,&s)?-1:s.st_size;}
bool openReadStream(const char*p,storage_read_stream_t*s){s->size=getFileSize(p);return (s->f=fopen(p,"rb"))!=nullptr;}
int readStream(storage_read_stream_t*s,uint8_t*d,size_t n){return fread(d,1,n,s->f);}
bool seekStream(storage_read_stream_t*s,size_t n){return !fseek(s->f,n,SEEK_SET);}
void closeReadStream(storage_read_stream_t*s){fclose(s->f);}
int loadFromFileToMemory(const char*p,uint8_t*d,size_t n){FILE*f=fopen(p,"rb");int r=fread(d,1,n,f);fclose(f);return r;}
int saveFromMemoryToFile(const char*p,const uint8_t*d,size_t n,const char*m="wb"){FILE*f=fopen(p,m);int r=fwrite(d,1,n,f);fclose(f);return r;}
int appendFromMemoryToFile(const char*p,const uint8_t*d,size_t n){return saveFromMemoryToFile(p,d,n,"ab");}
bool fail_publish=false;
bool renameFile(const char*p,const char*q){
  if(fail_publish && strstr(p,".tmp"))return false;
  return !rename(p,q);
}
void removeFile(const char*p){remove(p);}
} storage_sd;
}
''')
    (work/'container.cpp').write_text((src/'sampler_ktkit.cpp').read_text().replace('../file_manage.hpp','file_manage.hpp'))
    (work/'test.cpp').write_text(r'''
#include <ArduinoJson.h>
#include <cassert>
#include <fstream>
#include "container.cpp"
#include "sampler_pool.hpp"
namespace sampler_ns {
enum class synth_tone_source_t { general_midi,pad,file,kantan_synth };
constexpr int project_format_version=11, loop_section_max=4, loop_event_max=512;
int ticks=0;
void tick_kit_save(){++ticks;}
uint8_t* temp_alloc(size_t n){return (uint8_t*)malloc(n);}
int16_t* audio_pcm_alloc(size_t n){return (int16_t*)malloc(n);}
int tuning_scale_q12_from_cents_x10(int){return 4096;}
#include "sampler_project.inl"
}
using namespace sampler_ns;
int main(int argc, char** argv){
  assert(argc > 1);
  for(int i=1;i<argc;++i){
    const char* path=argv[i];
    project_reader_t reader;
    JsonDocument project;
    assert(reader.open(path));
    assert(!deserializeJson(project, reader.package.project_json.get(), reader.package.project_json_size));
    assert(reader.check(project,false));
  }
  assert((ktkit_crc32((const uint8_t*)"123456789",9)^0xffffffffu)==0xcbf43926);
  std::vector<int16_t> pcm(240001), other(16000, 4321);
  for(size_t i=0;i<pcm.size();++i) pcm[i]=i%1024;
  project_writer_t w;
  auto id=w.add(pcm.data(),pcm.size(),48000);
  assert(id==w.add(pcm.data(),pcm.size(),48000));
  JsonDocument doc;
  assert(!deserializeJson(doc,R"({"kind":"project","version":11,"resume":false,
    "samples":[{"internalPad":0,"file":"ktproj:1","sliceFrames":500,"assetOffsetFrames":5},
               {"internalPad":8,"file":"ktproj:1","sliceFrames":800,"assetOffsetFrames":650}],
    "beat":{"format":"pattern","pads":[{"internalPad":4,"file":"ktproj:2"}]},
    "loop":{"sections":[{"events":[{"pos":123,"velocity":110}]}]},
    "synth":{"bass":{"source":3,"file":"ktproj:1","layer2":{"file":"ktproj:1"}},
             "melody":{"source":1},"chord":{"source":0}}})"));
  assert(w.add(other.data(),other.size(),48000)=="ktproj:2");
  synth_layer_slot_t l;
  l.start_frame=23;l.end_frame=2000;l.synth_attack_ms=512;l.base_note=48;
  write_project_layer(doc["synth"]["bass"]["layer2"].as<JsonObject>(),l);
  assert(w.write("test.ktproj",doc) && ticks>50);
  project_reader_t r;
  assert(r.open("test.ktproj") && r.package.checksum==w.checksum);
  assert(!deserializeJson(doc,r.package.project_json.get(),r.package.project_json_size) && r.check(doc,false));
  assert(doc["loop"]["sections"][0]["events"][0]["velocity"]==110);
  assert(r.pcm[0] && r.pcm[1]);
  auto* shared=r.acquire(*r.find("ktproj:1"));
  assert(shared && !memcmp(shared->pcm,pcm.data(),pcm.size()*2));
  assert(sampler_pool_t::loadSharedSlice(0,"one",shared,5,500,48000));
  assert(sampler_pool_t::loadSharedSlice(8,"two",shared,650,800,48000));
  sampler_pool_t::attachProjectLayer(2,false,shared,48000,"bass");
  sampler_pool_t::attachProjectLayer(2,true,shared,48000,"bass");
  auto& layer=sampler_pool_t::synth_layer2[2];
  restore_project_layer(layer,doc["synth"]["bass"]["layer2"]);
  assert(layer.start_frame==23 && layer.base_note==48 && layer.synth_attack_ms==512);
  assert(shared->references==4);
  free(r.pcm[1]);r.pcm[1]=nullptr; // Force low-memory reread.
  assert(beat_pool_t::loadPcmOwned(4,"beat",r.take(*r.find("ktproj:2")),16000,48000,false,true));
  assert(beat_pool_t::slot[4].pcm[0]==4321);
  sampler_pool_t::eraseSynth(2); sampler_pool_t::erase(0);sampler_pool_t::erase(8);beat_pool_t::clear();
  assert(!sampler_pool_t::usedBytes());
  doc["samples"][0]["file"]="/external.wav";assert(!r.check(doc,false));
  doc["samples"][0]["file"]=id;doc["music"]["file"]="a.wav";assert(!r.check(doc,false));
  doc.remove("music");doc["samples"][0]["assetOffsetFrames"]=240000;assert(!r.check(doc,false));
  doc["samples"][0]["assetOffsetFrames"]=0;
  doc["beat"]["pads"].to<JsonArray>();doc["beat"]["format"]="audio";
  doc["loop"]["background"]["file"]="ktproj:2";
  assert(r.check(doc,false));
  // Refuse an interrupted replacement without losing the original.
  kanplay_ns::storage_sd.fail_publish=true;
  assert(!w.write("test.ktproj",doc));
  kanplay_ns::storage_sd.fail_publish=false;
  project_reader_t original;
  assert(original.open("test.ktproj") && original.package.checksum==r.package.checksum);
  // A project with just built-in programs has no PCM table or payload.
  doc["samples"].to<JsonArray>();
  doc["beat"]["format"]="none";
  doc["loop"].remove("background");
  doc["synth"]["bass"].to<JsonObject>()["source"]=0;
  doc["synth"]["melody"]["source"]=0;
  project_writer_t empty;
  assert(empty.write("empty.ktproj",doc));
  project_reader_t silent;
  assert(silent.open("empty.ktproj") && silent.check(doc,false));
  assert(silent.package.assets.empty());
  ktkit_package_t pack;
  assert(!ktkit_open_validate("test.ktproj",ktkit_kind_t::sampler,UINT32_MAX,pack));
  std::ifstream in("test.ktproj",std::ios::binary);
  std::string bytes((std::istreambuf_iterator<char>(in)),{});
  for(size_t at:{size_t(0),size_t(40),bytes.size()-1}){
    auto bad=bytes;bad[at]^=1;
    std::ofstream("bad.ktproj",std::ios::binary)<<bad;
    project_reader_t damaged;assert(!damaged.open("bad.ktproj"));
  }
  for(auto k:{ktkit_kind_t::sampler,ktkit_kind_t::beat}){
    assert(ktkit_write_atomic("kit",k,(const uint8_t*)"{}",2,w.assets));
    assert(ktkit_open_validate("kit",k,UINT32_MAX,pack));
  }
}
''')
    subprocess.run(['c++','-std=c++17','-O2','-DKANPLAY_SAMPLER','-DM5UNIFIED_PC_BUILD',
                    '-I.', '-I'+str(src), '-I'+str(include), 'test.cpp',str(src/'sampler_pool.cpp'),
                    '-o','test'],cwd=work,check=True)
    subprocess.run(['./test',*names],cwd=work,check=True)
    data=(work/'test.ktproj').read_bytes()
    assert data[:8]==b'KTPROJ\r\n' and zlib.crc32(data[36:])==int.from_bytes(data[32:36],'little')
    app=(root/'docs/sampler-ui/app.js').read_text()
    (work/'test.mjs').write_text('import {crc32IsoHdlc} from '+json.dumps((root/'docs/sampler-ui/converter/ktsynth.js').as_uri())+';\n'+
        app[app.index('  async function checkProjectFile'):app.index('  async function uploadFile(')]+
        app[app.index('  function cleanProjectName'):app.index('  function cleanKitName')]+'''
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
await checkProjectFile(new Blob([readFileSync('test.ktproj')]));
await checkProjectFile(new Blob([readFileSync('empty.ktproj')]));
await assert.rejects(checkProjectFile(new Blob([readFileSync('bad.ktproj')])));
assert.equal(cleanProjectName('New.json','old.ktproj'),'New.ktproj');
assert.equal(cleanProjectName('New.ktproj','old.json'),'New.json');
''')
    subprocess.run(['node','test.mjs'],cwd=work,check=True)
    print('PASS: KTPROJ firmware and Web round trip, PCM sharing, fallback, layers, Beat, corruption and Kit compatibility')
