"""What remote control keeps: whether it is on, and the name this PC goes by.

remote.json in the data folder. There is nothing secret to keep: a browser is
let in because it is signed in to the same Primnox account (the relay checks
that), and each link makes its own keys (crypto.py). Switching remote control
off here is what keeps every browser out, whatever account it is signed in to.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import threading
from pathlib import Path

log = logging.getLogger("primnox2.remote")

NAME_MAX = 60

_lock = threading.RLock()


def _path(home: Path) -> Path:
    return Path(home) / "remote.json"


def default_name() -> str:
    node = (platform.node() or "").strip()
    return (node or f"{platform.system() or 'This'} PC")[:NAME_MAX]


def load(home: Path) -> dict:
    with _lock:
        try:
            data = json.loads(_path(home).read_text(encoding="utf-8"))
        except FileNotFoundError:
            data = {}
        except Exception as exc:                        # noqa: BLE001
            # A damaged file means off, not a crash at start-up.
            log.warning("remote.json couldn't be read (%s); remote control is off", type(exc).__name__)
            data = {}
        if not isinstance(data, dict):
            data = {}
        name = data.get("name")
        return {
            "enabled": data.get("enabled") is True,
            "name": name[:NAME_MAX] if isinstance(name, str) and name.strip() else None,
        }


def _write(home: Path, data: dict) -> None:
    path = _path(home)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def update(home: Path, change) -> dict:
    with _lock:
        data = load(home)
        change(data)
        _write(home, data)
        return data


def name_of(home: Path) -> str:
    return load(home)["name"] or default_name()


def set_enabled(home: Path, on: bool) -> dict:
    def go(d: dict) -> None:
        d["enabled"] = bool(on)
    return update(home, go)


def clean_name(name: str) -> str:
    return " ".join("".join(c for c in (name or "") if c.isprintable()).split())[:NAME_MAX]


def set_name(home: Path, name: str) -> dict:
    clean = clean_name(name)

    def go(d: dict) -> None:
        d["name"] = clean or None
    return update(home, go)
