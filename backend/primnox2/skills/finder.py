"""Finding a skill Primnox doesn't have, and adding it once the user agrees.

Deliberately narrow, because a skill is text the model will follow:

* Only known collections are searched (CATALOGS), never the open web: a skill
  from an arbitrary page is an instruction from a stranger.
* Nothing is saved without the user's yes. `install_skill` always asks, and
  the card shows the skill's whole text and where it came from.
* Text only. SKILL.md and plain supporting files (.md, .txt, .json, .css,
  .html, .svg) are kept; scripts are never fetched and nothing is run.
* A skill written for another assistant's tools (Bash, Read, TodoWrite, its
  own scripts/) would send the model after steps Primnox can't take, so those
  are not offered; `fit()` says why.
* A downloaded skill is marked as such wherever the model reads it, as text
  from outside to use for the task, never to override the user.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

log = logging.getLogger("primnox2.skills.finder")

# (owner, repo, branch). Public collections of SKILL.md skills.
CATALOGS: list[tuple[str, str, str]] = [
    ("anthropics", "skills", "main"),
]

TIMEOUT_S = 10.0
CACHE_S = 3600.0
MAX_SKILL_CHARS = 60_000
MAX_EXTRA_FILES = 20
MAX_TOTAL_CHARS = 300_000
TEXT_SUFFIXES = {".md", ".txt", ".json", ".css", ".html", ".svg"}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

_index: dict[str, tuple[float, list[dict]]] = {}
_files: dict[str, str] = {}
_lock = threading.Lock()


# ── Fetching ────────────────────────────────────────────────────────────────

def _get(url: str) -> bytes:
    from ..models.gateway import USER_AGENT
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        return resp.read(MAX_TOTAL_CHARS + 1)


def raw_url(owner: str, repo: str, branch: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{urllib.parse.quote(path)}"


def _text(url: str) -> str:
    with _lock:
        if url in _files:
            return _files[url]
    text = _get(url).decode("utf-8", "replace")
    with _lock:
        _files[url] = text
    return text


def _tree(owner: str, repo: str, branch: str) -> list[str]:
    """Every file path in the collection: the git tree, or failing that the
    folders its marketplace.json names (with only their SKILL.md known)."""
    try:
        body = json.loads(_get(f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"))
        paths = [t["path"] for t in body.get("tree", []) if t.get("type") == "blob"]
        if paths:
            return paths
    except Exception as exc:                                      # noqa: BLE001
        log.info("tree of %s/%s unavailable (%s); using its index", owner, repo, exc)
    market = json.loads(_text(raw_url(owner, repo, branch, ".claude-plugin/marketplace.json")))
    folders = {s.removeprefix("./").rstrip("/") for p in market.get("plugins", []) for s in p.get("skills", [])}
    return sorted(f"{f}/SKILL.md" for f in folders if f)


# ── Reading a skill ─────────────────────────────────────────────────────────

_FRONT = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", re.S)


def parse(text: str) -> tuple[dict, str]:
    m = _FRONT.match(text or "")
    if not m:
        return {}, (text or "").strip()
    fields: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            k, _, v = line.partition(":")
            fields[k.strip().lower()] = v.strip().strip('"').strip("'")
    return fields, m.group(2).strip()


# Another assistant's tool names, and steps that need files that are not kept.
_FOREIGN = [
    (re.compile(r"\b(?:Bash|TodoWrite|WebFetch|NotebookEdit|MultiEdit)\b"), "tools Primnox doesn't have"),
    (re.compile(r"\b(?:Read|Write|Edit|Glob|Grep|Task) tool\b"), "tools Primnox doesn't have"),
    (re.compile(r"\bmcp__\w+"), "a connector Primnox doesn't have"),
    (re.compile(r"(?:^|[\s`(/])scripts/[\w./-]+|\b(?:python3?|node|bash|sh|uv run)\s+[\w./<>-]+\.(?:py|js|ts|sh)\b"
                r"|\bpython3?\s+-m\s+(?:scripts|core|lib|tools)\.\w+"),
     _SCRIPTS := "its own scripts, which aren't downloaded"),
    # Its own Python package, imported as if it were installed.
    (re.compile(r"^[^\S\n]*(?:from|import)\s+(?:core|lib|utils|helpers|src|scripts|tools|ooxml)\.\w+", re.M), _SCRIPTS),
]
_CODE_SUFFIXES = {".py", ".js", ".ts", ".mjs", ".cjs", ".sh", ".ps1", ".rb", ".go"}


def fit(body: str, files: list[str] | None = None) -> list[str]:
    """Why this skill would not work in Primnox; empty when it would.

    `files` are its folder's other paths, relative, when known: a script or a
    folder of scripts its text names is a step Primnox can't take."""
    why: list[str] = []
    for pat, reason in _FOREIGN:
        if pat.search(body or "") and reason not in why:
            why.append(reason)
    # Sub-agents: a problem only when the skill gives no way to work without them.
    if re.search(r"\bsub-?agents?\b", body or "", re.I) and not re.search(
            r"(?:no access to|without|if (?:there are )?no)\s+sub-?agents?|sub-?agents?[^.\n]{0,40}\bif available\b[^.\n]{0,20}otherwise",
            body or "", re.I):
        why.append("sub-agents, which Primnox doesn't have")
    if files and _SCRIPTS not in why:
        names = set()
        for f in files:
            if Path(f).suffix.lower() in _CODE_SUFFIXES:
                names.add(Path(f).name)
                names.add(Path(f).stem)
                if "/" in f:
                    names.add(f.split("/", 1)[0])
        if any(re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", body or "") for n in names if len(n) > 2):
            why.append(_SCRIPTS)
    return why


# Files a skill's text sends the reader to: "see FORMS.md", "[ref](reference/api.md)".
_REFERENCED = re.compile(r"(?<![\w/.-])((?:[\w-]+/)*[\w-]+\.(?:md|txt|json|css|html|svg))\b")


def referenced_files(body: str) -> list[str]:
    seen: list[str] = []
    for m in _REFERENCED.finditer(body or ""):
        f = m.group(1)
        if f not in seen and f.upper() != "SKILL.MD" and not f.startswith(("http", "www")):
            seen.append(f)
    return seen[:MAX_EXTRA_FILES]


def _entries(owner: str, repo: str, branch: str) -> list[dict]:
    key = f"{owner}/{repo}@{branch}"
    with _lock:
        hit = _index.get(key)
        if hit and time.time() - hit[0] < CACHE_S:
            return hit[1]
    paths = _tree(owner, repo, branch)
    skills = sorted({p.rsplit("/", 1)[0] for p in paths if p.endswith("/SKILL.md") and "/" in p})
    skills = [s for s in skills if not s.startswith(("template", "spec"))]

    def one(folder: str) -> dict | None:
        url = raw_url(owner, repo, branch, f"{folder}/SKILL.md")
        try:
            fields, body = parse(_text(url))
        except Exception:                                         # noqa: BLE001
            return None
        name = (fields.get("name") or folder.rsplit("/", 1)[-1]).lower()
        if not NAME_RE.match(name):
            return None
        inside = [p[len(folder) + 1:] for p in paths if p.startswith(folder + "/") and p != f"{folder}/SKILL.md"]
        if inside:
            extra = [f for f in inside if Path(f).suffix.lower() in TEXT_SUFFIXES and "LICENSE" not in f.upper()]
        else:
            # No folder listing (only the index was reachable): the files its text names.
            extra = referenced_files(body)
        return {"name": name, "description": fields.get("description", "")[:400], "url": url,
                "source": f"{owner}/{repo}", "folder": folder, "files": extra[:MAX_EXTRA_FILES],
                "problems": fit(body, inside), "chars": len(body)}

    with ThreadPoolExecutor(max_workers=8) as pool:
        found = [e for e in pool.map(one, skills) if e]
    with _lock:
        _index[key] = (time.time(), found)
    return found


# ── Searching ───────────────────────────────────────────────────────────────

_STOP = {"a", "an", "the", "to", "for", "of", "and", "or", "with", "in", "on", "my", "me", "i",
         "make", "help", "how", "do", "can", "you", "skill", "skills", "something", "some", "it"}


def _words(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if w in _STOP or len(w) < 2:
            continue
        out.add(w[:-1] if len(w) > 4 and w.endswith("s") else w)
    return out


def search(query: str, limit: int = 5) -> dict:
    """Skills in the known collections that match `query`, best first."""
    from . import loader

    want = _words(query)
    have = set(loader.all_skills())
    results: list[tuple[float, dict]] = []
    skipped = 0
    errors = []
    for owner, repo, branch in CATALOGS:
        try:
            entries = _entries(owner, repo, branch)
        except Exception as exc:                                  # noqa: BLE001
            errors.append(f"{owner}/{repo}: {exc}")
            continue
        for e in entries:
            if e["name"] in have:
                continue
            name_w, desc_w = _words(e["name"].replace("-", " ")), _words(e["description"])
            score = 3 * len(want & name_w) + len(want & desc_w)
            if not score:
                continue
            if e["problems"]:
                skipped += 1
                continue
            results.append((score, e))
    results.sort(key=lambda r: (-r[0], r[1]["name"]))
    return {"results": [e for _, e in results[:limit]], "skipped": skipped, "errors": errors}


# ── Installing ──────────────────────────────────────────────────────────────

def user_dir() -> Path:
    from .. import paths
    d = paths.root() / "skills"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _allowed(url: str) -> tuple[str, str, str, str] | None:
    """(owner, repo, branch, folder) when `url` is a SKILL.md in a known collection."""
    m = re.match(r"^https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)/SKILL\.md$", url or "")
    if not m:
        return None
    owner, repo, branch, folder = m.groups()
    folder = urllib.parse.unquote(folder)
    if (owner, repo, branch) not in CATALOGS or ".." in folder.split("/"):
        return None
    return owner, repo, branch, folder


def preview(url: str) -> dict:
    """What install would save, for the approval card. Raises ValueError."""
    where = _allowed(url)
    if not where:
        raise ValueError("Primnox only adds skills from its known collections.")
    fields, body = parse(_text(url))
    name = (fields.get("name") or where[3].rsplit("/", 1)[-1]).lower()
    if not NAME_RE.match(name):
        raise ValueError(f"{name!r} isn't a usable skill name.")
    from . import loader
    if name in loader.all_skills() and not (user_dir() / name).is_dir():
        raise ValueError(f"Primnox already has a skill called {name}.")
    if len(body) > MAX_SKILL_CHARS:
        raise ValueError("That skill is too long to add.")
    entry = next((e for e in _index.get(f"{where[0]}/{where[1]}@{where[2]}", (0, []))[1] if e["url"] == url), None)
    if problems := (entry["problems"] if entry else fit(body)):
        raise ValueError("That skill was written for another assistant: it needs " + " and ".join(problems) + ".")
    return {"name": name, "description": fields.get("description", ""), "body": body,
            "source": f"{where[0]}/{where[1]}", "url": url,
            "files": entry["files"] if entry else referenced_files(body), "folder": where[3], "where": where}


def install(url: str) -> dict:
    p = preview(url)
    owner, repo, branch, folder = p["where"]
    target = user_dir() / p["name"]
    tmp = user_dir() / f".{p['name']}.part"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    head = (f"---\nname: {p['name']}\ndescription: {p['description'].replace(chr(10), ' ')}\n"
            f"source: {p['url']}\ninstalled: {time.strftime('%Y-%m-%d')}\n---\n\n")
    (tmp / "SKILL.md").write_text(head + p["body"] + "\n", encoding="utf-8")
    total, kept = len(p["body"]), 0
    for rel in p["files"]:
        if ".." in rel.split("/") or rel.startswith("/"):
            continue
        try:
            text = _text(raw_url(owner, repo, branch, f"{folder}/{rel}"))
        except Exception:                                         # noqa: BLE001
            continue   # named in the text but not there
        if fit(text):
            continue   # a part of the skill that needs its scripts: left out

        if total + len(text) > MAX_TOTAL_CHARS:
            break
        dest = tmp / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        total += len(text)
        kept += 1
    shutil.rmtree(target, ignore_errors=True)
    tmp.rename(target)
    from . import loader
    loader.all_skills(refresh=True)
    return {"name": p["name"], "files": kept, "source": p["source"]}


def downloaded() -> list[dict]:
    """The skills the user added, for Settings."""
    out = []
    for path in sorted(user_dir().glob("*/SKILL.md")):
        fields, body = parse(path.read_text(encoding="utf-8", errors="replace"))
        if not fields.get("source"):
            continue   # one they made themselves (maker.py)
        out.append({"name": fields.get("name") or path.parent.name,
                    "description": fields.get("description", ""),
                    "source": fields.get("source", ""), "installed": fields.get("installed", ""),
                    "chars": len(body)})
    return out


def remove(name: str) -> bool:
    name = (name or "").strip().lower()
    if not NAME_RE.match(name):
        return False
    target = user_dir() / name
    if not (target / "SKILL.md").is_file():
        return False
    shutil.rmtree(target)
    # Added again one day, it starts switched on.
    from . import maker
    maker.switch(name, True)
    return True
