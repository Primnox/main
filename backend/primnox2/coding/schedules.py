"""Prompts that run by themselves in a Code session: on a schedule
("every 10 minutes, run the tests and fix what fails"), or when files change
("when anything under src/ changes, re-run the type check").

Claude Code's /loop and scheduled tasks, without a server: they run while
Primnox is open. One that came due while it was closed runs once when it next
starts, never once per missed interval.

A run is an ordinary request in the session, so it asks for approval, follows
the session's mode and rules, and shows in the transcript like any other. A
run never starts while the session is busy, and the next one is not counted
until the last has finished. `until` stops the schedule when a reply contains
those words ("ALL TESTS PASS"); `times` stops it after so many runs.

Kept in the app's data as JSON, not in the project.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import threading
import time
from pathlib import Path

from .. import paths
from ..ids import new_id

TICK_S = 15
MIN_EVERY_S = 60
MAX_EVERY_S = 7 * 24 * 3600
MAX_TASKS = 50
MAX_PROMPT = 4000
MAX_WATCHED_FILES = 5000
DEBOUNCE_S = 5
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".primnox",
              ".next", ".turbo", ".cache", "target", "coverage"}

_lock = threading.RLock()
_thread: threading.Thread | None = None
_stop = threading.Event()


class ScheduleError(ValueError):
    pass


def _file() -> Path:
    return paths.root() / "code_schedules.json"


def _load() -> list[dict]:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [t for t in data if isinstance(t, dict) and t.get("id")] if isinstance(data, list) else []


def _save(tasks: list[dict]) -> None:
    _file().parent.mkdir(parents=True, exist_ok=True)
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps(tasks, indent=1), encoding="utf-8")
    os.replace(tmp, _file())


_UNITS = {"s": 1, "sec": 1, "m": 60, "min": 60, "h": 3600, "hr": 3600, "d": 86400, "day": 86400}


def parse_every(text) -> int:
    """"10m", "1h30m", "90s", "2 hours", or a number of seconds."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        secs = int(text)
    else:
        s = str(text or "").strip().lower().replace(" ", "")
        s = re.sub(r"(seconds?|secs?)", "s", s)
        s = re.sub(r"(minutes?|mins?)", "m", s)
        s = re.sub(r"(hours?|hrs?)", "h", s)
        s = re.sub(r"days?", "d", s)
        parts = re.findall(r"(\d+(?:\.\d+)?)([smhd])", s)
        if not parts or "".join(a + b for a, b in parts) != s:
            if s.isdigit():
                parts = [(s, "s")]
            else:
                raise ScheduleError(f"Couldn't read {text!r} as an interval. Use e.g. 10m, 2h or 1h30m.")
        secs = int(sum(float(n) * _UNITS[u] for n, u in parts))
    if secs < MIN_EVERY_S:
        raise ScheduleError(f"The shortest interval is {MIN_EVERY_S // 60} minute.")
    if secs > MAX_EVERY_S:
        raise ScheduleError("The longest interval is 7 days.")
    return secs


def _session_ok(conversation_id: str) -> bool:
    from . import sessions
    return sessions.folder_for(conversation_id) is not None


def _public(t: dict) -> dict:
    return {k: v for k, v in t.items() if k not in ("snapshot", "pending")}


