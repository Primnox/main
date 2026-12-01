"""The text reveal: a clip plays as a normal picture, then the camera zooms in and the picture turns out to be
written: every cell is a letter of the film's own script, tinted with the picture's colour at that spot.
    python3 ascii/textzoom.py IN.mp4 OUT.mp4 FOCUS_X FOCUS_Y [ZMAX]
FOCUS_X/Y: where to zoom in (0-1 of the frame). Letters stay fixed in the world, so they grow as the camera moves in.
"""
import subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

src, dst = sys.argv[1], sys.argv[2]
FX, FY = float(sys.argv[3]), float(sys.argv[4])
ZMAX = float(sys.argv[5]) if len(sys.argv) > 5 else 30.0
W, H = 1920, 1080
COLS = 400                                  # letters across the frame at normal size
CW = W / COLS                               # 4.8 px per letter at zoom 1
CH = CW * 1.7
ROWS = int(H / CH)
TEXT = ("Thirteen point eight billion years ago, everything began. Out of the dark came stars, and around them, worlds. "
        "Nearly four billion years ago, on one small world, life. On these plains lives an unremarkable animal. It is not fast. "
        "It has no claws, no armour. Its one habit: it tells the others what it knows. When an elder dies, a little of the "
        "world's knowledge goes with them. We plant the first seeds. In time, there are cities. Writing arrives. A thought can "
        "now outlive the one who had it. A press. Millions of books. Ideas travel faster than armies. Then electricity. Then "
        "voices through the air. Lo. Most of what we know now fits in a pocket. It asks a machine. It may be time to bring it home. ")
chars = (TEXT * (COLS * ROWS // len(TEXT) + 1))[:COLS * ROWS]

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
_fonts = {}
def font(px):
    px = max(4, int(round(px)))
    if px not in _fonts:
        _fonts[px] = ImageFont.truetype(FONT, px)
    return _fonts[px]

probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_frames,r_frame_rate", "-of", "csv=p=0", src], capture_output=True, text=True).stdout.strip().split(",")
fps, N = probe[0], int(probe[1])
dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", src, "-vf", f"scale={W}:{H}:flags=lanczos", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", fps,
                        "-i", "-", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", dst], stdin=subprocess.PIPE)

def ease(x):
    return x * x * (3 - 2 * x)

for i in range(N):
    buf = dec.stdout.read(W * H * 3)
    if len(buf) < W * H * 3:
        break
    frame = np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32) / 255
    t = i / max(N - 1, 1)
    # hold the picture for the first 30%, then an accelerating push in (exponential, so it feels like a steady dive)
    p = ease(min(1.0, max(0.0, (t - 0.3) / 0.7)))
    z = ZMAX ** p
    vw, vh = W / z, H / z
    x0 = min(max(FX * W - vw / 2, 0), W - vw)
    y0 = min(max(FY * H - vh / 2, 0), H - vh)
    # the picture under the camera
    pic = Image.fromarray((frame * 255).astype(np.uint8)).crop((x0, y0, x0 + vw, y0 + vh)).resize((W, H), Image.BICUBIC)
    pic = np.asarray(pic, np.float32) / 255
    # each letter takes the average colour of its cell (cell colours from the picture at letter resolution)
    cells = np.asarray(Image.fromarray((frame * 255).astype(np.uint8)).resize((COLS, ROWS), Image.BOX), np.float32) / 255
    # draw only the letters the camera can see, each at its on-screen size and its cell's colour
    canvas = Image.new("RGB", (W, H), 0)
    dr = ImageDraw.Draw(canvas)
    f = font(CH * z * 0.82)
    c0, c1 = int(x0 / CW), min(COLS, int((x0 + vw) / CW) + 1)
    r0, r1 = int(y0 / CH), min(ROWS, int((y0 + vh) / CH) + 1)
    if z > 1.3:
        for r in range(r0, r1):
            for c in range(c0, c1):
                ch = chars[r * COLS + c]
                if ch == " ":
                    continue
                col = cells[min(r, ROWS - 1), c]
                lum = col.max()
                tint = np.clip(col / max(lum, 1e-3) * (0.25 + 0.95 * lum ** 0.8), 0, 1)
                dr.text((((c + 0.5) * CW - x0) * z, ((r + 0.5) * CH - y0) * z), ch, font=f, anchor="mm",
                        fill=tuple(int(v * 255) for v in tint))
    letters = np.asarray(canvas, np.float32) / 255
    # the picture gives way to its letters as the camera goes in
    a = min(1.0, max(0.0, (np.log(z) / np.log(4.0))))
    out = pic * (1 - a) + letters * a
    enc.stdin.write((np.clip(out, 0, 1) * 255).astype(np.uint8).tobytes())
enc.stdin.close(); enc.wait(); dec.wait()
