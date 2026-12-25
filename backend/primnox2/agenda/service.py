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

import json
import logging
import re
import time
from datetime import date, datetime, timedelta

from ..ids import new_id
from ..storage import db
from . import doing, links, rules, when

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
def read(value: str | int | float | None, *, field: str = "time", hint: str = "") -> "tuple[datetime, bool, bool] | None":
    """When `value` is, as an aware local datetime, and whether it said a day and whether it said a time of day.
    An ISO date or date-time, epoch ms, or the person's own words (when.py). `hint`: what it is the time of."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000).astimezone(), True, True
    text = str(value).strip().replace("Z", "+00:00")
    if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        try:
            d = date.fromisoformat(text)
        except ValueError as exc:
            raise EventError(f"{field} {value!r} isn't a date like 2026-09-15.") from exc
        return datetime(d.year, d.month, d.day).astimezone(), True, False
    try:
        # a naive time is taken as local; an aware one converted to it
        return datetime.fromisoformat(text.replace(" ", "T", 1)).astimezone(), True, True
    except ValueError:
        pass
    now = local_now()
    try:
        said = when.read(str(value), now, hint)
    except when.Unclear as exc:
        raise EventError(f"{field}: {exc}") from exc
    if said is None:
        raise EventError(f"{field} {value!r} isn't a date and time like 2026-09-15T15:00.")
    minutes = said.minutes or 0
    # Only a time: the next time the clock says so.
    day = said.day or now.date() + timedelta(days=int(minutes <= now.hour * 60 + now.minute))
    return (datetime(day.year, day.month, day.day, minutes // 60, minutes % 60).astimezone(),
            said.day is not None, said.minutes is not None)


def parse(value: str | int | float | None, *, field: str = "time", hint: str = "") -> datetime | None:
    """`read`, for whoever only needs the moment: a day alone is its midnight."""
    got = read(value, field=field, hint=hint)
    return got[0] if got else None


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def _local(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000).astimezone()


def _finish(value, begin: datetime, timed: bool) -> "tuple[datetime, bool] | None":
    """The end, and whether a time was said. "10pm" is that of the day it starts, or of the night after."""
    got = read(value, field="end")
    if got is None:
        return None
    end, on_a_day, at_a_time = got
    if not on_a_day:
        end = _wall(end, begin.date())
        if end <= begin:
            end = _wall(end, begin.date() + timedelta(days=1))
    if timed and not at_a_time and end.date() == begin.date():
        return None                                         # "Friday 8pm", ending "Friday": nothing said of how long
    return end, at_a_time


def _moved(value, was: datetime, all_day: bool, hint: str = "") -> "tuple[datetime, bool]":
    """A new start for something that has one, and whether a time was said. "9pm" keeps its day and "Saturday" its time:
    moved to a bare "Saturday", an eight o'clock dinner went to midnight."""
    got = read(value, field="start", hint=hint)
    assert got is not None
    begin, on_a_day, at_a_time = got
    if not on_a_day:
        begin = _wall(begin, was.date())
    elif not at_a_time and not all_day:
        begin = _wall(was, begin.date())
    return begin, at_a_time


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
def to_dict(row, rule: dict | None = None, start_ms: int | None = None) -> dict:
    """An event as everything outside this module sees it. `start_ms`: one occurrence of one that repeats,
    whose id then says which ("cal_x@2026-12-30"), so changing or deleting just that one can be asked for."""
    r = dict(row)
    all_day = bool(r["all_day"])
    repeat = (rule or {}).get("repeat")
    start, end = _local(r["starts_at"]), _local(r["ends_at"])
    if start_ms is not None and start_ms != r["starts_at"]:
        at = _local(start_ms)
        if all_day:
            end = _midnight(at.date() + (end.date() - start.date()))
        else:
            end = _local(start_ms + r["ends_at"] - r["starts_at"])
        start = at
    before = rules.lead(r, rule)
    until = (rule or {}).get("repeat_until")
    return {
        "id": f"{r['id']}@{start.date().isoformat()}" if repeat and start_ms is not None else r["id"],
        "source": "local", "calendar": "Primnox", "title": r["title"],
        "start": start.date().isoformat() if all_day else start.isoformat(timespec="minutes"),
        "end": last_day(_ms(end)).isoformat() if all_day else end.isoformat(timespec="minutes"),
        "all_day": all_day, "location": r["location"], "notes": r["notes"],
        "remind_minutes": None if before == rules.NEVER else before,
        "ask": (rule or {}).get("ask"),
        "repeat": repeat, "repeat_until": last_day(until).isoformat() if repeat and until else None,
        "created_at": r["created_at"], "updated_at": r["updated_at"],
    }


