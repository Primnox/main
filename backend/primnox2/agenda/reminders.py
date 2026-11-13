"""Reminders: a message that goes off at a time, and keeps going off on a
schedule if asked to.

The state lives in the `reminders` table, never in a timer. A background
thread sleeps until the next one is due (or until something changes and
wakes it), fires everything that is due in one transaction, and announces
each firing as a durable `reminder.fired` system event. Durable on purpose:
the app's window may be closed at that moment, and a client that reconnects
replays system events, so the reminder still reaches the screen.

A reminder that was due while Primnox was not running fires once when it
starts again, marked late. A repeating one that missed several occurrences
fires once, not once per missed occurrence, and moves to its next future time.

Times are local, as everywhere in agenda/: "every day at 9" means 9 o'clock
on this device's clock, across daylight-saving changes, which is why the next
occurrence is computed on the local calendar from `anchor_at` and never by
adding 24 hours.
"""
from __future__ import annotations

import calendar as _calendar
import logging
import re
import threading
from datetime import date, datetime, timedelta

from ..ids import new_id
from ..storage import db
from . import service

log = logging.getLogger("primnox2.agenda.reminders")

REM = "rem"
REPEATS = ("daily", "weekdays", "weekly", "monthly")
DEFAULT_HOUR = 9                 # a reminder given only a day goes off at 09:00
LATE_AFTER_MS = 2 * 60 * 1000    # fired this long after its time counts as late
MAX_SLEEP_S = 60.0               # re-check at least this often (clock changes, sleep)
GRACE_MS = 60 * 1000             # a time this close to now is not "in the past"


class ReminderError(ValueError):
    pass


# ── schedule ─────────────────────────────────────────────────────────────────
def _at(d: date, like: datetime) -> datetime:
    return datetime(d.year, d.month, d.day, like.hour, like.minute, like.second).astimezone()


def next_occurrence(anchor: datetime, repeat: str, after: datetime) -> datetime:
    """The first time on `repeat`'s schedule, starting at `anchor`, strictly after `after`."""
    if repeat not in REPEATS:
        raise ReminderError(f"Repeat {repeat!r} isn't one of {', '.join(REPEATS)}.")
    if anchor > after:
        if repeat == "weekdays" and anchor.weekday() >= 5:
            after = anchor - timedelta(seconds=1)   # a weekend anchor starts on the next weekday
        else:
            return anchor
    if repeat == "monthly":
        y, m = max((anchor.year, anchor.month), (after.year, after.month))
        for _ in range(14):
            last = _calendar.monthrange(y, m)[1]
            candidate = _at(date(y, m, min(anchor.day, last)), anchor)
            if candidate > after and candidate >= anchor:
                return candidate
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        raise ReminderError("Couldn't work out the next month.")     # pragma: no cover
    day = max(anchor.date(), after.date())
    for _ in range(15):
        candidate = _at(day, anchor)
        on_schedule = (
            repeat == "daily"
            or (repeat == "weekdays" and day.weekday() < 5)
            or (repeat == "weekly" and (day - anchor.date()).days % 7 == 0)
        )
        if on_schedule and candidate > after and candidate >= anchor:
            return candidate
        day += timedelta(days=1)
    raise ReminderError("Couldn't work out the next occurrence.")     # pragma: no cover


# Measured on free/gemini-3.8-flash: repeat="every weekday", then
# "every weekday at 9:30", and at="09:30" with no date. Each was refused and
# retried. The meaning is not in doubt, so it is read here rather than
# argued about over three model calls.
_REPEAT_WORDS = (("weekday", "weekdays"), ("daily", "daily"), ("every day", "daily"), ("each day", "daily"),
                 ("weekly", "weekly"), ("week", "weekly"), ("monthly", "monthly"), ("month", "monthly"))
_BARE_TIME = re.compile(r"^(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?$", re.IGNORECASE)


_TIME_IN = re.compile(r"\b(\d{1,2})(?::(\d{2}))\s*([ap]\.?m\.?)?|\b(\d{1,2})\s*([ap]\.?m\.?)", re.IGNORECASE)


def _clock(hour: int, minute: int, meridiem: str) -> tuple[int, int]:
    meridiem = (meridiem or "").lower().replace(".", "")
    if meridiem == "pm" and hour < 12:
        hour += 12
    elif meridiem == "am" and hour == 12:
        hour = 0
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ReminderError(f"{hour}:{minute:02d} isn't a time of day.")
    return hour, minute


