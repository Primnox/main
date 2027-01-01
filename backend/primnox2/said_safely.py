"""Words from outside, made fit for a terminal.

A terminal obeys what it is shown: a reply, a page a tool read or a file's name can carry codes that set the window's title, fill the
clipboard or move the cursor back over what was asked, so that "delete everything?" reads as something else. Until 2026-12-31 the
terminal client printed them. Everything that isn't its own goes through here first.
"""
from __future__ import annotations

import re

# Every control code but the line's end and the tab, and the marks that turn text around ("txt.exe" shown as "exe.txt").
_CODES = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")
# Whole sequences go, not only their first character: "\x1b[31mred" is "red" and not "[31mred".
_SEQUENCES = re.compile("\x1b\\][^\x07\x1b]*(?:\x07|\x1b\\\\)?|(?:\x1b\\[|\x9b)[0-?]*[ -/]*[@-~]?|\x1b[PX^_][^\x1b]*(?:\x1b\\\\)?")


def clean(said: object) -> str:
    text = "" if said is None else str(said)
    if text.isprintable():
        return text
    return _CODES.sub("", _SEQUENCES.sub("", text.replace("\r\n", "\n").replace("\r", "\n")))
