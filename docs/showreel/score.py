"""The reel's soundtrack, synthesised from nothing so it lands exactly on the cuts.

120 BPM, one beat = 0.5 s, the same grid reel.html cuts on. No samples, no
bells (plucks and stabs are filtered saws, not decaying sines), no airy hiss:
the whooshes are tonal sweeps. Writes a 48 kHz stereo WAV.

    python score.py out.wav
"""
import sys
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve

SR = 48000
DUR = 15.0
N = int(SR * DUR)
L = np.zeros(N)
Rr = np.zeros(N)
rng = np.random.default_rng(7)


def note(n):  # MIDI to Hz
    return 440.0 * 2 ** ((n - 69) / 12)


def tt(d):
    return np.arange(int(d * SR)) / SR


def lp(x, f, order=2):
    return sosfilt(butter(order, min(f, SR * 0.45), 'low', fs=SR, output='sos'), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, 'high', fs=SR, output='sos'), x)


def put(at, x, g=1.0, pan=0.0, rev=None):
    """Mix x into the bus at `at` seconds; pan -1..1."""
    i = int(at * SR)
    if i >= N:
        return
    x = x[: N - i] * g
    gl, gr = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    L[i:i + len(x)] += x * gl * 1.414
    Rr[i:i + len(x)] += x * gr * 1.414


def saw(f, t, detune=0.0):
    ph = np.cumsum(np.broadcast_to(f, t.shape) / SR) if np.ndim(f) else f * t
    return 2 * ((ph + detune) % 1.0) - 1


def env(t, a, d):
    return np.minimum(t / max(a, 1e-4), 1.0) * np.exp(-np.maximum(t - a, 0) / d)


# ---------- instruments ----------
def kick(big=1.0, d=0.45):
    t = tt(d * (1 + big))
    f = 38 + (150 * big + 60) * np.exp(-t * 28)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (0.16 + 0.35 * big))
    click = lp(rng.standard_normal(len(t)), 3500) * np.exp(-t * 180) * 0.5
    return np.tanh((body + click) * (1.4 + big))


def clap():
    t = tt(0.35)
    n = hp(lp(rng.standard_normal(len(t)), 5000), 900)
    e = sum(np.exp(-np.maximum(t - o, 0) * 90) * (t >= o) for o in (0, 0.011, 0.022)) * 0.6 + np.exp(-t * 14) * (t > 0.03) * 0.5
    return n * e * 0.6


def hat(open_=False):
    t = tt(0.25 if open_ else 0.06)
    n = hp(rng.standard_normal(len(t)), 8000, 4)
    return n * np.exp(-t * (14 if open_ else 70)) * 0.18


def stab(notes, d=0.6, cutoff=3800, g=1.0):
    t = tt(d)
    x = sum(saw(note(n), t, k * 0.13) + saw(note(n) * 1.006, t, 0.37) for k, n in enumerate(notes))
    x = x / len(notes)
    # filter closes over the stab: open, punchy, then dark
    x = lp(x, cutoff, 2) * 0.6 + lp(x, 900, 2) * 0.4
    return x * env(t, 0.004, d * 0.35) * g


def pluck(n, d=0.5, bright=3200):
    t = tt(d)
    x = saw(note(n), t) * 0.6 + saw(note(n + 12), t, 0.3) * 0.25
    # a moving low-pass: split into chunks so the cutoff can fall
    outp = np.zeros_like(x)
    seg = 960
    for i in range(0, len(x), seg):
        c = 400 + bright * np.exp(-(i / SR) * 18)
        outp[i:i + seg] = lp(x[i:i + seg], c, 1)
    return outp * env(t, 0.002, d * 0.3)


def sub(n, d):
    t = tt(d)
    return np.sin(2 * np.pi * note(n) * t) * env(t, 0.01, d * 0.6) * np.minimum(1, (d - t) * 20)


def sweep(f0, f1, d, g=0.3, curve=2.0):
    """A tonal whoosh: a detuned saw pair gliding between pitches through a low-pass."""
    t = tt(d)
    p = (t / d) ** curve
    f = f0 * (f1 / f0) ** p
    x = saw(f, t) + saw(f * 1.01, t)
    x = lp(x, 2500)
    shape = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5
    return x * shape * g


def riser(d, g=0.35, f0=110, f1=880):
    t = tt(d)
    p = t / d
    f = f0 * (f1 / f0) ** (p ** 1.6)
    x = saw(f, t) * 0.5 + saw(f * 1.5, t, .2) * 0.3 + saw(f * 2.003, t, .5) * 0.2
    outp = np.zeros_like(x)
    seg = 960
    for i in range(0, len(x), seg):
        outp[i:i + seg] = lp(x[i:i + seg], 300 + 5000 * (i / len(x)) ** 2, 1)
    return outp * (p ** 2) * g


def drip(f0=500, f1=1400, d=0.09, g=0.25):
    """A water blip: a fast upward glide, for the drop."""
    t = tt(d)
    f = f0 + (f1 - f0) * (t / d) ** 0.6
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 35) * g


