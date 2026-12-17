"""Jev decides, another model does the work.

Jev (~typesafe/jev-latest, TypeSafe, through OpenRouter) is a decision model. It
writes nothing: it is sent a state with typed questions and answers with
numbers, choices or a box on a picture (POST /decisions). So a person who picks
it is asking for two things, and this module is both:

  1. A message is read once, before the turn: how hard is it, and does it need
     this computer's apps and files? That picks ONE model for the whole turn.
     Jev Router (typesafe/jev-router) is a different thing: OpenRouter picks a
     model per request, so a twenty-step job can change model in the middle.
     Measured 2026-12-17, a Downloads tidy through it died on an empty reply
     after four tools.
  2. Eyes for computer use. The chat models here are sent text only, so a window
     with no accessibility tree could be captured and never seen by them. Jev
     takes the picture and answers "where is it" and "is it so"
     (tools/jev_eyes.py).

Asking never fails a turn. Late, down or odd answers mean "nobody decided", and
the chat keeps the level it had.

WHAT LEAVES THE DEVICE. Text goes through the same Privacy Mirror as a chat
message (gateway._scrub_outbound). A picture cannot, so the tools that send one
ask the person first.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import time
import urllib.request
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from urllib.parse import urlsplit

log = logging.getLogger("primnox2.jev")

HOST = "openrouter.ai"
# OpenRouter's own name for the newest Jev (1.14 on 2026-12-17), asked for by the
# owner over a fixed version. 1.13 can be chosen too, but it can't say where
# something is in a picture: it answers 400 to every shape of a `box` question.
JEV = "~typesafe/jev-latest"
ROUTER = "typesafe/jev-router"

# Each level's model, then the ones OpenRouter moves to by itself when it is
# busy or down. The web app's list (web/client/src/model/jev.ts), so a chat is
# answered alike in both. $ per million in/out, 2026-12-17.
WRITERS = {
    "easy": ("anthropic/claude-haiku-5.5", "openai/gpt-6-luna"),                # 0.10/0.50 both
    "hard": ("openai/gpt-6.1-terra", "google/gemini-3.8-flash",                 # 1/5
             "anthropic/claude-haiku-5.5"),
}

# How long a message waits for Jev before going without it, and a picture.
DECIDE_S = 2.5
LOOK_S = 20.0
# A chat moves up on a clear "hard" and down only on a clear "simple", so
# follow-ups keep their model and its prompt cache.
UP, DOWN = 1.4, 0.7
SCREEN = 0.6
_MESSAGE_CHARS = 6000
_EARLIER_CHARS = 800


@dataclass(frozen=True)
class Decision:
    level: float        # 0 simple, 1 ordinary, 2 hard
    screen: float       # chance it needs this computer's apps, windows or files


@dataclass(frozen=True)
class Turn:
    """What was settled for the turn running on this thread."""
    level: str = "easy"
    screen: bool = False


_turn: ContextVar[Turn] = ContextVar("primnox_jev_turn", default=Turn())
# The level each chat was last given. Memory only: after a restart a chat starts
# again from what Jev says about its next message.
_last: "OrderedDict[str, str]" = OrderedDict()
_LAST_MAX = 500


def is_jev(base_url: str, model: str) -> bool:
    """Whether this saved model is the decision model, which cannot chat."""
    name = (model or "").strip().lower().lstrip("~")
    if not name.startswith("typesafe/jev-") or name == ROUTER:
        return False
    host = (urlsplit(base_url or "").hostname or "").lower()
    return host == HOST or host.endswith("." + HOST)


def writer(base_url: str, model: str) -> "tuple[str, list[str]]":
    """(the model to send a chat to, its backups): `model` itself with none, or
    the ones standing in for Jev at this turn's level."""
    if not is_jev(base_url, model):
        return model, []
    from . import spend
    # Terra costs ten times the easy model. One reply of four steps came to $0.055
    # and was a surprise, so it is the person's to turn on (Settings › Models).
    chosen = WRITERS[_turn.get().level if spend.strong_model() else "easy"]
    return chosen[0], list(chosen)


