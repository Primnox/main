"""Cut the film's music (instruments only: no bells, no ambience or effects hiss) down to the 80 s anime teaser.

Teaser timeline (14 clips of 5 s, then the logo): 0 dark, 5 stars, 10 Earth, 15 savanna, 20 walker, 25 fire,
30 clay, 35 press, 40 library, 45 computers, 50 phones, 55 laptop, 60 data centre, 65 last window, 70-80 logo.
Each section is taken from the 5:00 score where that moment already lives; joins are 1.2 s equal-power crossfades,
all inside the score's key (A), so they sound like one piece.

    python3 teaser_music.py OUT_DIR
"""
import os
import sys

import numpy as np
import soundfile as sf

import engine as E
from engine import SR, sec

OUT = sys.argv[1]
src, sr = sf.read(os.path.join(OUT, "stems", "project_p_music.wav"), dtype="float32")
assert sr == SR

# (teaser start, teaser end, source start): source end follows from the length
SECTIONS = [
    (0.0, 15.0, 0.0),      # silence, then the drone opening: dark, stars, Earth
    (15.0, 30.0, 49.0),    # piano notes on the plains, the motif arrives at the fire (source 62.6 -> 28.6)
    (30.0, 45.0, 135.0),   # the pulse begins: clay, the press, the library
    (45.0, 55.0, 214.0),   # the pulse accelerates to the swell peak (source 224 -> 55): computers, phones
    (55.0, 65.0, 240.0),   # everything falls away to one pad: the laptop, the far building
    (65.0, 70.0, 271.5),   # the motif returns, slowed: the last window
    (70.0, 80.0, 290.0),   # the warm pad under the logo
]
# the picture: 14 clips of 121 frames at 24 fps joined by 0.5 s dissolves, so each clip holds 121/24 - 0.5 s,
# then the end screen (10 s, from a 1 s dissolve); every section time is scaled to match the cut
STEP = 121 / 24 - 0.5
K = STEP / 5.0
SECTIONS = [(t0 * K, t1 * K, s0) if t1 <= 70 else (t0 * K, t0 * K + 9.5, s0) for t0, t1, s0 in SECTIONS]
XF = 1.2
length = SECTIONS[-1][1]
out = np.zeros((sec(length) + sec(XF), 2), np.float32)
for k, (t0, t1, s0) in enumerate(SECTIONS):
    pre = XF / 2 if k > 0 else 0.0
    post = XF / 2 if k < len(SECTIONS) - 1 else 0.0
    a, b = sec(s0 - pre), sec(s0 + (t1 - t0) + post)
    seg = src[max(a, 0):b].copy()
    f = sec(XF)
    if k > 0:
        seg[:f] *= np.sin(np.linspace(0, np.pi / 2, f))[:, None]
    if k < len(SECTIONS) - 1:
        seg[-f:] *= np.cos(np.linspace(0, np.pi / 2, f))[:, None]
    i = sec(t0 - pre)
    out[i:i + len(seg)] += seg[: len(out) - i]
out = out[:sec(length)]
out = E.fade(out, 0.0, 2.5)                      # the pad fades away at the very end
gain = 10 ** ((-16.0 - E.lufs(out)) / 20)
out = out * gain
peak = np.abs(out).max()
if peak > 10 ** (-1.5 / 20):
    out = out * (10 ** (-1.5 / 20) / peak)
os.makedirs(os.path.join(OUT, "teaser"), exist_ok=True)
E.write(os.path.join(OUT, "teaser", "teaser_music.wav"), out)
print("teaser music", round(E.lufs(out), 1), "LUFS, peak", round(20 * np.log10(np.abs(out).max()), 1), "dBFS")
