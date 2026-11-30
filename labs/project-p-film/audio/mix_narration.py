"""Mix the narration over the music and effects and write the film soundtrack.

    VSCO_DIR=... python3 mix_narration.py OUT_DIR
Reads OUT_DIR/project_p_music_and_effects.wav and OUT_DIR/narration/narr_NN.wav + narration.json,
writes OUT_DIR/narration/film_audio_vo.wav (48 kHz, 24-bit; -16 LUFS is applied later with a limiter in ffmpeg).
"""
import json
import os
import sys

import numpy as np
import soundfile as sf
from scipy import signal

import engine as E
from engine import SR, db, sec

OUT = sys.argv[1]
ND = os.path.join(OUT, "narration")


def voice_chain(x):
    x = signal.resample_poly(x, 2, 1).astype(np.float32)              # 24 kHz -> 48 kHz
    x = E.hp(x, 75, 2)                                                 # rumble off
    b, a = signal.iirpeak(140, 1.2, fs=SR)                             # a little chest warmth
    x = x + 0.25 * signal.lfilter(b, a, x).astype(np.float32)
    # gentle level riding: a slow RMS compressor (3:1 above the threshold), so no word jumps out
    env = np.sqrt(signal.lfilter([0.003], [1, -0.997], x ** 2) + 1e-9)
    thr = np.percentile(env[env > 1e-3], 60)
    gain = np.where(env > thr, (env / thr) ** (1 / 3 - 1), 1.0)
    x = x * gain.astype(np.float32)
    return x


def voice_peaks(x, ceiling):
    """Look-ahead peak control for the voice alone: gain falls just before a peak and recovers over ~60 ms."""
    from scipy.ndimage import maximum_filter1d
    look = sec(0.003)
    pk = maximum_filter1d(np.abs(x), size=2 * look + 1)
    want = np.minimum(1.0, ceiling / (pk + 1e-9))
    r = 1 - np.exp(-1 / (0.06 * SR))
    g = signal.lfilter([r], [1, r - 1], want - 1.0) + 1.0          # smooth recovery
    g = np.minimum(g, want)                                          # never let a peak through
    return (x * g).astype(np.float32)


def main():
    me, sr = sf.read(os.path.join(OUT, "project_p_music_and_effects.wav"), dtype="float32")
    assert sr == SR
    info = json.load(open(os.path.join(ND, "narration.json")))
    vo = np.zeros((len(me), 2), np.float32)
    duck = np.zeros(len(me), np.float32)
    for it in info:
        x, _ = sf.read(os.path.join(ND, f"narr_{it['line']:02d}.wav"), dtype="float32")
        x = voice_chain(x)
        x = x / (np.sqrt(np.mean(x[np.abs(x) > 0.01] ** 2)) + 1e-9) * db(-20)   # every line at the same speech level
        x = voice_peaks(x, db(-11.5))                                           # word peaks held ~8.5 dB above speech level
        x = E.reverb(x, wet_db=-20, dry=1.0, **E.STUDIO)                         # a touch of room, so it sits in the film
        i = sec(it["start"])
        j = min(len(vo), i + len(x))
        vo[i:j] += x[: j - i]
        duck[i:min(len(duck), i + sec(it["length"]))] = 1.0
    # music dips 8 dB under the voice: 200 ms in, 900 ms back out
    a_c, r_c = 1 - np.exp(-1 / (0.2 * SR)), 1 - np.exp(-1 / (0.9 * SR))
    g = np.zeros_like(duck)
    level = 0.0
    for k in range(0, len(duck), 48):                                  # 1 ms control rate
        target = duck[k]
        level += (target - level) * (1 - (1 - (a_c if target > level else r_c)) ** 48)
        g[k:k + 48] = level
    me_d = me * db(-8.0 * g)[:, None]
    mix = me_d + vo
    print("voice peak", round(20 * np.log10(np.abs(vo).max()), 1), "dBFS; mix LUFS before mastering", round(E.lufs(mix), 1))
    E.write(os.path.join(ND, "film_audio_vo_premaster.wav"), mix * 0.9)


if __name__ == "__main__":
    main()
