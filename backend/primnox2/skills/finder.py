"""Finding a skill Primnox doesn't have, and adding it once the user agrees.

Deliberately careful, because a skill is text the model will follow:

* Only known collections are searched (CATALOGS), and a repository on GitHub whose link the person gave themselves. A
  link the model has from a page or a file is a stranger's: `given()` reads it from the person's own words.
* Nothing is saved without the user's yes. `install_skill` always asks, and the card shows the skill's whole text, the
  text of its scripts, and where it came from. What is saved is what was shown.
* A skill's scripts are kept beside it and nothing here runs one. They run only in a Code session, as a command that
  asks every time, in Auto too (coding/command_risk.py). A packed file is no text, so a skill with one is not taken.
* A skill written for another assistant's tools (Bash, Read, sub-agents) is told what those are here
  (skills/elsewhere.py); `fit()` says what is left that can't work.
* A downloaded skill is marked as such wherever the model reads it, as text
  from outside to use for the task, never to override the user.
"""
from __future__ import annotations

import io
import json
import logging
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import elsewhere

log = logging.getLogger("primnox2.skills.finder")

# (owner, repo, branch). Public collections of SKILL.md skills.
CATALOGS: list[tuple[str, str, str]] = [
    ("anthropics", "skills", "main"),
    ("obra", "superpowers", "main"),
    ("mattpocock", "skills", "main"),
    ("addyosmani", "agent-skills", "main"),
    ("trailofbits", "skills", "main"),
]

TIMEOUT_S = 10.0
CACHE_S = 3600.0
MAX_SKILL_CHARS = 60_000
# The biggest that work have 129 files (Remotion's) and 1.2 million characters (Anthropic's for Word, whose scripts check
# a file against the format's own schemas).
MAX_EXTRA_FILES = 150
MAX_TOTAL_CHARS = 2_000_000
MAX_FILE_CHARS = 1_000_000
MAX_LIST_BYTES = 20_000_000
MAX_ZIP_BYTES = 40_000_000
TEXT_SUFFIXES = {".md", ".txt", ".json", ".css", ".html", ".svg"}
# In a collection, but nobody's skill to add: what its authors test with, begin from or haven't finished.
_NOT_OFFERED = re.compile(r"(?:^|/)(?:tests?|fixtures|evals?|templates?|spec|deprecated|in-progress|personal)/")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

_index: dict[str, tuple[float, list[dict]]] = {}
_files: dict[str, str] = {}
_lock = threading.Lock()


# ── Fetching ────────────────────────────────────────────────────────────────

