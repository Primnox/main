"""Tasks: things to get done, with an optional due day or time.

A task is not a calendar event. It has no length and is finished by being
done, not by its time passing. A due date says which day it belongs to; a due
time says when it is late. Both are stored the way calendar events are (UTC
epoch ms, read back in this device's local time), a due day as local midnight
with `due_all_day` set.

Removing a task is a soft delete, and completing or removing one cancels the
reminders that were about it: a reminder for something already done is noise
that teaches people to ignore reminders.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from ..ids import new_id
from ..storage import db
from . import service

TSK = "task"
PRIORITIES = ("low", "normal", "high")
_PRIORITY_RANK = {"high": 0, "normal": 1, "low": 2}
VIEWS = ("open", "today", "upcoming", "overdue", "done", "all")


class TaskError(ValueError):
    pass


# ── fields ───────────────────────────────────────────────────────────────────
def _due(value) -> tuple[int | None, bool]:
    """(due_at, all_day) from an ISO date, date-time or epoch ms. None clears it."""
    if value in (None, ""):
        return None, False
    try:
        when = service.parse(value, field="due")
    except service.EventError as exc:
        raise TaskError(str(exc)) from exc
    # A bare date parses to local midnight, which is how a due day is stored.
    all_day = isinstance(value, str) and len(value.strip()) == 10
    return int(when.timestamp() * 1000), all_day


def _priority(value) -> str:
    if value in (None, ""):
        return "normal"
    p = str(value).strip().lower()
    p = {"urgent": "high", "important": "high", "medium": "normal"}.get(p, p)
    if p not in PRIORITIES:
        raise TaskError(f"Priority {value!r} isn't one of low, normal, high.")
    return p


def _list_name(value) -> str | None:
    name = (str(value).strip() if value is not None else "")
    return None if name.lower() in ("", "inbox") else name


def to_dict(row) -> dict:
    r = dict(row)
    due = None
    if r["due_at"] is not None:
        local = datetime.fromtimestamp(r["due_at"] / 1000).astimezone()
        due = local.date().isoformat() if r["due_all_day"] else local.isoformat(timespec="minutes")
    return {
        "id": r["id"], "title": r["title"], "notes": r["notes"], "list": r["list_name"],
        "priority": r["priority"], "due": due, "due_all_day": bool(r["due_all_day"]),
        "done": r["status"] == "done", "completed_at": r["completed_at"],
        "created_at": r["created_at"], "updated_at": r["updated_at"],
        "deleted": r["deleted_at"] is not None,
    }


def overdue(task: dict, now: datetime | None = None) -> bool:
    if task["done"] or not task["due"]:
        return False
    now = now or service.local_now()
    due = service.parse(task["due"])
    if task["due_all_day"]:
        return due.date() < now.date()
    return due < now


# ── reads ────────────────────────────────────────────────────────────────────
def get(task_id: str, *, include_deleted: bool = False) -> dict | None:
    row = db.connect().execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None or (row["deleted_at"] is not None and not include_deleted):
        return None
    return to_dict(row)


def _require(task_id: str) -> dict:
    task = get(str(task_id))
    if task is None:
        raise TaskError(f"There is no task {task_id!r}.")
    return task


def _sort_key(task: dict):
    due = service.parse(task["due"]).timestamp() if task["due"] else float("inf")
    if task["due"] and task["due_all_day"]:
        due += 86_399          # a due day sorts after the timed tasks of that day
    return (due, _PRIORITY_RANK[task["priority"]], task["created_at"])


def query(view: str = "open", *, list_name: str | None = None, text: str | None = None,
          days: int = 7, limit: int = 200, now: datetime | None = None) -> list[dict]:
    """Tasks for one of VIEWS.

    open      every unfinished task: overdue and dated first, then undated
    today     unfinished and due today or earlier
    overdue   unfinished and past due
    upcoming  unfinished and due within `days`, today included
    done      finished, most recent first
    all       everything not deleted
    """
    if view not in VIEWS:
        raise TaskError(f"View {view!r} isn't one of {', '.join(VIEWS)}.")
    now = now or service.local_now()
    sql, args = "SELECT * FROM tasks WHERE deleted_at IS NULL", []
    if view == "done":
        sql += " AND status='done'"
    elif view != "all":
        sql += " AND status='open'"
    if list_name is not None:
        if _list_name(list_name) is None:
            sql += " AND list_name IS NULL"
        else:
            sql += " AND lower(list_name)=lower(?)"
            args.append(_list_name(list_name))
    tasks = [to_dict(r) for r in db.connect().execute(sql, args).fetchall()]

    end_of_today = datetime(now.year, now.month, now.day).astimezone() + timedelta(days=1)
    if view == "today":
        tasks = [t for t in tasks if t["due"] and service.parse(t["due"]) < end_of_today]
    elif view == "overdue":
        tasks = [t for t in tasks if overdue(t, now)]
    elif view == "upcoming":
        horizon = end_of_today + timedelta(days=max(0, days - 1))
        tasks = [t for t in tasks if t["due"] and service.parse(t["due"]) < horizon]
    if text:
        q = text.lower()
        tasks = [t for t in tasks if q in f"{t['title']} {t['notes'] or ''} {t['list'] or ''}".lower()]
    if view == "done":
        tasks.sort(key=lambda t: -(t["completed_at"] or 0))
    else:
        tasks.sort(key=_sort_key)
    return tasks[:limit]


def lists() -> list[dict]:
    """Every list name in use, with how many unfinished tasks it holds."""
    rows = db.connect().execute(
        "SELECT list_name, SUM(status='open') AS open FROM tasks WHERE deleted_at IS NULL"
        " GROUP BY list_name ORDER BY list_name IS NOT NULL, lower(list_name)").fetchall()
    return [{"name": r["list_name"] or "Inbox", "open": r["open"] or 0} for r in rows]


def due_between(start: datetime, end: datetime) -> list[dict]:
    """Unfinished tasks due in [start, end), for the calendar."""
    rows = db.connect().execute(
        "SELECT * FROM tasks WHERE deleted_at IS NULL AND status='open' AND due_at >= ? AND due_at < ?"
        " ORDER BY due_at", (int(start.timestamp() * 1000), int(end.timestamp() * 1000))).fetchall()
    return [to_dict(r) for r in rows]


# ── writes ───────────────────────────────────────────────────────────────────
def create(title: str, *, due=None, notes: str | None = None, priority=None, list_name=None,
           origin_turn_id: str | None = None) -> dict:
    title = (title or "").strip()
    if not title:
        raise TaskError("A task needs a title.")
    due_at, all_day = _due(due)
    tid, ts = new_id(TSK), service.now_ms()
    with db.tx() as c:
        c.execute(
            "INSERT INTO tasks (id,title,notes,list_name,priority,due_at,due_all_day,status,origin_turn_id,"
            "created_at,updated_at) VALUES (?,?,?,?,?,?,?,'open',?,?,?)",
            (tid, title, (notes or "").strip() or None, _list_name(list_name), _priority(priority),
             due_at, int(all_day), origin_turn_id, ts, ts),
        )
    return get(tid) or {}


def update(task_id: str, *, title=None, due=None, clear_due: bool = False, notes=None,
           priority=None, list_name=None) -> dict:
    """Change only what is passed. `clear_due` removes the due date."""
    current = _require(task_id)
    row = db.connect().execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    fields = dict(row)
    if title is not None:
        if not str(title).strip():
            raise TaskError("A task needs a title.")
        fields["title"] = str(title).strip()
    if clear_due:
        fields["due_at"], fields["due_all_day"] = None, 0
    elif due not in (None, ""):
        fields["due_at"], all_day = _due(due)
        fields["due_all_day"] = int(all_day)
    if notes is not None:
        fields["notes"] = str(notes).strip() or None
    if priority not in (None, ""):
        fields["priority"] = _priority(priority)
    if list_name is not None:
        fields["list_name"] = _list_name(list_name)
    with db.tx() as c:
        c.execute(
            "UPDATE tasks SET title=?, notes=?, list_name=?, priority=?, due_at=?, due_all_day=?, updated_at=?"
            " WHERE id=?",
            (fields["title"], fields["notes"], fields["list_name"], fields["priority"], fields["due_at"],
             fields["due_all_day"], service.now_ms(), current["id"]),
        )
    return get(current["id"]) or {}


def set_done(task_id: str, done: bool = True) -> dict:
    """Finish (or reopen) a task. Finishing cancels its pending reminders;
    `reminders_cancelled` says how many, so nobody claims one that never existed."""
    task = _require(task_id)
    ts = service.now_ms()
    cancelled = 0
    with db.tx() as c:
        if done:
            c.execute("UPDATE tasks SET status='done', completed_at=COALESCE(completed_at, ?), updated_at=?"
                      " WHERE id=?", (ts, ts, task["id"]))
            cancelled = _cancel_reminders(c, task["id"], ts)
        else:
            c.execute("UPDATE tasks SET status='open', completed_at=NULL, updated_at=? WHERE id=?",
                      (ts, task["id"]))
    _wake_reminders()
    return {**(get(task["id"]) or {}), "reminders_cancelled": cancelled}


def delete(task_id: str) -> dict:
    task = _require(task_id)
    ts = service.now_ms()
    with db.tx() as c:
        c.execute("UPDATE tasks SET deleted_at=?, updated_at=? WHERE id=?", (ts, ts, task["id"]))
        _cancel_reminders(c, task["id"], ts)
    _wake_reminders()
    return task


def restore(task_id: str) -> dict:
    row = db.connect().execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise TaskError(f"There is no task {task_id!r}.")
    with db.tx() as c:
        c.execute("UPDATE tasks SET deleted_at=NULL, updated_at=? WHERE id=?", (service.now_ms(), task_id))
    return get(task_id) or {}


def _cancel_reminders(c, task_id: str, ts: int) -> int:
    return c.execute("UPDATE reminders SET status='cancelled', updated_at=? WHERE task_id=? AND status='pending'",
                     (ts, task_id)).rowcount


def _wake_reminders() -> None:
    from . import reminders
    reminders.wake()
