"""Quality check for one rendered clip: a contact sheet of 8 frames, and a scan of every
frame's brightness for flicker or sudden jumps (which a few stills would miss).

    python3 qa_clip.py clip_NN.mp4 sheet.png
"""
import json
import subprocess
import sys

import numpy as np

clip, sheet = sys.argv[1], sys.argv[2]
probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=nb_frames,width,height,r_frame_rate:format=duration",
                                   "-of", "json", clip], capture_output=True, text=True).stdout)
v = [s for s in probe["streams"] if "width" in s][0]
print(f"{clip}: {v['width']}x{v['height']} {v['r_frame_rate']} frames={v.get('nb_frames')} duration={float(probe['format']['duration']):.3f}s")

# every frame, downscaled, as greyscale
w, h = 192, 108
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", clip, "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                     capture_output=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
mean = fr.mean(axis=(1, 2))
diff = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))   # how much the picture changes between frames
med = np.median(diff) + 1e-3
spikes = [(i + 1, round(float(diff[i]), 2)) for i in range(len(diff)) if diff[i] > max(6 * med, 1.2)]
flick = np.abs(np.diff(mean, 2))
flicker = [(i + 1, round(float(flick[i]), 2)) for i in range(len(flick)) if flick[i] > 1.0]
print(f"mean brightness {mean.min():.1f}-{mean.max():.1f} (0-255); median frame change {med:.3f}")
print("sudden jumps:", spikes[:12] if spikes else "none")
print("brightness flicker:", flicker[:12] if flicker else "none")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", clip, "-vf",
                "select='not(mod(n\\,51))',scale=480:-1,tile=4x2", "-frames:v", "1", sheet], check=True)