def picked(profile: "str | None" = None) -> "tuple[str, str, str] | None":
    """(address, key, model) when the model chosen for a turn is Jev: the named
    profile if it can be used, else the active one. None for any other model."""
    if profile:
        from ..settings import models as profile_store
        row = next((r for r in profile_store.profiles() if r.get("name") == profile), None)
        key = profile_store.get_key(profile) if row else ""
        if row and key:
            base, model = str(row.get("base_url") or ""), str(row.get("model") or "")
            return (base, key, model) if is_jev(base, model) else None
    base, model = os.getenv("PRIMNOX_BASE_URL", "").strip(), os.getenv("PRIMNOX_MODEL", "").strip()
    key = os.getenv("PRIMNOX_API_KEY", "").strip()
    return (base, key, model) if key and is_jev(base, model) else None


def needs_screen() -> bool:
    return _turn.get().screen


def use(settled: Turn) -> None:
    """Settle the turn already opened by `turn()` on this thread."""
    _turn.set(settled)


@contextmanager
def turn(settled: "Turn | None"):
    token = _turn.set(settled or Turn())
    try:
        yield
    finally:
        _turn.reset(token)


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    head = int(limit * 0.7)
    return f"{text[:head]}\n[…]\n{text[-(limit - head):]}"


def ask(base_url: str, api_key: str, state, questions: dict, *, model: str = JEV,
        timeout: float = DECIDE_S) -> "dict | None":
    """Jev's answers by question name, or None. Never raises."""
    from . import gateway
    body = json.dumps({"model": model, "state": state, "questions": questions}).encode()
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/decisions", data=body, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": gateway.USER_AGENT,
                 "Authorization": f"Bearer {api_key}"})
    started = time.monotonic()
    from . import spend
    try:
        spend.check()
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            said = json.loads(resp.read(2_000_000))
        answers = said.get("answers")
        spend.record((said.get("usage") or {}).get("cost"))
    except Exception as exc:                                  # noqa: BLE001
        said = ""
        if hasattr(exc, "read"):
            try:
                said = exc.read(400).decode("utf-8", "replace")
            except Exception:                                 # noqa: BLE001
                pass
        log.warning("Jev did not answer in %.1fs: %s %s", time.monotonic() - started, exc, said)
        return None
    log.info("Jev answered in %.1fs", time.monotonic() - started)
    return answers if isinstance(answers, dict) else None


def _number(answers: "dict | None", name: str, field: str, top: float) -> "float | None":
    value = ((answers or {}).get(name) or {}).get(field)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= top:
        return None
    return float(value)


_QUESTIONS = {
    "level": {
        "type": "score",
        "instructions": "How demanding is it to do what `message` asks well? Judge a short "
                        "follow-up by what it asks for, given `earlier_in_this_chat`.",
        "criteria": [
            "Small talk, a simple fact, a short rewrite or translation, a quick clarification",
            "An ordinary question, explanation, summary, email or small piece of code",
            "Careful multi-step reasoning, real debugging or design, a complete app or long "
            "document, or a job of several steps on the person's computer",
        ],
    },
    "screen": {
        "type": "noul",
        "instructions": "Does doing what `message` asks need the person's own computer: opening or "
                        "operating an app or window, or finding, moving or changing their files?",
        "criteria": {
            "true": "It asks for something to be done in an app, a window, a browser or a folder "
                    "on their computer, or it agrees to such an offer in `earlier_in_this_chat`.",
            "false": "It can be answered in words, or by making something new, without touching "
                     "their apps or files.",
        },
    },
}


def decide(base_url: str, api_key: str, text: str, earlier: "list[dict]",
           *, model: str = JEV) -> "Decision | None":
    """What Jev says about a message, its text scrubbed like a chat message."""
    from . import gateway
    recent = earlier[-4:]
    parts = [_clip(text, _MESSAGE_CHARS)] + [_clip(m.get("content") or "", _EARLIER_CHARS) for m in recent]
    # The first message is a system one because the mirror leaves that one
    # alone and appends its own note there; what follows is what is scrubbed.
    _, sent = gateway._scrub_outbound([{"role": "system", "content": "-"}]
                                      + [{"role": "user", "content": p} for p in parts])
    clean = [m["content"] for m in sent[1:]]
    answers = ask(base_url, api_key, {
        "message": clean[0],
        "earlier_in_this_chat": [
            {"from": "person" if m.get("role") == "user" else "assistant", "text": t}
            for m, t in zip(recent, clean[1:])],
    }, _QUESTIONS, model=model)
    level, screen = _number(answers, "level", "score", 2), _number(answers, "screen", "noul", 1)
    return None if level is None or screen is None else Decision(level, screen)


