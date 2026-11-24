"""Primnox's own calendar, and the one view of it that includes Google's.

Times are stored as UTC epoch milliseconds and always read back in this
device's local time, because that is the only time zone the person at the
keyboard means when they say "3pm". A time written without an offset is
taken as local, for the same reason.

An all-day event is stored the way Google, iCalendar and Outlook store it —
local midnight to the midnight AFTER its last day — but everything outside
this module speaks in its LAST DAY, inclusive: "the 15th to the 17th" is
start 15, end 17. That is how a person and a model both say it, and doing the
conversion in one place is what keeps Google's exclusive end dates and ours
from drifting a day apart on screen.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import date, datetime, timedelta

from ..ids import new_id
from ..storage import db

log = logging.getLogger("primnox2.agenda")

EVT = "cal"
DEFAULT_DURATION = timedelta(hours=1)


class EventError(ValueError):
    pass


def now_ms() -> int:
    return int(time.time() * 1000)


def local_now() -> datetime:
    return datetime.now().astimezone()


# ── time parsing ─────────────────────────────────────────────────────────────
def parse(value: str | int | float | None, *, field: str = "time") -> datetime | None:
    """An ISO date or date-time (or epoch ms) as an aware local datetime."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000).astimezone()
    text = str(value).strip().replace("Z", "+00:00")
    if len(text) == 10:
        try:
            d = date.fromisoformat(text)
        except ValueError as exc:
            natural = _natural(text, field=field)   # "monday 9am" is ten characters too
            if natural is not None:
                return natural
            raise EventError(f"{field} {value!r} isn't a date like 2026-09-15.") from exc
        return datetime(d.year, d.month, d.day).astimezone()
    try:
        dt = datetime.fromisoformat(text.replace(" ", "T", 1))
    except ValueError as exc:
        natural = _natural(text, field=field)
        if natural is not None:
            return natural
        raise EventError(f"{field} {value!r} isn't a date and time like 2026-09-15T15:00.") from exc
    return dt.astimezone()          # a naive time is taken as local; an aware one converted to it


# Everyday dates, read here on the user's computer. Measured 2026-11-24
# (RV-038): with the Privacy Mirror on, "add my dbms viva on friday 28 november
# at 10am" reached the cloud model as "... on §DATE_1§ at 10am". It cannot turn
# a placeholder into 2026-11-28, so it passed "§DATE_1§T10:00", which was
# rehydrated to "friday 28 novemberT10:00" and refused, and the turn ended
# asking the user for the date twice. Understanding the user's own words here
# lets the model pass the placeholder through without ever seeing the date.
_MONTHS = {m: i for i, names in enumerate(
    [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",),
     ("jun", "june"), ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"),
     ("oct", "october"), ("nov", "november"), ("dec", "december")], 1) for m in names}
_WEEKDAYS = {d: i for i, names in enumerate(
    [("mon", "monday"), ("tue", "tues", "tuesday"), ("wed", "wednesday"), ("thu", "thur", "thurs", "thursday"),
     ("fri", "friday"), ("sat", "saturday"), ("sun", "sunday")]) for d in names}
