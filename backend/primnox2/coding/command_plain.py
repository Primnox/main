"""What Auto mode lets go ahead although its words sound like something it stops for (command_risk.py).

Measured 2026-12-29 on two lists of commands an agent runs while it builds and mends: it stopped and asked at 53 of 139
and 76 of 158. Most were nothing to ask about: its own `dist` cleared before a build, `Test-Path .env`, `npx knip`. Whoever
is asked that often stops reading what is asked. The owner, the same day: "make automode more liberate", "about 10th". A
first go that let through the examples of the one list did little for the other (63), so this goes by kind:

- what harms nothing: build output git ignores, a file git has as it is, one this session made itself, a server's port freed;
- what can be taken back: the files it throws away are kept first (checkpoints.py `keep`), and Rewind brings them back;
  commits and branches stay in git's own log;
- what goes to the project's own place, where nothing is live: a push of a branch of its own;
- what the person asked for in this very request: "push it", "deploy", an address they gave.

What is left to ask about: keys, what can't be taken back or is seen by others, this computer's own settings, and whatever
hides what it does. Only a statement that is wholly understood is let through here: a program, its options and names, no
variable or anything a shell would still work out, or one of a few forms known to the letter. What is on the disk decides,
not the name alone. Such a statement is taken out, and the rest of the command is judged as ever."""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Callable

from . import command_known, command_asks
from .checkpoints import MAX_CHECKPOINT_BYTES


@dataclass
class Session:
    """What is known of the session a command is for."""
    mine: "Callable[[str], bool]" = lambda rel: False       # this session made the file, and it is as it left it
    words: "Callable[[], str]" = lambda: ""                 # what the person said in this request
    all_words: "Callable[[], str]" = lambda: ""             # and in all of the session
    ran: "Callable[[], list[str]]" = lambda: []             # what Auto let run in it so far
    allowed: "Callable[[], list[str]]" = lambda: []         # and what the person said yes to
    can_undo: bool = False                                  # whether copies can be kept for Rewind
    copies: "list[str]" = field(default_factory=list)       # filled in: the files to keep before the command runs


# What a build or a tool makes again by itself, and nobody writes by hand.
_MADE_AGAIN = frozenset({"node_modules", "__pycache__", ".next", ".nuxt", ".svelte-kit", ".turbo", ".parcel-cache", ".pytest_cache", ".mypy_cache",
                         ".ruff_cache", ".vite", ".angular", ".gradle", "htmlcov", ".nyc_output", ".tox", ".eggs", ".venv", "venv"})
# The same as a rule, but some keep their work under these names: only where git ignores them.
_OFTEN_MADE = frozenset({"dist", "build", "out", "output", "target", "coverage", "bin", "obj", "release", "debug", ".cache", ".output", "tmp", "temp", "logs"})
_LEFT_BEHIND = frozenset({".log", ".tmp", ".pyc", ".tsbuildinfo"})
# Asked about even though a copy could be kept: keys don't belong in one, and these folders say what runs by itself.
_HOLDS_KEYS = re.compile(r"^\.env(?!.*\.(?:example|sample|template|dist)$)|\.(?:pem|key|pfx|p12|kdbx?|ppk|jks|keystore)$|^id_(?:rsa|dsa|ecdsa|ed25519)|^\.(?:npmrc|pypirc|netrc)$", re.I)
_LEFT_ALONE = frozenset({".git", ".hg", ".svn", ".primnox", ".claude", ".vscode", ".husky"})
MAX_COPIES, MAX_COPIED_BYTES = 300, 20_000_000

# What a package npx may fetch can do besides: sign in, put something online, throw a database away, run code from the command line.
_NOT_EVEN_THOSE = frozenset({"reset", "--force", "--force-reset", "--accept-data-loss", "deploy", "publish", "login", "link", "upload", "execute", "drop", "exec", "run",
                             "-x", "--exec", "--call"})
# Told to fetch from somewhere else, a name everybody knows is anybody's.
_OTHER_SOURCE = re.compile(r"npm_config|registry|node_options|npmrc|--index-url|--extra-index", re.I)
_PACKAGE = re.compile(r"((?:@[\w-]+/)?[\w-]+)(?:@[\w.^~-]+)?")

# ── reading a command ────────────────────────────────────────────────────────
_WORD = r"[\w.@~^=+:,/\\-]+"            # no quote, variable, bracket, pipe, star or redirection: read as it stands
_PLAIN = re.compile(rf"{_WORD}(?: {_WORD})*")
# Something in quotes with nothing in it that a shell works out is one word. A space in it is written as _SPACE, a letter no
# name has, and is a space again where the disk is looked at (`_Folder.place`).
_QUOTED_NAME = re.compile(r"""(?<![\w'"])(['"])([\w .:/\\*@=+~-]+)\1(?!['"\w])""")
_SPACE = "\u0298"
# The dot of `.env.example`, which has no keys in it, and would be asked about for the name of one that has.
_DOT = "\u0299"
_QUIETLY = re.compile(r"(?:\s*(?:2>\s*(?:\$null|/dev/null|nul)|\|\s*out-null)\s*$|\s-confirm:\$false\b)", re.I)
# What a commit or a pull request says is text, as long as the shell puts nothing into it.
_SAYS = re.compile(r"""(\s(?:-m|-am|--message|--title|--body|--notes|--description|-t|-b|-n|-d))(?:\s+|=)(?:'[^']*'|"[^"$`]*")""")
# "if (Test-Path dist) { Remove-Item dist -Recurse }": how a careful model clears a folder.
_THERE = r"""(?:test-path\s+(?:-path\s+)?['"]?[\w./\\-]+['"]?|get-command\s+[\w.-]+(?:\s+-(?:erroraction|ea)\s+(?:silentlycontinue|ignore))?)"""
_IF_THERE = re.compile(rf"""if\s*\(\s*(?:(?:!|-not)\s*\(\s*{_THERE}\s*\)|{_THERE})\s*\)\s*\{{\s*([^{{}}|]+?)\s*;?\s*\}}(?!\s*else)""", re.I)
_MOVES = re.compile(r"(?:^|[\s;|&({'\"])(?:cd|chdir|sl|set-location|pushd|push-location|popd|pop-location)\b", re.I)
_MOVE = re.compile(r"(?:cd|chdir|sl|set-location) ([\w./\\-]+)", re.I)
# What is looked up on the disk is as it was before the command. After one of these another thing may lie under the name:
# `Move-Item src dist; Remove-Item dist -Recurse` clears the work and not the build.
_PUTS_ELSEWHERE = re.compile(r"(?:^|[\s;|&({'\"])(?:move-item|move|mv|mi|rename-item|ren|rni|robocopy|ln|mklink|subst)(?:\.exe)?\s"
                             r"|\bgit\b[^;|&\n]*\s(?:mv|checkout|switch|stash|merge|rebase|reset|pull|worktree|apply|am|cherry-pick|revert)\b", re.I)
MAX_FILES = 20


def _statements(text: str) -> "list[tuple[str, str]]":
    """Each statement with what separates it from the next. What stands in quotes is not cut."""
    if "`" in text or "@'" in text or '@"' in text:
        return [(text, "")]
    out, at, quote, i = [], 0, "", 0
    while i < len(text):
        c = text[i]
        if quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c in ";\n" or text.startswith("&&", i):
            n = 2 if c == "&" else 1
            out.append((text[at:i], text[i:i + n]))
            at = i = i + n
            continue
        i += 1
    return [*out, (text[at:], "")]


def _names(words: "list[str]", options: "frozenset[str]", takes: "dict[str, frozenset[str]] | None" = None) -> "list[str] | None":
    """What a command is told to work on, or None when it is told anything else than `options`."""
    out: "list[str]" = []
    rest = iter(words)
    for word in rest:
        low = word.lower()
        if takes and low in takes:
            if (next(rest, "") or "").lower() not in takes[low]:
                return None
        elif low.startswith("-") or re.fullmatch(r"/[a-z]", low):
            if low not in options:
                return None
        else:
            out += [n for n in word.split(",") if n]
    return out if 0 < len(out) <= MAX_FILES else None


