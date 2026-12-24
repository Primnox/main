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
from . import doing, links, rules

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
    begin = parse(start, field="start")
    if begin is None:
        raise EventError("An event needs a start.")
    if not all_day and isinstance(start, str) and len(start.strip()) == 10 and end in (None, ""):
        all_day = True
    starts, ends = _span(begin, parse(end, field="end"), all_day)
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
        begin = parse(changes.get("start"), field="start") if given("start") else old_start
        finish = parse(changes["end"], field="end") if given("end") else None
        if occurrence is not None:
            # "Move them all to four", said of the 30th: the series goes by as much as the 30th did. Taking the
            # 30th's own date would have dropped every one before it.
            here = _local(occurrence)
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


def _wall(when: datetime, day: date) -> datetime:
    return datetime(day.year, day.month, day.day, when.hour, when.minute).astimezone()


def _skip(c, row: dict, rule: dict, occurrence: int) -> None:
    days = sorted({*json.loads(rule["skips"] or "[]"), rules.key(occurrence)})
    rules.save(c, row, now_ms(), skips=json.dumps(days))


def _update_one(row: dict, rule: dict, occurrence: int, changes: dict) -> dict:
    """This one only: it leaves the series, and goes on as an event of its own."""
    now = to_dict(row, rule, occurrence)
    merged = {k: changes[k] if changes.get(k) is not None else now[k]
              for k in ("title", "start", "end", "all_day", "location", "notes", "remind_minutes")}
    merged["start"], merged["end"] = merged["start"] or now["start"], merged["end"] or now["end"]
    if changes.get("start") not in (None, "") and changes.get("end") in (None, ""):
        length = parse(now["end"]) - parse(now["start"])
        merged["end"] = (parse(changes["start"], field="start") + length).isoformat()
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


def _sort_key(value: str) -> float:
    try:
        return parse(value).timestamp()
    except (EventError, TypeError):
        return 0.0
