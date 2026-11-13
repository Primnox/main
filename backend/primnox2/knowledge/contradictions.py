"""Facts that disagree across the documents you gave Primnox (launch-video gap 6).

"CONTRADICTION DETECTED" between two knowledge-graph nodes: until this, the
only disagreement Primnox looked for was a chat against a stored memory. Two
uploaded files that state different budgets for the same project sat side by
side in search results, and whichever was retrieved first was believed.

Deterministic, no model call, run over the extracted text of uploaded
documents. Three shapes, each narrow on purpose, because a false alarm here
says one of the user's own files is wrong:

  value      "the budget for Atlas is $50,000" against "...is $75,000": an
             attribute of a named thing (cognition/conflict.py's own pattern)
             with two values.

  number     the same sentence with a different figure: "Atlas launches with
             12 engineers" / "...with 15 engineers". A year is context, not
             the value, when the sentence has another number, so "In 2023
             revenue was $5M" and "In 2024 revenue was $6M" do not clash.

  negation   the same claim, asserted in one and denied in the other:
             "Atlas supports SSO" / "Atlas does not support SSO".

Only between two DIFFERENT documents: a file that revises itself ("was 10,
now 12") is not contradicting anything.
"""
from __future__ import annotations

import hashlib
import re
import threading
from dataclasses import asdict, dataclass

from ..cognition import conflict
from ..storage import db

DOCUMENT_KINDS = ("pdf", "docx", "pptx", "xlsx", "text")
MAX_SENTENCE = 320
MAX_PER_DOCUMENT = 2_000
SAME_CLAIM = 0.8       # content-word overlap for "the same sentence"

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])|\n{2,}|\n(?=\s*[-*•\d])")
_NUMBER_RE = re.compile(r"(?<![\w.])[$€£₹]?\d[\d,]*(?:\.\d+)?(?:\s?(?:%|k|m|bn|million|billion|thousand|lakh|crore))?(?![\w])",
                        re.I)
_YEAR_RE = re.compile(r"^(?:19|20)\d\d$")
_NEGATION_RE = re.compile(r"\b(?:not|no longer|never|cannot|can't|doesn't|don't|isn't|aren't|wasn't|"
                          r"weren't|won't|does not|do not|is not|are not|was not|were not|will not)\b", re.I)
_WORD_RE = re.compile(r"[a-z][a-z\-']+", re.I)
_FILLER = frozenset("the a an and or of to in on at for with from by as is are was were be been "
                    "it its this that these those has have had will would can could should".split())


@dataclass(frozen=True)
class Side:
    asset_id: str
    name: str
    text: str


@dataclass(frozen=True)
class Contradiction:
    kind: str           # "value" | "number" | "negation"
    about: str          # what the two disagree on, in a few words
    a: Side
    b: Side

    def to_dict(self) -> dict:
        return asdict(self)


def sentences(text: str) -> list[str]:
    out = []
    for raw in _SENTENCE_RE.split(text or ""):
        s = " ".join(raw.split()).strip(" -*•")
        if 12 <= len(s) <= MAX_SENTENCE and _WORD_RE.search(s):
            out.append(s)
    return out[:MAX_PER_DOCUMENT]


def _figures(sentence: str) -> "tuple[str, list[str]]":
    """(the sentence with its values blanked, the values). Years stay in the
    template when there is another number to be the value."""
    found = [m for m in _NUMBER_RE.finditer(sentence)]
    plain = [m for m in found if not _YEAR_RE.match(m.group(0))]
    values = plain or found
    template, last = [], 0
    for m in values:
        template.append(sentence[last:m.start()])
        template.append("#")
        last = m.end()
    template.append(sentence[last:])
    norm = lambda v: re.sub(r"[\s,]", "", v.lower())
    return " ".join("".join(template).lower().split()), [norm(m.group(0)) for m in values]


def _stem(word: str) -> str:
    """"supports" and "support" are one word here; "process" stays whole."""
    word = word.lower().removesuffix("'s")
    keep = word.endswith(("ss", "us", "is", "as", "os"))
    return word[:-1] if len(word) > 3 and word.endswith("s") and not keep else word


def _content(sentence: str) -> frozenset:
    return frozenset(_stem(w) for w in _WORD_RE.findall(_NEGATION_RE.sub(" ", sentence))
                     if w.lower() not in _FILLER)


