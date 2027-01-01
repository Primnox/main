"""Looking that Auto mode took for something else (command_plain.py, command_risk.py).

Measured 2027-01-02 on two new lists, 566 commands an agent runs in ordinary projects: 74 stopped and asked. A third of those
were looks. `Select-String -Path app.py -Pattern "token"` asked because it might show a key: what was looked FOR was taken for
what would be found. So where a search goes is read here, and whether a file that holds keys lies there. And whether a library
is installed, which one version, whether a variable is set at all: yes, no or a number, and nothing else.

As in command_plain.py only what is wholly understood counts. Each form is known to the letter, and the disk decides."""
from __future__ import annotations

import os
import re
from fnmatch import fnmatchcase

MOST_LOOKED_AT = 20_000             # names of files; past that it asks, as ever

# A word of a search: in quotes with nothing in it the shell works out, or plain.
_WORD = re.compile(r"""\s*((?:/c:|--[\w-]+=|-\w+=)?(?:'[^']*'|"[^"$`]*")|[^\s|;&<>(){}$`'"]+)""", re.I)
_HOLDS_KEYS = re.compile(r"^\.env(?!.*\.(?:example|sample|template|dist)$)|\.(?:pem|key|pfx|p12|kdbx?|ppk|jks|keystore)$|^id_(?:rsa|dsa|ecdsa|ed25519)|^\.(?:npmrc|pypirc|netrc|git-credentials)$"
                         r"|^(?:credentials?|secrets?|passwords?|tokens?|auth)\.(?:json|txt|ya?ml|toml|ini|db|csv)$", re.I)
# Packages other people wrote, and what a build made: a test key in there is nobody's.
_NOT_THEIRS = frozenset({"node_modules", ".venv", "venv", "__pycache__", ".next", ".nuxt", "site-packages", ".git"})


def _words(text: str) -> "list[str] | None":
    out, at = [], 0
    text = text.rstrip()
    while at < len(text):
        m = _WORD.match(text, at)
        if not m:
            return None
        out.append(m[1])
        at = m.end()
    return out


def _bare(word: str) -> str:
    return re.sub(r"""(['"])(.*)\1$""", r"\2", word)


def no_keys_in(project, names: "list[str]", deep: bool, only: "list[str]", hidden: bool = True) -> bool:
    """No file that holds keys lies where a search with these names would look. `only`: the patterns it is held to."""
    seen = 0
    if project.moved:
        return False                    # another file lies under that name by then
    for name in names:
        name = name.replace("\\", "/")
        if ".git" in name.lower().split("/"):
            return False                # the address of a remote can have a key in it
        where, like = name, ""
        if "*" in name or "?" in name:
            parts = name.split("/")
            first = next(i for i, p in enumerate(parts) if "*" in p or "?" in p)
            if any("*" in p and p != "**" for p in parts[first:-1]):
                return False
            where, like = "/".join(parts[:first]) or ".", parts[-1] if parts[-1] != "**" else ""
            deep = deep or "**" in parts
        there = project.at if where in (".", "./", "") else project.place(where)
        if there is None or not there.exists():
            return False
        if there.is_file():
            if _HOLDS_KEYS.search(there.name):
                return False
            continue
        for _base, folders, files in os.walk(there):
            folders[:] = [f for f in folders if deep and f.lower() not in _NOT_THEIRS and (hidden or not f.startswith("."))]
            seen += len(files)
            if seen > MOST_LOOKED_AT:
                return False
            for f in files:
                if (_HOLDS_KEYS.search(f) and (hidden or not f.startswith(".")) and (not like or fnmatchcase(f.lower(), like.lower()))
                        and (not only or any(fnmatchcase(f.lower(), p.lower()) for p in only))):
                    return False
            if not deep:
                break
    return True


def _grep(words: "list[str]") -> "tuple[int, list[str], bool, list[str], bool] | None":
    """(which word is the pattern, where it looks, all the way down, only these, hidden files too)"""
    at, names, deep, only, given = -1, [], False, [], False
    i = 1
    while i < len(words):
        w = _bare(words[i])
        if w.startswith("--"):
            name, _, value = w.partition("=")
            value = value or _bare(words[i].partition("=")[2])
            if name == "--include":
                only.append(value)
            elif name == "--recursive":
                deep = True
            elif name not in ("--exclude", "--exclude-dir", "--color", "--colour", "--line-number", "--ignore-case", "--files-with-matches", "--count", "--only-matching", "--word-regexp"):
                return None
        elif w.startswith("-") and len(w) > 1 and at < 0 or w.startswith("-") and re.fullmatch(r"-[rRnilcowhEFH]+|-[ABCm]\d*", w):
            if not re.fullmatch(r"-[rRnilcowhEFPHIsvxq]*[ABCme]?\d*", w):
                return None
            deep = deep or bool(re.search(r"[rR]", w))
            if w[-1] == "e":
                if given or i + 1 >= len(words):
                    return None
                at, given, i = i + 1, True, i + 1
            elif w[-1] in "ABCm":
                i += 1
        elif at < 0:
            at = i
        else:
            names.append(w)
        i += 1
    return (at, names or (["."] if deep else []), deep, only, True) if at > 0 else None


