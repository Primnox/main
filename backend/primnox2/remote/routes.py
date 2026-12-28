"""/remote: Settings → Account → Remote control, on this PC only.

A browser using this PC can never reach these (policy.py refuses /remote, and
the middleware in app.py refuses it again): switching remote control on, off
or renaming the PC is done at the PC.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import connector, store

router = APIRouter()


def _home() -> Path:
    from .. import paths
    return paths.root()


def _signed_in(home: Path) -> bool:
    from ..account import state
    return bool((state.load(home).get("account") or {}).get("user_id"))


def view(home: Path) -> dict:
    data = store.load(home)
    live = connector.current()
    return {
        "enabled": data["enabled"],
        "signed_in": _signed_in(home),
        "name": store.name_of(home),
        "server": connector.server_url(),
        "connection": live.view() if live else {"state": "off", "error": None, "online_since": None,
                                                "browsers_connected": 0, "browsers": []},
    }


@router.get("/remote")
def remote_view() -> dict:
    """Remote control on this PC: whether it is on, its name, whether the relay is reached, and which browsers are using it."""
    return view(_home())


@router.post("/remote/enable")
def remote_enable() -> dict:
    """Turn remote control on and connect to the relay. Refused until this PC is signed in to a Primnox account."""
    home = _home()
    if not _signed_in(home):
        raise HTTPException(400, "Sign in to your Primnox account on this PC first (Settings → Account), "
                                 "then turn on remote control.")
    store.set_enabled(home, True)
    connector.apply(home)
    return view(home)


@router.post("/remote/disable")
def remote_disable() -> dict:
    """Turn remote control off; every browser using this PC is cut off."""
    home = _home()
    store.set_enabled(home, False)
    connector.apply(home)
    return view(home)


class NameBody(BaseModel):
    name: str = ""


@router.post("/remote/name")
def remote_name(body: NameBody) -> dict:
    """Rename this PC as browsers see it (an empty name goes back to the computer's own)."""
    home = _home()
    store.set_name(home, body.name)
    connector.restart(home)
    return view(home)


class DisconnectBody(BaseModel):
    browser: str | None = None


@router.post("/remote/disconnect")
def remote_disconnect(body: DisconnectBody | None = None) -> dict:
    """Send one browser off (its `id` from `GET /remote`), or every one. Remote control stays on; each stays off until somebody at it presses Connect again."""
    home = _home()
    live = connector.current()
    if live:
        live.disconnect(body.browser if body else None)
    return view(home)