def create(conversation_id: str, prompt: str, *, every=None, watch: str | None = None,
           until: str | None = None, times: int | None = None, start_now: bool = False) -> dict:
    """A schedule (`every`) or a watcher (`watch`, a glob in the project)."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ScheduleError("Say what to do each time.")
    if len(prompt) > MAX_PROMPT:
        raise ScheduleError("That prompt is too long to repeat.")
    if not _session_ok(conversation_id):
        raise ScheduleError("Schedules run in a Code session, and this isn't one.")
    if (every is None) == (not watch):
        raise ScheduleError("Give either an interval (every) or files to watch (watch), not both.")
    if times is not None:
        try:
            times = int(times)
        except (TypeError, ValueError):
            raise ScheduleError("times must be a whole number.")
        if not 1 <= times <= 1000:
            raise ScheduleError("times must be between 1 and 1000.")
    until = " ".join(str(until or "").split())[:200] or None
    now = time.time()
    task = {"id": new_id("sched"), "conversation_id": conversation_id, "prompt": prompt,
            "kind": "watch" if watch else "every", "until": until, "times_left": times,
            "enabled": True, "runs": 0, "created_at": now, "last_run": None, "last_turn_id": None,
            "last_status": None, "ended": None}
    if watch:
        glob = str(watch).strip().replace("\\", "/")
        if not glob or glob.startswith("/") or ".." in glob.split("/"):
            raise ScheduleError("Watch a pattern inside the project, e.g. src/** or *.py.")
        task.update(watch=glob, snapshot=None, changed_since=None)
    else:
        secs = parse_every(every)
        task.update(every_s=secs, next_at=now if start_now else now + secs)
    with _lock:
        tasks = _load()
        if len([t for t in tasks if t.get("enabled")]) >= MAX_TASKS:
            raise ScheduleError(f"At most {MAX_TASKS} schedules can run at once.")
        if watch:
            task["snapshot"] = _snapshot(conversation_id, task["watch"])
        tasks.append(task)
        _save(tasks)
    ensure_running()
    return _public(task)


def list_for(conversation_id: str | None = None) -> list[dict]:
    with _lock:
        return [_public(t) for t in _load()
                if conversation_id is None or t["conversation_id"] == conversation_id]


def update(task_id: str, *, enabled: bool | None = None) -> dict:
    with _lock:
        tasks = _load()
        t = next((t for t in tasks if t["id"] == task_id), None)
        if t is None:
            raise ScheduleError("There's no such schedule.")
        if enabled is not None:
            t["enabled"] = bool(enabled)
            if enabled:
                t["ended"] = None
                if t["kind"] == "every":
                    t["next_at"] = max(t.get("next_at") or 0, time.time())
        _save(tasks)
        return _public(t)


def delete(task_id: str) -> bool:
    with _lock:
        tasks = _load()
        keep = [t for t in tasks if t["id"] != task_id]
        if len(keep) == len(tasks):
            return False
        _save(keep)
        return True


def run_now(task_id: str) -> dict:
    with _lock:
        tasks = _load()
        t = next((t for t in tasks if t["id"] == task_id), None)
        if t is None:
            raise ScheduleError("There's no such schedule.")
        if _busy(t["conversation_id"]):
            raise ScheduleError("The session is busy; it runs when the current request finishes.")
        _fire(t, t["prompt"])
        _save(tasks)
        return _public(t)


# ── The ticker ───────────────────────────────────────────────────────────────
def _last_turn(conversation_id: str) -> dict | None:
    from ..storage import db
    row = db.connect().execute(
        "SELECT id, status FROM turns WHERE conversation_id = ? ORDER BY seq_in_conversation DESC LIMIT 1",
        (conversation_id,)).fetchone()
    return dict(row) if row else None


def _busy(conversation_id: str) -> bool:
    from ..chat import turns
    last = _last_turn(conversation_id)
    return bool(last and last["status"] not in turns.TERMINAL)


def _gone(conversation_id: str) -> bool:
    from ..storage import db
    row = db.connect().execute("SELECT archived_at FROM conversations WHERE id = ?",
                               (conversation_id,)).fetchone()
    return row is None or row["archived_at"] is not None or not _session_ok(conversation_id)


def _reply_text(turn_id: str) -> str:
    from ..storage import db
    row = db.connect().execute("SELECT text FROM messages WHERE turn_id = ? AND role = 'assistant'"
                               " ORDER BY created_at DESC LIMIT 1", (turn_id,)).fetchone()
    return (row["text"] if row else "") or ""


def _snapshot(conversation_id: str, glob: str) -> dict[str, float]:
    from . import sessions
    folder = sessions.folder_for(conversation_id)
    if folder is None or not folder.is_dir():
        return {}
    out: dict[str, float] = {}
    pat = glob.lstrip("./")
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for name in files:
            full = Path(root) / name
            rel = full.relative_to(folder).as_posix()
            if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel, pat.replace("**/", "")) or \
                    ("/" not in pat and fnmatch.fnmatch(name, pat)):
                try:
                    out[rel] = full.stat().st_mtime
                except OSError:
                    continue
                if len(out) >= MAX_WATCHED_FILES:
                    return out
    return out


def _changes(old: dict, new: dict) -> list[str]:
    return sorted({k for k in set(old) | set(new) if old.get(k) != new.get(k)})


def _fire(t: dict, text: str) -> None:
    from ..chat import turns
    from ..kernel import scheduler
    turn = turns.create_turn(t["conversation_id"], text)
    scheduler.enqueue(turn["turn_id"], "chat.reply",
                      {"conversation_id": t["conversation_id"], "text": text, "model_profile": None})
    t["runs"] += 1
    t["last_run"] = time.time()
    t["last_turn_id"] = turn["turn_id"]
    t["last_status"] = "running"
    if t.get("times_left") is not None:
        t["times_left"] -= 1


def _end(t: dict, why: str) -> None:
    t["enabled"] = False
    t["ended"] = why


def tick(now: float | None = None) -> None:
    """One pass: settle what finished, then start what is due."""
    from ..chat import turns
    now = time.time() if now is None else now
    with _lock:
        tasks = _load()
        changed = False
        for t in tasks:
            if not t.get("enabled"):
                continue
            conv = t["conversation_id"]
            if _gone(conv):
                _end(t, "the session was closed")
                changed = True
                continue
            # The last run: still going, or finished and not yet looked at.
            if t.get("last_turn_id") and t.get("last_status") == "running":
                from ..storage import db
                row = db.connect().execute("SELECT status FROM turns WHERE id = ?",
                                           (t["last_turn_id"],)).fetchone()
                status = row["status"] if row else "failed"
                if status not in turns.TERMINAL:
                    continue
                t["last_status"] = status
                changed = True
                if t.get("until") and t["until"].lower() in _reply_text(t["last_turn_id"]).lower():
                    _end(t, f"the reply said “{t['until']}”")
                    continue
                if t.get("times_left") is not None and t["times_left"] <= 0:
                    _end(t, "it ran as many times as asked")
                    continue
                if t["kind"] == "every":
                    t["next_at"] = now + t["every_s"]     # counted from the end of the run
            if t.get("times_left") is not None and t["times_left"] <= 0:
                _end(t, "it ran as many times as asked")
                changed = True
                continue
            if _busy(conv):
                continue
            if t["kind"] == "every":
                if now < (t.get("next_at") or 0):
                    continue
                try:
                    _fire(t, t["prompt"])
                except Exception as exc:                          # noqa: BLE001
                    t["last_status"] = f"could not start: {exc}"[:200]
                    t["next_at"] = now + t["every_s"]
                changed = True
            else:
                snap = _snapshot(conv, t["watch"])
                diff = _changes(t.get("snapshot") or {}, snap)
                if not diff:
                    t["changed_since"] = None
                    continue
                # Wait until the files have been still for a few seconds, so
                # one save of ten files is one run, not ten.
                seen = {k: snap.get(k) for k in diff}
                if t.get("changed_since") is None or t.get("pending") != seen:
                    t["changed_since"], t["pending"] = now, seen
                    changed = True
                    continue
                if now - t["changed_since"] < DEBOUNCE_S:
                    continue
                listed = ", ".join(diff[:20]) + (f" and {len(diff) - 20} more" if len(diff) > 20 else "")
                try:
                    _fire(t, f"{t['prompt']}\n\n(Files changed: {listed})")
                except Exception as exc:                          # noqa: BLE001
                    t["last_status"] = f"could not start: {exc}"[:200]
                t["snapshot"], t["changed_since"], t["pending"] = snap, None, None
                changed = True
        if changed:
            _save(tasks)


def _loop() -> None:
    while not _stop.wait(TICK_S):
        try:
            tick()
        except Exception:                                         # noqa: BLE001
            pass


def ensure_running() -> None:
    global _thread
    with _lock:
        if _thread is not None and _thread.is_alive():
            return
        _stop.clear()
        _thread = threading.Thread(target=_loop, name="code-schedules", daemon=True)
        _thread.start()


def stop() -> None:
    _stop.set()
