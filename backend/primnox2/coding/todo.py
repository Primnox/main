"""What is still open on a Code session's task list, kept until somebody settles it.

A model writes a list of steps (code_plan) and then loses it, in one of three ways: it finishes with items
still open and says "Done."; it sends a shorter list and an item is simply not on it; or the next request
begins and the old list is gone. "If a to-do is made, let that to-do not fall out … let the model decide
what stays and what doesn't" (the owner, 2026-12-23). So an item leaves the list in two ways only, both said
by the model: done, "- [x]", or dropped, "- [-]", with why. Anything else stays, is handed back to the model
at the end of the request (kernel/scheduler.py) and at the start of the next one (`prompt`), and shows under
the reply.

Kept in the app's own data, by session, like the goal."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from .. import paths

MAX_KEPT = 20
OPEN = ("todo", "active")
_lock = threading.RLock()


def _file() -> Path:
    return paths.root() / "code_todo.json"


def _load() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


_SMALL = frozenset("a an the and or to for of in on at it its them this that with is are be again also then now".split())


_WHY = re.compile(r"\s*(\([^()]*\)?\s*$|(\s[-–—]\s|:\s|,\s*(because|since|as)\s).*$)", re.S)


def _words(text: str) -> set[str]:
    """The words that tell one step from another, without their endings: tests, testing, test."""
    return {re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w
            for w in re.findall(r"\w+", text.lower()) if w not in _SMALL}


def same(a: str, b: str) -> bool:
    """Whether two steps are one, said again: "Run the tests", "Run the test suite". Models reword a list as
    they go, and a step kept beside its own new wording is a list nobody believes. By whole words: by letters,
    "Write the docs" was "Write the tests"."""
    # Without the why it was dropped with, or the note beside it: "Translate it (you only sell in Panjim)" was a
    # new step, and "Translate it" stayed open beside it.
    a, b = (_WHY.sub("", t).strip() or t for t in (a, b))
    x, y = _words(a), _words(b)
    if not x or not y:
        return a.strip() == b.strip()
    few, many = sorted((x, y), key=len)
    return x == y or (len(few) >= 2 and (few <= many or len(x & y) / len(x | y) >= 0.6))


def still_open(conversation_id: "str | None") -> list[str]:
    with _lock:
        kept = _load().get(conversation_id or "")
    return [str(t) for t in kept][:MAX_KEPT] if isinstance(kept, list) else []


def clear(conversation_id: str) -> None:
    with _lock:
        data = _load()
        if data.pop(conversation_id, None) is not None:
            _save(data)


def take(conversation_id: str, steps: list[dict]) -> "tuple[list[dict], list[str]]":
    """The list as it now stands, and what was open before and is not on the one just sent: put back at its
    end, since it was neither done nor dropped."""
    with _lock:
        lost = [t for t in still_open(conversation_id) if not any(same(t, s["text"]) for s in steps)]
        whole = steps + [{"text": t, "status": "todo"} for t in lost]
        data = _load()
        now = [s["text"] for s in whole if s["status"] in OPEN][:MAX_KEPT]
        if now:
            data[conversation_id] = now
        else:
            data.pop(conversation_id, None)
        _save(data)
    return whole, lost


def _lines(items: list[str]) -> str:
    return "\n".join(f"- [ ] {t}" for t in items)


HOW = ('You decide what happens to each: do it now; or, if it is done, mark it "- [x]"; or, if it is not needed after all, '
       'mark it "- [-]" and add why in a few words; or, if it has to wait, leave it "- [ ]" and tell the user what it waits for.')


def at_the_end(items: list[str]) -> str:
    """Said when a request is about to end with these open."""
    return (f"[check] {len(items)} {'step is' if len(items) == 1 else 'steps are'} still open on your task list:\n"
            f"{_lines(items)}\n\n{HOW} Update the list with code_plan, then finish.")


def prompt(conversation_id: "str | None") -> str:
    """Said at the start of every request, while anything is open."""
    items = still_open(conversation_id)
    if not items:
        return ""
    return ("\n\nStill open on your task list, from earlier in this session:\n" + _lines(items)
            + "\nThey stay on it until you settle them. If this request is about something else, do that first and leave them. " + HOW)
