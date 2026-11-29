"""Subtitles (SRT) from the estimated narration timing, and a timing animatic:
scene labels and burned subtitles over the music-and-effects mix.

    python3 preview.py OUT_DIR FONT_DIR
"""
import os
import subprocess
import sys
import textwrap

from score import line_windows

OUT = sys.argv[1]
FONTS = sys.argv[2]

SCENES = ["The dark opens", "Galaxies of liquid light", "Young Earth, first life", "Savanna at dawn", "The fire circle",
          "The cave wall", "Fields and the first city", "The clay tablet", "Paper and scribes", "The printing press",
          "Books across the world", "Telegraph wires", "Radio and television", "The first computer message",
          "The web around Earth", "A crowd lit by screens", "The student asks", "The thread crosses the sky",
          "One lit window", "End screen"]


def ts(t):
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)) % 1000:03d}"


def split_cues(start, end, text):
    """Max 2 lines of 40 characters per cue; long lines become several cues timed by word share."""
    words = text.split()
    chunks, cur = [], []
    for w in words:
        if len(" ".join(cur + [w])) > 80 or (cur and cur[-1][-1] in ".:" and len(" ".join(cur)) > 30):
            chunks.append(cur)
            cur = []
        cur.append(w)
    chunks.append(cur)
    total = sum(len(c) for c in chunks)
    t = start
    for c in chunks:
        d = (end - start) * len(c) / total
        yield t, t + d + 0.4, "\n".join(textwrap.wrap(" ".join(c), 40))
        t += d


def main():
    os.makedirs(OUT, exist_ok=True)
    cues = []
    for s, e, text in line_windows():
        if s >= 283.0:  # no subtitles on the end screen
            continue
        cues.extend(split_cues(s, e, text))
    srt = os.path.join(OUT, "project_p_subtitles_estimated.srt")
    with open(srt, "w") as f:
        for i, (a, b, txt) in enumerate(cues, 1):
            f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{txt}\n\n")

    labels = ",".join(
        f"drawtext=fontfile='{FONTS}/InterDisplay-Light.ttf':text='{i + 1:02d}  {name}  {(i * 15) // 60}\\:{(i * 15) % 60:02d}':"
        f"x=40:y=30:fontsize=22:fontcolor=0x8E95E1:enable='between(t,{i * 15},{i * 15 + 15})'"
        for i, name in enumerate(SCENES))
    style = "FontName=Inter Display Light,FontSize=22,PrimaryColour=&H00F5F2F2,OutlineColour=&H66000000,BorderStyle=1,Outline=0,Shadow=1,MarginV=40"
    vf = f"{labels},subtitles='{srt}':fontsdir='{FONTS}':force_style='{style}'"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=0x0B0B0D:s=1280x720:r=24:d=300",
                    "-i", os.path.join(OUT, "project_p_music_and_effects_ducked_for_vo.wav"),
                    "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "28", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "256k", "-shortest", "-map_metadata", "-1",
                    os.path.join(OUT, "project_p_timing_animatic.mp4")], check=True)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", os.path.join(OUT, "project_p_music_and_effects.wav"),
                    "-c:a", "libmp3lame", "-b:a", "256k", "-map_metadata", "-1", os.path.join(OUT, "project_p_music_and_effects_preview.mp3")], check=True)
    print(len(cues), "subtitle cues")


if __name__ == "__main__":
    main()
