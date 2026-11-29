"""Builds a self-contained Kaggle script that renders given scenes with moderngl (software
OpenGL on Kaggle's CPUs) and encodes each to clip_NN.mp4 (video only) in /kaggle/working.

    python3 make_worker.py OUT.py "4,7,10" [frames]
"""
import base64, os, sys
here = os.path.dirname(os.path.abspath(__file__))
vis = os.path.join(here, "..", "visuals")
out, scenes = sys.argv[1], [int(x) for x in sys.argv[2].split(",")]
frames = int(sys.argv[3]) if len(sys.argv) > 3 else 360
g = lambda f: open(os.path.join(vis, "glsl", f)).read()
srcs = {n: f"#version 330 core\nprecision highp float;\n#define SCENE {n}\n" + g("lib.glsl") + g("extra.glsl") + g(f"scene{n:02d}.glsl") + g("main.glsl") for n in scenes}
land = base64.b64encode(open(os.path.join(vis, "assets", "land.png"), "rb").read()).decode()
script = f'''
import base64, io, subprocess, sys, time
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "moderngl", "glcontext"], check=True)
import moderngl, numpy as np
from PIL import Image
SRCS = {srcs!r}
LAND = "{land}"
FRAMES = {frames}
W, H = 1920, 1080
ctx = moderngl.create_standalone_context(backend="egl", require=330)
print("renderer:", ctx.info["GL_RENDERER"], flush=True)
img = Image.open(io.BytesIO(base64.b64decode(LAND))).convert("RGBA")
tex = ctx.texture(img.size, 4, img.tobytes()); tex.repeat_x = True; tex.repeat_y = False
tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
fbo = ctx.simple_framebuffer((W, H), components=4); fbo.use()
vbo = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4").tobytes())
for n, src in SRCS.items():
    t0 = time.time()
    prog = ctx.program(vertex_shader="#version 330 core\\nin vec2 p;void main(){{gl_Position=vec4(p,0.,1.);}}", fragment_shader=src)
    vao = ctx.vertex_array(prog, [(vbo, "2f", "p")])
    if "uLand" in prog: prog["uLand"].value = 0
    tex.use(0)
    prog["uRes"].value = (W, H)
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{{W}}x{{H}}", "-r", "24", "-i", "-",
                            "-vf", "vflip", "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-tune", "grain", "-profile:v", "high",
                            "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                            "-map_metadata", "-1", "-movflags", "+faststart", f"/kaggle/working/clip_{{n:02d}}.mp4"], stdin=subprocess.PIPE)
    for i in range(FRAMES):
        prog["uTime"].value = i / 24.0
        if "uFrame" in prog: prog["uFrame"].value = float(i)
        vao.render(moderngl.TRIANGLE_STRIP)
        enc.stdin.write(fbo.read(components=3))
        if i % 60 == 0: print(f"scene {{n}} frame {{i}} {{(time.time()-t0)/(i+1):.2f}} s/frame", flush=True)
    enc.stdin.close(); enc.wait()
    print(f"scene {{n}} done in {{time.time()-t0:.0f}} s", flush=True)
'''
open(out, "w").write(script)
print(out, len(script) // 1024, "KB")
