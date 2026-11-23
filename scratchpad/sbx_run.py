import sys, json, time, os
sys.path.insert(0, r"C:\project\backend")
from primnox2 import paths; paths.configure(r"C:\Users\Cyanexani\Documents\Primnox2")
from primnox2.sandbox import workspace, supervisor, permissions, snapshots
runtime, src = sys.argv[1], sys.argv[2]
code = open(src, encoding="utf-8").read()
d, _ = workspace.resolve("exec_manualtest_" + str(int(time.time())), None)
workspace.install_helpers(d, runtime, code)
workspace.write_script(d, runtime, code)
before = snapshots.snapshot(d)
t = time.time()
res = supervisor.run(d, runtime, permissions.manifest_for(runtime, permissions.SAFE),
                     on_stdout=lambda l: print("OUT|", l[:300], flush=True),
                     on_stderr=lambda l: print("ERR|", l[:300], flush=True),
                     should_cancel=lambda: False)
print("secs", round(time.time() - t, 1), "result:", {k: v for k, v in (res if isinstance(res, dict) else vars(res)).items() if k not in ("stdout", "stderr")})
print("created:", snapshots.diff(before, snapshots.snapshot(d)).get("created"))
print("dir:", d)
