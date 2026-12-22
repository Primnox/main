"""Lets a script on this PC talk to the installed Primnox.

The app's engine answers only a request that carries the key the app made when it started
(backend/primnox2/local_key.py), and leaves that key in the data folder for this account's own
programs. `import primnox_key` (or `from scripts import primnox_key`) and urllib sends it, to
127.0.0.1 and to the port it is for only. A backend started with `python run.py` asks for none.
"""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit


def key(url: str) -> str:
    home = Path(os.getenv("PRIMNOX2_HOME") or Path.home() / "Documents" / "Primnox2")
    at = urlsplit(url)
    try:
        saved = json.loads((home / "local-key.json").read_text(encoding="utf-8"))
        ours = at.hostname in ("127.0.0.1", "localhost", "::1") and saved["port"] == (at.port or 80)
        return str(saved["key"]) if ours else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""


class _WithKey(urllib.request.BaseHandler):
    def http_request(self, req):
        if (k := key(req.full_url)) and not req.has_header("X-primnox-key"):
            req.add_unredirected_header("X-Primnox-Key", k)
        return req


# Added to whatever this program already uses. Put in its place, it took away the engine's own handlers
# (keys dropped on a redirect, connections kept) from a program that had both.
_opener = urllib.request._opener or urllib.request.build_opener()
_opener.add_handler(_WithKey())
urllib.request.install_opener(_opener)
