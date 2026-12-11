"""Find-and-replace edits for text Primnox made, so a small change stays small.

Ported, in compact form, from Hermes Agent's `patch` tool (tools/fuzzy_match.py).
Before this, the only way to change a workspace file was to send the whole file
again. Measured 2026-11-22: asked to "make slide 3 about overfitting", the model
rebuilt the deck and rewrote two slides nobody asked about, because it had to
regenerate everything to change one part. With an edit, only `old` is touched.

Hermes's order is kept: exact first, then progressively looser matches that
absorb the drift a model's copy of the text picks up (trimmed lines, collapsed
whitespace, smart quotes), and an edit that matches more than one place is
refused rather than guessed. Hermes's further strategies (block anchors,
escape-drift repair, re-indentation) are left out until a failure needs them.
"""
from __future__ import annotations

import difflib
import re

_UNICODE = {"“": '"', "”": '"', "‘": "'", "’": "'",
            "—": "--", "–": "-", "…": "...", " ": " "}


class EditError(ValueError):
    """An edit that could not be applied, said so the model can fix it."""


def _line_spans(content: str, pattern: str, norm) -> list[tuple[int, int]]:
    """Spans of every run of lines in `content` equal to `pattern`'s lines
    once both go through `norm`."""
    want = [norm(line) for line in pattern.split("\n")]
    lines = content.split("\n")
    starts, pos = [], 0
    for line in lines:
        starts.append(pos)
        pos += len(line) + 1
    spans = []
    for i in range(len(lines) - len(want) + 1):
        if [norm(line) for line in lines[i:i + len(want)]] == want:
            end = starts[i + len(want) - 1] + len(lines[i + len(want) - 1])
            spans.append((starts[i], end))
    return spans


def _exact(content: str, pattern: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in re.finditer(re.escape(pattern), content)]


def _unicode(text: str) -> str:
    for a, b in _UNICODE.items():
        text = text.replace(a, b)
    return text


_STRATEGIES = (
    ("exact", _exact),
    ("trimmed lines", lambda c, p: _line_spans(c, p, str.strip)),
    ("collapsed whitespace", lambda c, p: _line_spans(c, p, lambda s: " ".join(s.split()))),
    ("plain quotes", lambda c, p: _line_spans(c, p, lambda s: " ".join(_unicode(s).split()))),
)


def _closest(content: str, pattern: str) -> str:
    first = next((line.strip() for line in pattern.split("\n") if line.strip()), "")
    lines = content.split("\n")
    near = difflib.get_close_matches(first, [line.strip() for line in lines], n=2, cutoff=0.5)
    if not near:
        return ""
    numbered = [f"{i + 1}: {lines[i].strip()[:160]}" for i, line in enumerate(lines)
                if line.strip() in near][:2]
    return " The closest lines in the file are:\n" + "\n".join(numbered)


def _indent(line: str) -> str:
    return line[:len(line) - len(line.lstrip())]


def _reindent(matched: str, old: str, new: str) -> str:
    """`new`, moved to where the file really is.

    A loose match means the model's copy of `old` had the wrong indentation, so
    `new` has it too; pasted as it came, it left Python that does not run. The
    idea is Aider's (replace_part_with_missing_leading_whitespace): work out how
    far the model's copy is from the file and shift the replacement by that.
    """
    pairs = [(_indent(f), _indent(o))
             for f, o in zip(matched.split("\n"), old.split("\n")) if o.strip()]
    new_lines = new.split("\n")
    first = next((line for line in new_lines if line.strip()), None)
    if first is None or all(f == o for f, o in pairs):
        return new
    file_first, old_first = pairs[0]
    # The model got `old` wrong and `new` right: leave it.
    uneven = len({len(f) - len(o) for f, o in pairs}) > 1
    if not uneven and _indent(first) == file_first:
        return new
    # Off by a different amount on each line, and `new` keeps the model's own
    # indentation line for line: take each line's indentation from the file.
    old_lines = old.split("\n")
    if (uneven and len(new_lines) == len(old_lines) == len(matched.split("\n"))
            and all(_indent(n) == _indent(o) for n, o in zip(new_lines, old_lines))):
        return "\n".join(_indent(f) + n.lstrip() if n.strip() else n
                         for f, n in zip(matched.split("\n"), new_lines))
    # Otherwise shift the whole block by the first line's difference.
    if file_first.endswith(old_first):
        add = file_first[:len(file_first) - len(old_first)]
        return "\n".join(add + n if n.strip() else n for n in new_lines)
    cut = old_first[:len(old_first) - len(file_first)]
    return "\n".join(n.removeprefix(cut) for n in new_lines)


_GUTTER = re.compile(r"^\s*\d+\| ?")


def _without_gutter(text: str) -> str:
    """read_workspace numbers its lines ("   12| <h2>…"). A model that copies
    them into old or new means the text after the bar (Hermes strips the same
    gutter before matching)."""
    lines = text.split("\n")
    numbered = [line for line in lines if line.strip()]
    if numbered and all(_GUTTER.match(line) for line in numbered):
        return "\n".join(_GUTTER.sub("", line, count=1) for line in lines)
    return text


def noops(edits: list) -> set[int]:
    """Positions of edits that change nothing, when others in the batch do.

    Models often include one such edit among good ones; refusing it threw the
    whole batch away. A batch of nothing but these is still an error."""
    same = {i for i, e in enumerate(edits)
            if isinstance(e, dict) and e.get("old") and e.get("old") == e.get("new")}
    return same if len(same) < len(edits) else set()


def apply(content: str, old: str, new: str, replace_all: bool = False) -> tuple[str, str]:
    """(new content, strategy used). Raises EditError on no match or an
    ambiguous one."""
    # A Windows file is edited with plain newlines and handed back as it was;
    # otherwise the replaced lines came back with different endings.
    crlf = content.count("\r\n") * 2 > content.count("\n")
    content, old, new = (text.replace("\r\n", "\n") for text in (content, old, new))
    old, new = _without_gutter(old), _without_gutter(new)
    if not old:
        raise EditError("old is empty: give the exact text to replace.")
    if old == new:
        raise EditError("old and new are the same, so nothing would change.")
    for name, find in _STRATEGIES:
        spans = find(content, old)
        if not spans:
            continue
        if len(spans) > 1 and not replace_all:
            raise EditError(f"old matches {len(spans)} places; add surrounding lines so it "
                            "matches one, or set replace_all.")
        for start, end in sorted(spans, reverse=True):
            put = new if name == "exact" else _reindent(content[start:end], old, new)
            content = content[:start] + put + content[end:]
        if crlf:
            content = content.replace("\n", "\r\n")
        return content, name
    raise EditError("old was not found in the file." + _closest(content, old)
                    + " Read the workspace again and copy the text exactly.")
