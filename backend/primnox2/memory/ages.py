"""How old somebody is now, worked out here and put beside the birth date.

A hosted model never sees a birth date (privacy/mirror.py), so "how old am I?" was answered "it's masked on my
side, I can't do the subtraction" (2026-12-23). It can hand on what it isn't shown: with "28 years old now"
beside the date, hidden like the date, the answer comes out right and neither left the PC. And a small model on
this PC no longer has to count.

Not how many days are left to a birthday: that isn't hidden, and is the date itself to anybody who can add.

And what was so when it was said, and moves on: "Daughter Asha is 3 years old" still said 3 two years later, and "Is looking
for a job" stood there without a word on when (2026-12-24). The age is counted on, and the rest says since when it is known.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from ..cognition import over
from .right_year import _DATES, _MONTH, _MONTHS

_BIRTH = re.compile(r"\b(?:born|birth ?days?|birth ?dates?|date of birth|dob|b-?day)\b", re.I)
_SLASHES = re.compile(r"\b(?P<d>\d{1,2})[/.](?P<m>\d{1,2})[/.](?P<y>\d{4})\b")
_MONTH_YEAR = re.compile(rf"\b{_MONTH}\.?,? (?:of )?(?P<y>\d{{4}})\b", re.I)
_YEAR = re.compile(r"\b(?P<y>(?:19|20)\d\d)\b")


def _month(said: str) -> int:
    return int(said) if said.isdigit() else _MONTHS[said[:3].lower()]


def now(text: str, today: "date | None" = None) -> str:
    """" (28 years old now)" for a fact with a birth in it, or nothing."""
    m = _BIRTH.search(text or "")
    if not m or len(text) > 400:
        return ""
    today = today or date.today()
    try:
        full = next((d for r in (*_DATES, _SLASHES) if (d := r.search(text))), None)
        if full:
            born = date(int(full["y"]), _month(full["m"]), int(full["d"]))
            years, sure = today.year - born.year - ((today.month, today.day) < (born.month, born.day)), True
        elif part := _MONTH_YEAR.search(text):
            years, month = today.year - int(part["y"]), _month(part["m"])
            years, sure = years - (today.month < month), today.month != month
        elif only := _YEAR.search(text):
            years, sure = today.year - int(only["y"]), False
        else:
            return ""
    except (ValueError, KeyError):
        return ""
    if not 0 <= years <= 120 or not sure and years == 0:
        return ""
    return f" ({years} years old now)" if sure else f" ({years - 1} or {years} years old now)"


# ── said some time ago ───────────────────────────────────────────────────────
_AGE = re.compile(r"\b(?:is|turned|turns|aged|age is|age:?) (?P<n>\d{1,3})(?: (?P<unit>years?|months?|weeks?)[- ]old)?(?=\W*$|,|;| and | (?:in|on|with|now|years|months) ?)|\b(?P<n2>\d{1,3})[- ](?P<unit2>year|month|week)s?[- ]old\b", re.I)
_SCHOOL = re.compile(r"\b(?:in|is in|starts?|started) (?:the |their |his |her )?(?:(?:\d{1,2}(?:st|nd|rd|th)|first|second|third|fourth|fifth|final|last) (?:grade|standard|year|semester|class)|(?:class|grade|standard|year|semester) \d{1,2}|kindergarten|nursery|preschool|primary school|middle school|high school|college)\b", re.I)
# "Has an interview at Google on Thursday", kept in December, was still on Thursday in January.
_A_DAY = re.compile(r"\b(?:today|tonight|tomorrow|yesterday|(?:this|next|last|coming) (?:week|weekend|month|year|mon|tues|wednes|thurs|fri|satur|sun)(?:day)?|(?:on|by|until|till) (?:the )?(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b(?! and )", re.I)
_A_DATE = re.compile(r"\b(?:\d{1,2}(?:st|nd|rd|th)? (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d|\d{4}|\d{1,2}[/.]\d{1,2})", re.I)
_TURNED = re.compile(rf"\bturned (?P<n>\d{{1,3}}) (?:in|on) (?:\d{{1,2}}(?:st|nd|rd|th)? )?{_MONTH}\.?,? (?P<y>\d{{4}})\b", re.I)
AGED_AFTER, DATED_AFTER = 183, 90             # days
_LONG_MONTHS = "January February March April May June July August September October November December".split()


def since(text: str, said_ms: "int | None", today: "date | None" = None) -> str:
    """" (said in December 2026: 31 or 32 by now)" for an age that is some time ago, " (said in March 2026)" for what was
    under way then, or nothing."""
    if not said_ms or len(text or "") > 400 or _BIRTH.search(text or ""):
        return ""
    today, said = today or date.today(), datetime.fromtimestamp(said_ms / 1000).date()
    days, when = (today - said).days, f"said in {_LONG_MONTHS[said.month - 1]} {said.year}"
    if days > 0 and _A_DAY.search(text) and not _A_DATE.search(text):
        return f" (said on {said.day} {_LONG_MONTHS[said.month - 1]} {said.year})"
    if days < DATED_AFTER:
        return ""
    if m := _TURNED.search(text):
        years = int(m["n"]) + today.year - int(m["y"]) - (today.month < _month(m["m"]))
        return f" ({years} years old now)" if years != int(m["n"]) and years < 120 else ""
    if m := _AGE.search(text):
        n, unit = int(m["n"] or m["n2"]), (m["unit"] or m["unit2"] or "year").lower()[0]
        if unit != "y":
            months = round((n * (7 if unit == "w" else 30.4) + days) / 30.4)
            return f" ({when}: about {months} months old by now)" if months < 24 else f" ({when}: about {months // 12} years old by now)"
        years = days / 365.25
        if not 0 < n + years < 120 or days < AGED_AFTER:
            return ""
        low = n + int(years)
        return f" ({when}: {low if years % 1 < 0.02 else f'{low} or {low + 1}'} by now)"
    return f" ({when})" if _SCHOOL.search(text) or over.under_way(text) else ""
