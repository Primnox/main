"""Physically-motivated sound models. Each returns float32 audio at SR,
mono (1-D) or stereo (N x 2), peaking roughly between 0.2 and 0.8."""
import numpy as np
from scipy import signal

from engine import (SR, bp, brown, db, hp, lp, pink, resonator, sec, slow_lfo, stereo, white)


def _norm(x, peak=0.5):
    return (x / (np.abs(x).max() + 1e-9) * peak).astype(np.float32)


def _decay(n, tau):
    return np.exp(-np.arange(n) / (tau * SR)).astype(np.float32)


def _modal(freqs, decays, amps, length, seed=0, strike=0.0008):
    """Struck object: sum of exponentially decaying partials with a short noise strike."""
    n = sec(length)
    t = np.arange(n) / SR
    r = np.random.default_rng(seed)
    y = np.zeros(n, np.float32)
    for f, d, a in zip(freqs, decays, amps):
        y += a * np.sin(2 * np.pi * f * t + r.uniform(0, 6.28)) * np.exp(-t / d)
    k = max(8, sec(strike))
    y[:k] += white(k, seed) * np.linspace(1, 0, k) * 0.3
    return y


# ------------------------------------------------------------------ air & water

def wind(length, seed=1, low=180, high=900, gust_rate=0.12, bright=0.0):
    n = sec(length)
    out = np.zeros((n, 2), np.float32)
    gust = 0.55 + 0.45 * slow_lfo(n, gust_rate, seed=seed)
    for c in range(2):
        src = pink(n, seed + 10 * c)
        centre = np.exp(np.interp(slow_lfo(n, gust_rate * 1.7, seed=seed + 3 + c), [-1, 1], [np.log(low), np.log(high)]))
        # time-varying bandpass in blocks, as wind moving around obstacles
        y = np.zeros(n, np.float32)
        blk = 2048
        zi = None
        for i in range(0, n, blk):
            fc = centre[i]
            sos = signal.butter(1, [fc * 0.55, fc * 1.8], "band", fs=SR, output="sos")
            if zi is None:
                zi = np.zeros((sos.shape[0], 2))
            y[i:i + blk], zi = signal.sosfilt(sos, src[i:i + blk], zi=zi)
        y += lp(src, 120) * 0.6  # the low push of air
        if bright:
            y += hp(src, 3000) * bright * 0.08
        out[:, c] = y * gust
    return _norm(out, 0.5)


def drip(seed=0, f0=None):
    """Drop into still water: tiny impact click, then the bubble's rising resonance."""
    r = np.random.default_rng(seed)
    f0 = f0 or r.uniform(700, 1300)
    n = sec(0.12)
    t = np.arange(n) / SR
    f = f0 * (1 + 1.6 * (1 - np.exp(-t / 0.012)))
    ph = 2 * np.pi * np.cumsum(f) / SR
    y = np.sin(ph) * np.exp(-t / 0.028) * np.clip(t / 0.0015, 0, 1)
    y[:sec(0.002)] += white(sec(0.002), seed) * 0.25
    return _norm(y.astype(np.float32), 0.6)


def bubble(seed=0, size=1.0):
    r = np.random.default_rng(seed)
    f0 = r.uniform(300, 900) / size
    n = sec(0.08 * size + 0.04)
    t = np.arange(n) / SR
    f = f0 * (1 + 0.6 * t / t[-1])
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (0.02 * size)) * np.clip(t / 0.002, 0, 1)
    return y.astype(np.float32)


def underwater_bed(length, seed=5):
    n = sec(length)
    b = brown(n, seed)
    surge = 0.6 + 0.4 * slow_lfo(n, 0.15, seed=seed)
    y = lp(b, 380, 2) * surge
    y2 = lp(brown(n, seed + 1), 380, 2) * (0.6 + 0.4 * slow_lfo(n, 0.13, seed=seed + 2))
    return _norm(np.stack([y, y2], 1), 0.5)


