"""Relative and absolute times in plain English — "in 20 minutes",
"tomorrow at 5pm", "next friday", "tonight" — resolved against a given now.

Hand-written grammar, deterministic, and tested against a fixed clock.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

_NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty-five": 45,
    "fifty": 50, "sixty": 60, "ninety": 90, "couple": 2, "few": 3,
}
_UNIT_SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800}
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_PARTS = {"morning": 9, "afternoon": 15, "evening": 19, "night": 21, "tonight": 20}

_NUM = r"(\d+(?:\.\d+)?|" + "|".join(sorted(map(re.escape, _NUMBER_WORDS), key=len, reverse=True)) + r")"
_IN = re.compile(rf"\b(?:in|after)\s+(?:a\s+)?{_NUM}?\s*(?:of\s+)?(half\s+an?\s+|half\s+)?"
                 r"(seconds?|minutes?|hours?|days?|weeks?)\b")
_HALF_HOUR = re.compile(r"\b(?:in|after)\s+(?:half\s+an?\s+hour|30\s+minutes)\b")
_CLOCK = re.compile(r"\b(?:at\s+|by\s+|@\s*)?(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)\b"
                    r"|\b(?:at|by|@)\s*(\d{1,2})(?::(\d{2}))?\b(?!\s*(?:minutes?|hours?|days?|%))")
_NOON = re.compile(r"\b(?:at\s+|by\s+)?(noon|midday|midnight)\b")
_DAYWORD = re.compile(r"\b(today|tomorrow|tonight|day after tomorrow)\b")
_WEEKDAY = re.compile(r"\b(?:on\s+|this\s+|next\s+)?(" + "|".join(_WEEKDAYS) + r")\b")
_NEXT_WEEKDAY = re.compile(r"\bnext\s+(" + "|".join(_WEEKDAYS) + r")\b")
_PART = re.compile(r"\b(?:this|tomorrow|in the)\s+(morning|afternoon|evening|night)\b|\b(tonight)\b")
_NEXT_WEEK = re.compile(r"\bnext\s+week\b")


@dataclass(frozen=True)
class When:
    at: datetime
    has_time: bool       # a clock time was given or implied, not only a day
    phrase: str          # the words that said it, for stripping out of the text


def _num(token: str | None) -> float:
    if not token:
        return 1.0
    try:
        return float(token)
    except ValueError:
        return float(_NUMBER_WORDS.get(token, 1))


def parse_when(text: str, now: datetime) -> When | None:
    """The first time expression in normalised text, or None."""
    t = text.lower()
    spans: list[str] = []

    if _HALF_HOUR.search(t):
        m = _HALF_HOUR.search(t)
        return When(now + timedelta(minutes=30), True, m.group(0))
    m = _IN.search(t)
    if m:
        amount = _num(m.group(1))
        if m.group(2):                        # "in half an hour"
            amount = 0.5
        unit = m.group(3).rstrip("s")
        at = now + timedelta(seconds=amount * _UNIT_SECONDS[unit])
        return When(at.replace(microsecond=0), unit in ("second", "minute", "hour"), m.group(0))

    day: datetime | None = None
    hour: int | None = None
    minute = 0
    has_time = False

    m = _DAYWORD.search(t)
    if m:
        spans.append(m.group(0))
        word = m.group(1)
        offset = {"today": 0, "tonight": 0, "tomorrow": 1, "day after tomorrow": 2}[word]
        day = now + timedelta(days=offset)
        if word == "tonight":
            hour, has_time = _PARTS["tonight"], True
    else:
        nm = _NEXT_WEEKDAY.search(t)
        wm = nm or _WEEKDAY.search(t)
        if wm:
            spans.append(wm.group(0))
            target = _WEEKDAYS.index(wm.group(1))
            delta = (target - now.weekday()) % 7
            if delta == 0:
                delta = 7
            day = now + timedelta(days=delta)
        elif _NEXT_WEEK.search(t):
            spans.append(_NEXT_WEEK.search(t).group(0))
            day = now + timedelta(days=7 - now.weekday())       # next Monday

    pm = _PART.search(t)
    if pm:
        part = pm.group(1) or pm.group(2)
        spans.append(pm.group(0))
        hour, has_time = _PARTS[part], True
        if day is None:
            day = now + (timedelta(days=1) if "tomorrow" in pm.group(0) else timedelta())

    nm = _NOON.search(t)
    cm = _CLOCK.search(t)
    if nm:
        spans.append(nm.group(0))
        hour, minute, has_time = (0 if nm.group(1) == "midnight" else 12), 0, True
    elif cm:
        spans.append(cm.group(0).strip())
        if cm.group(1):
            h, mi, ampm = int(cm.group(1)), int(cm.group(2) or 0), cm.group(3)
            if ampm.startswith("p") and h < 12:
                h += 12
            if ampm.startswith("a") and h == 12:
                h = 0
        else:
            h, mi = int(cm.group(4)), int(cm.group(5) or 0)
            # "at 5" with no am/pm almost always means the afternoon
            if 1 <= h <= 7 and (hour is None or hour >= 12):
                h += 12
        if h > 23 or mi > 59:
            return None
        hour, minute, has_time = h, mi, True

    if day is None and hour is None:
        return None
    if day is None:
        day = now
    if hour is None:
        hour = 9
    at = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if at <= now and not _DAYWORD.search(t) and not _WEEKDAY.search(t):
        at += timedelta(days=1)          # "at 7am" said at noon means tomorrow
    return When(at, has_time, max(spans, key=len) if spans else "")


def strip_when(text: str, when: When | None) -> str:
    """Text with the time expression removed — what is left is the 'what'."""
    if not when:
        return text
    out = text
    for rx in (_HALF_HOUR, _IN, _PART, _DAYWORD, _NEXT_WEEKDAY, _WEEKDAY, _NEXT_WEEK, _NOON, _CLOCK):
        out = rx.sub(" ", out)
    return re.sub(r"\s+", " ", out).strip(" ,.")


def describe(at: datetime, now: datetime) -> str:
    """'today at 17:00', 'tomorrow at 09:30', 'Fri 14 Nov at 15:00'."""
    days = (at.date() - now.date()).days
    clock = at.strftime("%H:%M")
    if days == 0:
        delta = at - now
        if timedelta(0) < delta < timedelta(hours=1):
            return f"in {max(1, round(delta.total_seconds() / 60))} min ({clock})"
        return f"today at {clock}"
    if days == 1:
        return f"tomorrow at {clock}"
    if 1 < days < 7:
        return f"{at.strftime('%A')} at {clock}"
    return f"{at.strftime('%a %d %b')} at {clock}"
