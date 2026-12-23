"""A map of a project: each source file with its top-level names (classes,
functions, types), so a model can see where things are without reading file
after file. Aider's repo map, kept simple: regular expressions per language,
no parsing, cached by file and modification time.
"""
from __future__ import annotations

import fnmatch
import os
import re
import threading
from pathlib import Path

MAX_FILES = 3000
MAX_FILE_BYTES = 400_000
MAX_NAMES_PER_FILE = 40
MAX_CHARS = 14_000
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build", ".primnox",
             ".claude", ".next", ".turbo", ".cache", "target", "coverage", ".mypy_cache", ".pytest_cache",
             ".idea", ".vscode", "vendor", "out", ".gradle", "bin", "obj"}

_PY = re.compile(r"^(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)", re.M)
_JS = re.compile(r"^(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\*?|class|interface|type|enum|"
                 r"const|let|var|abstract\s+class)\s+([A-Za-z_$][\w$]*)", re.M)
_GO = re.compile(r"^(?:func\s+(?:\([^)]*\)\s*)?|type\s+)([A-Za-z_]\w*)", re.M)
_RS = re.compile(r"^(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:fn|struct|enum|trait|mod|type|const|static)\s+"
                 r"([A-Za-z_]\w*)", re.M)
_RS_IMPL = re.compile(r"^impl(?:<[^>]*>)?\s+(?:[\w:<>, ]{1,300}\s+for\s+)?([A-Za-z_]\w*)", re.M)
# Indentation as "spaces on this line": "\s*" also took the blank lines above, and read a file's run of them again
# from each one.
_CLIKE = re.compile(r"^[^\S\n]*(?:(?:public|private|protected|internal|static|abstract|final|sealed|partial|data|"
                    r"open|export)[^\S\n]+)*(?:class|interface|enum|struct|record|object|fun)\s+([A-Za-z_]\w*)", re.M)
_RB = re.compile(r"^[^\S\n]*(?:class|module|def)\s+([A-Za-z_][\w.?!]*)", re.M)
_PHP = re.compile(r"^[^\S\n]*(?:abstract\s+|final\s+)?(?:class|interface|trait|function)\s+([A-Za-z_]\w*)", re.M)
_MD = re.compile(r"^#{1,2}\s+(.+)$", re.M)

LANGS = {
    ".py": [_PY], ".pyi": [_PY],
    ".js": [_JS], ".jsx": [_JS], ".ts": [_JS], ".tsx": [_JS], ".mjs": [_JS], ".cjs": [_JS],
    ".go": [_GO], ".rs": [_RS, _RS_IMPL],
    ".java": [_CLIKE], ".kt": [_CLIKE], ".cs": [_CLIKE], ".scala": [_CLIKE], ".swift": [_CLIKE],
    ".rb": [_RB], ".php": [_PHP], ".md": [_MD],
}

_cache: dict[str, tuple[float, list[str]]] = {}
_lock = threading.Lock()


def names_in(path: Path) -> list[str]:
    try:
        st = path.stat()
    except OSError:
        return []
    key = str(path)
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == st.st_mtime:
            return hit[1]
    pats = LANGS.get(path.suffix.lower())
    if not pats or st.st_size > MAX_FILE_BYTES:
        names: list[str] = []
    else:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        seen: dict[str, None] = {}
        for pat in pats:
            for m in pat.finditer(text):
                name = m.group(1).strip()[:80]
                if name and not name.startswith("_") or path.suffix == ".md":
                    seen.setdefault(name, None)
        names = list(seen)[:MAX_NAMES_PER_FILE]
    with _lock:
        if len(_cache) > 20_000:
            _cache.clear()
        _cache[key] = (st.st_mtime, names)
    return names


def build(root: Path, sub: str = "", pattern: str | None = None) -> tuple[str, int, bool]:
    """(the map as text, files listed, whether it was cut short)."""
    start = (root / sub).resolve() if sub else root.resolve()
    lines: list[str] = []
    files = 0
    size = 0
    cut = False
    for dirpath, dirs, fnames in os.walk(start):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(fnames):
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            if pattern and not (fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(name, pattern)):
                continue
            if path.suffix.lower() not in LANGS:
                continue
            files += 1
            if files > MAX_FILES:
                cut = True
                break
            found = names_in(path)
            line = f"{rel}: {', '.join(found)}" if found else rel
            if size + len(line) > MAX_CHARS:
                cut = True
                break
            lines.append(line)
            size += len(line) + 1
        if cut:
            break
    return "\n".join(lines), len(lines), cut
