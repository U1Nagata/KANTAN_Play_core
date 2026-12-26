# Acoustic Pattern Beat drums

The Acoustic kit uses ten `*_Ac01.ima` recordings plus the original
`Clap_Acoustic.wav` (pad 4) and `Shaker_Acoustic.wav` (pad 9).
`Splash_Ac01.ima` is a separate Cymbal preset.

Run `python3 tools/pack_acoustic_01.py <recording-directory>` with Python
3.9–3.12 and all eleven stereo 48 kHz PCM16 files named
`KIT1_nn_Instrument_Medium.wav`. The packer converts to mono, trims the
quiet margins and fades Crash over its final 100 ms to fit the two-second
pad limit. It applies a common gain with a decoded peak ceiling of −1 dBFS.
The firmware preserves those relative levels for both Beat and Sample.

The older WAV assets remain as sources. The legacy
`tools/prepare_acoustic_beat_drums.py` only generates WAVs.