def settle(decision: "Decision | None", conversation_id: "str | None", *, controlling: bool = False) -> Turn:
    """The turn's model level. `controlling`: a window is already being worked in,
    so a "yes" or "go on" is part of that job and doesn't move it to another model.

    Needing the screen is not by itself hard. Measured 2026-12-17, one run each on
    the same six-action job in a window, all correct: Haiku 5.5 25 s and $0.008,
    GPT-6.1 Terra 61 s and $0.014, Gemini 3.8 Flash 59 s and $0.033. Asking for
    less reasoning did not make Terra quicker.
    """
    was = _last.get(conversation_id or "", "easy")
    if decision is None:
        level, screen = was, False
    else:
        screen = decision.screen >= SCREEN
        level = "hard" if decision.level >= UP else was if controlling or decision.level > DOWN else "easy"
    if conversation_id:
        _last[conversation_id] = level
        _last.move_to_end(conversation_id)
        while len(_last) > _LAST_MAX:
            _last.popitem(last=False)
    return Turn(level, screen)


# ── Eyes ─────────────────────────────────────────────────────────────────────
def connection() -> "tuple[str, str] | None":
    """(address, key) of the OpenRouter profile, when Jev is reachable with it.

    Any OpenRouter profile with a key will do, the active one first: someone who
    chats with a local model has not asked for pictures to go anywhere, so with
    a local model active this is None however many profiles are saved.
    """
    from ..settings import models as profile_store
    from . import gateway
    try:
        provider, _ = gateway.active_provider()
        if provider.is_local:
            return None
        rows = profile_store.profiles()
        active = profile_store.active_name()
    except Exception as exc:                                  # noqa: BLE001
        log.debug("no OpenRouter profile to look with (%s)", exc)
        return None
    for row in sorted(rows, key=lambda r: r.get("name") != active):
        base = str(row.get("base_url") or "")
        if (urlsplit(base).hostname or "").lower() == HOST:
            key = profile_store.get_key(row["name"])
            if key:
                return base, key
    return None


def _picture(png: bytes) -> dict:
    return {"type": "image_url",
            "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode("ascii")}}


def find(at: "tuple[str, str]", png: bytes, what: str) -> "tuple[float, dict] | None":
    """(chance it is there, its box as fractions of the picture), or None.

    Both are asked, because a box question always answers with a box: pointing
    at something that isn't in the picture still names a place to click.
    """
    answers = ask(*at, ["A screenshot of one window of a computer program.", _picture(png)], {
        "there": {"type": "noul", "instructions": f"This can be seen in the screenshot: {what}"},
        "where": {"type": "box", "instructions": f"In the screenshot: {what}"},
    }, timeout=LOOK_S)
    there = _number(answers, "there", "noul", 1)
    box = ((answers or {}).get("where") or {}).get("box")
    if there is None or not isinstance(box, dict):
        return None
    sides = [box.get(k) for k in ("left", "top", "right", "bottom")]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and -0.01 <= v <= 1.01 for v in sides):
        return None
    left, top, right, bottom = (max(0.0, min(1.0, float(v))) for v in sides)
    if right <= left or bottom <= top:
        return None
    return there, {"left": left, "top": top, "right": right, "bottom": bottom}


def check(at: "tuple[str, str]", png: bytes, statement: str) -> "float | None":
    """The chance that `statement` is true of the picture."""
    answers = ask(*at, ["A screenshot of one window of a computer program.", _picture(png)],
                  {"so": {"type": "noul", "instructions": f"In the screenshot: {statement}"}}, timeout=LOOK_S)
    return _number(answers, "so", "noul", 1)
