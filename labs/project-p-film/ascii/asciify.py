"""Turn a clip into an ASCII render: each cell becomes a character picked by brightness, tinted with the cell's own colour.
    python3 ascii/asciify.py IN.mp4 OUT.mp4 [cols]
"""
import subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

src, dst = sys.argv[1], sys.argv[2]
COLS = int(sys.argv[3]) if len(sys.argv) > 3 else 160
W, H = 1920, 1080
CW = W // COLS
CH = int(CW * 1.6)
ROWS = H // CH
RAMP = " .,:;-~=+<>*!?ic1tlI[]#HN@"
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", int(CH * 0.95))
# one glyph image per character, drawn once
GLYPH = []
for ch in RAMP:
    g = Image.new("L", (CW, CH), 0)
    ImageDraw.Draw(g).text((CW / 2, CH / 2), ch, fill=255, font=FONT, anchor="mm")
    GLYPH.append(np.asarray(g, np.float32) / 255)
GLYPH = np.stack(GLYPH)                                           # (n, CH, CW)

probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                        "-of", "csv=p=0", src], capture_output=True, text=True).stdout.strip().split(",")
iw, ih = int(probe[0]), int(probe[1])
fps = probe[2]
dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", src, "-vf", f"scale={COLS}:{ROWS}:flags=area", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{COLS * CW}x{ROWS * CH}",
                        "-r", fps, "-i", "-", "-vf", f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2", "-c:v", "libx264", "-crf", "18",
                        "-pix_fmt", "yuv420p", dst], stdin=subprocess.PIPE)
n = COLS * ROWS * 3
while True:
    buf = dec.stdout.read(n)
    if len(buf) < n:
        break
    c = np.frombuffer(buf, np.uint8).reshape(ROWS, COLS, 3).astype(np.float32) / 255
    lum = c @ np.array([0.299, 0.587, 0.114], np.float32)
    lo, hi = np.percentile(lum, 2), np.percentile(lum, 99.5)      # stretch each frame to the full range
    lum = np.clip((lum - lo) / max(hi - lo, 1e-3), 0, 1) ** 0.65
    idx = np.minimum((lum * len(RAMP)).astype(int), len(RAMP) - 1)
    g = GLYPH[idx]                                                # (ROWS, COLS, CH, CW)
    col = np.clip(c / max(float(c.max()), 1e-3) * 1.1 + 0.12, 0, 1)                          # characters a bit brighter than the source
    img = g[..., None] * col[:, :, None, None, :]                 # (ROWS, COLS, CH, CW, 3)
    img = img.transpose(0, 2, 1, 3, 4).reshape(ROWS * CH, COLS * CW, 3)
    enc.stdin.write((img * 255).astype(np.uint8).tobytes())
enc.stdin.close(); enc.wait(); dec.wait()
