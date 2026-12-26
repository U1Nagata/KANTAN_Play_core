#!/usr/bin/env python3
"""Pack a matched set of 48 kHz PCM16 drum recordings into factory KIMA."""
import argparse
import audioop
import io
import math
import wave
from array import array
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "docs/Sample_Sound/Acoustic_Drums"
NAMES = {
    "Kick": "Kick", "Snare": "Snare", "RimShot": "Rim",
    "LowTom": "Tom-L", "MidTom": "Tom-M", "HighTom": "Tom-H",
    "ClosedHiHat": "Hat-C", "OpenHiHat": "Hat-O",
    "Crash": "Crash", "Ride": "Ride", "Splash": "Splash",
}
RATE = 48000
TARGET = round(32768 * 10 ** (-1 / 20))


def trim(path):
    with wave.open(str(path), "rb") as src:
        if src.getparams()[:3] != (2, 2, RATE):
            raise ValueError(f"Expected 48 kHz stereo PCM16 in {path}")
        mono = audioop.tomono(src.readframes(src.getnframes()), 2, 0.5, 0.5)
    samples = array("h", mono)
    # Retain a short lead-in before the transient and 1 ms after the decay.
    first = next(i for i, value in enumerate(samples) if abs(value) > 16)
    last = len(samples) - next(i for i, value in enumerate(reversed(samples)) if abs(value) > 8)
    samples = samples[max(0, first - 8):last + 48]
    limited = len(samples) > RATE * 2
    samples = samples[:RATE * 2]
    fade = min(len(samples), 4800 if limited else 96)
    for i in range(fade):
        samples[-1-i] = round(samples[-1-i] * i / fade)
    return samples.tobytes()


def encode(pcm, gain):
    scaled = audioop.mul(pcm, 2, gain)
    # KIMA packs the first frame in the high nibble. Pad odd counts only for encoding.
    data = audioop.lin2adpcm(scaled + bytes(len(scaled) % 4), 2, None)[0]
    decoded = audioop.adpcm2lin(data, 2, None)[0][:len(pcm)]
    header = io.BytesIO()
    with wave.open(header, "wb") as out:
        out.setparams((1, 2, RATE, 0, "NONE", ""))
        out.writeframes(scaled)
    return b"KIMA" + header.getvalue()[4:44] + data, audioop.max(decoded, 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    sounds = {}
    for path in sorted(folder.glob("*_Medium.wav")):
        name = NAMES[path.stem[8:-7]]
        if name in sounds:
            raise ValueError(f"Duplicate recording for {name}")
        sounds[name] = trim(path)
    if set(sounds) != set(NAMES.values()):
        raise ValueError("Incomplete kit")
    # Use one gain for all files. Check the decoded peak as ADPCM can overshoot.
    peak = max(audioop.max(pcm, 2) for pcm in sounds.values())
    gain = TARGET / peak
    for _ in range(12):
        packed = {name: encode(pcm, gain) for name, pcm in sounds.items()}
        highest = max(level for _, level in packed.values())
        if highest <= TARGET:
            break
        gain *= TARGET / highest
    else:
        raise ValueError("Decoded peak exceeds target")
    print(f"Common gain {20*math.log10(gain):.3f} dB")
    for name, (data, level) in packed.items():
        dest = OUTPUT / f"{name}_Ac01.ima"
        dest.write_bytes(data)
        print(dest.name, len(sounds[name]) / (RATE*2), f"{20*math.log10(level/32768):.3f} dBFS")


if __name__ == "__main__":
    main()
