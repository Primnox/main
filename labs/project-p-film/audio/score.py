"""Builds the full 5:00 music, ambience, effects and bells for Project P.

    VSCO_DIR=/path/to/VSCO-2-CE python3 score.py OUT_DIR

Writes 48 kHz 24-bit stems that sum to the mix, the mix itself, a version
pre-ducked under the estimated narration, and the one-shot effects so the
editor can re-time them against the real clips.
"""
import os
import sys

import numpy as np

import engine as E
import sfx as S
from engine import DUR, N, SR, db, sec

OUT = sys.argv[1] if len(sys.argv) > 1 else "out"
RNG = np.random.default_rng(5)

VALLEY = dict(rt60=1.9, pre=0.09, damp=3000.0, size=2.2, seed=17)
SPACES = {"hall": E.HALL, "space": E.SPACE, "cave": E.CAVE, "room": E.ROOM, "studio": E.STUDIO, "valley": VALLEY}


# ------------------------------------------------------------------ buses

class Bus:
    """A stem with reverb sends: dry signal plus one shared send per acoustic space."""

    def __init__(self, name):
        self.name = name
        self.dry = np.zeros((N + sec(30), 2), np.float32)
        self.sends = {}

    def add(self, x, t, level=0.0, p=None, send=None, dry=0.0):
        x = E.stereo(x) if p is None else E.pan(x, p)
        x = x * db(level)
        i = sec(t)
        j = min(len(self.dry), i + len(x))
        if j <= i:
            return
        if dry is not None:
            self.dry[i:j] += x[: j - i] * db(dry)
        for space, s_db in (send or {}).items():
            buf = self.sends.setdefault(space, np.zeros_like(self.dry))
            buf[i:j] += x[: j - i] * db(s_db)

    def render(self):
        out = self.dry.copy()
        for space, buf in self.sends.items():
            if not np.any(buf):
                continue
            wet = E.reverb(buf, wet_db=0, dry=0.0, **SPACES[space])
            out += wet[: len(out)]
        return out[:N]


def rms_to(x, target_db):
    x = E.stereo(x)
    env = np.sqrt(np.mean(x ** 2, axis=1))
    live = env[env > env.max() * db(-40)] if env.max() > 0 else env
    r = np.sqrt(np.mean(live ** 2)) + 1e-12
    return (x * db(target_db) / r).astype(np.float32)


def peak_to(x, target_db):
    return (x * db(target_db) / (np.abs(x).max() + 1e-12)).astype(np.float32)


def loop_to(x, length, xfade=4.0):
    """Tile a texture to any length with equal-power crossfades."""
    x = E.stereo(x)
    n, f = sec(length), sec(xfade)
    out = np.zeros((n + len(x), 2), np.float32)
    pos, k = 0, 0
    ramp_in = np.sin(np.linspace(0, np.pi / 2, f))[:, None]
    ramp_out = np.cos(np.linspace(0, np.pi / 2, f))[:, None]
    while pos < n:
        seg = x.copy()
        if k > 0:
            seg[:f] *= ramp_in
        seg[-f:] *= ramp_out
        out[pos:pos + len(seg)] += seg
        pos += len(seg) - f
        k += 1
    return out[:n]


def env_curve(length, points):
    """Gain curve over a clip-local timeline, points [(t, dB)]."""
    return E.automation(points, sec(length))[:, None]


def pan_sweep(x, p0, p1):
    m = E.mono(x)
    p = np.linspace(p0, p1, len(m))
    a = (p + 1) * np.pi / 4
    return np.stack([m * np.cos(a), m * np.sin(a)], 1).astype(np.float32) * np.sqrt(2)


def place_texture(bus, tex, t0, t1, level, fin=3.0, fout=3.0, curve=None, send=None, dry=0.0):
    length = t1 - t0
    y = loop_to(tex, length)
    y = E.fade(y, fin, fout)
    if curve:
        y = y * env_curve(length, curve)
    bus.add(rms_to(y, level) if curve is None else y * db(level) / _tex_rms(tex), t0, send=send, dry=dry)


