"""Writes lock.json: every file Primnox Web runs Python with (src/web/python), its address and what it must be. Run after changing a version:

    python frontend/python/lock.py

The build and the dev server fetch what stands there and take nothing else (fetch.mjs)."""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ENGINE = "314.0.8"
CDN = f"https://cdn.jsdelivr.net/pyodide/v{ENGINE}/full/"
# From Pyodide's own list, built for browsers.
BUILT = ["numpy", "pandas", "matplotlib", "pillow", "lxml", "fonttools"]
# From PyPI. reportlab asks for a newer pillow than there is for browsers; what Primnox uses of it works with this one (tests/python-files.spec).
PYPI = {"python-docx": "1.2.0", "python-pptx": "1.0.2", "openpyxl": "3.1.5", "et_xmlfile": "2.0.0", "xlsxwriter": "3.3.8", "reportlab": "5.2.0", "pypdf": "7.4.2",
        "charset-normalizer": "3.5.3", "typing-extensions": "4.16.0", "uharfbuzz": "0.57.0"}
NOTO = "https://cdn.jsdelivr.net/gh/notofonts/notofonts.github.io@noto-monthly-release-2025.11.01/fonts/NotoSans{script}/hinted/ttf/NotoSans{script}-{weight}.ttf"
# ₹, arrows, ticks, Greek, Cyrillic: what a PDF's usual font hasn't got.
DEJAVU = "https://cdn.jsdelivr.net/npm/dejavu-fonts-ttf@2.37.3/ttf/{name}.ttf"
SCRIPTS = ["Devanagari", "Telugu", "Tamil", "Kannada", "Bengali", "Gujarati", "Gurmukhi", "Malayalam", "Oriya", "Sinhala"]
# What a script's import needs, beside itself.
NEEDS = {"pandas": ["numpy", "python-dateutil", "pytz", "six", "openpyxl", "et_xmlfile", "xlsxwriter"],
         "matplotlib": ["numpy", "contourpy", "cycler", "fonttools", "kiwisolver", "packaging", "pyparsing", "python-dateutil", "six", "pillow", "pytz"],
         "docx": ["python-docx", "lxml", "typing-extensions"], "pptx": ["python-pptx", "lxml", "pillow", "xlsxwriter", "typing-extensions"],
         "openpyxl": ["et_xmlfile", "pillow"], "xlsxwriter": [], "reportlab": ["pillow", "charset-normalizer", "uharfbuzz"], "pypdf": ["typing-extensions"],
         "PIL": ["pillow"], "numpy": [], "lxml": [], "fontTools": ["fonttools"], "uharfbuzz": []}


def get(url: str) -> bytes:
    for wait in (2, 5, 12, 25, 0):                              # both places ask for patience when much is wanted at once
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "primnox-lock"}), timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or not wait:
                raise SystemExit(f"{exc.code} {url}") from exc
            time.sleep(wait)
    raise AssertionError


def main() -> None:
    lockfile = json.loads(get(CDN + "pyodide-lock.json"))
    packages = lockfile["packages"]
    built: set[str] = set()

    def add(name: str) -> None:
        if name in packages and name not in built and name not in PYPI:
            built.add(name)
            for d in packages[name]["depends"]:
                add(d)
    for n in BUILT:
        add(n)
    want: list[tuple[str, str, str]] = [("engine", n, CDN + n) for n in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip")]
    want += [(n, packages[n]["file_name"], CDN + packages[n]["file_name"]) for n in sorted(built)]
    for n, v in PYPI.items():
        urls = json.loads(get(f"https://pypi.org/pypi/{n}/{v}/json"))["urls"]
        one = next((u for u in urls if u["filename"].endswith("pyemscripten_2026_0_wasm32.whl")), None) or next(u for u in urls if u["filename"].endswith("none-any.whl"))
        want.append((n, one["filename"], one["url"]))
    for s in SCRIPTS:
        want += [("font:" + s, f"NotoSans{s}-{w}.ttf", NOTO.format(script=s, weight=w)) for w in ("Regular", "Bold")]

    want += [("font:other", f"{n}.ttf", DEJAVU.format(name=n)) for n in ("DejaVuSans", "DejaVuSans-Bold")]

    def one(w: tuple[str, str, str]) -> dict:
        data = get(w[2])
        return {"of": w[0], "name": w[1], "url": w[2], "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        files = list(pool.map(one, want))
    needs = {k: sorted({k if k in {f["of"] for f in files} else "", *v} - {""}) for k, v in NEEDS.items()}
    missing = {x for v in needs.values() for x in v} - {f["of"] for f in files}
    assert not missing, missing
    Path(__file__).with_name("lock.json").write_text(json.dumps({"engine": ENGINE, "info": lockfile["info"], "needs": needs, "files": files}, indent=1) + "\n", encoding="utf-8")
    print(len(files), "files,", round(sum(f["bytes"] for f in files) / 1048576, 1), "MB")


main()
