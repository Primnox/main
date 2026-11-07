"""What a tutor's reply names on the board.

The narration check (cognition/drift.narration_check) needs the reply as a set
of object ids, because the lesson plan speaks in ids: "n40", "i3", "d:cache".
A reply speaks in words: "node 40", "position 3", "the cache". This turns one
into the other, by rules, with no model.

It reads only the phrases that point at an object. A bare number is not a
name ("balance +2", "insert 25"), so it takes "node 40", "30's left child",
"position 7", "line 3", or an id written out ("n40", "v:b"). A word that merely
matches an object's label is a name only for diagram parts, whose labels are
the lesson's own nouns ("Cache"), and only when the label is a whole word of
three letters or more.

What it does not read: the values in a stack or queue ("push c"), the messages
of a sequence diagram, a graph's nodes (all drawn from the first step, so there
is nothing to name early) and the curve or axes of a maths plot. Their ids are
still read when written out.
"""
from __future__ import annotations

import re
from typing import Mapping

from ..cognition.drift import fold

_NUM = r"-?\d+"
# "20 and 30", "10, 20 and 30", "5-9": the numbers a plural noun is followed by.
_LIST = _NUM + r"(?:(?:\s*,\s*|\s+and\s+|\s+or\s+|\s*&\s*|\s+to\s+|\s*-\s*)" + _NUM + r")*"

_AVL_ONE = re.compile(r"\b(?:node|key)\s+(" + _NUM + r")\b")
_AVL_MANY = re.compile(r"\b(?:nodes|keys)\s+(" + _LIST + r")\b")
_AVL_OF = re.compile(r"(?<![\w.+])(" + _NUM + r")'s\b")
_AVL_ID = re.compile(r"(?<![\w:])n(" + _NUM + r")(?![\w:])")

_CELL_ONE = re.compile(r"\b(?:position|index|cell|slot)\s+(\d+)\b")
_CELL_MANY = re.compile(r"\b(?:positions|indexes|indices|cells|slots)\s+(" + _LIST + r")\b")
_CELL_ID = re.compile(r"(?<![\w:])i(\d+)(?![\w:])")
_POINTER = re.compile(r"\b(lo|mid|hi)\s+pointer\b|\bpointer\s+(lo|mid|hi)\b")

_LINE_ONE = re.compile(r"\bline\s+(\d+)\b")
_LINE_MANY = re.compile(r"\blines\s+(" + _LIST + r")\b")

# An id written out whose kind is not a number: v:b, d:cache, s:client, f:2, g:curve, p:mid.
_TOKEN = re.compile(r"(?<![\w:])((?:v|d|s|l|f|g|p):[\w.-]*\w)(?![\w:])")

MIN_LABEL_CHARS = 3


def _numbers(text: str) -> list[int]:
    # "5-9" is two numbers, 5 and 9, not 5 and -9.
    return [int(n) for n in re.findall(r"(?<!\d)" + _NUM, text)]


def named_objects(engine: str | None, text: str, universe: Mapping[str, str]) -> set[str]:
    """The ids of the objects `text` names. `universe` maps every engine object
    id the lesson ever draws to its label; it lets a written-out id keep the
    case the plan gave it, and gives diagram parts their names."""
    said = fold(text)
    out: set[str] = set()
    canon = {i.lower(): i for i in universe}

    if engine == "avl":
        for rx in (_AVL_ONE, _AVL_MANY, _AVL_OF, _AVL_ID):
            for m in rx.finditer(said):
                out.update(f"n{k}" for k in _numbers(m.group(1)))
    if engine in ("sorting", "search", "linear"):
        for rx in (_CELL_ONE, _CELL_MANY, _CELL_ID):
            for m in rx.finditer(said):
                out.update(f"i{k}" for k in _numbers(m.group(1)))
    if engine == "search":
        for m in _POINTER.finditer(said):
            out.add(f"p:{m.group(1) or m.group(2)}")
    if engine == "maths":
        for rx in (_LINE_ONE, _LINE_MANY):
            for m in rx.finditer(said):
                out.update(f"f:{k - 1}" for k in _numbers(m.group(1)) if k >= 1)
    if engine == "diagram":
        for oid, label in universe.items():
            word = fold(label)
            if oid.startswith("d:") and len(word) >= MIN_LABEL_CHARS and \
                    re.search(r"\b" + re.escape(word) + r"\b", said):
                out.add(oid)
    out.update(canon.get(m.group(1), m.group(1)) for m in _TOKEN.finditer(said))
    return out

