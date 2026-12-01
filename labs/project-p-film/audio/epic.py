"""The epic score for Project P (5:00): the film's own motif (E - B - A / E - B - G, A minor) grown into a full
orchestral piece: low brass and timpani in the dark, a cello ostinato from the fire onwards, the whole orchestra
by the 1960s, one bar of silence before "Lo.", the biggest statement after it, a drop to almost nothing for
"keep a copy", and the final chord under the logo. No bells, no airy hiss: recorded instruments only (VSCO 2 CE, CC0).

    VSCO_DIR=/path/to/VSCO-2-CE python3 epic.py OUT_DIR
Writes OUT_DIR/epic/epic_music.wav (+ stems) at 48 kHz.
"""
import os
import re
import sys

import numpy as np

import engine as E
from engine import SR, db, sec

OUT = sys.argv[1]
RNG = np.random.default_rng(96)
BPM = 96.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT                       # 2.5 s: six bars per 15 s scene
LEN = 300.0


# ---------------------------------------------------------------- instruments: every file indexed by note and velocity
_IDX = {}
def index(folder):
    if folder not in _IDX:
        rows = []
        for f in sorted(os.listdir(os.path.join(E.VSCO, folder))):
            m = re.search(r'_([A-G]#?)(-?\d)_v(\d)', f)
            if m and f.endswith('.wav'):
                rows.append((E.midi(m.group(1) + m.group(2)), int(m.group(3)), f))
        _IDX[folder] = rows
    return _IDX[folder]

FOLDERS = {
    'cello_spic': 'Strings/Cello Section/spic', 'viola_spic': 'Strings/Viola Section/spic', 'vln_spic': 'Strings/Violin Section/Spic',
    'bass_spic': 'Strings/Solo Contrabass/Spic', 'cello': 'Strings/Cello Section/susvib', 'cello_trem': 'Strings/Cello Section/trem',
    'violins': 'Strings/Violin Section/susVib', 'viola': 'Strings/Viola Section/susvib', 'horn': 'Brass/F Horn/sus',
    'horn_stac': 'Brass/F Horn/stac', 'tbn': 'Brass/Tenor Trombone/sus', 'tpt': 'Brass/Trumpet/sus', 'tuba': 'Brass/Tuba/sus',
    'tuba_stac': 'Brass/Tuba/stac', 'tbn_stac': 'Brass/Tenor Trombone/stac',
}

def note(inst, n, vel=0.7):
    """One note: nearest recorded pitch (repitched the rest), velocity layer nearest to vel (0..1), random round-robin."""
    m = E.midi(n) if isinstance(n, str) else n
    rows = index(FOLDERS[inst])
    vs = sorted({v for _, v, _ in rows})
    want = vs[min(len(vs) - 1, int(round(vel * (len(vs) - 1))))]
    best = min(abs(r[0] - m) for r in rows)
    cands = [r for r in rows if abs(r[0] - m) == best]
    layer = [r for r in cands if r[1] == want] or cands
    r = layer[RNG.integers(len(layer))]
    return E.sample(os.path.join(FOLDERS[inst], r[2]), m - r[0])

def held(inst, n, dur, vel=0.7, fin=0.05, fout=0.6):
    """A sustained note of any length: the recording, then its middle looped with cross-fades if it is too short."""
    x = note(inst, n, vel)
    need = sec(dur + fout)
    if len(x) < need:
        a, b = int(len(x) * 0.35), int(len(x) * 0.85)
        loop, xf = x[a:b], sec(0.25)
        out = x[:b].copy()
        while len(out) < need:
            w = np.linspace(0, 1, xf)[:, None]
            out[-xf:] = out[-xf:] * np.cos(w * np.pi / 2) + loop[:xf] * np.sin(w * np.pi / 2)
            out = np.concatenate([out, loop[xf:]])
        x = out
    return E.fade(x[:need], fin, fout)

