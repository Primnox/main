"""Cut the anime teaser: 14 Wan clips (121 frames each) with 0.5 s dissolves, a 10 s end screen, the teaser music.
Clips are upscaled from 960x544 to 1920x1080 (lanczos); no added camera moves.
    python3 edit_teaser.py END_FRAMES_DIR
"""
import glob, subprocess, sys
END = sys.argv[1]
clips = sorted(glob.glob("out/anime/clips/[0-9][0-9]_*.mp4"))
assert len(clips) == 14
XF, CL = 0.5, 121 / 24
inp, f = [], []
for i, c in enumerate(clips):
    inp += ["-i", c]
    f.append(f"[{i}:v]scale=1920:1080:flags=lanczos,setsar=1,fps=24,format=yuv420p,settb=1/24[v{i}]")
inp += ["-framerate", "24", "-i", f"{END}/f_%04d.png"]
f.append(f"[14:v]fps=24,format=yuv420p,fade=t=out:st=8.8:d=1.2,settb=1/24[v14]")
prev, t = "v0", CL
for i in range(1, 15):
    off = t - XF
    d = 1.0 if i == 14 else XF                       # a longer fade into the logo
    off = t - d
    f.append(f"[{prev}][v{i}]xfade=transition=fade:duration={d}:offset={off:.4f}[x{i}]")
    prev = f"x{i}"
    t = off + (10.0 if i == 14 else CL)
f.append(f"[{prev}]fade=t=in:st=0:d=1.5[vout]")
cmd = ["ffmpeg", "-loglevel", "error", "-y", *inp, "-i", "out/teaser/teaser_music.wav", "-filter_complex", ";".join(f),
       "-map", "[vout]", "-map", "15:a", "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", "out/teaser/project_p_teaser_anime_1080p.mp4"]
print("video length", round(t, 2))
subprocess.run(cmd, check=True)