def pad(notes, d, g=0.25, cutoff=1800):
    t = tt(d)
    x = sum(saw(note(n), t, k * .21) + saw(note(n) * 1.004, t, .5) + saw(note(n) * 0.996, t, .77) for k, n in enumerate(notes))
    x = lp(x / (3 * len(notes)), cutoff, 2)
    return x * env(t, d * 0.25, d * 0.7) * g


# Key: D. Chords as MIDI notes.
Dadd9 = [50, 57, 62, 64, 66, 69]
Bm9 = [47, 54, 59, 61, 62, 66]
Gmaj7 = [43, 55, 59, 62, 66]
A6 = [45, 57, 61, 64, 66]
Em9 = [40, 52, 55, 59, 62, 66]

# ---------- 0 – 2.5: drop, splash, title ----------
put(0.0, pad([38, 45, 50], 2.5, g=0.18, cutoff=500))                     # low drone under the fall
put(0.3, sweep(1600, 260, 0.72, g=0.16, curve=0.7), pan=0.0)             # the drop falling
put(1.0, kick(big=1.6, d=0.6), g=1.0)                                    # impact
put(1.0, sub(38, 1.4), g=0.55)
put(1.0, stab(Dadd9, d=1.2, cutoff=2600), g=0.55)
for i in range(7):                                                       # letters landing
    put(1.0 + i * 0.035, drip(900 + i * 90, 2200 + i * 120, 0.05, 0.08), pan=-0.6 + i * 0.2)
put(1.45, sweep(300, 2200, 0.5, g=0.14, curve=1.2), pan=-0.5)            # the light sweep
put(1.5, kick(big=0.6), g=0.7)
put(1.5, clap(), g=0.7)
for k in range(9):                                                       # glitch stutter
    t0 = 2.0 + k * 0.016
    put(t0, stab([62 + (k % 3) * 5], d=0.012, cutoff=6000), g=0.5, pan=(-1) ** k * 0.5)
put(2.0, kick(big=0.8), g=0.8)
put(2.14, riser(0.36, g=0.28, f0=220, f1=1760))                          # collapse to the line

# ---------- 2.5 – 4.5: the mark is drawn ----------
put(2.5, kick(big=0.7), g=0.8)
put(2.5, pad(Bm9, 2.0, g=0.22, cutoff=2200))
put(2.5, sub(35, 1.0), g=0.4)
for k in range(16):                                                      # drafting ticks, 16ths
    put(2.5 + k * 0.125, hat(), g=0.6 if k % 2 else 1.0, pan=0.4 if k % 2 else -0.4)
arp = [66, 69, 71, 74, 76, 74, 71, 69]
for k, n in enumerate(arp):
    put(2.5 + k * 0.125, pluck(n, 0.3, 2400), g=0.22, pan=-0.3 + 0.08 * k)
put(3.0, kick(big=0.4), g=0.6)
put(3.35, sweep(800, 200, 0.2, g=0.1))
put(3.5, kick(big=0.9), g=0.9)
put(3.5, clap(), g=0.6)
put(3.5, stab(Gmaj7, d=0.8, cutoff=3000), g=0.5)
put(3.5, sub(43, 0.5), g=0.45)
put(4.0, kick(big=0.4), g=0.6)
put(4.0, riser(0.5, g=0.35, f0=110, f1=1320))                            # flying into the flag

# ---------- 4.5 – 7.0: five cards ----------
card_chords = [Dadd9, Bm9, Gmaj7, A6, Em9]
card_roots = [38, 35, 43, 45, 40]
for i in range(5):
    t0 = 4.5 + i * 0.5
    put(t0, kick(big=1.0 if i == 0 else 0.8), g=0.95)
    put(t0, clap(), g=0.55)
    put(t0, stab(card_chords[i], d=0.42, cutoff=4200), g=0.55)
    put(t0, sub(card_roots[i], 0.45), g=0.55)
    put(t0 + 0.25, sub(card_roots[i] + 12, 0.2), g=0.3)
    for k in range(4):
        put(t0 + k * 0.125, hat(open_=(k == 2)), g=0.9, pan=0.3)
    put(t0 - 0.12, sweep(400, 2400, 0.14, g=0.08), pan=(-1) ** i * 0.6)   # each wipe
put(1.0 + 4.5 + 0.12, drip(700, 1600, 0.05, 0.08))                       # placeholder scramble ticks
for k in range(8):
    put(5.08 + k * 0.03, hat(), g=0.5, pan=0.6)
put(6.12, drip(400, 1200, 0.06, 0.12), pan=0.4)                          # the click on "Acts."
put(6.86, sweep(2000, 200, 0.16, g=0.14))                                # card folds to a drop

