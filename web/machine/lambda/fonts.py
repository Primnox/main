"""The fonts of frontend/python/lock.json, into a folder."""
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for f in json.loads((Path(__file__).parents[3] / "frontend/python/lock.json").read_text(encoding="utf-8"))["files"]:
    if not f["of"].startswith("font:"):
        continue
    for wait in (1, 4, 10, 0):
        try:
            with urllib.request.urlopen(f["url"], timeout=60) as r:
                data = r.read()
            break
        except OSError:
            if not wait:
                raise
            time.sleep(wait)
    if hashlib.sha256(data).hexdigest() != f["sha256"]:
        raise SystemExit(f"{f['name']} is not the file it was")
    (out / f["name"]).write_bytes(data)
