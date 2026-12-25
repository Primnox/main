"""When something is, in the words people use: "by the 30th", "8pm friday", "tomorrow at 5", "in two weeks".

A model turns most of these into 2026-12-30T17:00 itself. It can't when the Privacy Mirror has hidden the date: it is sent
"by §DATE_1§" and passes that on, and what comes back here is the person's own words. Measured 2026-12-24 with a real model:
of 42 everyday ways to say when, 18 were refused ("due 'the 30th' isn't a date": the model dropped the date and the to-do had
none), and some were read as another time without a word: "8pm friday" was midnight, "tomorrow at 5" five in the morning.

The rules are those of the box people type in (frontend app/calendar/said.ts): the same words mean the same time in both.
"""
from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta


class Unclear(ValueError):
    """A date that could be two, or that there isn't."""


@dataclass(frozen=True)
class When:
    """What was said of it. No day: only a time was. No time: only a day was."""
    day: "date | None"
    minutes: "int | None"           # since midnight


_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?"
          r"|nov(?:ember)?|dec(?:ember)?)\.?")
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DAY = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?s?"
_NTH = r"(\d{1,2})(?:st|nd|rd|th)?"
_YEAR = r"(?:,?\s+(\d{4}))?"
_NUMBER = r"(\d+(?:\.\d+)?|an?|one|two|three|four|five|six|seven|eight|nine|ten|half an?|a couple of)"
_COUNT = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "half a": 0.5, "half an": 0.5, "a couple of": 2}
# A part of the day, by what it is called here and in Hindi, and the hour it stands for with no time said.
_PARTS = {"morning": 9, "subah": 9, "afternoon": 15, "dopahar": 15, "evening": 19, "shaam": 19, "sham": 19, "tonight": 20,
          "night": 20, "raat": 20}
_LATE = frozenset(p for p, h in _PARTS.items() if h > 12)
# What is done in the evening, when somebody says "at 8".
_EVENING = re.compile(r"\b(?:dinner|supper|drinks?|party|movie|film|concert|gig|show|date|bar|theatre|theater|play)\b", re.I)
_FEASTS = ((r"christmas eve|xmas eve", 12, 24), (r"christmas|xmas", 12, 25), (r"new year'?s? eve", 12, 31), (r"new year'?s?(?: day)?", 1, 1))


def _number(word: str) -> float:
    word = " ".join(word.split())
    return _COUNT[word] if word in _COUNT else float(word)


class _Words:
    """The words, each taken out once it is read, so that nothing is read twice: "dec 8pm" has no 8th in it."""

    def __init__(self, text: str) -> None:
        self.left = f" {' '.join(text.lower().replace('’', chr(39)).replace(',', ' ').split())} "

    def take(self, pattern: str) -> "re.Match | None":
        m = re.search(rf"(?<![\w/.:-]){pattern}(?![\w/:]|\.\d)", self.left)
        if m:
            self.left = f"{self.left[:m.start()]} {self.left[m.end():]}"
        return m


def _dated(year: int, month: int, day: int) -> date:
    try:
        return date(year, month, day)
    except ValueError as exc:
        name = _MONTHS[month - 1].title() if 1 <= month <= 12 else str(month)
        raise Unclear(f"{day} {name} doesn't exist. Which date did you mean?") from exc


def _in_year(month: int, day: int, year: "str | None", today: date) -> date:
    """That day of this year, or of the next once it has gone by."""
    if year:
        return _dated(int(year) + (2000 if len(year) == 2 else 0), month, day)
    for y in range(today.year, today.year + 5):             # 29 February waits for its year
        if day <= monthrange(y, month)[1] and date(y, month, day) >= today:
            return date(y, month, day)
    return _dated(today.year, month, day)


def _nth(day: int, today: date) -> date:
    """"The 30th": the next one there is, today's included."""
    if not 1 <= day <= 31:
        raise Unclear(f"There is no {day}th of a month. Which date did you mean?")
    year, month = today.year, today.month
    while day > monthrange(year, month)[1] or date(year, month, day) < today:
        year, month = (year, month + 1) if month < 12 else (year + 1, 1)
    return date(year, month, day)