def _rg(words: "list[str]") -> "tuple[int, list[str], bool, list[str], bool] | None":
    at, names = -1, []
    i = 1
    while i < len(words):
        w = _bare(words[i])
        if w in ("-t", "--type", "-T", "-g", "--glob", "-A", "-B", "-C", "-m"):
            i += 1
        elif w.startswith("-") and (w in ("--files-with-matches", "--count", "--no-heading", "--line-number", "--ignore-case", "--word-regexp", "--only-matching", "--fixed-strings", "--color=never", "--stats")
                                    or re.fullmatch(r"-[nilcowSsFNHIv]+|-[ABCm]\d+|-t\w+|-g.+|--type=\w+|--glob=.+", w)):
            pass
        elif w.startswith("-"):
            return None                 # --hidden, -u, --no-ignore, --pre: more than what it looks through by itself
        elif at < 0:
            at = i
        else:
            names.append(w)
        i += 1
    return (at, names or ["."], True, [], False) if at > 0 else None


def _findstr(words: "list[str]") -> "tuple[int, list[str], bool, list[str], bool] | None":
    at, names, deep = -1, [], False
    for i, w in enumerate(words[1:], 1):
        low = _bare(w).lower()
        if low.startswith("/c:"):
            if at > 0:
                return None
            at = i
        elif re.fullmatch(r"/[sinmlrbexpo]+", low):
            deep = deep or "s" in low
        elif low.startswith("/"):
            return None
        elif at < 0:
            at = i
        else:
            names.append(_bare(w))
    return (at, names, deep, [], True) if at > 0 else None


def _select_string(words: "list[str]") -> "tuple[int, list[str], bool, list[str], bool] | None":
    at, names, loose = -1, [], []
    i = 1
    while i < len(words):
        low = words[i].lower()
        if low == "-pattern" and at < 0 and i + 1 < len(words):
            at, i = i + 1, i + 1
        elif low in ("-path", "-literalpath") and i + 1 < len(words):
            i += 1
            names += [_bare(n) for n in words[i].split(",")]
            while words[i].endswith(",") and i + 1 < len(words):
                i += 1
                names += [_bare(n) for n in words[i].split(",")]
        elif low in ("-context", "-encoding") and i + 1 < len(words):
            i += 1
        elif low in ("-simplematch", "-casesensitive", "-list", "-quiet", "-notmatch", "-allmatches", "-recurse"):
            pass
        elif low.startswith("-"):
            return None
        else:
            loose.append(i)
        i += 1
    if at < 0 and loose:
        at = loose.pop(0)
    names += [_bare(n) for i in loose for n in words[i].split(",")]
    return (at, [n for n in names if n], False, [], True) if at > 0 else None


_SEARCHES = {"grep": _grep, "egrep": _grep, "fgrep": _grep, "rg": _rg, "findstr": _findstr, "select-string": _select_string, "sls": _select_string}


def _listed(words: "list[str]") -> "tuple[list[str], bool, list[str]] | None":
    """What `Get-ChildItem src -Recurse -Include *.ts` hands on, or `Get-Content app.py`: (names, all the way down, only these)."""
    first, names, deep, only, last = words[0].lower(), [], False, [], ""
    for w in words[1:]:
        low = w.lower()
        if low.startswith("-"):
            if low not in ("-recurse", "-r", "-file", "-path", "-filter", "-include", "-exclude", "-raw", "-tail", "-totalcount", "-force", "-encoding"):
                return None
            deep, last = deep or low in ("-recurse", "-r"), low
        elif last in ("-filter", "-include"):
            only += [_bare(p) for p in w.split(",") if p]
        elif last in ("-exclude", "-tail", "-totalcount", "-encoding"):
            last = last if w.endswith(",") else ""
        else:
            names += [_bare(n) for n in w.split(",") if n]
    if first in ("get-content", "gc", "cat", "type"):
        return (names, False, []) if names and not deep and not only else None
    return (names or ["."], deep, only) if first in ("get-childitem", "gci", "ls", "dir") else None