def _find(event_id: str) -> tuple[dict, dict | None, int | None]:
    """The row, its rule, and the start of the one occurrence the id names, if it names one."""
    base, _, day = str(event_id).partition("@")
    row = db.connect().execute("SELECT * FROM calendar_events WHERE id=?", (base,)).fetchone()
    rule = rules.of(base) if row else None
    start = None
    if row and day and rule and rule["repeat"]:
        start = rules.start_on(dict(row), rule, day)
    if row is None or (day and start is None):
        raise EventError(f"There is no Primnox calendar event {event_id!r}.")
    return dict(row), rule, start


def get(event_id: str) -> dict | None:
    try:
        return to_dict(*_find(event_id))
    except EventError:
        return None


def _rule_changes(given: dict) -> dict:
    """What was said about repeating and reminding, as the table keeps it. What wasn't said is not in it."""
    out: dict = {}
    try:
        if given.get("remind_minutes") not in (None, ""):
            out["remind_minutes"] = rules.clean_lead(given["remind_minutes"])
        if given.get("repeat") is not None:
            out["repeat"] = rules.clean_repeat(given["repeat"])
    except rules.RuleError as exc:
        raise EventError(str(exc)) from None
    if given.get("repeat_until") is not None:
        last = parse(given["repeat_until"], field="repeat_until")
        out["repeat_until"] = _ms(_midnight(last.date() + timedelta(days=1))) if last else None
    if "repeat" in out and out["repeat"] is None:
        out["repeat_until"], out["skips"] = None, "[]"
    return out


def _prompt(ask) -> str | None:
    try:
        return doing.clean(ask)
    except doing.AskError as exc:
        raise EventError(str(exc)) from None


def _ask(c, event_id: str, prompt: str | None, chat: str | None, now: int) -> None:
    try:
        doing.save(c, event_id, prompt, chat, now)
    except doing.AskError as exc:
        raise EventError(str(exc)) from None


def create(title: str, start, end=None, *, all_day: bool = False, location: str | None = None,
           notes: str | None = None, origin_turn_id: str | None = None, ask: str | None = None,
           ask_in: str | None = None, **more) -> dict:
    """`more`: remind_minutes, repeat and repeat_until (rules.py). `ask`: what Primnox does by itself then, in the
    chat `ask_in` (doing.py); only from the person, or a tool that asked them."""
    title = (title or "").strip()
    if not title:
        raise EventError("An event needs a title.")
    got = read(start, field="start", hint=title)
    if got is None:
        raise EventError("An event needs a start.")
    begin, _, timed = got
    # A day and no time is all day. Until 2026-12-24 that was any start ten characters long: "friday 8pm" is ten, and a
    # dinner lost its time, while "friday 10pm" kept it.
    finish = _finish(end, begin, timed and not all_day)
    if not all_day and not timed and (finish is None or not finish[1]):
        all_day = True
    starts, ends = _span(begin, finish[0] if finish else None, all_day)
    changes, prompt = _rule_changes(more), _prompt(ask)
    if prompt and "remind_minutes" not in changes:
        changes["remind_minutes"] = rules.NEVER          # it says when it is ready
    if changes.get("repeat_until") is not None and changes["repeat_until"] <= starts:
        raise EventError("The last day it repeats is before the event itself.")
    eid, ts = new_id(EVT), now_ms()
    with db.tx() as c:
        c.execute(
            "INSERT INTO calendar_events (id,title,starts_at,ends_at,all_day,location,notes,origin_turn_id,created_at,updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (eid, title, starts, ends, int(all_day), (location or "").strip() or None, (notes or "").strip() or None,
             origin_turn_id, ts, ts),
        )
        rules.save(c, dict(c.execute("SELECT * FROM calendar_events WHERE id=?", (eid,)).fetchone()), ts, **changes)
        if prompt:
            _ask(c, eid, prompt, ask_in, ts)
    return get(eid) or {}