def cell_pulse(seed=0):
    n = sec(0.35)
    t = np.arange(n) / SR
    f = 150 * np.exp(-t / 0.2) + 90
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * (1 - np.exp(-t / 0.02)) * np.exp(-t / 0.09)
    return lp(y.astype(np.float32), 900)


def airy_swell(length, seed=9):
    n = sec(length)
    out = np.stack([bp(pink(n, seed), 900, 7000), bp(pink(n, seed + 1), 900, 7000)], 1)
    env = np.sin(np.linspace(0, np.pi, n)) ** 1.5
    return _norm(out * env[:, None], 0.4)


# ------------------------------------------------------------------ fire

def fire(length, seed=21, crackle_rate=7.0, intensity=1.0):
    """Campfire after Farnell: roar (brown noise), hiss (modulated highs),
    crackles (Poisson micro-bursts) and the occasional pop of sap."""
    r = np.random.default_rng(seed)
    n = sec(length)
    out = np.zeros((n, 2), np.float32)
    flick = np.clip(0.6 + 0.4 * slow_lfo(n, 2.5, seed=seed) + 0.2 * slow_lfo(n, 7, seed=seed + 1), 0.1, 1.4)
    roar = bp(brown(n, seed), 35, 260) * flick * 0.9
    hiss = hp(white(n, seed + 2), 1800) * (lp(np.abs(white(n, seed + 3)), 8) * 3) ** 2 * 0.05
    for c in range(2):
        out[:, c] += roar + hiss
    t = 0.0
    while t < length:
        t += r.exponential(1 / crackle_rate)
        cluster = r.integers(1, 5) if r.random() < 0.3 else 1
        for k in range(cluster):
            tt = t + k * r.uniform(0.004, 0.03)
            i = sec(tt)
            ln = sec(r.uniform(0.0008, 0.006))
            if i + ln >= n:
                continue
            burst = white(ln, int(r.integers(1e9))) * _decay(ln, ln / SR / 3)
            fc = r.uniform(1500, 6500)
            burst = bp(burst, fc * 0.6, min(fc * 1.6, 20000))
            amp = min(r.lognormal(-1.2, 0.7), 0.7) * intensity  # real crackles saturate; no runaway spikes
            p = r.uniform(-0.5, 0.5)
            out[i:i + ln, 0] += burst * amp * (1 - p)
            out[i:i + ln, 1] += burst * amp * (1 + p)
        if r.random() < 0.06:  # sap pop
            i = sec(t)
            ln = sec(0.03)
            if i + ln < n:
                pop = bp(white(ln, int(r.integers(1e9))), 500, 1600) * _decay(ln, 0.006) * r.uniform(0.6, 1.1) * intensity
                out[i:i + ln] += pop[:, None]
    out = np.tanh(out / (4 * np.sqrt(np.mean(out ** 2)) + 1e-9)) * 4 * np.sqrt(np.mean(out ** 2))
    return _norm(out, 0.55)


def torch_roar(length, seed=33):
    n = sec(length)
    flick = np.clip(0.7 + 0.3 * slow_lfo(n, 4, seed=seed), 0.2, 1.2)
    y = bp(brown(n, seed), 60, 700) * flick + hp(white(n, seed + 1), 2500) * 0.004 * flick
    return _norm(np.stack([y, np.roll(y, 37)], 1), 0.5)


def candle(length, seed=44):
    r = np.random.default_rng(seed)
    n = sec(length)
    y = lp(brown(n, seed), 160) * 0.3
    t = 0.5
    while t < length - 1:
        t += r.uniform(1.2, 3.5)
        i, ln = sec(t), sec(r.uniform(0.2, 0.5))
        if i + ln < n:
            y[i:i + ln] += lp(brown(ln, int(r.integers(1e9))), 220) * np.hanning(ln) * 1.2
    return _norm(y, 0.4)