_MONTH_ALT = "|".join(sorted(_MONTHS, key=len, reverse=True))
_TIME_RE = re.compile(r"(?:\bat\s+|t)?(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\s*$", re.I)
_DAY_MONTH_RE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_ALT})\.?(?:,?\s+(\d{{4}}))?\b", re.I)
_MONTH_DAY_RE = re.compile(rf"\b({_MONTH_ALT})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.I)


def _natural(text: str, *, field: str) -> "datetime | None":
    """'friday 28 november', '28 nov 2026', 'tomorrow 10am', 'next monday
    at 7:30 pm' as an aware local datetime, or None if it is none of these."""
    low = " ".join(text.lower().replace(",", " ").split())
    hour = minute = None
    m = _TIME_RE.search(low)
    if m and (m.group(3) or m.group(2) or low[max(0, m.start()):m.start() + 1] == "t" or " at " in f" {low} "):
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        if h <= 23 and mi <= 59:
            hour, minute = h, mi
            low = low[:m.start()].strip()
    today = local_now().date()
    day: "date | None" = None
    dm, md = _DAY_MONTH_RE.search(low), _MONTH_DAY_RE.search(low)
    if dm or md:
        d_s, mon_s, y_s = (dm.group(1), dm.group(2), dm.group(3)) if dm else (md.group(2), md.group(1), md.group(3))
        year = int(y_s) if y_s else today.year
        try:
            day = date(year, _MONTHS[mon_s.lower().rstrip(".")], int(d_s))
        except ValueError as exc:
            raise EventError(f"{field}: {int(d_s)} {mon_s.title()} doesn't exist. Which date did you mean?") from exc
        if not y_s and day < today:
            try:
                day = day.replace(year=year + 1)
            except ValueError:
                pass
    elif re.search(r"\bday after tomorrow\b", low):
        day = today + timedelta(days=2)
    elif re.search(r"\btomorrow\b|\btmrw\b", low):
        day = today + timedelta(days=1)
    elif re.search(r"\btoday\b|\btonight\b", low):
        day = today
    else:
        wd = next((_WEEKDAYS[w] for w in re.findall(r"[a-z]+", low) if w in _WEEKDAYS), None)
        if wd is not None:
            ahead = (wd - today.weekday()) % 7
            if re.search(r"\bnext\b", low):
                ahead = ahead or 7
            elif ahead == 0:
                # Today's own weekday means today while the time is still
                # ahead ("tue 5pm" said on a Tuesday morning), else next week.
                now = local_now()
                later_today = hour is not None and (hour, minute or 0) > (now.hour, now.minute)
                ahead = 0 if later_today else 7
            day = today + timedelta(days=ahead)
    if day is None:
        return None
    return datetime(day.year, day.month, day.day, hour or 0, minute or 0).astimezone()


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def _local(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000).astimezone()


def _midnight(d: date) -> datetime:
    return datetime(d.year, d.month, d.day).astimezone()


def _span(start: datetime, end: datetime | None, all_day: bool) -> tuple[int, int]:
    """Storage span from user-facing start/end (for all-day: first and last day)."""
    if all_day:
        last = (end or start).date()
        if last < start.date():
            raise EventError("The event ends before it starts.")
        return _ms(_midnight(start.date())), _ms(_midnight(last + timedelta(days=1)))
    stop = end or start + DEFAULT_DURATION
    if stop < start:
        raise EventError("The event ends before it starts.")
    return _ms(start), _ms(stop)


def last_day(ends_at_ms: int) -> date:
    # Noon of the day before the stored midnight: immune to a DST hour.
    return (_local(ends_at_ms) - timedelta(hours=12)).date()


# ── rows ─────────────────────────────────────────────────────────────────────
def to_dict(row) -> dict:
    r = dict(row)
    all_day = bool(r["all_day"])
    start, end = _local(r["starts_at"]), _local(r["ends_at"])
    return {
        "id": r["id"], "source": "local", "calendar": "Primnox", "title": r["title"],
        "start": start.date().isoformat() if all_day else start.isoformat(timespec="minutes"),
        "end": last_day(r["ends_at"]).isoformat() if all_day else end.isoformat(timespec="minutes"),
        "all_day": all_day, "location": r["location"], "notes": r["notes"],
        "created_at": r["created_at"], "updated_at": r["updated_at"],
    }


def get(event_id: str) -> dict | None:
    row = db.connect().execute("SELECT * FROM calendar_events WHERE id=?", (event_id,)).fetchone()
    return to_dict(row) if row else None


def create(title: str, start, end=None, *, all_day: bool = False, location: str | None = None,
           notes: str | None = None, origin_turn_id: str | None = None) -> dict:
    title = (title or "").strip()
    if not title:
        raise EventError("An event needs a title.")
    begin = parse(start, field="start")
    if begin is None:
        raise EventError("An event needs a start.")
    if not all_day and isinstance(start, str) and len(start.strip()) == 10 and end in (None, ""):
        all_day = True
    starts, ends = _span(begin, parse(end, field="end"), all_day)
    eid, ts = new_id(EVT), now_ms()
    with db.tx() as c:
        c.execute(
            "INSERT INTO calendar_events (id,title,starts_at,ends_at,all_day,location,notes,origin_turn_id,created_at,updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (eid, title, starts, ends, int(all_day), (location or "").strip() or None, (notes or "").strip() or None,
             origin_turn_id, ts, ts),
        )
    return get(eid) or {}