def _day(w: _Words, today: date) -> "tuple[date | None, bool]":
    """Which day, and whether it is this week's own day of that name (today), which may be over."""
    if m := w.take(r"(\d{4})-(\d{1,2})-(\d{1,2})"):
        return _dated(int(m[1]), int(m[2]), int(m[3])), False
    if m := w.take(rf"{_NTH}(?: of)? ({_MONTH}){_YEAR}"):
        return _in_year(_MONTHS.index(m[2][:3]) + 1, int(m[1]), m[3], today), False
    if m := w.take(rf"({_MONTH}) (?:the )?{_NTH}{_YEAR}"):
        return _in_year(_MONTHS.index(m[1][:3]) + 1, int(m[2]), m[3], today), False
    if m := w.take(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}|\d{2}))?"):
        a, b = int(m[1]), int(m[2])
        if a <= 12 and b <= 12 and a != b:
            raise Unclear(f"{m[0].strip()} could be {a} {_MONTHS[b - 1].title()} or {b} {_MONTHS[a - 1].title()}. Which one is meant? Decide from what was said, or ask.")
        day, month = (a, b) if a > 12 or a == b else (b, a)
        if month > 12:
            raise Unclear(f"{m[0].strip()} isn't a date. Which one is meant?")
        return _in_year(month, day, m[3], today), False
    if w.take(r"(?:the )?day after (?:tomorrow|tmrw)|parson?"):
        return today + timedelta(days=2), False
    if w.take(r"(?:tomorr?ow|tommorr?ow|tmrw|tmr|kal)"):
        return today + timedelta(days=1), False
    if w.take(r"(?:today|aaj)"):
        return today, False
    for name, month, day in _FEASTS:
        if w.take(rf"(?:{name})"):
            return _in_year(month, day, None, today), False
    # "In" or "from now" says it is counted from today: "not a day" is no date.
    if m := w.take(rf"in {_NUMBER} (day|week|month)s?") or w.take(rf"{_NUMBER} (day|week|month)s? from (?:now|today)"):
        n = round(_number(m[1])) or 1
        if m[2] != "month":
            return today + timedelta(days=n * (7 if m[2] == "week" else 1)), False
        year, month = today.year + (today.month - 1 + n) // 12, (today.month - 1 + n) % 12 + 1
        return date(year, month, min(today.day, monthrange(year, month)[1])), False
    if w.take(r"(?:the )?(?:end of (?:the |this )?month|month[ -]?end)"):
        return today.replace(day=monthrange(today.year, today.month)[1]), False
    if w.take(r"(?:the )?end of (?:the |this )?week|(?:this |the )?weekend"):
        return today + timedelta(days=(5 - today.weekday()) % 7), False
    if m := w.take(rf"({_DAY}) week") or w.take(rf"(?:a )?week on ({_DAY})"):      # "Friday week": the one after this one
        return today + timedelta(days=(_DAYS.index(m[1][:3]) - today.weekday()) % 7 + 7), False
    if m := w.take(rf"(next |this |coming )?({_DAY})"):
        on = _DAYS.index(m[2][:3])
        if m[1] == "next ":                                  # of the week after this one, which begins on Sunday
            return today + timedelta(days=7 - (today.weekday() + 1) % 7 + (on + 1) % 7), False
        ahead = (on - today.weekday()) % 7
        return today + timedelta(days=ahead), ahead == 0
    if w.take(r"next week"):
        return today + timedelta(days=7), False
    if w.take(r"next month"):
        return (today.replace(day=1) + timedelta(days=32)).replace(day=1), False
    if m := w.take(r"(\d{1,2})(?:st|nd|rd|th)"):
        return _nth(int(m[1]), today), False
    return None, False