# ------------------------------------------------------------------ material contact

def clay_press(seed=0):
    r = np.random.default_rng(seed)
    n = sec(0.09)
    y = np.zeros(n, np.float32)
    k = sec(0.002)
    y[:k] += bp(white(k, seed), 900, 3000) * 0.5
    t = np.arange(n) / SR
    f = r.uniform(150, 230)
    y += np.sin(2 * np.pi * f * t) * np.exp(-t / 0.018) * 0.6
    squelch = lp(white(n, seed + 1), 1400) * np.exp(-t / 0.012) * 0.5
    return _norm(lp(y + squelch, 4500), 0.5)


def paper_rustle(length, seed=0, density=180.0, motion=None):
    """Sheet handling: a broadband swish plus dense crisp micro-crackles."""
    r = np.random.default_rng(seed)
    n = sec(length)
    env = motion if motion is not None else np.clip(slow_lfo(n, 3, seed=seed) * 1.2 + 0.3, 0, 1)
    swish = bp(white(n, seed), 1200, 7000) * env * 0.08
    y = swish.copy()
    expected = int(density * length * 1.5)
    times = np.sort(r.uniform(0, length, expected))
    for t in times:
        i = sec(t)
        if i >= n - 200 or r.random() > env[i]:
            continue
        ln = int(r.integers(30, 180))
        g = white(ln, int(r.integers(1e9))) * _decay(ln, ln / SR / 4) * r.lognormal(-1.8, 0.6)
        y[i:i + ln] += hp(g, 2000)
    return _norm(y, 0.45)


def quill(length, seed=0):
    """Stick-slip of a nib on paper: bursts of irregular micro-impulses in strokes."""
    r = np.random.default_rng(seed)
    n = sec(length)
    y = np.zeros(n, np.float32)
    t = 0.1
    while t < length - 0.2:
        stroke = r.uniform(0.12, 0.45)
        i0 = sec(t)
        rate = r.uniform(70, 160)
        tt = 0.0
        while tt < stroke:
            tt += r.exponential(1 / rate)
            i = i0 + sec(tt)
            if i + 64 >= n:
                break
            y[i:i + 64] += white(64, int(r.integers(1e9))) * _decay(64, 0.0004) * r.uniform(0.3, 1.0)
        t += stroke + r.uniform(0.05, 0.4)
    y = bp(y, 1800, 8000) + lp(y, 300) * 0.2
    return _norm(y, 0.4)


def wood_creak(length=0.8, seed=0, f_rate=(18, 55)):
    """Friction stick-slip exciting the resonant modes of a wooden beam."""
    r = np.random.default_rng(seed)
    n = sec(length)
    rate = np.interp(np.arange(n), [0, n * 0.4, n], [f_rate[0], f_rate[1], f_rate[0] * 1.3])
    rate *= 1 + 0.15 * slow_lfo(n, 9, seed=seed)
    phase = np.cumsum(rate / SR)
    ticks = np.diff(np.floor(phase), prepend=0) > 0
    exc = ticks.astype(np.float32) * r.uniform(0.6, 1.0, n).astype(np.float32)
    env = np.sin(np.linspace(0, np.pi, n)) ** 0.7
    exc *= env
    modes = [(r.uniform(160, 200), 18), (r.uniform(380, 440), 22), (r.uniform(690, 780), 26), (r.uniform(1100, 1250), 30), (r.uniform(1800, 2100), 25)]
    y = sum(resonator(exc, f, q) * (1.0 / (k + 1) ** 0.4) for k, (f, q) in enumerate(modes))
    return _norm(lp(y, 5000), 0.5)