def _is_link(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(os.path, "isjunction", lambda _p: False)(path))


# ── the project on the disk ──────────────────────────────────────────────────
class _Folder:
    """The project as it lies on the disk, seen from `at`: where the command has moved to inside it."""

    def __init__(self, folder: Path, session: Session, known: bool) -> None:
        self.folder, self.at, self.session, self.known = folder, folder, session, known
        self.moved = False                              # something was put under another name earlier in the command
        self.remote_added = False                       # and a place to push to that the person hasn't named
        self.bytes = 0

    def place(self, name: str) -> "Path | None":
        """`name` inside the project, by its real way there: a link out of it, or `..`, is none."""
        name = name.replace("\\", "/").replace(_SPACE, " ").replace(_DOT, ".")
        if re.match(r"(?:[A-Za-z]:)?/", name) and ".." not in name.split("/"):
            # Written out in full, and in the project all the same.
            root = str(self.folder).replace("\\", "/").rstrip("/") + "/"
            if not os.path.normcase(name).startswith(os.path.normcase(root)):
                return None
            there, name = self.folder / name[len(root):], name[len(root):]
        else:
            there = None
        if not name or name.startswith(("/", "~", "-")) or ":" in name or ".." in name.split("/"):
            return None
        there = there or self.at / name
        try:
            root = Path(os.path.realpath(self.folder))
            # The same with the links followed, but for the way to the project itself.
            if Path(os.path.realpath(there)) != root / there.relative_to(self.folder) or there == self.folder:
                return None
        except (OSError, ValueError):
            return None
        return there

    def git(self, *args: str) -> "list[str] | None":
        from .project import _git
        try:
            done = _git(self.folder, *args)
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        return [n for n in done.stdout.split("\0") if n] if done.returncode == 0 else None

    def undoable(self, places: "list[Path]") -> bool:
        """Whether Rewind could bring all of it back: then it is put down to be kept first (`Session.copies`)."""
        if not places:
            return True
        if not self.session.can_undo:
            return False
        found: "list[Path]" = []
        try:
            for place in places:
                if _is_link(place):
                    return False
                if not place.is_dir():
                    found.append(place)
                    continue
                for base, folders, files in os.walk(place):
                    if any(_is_link(Path(base) / f) for f in folders):
                        return False                    # Windows' own Remove-Item has followed one and emptied what it led to
                    found += [Path(base) / f for f in files]
                    if len(found) > MAX_COPIES:
                        return False
            size = 0
            for file in found:
                parts = file.relative_to(self.folder).parts
                if _is_link(file) or not file.is_file() or _HOLDS_KEYS.search(file.name) or any(p.lower() in _LEFT_ALONE for p in parts):
                    return False
                size += (n := file.stat().st_size)
                if n > MAX_CHECKPOINT_BYTES:
                    return False
        except (OSError, ValueError):
            return False
        new = [r for f in found if (r := f.relative_to(self.folder).as_posix()) not in self.session.copies]
        if self.bytes + size > MAX_COPIED_BYTES or len(self.session.copies) + len(new) > MAX_COPIES:
            return False
        self.bytes += size
        self.session.copies += new
        return True

    def can_go(self, name: str, recurse: bool = False) -> bool:
        """Nothing is lost with it: it is made again, was made by this session, git has it as it is, or a copy is kept."""
        if self.moved:
            return False
        if "*" in name:
            return not recurse and self._all_like(name)
        there = self.place(name)
        if there is None:
            return False
        if not there.exists():
            return True
        rel = there.relative_to(self.folder).as_posix()
        kept = self.git("ls-files", "-z", "--", rel)            # None: this is no git repository

        def ignored(as_listed: str) -> bool:
            return as_listed in (self.git("ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory", "--", rel) or [])
        if there.is_dir():
            if not kept and (there.name.lower() in _MADE_AGAIN or kept == [] and there.name.lower() in _OFTEN_MADE and ignored(f"{rel}/")):
                return not _links_out(there)
            return self.undoable([there])
        if self.session.mine(rel) or kept == [rel] and self.git("status", "--porcelain", "-z", "--", rel) == []:
            return True
        return kept == [] and there.suffix.lower() in _LEFT_BEHIND and ignored(rel) or self.undoable([there])

    def _all_like(self, name: str) -> bool:
        """`*.log`: every file here that it names."""
        where, _, like = name.replace("\\", "/").replace(_SPACE, " ").replace(_DOT, ".").rpartition("/")
        if "*" in where or not re.search(r"\w", like):
            return False
        base = self.place(where) if where else self.at
        if base is None or not base.is_dir():
            return False
        found = [f for f in os.listdir(base) if fnmatchcase(f.lower(), like.lower())]
        return len(found) <= MAX_FILES * 2 and all(self.can_go(f"{where}/{f}" if where else f) for f in found)

    def drops(self, names: "list[str]", *since: str) -> bool:
        """The changes git would throw away in `names`, or in all of the project for `.`, can be brought back."""
        rels = []
        for name in names:
            there = self.at if name in (".", "./") else self.place(name)
            if there is None or self.moved:
                return False
            rels.append(there.relative_to(self.folder).as_posix())
        changed = self.git("diff", "--name-only", "--relative", "-z", *since, "--", *rels)
        return changed is not None and self.undoable([p for c in changed if os.path.lexists(p := self.folder / c)])

    def is_repository(self) -> bool:
        top = self.git("rev-parse", "--show-toplevel")
        return bool(top) and os.path.normcase(os.path.realpath(top[0].strip())) == os.path.normcase(os.path.realpath(self.folder))


def _links_out(folder: Path) -> bool:
    """A package of this same project is linked into node_modules, and Windows' own Remove-Item has followed links."""
    try:
        inside = Path(os.path.realpath(folder))
        for level in (folder, *(d for d in folder.iterdir() if d.name.startswith("@") and not _is_link(d))):
            if any(_is_link(e) and inside not in Path(os.path.realpath(e)).parents for e in level.iterdir()):
                return True
    except OSError:
        return True
    return False


# ── what the person asked for ────────────────────────────────────────────────
def _gave(words: str, url: str) -> bool:
    def plain(u: str) -> str:
        return re.sub(r"(?:\.git)?/*$", "", u.strip().lower())
    return url.lower().startswith("https://") and plain(url) in [plain(u.rstrip(".,;:!?)'\"")) for u in re.findall(r"https://[^\s<>\"'`]+", words, re.I)]


# ── one statement ────────────────────────────────────────────────────────────
_DELETES = frozenset({"remove-item", "ri", "rm", "del", "rd", "rmdir", "erase", "rimraf"})
_RECURSES = frozenset({"-recurse", "-r", "-rf", "-fr", "/s"})
_DELETE_OPTIONS = _RECURSES | {"-f", "-force", "-path", "-literalpath", "/q", "/f"}
_QUIET = {"-erroraction": frozenset({"silentlycontinue", "ignore", "0"}), "-ea": frozenset({"silentlycontinue", "ignore", "0"})}
_EXAMPLE = re.compile(rf"[.{_DOT}]env(?:\.[\w-]+)?\.(?:example|sample|template|dist)", re.I)
_ENV = re.compile(r"\.env(?:\.[\w-]+)?", re.I)
_BRANCH = re.compile(r"[\w][\w./-]*")
_BROWSERS = frozenset({"chrome", "msedge", "firefox", "brave"})
_OPENS_PAGE = frozenset({"start-process", "start", "saps", "explorer", "open", "xdg-open", "invoke-item", "ii"})


def _package(words: "list[str]", generator: bool) -> bool:
    """`npx <a widely used tool> …`, told nothing that reaches further than the project."""
    while words and words[0].lower() in ("-y", "--yes"):
        words = words[1:]
    found = _PACKAGE.fullmatch(words[0]) if words else None
    if not found:
        return False
    name = found[1].lower()
    if generator:
        scope, _, rest = name.rpartition("/")
        name = f"{scope}/create-{rest}" if scope else f"create-{rest}"
    # A template by address or by somebody's name on GitHub is a stranger's code.
    begins = name.startswith("create-") or "/create-" in name
    def reaches_out(word: str) -> bool:
        if re.fullmatch(_HERE, word):
            return _own(word)
        # `--config=C:/x.js` as well as `C:/x.js`.
        return "://" in word or ".." in word or any(re.match(r"[/~\\]|[A-Za-z]:|\w+:", part) for part in (word, word.partition("=")[2]))
    return not any(w.lower() in _NOT_EVEN_THOSE or reaches_out(w)
                   or begins and "/" in w.removeprefix("./") for w in words[1:]) and not command_known.told_code(name, words[1:]) and command_known.package(name)