def searched(statement: str, project) -> "str | None":
    """A search of files that hold no keys, with what it looks for taken out: the rest is judged as ever. None for anything else."""
    parts = re.split(r"""\|(?=(?:[^'"]|'[^']*'|"[^"]*")*$)""", statement)
    before: "tuple[list[str], bool, list[str]] | None" = None
    found = False
    for n, part in enumerate(parts):
        words = _words(part)
        if not words:
            if n == 0:
                return None
            break                       # `| ForEach-Object { … }`: judged as it stands
        first = words[0].lower().removesuffix(".exe")
        if first in _SEARCHES:
            read = _SEARCHES[first](words)
            if read is None:
                return None
            at, names, deep, only, hidden = read
            if not names:
                if before is None:
                    return None
                names, deep, only = before
                parts[0] = ""           # what it is given has been looked at here: nothing is left of it to ask about
            if not no_keys_in(project, names, deep, only, hidden):
                return None
            words[at] = "X"
            parts[n] = f" {' '.join(words)} " if n else f"{' '.join(words)} "
            found, before = True, None
        elif n == 0:
            before = _listed(words)
        else:
            before = None
    return "|".join(p for p in parts if p).strip() if found else None


# ── what a line of code only asks ────────────────────────────────────────────
_PY = r"""(?:\.?[\w./\\-]*[\\/])?(?:python[\d.]*|py)(?:\.exe)?\s+-c\s+"""
_LIBRARIES = r"import\s+[\w.]+(?:\s*,\s*[\w.]+)*"
_VERSION = r"(?:[\w.]+\.(?:__version__|version|VERSION)|'[\w .:,!-]*'|\"[\w .:,!-]*\")"
_ONLY_VERSIONS = re.compile(rf"""\s*{_PY}(?P<q>['"])\s*(?:{_LIBRARIES}\s*;\s*(?:print\(\s*{_VERSION}(?:\s*,\s*{_VERSION})*\s*\))?"""
                            r"""|import\s+importlib\.metadata\s+as\s+(?P<m>\w+)\s*;\s*print\(\s*(?P=m)\.version\(\s*(?:'[\w.-]+'|"[\w.-]+")\s*\)\s*\)"""
                            r"""|from\s+importlib\.metadata\s+import\s+version\s*;\s*print\(\s*version\(\s*(?:'[\w.-]+'|"[\w.-]+")\s*\)\s*\)"""
                            # Whether something answers at a port of this computer.
                            r"""|import\s+socket\s*;\s*(?P<s>\w+)\s*=\s*socket\.socket\(\)\s*;\s*(?:(?P=s)\.settimeout\([\d.]+\)\s*;\s*)?print\(\s*(?P=s)\.connect_ex\(\(\s*(?:'(?:localhost|127\.0\.0\.1)'|"(?:localhost|127\.0\.0\.1)")\s*,\s*\d{2,5}\s*\)\)\s*\)"""
                            r""")\s*;?\s*(?P=q)\s*""")
# Is it set? Yes or no, and never what it is.
_IS_SET = re.compile(r"""(['"])\w+\1\s+(?:not\s+)?in\s+os\.environ\b(?!\s*[.\[])|\bbool\(\s*os\.(?:environ\.get|getenv)\(\s*(['"])\w+\2\s*\)\s*\)|(?<![!\w])!!\s*process\.env\.\w+\b(?!\s*[.\[(])|\bBoolean\(\s*process\.env\.\w+\s*\)""")


def only_asks(statement: str, project) -> bool:
    """`python -c "import flask; print(flask.__version__)"`, and as little as that. A library is imported from where Python
    keeps them; a file or folder of that name lying here would be run instead, and may have been downloaded."""
    if project.moved or not _ONLY_VERSIONS.fullmatch(statement):
        return False
    named = {n.split(".")[0] for group in re.findall(r"\bimport\s+([\w.]+(?:\s*,\s*[\w.]+)*)|\bfrom\s+([\w.]+)\s+import", statement) for part in group if part for n in re.split(r"\s*,\s*", part)}
    return not any((project.at / f"{n}{end}").exists() for n in named for end in ("", ".py", ".pyd", ".so", ".pyc"))


def is_set(text: str) -> str:
    return _IS_SET.sub("told", text)


# `const http = require('http'); http.get('http://localhost:3000', …)`: the same as with no name between.
_NAMED_HTTP = re.compile(r"""\b(?:const|let|var)\s+(\w+)\s*=\s*require\(\s*(\\?['"])(?:node:)?https?\2\s*\)\s*;?""")


def asked_by_name(text: str, here: str) -> str:
    """With its requests to this computer as calls that reach nowhere, when it makes no others."""
    m = _NAMED_HTTP.search(text)
    if not m:
        return text
    rest = text[:m.start()] + text[m.end():]
    out = re.sub(rf"""\b{re.escape(m[1])}\.(?:get|request)\(\s*(\\?['"]){here}\1\s*(?=[,)])""", "asked_here(", rest)
    return out if out != rest and not re.search(rf"\b{re.escape(m[1])}\b(?!:)", out) else text