def press_thump(log_drum, seed=0):
    """Heavy platen landing: a sub thud plus a real (lowpassed) log-drum body."""
    n = sec(0.6)
    t = np.arange(n) / SR
    f = 52 + 60 * np.exp(-t / 0.03)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12)
    body = lp(white(n, seed), 400) * np.exp(-t / 0.03) * 0.4
    y = stereo((sub + body).astype(np.float32) * 0.7)
    ld = lp(log_drum[: n], 1100)
    y[: len(ld)] += ld * 1.4
    return y


def paper_slap(seed=0):
    n = sec(0.25)
    t = np.arange(n) / SR
    air = bp(white(n, seed), 300, 2500) * np.clip(t / 0.09, 0, 1) * (t < 0.1) * 0.15
    i = sec(0.1)
    hit = np.zeros(n, np.float32)
    hit[i:] = bp(white(n - i, seed + 1), 500, 5000) * np.exp(-(t[i:] - t[i]) / 0.018)
    return _norm(air + hit, 0.5)


def paper_flutter(length=1.4, seed=0):
    r = np.random.default_rng(seed)
    n = sec(length)
    rate = r.uniform(7, 11)
    t = np.arange(n) / SR
    flap = (0.5 + 0.5 * np.sin(2 * np.pi * rate * t + r.uniform(0, 6))) ** 4
    y = bp(white(n, seed), 500, 4500) * flap * np.hanning(n)
    return _norm(y, 0.4)


# ------------------------------------------------------------------ electro-mechanical

def telegraph_click(down=True, seed=0):
    r = np.random.default_rng(seed)
    if down:
        f = [r.uniform(1150, 1300), r.uniform(2500, 2800), 4100, 320]
        d = [0.012, 0.008, 0.005, 0.03]
        a = [0.6, 0.4, 0.25, 0.6]
    else:
        f = [r.uniform(1500, 1700), 3300, 5200, 410]
        d = [0.008, 0.006, 0.004, 0.02]
        a = [0.4, 0.3, 0.2, 0.35]
    return _modal(f, d, a, 0.08, seed) * (1.0 if down else 0.55)


def telegraph_run(length, seed=0, unit=0.055):
    """A sounder keying fast code-like patterns (random, spells nothing)."""
    r = np.random.default_rng(seed)
    n = sec(length)
    y = np.zeros(n, np.float32)
    t = 0.05
    while t < length - 0.3:
        on = unit * (3 if r.random() < 0.4 else 1)
        for down, tt in ((True, t), (False, t + on)):
            c = telegraph_click(down, int(r.integers(1e9)))
            i = sec(tt)
            if i + len(c) < n:
                y[i:i + len(c)] += c
        gap = unit * (3 if r.random() < 0.25 else 1) * r.uniform(0.9, 1.1)
        t += on + gap
    return _norm(y, 0.5)


def wire_hum(length, seed=0, f=430):
    """Aeolian singing of a long wire: narrowband noise at a few partials."""
    n = sec(length)
    src = white(n, seed)
    y = sum(resonator(src, f * k * (1 + 0.004 * k), 160) / k for k in (1, 2, 3))
    y = y * (0.6 + 0.4 * slow_lfo(n, 0.5, seed=seed))
    return _norm(y, 0.4)


def cable_drone(length, seed=0):
    n = sec(length)
    y = lp(brown(n, seed), 120, 2) * (0.7 + 0.3 * slow_lfo(n, 0.3, seed=seed))
    t = np.arange(n) / SR
    y += np.sin(2 * np.pi * 41 * t) * 0.15 * (0.6 + 0.4 * slow_lfo(n, 0.2, seed=seed + 1))
    return _norm(y, 0.5)


