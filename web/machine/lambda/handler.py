"""Runs what a model wrote to make a file, for one person in Primnox Web, and gives back what it made: on AWS Lambda.

The function has Lambda's tenant isolation: a machine serves one person and nobody else, ever, and the person is named in a request that Primnox's
server signed (web/server/src/machine.ts). The browser asks Lambda itself, so what goes in and what comes out never passes Primnox's server.

The code is a stranger's. Where it runs there is no internet and no names to look up (stack.yaml: a network with no way out), the function's role may do
nothing at all, and it writes no log, so nothing of a chat is kept anywhere. What it left behind goes before the next one, and at the end.

In: {"code", "files": [{"name", "data"}]}. Out: {"ok", "why", "out", "files": [{"name", "data"}], "left_out", "too_large"}. Lambda passes 6 MB each way;
what is larger, the person's own browser makes (frontend/src/web/python).
"""
from __future__ import annotations

import base64
import ctypes
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
WORK = Path(os.getenv("MACHINE_WORK", "/tmp/work"))
SECONDS = int(os.getenv("MACHINE_SECONDS", "100"))
MOST_OUT = 4_200_000                # in bytes, which are a third more in the answer
MOST_FILES = 20
MOST_WORDS = 60_000                 # of what it prints
# This program's memory and its environment, where Lambda puts the role's key, are closed to what it starts.
ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)          # PR_SET_DUMPABLE


def safe_name(name: object) -> str:
    """A file's name and nothing else: no folder, no way out of this one. As runner.py."""
    said = "".join(ch for ch in str(name or "") if ch.isprintable() and ch not in '/\\:*?"<>|').strip(" .")[:120]
    return said or "file"


def stamp(folder: Path) -> dict[str, tuple[int, int]]:
    out = {}
    for p in folder.rglob("*"):
        if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts:
            s = p.stat()
            out[str(p.relative_to(folder))] = (s.st_mtime_ns, s.st_size)
    return out


def running() -> set[int]:
    return {int(p.name) for p in Path("/proc").iterdir() if p.name.isdigit() and p.stat().st_uid == os.getuid()}


def clear(was: set[int]) -> None:
    """Whatever a script started, and whatever it wrote."""
    for _ in range(3):
        left = running() - was - {os.getpid()}
        for pid in left:
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if not left:
            break
        time.sleep(0.02)
    shutil.rmtree(WORK, ignore_errors=True)


def refused(why: str) -> dict:
    return {"ok": False, "why": why, "out": "", "files": [], "left_out": 0, "too_large": False}


def handle(asked: dict, _context: object = None) -> dict:
    code = asked.get("code") if isinstance(asked, dict) else None
    if not isinstance(code, str) or not code.strip() or len(code) > 400_000:
        return refused("There was no script to run.")
    was = running()
    clear(was)
    here = WORK / "chat"
    here.mkdir(parents=True)
    try:
        for f in (asked.get("files") or [])[:MOST_FILES]:
            try:
                (here / safe_name(f.get("name"))).write_bytes(base64.b64decode(f["data"], validate=True))
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
        script = WORK / "script.py"
        script.write_text(code, encoding="utf-8")
        return run(script, here)
    finally:
        clear(was)


def run(script: Path, here: Path) -> dict:
    before = stamp(here)
    said = (WORK / "said").open("w+b")
    fonts = WORK.parent / "mpl"                 # matplotlib's list of fonts: made once for a machine
    fonts.mkdir(exist_ok=True)
    p = subprocess.Popen(
        [sys.executable, "-u", "-X", "utf8", str(script)], cwd=here, stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.STDOUT, start_new_session=True,
        env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(here), "LANG": "C.UTF-8", "MPLBACKEND": "Agg", "MPLCONFIGDIR": str(fonts), "PYTHONDONTWRITEBYTECODE": "1", "PRIMNOX_FONTS": str(HERE / "fonts"),
             "PYTHONPATH": os.pathsep.join([str(HERE), *filter(None, [os.getenv("MACHINE_LIBRARIES")])])})
    late = False
    try:
        p.wait(SECONDS)
    except subprocess.TimeoutExpired:
        late = True
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    p.wait()
    said.seek(0)
    words = said.read(MOST_WORDS).decode("utf-8", "replace")
    after = stamp(here)
    made = sorted((n for n in after if after[n] != before.get(n)), key=lambda n: after[n][0])
    why = f"It took longer than {SECONDS} seconds and was stopped." if late else "The script ended with an error." if p.returncode else ""
    if sum(after[n][1] for n in made[:MOST_FILES]) > MOST_OUT:
        return {**refused(why), "out": words, "too_large": True}
    files = [{"name": safe_name(Path(n).name), "data": base64.b64encode((here / n).read_bytes()).decode()} for n in made[:MOST_FILES]]
    return {"ok": not why, "why": why, "out": words, "files": files, "left_out": len(made) - len(files), "too_large": False}