TEXTURES_RMS = {}


def _tex_rms(tex):
    key = id(tex)
    if key not in TEXTURES_RMS:
        TEXTURES_RMS[key] = float(np.sqrt(np.mean(tex ** 2))) + 1e-12
    return TEXTURES_RMS[key]


# ------------------------------------------------------------------ textures (all from real recordings)

def textures():
    T = {}
    cb = E.cbass("A1", 1)[: sec(6.5)] + E.cbass("A1", 3)[: sec(6.5)]
    T["drone"] = S.paulstretch(cb, 9, win=0.5, seed=1)
    T["fifth"] = S.paulstretch(E.cbass("E2", 1)[: sec(7)] + E.cbass("E2", 3)[: sec(7)] * 0.5, 9, win=0.5, seed=2)
    vib = np.concatenate([E.sample("Percussion/vibraring_v1_rr1.wav"), E.sample("Percussion/vibraring_v1_rr2.wav")])
    T["glass"] = S.paulstretch(vib, 28, win=0.3, seed=3)
    T["high"] = S.paulstretch(E.violins("E4")[: sec(11)] + E.violins("B4")[: sec(11)] * 0.7, 6, win=0.4, seed=4)
    T["thin"] = S.paulstretch(E.violins("D5")[: sec(10)] + E.violins("A4")[: sec(10)] * 0.4, 6, win=0.4, seed=5)
    a1 = E.cbass("A1", 1)
    L = sec(6.0)
    T["uneasy"] = S.paulstretch(a1[:L] + E.repitch(a1, 1.0)[:L] * 0.6 + E.cello("E3")[:L] * 0.3, 9, win=0.5, seed=6)
    warm = (E.cello("A2")[: sec(8)] + E.cello("E3")[: sec(8)] * 0.8 + E.violins("A3")[: sec(8)] * 0.6
            + E.repitch(E.violins("C4"), 1.0)[: sec(8)] * 0.45 + E.violins("E4")[: sec(8)] * 0.4)
    T["warm"] = S.paulstretch(warm, 5, win=0.45, seed=7)
    T["calm"] = S.paulstretch(E.cello("A2")[: sec(8)] + E.violins("E4")[: sec(8)] * 0.5 + E.violins("C4")[: sec(8)] * 0.4, 5, win=0.45, seed=8)
    return T


# ------------------------------------------------------------------ narration estimate (for the ducked premix and subtitles)

LINES = [
    (5.0, "Thirteen point eight billion years ago, everything began.", 0),
    (17.0, "Out of the dark came stars, and around them, worlds.", 0),
    (32.0, "Nearly four billion years ago, on one small world, life.", 0),
    (47.0, "Three hundred thousand years ago, on these plains, lives an unremarkable animal. It is not fast. It has no claws, no armour.", 0),
    (61.0, "Its one habit: it tells the others what it knows. When an elder dies, a little of the world's knowledge goes with them.", 0),
    (77.0, "Over fifty thousand years ago, someone on an island in Indonesia paints a pig on a wall. It is still here.", 0),
    (92.0, "Twelve thousand years ago, we plant the first seeds. In time, there are cities.", 0),
    (107.0, "Five thousand years ago, writing arrives. The earliest tablets are mostly records of grain and goods.", 0),
    (122.0, "A thought can now outlive the one who had it. But only a few can read.", 0),
    (137.0, "In the 1450s, a press. Within fifty years, millions of books.", 0),
    (152.0, "Ideas begin to travel faster than armies. Ordinary people read, and question, and argue.", 0),
    (167.0, "Then electricity. A message that once took weeks by ship now takes minutes.", 0),
    (182.0, "Then voices through the air. Then pictures, in every living room.", 0),
    (196.0, 'In 1969, one computer sends another its first message. It is meant to say "login." It crashes after two letters: "Lo."', 1.0),
    (212.0, "Within a lifetime, more than five billion of us are online.", 0),
    (227.0, "Most of what we know now fits in a pocket.", 0),
    (242.0, "And now, the animal does something new. It asks a machine.", 0),
    (257.0, "Every question travels to a building far away. And many of those buildings keep a copy.", 0),
    (270.5, "The animal that began by trusting its own memory has placed it in other hands. It may be time to bring it home.", 1.0),
    (291.0, "Project P.", 0),
]