def _time_in(text) -> tuple[int, int] | None:
    """A time of day written inside a repeat phrase: "weekdays at 09:30", "every day 7pm"."""
    m = _TIME_IN.search(str(text or ""))
    if not m:
        return None
    if m.group(1) is not None:
        return _clock(int(m.group(1)), int(m.group(2)), m.group(3))
    return _clock(int(m.group(4)), 0, m.group(5))


def _first_time(at, in_minutes, repeat, now: datetime) -> datetime:
    """When a reminder first goes off. A time of day written in `repeat` is the
    most specific thing the request said, and wins: free/gemini-3.8-flash sent
    in_minutes=1 with repeat="weekdays at 09:30", meaning 09:30 on weekdays,
    not a minute from now. The day then comes from `at` if given, else today."""
    tod = _time_in(repeat) if repeat not in (None, "") else None
    if tod is None:
        return _when(at, in_minutes, now)
    base = _when(at, None, now) if at not in (None, "") else now
    return base.replace(hour=tod[0], minute=tod[1], second=0, microsecond=0)


def _repeat(value) -> str | None:
    if value in (None, "", "none", "never", "no", "once"):
        return None
    r = str(value).strip().lower()
    if r not in REPEATS:
        # "every weekday", "every weekday at 9:30", "each week": the rule word,
        # wherever it is. A time inside it is ignored; the time comes from `at`.
        r = next((rule for word, rule in _REPEAT_WORDS if re.search(rf"\b{word}", r)), r)
    if r not in REPEATS:
        # The time of day goes in `at`: a model wrote repeat="every weekday at
        # 9:30" and then tried again with no time at all.
        raise ReminderError(f"Repeat {value!r} isn't one of {', '.join(REPEATS)} (or none). The time of day goes "
                            "in `at`, as the first time it goes off: at=2026-11-16T09:30, repeat=weekdays.")
    return r


def _when(at, in_minutes, now: datetime) -> datetime:
    """When it should go off, from an ISO time or a number of minutes from now."""
    if in_minutes not in (None, ""):
        if at not in (None, ""):
            raise ReminderError("Give either a time or a number of minutes, not both.")
        try:
            minutes = float(in_minutes)
        except (TypeError, ValueError) as exc:
            raise ReminderError(f"in_minutes {in_minutes!r} isn't a number.") from exc
        if not 0 < minutes <= 60 * 24 * 366 * 5:
            raise ReminderError("in_minutes must be more than 0 and under five years.")
        return (now + timedelta(minutes=minutes)).replace(microsecond=0)
    if at in (None, ""):
        raise ReminderError("A reminder needs a time: `at` (like 2026-09-15T15:00; for a repeating one, the first "
                            "time it goes off) or `in_minutes`.")
    bare = _BARE_TIME.match(str(at).strip())
    if bare and (bare.group(2) or bare.group(3)):
        # "09:30" or "6pm": the next time the clock shows it, today or tomorrow.
        hour, minute = _clock(int(bare.group(1)), int(bare.group(2) or 0), bare.group(3))
        when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return when if when > now else when + timedelta(days=1)
    try:
        when = service.parse(at, field="at")
    except service.EventError as exc:
        raise ReminderError(str(exc)) from exc
    if isinstance(at, str) and len(at.strip()) == 10:
        when = when.replace(hour=DEFAULT_HOUR)
    return when


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def _local(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000).astimezone()


# ── rows ─────────────────────────────────────────────────────────────────────
def to_dict(row, task_title: str | None = None) -> dict:
    r = dict(row)
    alert = r["fired_at"] is not None and (r["seen_at"] is None or r["seen_at"] < r["fired_at"]) \
        and r["status"] != "cancelled"
    return {
        "id": r["id"], "text": r["text"], "status": r["status"],
        "at": _local(r["fire_at"]).isoformat(timespec="minutes"),
        "fire_at": r["fire_at"], "repeat": r["repeat"], "task_id": r["task_id"], "task_title": task_title,
        "fired_at": r["fired_at"], "fire_count": r["fire_count"], "alert": alert,
        "event_id": r.get("event_id"), "before_min": r.get("before_min"),
        "created_at": r["created_at"], "updated_at": r["updated_at"],
    }


def _task_title(task_id: str | None) -> str | None:
    if not task_id:
        return None
    row = db.connect().execute("SELECT title FROM tasks WHERE id=?", (task_id,)).fetchone()
    return row["title"] if row else None


def get(reminder_id: str) -> dict | None:
    row = db.connect().execute("SELECT * FROM reminders WHERE id=?", (reminder_id,)).fetchone()
    return to_dict(row, _task_title(row["task_id"])) if row else None


def _require(reminder_id: str) -> dict:
    reminder = get(str(reminder_id))
    if reminder is None:
        raise ReminderError(f"There is no reminder {reminder_id!r}.")
    return reminder


