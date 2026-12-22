"""HTTP for speaking instead of typing: how far the one download is. What was
said goes to the screen it was said on (`POST /lessons/{id}/hear`), which knows
the words to listen for."""
from __future__ import annotations

from fastapi import APIRouter

from . import hearing

router = APIRouter()


@router.get("/voice")
def voice_status() -> dict:
    """Whether speech recognition is on this computer, and how much of it has arrived."""
    return hearing.status()


@router.post("/voice/prepare")
def voice_prepare() -> dict:
    """Download it if it isn't here yet, and start it. Returns at once."""
    return hearing.prepare()
