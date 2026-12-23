"""The year of something still to come.

In December a model writes down "Their sister's wedding is on 21 February 2026": the year it is, not the year it
will be (2026-12-23). Read back in January, the wedding was ten months ago. What "is on" a day hasn't been, so a
day of the last twelve months in such a sentence is meant a year later. Nothing else is touched: not what was,
not a birth, not a date without a year.
"""
from __future__ import annotations

import re
from datetime import date

_MONTHS = {m: n for n, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_MONTH = r"(?P<m>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_DATES = [re.compile(p, re.I) for p in (rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? {_MONTH}\.?,? (?P<y>\d{{4}})\b", rf"\b{_MONTH}\.? (?P<d>\d{{1,2}})(?:st|nd|rd|th)?,? (?P<y>\d{{4}})\b", r"\b(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)\b")]
_COMING = re.compile(r"\b(?:is|are|will|has|have|starts?|begins?|leaves?|fl(?:y|ies|ying)|moves?|moving|due|getting|going|plans?|planned|scheduled|booked|upcoming|next|flight|trip|exam|interview|appointment)\b|'s on\b", re.I)
_BEEN = re.compile(r"\b(?:was|were|had|did|been|born|birth\w*|since|from|ago|died|death|anniversary|broke|left|met|got|bought|began|went|made|became|last|former\w*|ex|first|used to|(?!(?:need|planned|scheduled|booked|expected|supposed|excited|worried|allergic|invited|engaged)\b)[a-z]{3,}ed)\b", re.I)


def right_year(text: str, today: "date | None" = None) -> str:
    today = today or date.today()
    out, at = [], 0
    for m in sorted((m for r in _DATES for m in r.finditer(text)), key=lambda m: m.start()):
        if m.start() < at:
            continue
        month = m["m"]
        try:
            day = date(int(m["y"]), int(month) if month.isdigit() else _MONTHS[month[:3].lower()], int(m["d"]))
            later = day.replace(year=day.year + 1)
        except ValueError:                          # 31 February, or 29 February in a year without one
            continue
        begins = max(text.rfind(". ", 0, m.start()) + 1, text.rfind("; ", 0, m.start()) + 1, 0)
        ends = next((i for i in (text.find(". ", m.end()), text.find("; ", m.end())) if i >= 0), len(text))
        sentence = text[begins:m.start()] + " " + text[m.end():ends]
        if (today - day).days > 2 and later > today and _COMING.search(sentence) and not _BEEN.search(sentence):
            out += [text[at:m.start("y")], str(later.year), text[m.end("y"):m.end()]]
            at = m.end()
    return "".join(out) + text[at:]


def right_day(when: "date | None", said: date) -> "date | None":
    """The same for a day the model gave by itself (memory/lately.py), months ago for something that is coming."""
    if when is None or (said - when).days <= 60:
        return when
    try:
        later = when.replace(year=when.year + 1)
    except ValueError:
        return when
    return later if 0 <= (later - said).days <= 300 else when
