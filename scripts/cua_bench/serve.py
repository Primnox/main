"""The real Primnox backend, started for a benchmark run.

    python -m cua_bench.serve --port 4119 --home <dir> [--settings-from <primnox.db>]

This is `primnox2.app:app` under uvicorn, which is what `backend/run.py`
starts: the same scheduler, chat loop, prompt, tool narrowing, permission
broker and event stream a person's turn goes through. Three things differ,
all of them about keeping a benchmark away from the person's own data:

  * A throwaway PRIMNOX2_HOME, so benchmark chats never land in their history
    or teach their memory anything. The `settings` rows are copied from their
    real database (read-only), so the model profile, routing, privacy mirror
    and auto-approve level are the ones they actually run with. API keys live
    in the OS keyring, not in settings, and are not copied.
  * OmniRoute autostart is off. The copied settings may name it, and a
    benchmark has no business leaving a gateway process running.
  * The benchmark's safety guards run inside the tool dispatch, before a tool
    handler does, so Discord stays read-only and Spotify's account untouched
    even though the model is driving through the real turn loop. The harness
    sets which guard applies with POST /bench/guard.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

# Module scope, not inside main(): with postponed annotations FastAPI resolves
# `request: Request` from the module's globals, and a local import made every
# /bench route read `request` as a required query parameter (422).
from fastapi import Request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))
sys.path.insert(0, str(HERE.parent))


def _copy_settings(source: Path, home: Path) -> list[str]:
    from primnox2 import paths
    from primnox2.storage import db

    paths.configure(home)
    db.configure(home / "primnox.db")
    db.init()
    if not source.exists():
        return []
    reader = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        rows = reader.execute("SELECT key, value, updated_at FROM settings").fetchall()
    finally:
        reader.close()
    with db.tx() as c:
        for key, value, updated in rows:
            c.execute("INSERT INTO settings (key,value,updated_at) VALUES (?,?,?)"
                      " ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value, updated))
        c.execute("INSERT INTO settings (key,value,updated_at) VALUES ('provider.omniroute_autostart','\"off\"',0)"
                  " ON CONFLICT(key) DO UPDATE SET value=excluded.value")
    return [r[0] for r in rows]


def main() -> int:
    parser = argparse.ArgumentParser(prog="cua_bench.serve")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--home", required=True)
    parser.add_argument("--settings-from", default=str(Path.home() / "Documents" / "Primnox2" / "primnox.db"))
    args = parser.parse_args()

    home = Path(args.home)
    home.mkdir(parents=True, exist_ok=True)
    os.environ["PRIMNOX2_HOME"] = str(home)
    copied = _copy_settings(Path(args.settings_from), home)
    print(f"[bench] settings copied from {args.settings_from}: {len(copied)} keys", flush=True)

    import uvicorn

    from primnox2 import app as app_module
    from primnox2.computer import session as sessions
    from primnox2.tools import runtime

    from cua_bench import realapps

    state: dict = {"guard": None}
    original = runtime.execute

    def guarded_execute(name, arguments, ctx):
        guard = state["guard"]
        refusal = realapps.check_guard(guard, name, arguments or {}, ctx.conversation_id) if guard else None
        if not refusal:
            return original(name, arguments, ctx)
        summary = f"blocked: {refusal}"
        if ctx.conversation_id:
            app_module.bus.emit("tool.call", {"job_id": ctx.job_id, "name": name, "arguments": arguments},
                                conversation_id=ctx.conversation_id, turn_id=ctx.turn_id)
            app_module.bus.emit("tool.result", {"job_id": ctx.job_id, "name": name, "status": "error",
                                                "summary": summary},
                                conversation_id=ctx.conversation_id, turn_id=ctx.turn_id)
        return {"type": "tool_result", "tool": name, "status": "error", "summary": summary,
                "output": f"The benchmark's safety guard blocked this: {refusal}. Do not try it again."}

    runtime.execute = guarded_execute

    @app_module.app.post("/bench/guard")
    async def set_guard(request: Request) -> dict:
        body = json.loads((await request.body()) or b"{}")
        name = body.get("guard") or None
        state["guard"] = getattr(realapps, name) if name else None
        return {"guard": name}

    @app_module.app.post("/bench/release")
    async def release(request: Request) -> dict:
        body = json.loads((await request.body()) or b"{}")
        closed = 0
        while True:
            active = sessions.current(body.get("conversation_id"))
            if not active:
                break
            active.close("benchmark finished")
            closed += 1
        return {"closed": closed}

    uvicorn.run(app_module.app, host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