def radio_sweep(length, seed=0):
    """Tuning across the AM band: static, crackle, and heterodyne whistles
    that fall to zero beat and rise again as each carrier is passed."""
    r = np.random.default_rng(seed)
    n = sec(length)
    t = np.arange(n) / SR
    y = bp(white(n, seed), 250, 3500) * 0.25 * (0.7 + 0.3 * slow_lfo(n, 6, seed=seed))
    for _ in range(int(length * 25)):
        i = int(r.integers(0, n - 100))
        y[i:i + 60] += white(60, int(r.integers(1e9))) * r.lognormal(-1.5, 0.8)
    for c in r.uniform(0.15, 0.9, 4) * length:
        beat = np.abs((t - c) * r.uniform(1400, 2600))
        win = np.exp(-((t - c) / 0.35) ** 2)
        y += np.sin(2 * np.pi * np.cumsum(beat) / SR) * win * 0.35
    y = bp(y, 300, 3400)  # small speaker
    return _norm(y, 0.45)


def mains_hum(length, f=50.0, seed=0, harmonics=(1, 2, 3, 4)):
    n = sec(length)
    t = np.arange(n) / SR
    y = sum(np.sin(2 * np.pi * f * k * t + k) / k ** 1.3 for k in harmonics)
    y *= 1 + 0.03 * slow_lfo(n, 0.4, seed=seed)
    return _norm(y.astype(np.float32), 0.4)


def machine_room(length, seed=0):
    n = sec(length)
    fans = bp(pink(n, seed), 150, 1800) * 0.8
    fans2 = bp(pink(n, seed + 1), 150, 1800) * 0.8
    hum = mains_hum(length, 50, seed, (1, 2, 3, 6)) * 0.5
    blade = resonator(white(n, seed + 2), 240, 40) * 0.6
    y = np.stack([fans + hum + blade, fans2 + hum + blade], 1)
    return _norm(y, 0.45)


def relay_click(seed=0):
    r = np.random.default_rng(seed)
    a = _modal([r.uniform(2800, 3300), 5400, 8100, 1200], [0.004, 0.003, 0.002, 0.01], [0.5, 0.35, 0.2, 0.3], 0.05, seed)
    b = _modal([r.uniform(2800, 3300) * 1.1, 6000], [0.003, 0.002], [0.25, 0.15], 0.03, seed + 1)
    y = np.zeros(sec(0.07), np.float32)
    y[: len(a)] += a
    i = sec(r.uniform(0.006, 0.012))  # contact bounce
    y[i:i + len(b)] += b[: len(y) - i]
    return y


def blip(f0, f1, length=0.11):
    n = sec(length)
    t = np.arange(n) / SR
    f = np.geomspace(f0, f1, n)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / length) ** 2
    y += 0.12 * np.sin(2 * 2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / length) ** 2
    return lp(y.astype(np.float32), 5000) * 0.5


def glass_snap(seed=0):
    tink = _modal([2350, 5450, 8900, 12100], [0.25, 0.12, 0.06, 0.03], [0.4, 0.3, 0.2, 0.1], 0.6, seed, strike=0.0003)
    crack = hp(white(sec(0.012), seed), 3000) * _decay(sec(0.012), 0.002)
    tink[: len(crack)] += crack * 0.6
    return tink * 0.6


def digital_tick(seed=0):
    r = np.random.default_rng(seed)
    f = r.uniform(2500, 7000)
    return _modal([f, f * 1.9], [0.0025, 0.0015], [0.5, 0.2], 0.015, seed, strike=0.0002)


def soft_tap(seed=0):
    """Fingertip on glass: muted, mostly low-mid."""
    r = np.random.default_rng(seed)
    y = _modal([r.uniform(900, 1400), r.uniform(2200, 2600), 300], [0.004, 0.002, 0.012], [0.35, 0.15, 0.4], 0.04, seed)
    return lp(y, 4000)


def key_tap(seed=0):
    r = np.random.default_rng(seed)
    down = _modal([r.uniform(2000, 2400), 3600, 620], [0.006, 0.003, 0.015], [0.4, 0.2, 0.5], 0.06, seed)
    up = _modal([2600, 900], [0.004, 0.01], [0.2, 0.2], 0.04, seed + 1)
    y = np.zeros(sec(0.2), np.float32)
    y[: len(down)] += down
    i = sec(0.09)
    y[i:i + len(up)] += up * 0.5
    return lp(y, 6000)


