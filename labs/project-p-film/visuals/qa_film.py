"""Final checks on the assembled film, following the bible's quality checklist where a machine can check it.

    python3 qa_film.py film.mp4 sheet.png
"""
import json
import subprocess
import sys

import numpy as np

film, sheet = sys.argv[1], sys.argv[2]
ok = True
def report(name, passed, detail):
    global ok
    ok &= passed
    print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}")

p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", film], capture_output=True, text=True).stdout)
v = [s for s in p["streams"] if s["codec_type"] == "video"][0]
a = [s for s in p["streams"] if s["codec_type"] == "audio"][0]
dur = float(p["format"]["duration"])
report("length 5:00 +/- 1 s", abs(dur - 300) <= 1, f"{dur:.3f} s")
report("1920x1080, 24 fps, H.264 High", (v["width"], v["height"], v["r_frame_rate"], v["codec_name"], v.get("profile")) == (1920, 1080, "24/1", "h264", "High"),
       f"{v['width']}x{v['height']} {v['r_frame_rate']} {v['codec_name']} {v.get('profile')}")
report("Rec.709", v.get("color_primaries") == "bt709" and v.get("color_transfer") == "bt709", f"{v.get('color_primaries')}/{v.get('color_transfer')}/{v.get('color_space')}")
report("audio AAC 48 kHz stereo", (a["codec_name"], a["sample_rate"], a["channels"]) == ("aac", "48000", 2), f"{a['codec_name']} {a['sample_rate']} {a['channels']}ch")
br = int(p["format"]["bit_rate"]) / 1e6
report("video bitrate 16-20 Mbps", 15.5 <= br <= 21, f"{br:.1f} Mbps total")
tags = {**p["format"].get("tags", {}), **v.get("tags", {}), **a.get("tags", {})}
named = {k: t for k, t in tags.items() if k.lower() not in ("major_brand", "minor_version", "compatible_brands", "handler_name", "vendor_id", "language", "encoder")}
report("no identifying metadata", not named, f"tags left: {tags}")

# loudness and the silence window
ln = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", film, "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
summ = ln[ln.rfind("Summary:"):]
I = float(summ.split("I:")[1].split("LUFS")[0]); TP = float(summ.split("Peak:")[1].split("dBFS")[0])
report("loudness (no narration yet)", -20 <= I <= -18, f"{I} LUFS integrated (target -19 without the voice; -16 once narration is in)")
report("true peak <= -1 dBTP", TP <= -1.0, f"{TP} dBFS")
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", film, "-map", "0:a", "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], capture_output=True).stdout
au = np.frombuffer(raw, np.float32)
def rms(t0, t1): s = au[int(t0 * 48000):int(t1 * 48000)]; return 20 * np.log10(np.sqrt(np.mean(s ** 2)) + 1e-12)
report("silence 4:44-4:47 (room tone only)", rms(284.0, 286.9) < -50, f"{rms(284.0, 286.9):.1f} dBFS RMS")
env = np.abs(au)
def onset(t):
    w = env[int((t - .3) * 48000):int((t + .3) * 48000)]
    return t - .3 + np.argmax(w > w.max() * .5) / 48000
b1, b2 = onset(287.0), onset(288.5)
report("bells on the panels (4:47.0, 4:48.5)", abs(b1 - 287) < .03 and abs(b2 - 288.5) < .03, f"{b1:.3f} s, {b2:.3f} s")

# picture: black floor, the cut points, the end
w, h = 160, 90
fr = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", film, "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                                  capture_output=True).stdout, np.uint8).reshape(-1, h, w).astype(np.float32)
mean = fr.mean(axis=(1, 2))
report("frame count", len(fr) == 7200, f"{len(fr)} frames")
diff = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
med = np.median(diff)
# a dissolve is an even ramp across the cut; anything that jumps outside one, or unevenly inside one, is a pop
def near_cut(i): t = (i + 1) / 24; return min(abs(t - 15 * round(t / 15)), 99) <= (0.55 if abs(t - 285) < 1 else 0.3)
jumps = [round((i + 1) / 24, 2) for i in range(len(diff)) if diff[i] > max(8 * med, 2.5) and not near_cut(i)]
uneven = []
for c in range(1, 20):
    a_, b_ = int(c * 15 * 24 - (12 if c == 19 else 6)), int(c * 15 * 24 + (12 if c == 19 else 6))
    seg = diff[a_:b_ - 1]
    if seg.max() > 2.5 and seg.max() > 1.6 * np.median(seg): uneven.append(c * 15)
report("no hard cuts or pops (dissolves only)", not jumps and not uneven,
       f"outside dissolves: {jumps[:10] or 'none'}; uneven dissolves at {uneven or 'none'}")
report("starts on black", mean[:24].max() < 3, f"first second mean {mean[:24].max():.2f}")
report("ends on black", mean[-2:].max() < 3, f"last frames mean {mean[-2:].max():.2f}")
report("highlights capped (no pure white except the mark)", fr[: 285 * 24].max() < 250, f"max level before the end screen {fr[:285*24].max():.0f}/255")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", film, "-vf", "select='eq(mod(n\\,360)\\,180)',scale=384:-1,tile=5x4", "-frames:v", "1", sheet], check=True)
print("ALL PASS" if ok else "SOME CHECKS FAILED")