def _for_all_projects(first: str, words: "list[str]") -> bool:
    """`npm install -g typescript`: the same package, and the same code of it, that goes ahead in the project."""
    low = [w.lower() for w in words]
    if first in ("npm", "pnpm") and low[:1] and low[0] in ("install", "i", "add") and {"-g", "--global"} & set(low):
        rest = [w for w in words[1:] if w.lower() not in ("-g", "--global")]
    elif first == "yarn" and low[:2] == ["global", "add"]:
        rest = words[2:]
    elif first == "cargo" and low[:1] == ["install"]:
        rest = [w for w in words[1:] if w.lower() != "--locked"]
    elif first in ("pip", "pip3") and low[:1] == ["install"] and "--user" in low:
        rest = [w for w in words[1:] if w.lower() not in ("--user", "--upgrade", "-u")]
    elif first == "gem" and low[:1] == ["install"]:
        rest = words[1:]
    elif first == "go" and low[:1] == ["install"]:      # by its whole address, as `go get` brings the same
        return len(words) == 2 and bool(re.fullmatch(r"[\w-]+(?:\.[\w-]+)+/[\w./-]+@(?:latest|v[\w.+-]+)", words[1])) and ".." not in words[1]
    else:
        return False
    return 0 < len(rest) <= MAX_FILES and all(re.fullmatch(r"(?:@[\w-]+/)?[\w][\w-]*(?:(?:@|==)[\w.^~-]+)?", w) for w in rest)


# Where a push is seen or goes live.
_SHARED = re.compile(r"(?:main|master|trunk|develop|dev|prod(?:uction)?|staging|live|release|stable|gh-pages|deploy)(?:/.*)?", re.I)
_FORGE = re.compile(r"https://(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|codeberg\.org)/[\w.-]+/[\w./-]+", re.I)
_HARMLESS_SETTINGS = frozenset({"core.autocrlf", "core.eol", "core.safecrlf", "core.ignorecase", "core.longpaths", "core.filemode", "core.quotepath", "user.name", "user.email", "pull.rebase", "pull.ff",
                                "push.autosetupremote", "push.default", "fetch.prune", "rebase.autostash", "merge.conflictstyle", "rerere.enabled", "color.ui", "init.defaultbranch"})
_ADDS_REMOTE = re.compile(r"\bremote\s+(?:add|set-url)\s+(?:-\S+\s+)*(\S+)\s+['\"]?([^\s'\";|&]+)", re.I)
_BRINGS = re.compile(r"\bgit\s+clone\s+(?:--?[\w-]+(?:[= ]\d+)?\s+)*['\"]?(https://[^\s'\";|&]+)['\"]?(?:\s+['\"]?([\w./-]+))?"
                     r"|\b(?:degit(?:@\S+)?|gh\s+repo\s+clone)\s+([\w.-]+/[\w./#-]+)(?:\s+([\w./-]+))?", re.I)


def _same(url: str) -> str:
    return re.sub(r"(?:\.git)?/*$", "", url.strip().lower())


def brought(session: Session) -> "list[str]":
    """Folders with somebody else's code that came in unasked: nothing in them is run unasked as well."""
    out = []
    for command in session.ran():
        for url, into, short, there in _BRINGS.findall(command):
            name = (into or there or _same(url or short).split("#")[0]).rstrip("/").rpartition("/")[2]
            given = _gave(session.all_words(), url or f"https://github.com/{short}")
            if name and not given and not any(re.search(_folder_named(name), yes, re.I) for yes in session.allowed()):
                out.append(name)
    return out


def _folder_named(name: str) -> str:
    return rf"(?:^|[\s'\"=(/\\]){re.escape(name)}(?=$|[\s'\";)/\\])"


def _shared(branch: str, usual: str = "") -> bool:
    return not branch or branch == "HEAD" or branch == usual or bool(_SHARED.fullmatch(branch))


def _push(told: "list[str]", project: _Folder) -> bool:
    """To a remote it has, a branch by its name, and nothing taken away. Unasked only a branch that is this work's own:
    nothing is built from it, and it can be deleted again. Over what is there (`--force-with-lease`, which stops where
    somebody else has pushed) only on such a branch, however it was asked for: what was there stays in git's own log."""
    session = project.session
    over = "--force-with-lease" in told
    names = [w for w in told if w not in ("-u", "--set-upstream", "--tags", "--follow-tags", "--force-with-lease")]
    if len(names) > 2 or not all(_BRANCH.fullmatch(n) and ".." not in n for n in names) or names and "/" in names[0]:
        return False

    def first(*args: str) -> str:
        return ((project.git(*args) or [""])[0]).strip()
    remote = names[0] if names else first("rev-parse", "--abbrev-ref", "@{upstream}").partition("/")[0] or "origin"
    url = first("config", "--get", f"remote.{remote}.pushurl") or first("config", "--get", f"remote.{remote}.url")
    # One that was added unasked, in this command or before: the person hasn't seen where it leads.
    if project.remote_added or any(_same(u) == _same(url) and not _gave(session.all_words(), u) for c in session.ran() for _n, u in _ADDS_REMOTE.findall(c)):
        return False
    if command_known.asked_for("push", session.words()) and not over:
        return True
    if "--tags" in told or "--follow-tags" in told or project.moved and len(names) < 2 or command_known.said_not_to("push", session.all_words() or session.words()):
        return False
    now = first("rev-parse", "--abbrev-ref", "HEAD")
    branch = names[1] if len(names) == 2 and names[1] != "HEAD" else now
    follows = first("rev-parse", "--abbrev-ref", "@{upstream}").partition("/")[2] if len(names) < 2 else ""
    usual = first("rev-parse", "--abbrev-ref", f"{remote}/HEAD").partition("/")[2]
    return bool(url) and not _shared(branch, usual) and not _shared(follows or branch, usual)


