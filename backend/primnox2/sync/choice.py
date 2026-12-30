"""Who said yes to having their chats and memory on the web too, on this PC.

sync.json in the data folder, like remote.json: the thread is started before anybody has opened a screen, and with the vault
locked there is no database to ask. By person, not by PC: the next one to sign in here has said nothing yet. No answer is an
answer of its own ("asked": False), and nothing leaves until there is a yes: these are people's private chats.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

log = logging.getLogger("primnox2.sync")

_lock = threading.RLock()


def _path(home: Path) -> Path:
    return Path(home) / "sync.json"


def _load(home: Path) -> "dict[str, bool]":
    try:
        data = json.loads(_path(home).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as exc:                        # noqa: BLE001 - damaged means nobody said yes, not a crash at start-up
        log.warning("sync.json couldn't be read (%s); nothing is sent to the web", type(exc).__name__)
        return {}
    people = data.get("people") if isinstance(data, dict) else None
    return {k: v for k, v in people.items() if isinstance(v, bool)} if isinstance(people, dict) else {}


def of(home: Path, user_id: "str | None") -> "bool | None":
    """True, False, or None: not asked yet."""
    with _lock:
        return _load(home).get(user_id) if user_id else None


def put(home: Path, user_id: str, on: bool) -> None:
    with _lock:
        people = {**_load(home), user_id: bool(on)}
        path = _path(home)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"people": people}, indent=2), encoding="utf-8")
        os.replace(tmp, path)