def perc(name):
    p = os.path.join(E.VSCO, 'Percussion')
    files = sorted(f for f in os.listdir(p) if f.startswith(name))
    return lambda v=1.0: E.sample('Percussion/' + files[min(len(files) - 1, int(v * (len(files) - 1)))])

BD = perc('BDrumNewhit')
CRASH = perc('cymbal-crash1')
def timp(v=1.0, semis=0.0):
    files = sorted(f for f in os.listdir(os.path.join(E.VSCO, 'Percussion/Timpani')) if f.startswith('Timpani1') or f.startswith('Timpani2'))
    f = files[min(len(files) - 1, int(v * (len(files) - 1)))]
    return E.sample('Percussion/Timpani/' + f, semis)

# ---------------------------------------------------------------- stems
class Bus:
    def __init__(self):
        self.buf = np.zeros((sec(LEN + 20), 2), np.float32)
    def add(self, x, t, g=0.0, p=0.0):
        x = E.pan(E.stereo(x), p) if p else E.stereo(x)
        i = sec(t); j = min(len(self.buf), i + len(x))
        if j > i:
            self.buf[i:j] += x[:j - i] * db(g)

strings, brass, drums, low = Bus(), Bus(), Bus(), Bus()
at = lambda bar, beat=0.0: bar * BAR + beat * BEAT

