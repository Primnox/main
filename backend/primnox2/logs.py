"""What the engine says about itself, at INFO, on the console or in `backend.log`.

Python drops an INFO line unless something asks for it, and nothing here did:
uvicorn sets up its own loggers and no others. So 79 lines written to be read
went nowhere (found 2026-12-26), among them every change of a circuit breaker,
which models/health.py calls "the lines you actually want when a turn went
somewhere surprising". Warnings came through, by Python's last resort, with no
time and no word of who said them.

ONLY PRIMNOX'S OWN LOGGERS, never the root. httpx says every address it asks
for at INFO, and the address of a search is the words searched for.

WHAT AN INFO LINE MAY SAY. `backend.log` is a plain file: outside the encrypted
database, and outside what "forget" and "delete" reach. A line names ids,
models, counts and kinds of error; never what somebody wrote, was told, looked
for or opened, and no error's own words where those can hold an address
(tests/test_logs.py).
"""
from __future__ import annotations

import logging
import sys

FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def start() -> None:
    """Called by what runs the engine (run.py, pyinstaller_entry.py), not when the package is
    imported: a test or a script that imports it keeps its own logging. Twice is once."""
    own = logging.getLogger("primnox2")
    own.setLevel(logging.INFO)
    if not own.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter(FORMAT))
        own.addHandler(handler)
