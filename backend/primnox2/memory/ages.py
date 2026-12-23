"""How old somebody is now, worked out here and put beside the birth date.

A hosted model never sees a birth date (privacy/mirror.py), so "how old am I?" was answered "it's masked on my
side, I can't do the subtraction" (2026-12-23). It can hand on what it isn't shown: with "28 years old now"
beside the date, hidden like the date, the answer comes out right and neither left the PC. And a small model on
this PC no longer has to count.

Not how many days are left to a birthday: that isn't hidden, and is the date itself to anybody who can add.
"""
from __future__ import annotations

import re
from datetime import date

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
