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

UVICORN'S LINES TOO. It writes the whole address of every request, and what
somebody types into search is in the address: `/search?q=…` for each pause in
the typing. The path says what was asked for; what stands after the `?` is left
out, which also keeps GitHub's one-time sign-in code out of the file.
"""
from __future__ import annotations

import logging
import re
import sys

FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


class _NoQuery(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(f"{a.split('?', 1)[0]}?…" if isinstance(a, str) and a.startswith("/") and "?" in a else a
                                for a in record.args)
        return True


# A tag, a model's own bracketed token ([TOOL_CALLS]) or a fence: how a reply was built, not what it said.
_MARKUP = re.compile(r"</?[|｜]?[A-Za-z_][\w:.▁|｜-]{0,40}|\[/?[A-Z][A-Z_]{1,30}\]|```\w{0,12}")


def markup_only(text: str) -> str:
    """`text` with each word that isn't markup as a dot: '<tool name="remember">Asha' is '<tool ·="·">·'."""
    out, at = [], 0
    for m in _MARKUP.finditer(text):
        out += [re.sub(r"\w+", "·", text[at:m.start()]), m.group()]
        at = m.end()
    return "".join(out) + re.sub(r"\w+", "·", text[at:])


def hide_queries() -> None:
    """Called where the app is made, so it holds however the engine is started. Requests are said by
    the first of these loggers, sockets by the second."""
    for name in ("uvicorn.access", "uvicorn.error"):
        log = logging.getLogger(name)
        if not any(isinstance(f, _NoQuery) for f in log.filters):
            log.addFilter(_NoQuery())


def start() -> None:
    """Called by what runs the engine (run.py, pyinstaller_entry.py), not when the package is
    imported: a test or a script that imports it keeps its own logging. Twice is once."""
    own = logging.getLogger("primnox2")
    own.setLevel(logging.INFO)
    if not own.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter(FORMAT))
        own.addHandler(handler)