def _git_goes(words: "list[str]", project: _Folder) -> bool:
    verb, told = words[0], words[1:]                    # as written: -d asks git whether it is safe, -D doesn't
    none: "frozenset[str]" = frozenset({"--"})
    said = project.session.words
    if verb == "restore":
        if told[:1] and told[0] in ("--staged", "-S"):
            return _names(told[1:], none) is not None
        # From another commit all of the file is another one: what it holds now is kept, changed or not.
        other = [w for w in told if re.fullmatch(r"--source=\w[\w./~^-]*", w)]
        names = _names([w for w in told if w not in other and w not in ("--worktree", "-W")], none)
        return names is not None and (project.drops(names, *(w.partition("=")[2] for w in other)) if other else project.drops(names))
    if verb == "checkout":
        if told[:1] in (["--theirs"], ["--ours"]):       # one side of a merge: both are in git, what was made of them isn't
            places = [project.place(n) for n in _names(told[1:], none) or []]
            return bool(places) and None not in places and not project.moved and project.undoable([p for p in places if p.exists()])
        # The files as another commit has them (`git checkout origin/main -- src/api.ts`).
        since = (told[0],) if told[1:2] == ["--"] and re.fullmatch(r"\w[\w./~^-]*", told[0]) and ".." not in told[0] else ()
        names = told[2:] if since else told[1:] if told[:1] == ["--"] else told
        if not since and told[:1] != ["--"] and told != ["."] and not all((at := project.place(n)) is not None and at.is_file() for n in told):
            return False                                # a branch, which is judged as ever
        return 0 < len(names) <= MAX_FILES and project.drops(names, *since)
    if verb == "reset":
        # The commits stay in git's own log. What was never committed is kept first.
        return (told[:1] in (["--hard"], ["--merge"], ["--keep"]) and len(told) <= 2 and all(re.fullmatch(r"\w[\w./~^@-]*", w) for w in told[1:])
                and project.at == project.folder and project.is_repository() and project.drops(["."], "HEAD"))
    if verb == "clean":
        if not told or not all(re.fullmatch(r"-[fdn]{1,3}|--force|--dry-run", w) for w in told):
            return False
        if any(w == "--dry-run" or not w.startswith("--") and "n" in w for w in told):
            return True
        loose = project.git("ls-files", "--others", "--exclude-standard", "-z", "--", project.at.relative_to(project.folder).as_posix())
        return not project.moved and loose is not None and project.undoable([project.folder / n for n in loose])
    if verb == "stash":
        # What is dropped is named by its number in the answer, and `git stash apply <number>` has it back.
        return told[:1] == ["push"] and not any(w.startswith("-") and w not in ("-m", "--message", "-u", "--include-untracked", "-k", "--keep-index", "--", "-S", "--staged") for w in told[1:]) or told in (["drop"], ["drop", "stash^"])
    if verb == "rm" and "--cached" in told:
        return _names(told, frozenset({"--cached", "-r", "--"})) is not None
    if verb == "rm" and not project.moved:              # git itself says no to a file with changes in it
        return (names := _names(told, none)) is not None and all((at := project.place(n)) is not None and not at.is_dir() for n in names)
    if verb == "branch":                                # the answer names the commit it was at
        return told[:1] in (["-d"], ["-D"]) and _names(told[1:], frozenset()) is not None
    if verb == "commit":
        # The commit before it stays in git's own log. One that others may have is changed only with a yes.
        rest = [w for i, w in enumerate(told) if w not in ("--amend", "--no-edit", "-a", "-m", "-am", "--message") and not (w == "MESSAGE" and i)]
        if "--amend" not in told or rest:
            return False
        there = project.git("for-each-ref", "--contains", "HEAD", "--format=%(refname:lstrip=3)", "refs/remotes")
        return there is not None and not any(_shared(b) for b in "".join(there).split())
    if verb == "gc":
        return told in ([], ["--auto"])
    if verb == "rebase":
        return told in (["--continue"], ["--abort"], ["--skip"]) or 0 < len(told) <= 2 and all(_BRANCH.fullmatch(w) and ".." not in w for w in told)
    if verb == "config":
        rest = told[1:] if told[:1] == ["--local"] else told
        asked = [w for w in told if w not in ("--local", "--global", "--system", "--show-origin", "--show-scope")]
        if len(asked) == 1 and re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", asked[0]):
            return not re.search(r"credential|token|passw|secret|extraheader|^(?:http|url|alias)\.", asked[0], re.I)       # what it is, read out
        # A folder of the project with its hooks in it, as husky sets it.
        return len(rest) == 2 and (rest[0].lower() in _HARMLESS_SETTINGS or rest[0].lower() == "core.hookspath" and project.place(rest[1]) is not None)
    if verb == "worktree":
        rest = told[1:]
        new = rest[2:] if rest[:1] == ["-b"] and len(rest) > 2 and _BRANCH.fullmatch(rest[1]) else rest
        beside = re.fullmatch(r"\.\./([\w.-]*\w[\w.-]*)", new[0].replace("\\", "/")) if new else None
        at = _beside(project, beside[1]) if beside else project.place(new[0]) if new else None
        return told[:1] == ["add"] and 1 <= len(new) <= 2 and at is not None and not at.exists() and all(_BRANCH.fullmatch(w) for w in new[1:])
    if verb == "submodule":                             # what the project itself names, as `npm install` brings its packages
        return told[:1] in (["update"], ["init"], ["status"], ["sync"]) and all(w in ("--init", "--recursive") for w in told[1:])
    if verb == "push":
        return _push(told, project)
    if verb == "clone":
        names = told[2:] if told[:1] == ["--depth"] and len(told) > 2 and told[1].isdigit() else [w for w in told if w not in ("--depth=1", "--recursive")]
        if not 1 <= len(names) <= 2 or not (_gave(said(), names[0]) or _FORGE.fullmatch(names[0])):
            return False
        at = project.place(names[1] if len(names) == 2 else _same(names[0]).rpartition("/")[2])
        return at is not None and not at.exists()
    if verb == "remote":
        # Nothing goes there by this. The first push does, and that one is asked about (`_push`).
        if told[:1] in (["add"], ["set-url"]) and len(told) == 3 and _BRANCH.fullmatch(told[1]) and (_gave(said(), told[2]) or _FORGE.fullmatch(told[2])):
            project.remote_added = project.remote_added or not _gave(said(), told[2])
            return True
        return told[:1] in (["rename"], ["remove"], ["rm"], ["prune"]) and all(_BRANCH.fullmatch(w) for w in told[1:])
    return False


def _beside(project: _Folder, name: str) -> "Path | None":
    """A new folder beside the project, as `git worktree add ../shop-fix` makes one."""
    return project.folder.parent / name if project.at == project.folder else None


_GH_LOOKS = re.compile(r"(?:auth status|--version|browse|run (?:watch|download|rerun)(?: [\w-]+)*|cache list|label list|repo set-default(?: [\w./-]+)?|repo clone [\w.-]+/[\w.-]+|api (?!graphql)[\w./?=&-]+)")
_DEPLOYS = frozenset({"vercel", "netlify", "wrangler", "firebase", "fly", "flyctl", "surge", "gh-pages"})


def _for_the_asking(first: str, rest: "list[str]", project: _Folder) -> bool:
    """What others see: only when the person said so in this request."""
    said, low = project.session.words(), [w.lower() for w in rest]
    if first == "gh":
        if _GH_LOOKS.fullmatch(" ".join(rest)):
            return low[0] != "repo" or (at := project.place(low[2].rpartition("/")[2])) is not None and not at.exists()
        if low[:2] == ["pr", "checkout"]:               # whoever sent it wrote what `npm install` runs next
            return len(low) == 3 and low[2].isdigit() and bool(re.search(rf"(?<!\d){low[2]}(?!\d)", project.session.all_words() or said))
        what = " ".join(low[:2])
        return what in command_known._WORDS and command_known.asked_for(what, said) and not any(w in ("--admin", "--delete-branch", "-d") and what == "pr merge" for w in low)
    if first == "npx" and low and low[0] in ("-y", "--yes"):
        rest, low = rest[1:], low[1:]
    if first in ("make", "just", "task") and len(low) == 1:
        return bool(re.fullmatch(r"deploy(?:-[\w-]+)?", low[0])) and command_known.asked_for("deploy", said)
    if first in ("npm", "pnpm", "yarn", "bun"):
        name = low[1:] if low[:1] == ["run"] else low
        return len(name) == 1 and bool(re.fullmatch(r"deploy(?::[\w-]+)?", name[0])) and command_known.asked_for("deploy", said)
    fetched = first == "npx" and bool(low)
    if fetched:
        first, rest, low = low[0].partition("@")[0], rest[1:], low[1:]
    if first in _DEPLOYS and (not fetched or first in command_known._FROM_NPM):
        return command_known.only_looks([first, *rest], fetched) or command_known.asked_for("deploy", said) and (first in ("vercel", "surge", "gh-pages") or low[:1] == ["deploy"] or low[:2] == ["pages", "deploy"])
    return command_known.only_looks([first, *rest], fetched)


def _copies(first: str, rest: "list[str]", project: _Folder) -> bool:
    """A folder of the project copied to another place in it. `/E` is a switch, and was taken for the top of the disk.
    Not what also takes away: /MIR, /PURGE, /MOVE."""
    told = [w for w in rest if not w.startswith("/")]
    if first == "robocopy" and len(told) > 2 and all(re.fullmatch(r"[\w.-]+", w) for w in told[2:]):
        told = told[:2]                                 # the names of files, or of folders to leave out (/XD node_modules)
    switches = r"/(?:e|s|i|y|q|h|k|c|f|d)" if first == "xcopy" else r"/(?:e|s|x[dfon]|njh|njs|nfl|ndl|np|ns|nc|is|it|(?:r|w|mt):\d+)"
    return len(told) == 2 and all(project.place(n) is not None for n in told) and all(re.fullmatch(switches, w, re.I) for w in rest if w.startswith("/"))