def line_windows():
    out = []
    for start, text, beat in LINES:
        words = len(text.replace('"', "").split())
        sentences = max(1, sum(text.count(c) for c in ".:?") - (1 if text.endswith('"') else 0))
        dur = words / 2.0 + 0.7 * (sentences - 1) + beat
        out.append((start, start + dur, text))
    return out


# ------------------------------------------------------------------ pulse tempo map

def beat_times():
    segs = [(135.0, 165.0, 60, 60), (165.0, 170.0, 60, 80), (170.0, 198.0, 80, 80), (210.0, 224.0, 80, 100), (224.0, 240.0, 100, 100)]
    beats = []
    for t0, t1, b0, b1 in segs:
        t = t0
        while t < t1 - 1e-6:
            beats.append(t)
            bpm = b0 + (b1 - b0) * (t - t0) / (t1 - t0)
            t += 60.0 / bpm
    return beats


# ------------------------------------------------------------------ the score

def build():
    T = textures()
    music, amb, fx, bells = Bus("music"), Bus("ambience"), Bus("effects"), Bus("bells")
    oneshots = {}

    def keep(name, x):
        oneshots.setdefault(name, E.stereo(x))
        return x

    def pno(note, t, level, dyn=1, p=0.0, send=-3.0):
        music.add(peak_to(E.piano(note, dyn), level), t, p=p, send={"hall": send})

    # 1: the dark opens
    t = np.arange(sec(300)) / SR
    sub = (np.sin(2 * np.pi * 55 * t) + 0.35 * np.sin(2 * np.pi * 110 * t + 1) + 0.12 * np.sin(2 * np.pi * 165 * t + 2)).astype(np.float32)
    sub_curve = E.automation([(0, -120), (3, -80), (12, -52), (40, -52), (46, -60), (60, -120)])
    music.add(E.stereo(sub * sub_curve), 0.0, level=0)
    place_texture(music, T["drone"], 3.0, 62.0, -40, fin=8.0, fout=4.0,
                  curve=[(0, -16), (9, 0), (27, 0), (35, 2), (42, -3), (45, -9), (59, -12)], send={"space": -8}, dry=-2)
    for i, tc in enumerate([4.2, 5.9, 7.1, 8.8, 10.4, 11.3, 12.9, 14.1, 16.6, 19.3]):
        ch = keep("star_chime", S.glass_chime(seed=i))
        fx.add(peak_to(ch, -34 + RNG.uniform(-3, 2)), tc, p=RNG.uniform(-0.8, 0.8), send={"space": 2}, dry=-8)
        if i % 3 == 0:
            tri = E.repitch(E.sample(f"Percussion/Triangle3-HitM_v1_rr{1 + i % 2}_Sum.wav"), RNG.uniform(2, 7))
            fx.add(peak_to(E.hp(tri, 2500), -40), tc + 0.03, p=RNG.uniform(-0.6, 0.6), send={"space": 0}, dry=-10)

    # 2: galaxies (pad on the fifth, opening)
    fifth = E.sweep_lp(loop_to(T["fifth"], 30.0), 250, 5000)
    fifth = E.fade(fifth, 9.0, 6.0) * env_curve(30.0, [(0, -6), (14, 0), (22, 0), (30, -8)])
    music.add(rms_to(fifth, -40), 15.0, send={"space": -6})
    amb.add(rms_to(S.airy_swell(15.5, seed=2), -44), 15.0, send={"space": -2}, dry=-6)

    # 3: young Earth, under the water
    under = E.fade(S.underwater_bed(10.0), 2.5, 2.0)
    amb.add(rms_to(E.lp(under, 500), -36), 36.5)
    for i, tb in enumerate([38.2, 40.6, 43.1]):
        b = E.sample(["Miscellania Raw/Misc 1/bubbles.wav", "Miscellania Raw/Misc 1/bubbles2.wav", "Miscellania Raw/Misc 1/bubbles4.wav"][i])
        fx.add(peak_to(E.lp(b, 2800), -30), tb, p=RNG.uniform(-0.5, 0.5), send={"studio": -8})
    for k in range(14):
        tb = 37.6 + RNG.uniform(0, 7.5)
        fx.add(peak_to(E.lp(S.bubble(seed=k, size=RNG.uniform(0.6, 1.6)), 2500), -38), tb, p=RNG.uniform(-0.7, 0.7))
    for k, tc in enumerate([40.0, 41.6, 42.9, 44.1]):
        fx.add(peak_to(keep("cell_pulse", S.cell_pulse(k)), -30 + k), tc, p=0.15, send={"studio": -6})

    # 4: savanna at dawn
    amb.add(rms_to(E.fade(S.wind(16.5, seed=4, low=140, high=600, gust_rate=0.09), 2.0, 1.5), -37), 44.5)
    bird = keep("bird_call", S.bird_call(1))
    amb.add(peak_to(bird, -38), 52.3, p=0.55, send={"valley": 0}, dry=-7)
    amb.add(peak_to(bird, -46), 56.9, p=0.62, send={"valley": 0}, dry=-9)
    for note, tn in [("E4", 45.8), ("A3", 49.9), ("D4", 54.0), ("C4", 58.0)]:
        pno(note, tn, -24, 1, p=RNG.uniform(-0.2, 0.2))

    # 5: the fire circle, first statement of the motif
    amb.add(rms_to(E.fade(keep("fire_bed", S.fire(16.5, seed=5)), 1.0, 1.8), -44), 59.5, p=None, send={"studio": -14})
    amb.add(rms_to(E.fade(S.wind(16.0, seed=6, low=120, high=450, gust_rate=0.2), 2, 2), -45), 59.5)
    pno("A2", 62.6, -30, 1)
    for note, tn, d in [("E4", 62.6, 2), ("B4", 64.1, 2), ("A4", 66.0, 2), ("E4", 69.8, 1), ("B4", 71.2, 1), ("G4", 73.3, 1)]:
        pno(note, tn, -21 if d == 2 else -24, d)

    # 6: the cave wall
    for k, tdp in enumerate([76.2, 79.6, 83.9, 86.1, 88.4]):
        fx.add(peak_to(keep("cave_drip", S.drip(seed=k)), -20), tdp, p=RNG.uniform(-0.6, 0.6), send={"cave": 1}, dry=-5)
    torch = E.fade(S.torch_roar(15.5), 2, 2) * env_curve(15.5, [(0, -6), (2, 0), (4, -4), (8, 1), (11, -3), (15.5, -6)])
    amb.add(rms_to(torch, -43), 75.0, send={"cave": -4})
    amb.add(peak_to(S.whoosh(1.6, seed=3, f0=150, f1=900), -36), 76.8, p=-0.3, send={"cave": -2})
    for note, tn in [("E4", 79.0), ("B4", 80.6), ("A4", 82.7)]:
        music.add(peak_to(E.piano(note, 1), -25), tn, send={"cave": 0}, dry=-5)

    # 7: fields and the first city
    grass = E.fade(S.wind(15.5, seed=7, low=700, high=3000, gust_rate=0.25, bright=1.0), 2, 1)
    amb.add(rms_to(grass, -42), 90.0)
    amb.add(rms_to(E.fade(S.crickets(10.5, count=6, seed=7), 3.5, 1.0), -46), 95.5, send={"valley": -6})
    city = E.fade(E.lp(S.crowd(8.0, voices=22, seed=7), 900), 5.0, 1.0)
    amb.add(rms_to(city, -51), 98.0, send={"valley": -4})
    for inst, note, tn, lvl in [(E.cello, "A2", 90.5, -37), (E.violins, "C4", 95.0, -40), (E.violins, "E4", 97.0, -40), (E.cello, "A2", 99.5, -38)]:
        x = E.fade(inst(note)[: sec(9)], 1.2, 3.0)
        music.add(rms_to(x, lvl), tn, p=RNG.uniform(-0.3, 0.3), send={"hall": -2})
    for note, tn in [("E4", 92.0), ("B4", 93.5), ("A4", 95.4)]:
        pno(note, tn, -26, 1)

    # 8: the clay tablet
    tc, k = 106.2, 0
    while tc < 118.6:
        x = keep("clay_mark", S.clay_press(seed=k))
        fx.add(peak_to(x, -24 + RNG.uniform(-2, 1.5)), tc, p=-0.45 + 0.9 * (tc - 106) / 13, send={"studio": -10})
        tc += 1.05  # fixed grid: each tap matches a mark pressed on screen (scene 8)
        k += 1
    for note, tn in [("A3", 106.0), ("E4", 109.2), ("C4", 112.6), ("B3", 115.7), ("E4", 118.4)]:
        music.add(peak_to(E.harp(note), -22), tn, p=RNG.uniform(-0.4, 0.4), send={"hall": -2})

    # 9: paper and scribes
    slosh = E.lp(E.fade(S.underwater_bed(3.5, seed=9), 0.8, 1.0), 900)
    fx.add(rms_to(slosh, -40), 120.0)
    for k in range(6):
        fx.add(peak_to(S.drip(seed=40 + k, f0=RNG.uniform(1100, 1800)), -32), 123.6 + k * RNG.uniform(0.18, 0.32), p=0.1)
    fx.add(peak_to(keep("paper_lift", S.paper_rustle(2.4, seed=9)), -28), 122.9, p=0.1, send={"studio": -10})
    fx.add(peak_to(keep("quill", S.quill(5.0, seed=9)), -29), 126.5, p=0.2, send={"studio": -12})
    amb.add(rms_to(E.fade(S.candle(11.0), 2, 2), -47), 124.5, send={"studio": -10})
    fx.add(peak_to(S.paper_rustle(1.2, seed=19), -31), 133.2, p=0.15, send={"studio": -10})
    for note, tn in [("G3", 120.5), ("C4", 121.6), ("E4", 122.7), ("A3", 127.8), ("E4", 129.0)]:
        music.add(peak_to(E.harp(note), -23), tn, p=RNG.uniform(-0.4, 0.4), send={"hall": -2})
    place_texture(music, T["calm"], 121.0, 136.0, -36, fin=4, fout=3, send={"hall": -4})

    # pulse: real contrabass pizzicato on a tempo map, 60 -> 80 -> (gap) -> 100 bpm
    for k, tb in enumerate(beat_times()):
        lvl = -22
        if 165 <= tb < 195:
            lvl = -21
        if 195 <= tb < 199:
            lvl = -21 - (tb - 195) * 5
        if 210 <= tb < 224:
            lvl = -22 + (tb - 210) / 14 * 4
        if tb >= 224:
            lvl = -24 - max(0, tb - 234) * 3  # ducks under the crowd, then out
        pz = E.lp(E.cbass_pizz("A1", 1, 1 + k % 2), 900)
        acc = 1.5 if k % 4 == 0 else 0.0
        music.add(peak_to(pz, lvl + acc + RNG.uniform(-0.8, 0.8)), tb + RNG.uniform(-0.006, 0.006), send={"hall": -10})

    # 10: the printing press, a cycle every 2 beats at 60 bpm
    ld = [E.sample(f"Percussion/LogDrumLo_MedM_v{v}_rr{r}_Sum.wav") for v in (2, 3) for r in (1, 2)]
    for k, tt in enumerate(np.arange(136.0, 149.0, 2.0)):
        fx.add(peak_to(keep("press_creak", S.wood_creak(0.85, seed=k)), -27), tt - 1.05, p=-0.25, send={"studio": -6})
        fx.add(peak_to(keep("press_thump", S.press_thump(ld[k % 4], seed=k)), -17), tt, p=-0.15, send={"studio": -8})
        fx.add(peak_to(keep("paper_slap", S.paper_slap(seed=k)), -25 + k * 0.4), tt + 0.72, p=0.2, send={"studio": -10})
    amb.add(rms_to(E.fade(S.room_tone(15.5, seed=10), 1.5, 1.5), -50), 135.0, send={"studio": -6})

    # 11: books across the world
    amb.add(peak_to(S.whoosh(2.6, seed=11, f0=250, f1=4000), -33), 150.0, send={"hall": -6})
    for k in range(9):
        tf = 150.3 + k * 0.8 + RNG.uniform(-0.2, 0.2)
        fl = keep("page_flutter", S.paper_flutter(1.4, seed=k))
        fx.add(peak_to(E.lp(fl, 6000 - k * 450), -30 - k * 0.8), tf, p=RNG.uniform(-0.8, 0.8), send={"hall": -8})
    high = E.sweep_lp(loop_to(T["high"], 16.0), 500, 7000)
    high = E.fade(high, 4.0, 2.5) * env_curve(16.0, [(0, -10), (13, 0), (16, -3)])
    music.add(rms_to(high, -36), 150.0, send={"hall": -4})

    # 12: telegraph wires
    fx.add(peak_to(keep("telegraph", S.telegraph_run(6.0, seed=12)), -23), 165.5, p=-0.2, send={"room": -8})
    amb.add(rms_to(E.fade(S.wire_hum(8.5, seed=12), 1.5, 2.0), -43), 165.0, p=0.1)
    for tw in (166.6, 168.9):
        fx.add(peak_to(pan_sweep(S.whoosh(0.7, seed=int(tw), f0=900, f1=5000), -0.7, 0.7), -34), tw)
    amb.add(rms_to(E.fade(S.cable_drone(8.5, seed=12), 1.5, 2.0), -36), 171.5)
    fx.add(peak_to(pan_sweep(E.lp(S.whoosh(3.0, seed=13, f0=60, f1=500), 600), -0.6, 0.6), -32), 172.5)
    fx.add(peak_to(S.glass_chime(seed=12, f=1800), -36), 179.0, p=0.5, send={"hall": -2})

    # 13: radio and television
    fx.add(peak_to(E.fade(keep("radio_tuning", S.radio_sweep(6.5, seed=13)), 0.3, 1.2), -26), 180.0, p=0.0, send={"valley": -10})
    room_tv = S.room_tone(10.5, seed=13) + E.stereo(S.mains_hum(10.5, 50, 13, (2, 4, 6))) * 0.25
    room_tv = room_tv + E.stereo(E.bp(S.white(sec(10.5), 31), 2000, 8000)) * 0.004
    amb.add(rms_to(E.fade(room_tv, 1.5, 1.5), -46), 185.0, send={"room": -6})
    place_texture(music, T["thin"], 180.0, 199.5, -41, fin=4, fout=4, send={"hall": -3})

    # 14: the first computer message
    amb.add(rms_to(E.fade(S.machine_room(15.5, seed=14), 1.5, 1.5), -41), 195.0, send={"hall": -12})
    for k, tr in enumerate([196.4, 197.1, 199.8, 200.3, 203.7, 207.9]):
        fx.add(peak_to(keep("relay_click", S.relay_click(seed=k)), -26), tr, p=RNG.uniform(-0.6, 0.6), send={"hall": -10})
    fx.add(peak_to(keep("blip_1", S.blip(700, 880)), -27), 200.5, p=-0.3, send={"hall": -8})
    fx.add(peak_to(keep("blip_2", S.blip(880, 1170)), -27), 201.9, p=0.3, send={"hall": -8})
    fx.add(peak_to(keep("thread_snap", S.glass_snap(seed=14)), -27), 205.0, p=0.0, send={"hall": -4})

    # 15: the web around Earth, accelerating to the swell at 3:44
    tt = 210.0
    while tt < 224.6:
        rate = 2 + 58 * ((tt - 210) / 14.6) ** 2
        tick = S.digital_tick(seed=int(tt * 1000))
        fx.add(peak_to(tick, -36 + 5 * (tt - 210) / 14.6 + RNG.uniform(-3, 1)), tt, p=RNG.uniform(-0.9, 0.9), send={"hall": -6})
        tt += RNG.exponential(1 / rate)
    swell = [(0, -14), (12, -1), (14, 0), (15.2, -14), (16, -30)]
    for key, lvl in [("drone", -33), ("fifth", -36), ("high", -33)]:
        y = loop_to(T[key], 16.0) * env_curve(16.0, swell)
        music.add(y * db(lvl) / _tex_rms(T[key]), 209.5, send={"hall": -4})

    # 16: a crowd lit by screens
    amb.add(rms_to(E.fade(keep("crowd_murmur", S.crowd(16.0, voices=40, seed=16)), 1.5, 2.0), -39), 224.5, send={"hall": -8})
    tt = 225.5
    while tt < 239.0:
        fx.add(peak_to(S.soft_tap(seed=int(tt * 100)), -37 + RNG.uniform(-3, 2)), tt, p=RNG.uniform(-0.9, 0.9), send={"hall": -10})
        tt += RNG.exponential(1 / 3.0)

    # 17: the student asks (everything falls away)
    amb.add(rms_to(E.fade(S.room_tone(16.0, seed=17), 1.0, 1.5), -51), 239.8, send={"room": -8})
    amb.add(rms_to(E.fade(S.laptop_fan(15.0, seed=17), 2.0, 1.5), -52), 240.0)
    fx.add(peak_to(keep("key_tap", S.key_tap(seed=17)), -28), 245.3, p=-0.1, send={"room": -6})
    place_texture(music, T["glass"], 240.3, 256.0, -38, fin=4, fout=2.5, send={"hall": -4})

    # 18: the thread crosses the sky
    tone = pan_sweep(E.fade(S.rising_tone(14.5, seed=18), 2.5, 2.0), -0.55, 0.55)
    music.add(rms_to(tone, -43), 255.0, send={"hall": -2})
    amb.add(rms_to(E.fade(S.wind(16.0, seed=18, low=200, high=700, gust_rate=0.08), 2, 3), -47), 255.0, send={"valley": -8})
    place_texture(music, T["uneasy"], 255.0, 276.0, -38, fin=3, fout=5, send={"hall": -4})
    tw, k = 264.4, 0
    while tw < 269.7:
        fx.add(peak_to(keep("window_tick", S.soft_tap(seed=900 + k)), -33), tw, p=0.35 + RNG.uniform(-0.25, 0.25), send={"valley": -4}, dry=-3)
        tw += 0.62 - k * 0.025
        k += 1

    # 19: one lit window; ticks thin out, the motif returns slowed
    for k, tw in enumerate([270.6, 271.5, 272.7, 274.2, 275.9, 277.8]):
        fx.add(peak_to(S.soft_tap(seed=950 + k), -34 - k * 2.2), tw, p=0.3 + RNG.uniform(-0.2, 0.2), send={"valley": -4}, dry=-3)
    for note, tn in [("E4", 272.0), ("B4", 275.0), ("A4", 279.0)]:
        music.add(peak_to(E.piano(note, 1), -21), tn, send={"hall": -1}, dry=-1)

    # 20: silence, two bells, the warm pad
    amb.add(rms_to(S.room_tone(16.5, seed=20), -62), 283.5)
    bells.add(peak_to(E.lp(keep("bell_E5", E.tubular("E5")), 7000), -11), 287.0, p=-0.12, send={"hall": -6})
    bells.add(peak_to(E.lp(keep("bell_B5", E.tubular("B5")), 7500), -12.5), 288.5, p=0.12, send={"hall": -6})
    place_texture(music, T["warm"], 290.5, 300.0, -35, fin=3.0, fout=2.0, send={"hall": -4})
    return music, amb, fx, bells, oneshots