# ---------- 7.0 – 9.5: one drop through every state ----------
put(7.0, kick(big=1.2, d=0.5), g=0.9)
put(7.0, sub(38, 0.9), g=0.5)
put(7.0, pad(Dadd9, 2.4, g=0.2, cutoff=1400))
state_notes = [62, 66, 69, 73, 74]
for k, n in enumerate(state_notes):
    t0 = 7.2 + k * 0.4
    put(t0, pluck(n, 0.45, 3600), g=0.32, pan=-0.6 + k * 0.3)
    put(t0, pluck(n - 12, 0.3, 1200), g=0.18)
    if k < 4:
        put(t0 + 0.24, drip(380, 1100, 0.1, 0.2), pan=-0.5 + k * 0.3)    # the drop stretching on
for k in range(5):
    put(7.5 + k * 0.5, kick(big=0.3), g=0.5)
put(8.85 + 0.03, stab([74, 78, 81], d=0.3, cutoff=5000), g=0.25)         # done
put(8.5, riser(0.92, g=0.42, f0=98, f1=1568))
put(9.38, sweep(1800, 80, 0.12, g=0.2))                                  # implode

# ---------- 9.5 – 12.0: the tunnel ----------
put(9.5, kick(big=1.8, d=0.6), g=1.0)
put(9.5, sub(38, 0.6), g=0.55)
for k in range(5):
    t0 = 9.5 + k * 0.5
    if k:
        put(t0, kick(big=0.7), g=0.85)
    put(t0 + 0.25, sub(50, 0.2), g=0.35)                                 # off-beat bass
    put(t0 + 0.25, pluck(50, 0.2, 1600), g=0.25)
    for j in range(4):
        put(t0 + j * 0.125, hat(open_=(j == 2)), g=0.8, pan=-0.3 + 0.2 * j)
    if k % 2:
        put(t0, clap(), g=0.55)
for t0, ch in ((9.5, Dadd9), (10.25, Bm9), (11.0, Gmaj7)):               # the word cuts
    put(t0, stab(ch, d=0.5, cutoff=4500), g=0.5)
    put(t0, sweep(600, 3000, 0.12, g=0.07))
put(11.5, stab(A6, d=0.25, cutoff=4500), g=0.4)
put(11.75, stab(A6, d=0.2, cutoff=4500), g=0.35)
put(11.5, riser(0.5, g=0.18, f0=220, f1=880))

# ---------- 12.0 – 15.0: fluid and the mark ----------
put(12.0, sweep(90, 45, 1.0, g=0.25, curve=1.0))                         # the swirl's low turn
put(12.0, riser(1.0, g=0.3, f0=147, f1=587))                             # swelling into the mark
put(13.0, kick(big=2.0, d=0.7), g=1.0)
put(13.0, sub(38, 2.0), g=0.55)
put(13.0, stab(Dadd9 + [74, 78], d=2.0, cutoff=3000), g=0.5)
put(13.0, pad(Dadd9 + [74, 76], 2.0, g=0.32, cutoff=2400))
for i, n in enumerate([74, 76, 78, 81, 86]):                             # the name types on
    put(13.0 + i * 0.1, pluck(n, 0.7, 4200), g=0.12, pan=-0.4 + i * 0.2)
put(14.0, sweep(500, 2600, 0.6, g=0.05, curve=1.0), pan=0.3)             # the sheen

# ---------- extra weight for the camera hits ----------
put(12.0, kick(big=1.3, d=0.5), g=0.8)                                   # the whip into the ink
put(12.0, sweep(1400, 90, 0.35, g=0.18, curve=0.6))
put(9.5, sweep(60, 30, 1.2, g=0.35, curve=1.0))                          # sub drop under the tunnel
put(4.5, sweep(70, 35, 0.8, g=0.3, curve=1.0))                           # and under the first card
for h in (1.0, 7.0, 9.5, 13.0):                                          # sparks: tiny bright ticks
    for k in range(10):
        put(h + 0.02 + k * 0.028 * (1 + (k % 3) * 0.4), drip(2400 + 300 * (k % 4), 4200, 0.025, 0.05), pan=((k * 37) % 20 - 10) / 10)

# ---------- master ----------
mix = np.stack([L, Rr])
# a short room so it sounds like one space: two decorrelated decaying noise tails
irt = tt(1.6)
ir = [lp(rng.standard_normal(len(irt)), 5000) * np.exp(-irt * 3.4) for _ in range(2)]
wet = np.stack([fftconvolve(mix[0], ir[0])[:N], fftconvolve(mix[1], ir[1])[:N]])
wet = hp(wet, 200)
mix = mix + wet * (0.18 / np.max(np.abs(wet)) * np.max(np.abs(mix)))
mix = hp(mix, 28)
mix = np.tanh(mix / np.max(np.abs(mix)) * 1.6) / np.tanh(1.6)
fade = np.ones(N)
fade[int(14.6 * SR):] = np.linspace(1, 0, N - int(14.6 * SR)) ** 1.5
mix = mix * fade * 0.89

out = sys.argv[1] if len(sys.argv) > 1 else 'score.wav'
pcm = (mix.T * 32767).astype('<i2')
import wave
with wave.open(out, 'wb') as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print('wrote', out)
