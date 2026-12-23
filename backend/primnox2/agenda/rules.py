"""When an event comes again, and when to say so.

Two things a calendar was missing. "Remind me to submit my assignment at 9pm" became a silent entry, and
Primnox told people to set a phone alarm as well (2026-11-22). "Class every Tuesday" became one Tuesday.

They are one module because a reminder is always for ONE occurrence: it is settled for this Tuesday, and
next Tuesday's takes its place. `alert_at` is when to speak next and `alert_for` is the start of the
occurrence it speaks about, so nothing is worked out on a look: `due()` is one indexed query.

Kept in a table of its own (`calendar_rules`), not in columns: the schema version stays where it is, so an
older build still opens this database, and shows a repeating event as its first day.
"""
from __future__ import annotations

import json
import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Iterator

from ..storage import db

MINUTE = 60_000
DAY = 86_400_000
# An event in ten minutes can still be got ready for. An all-day one is said at nine that morning, not at midnight.
DEFAULT_LEAD = 10
MORNING = 9
MAX_LEAD = 60 * 24 * 60          # sixty days
NEVER = -1
# Primnox speaks while it is open. What passed while it was shut is said when it opens, up to this long after:
# a dentist missed this afternoon is worth knowing, last week's is noise.
LATE = 12 * 60 * MINUTE

REPEATS = {"daily": "every day", "weekdays": "every weekday", "weekly": "every week",
           "fortnightly": "every two weeks", "monthly": "every month", "yearly": "every year"}
# A run away query (a daily event asked for over a century) stops here.
MOST = 1000

_WORDS = [
    (r"\bweek ?days?\b|\bworking days?\b|\bmon(day)?\s*(-|–|to)\s*fri(day)?\b", "weekdays"),
    (r"\bfortnight|\b(two|2|other|second)\s*weeks?\b|\bbi-?weekly\b", "fortnightly"),
    (r"\b(mon|tues|wednes|thurs|fri|satur|sun)days?\b", "weekly"),   # before daily: "every friday night"
    (r"\bdaily\b|\bdays?\b|\bnightly\b|\bnights?\b|\bmornings?\b|\bevenings?\b", "daily"),
    (r"\bweek(s|ly)?\b", "weekly"),
    (r"\bmonth(s|ly)?\b", "monthly"),
    (r"\byear(s|ly)?\b|\bannual(ly)?\b|\bbirthdays?\b|\banniversar", "yearly"),
]


class RuleError(ValueError):
    pass


def clean_repeat(value) -> str | None:
    """"weekly", "every tuesday", "each month" as one of REPEATS. "" and "never" mean it happens once."""
    text = str(value or "").strip().lower()
    if text in ("", "none", "never", "no", "once", "false"):
        return None
    if text in REPEATS:
        return text
    # "Every other day" and "every 3 months" are none of these, and every day would be wrong without a word.
    odd = re.search(r"\b(other|second|third|two|three|four|six|[2-9]|\d\d+)\s*(day|month|year|week)", text)
    for pattern, rule in _WORDS:
        if re.search(pattern, text) and (not odd or rule == "fortnightly"):
            return rule
    raise RuleError(f"An event can repeat {', '.join(REPEATS)} or never, not {value!r}.")


def clean_lead(value) -> int | None:
    """Minutes before the start, NEVER for no reminder, None where nothing was said (the default then holds)."""
    if value is None or value == "":
        return None
    if value is False or str(value).strip().lower() in ("none", "never", "no", "off"):
        return NEVER
    try:
        minutes = int(float(value))
    except (TypeError, ValueError):
        raise RuleError(f"A reminder is a number of minutes before the event, not {value!r}.") from None
    return NEVER if minutes < 0 else min(minutes, MAX_LEAD)


# ── when it comes again ──────────────────────────────────────────────────────
def local(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000).astimezone()


def _on(day: date, like: datetime) -> datetime:
    """`day` at the wall-clock time of `like`: a class at nine is at nine on both sides of a clock change."""
    return datetime(day.year, day.month, day.day, like.hour, like.minute, like.second).astimezone()


