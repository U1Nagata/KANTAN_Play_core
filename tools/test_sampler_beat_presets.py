#!/usr/bin/env python3
"""Static acceptance checks for the built-in Sampler Beat presets."""

from pathlib import Path
import re
import struct


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "main/sampler/sampler_app.cpp").read_text()
WEB = (ROOT / "docs/sampler-ui/app.js").read_text()
INDEX = (ROOT / "docs/sampler-ui/index.html").read_text()
WIFI = (ROOT / "main/task_wifi.cpp").read_text()


def block(pattern: str, text: str = SOURCE) -> str:
    match = re.search(pattern, text, re.S)
    assert match, f"missing source block: {pattern}"
    return match.group(1)


def hits(name: str) -> list[tuple[int, int, int]]:
    body = block(
        rf"static constexpr beat_pattern_hit_t builtin_{name}\[\]\s*=\s*\{{(.*?)\n\}};"
    )
    return [tuple(map(int, values)) for values in re.findall(
        r"\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}", body
    )]


def quoted_sources(array_name: str) -> list[list[str]]:
    bodies = re.findall(
        rf"static constexpr beat_sound_t {array_name}\[def::pad::pad_count\]\s*=\s*\{{(.*?)\n\}};",
        SOURCE,
        re.S,
    )
    assert bodies, f"missing Kit array: {array_name}"
    return [re.findall(r'\{\s*"([^"]+)"', body) for body in bodies]


metadata = block(
    r"static constexpr builtin_beat_pattern_t builtin_beat_patterns\[\]\s*=\s*\{(.*?)\n\};"
)
presets = re.findall(r'\{\s*"([^"]+)"\s*,\s*"[^"]+"\s*,\s*(\d+)\s*\}', metadata)
expected = [
    ("FOUR ON FLOOR", "120"),
    ("DISCO", "116"),
    ("POP", "100"),
    ("8 BEAT", "120"),
    ("HOUSE", "124"),
    ("HIP HOP", "88"),
    ("BREAK", "110"),
    ("FUNK", "104"),
    ("REGGAE", "82"),
]
assert presets == expected, f"unexpected preset order or tempo: {presets}"

for token, _bpm in presets:
    slug = token.lower().replace(" ", "")
    base = hits(f"pattern_{slug}")
    if token == "FOUR ON FLOOR":
        assert [(pad, tick) for pad, tick, _ in base] == [(0, 0), (0, 16), (0, 32), (0, 48)]
        continue
    fill = hits(f"fill_{slug}")
    assert base, f"{token}: empty pattern"
    assert any(order == 0 for order, _tick, _velocity in base), f"{token}: no Kick"
    assert any(order == 1 for order, _tick, _velocity in base), f"{token}: no Snare"
    assert any(order in (7, 8, 10, 11) for order, _tick, _velocity in base), (
        f"{token}: no hat, shaker, or cymbal pulse"
    )
    assert len(base) * 2 + len(fill) <= 128, f"{token}: too many two-bar events"
    for section, values in (("base", base), ("fill", fill)):
        assert len({(order, tick) for order, tick, _velocity in values}) == len(values), (
            f"{token}: duplicate {section} hit"
        )
        for order, tick, velocity in values:
            assert 0 <= order < 12, f"{token}: Pad order out of range"
            assert 0 <= tick < 64, f"{token}: tick out of range"
            assert 1 <= velocity <= 127, f"{token}: velocity out of range"
    assert not ({(o, t) for o, t, _v in base} & {(o, t) for o, t, _v in fill}), (
        f"{token}: second-bar fill duplicates its base groove"
    )

midi_body = block(
    r"static constexpr uint8_t beat_midi_note_map\[def::pad::pad_count\]\s*=\s*\{(.*?)\n\};"
)
midi_notes = [int(value) for value in re.findall(r"\b\d+\b", re.sub(r"//.*", "", midi_body))]
assert midi_notes == [36, 40, 37, 39, 41, 43, 45, 42, 70, 49, 51, 46]

assert "load_builtin_beat_sound(pad, sounds[order])" in SOURCE

samples = (ROOT / "main/sampler/sampler_samples.hpp").read_text()
embedded = {}
for path, symbol in re.findall(r'SAMPLER_IMPORT_WAV\("([^"]+)",\s*(\w+)\);', samples):
    assert (ROOT / "docs/Sample_Sound" / path).is_file(), path
    embedded.setdefault(symbol, []).append(Path(path).stem)
drum_ids = dict(re.findall(r'\{\s*"([^"]+)",\s*(\w+),\s*sizeof_\w+', samples))
roles = ("Kick_", "Snare_", "Side_Stick_", "Clap_", "Tom_", "Tom_", "Tom_",
         "HiHat_Closed_", "Shaker_", "Crash_", "Ride_", "HiHat_Open_")
for source, role in zip(quoted_sources("chiptune_beat_sounds")[-1], roles):
    assert all(stem.startswith(role) for stem in embedded[drum_ids[source]]), (source, role)

acoustic = ["Kick_Ac01", "Snare_Ac01", "Rim_Ac01", "CLAP",
            "Tom-L_Ac01", "Tom-M_Ac01", "Tom-H_Ac01", "Hat-C_Ac01",
            "SHAKER", "Crash_Ac01", "Ride_Ac01", "Hat-O_Ac01"]
