#!/usr/bin/env python3
"""Check factory settings, embedded assets and physical Dance pad order."""

import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "main/sampler/sampler_app.cpp").read_text()
LIBRARY = (ROOT / "main/sampler/sampler_samples.hpp").read_text()
ASSETS = ROOT / "docs/Sample_Sound/KANTAN_01"


def main():
    factory = ASSETS.parent / "Preset_01"
    projects = ASSETS.parent / "Projects"
    project = json.loads((projects / "KANTAN_01.json").read_text())
    assert (project["synth"]["key"], project["synth"]["scale"]) == (8, 1)
    assert "ktproj:" not in json.dumps(project) and "/sampler/" not in json.dumps(project)
    assert '"Projects/KANTAN_01.json", factory_project_json' in LIBRARY
    assert '"builtin-project:KANTAN_01"' in APP
    assert project["beat"]["format"] == "audio" and not project["beat"]["pads"]
    loop = project["loop"]
    section = loop["sections"][loop["activeSection"]]
    assert loop["lengthMs"] == section["timing"]["lengthMs"] == 4000
    assert section["events"] and all(0 <= e["pos"] < 4000 for e in section["events"])
    assert loop["background"]["sourceBpmX100"] == 12000
    assert project["beat"]["name"] == loop["background"]["name"] == section["pattern"]["name"] == "loop01.wav"
    assert loop["background"]["file"] == "builtin:loop01.wav"
    assert project["synth"]["chord"]["source"] == 0
    assert "KANTAN_Synth/" not in LIBRARY
    for part, name in (("melody", "Pocket_Kalimba_KAWAIIWAVE"), ("bass", "Bass01")):
        tone = project["synth"][part]
        assert tone["source"] == 3 and tone["file"] == "builtin:" + name
        assert f'"Preset_01/{name}.ktsynth"' in LIBRARY
        from migrate_ktsynth_v2 import chunks
        wav = dict(chunks((factory / (name + ".ktsynth")).read_bytes()))
        assert wav[b"KNTN"][:4] == b"KTS2"
        assert len(wav[b"data"]) == 2 * tone["end"]
    pads = project["samples"]
    assert [p["internalPad"] for p in pads] == [0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11]
    assert pads[0]["loopWholeSample"]
    assert [p["end"] for p in pads] == [
        192000, 96001, 192000, 29435, 96000, 96000, 96000, 48000, 96000, 96000, 47384]
    for pad in pads + [dict(name="loop01.wav", end=192000, file=loop["background"]["file"])]:
        name = pad["name"]
        assert pad["file"] == "builtin:" + name and f'"{name}"' in LIBRARY
        stem = Path(name).stem.replace(" ", "_")
        data = (factory / (stem + ".ima")).read_bytes()
        assert f'"Preset_01/{stem}.ima"' in LIBRARY
        assert data[:4] == b"KIMA" and struct.unpack_from("<I", data, 24)[0] == 48000
        assert struct.unpack_from("<I", data, 40)[0] == pad["end"] * 2
        assert len(data) == 44 + (pad["end"] + 1) // 2
    # Keep the physical Dance Kit layout even though KANTAN_01 uses Audio Beat.
    dance = json.loads((ASSETS / "project.json").read_text())
    drums = sorted(dance["beat"]["pads"], key=lambda p: (2 - p["internalPad"] // 4, p["internalPad"] % 4))
    kit = re.search(r'dance_beat_sounds\[def::pad::pad_count\] = \{(.*?)\};', APP, re.S)[1]
    assert re.findall(r'\{ "(.*?)", 256 \}', kit) == [p["name"] for p in drums]
    assert {p["name"] for p in drums if not p["overlap"]} == {"Hat-C_Electro", "Hat-O_Electro"}
    packed = {}
    for asset in ASSETS.glob("*.ima"):
        data = asset.read_bytes()
        assert data[:4] == b"KIMA" and data[8:16] == b"WAVEfmt "
        pcm_bytes, = struct.unpack_from("<I", data, 40)
        assert len(data) == 44 + (pcm_bytes + 3) // 4
        packed[asset.stem] = pcm_bytes // 2
    for name in ("AIR HORN", "Beep_01.wav", "Beep_02.wav", "Fx_01.wav", "Fx_05.wav",
                 "JUMP", "Laser.wav", "PIKO", "RISER"):
        assert f'"{name}"' not in LIBRARY
    for name, frames_count in (("AirHorn", 72000), ("Jump", 19200)):
        data = (ASSETS.parent / "FX" / (name + ".ima")).read_bytes()
        assert data[:4] == b"KIMA" and len(data) == 44 + frames_count // 2
        assert struct.unpack_from("<HHI", data, 20) == (1, 1, 48000)
        assert struct.unpack_from("<I", data, 40)[0] == 2 * frames_count
        assert f'"FX/{name}.ima"' in LIBRARY
        assert re.search(rf'\{{ "{name}", .*sample_category_t::fx', LIBRARY)
    packed_symbols = dict(re.findall(r'SAMPLER_IMPORT_WAV\("KANTAN_01/([^"]+)\.ima",\s*(\w+)\);', LIBRARY))
    samples = dict(re.findall(r'\{\s*"([^"]+)",\s*((?:ima|wav)_\w+),', LIBRARY))
    frames = {name: packed[asset] for name, symbol in samples.items()
              for asset, asset_symbol in packed_symbols.items() if asset_symbol == symbol}
    for pad in drums:
        name = pad["name"]
        assert pad["file"] == "builtin:" + name
        assert f'"{name}"' in LIBRARY
        assert 0 <= pad["start"] < pad["end"] == frames[name]
    assert not any(f'"{name}"' in LIBRARY for name in ("CAT", "SHEEP", "GUNSHOT"))
    assert "load_builtin_document(builtin_projects[0], true)" in APP
    assert APP.count("load_builtin_project(builtin_projects[0])") == 2
    assert "load_builtin_document(project, false)" in APP
    house = json.loads((projects / "KANTAN_00.json").read_text())
    assert (house["synth"]["key"], house["synth"]["scale"]) == (0, 3)
    assert '"Projects/KANTAN_00.json", kantan_00_project_json' in LIBRARY
    assert house["beat"]["name"] == "HOUSE PATTERN" and house["beat"]["tempoBpmX2"] == 248
    assert len(house["loop"]["sections"][0]["events"]) == 83
    assert len(house["samples"]) == 8 and len(house["beat"]["pads"]) == 12
    assert house["samples"][4]["beatAnchorFrame"] == 1792
    for slot in house["samples"] + house["beat"]["pads"]:
        ref = slot["file"]
        assert ref.startswith("builtin:") and ref[8:] in samples
    assert all(house["synth"][part]["source"] == 0 for part in ("melody", "bass", "chord"))
    assert '"LOAD? OK AGAIN", 3200, true' in APP
    print("PASS: KANTAN_01 and KANTAN_00, Dance pad order and packed factory sounds")


if __name__ == "__main__":
    main()