def query(view: str = "pending", *, task_id: str | None = None, limit: int = 200) -> list[dict]:
    """pending: still to go off, soonest first. alerts: went off, not dismissed.
    all: everything not cancelled, newest change first."""
    sql, args = "SELECT * FROM reminders WHERE 1=1", []
    if view == "pending":
        sql += " AND status='pending' ORDER BY fire_at"
    elif view == "alerts":
        sql += (" AND status!='cancelled' AND fired_at IS NOT NULL AND (seen_at IS NULL OR seen_at < fired_at)"
                " ORDER BY fired_at DESC")
    elif view == "all":
        sql += " AND status!='cancelled' ORDER BY updated_at DESC"
    else:
        raise ReminderError(f"View {view!r} isn't one of pending, alerts, all.")
    if task_id:
        sql = sql.replace(" WHERE 1=1", " WHERE task_id=?")
        args.append(task_id)
    rows = db.connect().execute(sql + " LIMIT ?", (*args, limit)).fetchall()
    titles: dict[str, str | None] = {}
    out = []
    for r in rows:
        tid = r["task_id"]
        if tid and tid not in titles:
            titles[tid] = _task_title(tid)
        out.append(to_dict(r, titles.get(tid) if tid else None))
    return out


# ── writes ───────────────────────────────────────────────────────────────────
def create(text: str | None, *, at=None, in_minutes=None, repeat=None, task_id: str | None = None,
           origin_turn_id: str | None = None, now: datetime | None = None) -> dict:
    now = now or service.local_now()
    rule = _repeat(repeat)
    when = _first_time(at, in_minutes, repeat if rule else None, now)
    task_title = None
    if task_id:
        row = db.connect().execute("SELECT title FROM tasks WHERE id=? AND deleted_at IS NULL",
                                   (task_id,)).fetchone()
        if row is None:
            raise ReminderError(f"There is no task {task_id!r} to remind about.")
        task_title = row["title"]
    text = (text or "").strip() or (task_title or "")
    if not text:
        raise ReminderError("A reminder needs some text: what should it say?")
    fire = when
    if rule:
        fire = next_occurrence(when, rule, now - timedelta(milliseconds=GRACE_MS))
    elif _ms(when) < _ms(now) - GRACE_MS:
        raise ReminderError(f"{when.strftime('%a %d %b %Y %H:%M')} has already passed.")
    rid, ts = new_id(REM), service.now_ms()
    with db.tx() as c:
        c.execute(
            "INSERT INTO reminders (id,text,fire_at,anchor_at,repeat,task_id,status,origin_turn_id,created_at,"
            "updated_at) VALUES (?,?,?,?,?,?,'pending',?,?,?)",
            (rid, text, _ms(fire), _ms(when), rule, task_id or None, origin_turn_id, ts, ts),
        )
    wake()
    return get(rid) or {}


def update(reminder_id: str, *, text=None, at=None, in_minutes=None, repeat=None,
           now: datetime | None = None) -> dict:
    """Change a reminder; a new time (or schedule) also arms it again."""
    current = _require(reminder_id)
    now = now or service.local_now()
    row = dict(db.connect().execute("SELECT * FROM reminders WHERE id=?", (current["id"],)).fetchone())
    if text is not None:
        if not str(text).strip():
            raise ReminderError("A reminder needs some text.")
        row["text"] = str(text).strip()
    rearm = False
    if repeat is not None:
        row["repeat"] = _repeat(repeat)
        rearm = True
    timed_repeat = row["repeat"] and repeat is not None and _time_in(repeat) is not None
    if at not in (None, "") or in_minutes not in (None, "") or timed_repeat:
        if at in (None, "") and in_minutes in (None, ""):
            at = _local(row["anchor_at"]).date().isoformat()     # keep the day, take the new time
        when = _first_time(at, in_minutes, repeat if row["repeat"] else None, now)
        row["anchor_at"] = _ms(when)
        rearm = True
    if rearm:
        anchor = _local(row["anchor_at"])
        if row["repeat"]:
            fire = next_occurrence(anchor, row["repeat"], now - timedelta(milliseconds=GRACE_MS))
        else:
            if row["anchor_at"] < _ms(now) - GRACE_MS:
                raise ReminderError(f"{anchor.strftime('%a %d %b %Y %H:%M')} has already passed.")
            fire = anchor
        row["fire_at"], row["status"] = _ms(fire), "pending"
    with db.tx() as c:
        c.execute("UPDATE reminders SET text=?, fire_at=?, anchor_at=?, repeat=?, status=?, updated_at=? WHERE id=?",
                  (row["text"], row["fire_at"], row["anchor_at"], row["repeat"], row["status"],
                   service.now_ms(), row["id"]))
    wake()
    return get(row["id"]) or {}


