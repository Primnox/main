"""Indian addresses, by how they are written.

The model knows "221B Baker Street" and not "Qtr No. 14, Sector 21" or "12, Nehru Colony": the town
was hidden and the house went out (docs/PII_REDTEAM.md, 6 of 35). One such part proves nothing ("Block
3" is in every project plan), so parts are hidden only where a house or a PIN code stands in one run
of commas with a place: then it is somebody's door.
"""
from __future__ import annotations

import re

_NO = r"(?:[ ]?(?:no|number|num)\b\.?)?[ ]?[:#\-]?[ ]?"
_HOUSE = re.compile(
    r"(?i)(?:(?:flat|plot|house|door|qtr|quarter|villa|bungalow|makaan|makan|apartment|apt|shop|khasra|survey|sy)\b\.?" + _NO
    + r"|[hd]\.?[ ]?no\b\.?[ ]?[:#\-]?[ ]?|#[ ]?(?=\d{1,4}(?![0-9a-f])))(?:[a-z][\-/ ]?)?\d[\w/\-]{0,12}(?:[ ]?\([a-z0-9 ]{1,12}\))?")
_BARE = re.compile(r"(?:[A-Za-z][\-/]?)?\d{1,4}(?:[\-/]\d{1,5}){0,4}(?:[\-/]?[A-Za-z])?")
_NUMBERED = re.compile(
    r"(?i)(?:road|street|lane|gali|sector|phase|ward|block|stage|tower|wing)" + _NO + r"(?:\d{1,3}[a-z]?|[ivx]{1,4}|[a-z])"
    r"|\d{1,3}(?:st|nd|rd|th)[ ](?:[a-z]\b[ ])?(?:cross|main|street|lane|floor|block|phase|stage|avenue|road)(?:[ ](?:road|street))?")
_PLACE_WORD = (r"(?:residency|residence|apartments?|enclave|towers?|heights|layout|colony|nagar|vihar|puram|society|villas?|bhavan|bhawan|niwas|nivas|nilayam"
               r"|kunj|marg|chowk|gali|bagh|ganj|palya|palli|peta|pet|guda|wadi|mohalla|basti|road|street|lane|cross|extension|estate|gardens?|complex|township|homes|meadows|chs)")
_PLACE = re.compile(r"(?:(?:[A-Z][\w.'’]*|[A-Z]{2,})[ ]){1,4}(?i:" + _PLACE_WORD + r")\b\.?|[A-Z][a-z]{2,}(?:nagar|puram|palya|palli|guda|wadi|pet|peta|ganj|abad|halli)\b")
_PIN = re.compile(r"(?<![\w.,\-/])[1-9]\d{2}[ ]?\d{3}(?![\w\-/]|[.,]\d)")
_NEAR = re.compile(r"(?i)(?:near|opp|opposite|behind|beside|next to)\b\.?[ ][^,\n]{3,40}")
_PLAIN = re.compile(r"[A-Z][\w.'’]*(?:[ ][A-Z][\w.'’]*){0,3}")
# What an address is cut into. A line break is a comma where the line before had one, or on an envelope.
_CUT = re.compile(r",[ ]?\n?|\n| - (?!\d{3})|;[ ]?")
_LABEL = re.compile(r"(?i)^.{0,40}?(?:\baddress|\badd|\bpata|\bpta|\baddr|\bdeliver to|\bship to|\blives? at|\bstay(?:ing|s)? at|\bliving at|\bmy place|\bchirunama|\bvilasam)"
                    r"(?:[ ](?:is|hai|h))?[ ]?[:\-]?[ ]?")
MAX_PART = 60


def find(text: str) -> list[tuple[int, int, str]]:
    """(start, end, label) of the parts of the addresses in `text`."""
    if not any(ch.isdigit() for ch in text):
        return []
    found: list[tuple[int, int, str]] = []
    run: list[tuple[int, int, str]] = []
    for start, end in _parts(text):
        kinds = _read(text, start, end, first=not run)
        if kinds:
            run += kinds
        else:
            found += _judge(run)
            run = []
    return found + _judge(run)


def _parts(text: str):
    at = 0
    for m in _CUT.finditer(text):
        yield at, m.start()
        at = m.end()
    yield at, len(text)


def _read(text: str, start: int, end: int, first: bool) -> list[tuple[int, int, str]]:
    """What kind of part of an address this is. Empty: none, and the run ends here."""
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1] in " \t\r.":
        end -= 1
    if start == end or end - start > 400:
        return []
    said = text[start:end]
    if (whole := _kind(said)):
        return [(start, end, whole)]
    pin = _PIN.search(said, 0, MAX_PART)
    # "Guntur - 522007 please": what follows the code is the sentence going on.
    if pin and (pin.end() == len(said) or not first):
        before = said[:pin.start()].rstrip(" -–:")
        kind = _kind(before) or ("town" if _PLAIN.fullmatch(before) else "")
        if kind or not before:
            return ([(start, start + len(before), kind)] if kind else []) + [(start + pin.start(), start + pin.end(), "pin")]
    # The first part has the sentence before it on it, and the last the sentence after.
    if first:
        for pattern, kind in ((_HOUSE, "house"), (_PLACE, "place"), (_NUMBERED, "numbered")):
            tail = None
            for m in pattern.finditer(said[-MAX_PART:]):
                tail = m
            if tail and tail.end() == len(said[-MAX_PART:]) and (tail.start() == 0 or said[-MAX_PART:][tail.start() - 1] in " :("):
                return [(end - len(tail.group(0)), end, kind)]
        if (m := _LABEL.match(said)) and (kind := _kind(said[m.end():])):
            return [(start + m.end(), end, kind)]
        return []
    for pattern, kind in ((_HOUSE, "house"), (_NUMBERED, "numbered"), (_PLACE, "place")):
        if (m := pattern.match(said)) and (m.end() == len(said) or not said[m.end()].isalnum()):
            return [(start, start + m.end(), kind), (end, end, "end")]
    return []


def _kind(said: str) -> str:
    if len(said) > MAX_PART:
        return ""
    for pattern, kind in ((_HOUSE, "house"), (_NUMBERED, "numbered"), (_PLACE, "place"), (_BARE, "bare"), (_NEAR, "near"), (_PLAIN, "town")):
        if pattern.fullmatch(said):
            return kind
    return ""


def _judge(run: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    kinds = [k for _, _, k in run]
    placed = kinds.count("place") + kinds.count("numbered")
    door = "house" in kinds or ("bare" in kinds and placed)
    if not ((door and placed) or ("pin" in kinds and (door or placed))):
        return []
    known = [i for i, k in enumerate(kinds) if k in ("house", "place", "numbered", "pin")]
    out = []
    for i, (start, end, kind) in enumerate(run):
        # A town or a bare number only between parts that are sure, or a number just before one.
        inside = known[0] < i < known[-1]
        if kind in ("house", "numbered"):
            out.append((start, end, "SECONDARYADDRESS"))
        elif kind == "place":
            out.append((start, end, "STREET"))
        elif kind == "pin":
            out.append((start, end, "ZIPCODE"))
        elif kind == "bare" and (inside or i + 1 == known[0]):
            out.append((start, end, "BUILDINGNUMBER"))
        elif kind in ("town", "near") and inside:
            out.append((start, end, "STREET"))
    return out