def update(event_id: str, *, all: bool = False, **changes) -> dict:
    """Change what is passed. An id that names one occurrence changes that one and leaves the others, unless
    `all`, or unless the change is to how it repeats, which only the whole series can have."""
    row, rule, occurrence = _find(event_id)
    # What is no different is not a change: the form sends every field, and a note added to a dentist already
    # reminded of set the reminder off again.
    kept = {"remind_minutes": rules.lead(row, rule), **(rule or {"repeat": None, "repeat_until": None})}
    if rule and rule["remind_minutes"] is None:
        kept["remind_minutes"] = rules.lead(row, rule)
    said = {k: v for k, v in _rule_changes(changes).items() if v != kept.get(k)}
    was = (row["starts_at"], row["ends_at"], bool(row["all_day"]))
    if occurrence is not None and not all and "repeat" not in said and "repeat_until" not in said:
        return _update_one(row, rule, occurrence, changes)
    was_all_day = bool(row["all_day"])
    all_day = was_all_day if changes.get("all_day") is None else bool(changes["all_day"])
    given = lambda key: changes.get(key) not in (None, "")

    if given("start") or given("end") or all_day != was_all_day:
        old_start = _local(row["starts_at"])
        old_end = _midnight(last_day(row["ends_at"])) if was_all_day else _local(row["ends_at"])
        here = _local(occurrence) if occurrence is not None else old_start
        begin, at_a_time = _moved(changes["start"], here, all_day, row["title"]) if given("start") else (old_start, False)
        if at_a_time and was_all_day and changes.get("all_day") is None:
            all_day = False                                 # "make it 5pm", of something that was all day
            old_end = old_start + DEFAULT_DURATION
        got = _finish(changes["end"], begin if given("start") else here, not all_day) if given("end") else None
        finish = got[0] if got else None
        if occurrence is not None:
            # "Move them all to four", said of the 30th: the series goes by as much as the 30th did. Taking the
            # 30th's own date would have dropped every one before it.
            by = (begin.date() - here.date()).days if given("start") else 0
            back = timedelta(days=(here.date() - old_start.date()).days)
            if given("start"):
                begin = _wall(begin, begin.date() - back)
            if finish is not None:
                finish = _wall(finish, finish.date() - back)
            if by and rule and rule["skips"] != "[]":
                said["skips"] = json.dumps([(date.fromisoformat(d) + timedelta(days=by)).isoformat()
                                            for d in json.loads(rule["skips"])])
        if finish is None:
            if given("start"):
                # Moving the start keeps the length — "move it to 4pm" means the
                # whole event, not a longer one.
                finish = begin + (old_end - old_start)
            elif not (all_day and not was_all_day):  # else it becomes a one-day event
                finish = old_end
        row["starts_at"], row["ends_at"] = _span(begin, finish, all_day)

    if changes.get("title") is not None:
        if not str(changes["title"]).strip():
            raise EventError("An event needs a title.")
        row["title"] = str(changes["title"]).strip()
    for key in ("location", "notes"):
        if changes.get(key) is not None:
            row[key] = str(changes[key]).strip() or None
    row["all_day"], row["updated_at"] = int(all_day), now_ms()
    with db.tx() as c:
        c.execute(
            "UPDATE calendar_events SET title=?, starts_at=?, ends_at=?, all_day=?, location=?, notes=?, updated_at=?"
            " WHERE id=?",
            (row["title"], row["starts_at"], row["ends_at"], int(all_day), row["location"], row["notes"],
             row["updated_at"], row["id"]),
        )
        # A new name is no reason to be reminded again of something already said.
        if said or was != (row["starts_at"], row["ends_at"], all_day):
            rules.save(c, row, row["updated_at"], **said)
            doing.moved(c, row["id"], row["updated_at"])
        if changes.get("ask") is not None and _prompt(changes["ask"]) != (rule or {}).get("ask"):
            _ask(c, row["id"], _prompt(changes["ask"]), None, row["updated_at"])
    return get(row["id"]) or {}


