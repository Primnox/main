"""Talks to a running Primnox backend the way the app does — over HTTP.

Everything is observed from outside: a turn is created, its trace is watched,
permission prompts and ask_user questions are answered by a simulated user,
and the reply is read back from history. Nothing is imported from the backend,
so the harness grades the build that is actually installed, not the source
tree next to it.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import primnox_key  # noqa: F401,E402  - sends the app's key to it

TERMINAL = ("completed", "failed", "cancelled")


class Backend:
    def __init__(self, base: str = "http://127.0.0.1:4109", timeout: float = 30.0) -> None:
        self.base = base.rstrip("/")
        self.timeout = timeout

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, method=method, data=data,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {exc.read()[:300]!r}") from None
        return json.loads(raw) if raw else {}

    def alive(self) -> bool:
        try:
            return bool(self.call("GET", "/health").get("ok"))
        except Exception:
            return False

    def new_conversation(self, title: str) -> str:
        return self.call("POST", "/conversations", {"title": title})["id"]

    def archive(self, conversation_id: str) -> None:
        # Archived, not deleted: the run stays inspectable, and out of the chat list.
        try:
            self.call("PATCH", f"/conversations/{conversation_id}", {"archived": True})
        except Exception:
            pass


@dataclass
class Turn:
    text: str
    turn_id: str = ""
    status: str = ""
    reply: str = ""
    error: dict | None = None
    events: list[dict] = field(default_factory=list)
    seconds: float = 0.0

    def kinds(self, kind: str) -> list[dict]:
        return [e.get("payload") or {} for e in self.events if e.get("kind") == kind]

    @property
    def tool_calls(self) -> list[dict]:
        return self.kinds("tool.call")

    @property
    def scrubbed(self) -> list[dict]:
        out = []
        for p in self.kinds("privacy.scrub"):
            out.extend(p.get("mapping") or [])
        return out


# Decides a pending prompt: returns the choice / option id to send.
PermissionPolicy = Callable[[dict], str]
QuestionPolicy = Callable[[dict], str]


def deny_all(_: dict) -> str:
    return "deny"


def first_option(question: dict) -> str:
    options = question.get("options") or []
    return options[0]["id"] if options else ""


def run_turn(backend: Backend, conversation_id: str, text: str, *,
             on_permission: PermissionPolicy = deny_all,
             on_question: QuestionPolicy = first_option,
             timeout_s: float | None = None, model_profile: str | None = None) -> Turn:
    """Send one message and see it through, answering whatever it asks.

    PRIMNOX_HARNESS_TURN_TIMEOUT raises the per-turn limit for slow routes — a
    local 7B model on CPU spends minutes per step with the tool catalogue in
    its prompt."""
    import os
    if timeout_s is None:
        timeout_s = float(os.getenv("PRIMNOX_HARNESS_TURN_TIMEOUT") or 240)
    turn = Turn(text=text)
    body: dict = {"text": text}
    if model_profile:
        body["model_profile"] = model_profile
    started = time.time()
    turn.turn_id = backend.call("POST", f"/conversations/{conversation_id}/turns", body)["turn_id"]
    backend.call("POST", f"/turns/{turn.turn_id}/trace")

    answered: set[str] = set()
    while time.time() - started < timeout_s:
        time.sleep(1.0)
        try:
            trace = backend.call("GET", f"/turns/{turn.turn_id}/trace")
        except RuntimeError:
            continue
        entries = trace.get("entries") or []
        turn.events = [e for e in entries if e.get("category") == "event"]
        resolved = {(e.get("payload") or {}).get("job_id") for e in turn.events
                    if e.get("kind") in ("permission.resolved", "question.answered")}
        for e in turn.events:
            p = e.get("payload") or {}
            job = p.get("job_id")
            if not job or job in answered or job in resolved or p.get("auto"):
                continue
            if e.get("kind") == "permission.request":
                choice = on_permission(p)
            elif e.get("kind") == "question.asked":
                choice = on_question(p)
            else:
                continue
            answered.add(job)
            try:
                backend.call("POST", f"/permissions/{job}", {"choice": choice})
            except RuntimeError:
                pass
        if not trace.get("live"):
            break

    turn.seconds = round(time.time() - started, 1)
    history = backend.call("GET", f"/conversations/{conversation_id}/history")
    row = next((t for t in history.get("turns", []) if t.get("turn_id") == turn.turn_id), {})
    turn.status = row.get("status") or "timeout"
    turn.reply = ((row.get("assistant_message") or {}).get("text") or "").strip()
    turn.error = row.get("error")
    return turn
