"""Syntax and wiring checks for the round 10b job before pushing it."""
import ast
from pathlib import Path

W = Path(__file__).resolve().parent
src = (W / "kaggle" / "primnox-r10b" / "primnox-r10b.py").read_text(encoding="utf-8")
tree = ast.parse(src)
worker = next(n.value.value for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "WORKER")
ast.parse(worker)
print("r10b and WORKER parse")
r10 = (W / "kaggle_identity_ds" / "primnox-r10.py").read_text(encoding="utf-8")
emb = {n.targets[0].id: n.value.value for n in ast.parse(r10).body
       if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
       and len(n.value.value) > 200}
print("embedded in dataset copy:", sorted(emb))
for k in ("IDEVAL", "SWEEP", "LLM_RUNNER"):
    ast.parse(emb[k])
print("SWEEP has the path line to replace:", 'sys.path.insert(0, "/tmp/ms/system_one")' in emb["SWEEP"])
print("SWEEP imports os:", "import glob, json, os, sys, time" in emb["SWEEP"])
print("IDEVAL uses basename:", "os.path.basename(path)" in emb["IDEVAL"])
ds = sorted(p.name for p in (W / "kaggle_identity_ds").iterdir())
print("dataset files:", ds)