def read(text: str, now: datetime, hint: str = "") -> "When | None":
    """What `text` says of when, or None if it says nothing of it. `hint`: what it is, for which half of the day is
    meant ("dinner at 8"). Raises Unclear for a date that could be two or that there isn't."""
    w = _Words(text)
    today = now.date()
    if m := (w.take(rf"in {_NUMBER} ?(min(?:ute)?s?|h(?:ou)?rs?)")
             or w.take(rf"{_NUMBER} ?(min(?:ute)?s?|h(?:ou)?rs?) from now")):
        at = now + timedelta(minutes=_number(m[1]) * (1 if m[2].startswith("m") else 60))
        up = -(-(at.hour * 60 + at.minute) // 5) * 5         # to the next five minutes
        return When(at.date() + timedelta(days=up // 1440), up % 1440)

    # The time first where it can't be anything else, so that "25 dec 8pm" has only one number left for the day.
    exact = bool(re.match(r"\s*\d{4}-\d\d?-\d\d?\b", w.left))
    part = next((m[1] for m in [w.take(rf"(?:in the |this |at )?({'|'.join(_PARTS)})")] if m), None)
    tonight = part == "tonight"
    clock = None                                            # hour, minutes, am or pm
    if m := re.search(r"(?<=[a-z\d])t(\d\d?):(\d\d)(?::\d\d)?\s*$", w.left):      # "friday 28 novemberT10:00": theirs and a time of its own
        clock, w.left = (int(m[1]), int(m[2]), None), w.left[:m.start()] + " "
        exact = True
    elif m := w.take(r"(?:at |by )?(noon|midday|midnight)"):
        clock, exact = (0 if m[1] == "midnight" else 12, 0, None), True
    elif m := w.take(r"(?:at |from |between )?(\d{1,2})(?:[:.]([0-5]\d))? ?(?:-|–|to|until|till|and) ?(\d{1,2})(?:[:.][0-5]\d)? ?(am|pm|a\.m\.?|p\.m\.?)"):
        # "5 to 6pm" starts in the afternoon, "9 to 5pm" doesn't.
        half = m[4][0]
        clock = (int(m[1]), int(m[2] or 0), "a" if half == "p" and int(m[1]) % 12 > int(m[3]) % 12 else half)
    elif m := w.take(r"(?:at |by |from |@ ?)?(\d{1,2})(?:[:.]([0-5]\d))? ?(am|pm|a\.m\.?|p\.m\.?|o'?clock|baje)"):
        clock = (int(m[1]), int(m[2] or 0), m[3][0] if m[3][0] in "ap" else None)
    elif m := w.take(r"(?:at |by |from |@ ?)?(\d{1,2}):([0-5]\d)(?::\d\d)?"):
        clock = (int(m[1]), int(m[2]), None)
        exact = exact or m[1].startswith("0")
    elif m := w.take(rf"(?:at|by|from|@) ?(\d{{1,2}})(?! ?(?:st|nd|rd|th|/|-|of|{_MONTH}))"):
        clock = (int(m[1]), 0, None)
    day, todays = _day(w, today)

    minutes = None
    if clock:
        h, mm, half = clock
        if h > 23 or (half and not 1 <= h <= 12):
            raise Unclear(f"{h}:{mm:02d} isn't a time of day. Which time is meant?")
        if half:
            h = h % 12 + (12 if half == "p" else 0)
        elif not exact and 0 < h < 12 and part not in ("morning", "subah"):
            # With no morning or afternoon said, 1 to 7 are after noon, and what is done in the evening is in the evening.
            if part in _LATE or h < 8 or _EVENING.search(hint or ""):
                h += 12
            elif day is None and h * 60 + mm <= now.hour * 60 + now.minute < (h + 12) * 60 + mm:
                h += 12                                     # "at 9", said at ten in the morning, is tonight
        minutes = h * 60 + mm
    elif part:
        minutes = _PARTS[part] * 60
    if day is None and (tonight or (part and re.search(rf"\bthis {part}\b", text.lower()))):
        day = today
    if todays and not (minutes is not None and minutes > now.hour * 60 + now.minute):
        # Today's own weekday is today while the time is still ahead ("tue 5pm" said on a Tuesday morning), else next week.
        day += timedelta(days=7)
    return None if day is None and minutes is None else When(day, minutes)
