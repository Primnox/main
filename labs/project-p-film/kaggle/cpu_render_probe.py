import subprocess, sys, time, os
def sh(c, t=900):
    r = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=t)
    print("$", c[:120]); print(r.stdout[-1500:], r.stderr[-1500:], flush=True); return r.returncode
sh("nproc; free -g | head -2; cat /etc/os-release | head -2")
sh("ls /usr/lib/x86_64-linux-gnu | grep -iE 'libEGL|libGL|swrast|llvmpipe|libgallium' | head")
sh(f"{sys.executable} -m pip install -q moderngl glcontext")
try:
    import moderngl
    for b in ("egl", None):
        try:
            ctx = moderngl.create_standalone_context(backend=b, require=330) if b else moderngl.create_standalone_context(require=330)
            print("GL CONTEXT OK", b, ctx.info["GL_RENDERER"], flush=True); break
        except Exception as e:
            print("GL FAIL", b, repr(e)[:300], flush=True)
except Exception as e:
    print("moderngl import failed", e)
rc = sh(f"{sys.executable} -m pip install -q playwright && {sys.executable} -m playwright install --with-deps chromium", 1200)
print("PLAYWRIGHT INSTALL RC", rc)