def _wall(at: datetime, day: date) -> datetime:
    return datetime(day.year, day.month, day.day, at.hour, at.minute).astimezone()


def _skip(c, row: dict, rule: dict, occurrence: int) -> None:
    days = sorted({*json.loads(rule["skips"] or "[]"), rules.key(occurrence)})
    rules.save(c, row, now_ms(), skips=json.dumps(days))


def _update_one(row: dict, rule: dict, occurrence: int, changes: dict) -> dict:
    """This one only: it leaves the series, and goes on as an event of its own."""
    now = to_dict(row, rule, occurrence)
    merged = {k: changes[k] if changes.get(k) is not None else now[k]
              for k in ("title", "start", "end", "all_day", "location", "notes", "remind_minutes")}
    merged["start"], merged["end"] = merged["start"] or now["start"], merged["end"] or now["end"]
    if changes.get("start") not in (None, ""):
        was, length = parse(now["start"]), parse(now["end"]) - parse(now["start"])
        begin, at_a_time = _moved(changes["start"], was, bool(merged["all_day"]), str(merged["title"]))
        if at_a_time and now["all_day"] and changes.get("all_day") is None:
            merged["all_day"], length = False, DEFAULT_DURATION
        merged["start"] = begin.date().isoformat() if merged["all_day"] else begin.isoformat()
        if changes.get("end") in (None, ""):
            merged["end"] = (begin + length).isoformat()
    if changes.get("remind_minutes") in (None, "") and now["remind_minutes"] is None:
        merged["remind_minutes"] = rules.NEVER
    merged["ask"] = changes["ask"] if changes.get("ask") is not None else now["ask"]
    merged["ask_in"] = rule.get("ask_in")
    made = create(merged.pop("title"), merged.pop("start"), merged.pop("end"), all_day=bool(merged.pop("all_day")), **merged)
    with db.tx() as c:
        _skip(c, row, rule, occurrence)
    return made


def delete(event_id: str, *, all: bool = False) -> dict:
    """Take an event out. An id that names one occurrence takes out that one, unless `all`."""
    row, rule, occurrence = _find(event_id)
    event = to_dict(row, rule, occurrence)
    with db.tx() as c:
        if occurrence is not None and not all:
            _skip(c, row, rule, occurrence)
        else:
            c.execute("DELETE FROM calendar_asks WHERE event_id=?", (row["id"],))
            c.execute("DELETE FROM calendar_rules WHERE event_id=?", (row["id"],))
            c.execute("DELETE FROM calendar_events WHERE id=?", (row["id"],))
    return event


def _said_in(events: list[dict], query: str | None) -> list[dict]:
    """Those with every word of the query, in any order and spelling of the joins: "stress lab report" finds
    "Submit stress-lab report"."""
    words = re.findall(r"[a-z0-9]+", (query or "").lower())
    if not words:
        return events
    has = lambda e: set(re.findall(r"[a-z0-9]+", f"{e['title']} {e['location'] or ''} {e['notes'] or ''}".lower()))
    return [e for e in events if has(e).issuperset(words)]