def _slot_text(sentence: str) -> str:
    """The attribute pattern wants a lower-case "the"; a sentence starts with one."""
    return re.sub(r"^The\b", "the", sentence)


def _overlap(a: frozenset, b: frozenset) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _value_slot(sentence: str):
    m = conflict._ATTRIBUTE_RE.search(_slot_text(sentence))
    if not m:
        return None
    key = (m.group("key").strip().lower(), m.group("scope").strip().lower())
    value = " ".join(m.group("val").strip(" .;").lower().split())
    return key, value


def _compare(x: Side, y: Side) -> "Contradiction | None":
    sx, sy = _value_slot(x.text), _value_slot(y.text)
    if sx and sy and sx[0] == sy[0]:
        if sx[1] != sy[1] and not (sx[1] in sy[1] or sy[1] in sx[1]):
            return Contradiction("value", f"the {sx[0][0]} of {x.text[_scope_at(x.text)]}", x, y)
        return None
    tx, vx = _figures(x.text)
    ty, vy = _figures(y.text)
    if vx and vy and len(vx) == len(vy) and vx != vy and tx == ty:
        return Contradiction("number", _gist(_NUMBER_RE.sub("…", x.text)), x, y)
    cx, cy = _content(x.text), _content(y.text)
    if (bool(_NEGATION_RE.search(x.text)) != bool(_NEGATION_RE.search(y.text))
            and len(cx) >= 2 and _overlap(cx, cy) >= SAME_CLAIM and vx == vy):
        asserted = y.text if _NEGATION_RE.search(x.text) else x.text
        return Contradiction("negation", _gist(asserted), x, y)
    return None


def _scope_at(text: str) -> slice:
    m = conflict._ATTRIBUTE_RE.search(_slot_text(text))
    return slice(m.start("scope"), m.end("scope")) if m else slice(0, 0)


def _gist(text: str, limit: int = 60) -> str:
    text = text.strip(" .")
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def _candidates(sides: list[Side]) -> "dict[object, list[Side]]":
    """Bucket sentences so only plausible pairs are compared: by value slot,
    by number template, and by their two rarest-looking content words."""
    buckets: dict[object, list[Side]] = {}
    for s in sides:
        slot = _value_slot(s.text)
        if slot:
            buckets.setdefault(("slot", slot[0]), []).append(s)
            continue
        template, values = _figures(s.text)
        if values:
            buckets.setdefault(("num", template), []).append(s)
        words = sorted(_content(s.text), key=lambda w: (-len(w), w))[:2]
        if len(words) == 2:
            buckets.setdefault(("neg", tuple(sorted(words))), []).append(s)
    return buckets


def find(documents: "list[dict]") -> list[Contradiction]:
    """Contradictions between documents ({id, original_name, extracted_text})."""
    sides = [Side(d["id"], d["original_name"], s) for d in documents
             for s in dict.fromkeys(sentences(d.get("extracted_text") or ""))]
    found: dict[tuple, Contradiction] = {}
    for group in _candidates(sides).values():
        for i, x in enumerate(group):
            for y in group[i + 1:]:
                if x.asset_id == y.asset_id:
                    continue
                hit = _compare(x, y)
                if hit:
                    key = tuple(sorted((x.text, y.text)))
                    found.setdefault(key, hit)
    return list(found.values())


def _documents() -> list[dict]:
    marks = ",".join("?" * len(DOCUMENT_KINDS))
    return [dict(r) for r in db.connect().execute(
        f"SELECT id, original_name, extracted_text, sha256 FROM assets WHERE source='upload' "
        f"AND status='ready' AND extracted_text IS NOT NULL AND kind IN ({marks}) ORDER BY created_at",
        DOCUMENT_KINDS)]


_cache: "dict[str, list[Contradiction]]" = {}
_lock = threading.Lock()


def current() -> list[Contradiction]:
    """Across every uploaded document, worked out again only when the set of
    documents changes."""
    documents = _documents()
    key = hashlib.sha256("|".join(f"{d['id']}:{d['sha256']}" for d in documents).encode()).hexdigest()
    with _lock:
        if key in _cache:
            return _cache[key]
    result = find(documents)
    with _lock:
        _cache.clear()
        _cache[key] = result
    return result