def laptop_fan(length, seed=0):
    n = sec(length)
    y = bp(pink(n, seed), 250, 2500) * 0.6 + resonator(white(n, seed + 1), 185, 60) * 0.3
    return _norm(y, 0.35)


def room_tone(length, seed=0):
    n = sec(length)
    y = np.stack([lp(pink(n, seed), 2500), lp(pink(n, seed + 1), 2500)], 1) + lp(brown(n, seed + 2), 90)[:, None] * 0.6
    return _norm(y, 0.3)


def crowd(length, voices=36, seed=0):
    """Distant murmur: many voices, each a jittered glottal pulse train through
    moving vowel formants with syllable rhythm and pauses, summed and distanced."""
    r = np.random.default_rng(seed)
    n = sec(length)
    out = np.zeros((n, 2), np.float32)
    vowels = [(700, 1220), (530, 1840), (300, 2300), (570, 840), (440, 1020), (660, 1700), (390, 1990)]
    t = np.arange(n) / SR
    for v in range(voices):
        f0 = r.uniform(95, 140) if r.random() < 0.5 else r.uniform(170, 240)
        f0_curve = f0 * (1 + 0.08 * slow_lfo(n, 2.5, seed=int(r.integers(1e6))))
        ph = np.cumsum(f0_curve / SR)
        src = (np.diff(np.floor(ph), prepend=0) > 0).astype(np.float32)
        src = lp(src, 1500, 1) + white(n, int(r.integers(1e9))) * 0.02
        env = np.zeros(n, np.float32)
        y = np.zeros(n, np.float32)
        tt = r.uniform(0, 1.5)
        while tt < length:
            phrase = r.uniform(0.8, 3.0)
            end = min(length, tt + phrase)
            while tt < end:
                syl = r.uniform(0.11, 0.26)
                i, j = sec(tt), min(n, sec(tt + syl))
                if j > i:
                    env[i:j] = np.hanning(j - i) * r.uniform(0.5, 1.0)
                    f1, f2 = vowels[int(r.integers(len(vowels)))]
                    seg = src[i:j]
                    y[i:j] = resonator(seg, f1 * (f0 / 120) ** 0.15, 6) + 0.6 * resonator(seg, f2, 9)
                tt += syl
            tt += r.uniform(0.4, 2.5)
        voice = y * env
        p = r.uniform(-0.8, 0.8)
        g = r.uniform(0.3, 1.0)
        out[:, 0] += voice * g * (1 - p) / 2
        out[:, 1] += voice * g * (1 + p) / 2
    out = lp(out, 1600, 2)
    bed = np.stack([lp(pink(n, seed + 1), 700), lp(pink(n, seed + 2), 700)], 1) * 0.02
    return _norm(out + bed, 0.5)


def crickets(length, count=5, seed=0):
    r = np.random.default_rng(seed)
    n = sec(length)
    out = np.zeros((n, 2), np.float32)
    t = np.arange(n) / SR
    for k in range(count):
        fc = r.uniform(3900, 5200)
        carrier = np.sin(2 * np.pi * fc * t)
        gate = np.zeros(n, np.float32)
        tt = r.uniform(0, 1)
        period = r.uniform(0.45, 0.8)
        while tt < length:
            for s in range(int(r.integers(3, 5))):
                i = sec(tt + s * 0.034)
                ln = sec(0.018)
                if i + ln < n:
                    gate[i:i + ln] = np.hanning(ln)
            tt += period * r.uniform(0.95, 1.05)
        g = r.uniform(0.15, 0.6)
        p = r.uniform(-0.9, 0.9)
        y = carrier * gate * g
        out[:, 0] += y * (1 - p) / 2
        out[:, 1] += y * (1 + p) / 2
    return _norm(lp(out, 7000), 0.3)


