// Exercise the firmware parser on a generated SMF without a device or SD card.
import { readFileSync, mkdtempSync, rmSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import assert from 'node:assert/strict';
import { test } from 'node:test';

const source = readFileSync(new URL('../main/sampler/sampler_app.cpp', import.meta.url), 'utf8');
function functionBody(signature) {
  const start = source.indexOf(signature);
  assert.ok(start >= 0, signature);
  return source.slice(start, source.indexOf('\n}\n', start) + 2);
}

test('firmware MIDI parser applies GM and chromatic mapping and retains Bass pitch and gates', () => {
  const start = source.indexOf('struct beat_pattern_event_t {');
  const end = source.indexOf('static void normalize_beat_pattern_events', start);
  const cpp = `
#include <algorithm>
#include <cassert>
#include <cctype>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <vector>
constexpr uint8_t beat_velocity_default = 110;
constexpr size_t loop_event_max = 512;
constexpr uint32_t loop_min_length_ms = 10, pattern_beat_max_sec = 8;
constexpr uint8_t beat_midi_note_map[] = {36,38,37,39,42,44,45,50,54,49,51,46};
namespace def::pad { constexpr uint8_t pad_count = 12; }
namespace kp {
std::vector<uint8_t> file;
struct Storage {
  bool beginStorage() { return true; }
  int getFileSize(const char*) { return file.size(); }
  int loadFromFileToMemory(const char*, uint8_t* dst, size_t n) {
    memcpy(dst, file.data(), n);
    return n;
  }
} storage_sd;
}
auto temp_alloc(size_t n) { return (uint8_t*)malloc(n); }
uint8_t sanitize_beat_velocity(uint8_t v) { return v; }
${source.slice(start, end)}
${functionBody('static void normalize_beat_pattern_events(')}
${functionBody('static uint8_t beat_order_for_midi_note(uint8_t note)\n{')}
${functionBody('static bool parse_midi_beat_file(const char* path, parsed_beat_pattern_t* pattern,\n                                uint8_t start_note, bool* used_notes, bool* has_channel_10,')}
void track(std::initializer_list<uint8_t> data) {
  kp::file.insert(kp::file.end(), {'M','T','r','k',0,0,0,(uint8_t)data.size()});
  kp::file.insert(kp::file.end(), data);
}
int main() {
  kp::file = {'M','T','h','d',0,0,0,6,0,1,0,3,0,96};
  track({0,0x99,38,110,96,0x99,41,90,96,0x99,61,99,96,0xff,0x2f,0});
  track({0,0xff,3,4,'B','a','s','s',12,0x92,47,80,48,0x82,47,127,0,0xff,0x2f,0});
  track({0,0xc4,38,96,0x94,31,85,48,0x94,31,0,0,0xff,0x2f,0});
  parsed_beat_pattern_t pattern;
  assert(parse_midi_beat_file("test", &pattern, 36, nullptr, nullptr, -1));
  assert(pattern.events.size() == 2 && pattern.events[0].order == 2 &&
         pattern.events[1].order == 5 && pattern.skipped_notes);
  assert(pattern.bass_notes.size() == 2);
  assert(pattern.bass_notes[0].note == 47 && pattern.bass_notes[0].velocity == 80);
  assert(pattern.bass_notes[1].note == 31 && pattern.bass_notes[1].velocity == 85);
  for (const auto& note : pattern.bass_notes) assert(note.end_ms - note.start_ms == 250);
  assert(parse_midi_beat_file("test", &pattern, 0, nullptr, nullptr, 2));
  assert(pattern.events[0].order == 1 && pattern.bass_notes.size() == 1);
  assert(parse_midi_beat_file("test", &pattern, 0, nullptr, nullptr, -2));
  assert(pattern.bass_notes.empty());
}`;
  const dir = mkdtempSync(join(tmpdir(), 'midi-beat-test-'));
  try {
    const binary = join(dir, 'parser');
    const compile = spawnSync(process.env.CXX || 'c++',
      ['-std=c++17', '-x', 'c++', '-o', binary, '-'], {input:cpp, encoding:'utf8'});
    assert.equal(compile.status, 0, compile.error?.message || compile.stderr);
    const result = spawnSync(binary, [], {encoding:'utf8'});
    assert.equal(result.status, 0, result.stderr);
  } finally {
    rmSync(dir,{recursive:true});
  }
});