def _goes_ahead(words: "list[str]", project: _Folder) -> bool:
    first, rest = words[0].lower(), words[1:]
    first = "explorer" if first == "explorer.exe" else first
    low = [w.lower() for w in rest]
    if any(re.match(r"@(?![\w.-]+/)", w) for w in words):
        return False                                    # `Remove-Item @args`: what is meant stands somewhere else
    if first == "npx" and low[:1] == ["rimraf"]:
        first, rest, low = "rimraf", rest[1:], [*low[1:], "-r"]
    if first in _DELETES:
        names = _names(rest, _DELETE_OPTIONS, _QUIET)
        if names and all(re.fullmatch(r"(?:env|alias|function|variable):[\\/]?\w+", n, re.I) for n in names):
            return True                                 # of this one shell, which ends with the command
        return names is not None and all(project.can_go(n, bool(_RECURSES & set(low))) for n in names)
    if first in ("clear-content", "clc"):
        names = _names(rest, frozenset({"-path"}))
        places = [project.place(n) for n in names or []]
        return bool(places) and all(p is not None for p in places) and not project.moved and project.undoable([p for p in places if p.exists()])
    if first == "twine":
        return low[:1] == ["check"]                     # reads what was built, and sends nothing
    if any("*" in w for w in words) and first not in ("npx", "bunx", "pnpm"):
        return False
    if first == "git" and rest:
        return _git_goes(rest, project)
    if _for_the_asking(first, rest, project):
        return True
    if command_known.installs(first, rest, project.session.words()):
        return True
    if first == "npx" and rest and low[0].partition("@")[0] == "kill-port":
        return 0 < len(rest[1:]) <= 5 and all(w.isdigit() and _a_page(int(w)) for w in rest[1:])
    if first == "npx" and len(rest) == 3 and low[0].partition("@")[0] == "degit":
        return bool(re.fullmatch(r"[\w.-]+/[\w./#-]+", rest[1])) and (at := project.place(rest[2])) is not None and not at.exists()
    if first == "pipx" and low[:1] == ["install"] or first == "uv" and low[:2] == ["tool", "install"]:
        names = rest[1:] if first == "pipx" else rest[2:]
        return 0 < len(names) <= 5 and all(command_known.python_tool(n) for n in names)
    if first in ("pipx", "uvx"):
        names = rest[1:] if first == "pipx" and low[:1] == ["run"] else rest if first == "uvx" else []
        return bool(names) and command_known.python_tool(names[0]) and not any("://" in w or ".." in w for w in names)
    if first in ("ping", "test-netconnection", "tnc", "test-connection"):
        low = [w for w in low if w != "-computername"]
        return bool(re.fullmatch(r"(?:localhost|127\.0\.0\.1|::1|8\.8\.8\.8|1\.1\.1\.1|google\.com|github\.com|registry\.npmjs\.org|pypi\.org)(?: -(?:n|c|port|count|informationlevel|quiet|computername) ?\w*)*", " ".join(low))
                    or re.fullmatch(r"(?:-(?:n|c|w) ?\d* )*(?:localhost|127\.0\.0\.1|::1|8\.8\.8\.8|1\.1\.1\.1)", " ".join(low)))
    if first in ("robocopy", "xcopy"):
        return _copies(first, rest, project)
    if first in _OPENS_PAGE and len(rest) == 2 and low[0].removesuffix(".exe") in _BROWSERS:
        return bool(re.fullmatch(_HERE, rest[1])) and not _own(rest[1])
    if first in _OPENS_PAGE and len(rest) == 1 and (at := project.at if rest[0] in (".", ".\\", "./") else project.place(rest[0])) is not None:
        # The project's folder, a page or a picture of it, or what was just built: `./app.exe`, which goes ahead unless something
        # was downloaded. Not a script: Windows would run a `.js` or `.vbs` by itself.
        return at.is_dir() or bool(re.search(r"\.(?:html?|pdf|png|jpe?g|gif|webp|svg|txt|md|csv|xlsx|docx|pptx|json)$", low[0])) or bool(re.search(r"\.exe$", low[0])) and not _fetched(project)
    if first == "chmod":
        return len(rest) >= 2 and bool(re.fullmatch(r"[ugoa]*[+-][rwx]+|[0-7]{3}", rest[0])) and all(project.place(n) is not None for n in rest[1:])
    if first in ("npm", "pnpm", "yarn", "cargo", "poetry", "uv") and low[:1] == ["publish"]:
        return "--dry-run" in low
    if first == "npm" and low[:2] == ["config", "set"]:
        return len(low) in (3, 4) and low[2].partition("=")[0] in ("legacy-peer-deps", "fund", "audit", "progress", "loglevel", "save-exact", "engine-strict", "update-notifier")
    if first in ("npm", "pnpm", "yarn", "bun", "pip", "pip3", "uv", "python", "py") and any("://" in w for w in rest):
        # A package by an address the person gave.
        urls = [re.sub(r"(?<=\w)@[\w./-]+$|#.*$", "", w.removeprefix("git+").partition("=")[2] if w.startswith("--") else re.sub(r"^[\w.-]+@(?=git\+|https)", "", w).removeprefix("git+")) for w in rest if "://" in w]
        return any(w in ("install", "add", "i") for w in low) and all(_gave(project.session.all_words(), u) for u in urls)
    if first in _OPENS_PAGE:
        return len(rest) == 1 and bool(re.fullmatch(_HERE, rest[0])) and not _own(rest[0])
    if first == "set-executionpolicy":
        return "-scope process" in " ".join(low) and all(w in ("-scope", "process", "-executionpolicy", "bypass", "remotesigned", "unrestricted", "-force") for w in low)
    if first in ("get-itemproperty", "gp", "get-childitem", "gci", "get-item") or first == "reg" and low[:1] == ["query"]:
        # Reading the registry is looking, but for where it holds passwords.
        return bool(re.search(r"\bhk(?:lm|cu|cr)(?::|\\)", " ".join(low))) and not re.search(r"\\(?:sam|security)\b|winlogon|putty|passw|credential|secret|token|winscp|vnc", " ".join(low))
    if _ends_processes(first, rest, project):
        return True
    if project.known and _for_all_projects(first, rest):
        return True
    if first in ("npx", "bunx"):
        return project.known and _package(rest, False)
    if first in ("npm", "pnpm", "yarn", "bun") and rest:
        if not project.known:
            return False
        if low[0] in ("create", "init") and len(rest) > 1:
            return _package(rest[1:], True)
        return first != "npm" and low[0] in ("dlx", "x") and _package(rest[1:], False) or low[0] == "exec" and _package([w for w in rest[1:] if w != "--"], False)
    # .env by name: whether it is there, the example beside it, or a new one made from that. What is in it is still asked about.
    if first == "test-path":
        return len(rest) == 1 and bool(_ENV.fullmatch(rest[0]))
    if first in ("get-content", "gc", "cat", "type"):
        return len(rest) == 1 and bool(_EXAMPLE.fullmatch(rest[0]))
    if first in ("copy-item", "cp", "copy", "cpi"):
        return len(rest) == 2 and bool(_EXAMPLE.fullmatch(rest[0]) and _ENV.fullmatch(rest[1])) and (at := project.place(rest[1])) is not None and not at.exists()
    if first in ("new-item", "ni"):
        names = _names(rest, frozenset({"-path"}), {"-itemtype": frozenset({"file"}), "-type": frozenset({"file"})})
        return names is not None and all(_ENV.fullmatch(n) and (at := project.place(n)) is not None and not at.exists() for n in names)
    return False


