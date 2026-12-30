"""PyInstaller's entry point — NOT the dev entry point (that's run.py).

run.py hands uvicorn the string "primnox2.app:app" and lets it import the
module itself at runtime. PyInstaller builds its bundle by statically
analyzing whichever script it is pointed at, and a bare string is invisible
to that analysis: primnox2_backend.spec targeting run.py directly would
produce a frozen exe containing uvicorn and nothing of primnox2 at all,
failing the instant uvicorn tried to resolve the string against an empty
bundle. Importing the app object directly here makes the whole package graph
part of THIS script's own imports, which is what static analysis can see —
and passing the object instead of the string to uvicorn.run() is otherwise
behaviourally identical (it only changes how `--reload` re-imports on a file
change, and this build never sets reload=True).

NO CONSOLE, NO STDOUT. The spec builds this with `console=False`, so Windows
gives the process no standard streams: `sys.stdout` and `sys.stderr` are
None. uvicorn's log formatter calls `sys.stdout.isatty()` while configuring
logging, so the frozen backend died before binding its port — every launch,
behind a "Waiting for the Primnox service" screen that never ended (measured
2026-09-26 on the first build with the updater). The streams are pointed at
a log file in the data folder instead, which also leaves a record of what
the backend said when a tester reports a problem.
"""
import os
import sys
from pathlib import Path

# The same folder app.py uses; it creates it too, so creating it here first is safe.
DATA = Path(os.getenv("PRIMNOX2_HOME", Path.home() / "Documents" / "Primnox2"))
# Past this, the log starts again at launch rather than growing for ever.
LOG_MAX_BYTES = 10 * 1024 * 1024


# The app is its own bridge to a ChatGPT plan (cli_bridge.py): there is no Python here to run a script with, and
# `sys.executable` is this. Until 2.0.0-alpha.5 the bridge wasn't in the build at all, so connecting one failed.
BRIDGE = "--bridge" in sys.argv[1:]
# And the program that writes down what is said in a video (primnox2/models/hearing.py says why it is one of its own).
HEAR = sys.argv[1:2] == ["--hear"]
# And the one that draws a PDF's pages (primnox2/assets/page_drawer.py).
DRAW = sys.argv[1:2] == ["--draw"]


def _give_streams_somewhere_to_go(name: str = "backend.log") -> None:
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        log = DATA / "logs" / name
        log.parent.mkdir(parents=True, exist_ok=True)
        mode = "w" if log.exists() and log.stat().st_size > LOG_MAX_BYTES else "a"
        stream = open(log, mode, encoding="utf-8", buffering=1, errors="replace")
    except OSError:
        stream = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


# A file of its own: two programs at the end of one would start it again under each other.
_give_streams_somewhere_to_go("bridge.log" if BRIDGE else "hearing.log" if HEAR else "pages.log" if DRAW else "backend.log")

if __name__ == "__main__" and BRIDGE:
    import cli_bridge  # the static analysis reads this too, which is what puts it in the build

    cli_bridge.main()
    raise SystemExit

if __name__ == "__main__" and HEAR:
    from primnox2.models import hearing

    hearing.main(sys.argv[2:])
    raise SystemExit

if __name__ == "__main__" and DRAW:
    from primnox2.assets import page_drawer

    page_drawer.main(sys.argv[2:])
    raise SystemExit

import uvicorn  # noqa: E402 — after the streams exist; its logging reads them

from primnox2.app import app  # noqa: E402

if __name__ == "__main__":
    # The shell sets PRIMNOX2_PORT: 4109, or a free port when another program
    # holds 4109 (frontend/src-tauri/src/backend.rs `choose_port`).
    # timeout_graceful_shutdown: see run.py.
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PRIMNOX2_PORT") or 4109), log_level="info",
                timeout_graceful_shutdown=3)
