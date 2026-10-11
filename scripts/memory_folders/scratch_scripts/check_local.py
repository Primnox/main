"""Check that run_r10b_local.py's rewrites leave no Kaggle paths in the test scripts."""
import ast
import sys
from pathlib import Path

sys.path.insert(0, r"C:\Users\aniketh\Projects\Primnox\scripts\memory_folders\desktop")
import run_r10b_local as m  # noqa: E402

w = "C:/work"
ide = m.embedded("IDEVAL").replace('"/kaggle/input/**/*_identity_rows.jsonl"', repr((m.IDS / "*_identity_rows.jsonl").as_posix()))
ide = ide.replace('OUT = "/kaggle/working"', f"OUT = {w!r}")
sw = m.embedded("SWEEP").replace('sys.path.insert(0, "/tmp/ms/system_one")', 'sys.path.insert(0, os.environ["MS"] + "/system_one")')
sw = sw.replace('sets = json.load(open(glob.glob("/kaggle/input/**/sets.json", recursive=True)[0], encoding="utf-8"))',
                'sets = {"blind": json.load(open(os.environ["MS"] + "/scripts/blind_memory/v2/test.json", encoding="utf-8")), "realtalk": []}')
sw = sw.replace('OUT = "/kaggle/working"', f"OUT = {w!r}").replace('for set_name in ("blind", "realtalk"):', 'for set_name in ("blind",):')
filer = (m.IDS / "r9_filer.py").read_text(encoding="utf-8").replace("/tmp/ms", "C:/work/ms_r10f")
filer = filer.replace('glob.glob("/kaggle/input/**/slots.json", recursive=True)[0]', repr((m.FILING / "slots.json").as_posix()))
filer = filer.replace('OUT = "/kaggle/working"', f"OUT = {w!r}")
for name, code in (("ideval", ide), ("sweep", sw), ("filer", filer)):
    ast.parse(code)
    left = [l.strip() for l in code.splitlines() if "/kaggle" in l or "/tmp/ms" in l]
    print(name, "parses; leftover kaggle/tmp paths:", left or "none")
print("sweep loops blind only:", 'for set_name in ("blind",):' in sw)
