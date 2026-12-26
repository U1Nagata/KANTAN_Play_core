"""Exercise the actual SD selectors on a temporary directory tree."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
app = (root/'main/sampler/sampler_app.cpp').read_text()
storage = (root/'main/file_manage.cpp').read_text()
def block(source, start, end):
    a = source.index(start)
    return source[a:source.index(end, a)]

source = r'''
#include <cassert>
#include <vector>
#include <string>
#include <fstream>
#include <algorithm>
#include <filesystem>
#include "sampler_sd_browser.hpp"
#define M5UNIFIED_PC_BUILD 1
#define M5_LOGD(...)
namespace fs = std::filesystem;
namespace kp {
struct file_info_string_t { std::string filename; size_t filesize; };
struct storage_sd_t {
  bool isMounted(){return true;}
  void spi_lock(){}
  void spi_unlock(){}
  int getFileList(std::vector<file_info_string_t>&,const char*,const char*);
  int getDirectoryList(std::vector<file_info_string_t>&,const char*);
} storage_sd;
''' + block(storage, 'int storage_sd_t::getFileList(', 'bool storage_sd_t::makeDirectory(') + r'''
}
using namespace sampler_ns;
const uint8_t factory_project_json[] = {1}, sizeof_factory_project_json[] = {1};
const uint8_t kantan_00_project_json[] = {2}, sizeof_kantan_00_project_json[] = {1};
enum class ktkit_kind_t { sampler, beat };
bool ktkit_read_kind(const char* path,ktkit_kind_t& kind){
  std::ifstream file(path+1);
  kind=file.get()=='B'?ktkit_kind_t::beat:ktkit_kind_t::sampler;
  return file.good();
}
struct preset { const char* name; bool available() const { return true; } };
preset builtin_ktsynths[]={{"Keys"}},beat_catalog[]={{"Beat"}};
struct {const char* file;} builtin_audio_beats[]={{"Audio"}};
const int builtin_audio_beat_count=1;
bool kit_dialog_is_beat=false;
size_t menu_cursor=0;
char sampler_sd_folders[3][80]={};
int clears=0;
std::string error;
void clear_menu_preview(){++clears;}
void save_sampler_folder_settings(){}
void show_status_message(const char* msg,int,bool){error=msg;}
void menu_back(){}
void menu_sound_navigate(int){}
void draw_menu_page_transition(int){}
void draw_menu_keypad(){}
bool sampler_menu_is_japanese(){return false;}
void sort_builtin_menu_files(size_t,size_t){}
''' + block(app, 'enum class kit_edit_state_t', 'static menu_page_t music_select_return_page') + block(app,'static kit_edit_state_t kit_edit_state =','// A performance-surface Import') + block(app,'static bool has_lower_suffix(const std::string& n, const char* suffix)\n{','// Stored paths') + r'''
#include "sampler_sd_browser.inl"
bool has(const std::string& name){
  for(auto& row:kit_wav_list) if(row.filename==name) return true;
  return false;
}
bool enter(const std::string& name) {
  menu_cursor=0;
  while(menu_cursor<kit_wav_list.size() && kit_wav_list[menu_cursor].filename!=name) ++menu_cursor;
  assert(menu_cursor<kit_wav_list.size());
  return navigate_sd_menu(false);
}
int main(){
  using namespace sd_browser;
  using S=kit_edit_state_t;
  const S states[]={S::select_wav,S::select_bgm_wav,S::select_kit_file,S::select_project_file,S::select_music_file,S::select_synth_file};
  synth_file_kind=synth_file_kind_t::kantan_synth;
  for(int i=0;i<player;++i){
    auto kind=kind_t(i);
    kit_edit_state=states[i];
    std::string base=roots[i]+1, sub=base+"/音源/Drums.wav";
    fs::create_directories(sub+"/Empty");
    fs::create_directories(base+"/.hidden");
    fs::create_directories(base+"/set_assets");
    for(auto file:{"a.WAV","b.MP3","c.MID","d.midi","e.json","f.ktkit","g.ktkit","h.ktsynth","i.KTPROJ","x.txt"})
      std::ofstream(sub+"/"+file)<<(file[0]=='g'?'B':'S');
    open_sd_menu(kind,true);
    assert(!has(".hidden/") && !has("..") && !navigate_sd_menu(true));
    assert(has("set_assets/")== (kind!=kit && kind!=project));
    assert(enter("音源/") && has("Drums.wav/") && !has("Drums.wav"));
    assert(enter("Drums.wav/") && kit_wav_list[0].filename==".." && kit_wav_list[1].filename=="Empty/");
    assert(!has("x.txt") && !has("builtin:Keys") && !has("builtin-project:KANTAN_01") && !has("builtin-project:KANTAN_00"));
    assert(has("a.WAV")== (kind==music||kind==beat||kind==sample));
    assert(has("b.MP3")==has("a.WAV") && has("c.MID")== (kind==beat) && has("d.midi")== (kind==beat));
    assert(has("i.KTPROJ")== (kind==project));
    assert(has("e.json")== (kind==project||kind==kit) && has("f.ktkit")== (kind==kit) && !has("g.ktkit"));
    assert(has("h.ktsynth")== (kind==synth));
    const auto file=kit_wav_list.back().filename;
    assert(!enter(file) && std::string(kit_wav_dir)=="/"+sub);
    assert(enter("Empty/") && kit_wav_list.size()==1 && enter(".."));
    assert(kit_wav_list[menu_cursor].filename=="Empty/");
    open_sd_menu(kind,true);
    assert(std::string(kit_wav_dir)=="/"+sub);
    if(kind==kit){kit_dialog_is_beat=true;open_sd_menu(kind,true);assert(has("g.ktkit")&&!has("e.json")&&!has("f.ktkit"));}
    if(kind==synth){synth_file_kind=synth_file_kind_t::sample_file;open_sd_menu(kind,true);assert(has("a.WAV")&&!has("h.ktsynth"));}
    assert(navigate_sd_menu(true) && kit_wav_list[menu_cursor].filename=="Drums.wav/");
    assert(navigate_sd_menu(true) && !navigate_sd_menu(true));
    last_sd_folder[i]="/"+sub+"/missing";
    open_sd_menu(kind,true);
    assert(last_sd_folder[i]==roots[i]);
  }
  assert(!valid_dir(music,"/sampler/music/../samples") && !valid_dir(sample,"/sampler/samples2"));
  assert(!valid_dir(beat,"/sampler/loops/"+std::string(96,'x')));
  open_sd_menu(project,false);
  assert(kit_wav_list.size()==2);
  auto first=find_builtin_project(kit_wav_list[0].filename);
  auto second=find_builtin_project(kit_wav_list[1].filename);
  assert(first && std::string(first->name())=="KANTAN_01" && first->json==factory_project_json);
  assert(second && std::string(second->name())=="KANTAN_00" && second->json==kantan_00_project_json);
  assert(!find_builtin_project("KANTAN_00.ktproj"));
  open_sd_menu(project,true);
  assert(has("builtin-project:KANTAN_01") && has("builtin-project:KANTAN_00"));
  include_beat_presets=true; open_sd_menu(beat,false);assert(has("pattern:Beat"));
  synth_file_kind=synth_file_kind_t::kantan_synth;
  open_sd_menu(synth,false);assert(has("builtin:Keys"));
  kit_edit_state=S::select_music_file;
  std::ofstream("root.MP3");
  fs::create_directories("other/deep");
  std::ofstream("other/deep/take.wav");
  std::ofstream("other/deep/ignore.ktproj");
  open_sd_menu(player,true);
  assert(std::string(kit_wav_dir)=="/sampler" && has("..") && has("projects/"));
  assert(navigate_sd_menu(true));
  assert(has("root.MP3") && !has("..") && !navigate_sd_menu(true));
  assert(enter("other/") && enter("deep/") && has("take.wav") && !has("ignore.ktproj"));
  assert(!enter("take.wav") && join(kit_wav_dir,"take.wav")=="/other/deep/take.wav");
  assert(navigate_sd_menu(true) && navigate_sd_menu(true) && !navigate_sd_menu(true));
  assert(kit_wav_list[menu_cursor].filename=="other/" && join("/","a.wav")=="/a.wav");
  assert(!valid_dir(player,"/../other") && !valid_dir(player,"//other"));
  assert(enter("sampler/") && enter("projects/") && has("set_assets/"));
  open_sd_menu(player,true);
  assert(std::string(kit_wav_dir)=="/sampler");
  fs::rename("sampler","elsewhere");
  open_sd_menu(player,true);
  assert(std::string(kit_wav_dir)=="/" && has("root.MP3"));
  assert(clears>0);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    binary=Path(tmp)/'browser'
    subprocess.run(['c++','-std=c++17','-I',str(root/'main/sampler'),'-x','c++','-','-o',str(binary)],input=source,text=True,check=True)
    subprocess.run([str(binary)],cwd=tmp,check=True)
print('PASS: SD navigation, file filters, parent cursor, empty/deleted folders and offline presets')