# harmony: i - VI - III - VII (Am F C G), two bars each
CH = {'E': ['E', 'G#', 'B'], 'Bb': ['A#', 'D', 'F'], 'Am': ['A', 'C', 'E'], 'F': ['F', 'A', 'C'], 'C': ['C', 'E', 'G'], 'G': ['G', 'B', 'D'], 'Em': ['E', 'G', 'B'], 'Dm': ['D', 'F', 'A']}
PROG = ['Am', 'F', 'Dm', 'E']          # dark: harmonic minor, the E major pulls back to A minor
def chord_at(bar):
    return PROG[(bar // 2) % 4]

def ostinato(inst, b0, b1, octave, vel, g, p=0.0):
    """8ths on the chord root: R R R' R R R' R 5 (the classic driving figure)."""
    for bar in range(b0, b1):
        r = CH[chord_at(bar)][0]
        for k, step in enumerate([0, 0, 12, 0, 0, 12, 0, 7]):
            acc = 1.0 if k in (0, 3, 6) else 0.75
            m = E.midi(r + str(octave)) + step
            strings.add(E.trim(note(inst, m, vel * acc), BEAT * 0.55, 0.08), at(bar, k * 0.5), g + (0 if k in (0, 3, 6) else -3), p)

def arp16(inst, b0, b1, octave, vel, g, p=0.0):
    """16ths over the chord: 5 1' 3' 1' (high violins)."""
    for bar in range(b0, b1):
        r, t3, f5 = CH[chord_at(bar)]
        base = E.midi(r + str(octave))
        tones = [E.midi(f5 + str(octave)) if E.midi(f5 + str(octave)) > base else E.midi(f5 + str(octave)) + 12, base + 12,
                 E.midi(t3 + str(octave)) + (12 if E.midi(t3 + str(octave)) < base else 0) + 12 - 12, base + 12]
        for k in range(16):
            m = tones[k % 4]
            strings.add(E.trim(note(inst, m, vel * (1.0 if k % 4 == 0 else 0.7)), BEAT * 0.3, 0.05), at(bar, k * 0.25), g + (0 if k % 4 == 0 else -4), p)

def pads(insts, b0, b1, g, vel=0.6, octs=(3,), bus=None, p=0.0, chords=None):
    bus = bus or strings
    for bar in range(b0, b1, 2):
        c = chords[(bar - b0) // 2 % len(chords)] if chords else chord_at(bar)
        for inst in insts:
            for o in octs:
                for k, nn in enumerate(CH[c]):
                    bus.add(held(inst, nn + str(o + (1 if k and E.NOTE[nn] < E.NOTE[CH[c][0]] else 0)), 2 * BAR, vel, 0.25, 0.5), at(bar), g, p + (k - 1) * 0.25)

def bass_line(inst, b0, b1, octave, g, vel=0.7, bus=None):
    bus = bus or low
    for bar in range(b0, b1, 2):
        bus.add(held(inst, CH[chord_at(bar)][0] + str(octave), 2 * BAR, vel, 0.1, 0.4), at(bar), g)

MOTIF = [('E', 4, 2), ('B', 4, 2), ('A', 4, 4), ('E', 4, 2), ('B', 4, 2), ('G', 4, 4), ('C', 5, 2), ('B', 4, 2), ('A', 4, 6), (None, 0, 2)]
def motif(inst, bar0, g, vel=0.7, shift=0, slow=1.0, bus=None, p=0.0):
    bus = bus or brass
    t = at(bar0)
    for n, o, beats in MOTIF:
        d = beats * BEAT * slow
        if n:
            bus.add(held(inst, E.midi(n + str(o)) + shift, d * 0.95, vel, 0.06, 0.35), t, g, p)
        t += d

def stabs(b0, b1, g, vel=0.85, every=1):
    """Short brass chord hits in a 3-3-2 rhythm (beats 0, 1.5, 3): the driving figure that replaces the long melody."""
    for bar in range(b0, b1, every):
        r, t3, f5 = CH[chord_at(bar)]
        for k, beat in enumerate([0.0, 1.5, 3.0]):
            acc = 1.0 if k == 0 else 0.8
            for inst, n, o, gg in [('tbn_stac', r, 2, 0), ('tbn_stac', f5, 2, -2), ('horn_stac', r, 3, -1), ('horn_stac', t3, 3, -3), ('horn_stac', f5, 3, -3)]:
                m = E.midi(n + str(o)) + (12 if E.NOTE[n] < E.NOTE[r] else 0)
                brass.add(E.trim(note(inst, m, vel * acc), BEAT * 0.6, 0.08), at(bar, beat), g + gg + (0 if k == 0 else -2), p=(gg + 1.5) * 0.12)

def drums_pattern(b0, b1, g, full=True):
    for bar in range(b0, b1):
        drums.add(BD(1.0), at(bar), g)
        drums.add(timp(0.9), at(bar), g - 2)
        if full:
            drums.add(BD(0.7), at(bar, 1.5), g - 4)
            drums.add(timp(0.7, -2), at(bar, 2), g - 3)
            drums.add(BD(0.8), at(bar, 3), g - 3)
            drums.add(BD(0.6), at(bar, 3.5), g - 6)
        else:
            drums.add(BD(0.6), at(bar, 2), g - 6)

def roll(t0, t1, g0, g1, semis=0.0):
    """A timpani roll that swells into the next hit."""
    t = t0
    while t < t1:
        k = (t - t0) / (t1 - t0)
        drums.add(timp(0.3 + 0.6 * k, semis), t, g0 + (g1 - g0) * k, p=RNG.uniform(-.15, .15))
        t += 0.075 + 0.02 * RNG.random()

def hit(t, g=0.0, crash=True):
    drums.add(BD(1.0), t, g); drums.add(timp(1.0), t, g); drums.add(timp(1.0, -5), t, g - 2)
    if crash:
        drums.add(CRASH(1.0), t, g - 4)

# ---------------------------------------------------------------- the piece (bars of 2.5 s; scene k starts at bar 6k)
# 0:00-0:45  the dark, the stars, the young world: low brass rising, timpani rolls into three hits
low.add(held('tuba', 'A1', 15, 0.6, 6.0, 1.0), 0.0, 4)
strings.add(held('cello_trem', 'A2', 15, 0.5, 5.0, 1.0), 2.0, 0)
roll(10.0, 15.0, -30, -10); hit(15.0, -8)
for nn, o in [('A', 2), ('E', 3)]: brass.add(held('tbn', nn + str(o), 14, 0.6, 4.0, 1.5), 15.0, -8)
low.add(held('tuba', 'A1', 14, 0.7, 2.0, 1.0), 15.0, -6)
strings.add(held('cello', 'A2', 14, 0.6, 3.0, 1.0), 15.0, -8)
roll(25.5, 30.0, -26, -8); hit(30.0, -6)
pads(['horn', 'tbn'], 12, 18, -9, 0.7, octs=(3,), bus=brass, chords=['F', 'G', 'Am'])
low.add(held('tuba', 'F1', 5, 0.8), 30.0, -5); low.add(held('tuba', 'G1', 5, 0.8), 35.0, -5); low.add(held('tuba', 'A1', 5, 0.8), 40.0, -5)
roll(41.0, 45.0, -24, -6); hit(45.0, -5)

# 0:45-1:30  the plains, the fire: a heartbeat, then the cello ostinato and the horn states the motif
for bar in range(18, 24):
    drums.add(BD(0.8), at(bar), -10); drums.add(BD(0.5), at(bar, 0.5), -16)
strings.add(held('cello', 'A2', 15, 0.5, 2.0, 1.5), 45.0, -10)
ostinato('cello_spic', 24, 36, 2, 0.6, -9)
pads(['cello', 'viola'], 24, 36, -14, 0.5)
stabs(25, 36, -12, 0.6, every=2)     # short brass stabs in place of the long melody
for bar in range(24, 36): drums.add(timp(0.8), at(bar), -10)

# 1:30-2:30  seeds, cities, writing, the press: the orchestra builds
hit(90.0, -6)
ostinato('cello_spic', 36, 60, 2, 0.75, -8, -0.2)
ostinato('bass_spic', 36, 60, 1, 0.7, -9, 0.0)
ostinato('viola_spic', 48, 60, 3, 0.6, -12, 0.3)
pads(['tbn', 'horn'], 36, 60, -12, 0.6, bus=brass)
bass_line('tuba', 36, 60, 1, -8)
drums_pattern(36, 48, -8, full=False); drums_pattern(48, 60, -7, full=True)
stabs(37, 60, -9, 0.8)     # short brass stabs in place of the long melody
drums.add(CRASH(0.8), 120.0, -10)

def brass_hammer(b0, b1, g, vel=0.85):
    # the dark trailer engine: low brass hammering 8ths on the root, horns doubling the accents
    for bar in range(b0, b1):
        r = CH[chord_at(bar)][0]
        for k, step in enumerate([0, 0, 0, 12, 0, 0, 7, 0]):
            m = E.midi(r + '1') + step
            low.add(E.trim(note('tuba_stac', m, vel * (1.0 if k in (0, 3, 6) else 0.7)), BEAT * 0.45, 0.06), at(bar, k * 0.5), g + (0 if k in (0, 3, 6) else -4))
            if k in (0, 3, 6):
                brass.add(E.trim(note('horn_stac', m + 24, vel), BEAT * 0.45, 0.06), at(bar, k * 0.5), g - 4)
brass_hammer(48, 60, -9, 0.75)

# 2:30-3:25  ideas, electricity, voices, the 1960s: everything, motif high in the trumpets
hit(150.0, -4)
ostinato('cello_spic', 60, 82, 2, 0.9, -7, -0.2); ostinato('bass_spic', 60, 82, 1, 0.85, -8)
ostinato('viola_spic', 60, 82, 3, 0.8, -10, 0.3); arp16('vln_spic', 64, 82, 4, 0.8, -12, 0.15)
pads(['tbn', 'horn'], 60, 82, -9, 0.8, bus=brass); pads(['cello', 'viola'], 60, 82, -12, 0.6, octs=(3,))
bass_line('tuba', 60, 82, 1, -6, 0.9)
drums_pattern(60, 82, -5, full=True)
for b in range(60, 82, 4): drums.add(CRASH(0.7), at(b), -11)
stabs(61, 82, -6, 0.9)     # short brass stabs in place of the long melody
roll(201.0, 205.0, -16, -2)
# 3:25-3:31  one bar of nothing before "Lo."

brass_hammer(60, 82, -7, 0.9)

# 3:31-4:00  online, the pocket: the biggest statement, half-time
hit(211.0, -2)
ostinato('cello_spic', 85, 96, 2, 1.0, -6); ostinato('bass_spic', 85, 96, 1, 1.0, -7); arp16('vln_spic', 85, 96, 4, 0.9, -11)
pads(['tbn', 'horn'], 85, 96, -7, 0.9, bus=brass); pads(['cello', 'viola'], 85, 96, -10, 0.8, octs=(3,))
bass_line('tuba', 85, 96, 1, -5, 1.0)
for bar in range(85, 96):
    drums.add(BD(1.0), at(bar), -3); drums.add(timp(1.0), at(bar), -4); drums.add(timp(0.9, -5), at(bar, 2), -5)
    if bar % 2 == 0: drums.add(CRASH(0.9), at(bar), -10)
stabs(85, 96, -3, 1.0)     # short brass stabs in place of the long melody

brass_hammer(85, 96, -5, 1.0)

# 4:00-4:30  asks a machine; the buildings keep a copy: almost nothing, a low unresolved tension
hit(240.0, -6, crash=False)
low.add(held('tuba', 'A1', 30, 0.6, 1.0, 3.0), 240.0, 6)
strings.add(held('cello_trem', 'A2', 29, 0.5, 2.0, 3.0), 240.5, 4)
strings.add(held('cello_trem', 'A#2', 20, 0.4, 6.0, 3.0), 248.0, 0)        # the semitone that will not resolve
for k in range(6): drums.add(timp(0.6), 242.5 + k * 4.5, -6)

# 4:30-4:47  bring it home: the motif slow and full, swelling into the last chord
pads(['viola', 'cello'], 108, 114, -9, 0.7, chords=['F', 'G', 'Am'])
stabs(108, 114, -6, 0.9, every=1)     # short brass stabs in place of the long melody
bass_line('tuba', 108, 114, 1, -7)
roll(282.0, 287.0, -20, 0)
# 4:47-5:00  the logo: one great A minor chord, ringing out
hit(287.0, 0)
for inst, nn, g in [('tuba', 'A1', -3), ('tbn', 'A2', -5), ('tbn', 'E3', -6), ('horn', 'A3', -4), ('horn', 'C4', -6), ('horn', 'E4', -6),
                    ('cello', 'A2', -6), ('viola', 'E3', -8), ('viola', 'A3', -9)]:
    (brass if inst in ('tbn', 'horn', 'tpt') else low if inst == 'tuba' else strings).add(held(inst, nn, 9, 0.9, 0.02, 4.0), 287.0, g)

# ---------------------------------------------------------------- mix: each section in its own hall, then master
def stage(bus, wet, **room):
    return E.reverb(bus.buf, wet_db=wet, dry=1.0, **room)[:sec(LEN + 6)]
HALL = dict(E.HALL, rt60=3.0)
mix = E.lp(stage(strings, -8, **HALL), 6500, 1) + E.lp(stage(brass, -6, **HALL), 5000, 1) + stage(drums, -10, **dict(HALL, rt60=2.4)) + stage(low, -9, **HALL)
mix = E.hp(mix, 28, 2)[:sec(LEN)]
mix = E.fade(mix, 0.5, 2.0)
g = db(-16.0 - E.lufs(mix))
mix *= g
pk = np.abs(mix).max()
if pk > db(-1.0):
    mix *= db(-1.0) / pk
os.makedirs(os.path.join(OUT, 'epic'), exist_ok=True)
E.write(os.path.join(OUT, 'epic', 'epic_music.wav'), mix)
print('epic music', round(E.lufs(mix), 1), 'LUFS, peak', round(20 * np.log10(np.abs(mix).max()), 1), 'dBFS')