def bird_call(seed=0):
    """A distant dove-like three-part coo, soft and breathy."""
    r = np.random.default_rng(seed)
    parts = [(0.22, 520, 480), (0.42, 560, 470), (0.26, 500, 460)]
    gaps = [0.12, 0.16, 0.0]
    ys = []
    for (d, fa, fb), g in zip(parts, gaps):
        n = sec(d)
        tt = np.arange(n) / SR
        f = np.linspace(fa, fb, n) * (1 + 0.01 * np.sin(2 * np.pi * 18 * tt))
        ph = 2 * np.pi * np.cumsum(f) / SR
        env = np.sin(np.pi * tt / d) ** 1.5
        y = (np.sin(ph) + 0.25 * np.sin(2 * ph) + 0.08 * np.sin(3 * ph)) * env
        y += bp(white(n, int(r.integers(1e9))), 400, 1500) * env * 0.08
        ys.append(y.astype(np.float32))
        ys.append(np.zeros(sec(g), np.float32))
    return lp(np.concatenate(ys), 2500)


def glass_chime(seed=0, f=None):
    r = np.random.default_rng(seed)
    f = f or r.uniform(2200, 4200)
    ratios = [1, 2.32, 4.25, 6.63]
    return _modal([f * k for k in ratios], [1.6, 0.8, 0.4, 0.2], [0.5, 0.25, 0.12, 0.05], 2.5, seed, strike=0.0002) * 0.5


def rising_tone(length, f0=620, f1=930, seed=0):
    n = sec(length)
    t = np.arange(n) / SR
    f = np.geomspace(f0, f1, n) * (1 + 0.0025 * np.sin(2 * np.pi * 4.8 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    amp = (0.75 + 0.25 * slow_lfo(n, 1.2, seed=seed))
    y = (np.sin(ph) + 0.12 * np.sin(2 * ph) + 0.03 * np.sin(3 * ph)) * amp
    y += bp(white(n, seed), 500, 2000) * 0.01
    return _norm(y.astype(np.float32), 0.35)


def whoosh(length=1.2, seed=0, f0=300, f1=2500):
    n = sec(length)
    src = white(n, seed)
    fc = np.geomspace(f0, f1, n)
    y = np.zeros(n, np.float32)
    blk = 1024
    zi = None
    for i in range(0, n, blk):
        sos = signal.butter(1, [fc[i] * 0.7, min(fc[i] * 1.5, 20000)], "band", fs=SR, output="sos")
        if zi is None:
            zi = np.zeros((sos.shape[0], 2))
        y[i:i + blk], zi = signal.sosfilt(sos, src[i:i + blk], zi=zi)
    return _norm(y * np.hanning(n), 0.4)


# ------------------------------------------------------------------ textures from real recordings

def paulstretch(x, stretch=8.0, win=0.35, seed=0):
    """Extreme time-stretch with phase randomisation: turns a real recorded note
    into an organic, breathing pad (no oscillators involved)."""
    r = np.random.default_rng(seed)
    x = stereo(x).astype(np.float64)
    w = int(win * SR) // 2 * 2
    window = (1 - np.linspace(-1, 1, w) ** 2) ** 1.25
    hop_out = w // 4
    hop_in = hop_out / stretch
    n_frames = int((len(x) - w) / hop_in)
    out = np.zeros((n_frames * hop_out + w, 2))
    pos = 0.0
    for k in range(n_frames):
        i = int(pos)
        seg = x[i:i + w] * window[:, None]
        spec = np.fft.rfft(seg, axis=0)
        ph = np.exp(2j * np.pi * r.random(spec.shape))
        y = np.fft.irfft(np.abs(spec) * ph, w, axis=0) * window[:, None]
        out[k * hop_out:k * hop_out + w] += y
        pos += hop_in
    return _norm(out.astype(np.float32), 0.5)
