"""The whole picture is text. Every frame is drawn only with letters of the film's script (no image underneath),
so small that at normal size they read as fine texture; the camera then dives in until single words are legible.
Letters sit at fixed places in the world and take the picture's colour and brightness at that spot.
    python3 ascii/textworld.py IN.mp4 OUT.mp4 FOCUS_X FOCUS_Y [ZMAX] [COLS] [HOLD]
HOLD: fraction of the clip before the dive starts (1.0 = no zoom, just the text picture).
"""
import subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

src, dst = sys.argv[1], sys.argv[2]
FX, FY = float(sys.argv[3]), float(sys.argv[4])
ZMAX = float(sys.argv[5]) if len(sys.argv) > 5 else 40.0
COLS = int(sys.argv[6]) if len(sys.argv) > 6 else 640
HOLD = float(sys.argv[7]) if len(sys.argv) > 7 else 0.3
W, H = 1920, 1080
CW = W / COLS                      # 3 px per letter at zoom 1 with 640 columns
CH = CW * 1.75
ROWS = int(H / CH) + 1
SS = 3                             # supersampling: letters are drawn 3x larger, then the frame is scaled down
TEXT = ("Thirteen point eight billion years ago, everything began. Out of the dark came stars, and around them, worlds. "
        "Nearly four billion years ago, on one small world, life. On these plains lives an unremarkable animal. It is not fast. "
        "It has no claws, no armour. Its one habit: it tells the others what it knows. When an elder dies, a little of the "
        "world's knowledge goes with them. We plant the first seeds. In time, there are cities. Writing arrives. A thought can "
        "now outlive the one who had it. A press. Millions of books. Ideas travel faster than armies. Then electricity. Then "
        "voices through the air. Lo. Most of what we know now fits in a pocket. It asks a machine. It may be time to bring it home. ")
chars = (TEXT * (COLS * ROWS // len(TEXT) + 1))[:COLS * ROWS]
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
_f = {}
def font(px):
    px = max(5, int(round(px)))
    if px not in _f:
        _f[px] = ImageFont.truetype(FONT, px)
    return _f[px]

probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                        "stream=r_frame_rate,nb_read_frames", "-of", "csv=p=0", src], capture_output=True, text=True).stdout.strip().split(",")
fps, N = probe[0], int(probe[1])
dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", src, "-vf", f"scale={COLS}:{ROWS}:flags=area", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", fps,
                        "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", dst], stdin=subprocess.PIPE)
ease = lambda x: x * x * (3 - 2 * x)
for i in range(N):
    buf = dec.stdout.read(COLS * ROWS * 3)
    if len(buf) < COLS * ROWS * 3:
        break
    cells = np.frombuffer(buf, np.uint8).reshape(ROWS, COLS, 3).astype(np.float32) / 255
    # letters are thin, so they carry the brightness: lift the colour so the text picture keeps the image's light
    # each letter sits on a dim block of its own colour (so the picture keeps its light) and is drawn brighter than it
    bg = np.clip(cells * 0.62, 0, 1)
    tint = (np.clip(cells * 1.45 + 0.06, 0, 1) * 255).astype(np.uint8)
    t = i / max(N - 1, 1)
    p = ease(min(1.0, max(0.0, (t - HOLD) / max(1 - HOLD, 1e-3)))) if HOLD < 1 else 0.0
    z = ZMAX ** p
    vw, vh = W / z, H / z
    x0 = min(max(FX * W - vw / 2, 0), W - vw)
    y0 = min(max(FY * H - vh / 2, 0), H - vh)
    s = SS if z < 8 else 1                       # once letters are big, no supersampling needed
    # the blocks under the visible letters, placed exactly on the letter grid
    blocks = Image.fromarray((bg * 255).astype(np.uint8)).resize((int(COLS * CW * 8), int(ROWS * CH * 8)), Image.NEAREST)
    canvas = blocks.crop((int(x0 * 8), int(y0 * 8), int((x0 + vw) * 8), int((y0 + vh) * 8))).resize((W * s, H * s), Image.NEAREST)
    dr = ImageDraw.Draw(canvas)
    f = font(CH * z * s * 0.9)
    c0, c1 = max(0, int(x0 / CW) - 1), min(COLS, int((x0 + vw) / CW) + 2)
    r0, r1 = max(0, int(y0 / CH) - 1), min(ROWS, int((y0 + vh) / CH) + 2)
    k = z * s
    for r in range(r0, r1):
        y = ((r + 0.5) * CH - y0) * k
        row = chars[r * COLS:(r + 1) * COLS]
        for c in range(c0, c1):
            ch = row[c]
            if ch == " ":
                continue
            dr.text((((c + 0.5) * CW - x0) * k, y), ch, font=f, anchor="mm", fill=tuple(tint[r, c]))
    if s > 1:
        canvas = canvas.resize((W, H), Image.LANCZOS)
    enc.stdin.write(canvas.tobytes())
enc.stdin.close(); enc.wait(); dec.wait()
