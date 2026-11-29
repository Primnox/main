"""Small offline audio engine for the Project P sound design.

Recorded instruments come from VSCO 2 Community Edition (CC0). Everything
else is physically-modelled noise and resonance, so no third-party
recording of unknown licence ends up in the film.
"""
import functools
import os
from math import gcd

import numpy as np
import soundfile as sf
from scipy import signal

SR = 48000
DUR = 300.0
N = int(SR * DUR)
VSCO = os.environ.get("VSCO_DIR", "")
RNG = np.random.default_rng(20261129)


def db(x):
    return 10 ** (x / 20.0)


def sec(t):
    return int(round(t * SR))


def stereo(x):
    return np.stack([x, x], axis=1) if x.ndim == 1 else x


def mono(x):
    return x.mean(axis=1) if x.ndim == 2 else x


# ---------------------------------------------------------------- samples

@functools.lru_cache(maxsize=None)
def _load(path):
    d, sr = sf.read(os.path.join(VSCO, path), dtype="float32", always_2d=True)
    if d.shape[1] == 1:
        d = np.repeat(d, 2, axis=1)
    if sr != SR:
        g = gcd(SR, sr)
        d = signal.resample_poly(d, SR // g, sr // g, axis=0).astype(np.float32)
    # strip leading silence so onsets land on the beat
    env = np.abs(d).max(axis=1)
    thr = env.max() * db(-50)
    start = max(0, int(np.argmax(env > thr)) - sec(0.004))
    return d[start:]


def sample(path, semis=0.0, gain_db=0.0):
    d = _load(path)
    if abs(semis) > 1e-6:
        d = repitch(d, semis)
    return d * db(gain_db)


def repitch(x, semis):
    """Varispeed repitch, like a tape or sampler: pitch and length move together."""
    ratio = 2 ** (semis / 12.0)
    n_out = int(len(x) / ratio)
    src = np.arange(n_out) * ratio
    i = np.floor(src).astype(int)
    f = (src - i)[:, None]
    i = np.clip(i, 0, len(x) - 2)
    return (x[i] * (1 - f) + x[i + 1] * f).astype(np.float32)


NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def midi(name):
    n, o = name[:-1], int(name[-1])
    return 12 * (o + 1) + NOTE[n]


def piano(note, dyn=1):
    """Upright piano: files are a major third apart (key = 21 + 2*index), repitch at most 2 semitones."""
    m = midi(note) if isinstance(note, str) else note
    idx = int(round((m - 21) / 2.0))
    idx -= idx % 2  # files exist only for even indices
    candidates = [idx, idx + 2]
    best = min(candidates, key=lambda k: abs(21 + 2 * k - m))
    best = int(np.clip(best, 0, 44))
    base = 21 + 2 * best
    return sample(f"Keys/Upright Piano/Player_dyn{dyn}_rr1_{best:03d}.wav", m - base)


def nearest_file(folder, pattern_fmt, available, note):
    m = midi(note)
    best = min(available, key=lambda n: abs(midi(n) - m))
    return sample(os.path.join(folder, pattern_fmt.format(best)), m - midi(best))


HARP = ["E1", "G1", "B1", "D2", "F2", "A2", "C3", "E3", "G3", "B3", "D4", "F4", "A4", "C5", "E5", "G5", "B5", "D6", "F6", "A6", "B6", "D7", "F7"]
CELLO = ["C1", "E1", "G1", "B1", "D2", "F2", "A2", "C3", "E3", "G3", "B3", "D4", "F4"]
VIOLINS = ["G2", "A2", "B2", "D3", "F#3", "A3", "C4", "E4", "G4", "B4", "D5"]
CBASS = ["E0", "F#0", "G0", "A#0", "C1", "D1", "E1", "F#1", "G#1", "A1", "B2", "C#2", "E2", "G#2"]


def harp(note):
    return nearest_file("Strings/Harp", "KSHarp_{}_mf.wav", HARP, note)


def cello(note, v=1):
    return nearest_file("Strings/Cello Section/susvib", "susvib_{}_v%d_1.wav" % v, CELLO, note)


def violins(note, v=1):
    return nearest_file("Strings/Violin Section/susVib", "VlnEns_susVib_{}_v%d.wav" % v, VIOLINS, note)


def cbass(note, v=1):
    return nearest_file("Strings/Solo Contrabass/SusNV", "BKCtbss_SusNV_{}_v%d_rr1.wav" % v, CBASS, note)


def cbass_pizz(note, v=1, rr=1):
    return nearest_file("Strings/Solo Contrabass/Pizz", "BKCtbss_Pizz_{}_v%d_rr%d.wav" % (v, rr), ["A#0", "A1"], note)


def tubular(note):
    files = {"C4": "TB_hit_C4_v4_rr1.wav", "G4": "TB_hit_G4_v4_rr1.wav", "C5": "TB_hit_C5_v4_rr1.wav", "F5": "TB_hit_F5_v3_rr1.wav"}
    m = midi(note)
    best = min(files, key=lambda n: abs(midi(n) - m))
    return sample("Percussion/" + files[best], m - midi(best))


# ---------------------------------------------------------------- shaping

def fade(x, fin=0.0, fout=0.0):
    x = x.copy()
    a, b = sec(fin), sec(fout)
    if a:
        x[:a] *= (np.sin(np.linspace(0, np.pi / 2, a)) ** 2)[:, None] if x.ndim == 2 else np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    if b:
        r = np.cos(np.linspace(0, np.pi / 2, b)) ** 2
        x[-b:] *= r[:, None] if x.ndim == 2 else r
    return x


def trim(x, length, fout=0.3):
    return fade(x[: sec(length)], 0, min(fout, length))


def automation(points, n=N):
    """Piecewise-linear gain curve in dB: points = [(t, dB), ...]."""
    t = np.array([p[0] for p in points]) * SR
    v = np.array([p[1] for p in points])
    curve = np.interp(np.arange(n), t, v)
    return db(curve).astype(np.float32)


def lp(x, fc, order=2):
    sos = signal.butter(order, fc, "low", fs=SR, output="sos")
    return signal.sosfilt(sos, x, axis=0).astype(np.float32)


def hp(x, fc, order=2):
    sos = signal.butter(order, fc, "high", fs=SR, output="sos")
    return signal.sosfilt(sos, x, axis=0).astype(np.float32)


def bp(x, f1, f2, order=2):
    sos = signal.butter(order, [f1, f2], "band", fs=SR, output="sos")
    return signal.sosfilt(sos, x, axis=0).astype(np.float32)


def resonator(x, f, q):
    b, a = signal.iirpeak(f, q, fs=SR)
    return signal.lfilter(b, a, x, axis=0).astype(np.float32)


def sweep_lp(x, f_start, f_end, block=1024):
    """Time-varying one-pole-pair lowpass (exponential cutoff glide)."""
    x = stereo(x)
    out = np.empty_like(x)
    nb = int(np.ceil(len(x) / block))
    fs_ = np.geomspace(f_start, f_end, nb)
    zi = None
    for k in range(nb):
        sos = signal.butter(2, fs_[k], "low", fs=SR, output="sos")
        if zi is None:
            zi = np.zeros((sos.shape[0], 2, 2))
        seg = x[k * block:(k + 1) * block]
        y, zi = signal.sosfilt(sos, seg, axis=0, zi=zi)
        out[k * block:(k + 1) * block] = y
    return out.astype(np.float32)


def pan(x, p):
    """Equal-power pan, p in [-1, 1]."""
    m = mono(x)
    a = (p + 1) * np.pi / 4
    return np.stack([m * np.cos(a), m * np.sin(a)], axis=1).astype(np.float32) * np.sqrt(2)


def width(x, w):
    x = stereo(x)
    mid = (x[:, 0] + x[:, 1]) / 2
    side = (x[:, 0] - x[:, 1]) / 2 * w
    return np.stack([mid + side, mid - side], axis=1)


# ---------------------------------------------------------------- noise

def white(n, seed=None):
    r = np.random.default_rng(seed) if seed is not None else RNG
    return r.standard_normal(n).astype(np.float32)


def pink(n, seed=None):
    w = np.fft.rfft(white(n, seed))
    f = np.arange(len(w))
    f[0] = 1
    return (np.fft.irfft(w / np.sqrt(f), n) * 30).astype(np.float32)


def brown(n, seed=None):
    w = np.fft.rfft(white(n, seed))
    f = np.arange(len(w)).astype(float)
    f[0] = 1
    y = np.fft.irfft(w / f, n)
    return (y / (np.abs(y).max() + 1e-9) * 0.5).astype(np.float32)


def slow_lfo(n, rate_hz, seed=None, depth=1.0):
    """Smooth random modulation (band-limited noise), values roughly in [-1, 1]."""
    r = np.random.default_rng(seed)
    k = max(4, int(n / SR * rate_hz) + 4)
    pts = r.uniform(-1, 1, k)
    x = np.interp(np.linspace(0, k - 1, n), np.arange(k), pts)
    x = signal.savgol_filter(x, min(n - (1 - n % 2), int(SR / rate_hz) | 1), 3) if n > SR / rate_hz else x
    return (x * depth).astype(np.float32)


# ---------------------------------------------------------------- reverb

@functools.lru_cache(maxsize=None)
def impulse(rt60=2.5, pre=0.02, damp=6000.0, size=1.0, er=True, seed=7, lowcut=60.0):
    """Stereo IR: decorrelated noise tail with frequency-dependent decay
    (highs die faster, as in real rooms) plus sparse early reflections."""
    r = np.random.default_rng(seed)
    n = sec(rt60 * 1.4 + pre)
    t = np.arange(n) / SR
    ir = np.zeros((n, 2), np.float32)
    bands = [(20, 250, 1.15), (250, 1000, 1.0), (1000, 4000, 0.8), (4000, 9000, 0.55), (9000, 20000, 0.35)]
    for lo, hi, rt_mul in bands:
        rt = rt60 * rt_mul * (1.0 if hi <= damp else 0.6)
        env = np.exp(-6.91 * t / max(rt, 0.05))
        nz = r.standard_normal((n, 2))
        sos = signal.butter(2, [lo, min(hi, SR / 2 - 100)], "band", fs=SR, output="sos")
        ir += (signal.sosfilt(sos, nz, axis=0) * env[:, None]).astype(np.float32)
    # soft onset of the diffuse tail
    onset = np.clip(t / (0.03 * size + 1e-3), 0, 1) ** 2
    ir *= onset[:, None]
    if er:
        for _ in range(int(14 * size) + 6):
            d = r.uniform(0.004, 0.07 * size)
            g = r.uniform(0.15, 0.6) * np.exp(-d * 18 / size)
            ch = r.integers(0, 2)
            i = sec(d)
            if i < n:
                ir[i, ch] += g * r.choice([-1, 1]) * 3
    ir = np.roll(ir, sec(pre), axis=0)
    ir[: sec(pre)] = 0
    ir = hp(ir, lowcut, 1)
    ir /= np.sqrt((ir ** 2).sum() / 2) + 1e-9
    return ir


def reverb(x, wet_db=-6, dry=1.0, **kw):
    x = stereo(x)
    ir = impulse(**kw)
    out = np.empty((len(x) + len(ir) - 1, 2), np.float32)
    for c in range(2):
        out[:, c] = signal.oaconvolve(x[:, c], ir[:, c])
    out *= db(wet_db) * 0.35
    out[: len(x)] += x * dry
    return out


HALL = dict(rt60=3.4, pre=0.028, damp=5500.0, size=1.6)
SPACE = dict(rt60=7.5, pre=0.06, damp=3500.0, size=2.0, er=False)
CAVE = dict(rt60=4.6, pre=0.012, damp=4000.0, size=1.2, seed=11)
ROOM = dict(rt60=0.55, pre=0.004, damp=7000.0, size=0.4, seed=3)
STUDIO = dict(rt60=1.6, pre=0.015, damp=6500.0, size=0.9, seed=5)


# ---------------------------------------------------------------- stems

class Stem:
    def __init__(self, name):
        self.name = name
        self.buf = np.zeros((N + sec(20), 2), np.float32)

    def add(self, x, t, gain_db=0.0, p=None):
        x = stereo(x) if p is None else pan(x, p)
        i = sec(t)
        j = min(len(self.buf), i + len(x))
        self.buf[i:j] += x[: j - i] * db(gain_db)

    @property
    def audio(self):
        return self.buf[:N]


def lufs(x):
    import pyloudnorm as pyln
    return pyln.Meter(SR).integrated_loudness(stereo(x).astype(np.float64))


def write(path, x, bits="PCM_24"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sf.write(path, np.clip(x, -1, 1), SR, subtype=bits)
