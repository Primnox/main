"""The launch film's music and effects, made from nothing: python3 score.py out.wav   (120 bpm, 53 s)

Warm and small to begin with (one held chord, the keys), a groove from the first tile, a breath under "What
leaves", and the whole band for the desk. Effect times are the film's own (launch.html); change both together."""
import sys, wave
import numpy as np
SR, LEN, B = 48000, 53.0, .5
N = int(SR * LEN); rng = np.random.default_rng(4)
music, fx, pump = np.zeros((N, 2)), np.zeros((N, 2)), np.ones(N)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
T = lambda d: np.arange(int(SR * d)) / SR
def put(bus, at, x, g=1., pan=0.):
    i = int(at * SR)
    if i < 0 or i >= N: return
    x = x[:N - i]; a = (pan + 1) * np.pi / 4
    bus[i:i + len(x), 0] += x * g * np.cos(a) * 1.41; bus[i:i + len(x), 1] += x * g * np.sin(a) * 1.41
def band(x, lo, hi):
    f = np.fft.rfft(x); q = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(f / (1 + (lo / np.maximum(q, 1)) ** 4) ** .5 / (1 + (q / hi) ** 4) ** .5, len(x))
fade = lambda t, d, a=.005, r=.05: np.clip(t / a, 0, 1) * np.clip((d - t) / r, 0, 1)
def keys(m, d=1.4, v=1.):                       # a soft electric piano
    t = T(d); f = hz(m)
    return v * np.sin(2*np.pi*f*t + 1.3*v*np.exp(-t*5)*np.sin(2*np.pi*f*t) + .25*np.exp(-t*22)*np.sin(2*np.pi*14*f*t)) * np.exp(-t*2.6) * fade(t, d)
def wood(m, v=1.):                              # marimba
    t = T(.6); f = hz(m)
    return v * (np.sin(2*np.pi*f*t)*np.exp(-t*9) + .35*np.sin(2*np.pi*3.93*f*t)*np.exp(-t*28) + .1*np.sin(2*np.pi*9.5*f*t)*np.exp(-t*60)) * fade(t, .6, .001)
def pad(ms, d):
    t = T(d + .8); x = np.zeros((len(t), 2))
    for k, m in enumerate(ms):
        for c in (0, 1):
            for det in (-.09, .05, .11):
                f = hz(m + det * (1 if c else -1)); x[:, c] += sum(np.sin(2*np.pi*f*h*t + k + h) / h ** 1.7 for h in range(1, 7))
    return x * (np.clip(t / .35, 0, 1) * np.clip((d + .8 - t) / .8, 0, 1))[:, None]
def bass(m, d, v=1.):
    t = T(d); f = hz(m); x = np.sin(2*np.pi*f*t) + .35*np.sin(4*np.pi*f*t)*np.exp(-t*7) + .15*np.sin(6*np.pi*f*t)*np.exp(-t*14)
    return v * np.tanh(1.4 * x) * np.exp(-t * 1.6) * fade(t, d, .004, .04)
def kick():
    t = T(.36); return np.tanh(1.6*np.sin(2*np.pi*(46*t + 11*(1 - np.exp(-t*26))))) * np.exp(-t*9) * fade(t, .36, .001) + .15*band(rng.normal(size=len(t)), 2000, 9000)*np.exp(-t*220)
def clap():
    t = T(.28); e = sum(np.where(t >= o, np.exp(-(t - o)*(130 if o < .02 else 20)), 0) for o in (0, .011, .022)); return band(rng.normal(size=len(t)), 900, 5200) * e * .55
def hat(o=0):
    t = T(.22 if o else .06); return band(rng.normal(size=len(t)), 7500, 15000) * np.exp(-t*(16 if o else 70)) * fade(t, len(t)/SR, .001, .01)
def snap():
    t = T(.1); return band(rng.normal(size=len(t)), 1500, 3600) * np.exp(-t*55)
K, C, H, O = kick(), clap(), hat(), hat(1)
# F  G  Em  Am : it lifts, and never quite sits down until the end card's C.
PROG = [(41, [57, 60, 64, 67]), (43, [55, 59, 62, 69]), (40, [55, 59, 62, 66 + 1]), (45, [55, 60, 64, 67])]
def bar(at, n, lv):                             # lv 0 breath, 1 light, 2 groove, 3 all
    root, ch = PROG[n % 4]; p = pad([m for m in ch], 2.) ; i = int(at*SR); q = p[:N - i]; music[i:i + len(q)] += q * (.030 if lv else .042)
    for k, m in enumerate(ch): put(music, at + k*.012, keys(m, 1.9), .085, (k - 1.5)*.25)
    if lv == 0: return
    for s, v in ((3, .8), (6, .6)): [put(music, at + s*B/2, keys(m, .5, .7), .06, (k - 1.5)*.3) for k, m in enumerate(ch)]
    for s, m, d in ((0, 0, .6), (3, 0, .22), (4, 12, .22), (6, 7, .22), (7, 0, .25)): put(music, at + s*B/2, bass(root - 12 + m, d), .23)
    riff = [0, 2, 3, 1, 2, 3, 0, 2] if n % 2 == 0 else [3, 2, 1, 2, 3, 0, 2, 1]
    for s, k in enumerate(riff):
        if lv > 1 or s % 2 == 0: put(music, at + s*B/2 + (.018 if s % 2 else 0), wood(ch[k] + 12, .9 if s % 4 == 0 else .6), .13, -.45 if s % 2 else .45)
    for b in range(4):
        t = at + b*B
        if lv > 1 or b % 2 == 0:
            put(music, t, K, .50); j = int(t*SR); e = T(.3); pump[j:j + len(e)] = np.minimum(pump[j:j + len(e)], (.45 + .55*np.clip(e/.26, 0, 1))[:N - j])
        if b % 2: put(music, t, C if lv > 1 else snap(), .30)
        put(music, t + B/2 + .01, O if b == 3 else H, .10 if lv > 1 else .06, .3)
        if lv > 2: put(music, t + B/4, H, .05, -.3); put(music, t + 3*B/4 + .01, H, .05, -.3)
