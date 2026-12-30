"""/sync: whether this PC's chats and memory are on Primnox Web too, on this PC only.

A browser using this PC can't reach these (remote/policy.py): what leaves the PC is decided at the PC.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import choice, server, state, worker

router = APIRouter()


def _home() -> Path:
    from .. import paths
    return paths.root()


def _who(home: Path) -> str:
    user = worker.signed_in(home)
    if user is None:
        raise HTTPException(400, "Sign in to your Primnox account on this PC first, in Settings, under Account.")
    return user


def view(home: Path) -> dict:
    user = worker.signed_in(home)
    on = choice.of(home, user)
    live = worker.current()
    out = {"signed_in": user is not None, "asked": on is not None, "on": bool(on), "state": "off", "left": 0, "last": None, "going": 0,
           "counts": {"chats": 0, "facts": 0, "here": 0, "large": 0}}
    if on and live is not None and live.user_id == user:
        out |= {"state": live.state, "left": live.left, "last": live.last, "going": live.going}
        try:
            out["counts"] = state.counts(user)
        except Exception:                           # noqa: BLE001 - locked, and the state says so
            pass
    return out


@router.get("/sync")
def sync_view() -> dict:
    """The same chats and memory on this PC and on Primnox Web: whether it is on, how far it is, and how much is there."""
    return view(_home())


@router.post("/sync/on")
def sync_on() -> dict:
    """Keep chats and memory the same on this PC and on Primnox Web, from now on."""
    home = _home()
    choice.put(home, _who(home), True)
    worker.apply(home)
    return view(home)


@router.post("/sync/off")
def sync_off() -> dict:
    """Keep them on this PC only, from now on. What is on the web stays there."""
    home = _home()
    choice.put(home, _who(home), False)
    worker.apply(home)
    return view(home)


@router.post("/sync/now")
def sync_now() -> dict:
    """Look now. The window asks for it when it comes to the front."""
    live = worker.current()
    if live is not None:
        live.poke()
    return view(_home())


class Words(BaseModel):
    words: str = ""


@router.post("/sync/unlock")
def sync_unlock(body: Words) -> dict:
    """Open the account's store with the passphrase that was set on Primnox Web, or with its 24 recovery words."""
    live = worker.current()
    if live is None:
        raise HTTPException(400, "Turn on having your chats on the web too first.")
    try:
        right = live.unlock(body.words.strip())
    except server.Refused:
        raise HTTPException(503, "Primnox Web can't be reached right now. Check the internet connection, then try again.")
    if not right:
        raise HTTPException(400, "That isn't the passphrase of your chats on Primnox Web, nor their 24 recovery words. Check it, then try again.")
    return view(_home())


class Gone(BaseModel):
    here_too: bool


@router.post("/sync/gone")
def sync_gone(body: Gone) -> dict:
    """Many chats were deleted on the web at once: delete them here too, or keep them and put them back there."""
    live = worker.current()
    if live is not None:
        live.about_the_gone(body.here_too)
    return view(_home())
