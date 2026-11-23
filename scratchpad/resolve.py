"""Resolve one conflict hunk in a file by a function of (ours, theirs)."""
import re, sys
from pathlib import Path

def hunks(text):
    return list(re.finditer(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", text, re.S))

def resolve(path, index, fn):
    p = Path(path); text = p.read_text(encoding="utf-8")
    hs = hunks(text)
    h = hs[index]
    new = fn(h.group(1), h.group(2))
    p.write_text(text[:h.start()] + new + text[h.end():], encoding="utf-8", newline="")
    print(f"{path}: hunk {index} resolved; {len(hs) - 1} left")