def _get(url: str, most: int = 2 * MAX_FILE_CHARS) -> bytes:
    from ..models.gateway import USER_AGENT
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        return resp.read(most)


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
    """Every file path in the collection: GitHub's list, or failing that the collection itself, in one download.

    GitHub lists sixty times an hour for one address, and an office shares one. The file that said which folders have
    skills was asked next, but only Anthropic's has one: the other collections were empty then, and nobody was told (2026-12-30)."""
    try:
        body = json.loads(_get(f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1", MAX_LIST_BYTES))
        paths = [t["path"] for t in body.get("tree", []) if t.get("type") == "blob"]
        if paths and not body.get("truncated"):
            return paths
    except Exception as exc:                                      # noqa: BLE001
        log.info("tree of %s/%s unavailable (%s); downloading it", owner, repo, exc)
    data = _get(f"https://codeload.github.com/{owner}/{repo}/zip/{branch if branch == 'HEAD' else 'refs/heads/' + branch}", MAX_ZIP_BYTES + 1)
    if len(data) > MAX_ZIP_BYTES:
        raise ValueError("it is too big to look through")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        # The first part of each path is the archive's own folder.
        items = {i.filename.split("/", 1)[1]: i for i in z.infolist() if not i.is_dir() and "/" in i.filename}
        folders = tuple(f[:-len("SKILL.md")] for f in items if f == "SKILL.md" or f.endswith("/SKILL.md"))
        for path, item in items.items():
            if path.startswith(folders) and item.file_size <= MAX_FILE_CHARS and Path(path).suffix.lower() not in elsewhere.PACKED:
                with _lock:
                    _files[raw_url(owner, repo, branch, path)] = z.read(item).decode("utf-8", "replace")
    return list(items)


# ── Reading a skill ─────────────────────────────────────────────────────────

_BLOCK = {">", ">-", ">+", "|", "|-", "|+"}
_FRONT = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", re.S)


def parse(text: str) -> tuple[dict, str]:
    m = _FRONT.match(text or "")
    if not m:
        return {}, (text or "").strip()
    fields: dict[str, str] = {}
    last = ""
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            k, _, v = line.partition(":")
            last = k.strip().lower()
            # "description: >" has its text on the lines below. It was read as ">" (2026-12-30).
            fields[last] = "" if v.strip() in _BLOCK else v.strip().strip('"').strip("'")
        elif last and line.strip() and line.startswith((" ", "\t")):
            fields[last] = f"{fields[last]} {line.strip()}".strip()
    return fields, m.group(2).strip()


def fit(body: str, files: list[str] | None = None, folder: str = "") -> list[str]:
    """Why this skill would not work in Primnox; empty when it would (skills/elsewhere.py)."""
    why = elsewhere.reason(body, files, folder)
    if files and len(files) > MAX_EXTRA_FILES:
        why.append(f"more than {MAX_EXTRA_FILES} files")
    if len(body or "") > MAX_SKILL_CHARS:
        why.append("more text than a model can follow at once")
    return why


def _entries(owner: str, repo: str, branch: str) -> list[dict]:
    key = f"{owner}/{repo}@{branch}"
    with _lock:
        hit = _index.get(key)
        if hit and time.time() - hit[0] < CACHE_S:
            return hit[1]
    paths = _tree(owner, repo, branch)
    skills = sorted({p[:-len("SKILL.md")].rstrip("/") for p in paths if p == "SKILL.md" or p.endswith("/SKILL.md")})
    if (owner, repo, branch) in CATALOGS:
        skills = [s for s in skills if s and not _NOT_OFFERED.search(s + "/")]

    def one(folder: str) -> dict | None:
        url = raw_url(owner, repo, branch, f"{folder}/SKILL.md" if folder else "SKILL.md")
        try:
            fields, body = parse(_text(url))
        except Exception:                                         # noqa: BLE001
            return None
        name = (fields.get("name") or folder.rsplit("/", 1)[-1] or repo).lower()
        if not NAME_RE.match(name):
            return None
        start = f"{folder}/" if folder else ""
        inside = [p[len(start):] for p in paths if p.startswith(start) and p != f"{start}SKILL.md"]
        # One skill inside another's folder is its own, not a part of that one.
        nested = [s[len(start):] + "/" for s in skills if s != folder and s.startswith(start)]
        inside = [f for f in inside if not f.startswith(tuple(nested))] if nested else inside
        return {"name": name, "description": fields.get("description", "")[:400], "url": url,
                "source": f"{owner}/{repo}", "folder": folder, "files": inside[:MAX_EXTRA_FILES],
                "scripts": len(elsewhere.scripts(inside)), "problems": fit(body, inside, folder), "chars": len(body)}

    with ThreadPoolExecutor(max_workers=16) as pool:
        found = [e for e in pool.map(one, skills) if e]
    with _lock:
        _index[key] = (time.time(), found)
    return found


# ── Searching ───────────────────────────────────────────────────────────────

_STOP = {"a", "an", "the", "to", "for", "of", "and", "or", "with", "in", "on", "my", "me", "i",
         "make", "help", "how", "do", "can", "you", "skill", "skills", "something", "some", "it",
         "write", "use", "using", "when", "our", "this", "that", "is", "are", "be", "want", "need", "from", "into", "what"}


def _words(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if w in _STOP or len(w) < 2:
            continue
        out.add(w[:-1] if len(w) > 4 and w.endswith("s") else w)
    return out


_LINK = re.compile(r"(?<![\w.])(?:https?://)?(?:www\.)?github\.com/([\w-]{1,40})/([\w.-]{1,100})(?:/(?:tree|blob)/([\w.-]{1,100})((?:/[\w.@+-]{1,100}){0,12}))?", re.I)
_RAW = re.compile(r"^https://raw\.githubusercontent\.com/([\w-]+)/([\w.-]+)/([^/]+)/(?:(.+)/)?SKILL\.md$")


def link(text: str) -> tuple[str, str, str, str] | None:
    """(owner, repo, branch, folder) for a link to GitHub in `text`. HEAD is GitHub's word for a repository's main branch."""
    m = _LINK.search(text or "")
    if not m:
        return None
    owner, repo, branch, path = m.groups()
    path = re.sub(r"(?:^|/)SKILL\.md$", "", (path or "").strip("/"), flags=re.I)
    repo = repo.rstrip(".").removesuffix(".git")
    return (owner, repo, branch or "HEAD", path) if repo and ".." not in path.split("/") else None


def given(conversation_id: str | None) -> set[str]:
    """The repositories ("owner/name") the person linked to themselves in this chat."""
    from ..chat import ephemeral, told
    from ..memory.whose_words import own_part
    from ..storage import db
    if not conversation_id:
        return set()
    try:
        said = ([(t.get("user_message") or {}).get("text") or "" for t in ephemeral.history(conversation_id)] if ephemeral.is_incognito(conversation_id) else
                [r["text"] or "" for r in db.connect().execute(
                    f"SELECT {told.TEXT} AS text FROM turns t JOIN messages m ON m.turn_id = t.id WHERE t.conversation_id = ? AND m.role = 'user'",
                    (conversation_id,))])
        said = [own_part(t)[0] for t in said]                     # a link in a page they pasted is the page's
    except Exception:                                             # noqa: BLE001 - not known to be theirs
        log.warning("couldn't read who gave the link", exc_info=True)
        return set()
    return {f"{m[1]}/{m[2].rstrip('.').removesuffix('.git')}".lower() for t in said for m in _LINK.finditer(t)}


def _score(want: set[str], name: str, description: str) -> int:
    return 3 * len(want & _words(name.replace("-", " "))) + len(want & _words(description))


def here(query: str, limit: int = 5) -> list[dict]:
    """Skills by other people that came with Primnox and fit `query`, best first. Nothing has to be fetched or added."""
    from . import loader
    want = _words(query)
    fit = [(_score(want, s.name + " " + " ".join(s.triggers[:-4]), s.description), s) for s in loader.active_skills().values() if s.by]
    # One word in a long description is chance: "write" stands in half of them.
    fit = sorted((f for f in fit if f[0] and f[0] >= min(2, len(want))), key=lambda f: (-f[0], f[1].name))
    return [{"name": s.name, "description": s.description, "by": s.by, "scripts": len(elsewhere.scripts(s.assets())), "score": n} for n, s in fit[:limit]]


def search(query: str, limit: int = 5) -> dict:
    """Skills in the known collections that match `query`, best first. Or, when `query` is a link to a repository, what is in there."""
    from . import loader

    where = link(query)
    want = _words(query)
    have = set(loader.all_skills())
    results: list[tuple[float, dict]] = []
    refused: list[dict] = []
    errors = []

    def of(catalog: tuple[str, str, str]) -> "tuple[list[dict], str]":
        try:
            return _entries(*catalog), ""
        except Exception as exc:                                  # noqa: BLE001
            return [], f"{catalog[0]}/{catalog[1]}: {exc}"

    catalogs = [where[:3]] if where else CATALOGS
    with ThreadPoolExecutor(max_workers=max(1, len(catalogs))) as pool:
        read = list(pool.map(of, catalogs))
    for entries, error in read:
        if error:
            errors.append(error)
        for e in entries:
            if e["name"] in have or (where and where[3] and e["folder"] != where[3] and not e["folder"].startswith(where[3] + "/")):
                continue
            score = 1 if where else _score(want, e["name"], e["description"])
            if not score:
                continue
            if e["problems"]:
                refused.append({"name": e["name"], "source": e["source"], "why": e["problems"]})
                continue
            results.append((score, e))
    results.sort(key=lambda r: (-r[0], r[1]["name"]))
    return {"here": [] if where else here(query, limit), "results": [e for _, e in results[:40 if where else limit]], "skipped": len(refused), "refused": refused[:8], "errors": errors,
            "link": f"{where[0]}/{where[1]}" if where else ""}


# ── Installing ──────────────────────────────────────────────────────────────

def user_dir() -> Path:
    from .. import paths
    d = paths.root() / "skills"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _allowed(url: str, mine: "set[str] | None" = frozenset()) -> tuple[str, str, str, str] | None:
    """(owner, repo, branch, folder) when `url` is a SKILL.md in a known collection, or in a repository of `mine`: the
    ones the person linked to (`given`), or None where they clicked it themselves."""
    m = _RAW.match(url or "")
    if not m:
        return None
    owner, repo, branch, folder = m.groups()
    folder = urllib.parse.unquote(folder or "")
    if ".." in folder.split("/") or ((owner, repo, branch) not in CATALOGS and mine is not None and f"{owner}/{repo}".lower() not in mine):
        return None
    return owner, repo, branch, folder


def preview(url: str, mine: "set[str] | None" = frozenset()) -> dict:
    """What install would save, for the approval card. Raises ValueError."""
    where = _allowed(url, mine)
    if not where:
        raise ValueError("Primnox only adds skills from its known collections, or from a GitHub link you gave it yourself.")
    try:
        entry = next((e for e in _entries(*where[:3]) if e["url"] == url), None)
        fields, body = parse(_text(url))
    except Exception as exc:                                      # noqa: BLE001
        raise ValueError(f"{where[0]}/{where[1]} on GitHub couldn't be read. Check your connection and try again.") from exc
    name = (fields.get("name") or where[3].rsplit("/", 1)[-1] or where[1]).lower()
    if not NAME_RE.match(name):
        raise ValueError(f"{name!r} isn't a usable skill name.")
    from . import loader
    if name in loader.all_skills() and not (user_dir() / name).is_dir():
        raise ValueError(f"Primnox already has a skill called {name}.")
    if len(body) > MAX_SKILL_CHARS:
        raise ValueError("That skill is too long to add.")
    if entry is None:
        raise ValueError("That isn't a skill Primnox can add.")
    if entry["problems"]:
        raise ValueError("That skill can't work in Primnox: it needs " + " and ".join(entry["problems"]) + ".")
    files = entry["files"]
    base = url[:-len("SKILL.md")]
    try:
        programs = [{"name": f, "text": _text(base + urllib.parse.quote(f))} for f in elsewhere.scripts(files)]
    except Exception as exc:                                      # noqa: BLE001
        raise ValueError("The scripts of that skill couldn't be downloaded, so you couldn't read them first. Check your connection and try again.") from exc
    return {"name": name, "description": fields.get("description", ""), "body": body,
            "source": f"{where[0]}/{where[1]}", "url": url, "license": fields.get("license", ""),
            "files": files, "scripts": programs, "folder": where[3], "where": where}


def whole(p: dict) -> str:
    """Everything a person says yes to, as one text: the instructions, then each script."""
    return "\n\n".join([p["body"]] + [f"──── {s['name']} ────\n{s['text'].rstrip()}" for s in p["scripts"]])


def install(url: str, mine: "set[str] | None" = frozenset()) -> dict:
    p = preview(url, mine)
    target = user_dir() / p["name"]
    tmp = user_dir() / f".{p['name']}.part"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    about = p["license"].replace(chr(10), " ")
    head = (f"---\nname: {p['name']}\ndescription: {p['description'].replace(chr(10), ' ')}\n"
            f"source: {p['url']}\ninstalled: {time.strftime('%Y-%m-%d')}\n" + (f"license: {about}\n" if about else "") + "---\n\n")
    _save(tmp / "SKILL.md", head + p["body"] + "\n")
    total, base = len(p["body"]), p["url"][:-len("SKILL.md")]
    seen = {s["name"]: s["text"] for s in p["scripts"]}
    files = [f for f in p["files"] if ".." not in f.split("/") and not f.startswith("/") and Path(f).suffix.lower() not in elsewhere.PACKED]

    def fetch(rel: str) -> "str | None":
        if rel in seen:
            return seen[rel]
        try:
            text = _text(base + urllib.parse.quote(rel))
        except Exception:                                         # noqa: BLE001
            return None
        return None if "\0" in text or text.count("\ufffd") > 20 or len(text) > MAX_FILE_CHARS else text   # a picture or a font is no text

    with ThreadPoolExecutor(max_workers=16) as pool:
        texts = list(pool.map(fetch, files))
    # A script that finds half of what it needs fails in the middle of somebody's work.
    if seen and (gone := [f for f, t in zip(files, texts) if t is None and Path(f).suffix.lower() in elsewhere.CODE_SUFFIXES | {".json", ".yaml", ".yml", ".toml", ".xsd", ".xml"}]):
        shutil.rmtree(tmp, ignore_errors=True)
        raise ValueError(f"{gone[0]} couldn't be downloaded, and the skill's scripts may need it. Check your connection and try again.")
    kept = 0
    for rel, text in zip(files, texts):
        if text is None:
            continue
        if total + len(text) > MAX_TOTAL_CHARS:
            shutil.rmtree(tmp, ignore_errors=True)
            raise ValueError("That skill is too big to add.")
        _save(tmp / rel, text)
        total += len(text)
        kept += 1
    shutil.rmtree(target, ignore_errors=True)
    tmp.rename(target)
    from . import loader
    loader.all_skills(refresh=True)
    return {"name": p["name"], "files": kept, "scripts": len(seen), "source": p["source"]}


def _save(dest: Path, text: str) -> None:
    """As it came. Windows' own line ends broke every shell script."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8", newline="\n")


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