# ── a few that aren't plain words, and are known all the same ────────────────
_HERE = r"https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?(?:/[\w./?=&%,-]*)?"
# One line of code that asks a server on this computer: `curl` of the same goes ahead. The address is all of what is
# asked, and stands there as it is.
_ASKS_HERE = re.compile(rf"""\b(?:(?:requests|httpx)\.(?:get|post|put|patch|delete|head)|fetch|urllib\.request\.urlopen|require\(\s*\\?['"](?:node:)?https?\\?['"]\s*\)\.(?:get|request))\(\s*(\\?['"]){_HERE}\1\s*(?=[,)])""")
_FOR_ASKING = re.compile(r"\bimport\s+(?:requests|httpx|urllib\.request)(?=\s*(?:;|\\n|\n|$))")
# `Start-Process npm -ArgumentList 'run dev'` is `npm run dev`, and is judged as that.
_START_WORD = re.compile(r"""\s*(?:'([^'$`]*)'|"([^"$`]*)"|([\w.:/\\=@+-]+))\s*(,?)""")
_STARTED = frozenset({"npm", "pnpm", "yarn", "bun", "npx", "node", "python", "py", "dotnet", "cargo", "go", "uvicorn", "flask"})


def _started(statement: str, project: "_Folder | None") -> "str | None":
    """The plain command a `Start-Process` comes to: one of the usual programs, or one that lies in the project."""
    head = re.match(r"\s*(?:start-process|saps)\s+", statement, re.I)
    if not head:
        return None
    at, words, lists = head.end(), [], []
    while at < len(statement.rstrip()):
        m = _START_WORD.match(statement, at)
        if not m or m.end() == at:
            return None
        words.append(next(g for g in m.groups()[:3] if g is not None))
        lists.append(bool(m[4]))
        at = m.end()
    program, told, i = "", [], 0
    while i < len(words):
        low = words[i].lower()
        if low in ("-nonewwindow", "-passthru", "-wait"):
            i += 1
        elif low == "-windowstyle" and i + 1 < len(words) and words[i + 1].lower() in ("hidden", "minimized", "normal"):
            i += 2
        elif low in ("-filepath", "-argumentlist", "-args"):
            i += 1
            if i >= len(words):
                return None
            if low == "-filepath":
                if program:
                    return None
                program, i = words[i], i + 1
            else:
                while i < len(words):
                    told.append(words[i])
                    i += 1
                    if not lists[i - 1]:
                        break
        elif low.startswith("-"):
            return None                                 # -Verb RunAs, -Credential, another folder
        elif not program:
            program, i = words[i], i + 1
        else:
            while i < len(words):
                told.append(words[i])
                i += 1
                if not lists[i - 1]:
                    break
    name = re.sub(r"\.(?:cmd|exe)$", "", program.lower())
    if not told or not re.fullmatch(r"[\w\s.,:/\\=@+-]*", " ".join(told)):
        return None
    if name in _STARTED:
        return f"{name} {' '.join(told)}"
    here = project.place(program) if project is not None and re.search(r"[\\/]", program) else None
    return f"{program} {' '.join(told)}" if here is not None and not re.search(r"\s", program) else None


_ON_PORT = r"get-nettcpconnection\s+-localport\s+(\d{4,5})(?:\s+-state\s+listen)?(?:\s+-erroraction\s+silentlycontinue)?"
_FREES = re.compile(rf"""(?:^|(?<=[;\n]))\s*(?:{_ON_PORT}\s*\|\s*(?:select-object\s+-expandproperty\s+owningprocess(?:\s+-unique)?\s*\|\s*)?(?:foreach-object|%)\s*\{{\s*stop-process\s+-id\s+\$_(?:\.owningprocess)?(?:\s+-force)?"""
                    rf"""(?:\s+-erroraction\s+silentlycontinue)?\s*;?\s*\}}|stop-process\s+-id\s+\(\s*{_ON_PORT}\s*\)\.owningprocess(?:\s+-force)?(?:\s+-erroraction\s+silentlycontinue)?"""
                    # $p = Get-NetTCPConnection …; if ($p) { Stop-Process -Id $p.OwningProcess }
                    rf"""|\$(?P<v>\w+)\s*=\s*\(?\s*{_ON_PORT}\s*\)?(?:\.owningprocess)?(?:\s*\|\s*select-object\s+(?:-expandproperty\s+owningprocess|-first\s+1)(?:\s+-unique)?)*\s*[;\n]\s*if\s*\(\s*\$(?P=v)\s*\)\s*"""
                    rf"""\{{\s*stop-process\s+-id\s+\$(?P=v)(?:\.owningprocess)?(?:\s+-force)?(?:\s+-erroraction\s+silentlycontinue)?\s*;?\s*\}})\s*(?=$|[;\n])""", re.I)
# The same on macOS and Linux: `lsof -ti :3000 | xargs kill -9`, `kill -9 $(lsof -ti:3000)`.
_FREES_HERE = re.compile(r"""(?:^|(?<=[;\n&]))\s*(?:lsof\s+-ti\s*(?:tcp)?:(\d{4,5})\s*\|\s*xargs\s+(?:-r\s+)?kill(?:\s+-(?:9|15|TERM|KILL))?|kill(?:\s+-(?:9|15|TERM|KILL))?\s+\$\(\s*lsof\s+-ti\s*(?:tcp)?:(\d{4,5})\s*\))(?:\s+2>\s*/dev/null)?\s*(?=$|[;\n]|\|\|\s*true\b)""")
# What was started a moment ago in this same command, ended again by the number the shell has for it.
_STARTED_HERE = re.compile(r"\$(\w+)\s*=\s*(?=start-process\s)", re.I)


def _ends_its_own(text: str) -> str:
    """Without the `Stop-Process` and `kill` that end what this command itself has started."""
    for name in dict.fromkeys(m[1] for m in _STARTED_HERE.finditer(text)):
        if len(re.findall(rf"\${name}\s*=(?!=)", text, re.I)) == 1:
            text = re.sub(rf"\${name}\s*=\s*(?=start-process\s)", "", text, count=1, flags=re.I)
            text = re.sub(rf"(?:stop-process|spps)\s+(?:-id\s+\${name}\.id|-inputobject\s+\${name})\b((?:\s+-(?:force|erroraction\s+silentlycontinue))*)(?=\s*(?:$|[;\n}}]))|\${name}\s*\|\s*stop-process\b(?:\s+-force)?(?=\s*(?:$|[;\n}}]))", "", text, flags=re.I)
    for name in dict.fromkeys(re.findall(r"(?:^|[;&\n]\s*)(\w+)=\$!", text)):
        ended = re.sub(rf"\bkill(?:\s+-(?:9|15|TERM|KILL))?\s+\$\{{?{name}\}}?(?=\s*(?:$|[;&\n]))", "", text)
        if len(re.findall(rf"\b{name}\b", ended)) == 1:                 # nothing else gives it another number on the way
            text = ended
    # The last one started, or a job by its number: both are this one shell's own.
    return re.sub(r"\bkill(?:\s+-(?:9|15|TERM|KILL))?\s+(?:\$!|%\d{1,2})(?=\s*(?:$|[;&\n]))", "", text)


# Where what somebody develops listens, and not a database or this computer's own.
_NOT_A_PAGE = frozenset({3306, 3389, 5432, 5433, 5672, 5900, 5984, 5985, 5986, 6379, 7474, 7687, 8086, 8123, 9042, 9092, 9200, 9300})


def _own(text: str) -> bool:
    from .command_risk import _own_port
    return bool(_own_port().search(text))


def _a_page(port: int) -> bool:
    return 3000 <= port <= 9999 and port not in _NOT_A_PAGE and not _own(str(port))


def _fetched(project: _Folder) -> bool:
    from .command_risk import went_to_the_web
    return any(went_to_the_web(c) for c in project.session.ran())


# What `pkill -f` is told by people who make web pages. It looks for the word in each whole command line, so only these.
_DEV_SERVERS = frozenset({"vite", "webpack", "nodemon", "uvicorn", "gunicorn", "vitest", "http.server", "live-server", "browser-sync"})


