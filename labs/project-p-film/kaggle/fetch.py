"""Download the clips a finished Kaggle render notebook produced into OUT_DIR.

    python3 fetch.py <worker-number> OUT_DIR
"""
import json
import os
import subprocess
import sys

i, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
raw = subprocess.run(["curl", "-s", "-m", "120", f"https://www.kaggle.com/api/v1/kernels/output?userName=anikethpani&kernelSlug=project-p-render-{i}"],
                     capture_output=True, text=True).stdout
d = json.loads(raw)
log = d.get("log") or ""
try:
    log = "".join(e.get("data", "") for e in json.loads(log))
except Exception:
    pass
print("\n".join(l for l in log.splitlines() if "done in" in l or "Error" in l or "Traceback" in l))
for f in d.get("files", []):
    name = f["fileName"]
    if not name.endswith(".mp4"):
        continue
    dst = os.path.join(out, name)
    code = subprocess.run(["curl", "-sL", "-m", "600", "-o", dst, f["url"], "-w", "%{http_code}"], capture_output=True, text=True).stdout
    print(name, code, os.path.getsize(dst) if os.path.exists(dst) else 0)
