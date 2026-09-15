"""The real Primnox backend, started for a benchmark run.

    python -m cua_bench.serve --port 4119 --home <dir> [--settings-from <primnox.db>]

This is `primnox2.app:app` under uvicorn, which is what `backend/run.py`
starts: the same scheduler, chat loop, prompt, tool narrowing, permission
broker and event stream a person's turn goes through. Two things differ,
both about keeping a benchmark away from the person's own data:

  * A throwaway PRIMNOX2_HOME, so benchmark chats never land in their history
    or teach their memory anything. The `settings` rows are copied from their
    real database (read-only), so the model profile, routing, privacy mirror
    and auto-approve level are the ones they actually run with. API keys live
    in the OS keyring, not in settings, and are not copied.
  * OmniRoute autostart is off. The copied settings may name it, and a
    benchmark has no business leaving a gateway process running.

The benchmark's safety guards (Discord read-only, no Spotify account changes)
are the app's own: POST /benchmark/guard, enforced in the tool runtime for
one conversation at a time. The same routes serve a run started from Settings.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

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

    uvicorn.run(app_module.app, host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