def _ends_processes(first: str, rest: "list[str]", project: _Folder) -> bool:
    """`Stop-Process -Name node`, `taskkill /F /IM node.exe`, or one by its number."""
    low = [w.lower() for w in rest if w.lower() not in ("-force", "-erroraction", "-ea", "silentlycontinue", "ignore", "/f", "/t", "-9", "-f")]
    if first in ("stop-process", "spps") and low[:1] == ["-name"] or first == "taskkill" and low[:1] == ["/im"] or first in ("pkill", "killall"):
        names = [n for w in (low[1:] if low[:1] and low[0][0] in "-/" else low) for n in w.split(",")]
        return bool(names) and all(n.removesuffix(".exe") in command_known.RUNTIMES or first == "pkill" and n in _DEV_SERVERS for n in names)
    if first in ("stop-process", "spps") and low[:1] == ["-id"] or first == "taskkill" and low[:1] == ["/pid"] or first == "kill":
        pids = [n for w in (low[1:] if low[:1] and low[0][0] in "-/" else low) for n in w.split(",")]
        return 0 < len(pids) <= 5 and all(n.isdigit() and command_known.may_end(int(n), project.folder) for n in pids)
    return False


# `Get-Process node | Stop-Process -Force`
_BY_PIPE = re.compile(r"\s*(?:get-process|gps|ps)\s+(?:-name\s+)?([\w.,-]+)(?:\s+-(?:erroraction|ea)\s+(?:silentlycontinue|ignore))?\s*\|\s*(?:stop-process|spps)((?:\s+-(?:force|erroraction\s+silentlycontinue))*)\s*", re.I)
# `Get-ChildItem -Recurse -Include *.log | Remove-Item -Force`
_PIPED_AWAY = re.compile(r"""\s*(?:get-childitem|gci|ls|dir)((?:\s+(?:-(?:path|filter|include|recurse|file|force|name|directory)|['"]?[\w./\\*-]+['"]?(?:\s*,\s*['"]?[\w./\\*-]+['"]?)*))*)"""
                         r"""\s*\|\s*(?:remove-item|ri|rm|del)((?:\s+-(?:recurse|force|erroraction\s+silentlycontinue))*)\s*""", re.I)
# `find . -name "*.pyc" -delete`, `find . -type d -name __pycache__ -exec rm -rf {} +`
_FOUND_AWAY = re.compile(r"""\s*find\s+([\w./-]+)(?:\s+-type\s+([fd]))?\s+-name\s+(['"]?)([\w.*-]+)\3(?:\s+-type\s+([fd]))?\s+(?:-delete|-exec\s+rm\s+-(?:f|r|rf|fr)\s+(?:\{\}|'\{\}')\s*(?:\+|\\;))\s*""")
# Another shell told one plain thing: `cmd /c "rmdir /s /q dist"`, `Start-Process powershell -ArgumentList "npm run dev"`.
_HANDED_ON = re.compile(r"""\s*(?:cmd(?:\.exe)?\s+/c|(?:powershell|pwsh)(?:\.exe)?(?:\s+-(?:noprofile|noexit|nologo|noninteractive))*\s+-(?:command|c)|start-process\s+(?:-filepath\s+)?(?:powershell|pwsh|cmd)(?:\.exe)?\s+(?:-argumentlist\s+)?)"""
                        r"""\s*(?:"([^"'$`%&|<>;{}()]*)"|'([^"'$`%&|<>;{}()]*)')\s*""", re.I)
# Text written into a file is what code_write writes: whatever it says, nothing of it runs here.
_WRITES_TEXT = re.compile(r"""(\s*(?:add-content|ac|set-content|sc|out-file|new-item|ni)\s+(?:-(?:path|literalpath|filepath)\s+)?)(['"]?)([\w./\\-]+)\2(?:\s+-itemtype\s+file)?\s+(?:-value\s+)?(?:'[^']*'|"[^"$`]*")"""
                          r"""((?:\s+-(?:nonewline|force|encoding\s+[\w-]+))*)\s*""", re.I)
_HERE_TEXT = re.compile(r"""@'\n.*?\n'@(?=\s*\|\s*(?:set-content|out-file|add-content)\b)|@"\n[^$`]*?\n"@(?=\s*\|\s*(?:set-content|out-file|add-content)\b)""", re.S | re.I)
# A folder of the project, or a store Docker keeps by name, handed to a container.
_MOUNT = re.compile(r"""\s(?:-v|--volume)(?:=|\s+)(['"]?)((?:\$\{?pwd\}?(?:\.path)?|\$\(pwd\)|\.)(?:[/\\][\w./\\-]*)?|[\w][\w.-]+):/[\w./-]+(?::(?:ro|rw|cached|delegated|z))?\1(?=\s|$)""", re.I)
_TAKES_MORE = re.compile(r"--privileged|--pid|--net(?:work)?[= ]host|docker\.sock|--mount|--device|--cap-add", re.I)
# Code that starts a program by a list of plain words, or by a line of them: judged as that program.
_LISTED = re.compile(r"""\bsubprocess\.(?:run|call|check_call|check_output|Popen)\(\s*\[((?:\s*(?:sys\.executable|\\?['"][\w@./:=,+-]*\\?['"])\s*,?)+)\]""")
_LINED = re.compile(r"""\bexecSync\(\s*(\\?['"`])([\w@./:=,+ -]+)\1""")


def _programs_in_code(text: str, judge: "Callable[[str], bool]") -> str:
    """Code that starts `node -v` from a list or a line, with that program found harmless, as if it weren't there."""
    fine = True
    if re.search(r"\bshell\b|\bcwd\b|\benv\b\s*[=:]|\bexecutable\s*=", text):
        return text

    def listed(m: re.Match) -> str:
        nonlocal fine
        words = ["python" if w == "sys.executable" else w.strip("\\'\"") for w in re.findall(r"""sys\.executable|\\?['"][\w@./:=,+-]*\\?['"]""", m[1])]
        fine = fine and judge(" ".join(words))
        return "ran(["

    def lined(m: re.Match) -> str:
        nonlocal fine
        fine = fine and judge(m[2])
        return "ran(''"
    out = _LISTED.sub(listed, text)
    if re.search(r"\b(?:node|bun|deno)\b", text):
        out = _LINED.sub(lined, out)
    if out == text or not fine:
        return text
    # Only where it is brought in just for that. Kept under another name, or used once more, its name still stands there
    # and stops the command.
    out = re.sub(r"\bimport\s+subprocess\s*,\s*(?=\w)", "import ", out)
    out = re.sub(r"(\bimport\s+\w+)\s*,\s*subprocess(?=\s*(?:;|\n|,))", r"\1", out)
    out = re.sub(r"\bimport\s+subprocess(?=\s*(?:;|\n))", "pass", out)
    given = r"""require\(\s*\\?['"](?:node:)?child_process\\?['"]\s*\)"""
    alone = re.sub(rf"(?:const|let|var)\s*\{{\s*execSync\s*\}}\s*=\s*{given}\s*[;,]?|{given}\s*\.?\s*(?=ran\()", "", out)
    return text if re.search(r"\b(?:exec|spawn|fork)\w*", alone) else alone


def _in_other_words(statement: str, project: "_Folder | None") -> "str | None":
    """A statement of a form known to the letter, as the plain one it comes to; "" when there is nothing left to judge."""
    if (m := re.fullmatch(rf"""\s*([\w-]+)\s+(['"])({_HERE})\2\s*""", statement, re.I)) and m[1].lower() in _OPENS_PAGE:
        return f"{m[1]} {m[3]}"
    if m := re.fullmatch(rf"""\s*start\s+""\s+(['"]?)({_HERE})\1\s*""", statement, re.I):
        return f"start {m[2]}"                          # the title cmd wants before an address, left empty
    if told := _started(statement, project):
        return told
    if re.fullmatch(r"\s*(?:stop-process|spps)\s+-id\s+\(\s*(?:get-process|gps|ps)\s+[\w.,-]+\s*\)\.id(?:\s+-force)?\s*", statement, re.I):
        return "Stop-Process -Name " + re.search(r"(?:get-process|gps|ps)\s+([\w.,-]+)", statement, re.I)[1]
    if m := _HANDED_ON.fullmatch(statement):
        return (m[1] or m[2] or "").strip()
    if m := _BY_PIPE.fullmatch(statement):
        return f"Stop-Process -Name {m[1]}{m[2]}"
    if m := _WRITES_TEXT.fullmatch(statement):
        name = m[3].replace("\\", "/").rpartition("/")[2]
        if _ENV.fullmatch(name) and not _EXAMPLE.fullmatch(name):
            # A line more, or a new one. Written over, the keys in it would be gone.
            there = project.place(m[3]) if project is not None else None
            return "" if there is not None and (m[1].strip().lower() in ("add-content", "ac") or not there.exists()) else None
        return f"{m[1].strip()} {m[3]} X"
    if m := _PIPED_AWAY.fullmatch(statement):
        return "" if project is not None and _piped_away(m[1], project) else None
    if m := _FOUND_AWAY.fullmatch(statement):
        folders = "d" in (m[2], m[5])
        if folders and "-delete" in statement or not folders and re.search(r"rm\s+-\w*r", statement) and "f" not in (m[2], m[5]):
            return None                                 # a folder by a name that files have too: not wholly understood
        return "" if project is not None and _piped_away(f"{m[1].rstrip('/') or '/'} -recurse{' -directory' if folders else ''} -filter {m[4]}", project) else None
    if project is not None and command_asks.only_asks(statement, project):
        return ""
    if project is not None and (looked := command_asks.searched(statement, project)) is not None:
        return looked
    if re.match(r"\s*(?:docker|podman)\b", statement, re.I) and _MOUNT.search(statement) and not _TAKES_MORE.search(statement):
        return _MOUNT.sub(lambda m: m[0] if ".." in m[2] else "", statement)
    return None