def _months(day: date, n: int) -> date:
    at = day.year * 12 + day.month - 1 + n
    year, month = at // 12, at % 12 + 1
    # The 31st of a month that has 30 days is its last: rent is still due.
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def _nth(first: date, repeat: str, n: int) -> date:
    if repeat in ("daily", "weekdays"):
        return first + timedelta(days=n)
    if repeat == "weekly":
        return first + timedelta(days=7 * n)
    if repeat == "fortnightly":
        return first + timedelta(days=14 * n)
    return _months(first, n if repeat == "monthly" else 12 * n)


def _step_before(first: date, repeat: str, day: date) -> int:
    """An occurrence number at or before `day`, so a daily event from 2020 doesn't walk through six years."""
    days = (day - first).days
    per = {"daily": 1, "weekdays": 1, "weekly": 7, "fortnightly": 14, "monthly": 32, "yearly": 366}[repeat]
    return max(0, days // per - 1)


def starts(row: dict, rule: dict | None, since_ms: int, before_ms: int | None = None) -> Iterator[int]:
    """Every start of an event at or after `since_ms` (and before `before_ms`), in order."""
    repeat = (rule or {}).get("repeat")
    if not repeat:
        if row["starts_at"] >= since_ms and (before_ms is None or row["starts_at"] < before_ms):
            yield row["starts_at"]
        return
    first = local(row["starts_at"])
    until, skipped = rule.get("repeat_until"), set(json.loads(rule.get("skips") or "[]"))
    n = _step_before(first.date(), repeat, local(max(since_ms, row["starts_at"])).date())
    given = 0
    while given < MOST:
        day = _nth(first.date(), repeat, n)
        n += 1
        at = int(_on(day, first).timestamp() * 1000)
        if (until is not None and at >= until) or (before_ms is not None and at >= before_ms):
            return
        if at < since_ms or day.isoformat() in skipped or (repeat == "weekdays" and day.weekday() > 4):
            continue
        given += 1
        yield at


def key(start_ms: int) -> str:
    """How one occurrence is named: the day it starts, here."""
    return local(start_ms).date().isoformat()


def start_on(row: dict, rule: dict | None, day: str) -> int | None:
    """The start of the occurrence named `day`, if there is one."""
    try:
        midnight = datetime.fromisoformat(day).astimezone()
    except ValueError:
        return None
    begin = int(midnight.timestamp() * 1000)
    end = int((midnight + timedelta(days=1)).timestamp() * 1000)
    return next(starts(row, rule, begin, end), None)


# ── the row beside an event ──────────────────────────────────────────────────
def of(event_id: str, c=None) -> dict | None:
    row = (c or db.connect()).execute(
        "SELECT r.*, a.prompt AS ask, a.conversation_id AS ask_in FROM calendar_rules r"
        " LEFT JOIN calendar_asks a ON a.event_id=r.event_id WHERE r.event_id=?", (event_id,)).fetchone()
    return dict(row) if row else None


def lead(row: dict, rule: dict | None) -> int:
    """Minutes before, or NEVER."""
    said = (rule or {}).get("remind_minutes")
    return said if said is not None else 0 if row["all_day"] else DEFAULT_LEAD


def anchor(start_ms: int, all_day) -> int:
    if not all_day:
        return start_ms
    day = local(start_ms).date()
    return int(datetime(day.year, day.month, day.day, MORNING).astimezone().timestamp() * 1000)


def _next(row: dict, rule: dict, now: int, since: int, *, fresh: bool, oldest: int = 0) -> tuple[int | None, int | None]:
    """(when to speak, about which start) for the first occurrence from `since` on.

    `fresh`: the event was just made or moved. "Remind me in five minutes", with the usual ten minutes'
    notice, would be said at once, about something said a second ago; it is said when it is time instead.
    `oldest`: an occurrence from before then is passed over.
    """
    before = lead(row, rule)
    if before == NEVER:
        return None, None
    for start in starts(row, rule, since):
        at = anchor(start, row["all_day"])
        if at < oldest:
            continue
        said = at - before * MINUTE
        if not fresh or said > now:
            return said, start
        if at > now:
            return at, start
    return None, None


def save(c, row: dict, now: int, **changes) -> None:
    """Write an event's rule and work out its next reminder. `row` is the event as it now is."""
    rule = of(row["id"], c) or {"remind_minutes": None, "repeat": None, "repeat_until": None, "skips": "[]"}
    rule.update(changes)
    at, start = _next(row, rule, now, now - (DAY if row["all_day"] else 0), fresh=True)
    c.execute(
        "INSERT INTO calendar_rules (event_id,remind_minutes,alert_at,alert_for,repeat,repeat_until,skips)"
        " VALUES (?,?,?,?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET remind_minutes=excluded.remind_minutes,"
        " alert_at=excluded.alert_at, alert_for=excluded.alert_for, repeat=excluded.repeat,"
        " repeat_until=excluded.repeat_until, skips=excluded.skips",
        (row["id"], rule["remind_minutes"], at, start, rule["repeat"], rule["repeat_until"], rule["skips"] or "[]"))


def due(now: int) -> tuple[list[tuple[dict, dict]], int | None]:
    """What should be said now, as (event row, rule), oldest first, and when the next one is."""
    conn = db.connect()
    # Events from before there were reminders, and any an older build adds.
    for r in conn.execute("SELECT e.* FROM calendar_events e LEFT JOIN calendar_rules r ON r.event_id=e.id"
                          " WHERE r.event_id IS NULL AND e.starts_at > ?", (now - DAY,)).fetchall():
        with db.tx() as c:
            save(c, dict(r), now)
    out = []
    for r in conn.execute("SELECT e.*, r.alert_at, r.alert_for, r.remind_minutes, r.repeat, r.repeat_until, r.skips"
                          " FROM calendar_rules r JOIN calendar_events e ON e.id=r.event_id"
                          " WHERE r.alert_at <= ? ORDER BY r.alert_at", (now,)).fetchall():
        row = dict(r)
        if max(row["alert_at"], anchor(row["alert_for"], row["all_day"])) < now - LATE:
            # Too long ago to be worth saying. A daily one catches up with the last it can still say.
            at, start = _next(row, row, now, now - LATE - DAY, fresh=False, oldest=now - LATE)
            with db.tx() as c:
                c.execute("UPDATE calendar_rules SET alert_at=?, alert_for=? WHERE event_id=?", (at, start, row["id"]))
            if at is None or at > now:
                continue
            row["alert_at"], row["alert_for"] = at, start
        out.append((row, row))
    following = conn.execute("SELECT MIN(alert_at) FROM calendar_rules WHERE alert_at > ?", (now,)).fetchone()[0]
    return out, following


def settle(row: dict, start_ms: int, now: int, snooze: int | None = None) -> bool:
    """The person has seen the reminder for the occurrence at `start_ms`: say it again in `snooze` minutes, or go
    on to the next one. False when it was already settled, by another window or the phone."""
    with db.tx() as c:
        rule = of(row["id"], c)
        if rule is None or rule["alert_at"] is None or rule["alert_for"] != start_ms:
            return False
        if snooze:
            at, start = now + min(max(int(snooze), 1), MAX_LEAD) * MINUTE, start_ms
        else:
            at, start = _next(row, rule, now, start_ms + 1, fresh=False)
        c.execute("UPDATE calendar_rules SET alert_at=?, alert_for=? WHERE event_id=?", (at, start, row["id"]))
    return True


def describe(event: dict, *, full: bool = False) -> str:
    """"repeats every week until 3 March; reminder 30 minutes before", for the model. The usual reminder is left out
    unless `full`: said of forty events in a listing it is forty lines about nothing."""
    parts = []
    if event.get("repeat"):
        parts.append("repeats " + REPEATS[event["repeat"]] + (f" until {event['repeat_until']}" if event.get("repeat_until") else ""))
    minutes = event.get("remind_minutes")
    if not full and minutes == (0 if event["all_day"] else DEFAULT_LEAD):
        pass
    elif minutes is None:
        parts.append("no reminder")
    elif event["all_day"]:
        days = minutes // 1440
        parts.append(f"reminder at 09:00 {'that day' if not days else 'the day before' if days == 1 else f'{days} days before'}")
    else:
        parts.append("reminder when it starts" if minutes == 0 else f"reminder {minutes} minutes before")
    return "; ".join(parts)
