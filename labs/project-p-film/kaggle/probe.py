import os, subprocess, sys
def sh(c):
    r = subprocess.run(c, shell=True, capture_output=True, text=True); print("$", c); print(r.stdout[-3000:], r.stderr[-1500:])
sh("nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv")
print("NVIDIA_DRIVER_CAPABILITIES =", os.environ.get("NVIDIA_DRIVER_CAPABILITIES"))
sh("ls /usr/lib/x86_64-linux-gnu | grep -iE 'egl|GLX|nvidia-gl|libGL' | head -30")
sh(f"{sys.executable} -m pip install -q moderngl glcontext")
import moderngl
ctx = None
for backend in ("egl", None):
    try:
        ctx = moderngl.create_standalone_context(backend=backend, require=330) if backend else moderngl.create_standalone_context(require=330)
        print("CONTEXT OK", backend, ctx.info["GL_RENDERER"], ctx.info["GL_VERSION"]); break
    except Exception as e:
        print("CONTEXT FAIL", backend, repr(e)[:400])
if ctx:
    import numpy as np, time
    prog = ctx.program(vertex_shader="#version 330\nin vec2 p;void main(){gl_Position=vec4(p,0,1);}",
        fragment_shader="#version 330\nout vec4 o;uniform float t;void main(){vec2 u=gl_FragCoord.xy/vec2(1920,1080);float s=0.;for(int i=0;i<400;i++)s+=sin(u.x*float(i)+t)*cos(u.y*float(i));o=vec4(vec3(s*.01+.5),1);}")
    vbo = ctx.buffer(np.array([-1,-1,1,-1,-1,1,1,1], "f4").tobytes())
    vao = ctx.vertex_array(prog, [(vbo, "2f", "p")])
    fbo = ctx.simple_framebuffer((1920, 1080)); fbo.use()
    t0 = time.time()
    for i in range(24):
        prog["t"].value = i; vao.render(moderngl.TRIANGLE_STRIP); data = fbo.read(components=3)
    print("24 heavy frames in", round(time.time() - t0, 2), "s")
