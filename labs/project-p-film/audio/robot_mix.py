"""The narration as a machine's voice, mixed over the epic score.

A channel vocoder re-voices each line on a steady low carrier (the machine's monotone), blended with the plain voice
so every word stays clear; a short metallic comb adds the synthetic edge. The music dips under each line.
    python3 robot_mix.py OUT_DIR
Reads OUT_DIR/narration_v3/narr_NN.wav + narration.json and OUT_DIR/epic/epic_music_master.wav,
writes OUT_DIR/epic/film_audio_robot.wav (48 kHz).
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
ND = os.path.join(OUT, "narration_v3")


def robot(x):
    x = signal.resample_poly(x, 2, 1).astype(np.float32)               # 24 kHz -> 48 kHz
    x = E.hp(x, 80, 2)
    n_fft, hop = 1024, 256
    f, t, Z = signal.stft(x, SR, nperseg=n_fft, noverlap=n_fft - hop)
    mag = np.abs(Z)
    # spectral envelope of the voice: smooth each frame across frequency (keeps the formants, drops the pitch)
    k = np.hanning(15); k /= k.sum()
    env = np.apply_along_axis(lambda c: np.convolve(c, k, "same"), 0, mag)
    # the carrier: a buzz on a fixed low pitch with a faint fifth, so the voice has the machine's single note
    tt = np.arange(len(x)) / SR
    car = (signal.sawtooth(2 * np.pi * 98 * tt) + 0.35 * signal.sawtooth(2 * np.pi * 147 * tt)).astype(np.float32)
    _, _, C = signal.stft(car, SR, nperseg=n_fft, noverlap=n_fft - hop)
    C = C[:, :Z.shape[1]]
    Cn = C / (np.abs(C) + 1e-6)
    # unvoiced sounds (s, t, k) keep their own noise so consonants stay sharp
    flat = np.exp(np.mean(np.log(mag + 1e-9), 0)) / (np.mean(mag, 0) + 1e-9)
    noisy = np.clip((flat - 0.25) / 0.35, 0, 1)
    V = env * Cn * (1 - noisy) + Z * noisy
    _, voc = signal.istft(V, SR, nperseg=n_fft, noverlap=n_fft - hop)
    voc = voc[:len(x)].astype(np.float32)
    voc *= np.sqrt(np.mean(x ** 2)) / (np.sqrt(np.mean(voc ** 2)) + 1e-9)
    y = 0.6 * voc + 0.55 * x
    d = sec(0.0065)                                                     # metallic edge: a short comb
    y[d:] += 0.28 * y[:-d]
    return y


def main():
    music, sr = sf.read(os.path.join(OUT, "epic", "epic_music_master.wav"), dtype="float32")
    assert sr == SR
    info = json.load(open(os.path.join(ND, "narration.json")))
    vo = np.zeros_like(music)
    duck = np.zeros(len(music), np.float32)
    for it in info:
        x, _ = sf.read(os.path.join(ND, f"narr_{it['line']:02d}.wav"), dtype="float32")
        y = robot(x)
        y = y / (np.sqrt(np.mean(y[np.abs(y) > 0.01] ** 2)) + 1e-9) * db(-19)
        pk = np.abs(y).max()
        if pk > db(-6):
            y *= db(-6) / pk
        y = E.reverb(y, wet_db=-16, dry=1.0, **E.STUDIO)
        i = sec(it["start"]); j = min(len(vo), i + len(y))
        vo[i:j] += y[:j - i]
        duck[i:min(len(duck), i + sec(it["length"] + 0.3))] = 1.0
    # music dips 7 dB under the voice: 250 ms in, 1 s back out
    g = np.zeros_like(duck); lv = 0.0
    a, r = 1 - np.exp(-48 / (0.25 * SR)), 1 - np.exp(-48 / (1.0 * SR))
    for k in range(0, len(duck), 48):
        tgt = duck[k]; lv += (tgt - lv) * (a if tgt > lv else r); g[k:k + 48] = lv
    mix = music * db(-7.0 * g)[:, None] + vo
    pk = np.abs(mix).max()
    if pk > db(-1.0):
        mix *= db(-1.0) / pk
    E.write(os.path.join(OUT, "epic", "film_audio_robot.wav"), mix)
    print("mix", round(E.lufs(mix), 1), "LUFS; voice peak", round(20 * np.log10(np.abs(vo).max() + 1e-9), 1))


if __name__ == "__main__":
    main()