def in_range(start: datetime, end: datetime, query: str | None = None) -> list[dict]:
    begin, finish = _ms(start), _ms(end)
    events: list[dict] = []
    for r in db.connect().execute(
        "SELECT e.*, r.remind_minutes, r.repeat, r.repeat_until, r.skips, a.prompt AS ask FROM calendar_events e"
        " LEFT JOIN calendar_rules r ON r.event_id=e.id LEFT JOIN calendar_asks a ON a.event_id=e.id WHERE e.starts_at < ? AND"
        " (e.ends_at > ? OR (r.repeat IS NOT NULL AND (r.repeat_until IS NULL OR r.repeat_until > ?)))"
        " ORDER BY e.starts_at", (finish, begin, begin - 366 * rules.DAY),
    ).fetchall():
        row = dict(r)
        if not row["repeat"]:
            events.append(to_dict(row, row))
            continue
        length = row["ends_at"] - row["starts_at"]
        # From as far back as one can still be going on, less an hour for a clock change.
        for at in rules.starts(row, row, begin - length - 3_600_000, finish):
            one = to_dict(row, row, at)
            if at + length > begin:
                events.append(one)
    if query:
        events = _said_in(events, query)
        # A daily event found by name is one event to talk about, not the 365 of the coming year: its next one.
        if finish - begin < 60 * rules.DAY:
            return sorted(events, key=lambda e: _sort_key(e["start"]))
        seen: dict[str, dict] = {}
        now = local_now().timestamp()
        for e in events:
            base = e["id"].partition("@")[0]
            if base not in seen or _sort_key(seen[base]["start"]) < now - 86_400:
                seen[base] = e
        events = list(seen.values())
    events.sort(key=lambda e: _sort_key(e["start"]))
    return events


# ── reminders ────────────────────────────────────────────────────────────────
def reminders() -> dict:
    """What to say now, and when to look again. The page asks every few seconds; see rules.due."""
    from ..settings import tunables
    from ..todos import service as todos

    now = now_ms()
    ready = doing.ready()
    if not tunables.get("calendar.reminders"):
        return {"now": now, "next": None, "due": [], "ready": ready}
    said, following = rules.due(now)
    # And what is on the to-do list with a time: one place that says when something has come, and one answer to it.
    to_do, after = todos.due_now(now)
    return {"now": now, "next": min((n for n in (following, after) if n is not None), default=None), "ready": ready,
            "due": [{**to_dict(row, rule, rule["alert_for"]), "for": rule["alert_for"]} for row, rule in said]
            + [{"id": f"{TODO}{t['id']}", "source": "todo", "title": t["text"], "all_day": t["all_day"], "location": None,
                "for": t["due"]} for t in to_do]}


# How a thing to do is named among the reminders.
TODO = "todo:"


def settle(event_id: str, start_ms: int, snooze: int | None = None) -> bool:
    if event_id.startswith(TODO):
        from ..todos import service as todos

        return event_id[len(TODO):].isdigit() and todos.told(int(event_id[len(TODO):]), start_ms, snooze)
    row = db.connect().execute("SELECT * FROM calendar_events WHERE id=?", (event_id.partition("@")[0],)).fetchone()
    return bool(row) and rules.settle(dict(row), start_ms, now_ms(), snooze)


def find(q: str, limit: int = 5) -> list[dict]:
    """For the search box: what is in the calendar by its words, the next first, then what is past. Not Google's
    own, which would be asked over the network at every letter."""
    if not re.search(r"\w", q or ""):
        return []
    now = local_now()
    start, end = now - timedelta(days=366), now + timedelta(days=366)
    found = in_range(start, end, q) + _said_in(links.between(start, end), q)
    at = now.timestamp()
    found.sort(key=lambda e: (_sort_key(e["end"]) < at - 86_400, abs(_sort_key(e["start"]) - at)))
    # A linked calendar's weekly class is one answer, not fifty.
    seen, out = set(), []
    for e in found:
        name = (e["title"].casefold(), e["calendar"])
        if name not in seen:
            seen.add(name)
            out.append(e)
    return out[:limit]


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
    # A calendar connected both ways would say everything twice; that is the person's to see and undo.
    events += _said_in(links.between(start, end), query)
    events.sort(key=lambda e: (_sort_key(e["start"]), e["title"]))
    return {"events": events, "google": google_state, "links": links.all_()}


