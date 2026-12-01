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
    def set_u(name, v):
        if name in prog: prog[name].value = v
    def draw(t, i, zoom=1.0, f=(0.0, 0.0), flash=0.0):
        prog["uTime"].value = t; set_u("uFrame", float(i)); set_u("uZoom", zoom); set_u("uFocus", f); set_u("uFlash", flash)
        vao.render(moderngl.TRIANGLE_STRIP)
        return fbo.read(components=3)
    def brightest(t):
        # the scene's light at time t: the brightest soft blob, in the shader's uv units
        a = np.frombuffer(draw(t, 0), np.uint8).reshape(H, W, 3).astype(np.float32).mean(2)
        b = a.reshape(H // 8, 8, W // 8, 8).mean((1, 3))
        k = np.ones(5) / 5
        b = np.apply_along_axis(lambda r: np.convolve(r, k, "same"), 1, b); b = np.apply_along_axis(lambda c: np.convolve(c, k, "same"), 0, b)
        r, c = np.unravel_index(np.argmax(b), b.shape)
        return (((c + .5) * 8 - W / 2) / H, ((r + .5) * 8 - H / 2) / H)   # fbo rows run bottom-up, like the shader's y
    T = FRAMES / 24.0
    f_in, f_out = brightest(0.0), brightest(T - 1 / 24)
    print(f"scene {{n}} focus in {{f_in}} out {{f_out}}", flush=True)
    ZMAX, TT = 16.0, 1.3
    for i in range(FRAMES):
        t = i / 24.0
        zoom, f, flash = 1.0, (0.0, 0.0), 0.0
        if n > 1 and t < TT:                 # grows out of the light it was entered through
            x = 1 - t / TT; zoom = ZMAX ** (x * x); f = f_in; flash = .5 * max(0., 1 - t / .45)
        if n < 20 and t > T - TT:            # flies into this scene's light
            x = (t - (T - TT)) / TT; zoom = ZMAX ** (x * x); f = f_out; flash = .5 * max(0., (t - (T - .45)) / .45)
        enc.stdin.write(draw(t, i, zoom, f, flash))
        if i % 60 == 0: print(f"scene {{n}} frame {{i}} {{(time.time()-t0)/(i+1):.2f}} s/frame", flush=True)
    enc.stdin.close(); enc.wait()
    print(f"scene {{n}} done in {{time.time()-t0:.0f}} s", flush=True)
'''
open(out, "w").write(script)
print(out, len(script) // 1024, "KB")