def cancel(reminder_id: str) -> dict:
    current = _require(reminder_id)
    if current["status"] == "cancelled":
        return current
    with db.tx() as c:
        c.execute("UPDATE reminders SET status='cancelled', updated_at=? WHERE id=?",
                  (service.now_ms(), current["id"]))
    wake()
    return get(current["id"]) or {}


def dismiss(reminder_id: str) -> dict:
    """The person has seen it. A repeating reminder stays armed for its next time."""
    current = _require(reminder_id)
    ts = service.now_ms()
    with db.tx() as c:
        # At least the firing it dismisses, so a clock set back cannot leave it undismissable.
        c.execute("UPDATE reminders SET seen_at=MAX(?, COALESCE(fired_at, 0)), updated_at=? WHERE id=?",
                  (ts, ts, current["id"]))
    return get(current["id"]) or {}


def snooze(reminder_id: str, minutes: float = 10, *, now: datetime | None = None) -> dict:
    """Go off again in `minutes`. A repeating reminder keeps its schedule afterwards."""
    current = _require(reminder_id)
    if current["status"] == "cancelled":
        raise ReminderError("That reminder was cancelled.")
    now = now or service.local_now()
    when = _when(None, minutes, now)
    ts = service.now_ms()
    with db.tx() as c:
        if current["repeat"]:
            c.execute("UPDATE reminders SET fire_at=?, status='pending', seen_at=MAX(?, COALESCE(fired_at, 0)),"
                      " updated_at=? WHERE id=?", (_ms(when), ts, ts, current["id"]))
        else:
            c.execute("UPDATE reminders SET fire_at=?, anchor_at=?, status='pending',"
                      " seen_at=MAX(?, COALESCE(fired_at, 0)), updated_at=? WHERE id=?",
                      (_ms(when), _ms(when), ts, ts, current["id"]))
    wake()
    return get(current["id"]) or {}


# ── reminders that belong to a calendar event ────────────────────────────────
ALL_DAY_HOUR = 9          # an all-day event's reminder counts back from 09:00 that day


def _event_start(event: dict) -> datetime:
    start = service.parse(event["start"])
    return start.replace(hour=ALL_DAY_HOUR, minute=0) if event.get("all_day") else start


def set_for_event(event: dict, before_min: int | None, *, origin_turn_id: str | None = None,
                  now: datetime | None = None) -> dict | None:
    """The event's reminder, `before_min` minutes before it starts; None removes it.
    One per event: setting a new one replaces the old."""
    now = now or service.local_now()
    ts = service.now_ms()
    with db.tx() as c:
        c.execute("UPDATE reminders SET status='cancelled', updated_at=? WHERE event_id=? AND status='pending'",
                  (ts, event["id"]))
    if before_min is None:
        wake()
        return None
    try:
        before = int(before_min)
    except (TypeError, ValueError) as exc:
        raise ReminderError(f"remind_minutes_before {before_min!r} isn't a number of minutes.") from exc
    if not 0 <= before <= 60 * 24 * 30:
        raise ReminderError("A reminder can be from 0 minutes to 30 days before the event.")
    fire = _event_start(event) - timedelta(minutes=before)
    if _ms(fire) < _ms(now) - GRACE_MS:
        raise ReminderError(f"{before} minutes before {event['title']!r} is already past.")
    rid = new_id(REM)
    with db.tx() as c:
        c.execute(
            "INSERT INTO reminders (id,text,fire_at,anchor_at,status,origin_turn_id,created_at,updated_at,event_id,"
            "before_min) VALUES (?,?,?,?,'pending',?,?,?,?,?)",
            (rid, event["title"], _ms(fire), _ms(fire), origin_turn_id, ts, ts, event["id"], before))
    wake()
    return get(rid)


def follow_event(event: dict, now: datetime | None = None) -> None:
    """The event moved or was renamed: its pending reminder moves with it. One
    whose new time has already passed is cancelled rather than fired late."""
    now = now or service.local_now()
    ts = service.now_ms()
    with db.tx() as c:
        for r in c.execute("SELECT id, before_min FROM reminders WHERE event_id=? AND status='pending'",
                           (event["id"],)).fetchall():
            fire = _event_start(event) - timedelta(minutes=r["before_min"] or 0)
            if _ms(fire) < _ms(now):
                c.execute("UPDATE reminders SET status='cancelled', updated_at=? WHERE id=?", (ts, r["id"]))
            else:
                c.execute("UPDATE reminders SET text=?, fire_at=?, anchor_at=?, updated_at=? WHERE id=?",
                          (event["title"], _ms(fire), _ms(fire), ts, r["id"]))
    wake()