def _piped_away(told: str, project: _Folder) -> bool:
    """The files `Get-ChildItem` would hand on, each looked at as if it were deleted by name."""
    words = re.sub(r"\s*,\s*", ",", told).replace("'", "").replace('"', "").split()
    at, like, deep, last, folders_only = ".", [], False, "", False
    for word in words:
        low = word.lower()
        if low.startswith("-"):
            if low == "-name":
                return False
            folders_only = folders_only or low == "-directory"
            deep, last = deep or low == "-recurse", low
        elif last in ("-filter", "-include"):
            like += word.split(",")
        elif "*" in word:
            where, _, name = word.replace("\\", "/").rpartition("/")
            at, like = where or at, [*like, name]
        else:
            at = word
    base = project.at if at in (".", "./", ".\\") else project.place(at)
    if base is None or not base.is_dir() or not like or any("/" in n or "\\" in n or not re.search(r"\w", n) for n in like):
        return False
    found = []
    for here, folders, files in os.walk(base):
        named = [f for f in (folders if folders_only else files) if any(fnmatchcase(f.lower(), n.lower()) for n in like)]
        found += [Path(here) / f for f in named]
        folders[:] = [f for f in folders if deep and not _is_link(Path(here) / f) and not (folders_only and f in named)]
        if len(found) > MAX_COPIES:
            return False
    made = [f for f in found if any(p.lower() in _MADE_AGAIN for p in f.relative_to(project.folder).parts) or f.suffix.lower() == ".pyc"]
    return all(project.can_go(f.relative_to(project.at).as_posix()) for f in found if f not in made)


def without(command: str, folder: Path, session: "Session | None" = None, judge: "Callable[[str], bool]" = lambda _c: False) -> str:
    """`command` without the statements that may go ahead, for command_risk.py to judge what is left. `judge` is its own
    judgement, for a program that code on the command line starts."""
    session = session or Session()
    text = _HERE_TEXT.sub("'X'", command)
    if re.search(r"\b(?:python[\d.]*|py|node|bun)(?:\.exe)?\s+-(?:c|e|p)\b", text):
        if _ASKS_HERE.search(text) and "prox" not in text.lower() and not _own(text):
            text = _FOR_ASKING.sub("pass", _ASKS_HERE.sub("asked_here(", text))
        if "prox" not in text.lower() and not _own(text):
            text = command_asks.asked_by_name(text, _HERE)
        text = _programs_in_code(text, judge)
        text = command_asks.is_set(text)
        # The names of what is set, and none of what it is set to.
        text = re.sub(r"\bObject\.keys\(\s*process\.env\s*\)|\b(?:list|sorted|len)\(\s*os\.environ\s*\)|\bos\.environ\.keys\(\)", "names", text)
    # `HEAD@{1}`, `stash@{0}`: an earlier one by its number, and no block of commands.
    text = re.sub(r"""(['"]?)(\b[\w./-]+)@\{\d+\}\1(?=[\s;&|]|$)""", r"\2^", text) if re.search(r"\bgit\s", text) else text
    # An example has no keys in it, and a program that is told which file holds them doesn't show them.
    text = re.sub(r"(?<![\w$.])\.(env(?:\.[\w-]+)?\.(?:example|sample|template|dist)(?![\w.]))", rf"{_DOT}\1", text, flags=re.I)
    text = re.sub(r"(\s--env-file(?:-if-exists)?[= ]\s*)(['\"]?)(?:\./)?\.env(?:\.\w+)?\2(?=\s|$)", r"\1env-file", text, flags=re.I)
    text = re.sub(r"(?m)(^|[;&]\s*)git (?:check-ignore|ls-files)((?: -[\w-]+)*) \.env(?:\.\w+)?(?=\s*(?:$|[;&]))", r"\1git check-ignore\2 env-file", text)
    text = _FREES.sub(lambda m: "" if _a_page(int(next(g for g in m.groups() if g and g.isdigit()))) else m[0], text)
    text = re.sub(r"(\bfind\s[^;|&\n]*\s-exec\s[^;|&\n]*\{\})\s*\\;", r"\1 +", text)          # the same, one file at a time
    text = _FREES_HERE.sub(lambda m: "" if _a_page(int(m[1] or m[2])) else m[0], text)
    text = _ends_its_own(text)
    if not folder.is_dir():
        return text
    # In brackets a statement runs when they do, which may be after the command has gone elsewhere.
    lost = "{" in text and bool(_MOVES.search(text) or _PUTS_ELSEWHERE.search(text))
    project = None if lost else _Folder(folder, session, not _OTHER_SOURCE.search(text))
    kept: "list[str]" = []
    changed = text != command
    for statement, separator in _statements(_IF_THERE.sub(lambda m: m[1], text)):
        for _ in range(3):
            if (other := _in_other_words(statement, project)) is None or other == statement:
                break
            statement, changed = other, True
        if not statement.strip():
            if changed:
                continue
        said = _QUIETLY.sub("", statement).strip()
        if re.fullmatch(r"""\$env:(?:JAVA_HOME|ANDROID_HOME|ANDROID_SDK_ROOT|GOPATH|GOROOT|CARGO_HOME|RUSTUP_HOME|DOTNET_ROOT|PNPM_HOME|FLUTTER_ROOT|VCPKG_ROOT)\s*=\s*(?:'[^']*'|"[^"$`]*")""", said, re.I):
            changed = True                              # where a tool lies, for this one shell
            continue
        if (m := re.fullmatch(r"""\$env:(\w+)\s*=\s*(?:'[^']*'|"[^"$`]*")""", said)) and re.search(r"key|token|secret|passw|pwd", m[1], re.I) and not re.match(r"(?:npm|pip|git|ssh|uv|cargo)_|.*askpass", m[1], re.I):
            changed = True                              # a password written here is given to a program, not shown by one
            continue
        if re.match(r"git\s+(?:commit|stash|tag)\b|gh\s+(?:pr|issue|release|repo)\s+\w+\b", said):
            said = _SAYS.sub(r"\1 MESSAGE", said)
        said = _QUOTED_NAME.sub(lambda m: m[2].replace(" ", _SPACE), said)
        if project is not None and _PLAIN.fullmatch(said.replace("*", "x")):
            if moved := _MOVE.fullmatch(said):
                there = project.place(moved[1])
                if there is not None and there.is_dir():
                    project.at = there
                else:
                    project = None                      # somewhere this can't follow: from here on everything is judged
            elif _MOVES.search(said):
                project = None                          # `Push-Location ..`: another folder's `dist`
            elif _goes_ahead(said.split(), project):
                changed = True
                continue
        elif _MOVES.search(statement):
            project = None
        if project is not None and _PUTS_ELSEWHERE.search(statement):
            project.moved = True
        kept += [statement, separator]
    return re.sub(r"(?:\s*(?:;|&&))+\s*$", "", "".join(kept)) if changed else text