for m in (53, 60, 64): put(music, .0, keys(m - 0, 3.6), .10)
p = pad([53, 57, 60, 64], 3.2); music[:len(p)] += p * .026
LV = {4: 2, 6: 2, 8: 1, 10: 2, 12: 2, 14: 3, 16: 2, 18: 2, 20: 2, 22: 3, 24: 2, 26: 2, 28: 2, 30: 2, 32: 1, 34: 1, 36: 0, 38: 0, 40: 2, 42: 3, 44: 3, 46: 3}
for i, (at, lv) in enumerate(LV.items()): bar(float(at), i, lv)
for k, m in enumerate((36, 48, 55, 60, 64, 67, 72)): put(music, 48.2 + k*.03, keys(m, 4.6), .15, (k - 3)*.18)    # home: C
p = pad([48, 55, 60, 64, 71], 3.4); i = int(48.2*SR); q = p[:N - i]; music[i:i + len(q)] += q * .036
put(music, 48.2, K, .5)
for k, m in enumerate((72, 76, 79, 84, 88)): put(music, 49 + k*.125, wood(m, .8), .12, (-1)**k*.4)
# ── What you see, heard ──
def whoosh(at, d=.45, g=.1, up=1):
    t = T(d); n = rng.normal(size=len(t)); x = band(n, 300, 1500)*(1 - t/d) + band(n, 1500, 7000)*(t/d) if up else band(n, 300, 2500); put(fx, at, x*np.sin(np.pi*t/d)**2, g)
def pop(at, m=76, g=.12):
    t = T(.16); f = hz(m); put(fx, at, np.sin(2*np.pi*(f*t - f*.012*np.exp(-t*50)))*np.exp(-t*30)*fade(t, .16, .001), g)
def click(at, g=.35): put(fx, at, band(rng.normal(size=1200), 1200, 6000)*np.exp(-np.arange(1200)/130), g); pop(at, 57, .1)
def chime(at, ms=(79, 84), g=.12): [put(fx, at + k*.07, wood(m, 1.) + .4*keys(m + 12, .6), g) for k, m in enumerate(ms)]
for k in range(33): put(fx, .7 + 1.45*k/33 + rng.uniform(0, .012), band(rng.normal(size=1500), 1500, 5500)*np.exp(-np.arange(1500)/rng.uniform(120, 220)), rng.uniform(.10, .17), rng.uniform(-.2, .2))
for k in range(6): put(fx, 2.75 + .05*k, band(rng.normal(size=1500), 1500, 5500)*np.exp(-np.arange(1500)/170), .15)
click(3.45); whoosh(3.42, .62, .22)
for k in range(5): pop(4 + k*B, (72, 74, 76, 79, 84)[k], .13); whoosh(3.9 + k*B, .3, .08)
whoosh(6.5, .7, .10); whoosh(7.15, .5, .13); chime(7.55, (72, 79, 84), .13)
for at in (10.5, 16.5, 21, 25.5, 31, 35, 40.5): whoosh(at - .05, .5, .12)
chime(12.0); [whoosh(x, .35, .10) for x in (13.95, 14.95, 15.7)]
click(17.7); click(18.1, .2); chime(18.9, (76, 81, 88))
for k, o in enumerate((0, 3, 1, 3, 2, 0, 3, 1)): pop(22.5 + k*.25, (72, 81, 76, 84)[o], .15)
click(28.9); chime(29.5, (76, 79, 84)); whoosh(32.45, .5, .10); pop(32.75, 79)
for k in range(3): pop(36.85 + k*.25, 70 + 5*k, .16); whoosh(36.72 + k*.25, .26, .07)
whoosh(43, 2.1, .13); click(49.4, .2)
# ── Mix: a small room, the kick making space, a gentle ceiling ──
music *= (.35 + .65*pump)[:, None]
wet = np.zeros((N, 2)); src = music*.5 + fx
r = T(1.3); 
for c in (0, 1):
    ir = band(rng.normal(size=len(r)), 250, 5500)*np.exp(-r*5.2); ir /= np.sqrt((ir**2).sum()); L = 1 << int(np.ceil(np.log2(N + len(ir))))
    wet[:, c] = np.fft.irfft(np.fft.rfft(src[:, c], L)*np.fft.rfft(ir, L), L)[:N]
mix = music + fx + .16*wet
mix *= np.clip((LEN - np.arange(N)/SR)/1.2, 0, 1)[:, None]
# Quiet, loud, quiet, loudest: the ask, the groove, what leaves, the desk.
mix *= np.interp(np.arange(N)/SR, [0, 3.8, 4, 34.6, 35.2, 40.2, 40.5, 42.8, 43], [.55, .6, 1, 1, .5, .55, .92, .95, 1.1])[:, None]
mix = np.tanh(mix / np.percentile(np.abs(mix), 99.5) * .8) * .68
with wave.open(sys.argv[1], 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix*32767).astype('<i2').tobytes())