# ------------------------------------------------------------------ mix and master

def master(stems):
    from scipy import signal as sg
    # gentle air shelf (-1.5 dB above ~10 kHz) instead of a hard 14 kHz cut, so nothing sounds dulled
    b, a = sg.iirfilter(1, 10000, btype="low", fs=SR)
    shelf = db(-1.5)
    def shelve(x):
        lo = sg.lfilter(b, a, x, axis=0)
        return (lo + (x - lo) * shelf).astype(np.float32)
    stems = {k: shelve(v) for k, v in stems.items()}
    mix = sum(stems.values())
    return stems, mix


def silence_tail(stems):
    """Everything except the room tone fades out before the narration's last word and stays out until the first bell."""
    g = E.automation([(0, 0), (280.0, 0), (283.5, -120), (286.9, -120), (286.95, 0), (300, 0)])[:, None]
    for k in ("music", "effects"):
        stems[k] = stems[k] * g
    return stems


def duck_under_vo(mix, windows, depth=-8.0, attack=0.2, release=0.8):
    g = np.zeros(N, np.float32)
    for s, e, _ in windows:
        g[sec(s):sec(e)] = 1.0
    # smooth: separate attack and release ramps
    out = np.zeros(N, np.float32)
    a_c = 1 - np.exp(-1 / (attack * SR))
    r_c = 1 - np.exp(-1 / (release * SR))
    from scipy.signal import lfilter
    rise = lfilter([a_c], [1, a_c - 1], g)
    fall = lfilter([r_c], [1, r_c - 1], g)
    out = np.where(g > 0, rise, np.maximum(fall, 0))
    out = np.maximum(out, 0)
    return mix * db(depth * out)[:, None].astype(np.float32)