def for_events(event_ids: list[str]) -> dict[str, int]:
    """event id -> minutes before, for the events that have a pending reminder."""
    if not event_ids:
        return {}
    marks = ",".join("?" * len(event_ids))
    rows = db.connect().execute(
        f"SELECT event_id, before_min FROM reminders WHERE status='pending' AND event_id IN ({marks})", event_ids)
    return {r["event_id"]: r["before_min"] for r in rows}


def cancel_for_event(event_id: str) -> int:
    with db.tx() as c:
        n = c.execute("UPDATE reminders SET status='cancelled', updated_at=? WHERE event_id=? AND status='pending'",
                      (service.now_ms(), event_id)).rowcount
    wake()
    return n


# ── firing ───────────────────────────────────────────────────────────────────
def fire_due(now: datetime | None = None) -> list[dict]:
    """Fire everything due by `now`, once each, and announce it.

    One transaction for the state change and its events, so a crash between
    them cannot leave a reminder marked fired that nobody was told about (or
    told about twice): the events are written with the rows and delivered
    after COMMIT.
    """
    from ..kernel.events import bus

    now = now or service.local_now()
    now_ms = _ms(now)
    fired: list[dict] = []
    events: list[dict] = []
    with db.tx() as c:
        due = c.execute("SELECT * FROM reminders WHERE status='pending' AND fire_at <= ? ORDER BY fire_at",
                        (now_ms,)).fetchall()
        for r in due:
            next_ms = None
            if r["repeat"]:
                next_ms = _ms(next_occurrence(_local(r["anchor_at"]), r["repeat"], now))
            c.execute(
                "UPDATE reminders SET status=?, fire_at=?, fired_at=?, fire_count=fire_count+1, updated_at=?"
                " WHERE id=?",
                ("pending" if next_ms else "done", next_ms or r["fire_at"], now_ms, now_ms, r["id"]),
            )
            task_title = None
            if r["task_id"]:
                row = c.execute("SELECT title FROM tasks WHERE id=?", (r["task_id"],)).fetchone()
                task_title = row["title"] if row else None
            payload = {
                "reminder_id": r["id"], "text": r["text"], "task_id": r["task_id"], "task_title": task_title,
                "scheduled_at": r["fire_at"], "fired_at": now_ms,
                "late": now_ms - r["fire_at"] > LATE_AFTER_MS, "repeat": r["repeat"], "next_at": next_ms,
            }
            events.append(bus.emit("reminder.fired", payload, scope="system", conn=c))
            fired.append(payload)
    bus.deferred_fanout(events)
    for p in fired:
        log.info("reminder fired: %s%s", p["reminder_id"], " (late)" if p["late"] else "")
    return fired


def next_due_ms() -> int | None:
    row = db.connect().execute("SELECT MIN(fire_at) AS t FROM reminders WHERE status='pending'").fetchone()
    return row["t"] if row else None


# ── the loop ─────────────────────────────────────────────────────────────────
_wake = threading.Event()
_stop = threading.Event()
_guard = threading.Lock()
_thread: threading.Thread | None = None


def wake() -> None:
    """Something changed: re-read the next due time now rather than at the next check."""
    _wake.set()


def _loop() -> None:
    try:
        while not _stop.is_set():
            delay = MAX_SLEEP_S
            try:
                fire_due()
                nxt = next_due_ms()
                if nxt is not None:
                    delay = min(MAX_SLEEP_S, max(0.0, (nxt - service.now_ms()) / 1000))
            except Exception:
                # A broken database or a bug must not end reminders for the
                # rest of the session; it is retried on the next check.
                log.exception("reminder check failed")
            _wake.wait(delay)
            _wake.clear()
    finally:
        db.close_connection()


def start() -> None:
    """Once per process; a second call only wakes the running loop."""
    global _thread
    with _guard:
        _stop.clear()
        if _thread is not None and _thread.is_alive():
            _wake.set()
            return
        _thread = threading.Thread(target=_loop, name="primnox2-reminders", daemon=True)
        _thread.start()


def stop(timeout: float = 5.0) -> bool:
    """Stop the loop and wait for it, so nothing writes once shutdown locks the vault."""
    global _thread
    with _guard:
        thread = _thread
        _stop.set()
        _wake.set()
    if thread is None:
        return True
    thread.join(timeout)
    alive = thread.is_alive()
    with _guard:
        if not alive and _thread is thread:
            _thread = None
    return not alive