assert quoted_sources("acoustic_beat_sounds") == [acoustic]
assert embedded[drum_ids["CLAP"]] == ["Clap_Acoustic"]
assert embedded[drum_ids["SHAKER"]] == ["Shaker_Acoustic"]
for name in acoustic + ["Splash_Ac01"]:
    if name in ("CLAP", "SHAKER"):
        continue
    assert embedded[drum_ids[name]] == [name]
    assert f'preserve_sample_level({{ "{name}",' in samples
    packed = (ROOT / "docs/Sample_Sound/Acoustic_Drums" / (name + ".ima")).read_bytes()
    assert packed[:4] == b"KIMA" and struct.unpack_from("<HHI", packed, 20) == (1, 1, 48000)
    pcm_bytes, = struct.unpack_from("<I", packed, 40)
    assert 0 < pcm_bytes <= 192000 and len(packed) == 44 + (pcm_bytes + 3) // 4

for array_name in ("acoustic_beat_sounds", "chiptune_beat_sounds"):
    for sources in quoted_sources(array_name):
        assert len(sources) == 12, f"{array_name}: expected 12 sounds"
        roles = [name.upper() for name in sources[-4:]]
        assert "SHAKER" in roles[0]
        assert "CRASH" in roles[1]
        assert "RIDE" in roles[2]
        assert "HAT" in roles[3]
        assert not any("COWBELL" in source for source in roles)

assert quoted_sources("chiptune_beat_sounds")[-1][10] == quoted_sources("dance_beat_sounds")[0][10] == "Ride_Electro"
assert quoted_sources("chiptune_beat_sounds")[-1][9] == "Crash_CHIP"

assert "static uint8_t pending_beat_pattern = beat_preset_disco;" in SOURCE
assert "return beat_preset_disco;" in SOURCE
assert SOURCE.count("load_builtin_beat_pattern(beat_preset_disco)") >= 1
assert "beat_preset_disco," in SOURCE

catalog = block(r"static constexpr beat_catalog_entry_t beat_catalog\[\] = \{(.*?)\n\};")
slots = re.findall(r'\{ "([^"]+)"(?:, (\w+))? \}', catalog)
assert len(slots) == len(set(name for name, _ in slots)) == 33
assert slots[20:22] == [("8 BEAT", "beat_preset_8beat"), ("ROCK", "smf_rock")]
from build_sampler_beat_bank import arrange, BAR, PPQ
bpm, drums, bass = arrange("ROCK")
assert bpm == 120 and len(drums) == 26
for pad, eighths in [(0, [0,3,4,8,12,13]), (1, [2,6,10,14]), (7, range(15)), (11, [15])]:
    assert [t for t, p, _ in drums if p == pad] == [n*PPQ//2 for n in eighths]
assert [(t, p) for t, _, p, _ in bass] == [(t, 36) for t in range(0, 2*BAR, PPQ//2)]
assert {t for t, _, _, v in bass if v > 100} == {t for t, p, _ in drums if p == 0}
assert len({gate for _, gate, _, _ in bass}) == 3
assert slots[-1] == ("POP", "beat_preset_pop")
assert sum(source.startswith("smf_") for _, source in slots[:-1]) == 24
assert sum(source.startswith("beat_preset_") for _, source in slots[:-1]) == 8
preview = block(r"builtinBeatPatterns:\[(.*?)\n      \]", WEB)
assert re.findall(r"name:'([^']+)'", preview) == [name for name, source in slots if source]
for token, _bpm in presets:
    assert f"pattern:{token}" in WEB, f"Web preview is missing {token}"
assert "name:'DISCO PATTERN'" in WEB
# The deployed files can change independently of the device's shell.
for asset in ("app.css", "app.js"):
    assert f"{asset}?v=" in INDEX
    assert f"{asset}?v=" in WIFI

midi_load = SOURCE.split("static bool load_midi_beat_file(", 2)[2].split(
    "static bool play_menu_pattern_preview(", 1)[0]
assert "load_builtin_beat_sounds(" not in midi_load
assert "beat_pool_t::" not in midi_load
assert "beat_pad_overlap" not in midi_load
assert "play_menu_pattern_preview(pending_beat_path, midi_beat_start_notes[menu_cursor])" in SOURCE
assert "if (!builtin_pattern && !has_sample) { continue; }" in SOURCE

print("PASS: 32 Beat presets plus legacy POP, fixed Crash/Ride roles, legacy migration, and DISCO defaults")
print("PASS: MIDI Beat import retains pad assignments and MIDI preview skips empty pads")

preview = SOURCE.split("static bool play_menu_pattern_preview(", 2)[2].split("static void clear_active_beat(", 1)[0]
assert "midi_bass_preview.notes = std::move(pattern.bass_notes)" in preview
assert "pattern.melody_notes" not in preview and "pattern.chord_notes" not in preview
assert "!rendered && pattern.bass_notes.empty()" in preview
assert "Preview plays drums and bass only." in WEB
print("PASS: Beat preview schedules only drums and bass")
