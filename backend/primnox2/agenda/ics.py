"""Reading a calendar file (iCalendar, RFC 5545): what Google, Outlook and Apple give at a calendar's link.

Only what a calendar on a screen needs: when, what, where, and which days it comes again. dateutil works the repeating
out, and is already here with pandas. What a file says is somebody else's words: the text goes on a screen and to the
model as data, and a rule that asks for an event every second is taken as one event, not obeyed.
"""
from __future__ import annotations

import io
import logging
import re
from datetime import date, datetime, timedelta, timezone, tzinfo
from functools import lru_cache

log = logging.getLogger("primnox2.agenda")

MOST_EVENTS = 20_000
MOST_SHOWN = 2_000          # occurrences of one calendar in one look
MAX_TEXT = 2_000

_DURATION = re.compile(r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


class NotACalendar(ValueError):
    pass


def _lines(text: str) -> list[str]:
    """A long line is folded: a break and one space. CRLF by the book, bare LF from plenty."""
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def _split(line: str) -> tuple[str, dict, str] | None:
    """NAME;PARAM="a:b";OTHER=c:value. A quoted parameter can hold the colon and semicolon."""
    parts, quoted, start, cut = [], False, 0, -1
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif not quoted and ch == ";":
            parts.append(line[start:i])
            start = i + 1
        elif not quoted and ch == ":":
            parts.append(line[start:i])
            cut = i
            break
    if cut < 0:
        return None
    params = {}
    for p in parts[1:]:
        k, _, v = p.partition("=")
        params[k.strip().upper()] = v.strip().strip('"')
    return parts[0].strip().upper(), params, line[cut + 1:]


def _plain(value: str) -> str:
    out = re.sub(r"\\([nN,;\\])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), value)
    return "".join(ch for ch in out if ch in "\n\t" or ord(ch) >= 32).strip()[:MAX_TEXT]


def _zones(lines: list[str]) -> dict[str, tzinfo]:
    """The time zones the file describes. Outlook's are named as Windows names them ("India Standard Time"),
    which no zone database knows, so the file's own description comes first."""
    block, on = [], False
    for line in lines:
        if line.strip().upper() == "BEGIN:VTIMEZONE":
            on = True
        if on:
            block.append(line)
        if line.strip().upper() == "END:VTIMEZONE":
            on = False
    if not block or len(block) > 20_000:
        return {}
    from dateutil.tz import tzical

    try:
        known = tzical(io.StringIO("\n".join(block) + "\n"))
        return {name: known.get(name) for name in known.keys()}
    except Exception:                                           # noqa: BLE001: a zone it can't read isn't a file it can't
        log.info("a calendar's time zones could not be read", exc_info=True)
        return {}


def _zone(name: str | None, zones: dict[str, tzinfo]) -> tzinfo | None:
    """None is this computer's own time: what a time with no zone means."""
    if not name:
        return None
    if name in zones:
        return zones[name]
    from zoneinfo import ZoneInfo

    try:
        return ZoneInfo(name.rsplit("/", 2)[-2] + "/" + name.rsplit("/", 1)[-1] if name.startswith("/") else name)
    except Exception:                                           # noqa: BLE001
        return None


def _when(value: str, params: dict, zones: dict) -> tuple[datetime | date, tzinfo | None] | None:
    """(the time on the wall there, its zone). A date is a whole day, the same one everywhere."""
    text = value.strip()
    try:
        if re.fullmatch(r"\d{8}", text):
            return datetime.strptime(text, "%Y%m%d").date(), None
        if text.endswith("Z"):
            return datetime.strptime(text, "%Y%m%dT%H%M%SZ"), timezone.utc
        return datetime.strptime(text, "%Y%m%dT%H%M%S"), _zone(params.get("TZID"), zones)
    except ValueError:
        return None


def _length(value: str) -> timedelta | None:
    m = _DURATION.match(value.strip())
    if not m:
        return None
    w, d, h, mi, s = (int(g or 0) for g in m.groups()[1:])
    return timedelta() if m.group(1) == "-" else timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


@lru_cache(maxsize=16)
def parse(text: str) -> tuple[str | None, tuple[dict, ...]]:
    """(the calendar's name, its events). Kept for the last few files: a month is looked at again and again."""
    if not re.search(r"^\s*BEGIN:VCALENDAR", text[:2000].lstrip("\ufeff"), re.I | re.M):
        raise NotACalendar("There is no calendar in that file.")
    lines = _lines(text)
    zones = _zones(lines)
    name, events, stack = None, [], []
    now: dict | None = None
    for line in lines:
        got = _split(line)
        if got is None:
            continue
        prop, params, value = got
        if prop == "BEGIN":
            stack.append(value.strip().upper())
            if stack[-1] == "VEVENT":
                now = {"ex": [], "r": []}
            continue
        if prop == "END":
            if stack:
                stack.pop()
            if value.strip().upper() == "VEVENT" and now is not None:
                if now.get("start") is not None and len(events) < MOST_EVENTS:
                    events.append(now)
                now = None
            continue
        if stack[-1:] == ["VCALENDAR"] and prop == "X-WR-CALNAME":
            name = _plain(value)[:80] or None
        # An alarm inside an event has a DESCRIPTION too.
        if now is None or stack[-1:] != ["VEVENT"]:
            continue
        if prop == "DTSTART":
            at = _when(value, params, zones)
            now["start"], now["zone"] = at if at else (None, None)
        elif prop == "DTEND":
            now["end"] = _when(value, params, zones)
        elif prop == "DURATION":
            now["length"] = _length(value)
        elif prop == "RECURRENCE-ID":
            now["of"] = _when(value, params, zones)
        elif prop in ("EXDATE", "RDATE"):
            now["ex" if prop == "EXDATE" else "r"] += [w for w in (_when(v, params, zones) for v in value.split(",")[:1000]) if w]
        elif prop in ("SUMMARY", "LOCATION", "DESCRIPTION", "UID", "URL"):
            now[prop.lower()] = _plain(value)
        elif prop in ("RRULE", "STATUS"):
            now[prop.lower()] = value.strip().upper()
    return name, tuple(events)


# ── which days ───────────────────────────────────────────────────────────────
def _wall(at: tuple[datetime | date, tzinfo | None], zone: tzinfo | None) -> datetime:
    """A time as the wall says it in `zone`, to be compared with the event's own."""
    when, its = at
    if not isinstance(when, datetime):
        return datetime(when.year, when.month, when.day)
    if its is zone or (its is None and zone is None):
        return when
    return _real(when, its).astimezone(zone).replace(tzinfo=None)


def _real(when: datetime, zone: tzinfo | None) -> datetime:
    return when.replace(tzinfo=zone) if zone is not None else when.astimezone()


def _starts(e: dict, begin: datetime, end: datetime) -> list[datetime]:
    """The starts, as the wall there says them, between two of the wall's times."""
    whole = not isinstance(e["start"], datetime)
    first = datetime(e["start"].year, e["start"].month, e["start"].day) if whole else e["start"]
    rule = e.get("rrule")
    found: set[datetime] = set()
    if rule and "FREQ=" in rule and not re.search(r"FREQ=(SECONDLY|MINUTELY|HOURLY)", rule):
        from dateutil.rrule import rrulestr

        until = re.search(r"UNTIL=(\d{8}(?:T\d{6}Z?)?)", rule)
        if until:
            last = _when(until.group(1), {}, {})
            # A day means to the end of it, and a time with a Z is not this zone's.
            wall = _wall(last, e["zone"]) if last else None
            if wall and not isinstance(last[0], datetime):
                wall += timedelta(hours=23, minutes=59, seconds=59)
            rule = rule.replace(until.group(0), f"UNTIL={wall:%Y%m%dT%H%M%S}" if wall else "COUNT=1")
        base = first
        # A daily event of 2005 is seven thousand steps to today; whole turns of it can be skipped.
        per = {"DAILY": 1, "WEEKLY": 7}.get((re.search(r"FREQ=(\w+)", rule) or [None, ""])[1])
        if per and "COUNT=" not in rule and begin > first:
            turn = per * max(1, int((re.search(r"INTERVAL=(\d{1,4})", rule) or [None, "1"])[1]))
            base = first + timedelta(days=max(0, (begin - first).days // turn - 1) * turn)
        try:
            for at in rrulestr("RRULE:" + rule, dtstart=base).xafter(begin - timedelta(seconds=1), count=MOST_SHOWN):
                if at >= end:
                    break
                found.add(at)
            # DTSTART is the first one, whether or not the rule would have picked it.
        except Exception:                                       # noqa: BLE001: a rule that can't be read leaves the event itself
            log.info("a repeating rule could not be read: %s", rule[:120])
    if begin <= first < end:
        found.add(first)
    found.update(w for w in (_wall(r, e["zone"]) for r in e["r"]) if begin <= w < end)
    return sorted(found - {_wall(x, e["zone"]) for x in e["ex"]})


def between(text: str, start: datetime, end: datetime) -> list[dict]:
    """Every occurrence that touches [start, end), as the calendar's screens want them."""
    _, events = parse(text)
    # One day of a series changed or cancelled is an event of its own that names the day it stands for.
    instead: dict[str, set[datetime]] = {}
    for e in events:
        if e.get("of") and e.get("uid"):
            instead.setdefault(e["uid"], set()).add(_real(_wall(e["of"], e["zone"]), e["zone"]))
    out: list[dict] = []
    for n, e in enumerate(events):
        if e.get("status") == "CANCELLED":
            continue
        whole = not isinstance(e["start"], datetime)
        zone = e["zone"]
        first = datetime(e["start"].year, e["start"].month, e["start"].day) if whole else e["start"]
        length = e.get("length")
        if e.get("end"):
            length = _wall(e["end"], zone) - first
        if length is None or length < timedelta():
            length = timedelta(days=1) if whole else timedelta()
        if whole:
            length = max(length, timedelta(days=1))
        # A day either side: the wall there and the wall here are up to a day apart.
        there = lambda at: at.astimezone(zone).replace(tzinfo=None)
        for at in _starts(e, there(start) - length - timedelta(days=1), there(end) + timedelta(days=1)):
            real = _real(at, None if whole else zone)
            if real >= end or (real + length <= start and not (length == timedelta() and real >= start)):
                continue
            if not e.get("of") and real in instead.get(e.get("uid") or "", ()):
                continue
            here = real.astimezone()
            last = (at + length - timedelta(days=1)).date() if whole else None
            out.append({
                "id": f"{n}@{at:%Y%m%dT%H%M%S}", "title": e.get("summary") or "(no title)",
                "start": at.date().isoformat() if whole else here.isoformat(timespec="minutes"),
                "end": last.isoformat() if whole else (here + length).isoformat(timespec="minutes"),
                "all_day": whole, "location": e.get("location") or None, "notes": e.get("description") or None,
                "url": e["url"] if re.match(r"https?://", e.get("url") or "") else None,
            })
            if len(out) >= MOST_SHOWN:
                return out
    return out
