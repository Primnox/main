"""Runs what a model wrote to make a file, for one chat in Primnox Web, and gives back what it made.

A machine of its own on AWS Lambda MicroVMs (README.md): started for one chat, reached only with a token that Primnox's server hands
to that person's browser, and thrown away. The browser talks to it directly, so what goes in and what comes out never passes Primnox's
server.

The code is a stranger's. It runs as nobody in particular, with no network whatever (these machines have the internet unless somebody
takes it away), with nothing of this program's in reach, and for a limited time. There is nothing here to steal either: the machine has
no AWS role, no key and no other chat.

One WebSocket, /run. In: {"code", "files": [{"name", "data"}]}. Out, in this order: {"out"} as it prints, {"file"} with its pieces, {"done"}.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import signal
import sys
import time
from pathlib import Path

from aiohttp import WSMsgType, web

WORK = Path(os.getenv("MACHINE_WORK", "/work"))
PORT = int(os.getenv("MACHINE_PORT", "8080"))
MAKER = 1000                        # the user it runs as (Dockerfile)
SECONDS = 120
MOST_IN = 40 * 1024 * 1024
MOST_OUT = 40 * 1024 * 1024
MOST_FILES = 20
MOST_WORDS = 60_000                 # of what it prints
PIECE = 256 * 1024
# A network of its own with nothing in it, its own list of programs, no way to become anybody else, and limits on what it can take.
WALLS = ["unshare", "--net", "--pid", "--mount-proc", "--ipc", "--uts", "--fork", "--kill-child",
         "setpriv", f"--reuid={MAKER}", f"--regid={MAKER}", "--clear-groups", "--no-new-privs", "--inh-caps=-all", "--bounding-set=-all",
         "prlimit", "--nproc=256", f"--fsize={200 * 1024 * 1024}", "--core=0", "--nofile=1024"]


def safe_name(name: object) -> str:
    """A file's name and nothing else: no folder, no way out of this one."""
    said = "".join(ch for ch in str(name or "") if ch.isprintable() and ch not in '/\\:*?"<>|').strip(" .")[:120]
    return said or "file"


def stamp(folder: Path) -> dict[str, tuple[int, int]]:
    out = {}
    for p in folder.rglob("*"):
        if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts:
            s = p.stat()
            out[str(p.relative_to(folder))] = (s.st_mtime_ns, s.st_size)
    return out


async def run(ws: web.WebSocketResponse, asked: dict) -> None:
    code = asked.get("code")
    if not isinstance(code, str) or not code.strip() or len(code) > 400_000:
        await ws.send_json({"done": {"ok": False, "why": "There was no script to run."}})
        return
    here = WORK / "chat"
    here.mkdir(parents=True, exist_ok=True)
    total = 0
    for f in (asked.get("files") or [])[:MOST_FILES]:
        try:
            data = base64.b64decode(f["data"], validate=True)
        except (KeyError, TypeError, ValueError):
            continue
        total += len(data)
        if total > MOST_IN:
            await ws.send_json({"done": {"ok": False, "why": "The files are too large together."}})
            return
        (here / safe_name(f.get("name"))).write_bytes(data)
    script = WORK / "script.py"
    script.write_text(code, encoding="utf-8")
    for p in (here, *here.rglob("*")):
        if not p.is_symlink():
            os.chown(p, MAKER, MAKER)
    before = stamp(here)
    began = time.monotonic()
    p = await asyncio.create_subprocess_exec(
        *WALLS, sys.executable, "-u", "-X", "utf8", str(script), cwd=here, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        start_new_session=True, env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(here), "LANG": "C.UTF-8", "MPLBACKEND": "Agg", "PYTHONPATH": str(Path(__file__).parent / "lib"),
                                     "PYTHONDONTWRITEBYTECODE": "1", "MPLCONFIGDIR": os.getenv("MPLCONFIGDIR", "/tmp")})

    async def words() -> None:
        left = MOST_WORDS
        while piece := await p.stdout.read(4096):
            if left > 0:
                await ws.send_json({"out": piece.decode("utf-8", "replace")[:left]})
            left -= len(piece)
    late = False
    try:
        await asyncio.wait_for(asyncio.gather(words(), p.wait()), SECONDS)
    except asyncio.TimeoutError:
        late = True
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await p.wait()
    after = stamp(here)
    made = sorted((n for n in after if after[n] != before.get(n)), key=lambda n: after[n][0])
    sent, size, left_out = 0, 0, 0
    for n in made:
        size += after[n][1]
        if sent >= MOST_FILES or size > MOST_OUT:
            left_out += 1
            continue
        path = here / n
        data = path.read_bytes() if not path.is_symlink() else b""
        await ws.send_json({"file": {"name": safe_name(path.name), "size": len(data)}})
        for i in range(0, len(data), PIECE):
            await ws.send_json({"piece": base64.b64encode(data[i:i + PIECE]).decode()})
        sent += 1
    why = f"It took longer than {SECONDS} seconds and was stopped." if late else "The script ended with an error." if p.returncode else ""
    await ws.send_json({"done": {"ok": not why, "why": why, "files": sent, "left_out": left_out, "seconds": round(time.monotonic() - began, 2)}})


busy = asyncio.Lock()


async def talk(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse(max_msg_size=MOST_IN * 2, heartbeat=20)
    await ws.prepare(request)
    async for m in ws:
        if m.type != WSMsgType.TEXT:
            break
        try:
            asked = json.loads(m.data)
        except ValueError:
            break
        async with busy:
            await run(ws, asked if isinstance(asked, dict) else {})
    return ws


async def ready(_request: web.Request) -> web.Response:
    """Asked by Lambda before it takes the picture every machine starts from."""
    return web.Response(text="ready")


def main() -> None:
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    os.chmod(WORK, 0o755)
    app = web.Application()
    app.add_routes([web.get("/run", talk), web.post("/aws/lambda-microvms/runtime/v1/ready", ready), web.get("/aws/lambda-microvms/runtime/v1/ready", ready)])
    web.run_app(app, host="0.0.0.0", port=PORT, print=None)


if __name__ == "__main__":
    main()
