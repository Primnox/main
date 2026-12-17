---
name: make-video
description: a video FILE (MP4 or GIF) drawn frame by frame in the sandbox and attached to the reply
title: Video files
example: Make a short clip of a rocket taking off, as an MP4
triggers: render a video, render it as a video, as an mp4, an mp4, mp4 file, video file, as a video file, animated gif, an animated gif, make a gif, as a gif, short clip
---

Make videos the way an artist with code would: plan a few short scenes, draw
every frame in run_python with Pillow, and write an H.264 MP4 with imageio.
imageio-ffmpeg is installed in the sandbox, so no other tool is needed. The
file you save is attached to your reply, where it plays.

## Before writing code

- Plan 2 to 5 scenes, each 2 to 6 seconds; 30 seconds at most in all. Say the
  plan in one line, then make it; do not ask for approval of the plan.
- One idea per scene, few words on screen (a title, three labels), large text.
- 1280x720, 30 fps. Dark background, one accent colour, as in the template.

## How it should move

- Things ease in (ease_out over about 0.6 s) and are staggered by 0.15 to 0.5 s;
  nothing just pops. Scenes end with a short fade (0.4 to 0.5 s).
- Animate position and opacity together (rise 20 to 30 px while fading in).
- Lines and arrows draw themselves (lerp the end point with appear()).
- Keep everything 80 px or more from the edges. Text is drawn with the fonts
  matplotlib ships (DejaVu Sans), which exist on every machine; never a
  system font path.
- Draw at 2x (SS) and scale down: shapes come out smooth.

## Template: copy it, then change the scenes

```python
# Primnox video template: scenes drawn frame by frame with Pillow, written as H.264 MP4.
import imageio.v2 as imageio
import numpy as np
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SS = 1280, 720, 30, 2          # SS: draw at 2x, scale down = smooth edges
BG, FG, MUTED, ACCENT = (11, 11, 15), (236, 236, 241), (138, 138, 152), (142, 149, 225)
_REG = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans"))
_BOLD = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans", weight="bold"))
_fonts = {}

def font(px, bold=False):
    key = (px, bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(_BOLD if bold else _REG, int(px * SS))
    return _fonts[key]

def clamp(t): return max(0.0, min(1.0, t))
def ease_out(t): t = clamp(t); return 1 - (1 - t) ** 3
def ease_in_out(t): t = clamp(t); return 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2
def lerp(a, b, t): return a + (b - a) * t
def mix(c1, c2, t): return tuple(int(lerp(a, b, clamp(t))) for a, b in zip(c1, c2))   # blend two colours
def appear(t, start, length=0.6): return ease_out((t - start) / length)   # 0 → 1 from `start` seconds
def S(*v): return [x * SS for x in v]                                    # scale coordinates

def text(d, xy, s, px, color=FG, bold=False, alpha=1.0, anchor="la"):
    d.text(S(*xy), s, font=font(px, bold), fill=(*color, int(255 * alpha)), anchor=anchor)

# ── Scenes: each draws one frame at time t (seconds since the scene began) ──
def title(d, t, dur):
    a = appear(t, 0.1)
    out = 1 - appear(t, dur - 0.5, 0.5)                 # fade out at the end
    text(d, (W / 2, H / 2 - 20 + 20 * (1 - a)), "How a request flows", 64, bold=True, alpha=a * out, anchor="mm")
    text(d, (W / 2, H / 2 + 50), "three steps, ten seconds", 28, MUTED, alpha=appear(t, 0.5) * out, anchor="mm")

def steps(d, t, dur):
    labels = ["Browser", "Server", "Database"]
    xs = [220 + i * 420 for i in range(len(labels))]
    # Behind everything: a dot travelling the path, looping once the boxes are in.
    k = ease_in_out((t * 0.5) % 1)
    dot_x = lerp(xs[0], xs[-1], k)
    d.ellipse(S(dot_x - 9, H / 2 - 9, dot_x + 9, H / 2 + 9), fill=(*ACCENT, int(255 * appear(t, 1.8))))
    for i, (x, label) in enumerate(zip(xs, labels)):
        a = appear(t, 0.3 + i * 0.5)
        y = H / 2 + 30 * (1 - a)
        if i:                                            # an arrow draws itself from the box before
            p = appear(t, 0.6 + i * 0.5, 0.5)
            x0, x1 = xs[i - 1] + 150, x - 150
            tip = lerp(x0, x1, p)
            d.line(S(x0, H / 2, tip, H / 2), fill=(*MUTED, int(255 * p)), width=3 * SS)
            d.polygon(S(tip, H / 2, tip - 12, H / 2 - 7, tip - 12, H / 2 + 7), fill=(*MUTED, int(255 * p)))
        d.rounded_rectangle(S(x - 140, y - 60, x + 140, y + 60), radius=18 * SS,
                            fill=(*mix(BG, ACCENT, 0.16), int(255 * a)), outline=(*ACCENT, int(255 * a)), width=3 * SS)
        text(d, (x, y), label, 32, bold=True, alpha=a, anchor="mm")

SCENES = [(title, 3.0), (steps, 5.0)]

writer = imageio.get_writer("explainer.mp4", fps=FPS, codec="libx264", quality=8,
                            pixelformat="yuv420p", macro_block_size=16)
for scene, dur in SCENES:
    for i in range(int(dur * FPS)):
        img = Image.new("RGB", (W * SS, H * SS), BG)
        scene(ImageDraw.Draw(img, "RGBA"), i / FPS, dur)
        writer.append_data(np.asarray(img.resize((W, H), Image.LANCZOS)))
writer.close()
print("saved explainer.mp4")
```

Write the scenes as functions of t; never keep state between frames. Each
scene function draws one frame, so the same t always gives the same picture.

## Charts that move

For a chart, animate matplotlib instead: draw each frame with the data up to
t, then `fig.canvas.draw()` and append `np.asarray(fig.canvas.buffer_rgba())[..., :3]`
to the same writer. Use `plt.style.use("dark_background")` and close the
figure at the end.

## A GIF instead

Only when asked for a GIF: collect the frames as PIL images at 12 to 15 fps
and 640 px wide, then `frames[0].save("clip.gif", save_all=True,
append_images=frames[1:], duration=1000 // fps, loop=0, optimize=True)`.

## After it renders

Say in one or two sentences what the video shows and how long it is. If the
run fails, read the error, fix the scene that broke, and run again; do not
switch to describing a video in words.