def main():
    music, amb, fx, bells, oneshots = build()
    stems = {"music": music.render(), "ambience": amb.render(), "effects": fx.render(), "bells": bells.render()}
    stems = silence_tail(stems)
    # the end room tone stays, everything else in ambience obeys the silence too
    tail = E.automation([(0, 0), (281.5, 0), (283.4, -120), (300, -120)])[:, None]
    end_tone = np.zeros_like(stems["ambience"])
    end_tone[sec(283.5):] = stems["ambience"][sec(283.5):]
    stems["ambience"] = stems["ambience"] * tail + end_tone
    stems, mix = master(stems)

    # loudness: the music-and-effects bed sits at -25 LUFS so the narration (about -16) carries the film
    cur = E.lufs(mix)
    gain = db(-25.0 - cur)
    stems = {k: v * gain for k, v in stems.items()}
    mix = mix * gain
    peak = np.abs(mix).max()
    if peak > db(-1.5):
        lim = db(-1.5) / peak
        stems = {k: v * lim for k, v in stems.items()}
        mix = mix * lim

    # the 4:44-4:47 hush is room tone at -60 dBFS RMS, set after the final gain so it stays there
    a, b = sec(283.8), sec(286.9)
    hush = np.sqrt(np.mean(stems["ambience"][a:b] ** 2)) + 1e-12
    trim_db = -60.0 - 20 * np.log10(hush)
    if trim_db < 0:
        g = np.ones((N, 1), np.float32)
        g[sec(283.5):] = db(trim_db)
        mix = mix - stems["ambience"]
        stems["ambience"] = stems["ambience"] * g
        mix = mix + stems["ambience"]

    os.makedirs(OUT, exist_ok=True)
    for k, v in stems.items():
        E.write(f"{OUT}/stems/project_p_{k}.wav", v)
    E.write(f"{OUT}/project_p_music_and_effects.wav", mix)
    win = line_windows()
    E.write(f"{OUT}/project_p_music_and_effects_ducked_for_vo.wav", duck_under_vo(mix, win))
    for name, x in oneshots.items():
        E.write(f"{OUT}/oneshots/{name}.wav", peak_to(x, -3))
    print("M&E integrated", round(E.lufs(mix), 1), "LUFS, peak", round(20 * np.log10(np.abs(mix).max()), 1), "dBFS")
    for s, e, text in win:
        print(f"{s:7.1f} -> {e:7.1f}  {text[:50]}")


if __name__ == "__main__":
    main()