# What says when in "Sat 26 Dec 20:00 Dinner with Meera", and what says nothing: the rest is its name.
_NOT_THE_NAME = re.compile(
    r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\b\d[\w:.]*\b"
    r"|\b(?:today|tonight|tomorrow|morning|afternoon|evening|night|noon|next|this|the|my|a|an|at|on|in|to|with|for|of|event|appointment|am|pm)\b", re.I)


def called(said: str) -> list[dict]:
    """The events somebody means by a name, and a day if they say one: "dinner", or the line a listing gave, "Sat 26 Dec
    20:00 Dinner with Meera, at Ritz". A real model passed that line as the id and was told there is no such event
    (2026-12-25). Each that repeats is there once, as its next one or the one on the day said."""
    words = lambda text: set(re.findall(r"[^\W_]+", _NOT_THE_NAME.sub(" ", text).lower()))
    now = local_now()
    wanted = words(said)
    if not wanted:
        return []
    try:
        got = when.read(said, now)
    except when.Unclear:
        got = None
    found, series = [], set()
    for e in in_range(now - timedelta(days=1), now + timedelta(days=366)):
        name = words(e["title"])
        if not name or not (name <= wanted or wanted <= name | words(e["location"] or "")):
            continue
        base = e["id"].split("@")[0]
        if got and got.day and parse(e["start"]).date() != got.day:
            continue
        if base in series:
            continue
        series.add(base)
        found.append(e)
    # "Dinner with Meera" is that one, and not the plain "Dinner" as well.
    exact = [e for e in found if words(e["title"]) == wanted]
    return exact if len(exact) == 1 else found


COMING_DAYS, COMING_SHOWN = 7, 8


def prompt() -> str:
    """What is on in the coming week, for every chat, as the to-do list is (todos/service.prompt). Without it a new chat
    said "I don't have a dinner event on your calendar" to "cancel dinner", and had not looked (2026-12-24). From this
    computer only: Google's are fetched, so they are named and not waited for."""
    from ..integrations import google

    now = local_now()
    events = [e for e in in_range(now, now + timedelta(days=COMING_DAYS)) + links.between(now, now + timedelta(days=COMING_DAYS))]
    events.sort(key=lambda e: (_sort_key(e["start"]), e["title"]))
    lines, seen = [], set()
    for e in events:
        again = f" ({rules.REPEATS[e['repeat']]})" if e.get("repeat") else ""
        one = (e["title"], again) if again else e["id"]     # one that comes every day is one line, not seven
        if one in seen:
            continue
        seen.add(one)
        at = parse(e["start"])
        lines.append(f"- {at:%a} {at.day} {at:%b}{'' if e['all_day'] else f' {at:%H:%M}'} {e['title']}"
                     + (f", at {e['location']}" if e.get("location") else "") + again)
    elsewhere = " The user's Google Calendar is not in this: calendar_events reads it too." if google.calendar_ready() else ""
    if not lines:
        return ""
    more = f"\n- and {len(lines) - COMING_SHOWN} more" if len(lines) > COMING_SHOWN else ""
    return ("On the user's calendar in the next seven days:\n" + "\n".join(lines[:COMING_SHOWN]) + more + "\n"
            "calendar_events has the rest. To change or delete one, its name will do." + elsewhere +
            " Don't bring these up unless they bear on what is asked.")


def _sort_key(value: str) -> float:
    try:
        return parse(value).timestamp()
    except (EventError, TypeError):
        return 0.0