def update(event_id: str, **changes) -> dict:
    current = db.connect().execute("SELECT * FROM calendar_events WHERE id=?", (event_id,)).fetchone()
    if current is None:
        raise EventError(f"There is no Primnox calendar event {event_id!r}.")
    row = dict(current)
    was_all_day = bool(row["all_day"])
    all_day = was_all_day if changes.get("all_day") is None else bool(changes["all_day"])
    given = lambda key: changes.get(key) not in (None, "")

    if given("start") or given("end") or all_day != was_all_day:
        old_start = _local(row["starts_at"])
        old_end = _midnight(last_day(row["ends_at"])) if was_all_day else _local(row["ends_at"])
        begin = parse(changes.get("start"), field="start") if given("start") else old_start
        if given("end"):
            finish = parse(changes["end"], field="end")
        elif given("start"):
            # Moving the start keeps the length — "move it to 4pm" means the
            # whole event, not a longer one.
            finish = begin + (old_end - old_start)
        elif all_day and not was_all_day:
            finish = None                       # becomes a one-day event
        else:
            finish = old_end
        row["starts_at"], row["ends_at"] = _span(begin, finish, all_day)

    if changes.get("title") is not None:
        if not str(changes["title"]).strip():
            raise EventError("An event needs a title.")
        row["title"] = str(changes["title"]).strip()
    for key in ("location", "notes"):
        if changes.get(key) is not None:
            row[key] = str(changes[key]).strip() or None
    with db.tx() as c:
        c.execute(
            "UPDATE calendar_events SET title=?, starts_at=?, ends_at=?, all_day=?, location=?, notes=?, updated_at=?"
            " WHERE id=?",
            (row["title"], row["starts_at"], row["ends_at"], int(all_day), row["location"], row["notes"], now_ms(), event_id),
        )
    return get(event_id) or {}


def delete(event_id: str) -> dict:
    event = get(event_id)
    if event is None:
        raise EventError(f"There is no Primnox calendar event {event_id!r}.")
    with db.tx() as c:
        c.execute("DELETE FROM calendar_events WHERE id=?", (event_id,))
    return event


def in_range(start: datetime, end: datetime, query: str | None = None) -> list[dict]:
    rows = db.connect().execute(
        "SELECT * FROM calendar_events WHERE starts_at < ? AND ends_at > ? ORDER BY starts_at",
        (_ms(end), _ms(start)),
    ).fetchall()
    events = [to_dict(r) for r in rows]
    if query:
        # Every word of the query, in any order and spelling of the joins:
        # "stress lab report" finds "Submit stress-lab report".
        words = re.findall(r"[a-z0-9]+", query.lower())
        def has_all(e: dict) -> bool:
            text = set(re.findall(r"[a-z0-9]+", f"{e['title']} {e['location'] or ''} {e['notes'] or ''}".lower()))
            return all(w in text for w in words)
        events = [e for e in events if has_all(e)]
    return events


def combined(start: datetime, end: datetime, query: str | None = None) -> dict:
    """Primnox's events and, if connected, Google's — with Google's failure
    reported rather than hidden, so an empty week is never mistaken for a
    calendar that couldn't be read."""
    from ..integrations import google
    from ..integrations.net import IntegrationError

    events = in_range(start, end, query)
    google_state: dict = {"connected": google.calendar_ready()}
    if google_state["connected"]:
        try:
            events += google.calendar_events(start, end, query)
        except IntegrationError as exc:
            google_state["error"] = str(exc)
    events.sort(key=lambda e: (_sort_key(e["start"]), e["title"]))
    return {"events": events, "google": google_state}


def _sort_key(value: str) -> float:
    try:
        return parse(value).timestamp()
    except (EventError, TypeError):
        return 0.0
