"""What Auto mode lets go ahead although its words sound like something it stops for (command_risk.py).

Measured 2026-12-29 on 139 commands an agent runs while it builds and mends: 53 stopped and asked. Most were nothing to
ask about: its own `dist` cleared before a build, `Test-Path .env`, `git restore --staged`, a project begun with `npm
create vite`. Whoever is asked that often stops reading what is asked. The owner, the same day: "make automode more
liberate". So three things go ahead now:

- what harms nothing: build output git ignores, a file git has as it is, one this session made itself;
- what can be taken back: the files it throws away are kept first (checkpoints.py `keep`), and Rewind brings them back;
- what the person asked for in this very request: "push it", an address they gave to clone.

Only a statement in plain words is known here: a program, its options and names, no variable, bracket, pipe or anything a
shell would still work out. What is on the disk decides, not the name alone. Such a statement is taken out, and the rest of
the command is judged as ever, so nothing here can wave through a command that hides something: that one isn't plain."""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Callable

from .checkpoints import MAX_CHECKPOINT_BYTES


@dataclass
class Session:
    """What is known of the session a command is for."""
    mine: "Callable[[str], bool]" = lambda rel: False       # this session made the file, and it is as it left it
    words: "Callable[[], str]" = lambda: ""                 # what the person said in this request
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

# Packages that begin a project or are part of most, each by a maker everybody knows. `npm install` of any name goes ahead
# and runs what the package brings; npx of these asked. A name a model made up is still asked about. None whose work is to
# run or delete whatever it is told (cross-env, concurrently, nodemon, rimraf).
# Looked up at npm on 2026-12-29, each by the project it is named for: `tsc`, `ng`, `nest` and `biome` are somebody else's.
_KNOWN = frozenset("""create-vite vite create-next-app next create-react-app create-react-router create-remix create-astro astro sv
    create-vue create-nuxt nuxi create-solid create-t3-app create-expo-app create-electron-app @angular/cli @nestjs/cli @vue/cli
    @electron-forge/cli shadcn tailwindcss @tailwindcss/cli prisma drizzle-kit typescript tsx ts-node eslint @eslint/create-config
    prettier @biomejs/biome vitest jest playwright @playwright/test cypress mocha storybook @storybook/cli webpack rollup esbuild parcel
    serve http-server json-server depcheck npm-check-updates""".split())
# What some of them can do besides: change a database, sign in, put something online, run code from the command line.
_NOT_EVEN_THOSE = frozenset({"push", "reset", "deploy", "publish", "login", "link", "upload", "seed", "execute", "drop", "exec", "run",
                             "-e", "--eval", "-p", "--print", "-r", "--require", "--import", "--loader", "-x", "--exec", "-c", "--call"})
# Told to fetch from somewhere else, a name everybody knows is anybody's.
_OTHER_SOURCE = re.compile(r"npm_config|registry|node_options|npmrc|--index-url|--extra-index", re.I)
_PACKAGE = re.compile(r"((?:@[\w-]+/)?[\w-]+)(?:@[\w.^~-]+)?")

# ── reading a command ────────────────────────────────────────────────────────
_WORD = r"[\w.@~^=+:,/\\-]+"            # no quote, variable, bracket, pipe, star or redirection: read as it stands
_PLAIN = re.compile(rf"{_WORD}(?: {_WORD})*")
_QUOTED_NAME = re.compile(r"""(?<![\w'"])(['"])([\w./\\*-]+)\1(?!['"\w])""")
_QUIETLY = re.compile(r"(?:\s*(?:2>\s*(?:\$null|/dev/null|nul)|\|\s*out-null)\s*$|\s-confirm:\$false\b)", re.I)
# What a commit or a pull request says is text, as long as the shell puts nothing into it.
_SAYS = re.compile(r"""(\s(?:-m|-am|--message|--title|--body|-t|-b))(?:\s+|=)(?:'[^']*'|"[^"$`]*")""")
# "if (Test-Path dist) { Remove-Item dist -Recurse }": how a careful model clears a folder.
_IF_THERE = re.compile(r"""if\s*\(\s*test-path\s+['"]?[\w./\\-]+['"]?\s*\)\s*\{\s*([^{};|]+?)\s*;?\s*\}""", re.I)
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
        self.bytes = 0

    def place(self, name: str) -> "Path | None":
        """`name` inside the project, by its real way there: a link out of it, or `..`, is none."""
        name = name.replace("\\", "/")
        if not name or name.startswith(("/", "~", "-")) or ":" in name or ".." in name.split("/"):
            return None
        there = self.at / name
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
        where, _, like = name.replace("\\", "/").rpartition("/")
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
_NOT = r"\b(?:don'?t|do not|never|without|not|no|before|until|unless|instead of|shouldn'?t|why|how|what|if)\b[^.!?\n]{0,40}?\b"
_PUSH = re.compile(r"(?:^|[.,;:!?\n]\s*|\b(?:and|then|please|also|to|now|just|you|lets|let's|commit|ok|okay|yes|yep|great|good)\s+)(?:git\s+)?push(?:\s+(?:it|this|that|them|everything|all|to|my|up|the\s+(?:changes?|commits?|branch|code|work|fix)|"
                   r"changes|commits?|origin|when|once|after|and|again|now|please))?(?=\s*(?:$|[.,;!?\n])|\s+(?:to|when|once|after|and|again|now|please|on|for)\b|(?<=it)|(?<=this)|(?<=everything))", re.I)
_PULL = re.compile(r"\b(?:open|create|make|raise|submit|send|put up)\b[^.!?\n]{0,30}\b(?:pull request|pr|merge request)\b", re.I)


def _asked(words: str, what: re.Pattern, word: str) -> bool:
    return bool(what.search(words)) and not re.search(_NOT + word, words, re.I)


def _gave(words: str, url: str) -> bool:
    def plain(u: str) -> str:
        return re.sub(r"(?:\.git)?/*$", "", u.strip().lower())
    return url.lower().startswith("https://") and plain(url) in [plain(u.rstrip(".,;:!?)'\"")) for u in re.findall(r"https://[^\s<>\"'`]+", words, re.I)]


# ── one statement ────────────────────────────────────────────────────────────
_DELETES = frozenset({"remove-item", "ri", "rm", "del", "rd", "rmdir", "erase", "rimraf"})
_RECURSES = frozenset({"-recurse", "-r", "-rf", "-fr", "/s"})
_DELETE_OPTIONS = _RECURSES | {"-f", "-force", "-path", "-literalpath", "/q", "/f"}
_QUIET = {"-erroraction": frozenset({"silentlycontinue", "ignore", "0"}), "-ea": frozenset({"silentlycontinue", "ignore", "0"})}
_EXAMPLE = re.compile(r"\.env(?:\.[\w-]+)?\.(?:example|sample|template|dist)", re.I)
_ENV = re.compile(r"\.env(?:\.[\w-]+)?", re.I)
_BRANCH = re.compile(r"[\w][\w./-]*")


def _package(words: "list[str]", generator: bool) -> bool:
    """`npx <a tool everybody knows> …`, told nothing that reaches further than the project."""
    while words and words[0].lower() in ("-y", "--yes"):
        words = words[1:]
    found = _PACKAGE.fullmatch(words[0]) if words else None
    if not found:
        return False
    name = found[1].lower()
    if generator:
        scope, _, rest = name.rpartition("/")
        name = f"{scope}/create-{rest}" if scope else f"create-{rest}"
    if name not in _KNOWN:
        return False
    # A template by address or by somebody's name on GitHub is a stranger's code.
    begins = name.startswith("create-") or "/create-" in name
    return not any(w.lower() in _NOT_EVEN_THOSE or "://" in w or ".." in w or re.match(r"[/~\\]|[A-Za-z]:|\w+:", w)
                   or begins and "/" in w.removeprefix("./") for w in words[1:])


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
    else:
        return False
    return 0 < len(rest) <= MAX_FILES and all(re.fullmatch(r"(?:@[\w-]+/)?[\w][\w-]*(?:(?:@|==)[\w.^~-]+)?", w) for w in rest)


def _git_goes(words: "list[str]", project: _Folder) -> bool:
    verb, told = words[0], words[1:]                    # as written: -d asks git whether it is safe, -D doesn't
    none: "frozenset[str]" = frozenset({"--"})
    if verb == "restore":
        if told[:1] and told[0] in ("--staged", "-S"):
            return _names(told[1:], none) is not None
        return (names := _names(told, none)) is not None and project.drops(names)
    if verb == "checkout":
        since = ("HEAD",) if told[:2] == ["HEAD", "--"] else ()
        names = told[2:] if since else told[1:] if told[:1] == ["--"] else told
        if not since and told[:1] != ["--"] and told != ["."] and not all((at := project.place(n)) is not None and at.is_file() for n in told):
            return False                                # a branch, which is judged as ever
        return 0 < len(names) <= MAX_FILES and project.drops(names, *since)
    if verb == "reset":
        # HEAD alone: back to another commit, and commits that are only here go too.
        return told in (["--hard"], ["--hard", "HEAD"]) and project.at == project.folder and project.is_repository() and project.drops(["."], "HEAD")
    if verb == "clean":
        if not told or not all(re.fullmatch(r"-[fdn]{1,3}|--force|--dry-run", w) for w in told):
            return False
        if any(w == "--dry-run" or not w.startswith("--") and "n" in w for w in told):
            return True
        loose = project.git("ls-files", "--others", "--exclude-standard", "-z", "--", project.at.relative_to(project.folder).as_posix())
        return not project.moved and loose is not None and project.undoable([project.folder / n for n in loose])
    if verb == "rm" and "--cached" in told:
        return _names(told, frozenset({"--cached", "-r", "--"})) is not None
    if verb == "rm" and not project.moved:              # git itself says no to a file with changes in it
        return (names := _names(told, none)) is not None and all((at := project.place(n)) is not None and not at.is_dir() for n in names)
    if verb == "branch":
        return told[:1] == ["-d"] and _names(told[1:], frozenset()) is not None
    if verb == "commit":
        # The commit before it stays in git's own log. One that others may have is changed only with a yes.
        rest = [w for i, w in enumerate(told) if w not in ("--amend", "--no-edit", "-a", "-m", "-am", "--message") and not (w == "MESSAGE" and i)]
        return "--amend" in told and not rest and bool(project.git("rev-list", "--max-count=1", "HEAD", "--not", "--remotes"))
    if verb == "rebase":
        return told in (["--continue"], ["--abort"], ["--skip"]) or 0 < len(told) <= 2 and all(_BRANCH.fullmatch(w) and ".." not in w for w in told)
    said = project.session.words
    if verb == "push":
        # To a remote it has, a branch by its name, nothing by force and nothing taken away.
        names = [w for w in told if w not in ("-u", "--set-upstream")]
        return (len(names) <= 2 and all(_BRANCH.fullmatch(n) and ".." not in n for n in names) and not (names and "/" in names[0])
                and _asked(said(), _PUSH, r"push"))
    if verb == "clone":
        names = told[2:] if told[:1] == ["--depth"] and len(told) > 2 and told[1].isdigit() else told
        return (1 <= len(names) <= 2 and _gave(said(), names[0])
                and (len(names) == 1 or (at := project.place(names[1])) is not None and not at.exists()))
    if verb == "remote":
        return told[:1] == ["add"] and len(told) == 3 and bool(_BRANCH.fullmatch(told[1])) and _gave(said(), told[2])
    return False


def _goes_ahead(words: "list[str]", project: _Folder) -> bool:
    first, rest = words[0].lower(), words[1:]
    low = [w.lower() for w in rest]
    if first == "npx" and low[:1] == ["rimraf"]:
        first, rest, low = "rimraf", rest[1:], [*low[1:], "-r"]
    if first in _DELETES:
        names = _names(rest, _DELETE_OPTIONS, _QUIET)
        return names is not None and all(project.can_go(n, bool(_RECURSES & set(low))) for n in names)
    if any("*" in w for w in words):
        return False
    if first == "git" and rest:
        return _git_goes(rest, project)
    if first == "gh":
        left = _names([w for w in rest[2:] if w not in ("--title", "--body", "-t", "-b", "MESSAGE")] + ["."], frozenset({"--fill", "--draft", "-d", "-f"}))
        return low[:2] == ["pr", "create"] and left == ["."] and _asked(project.session.words(), _PULL, r"(?:pull request|pr)\b")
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
_ASKS_HERE = re.compile(rf"""\b(?:(?:requests|httpx)\.(?:get|post|put|patch|delete|head)|fetch|urllib\.request\.urlopen)\(\s*(\\?['"]){_HERE}\1\s*(?=[,)])""")
_FOR_ASKING = re.compile(r"\bimport\s+(?:requests|httpx|urllib\.request)(?=\s*(?:;|\\n|\n|$))")
# `Start-Process npm -ArgumentList 'run dev'` is `npm run dev`, and is judged as that.
_STARTS = re.compile(r"""\s*start-process\s+(?:-filepath\s+)?(['"]?)(npm|pnpm|yarn|bun|npx|node|python|py|dotnet|cargo|go)(?:\.cmd|\.exe)?\1\s+(?:-(?:argumentlist|args)\s+)?"""
                     r"""((?:'[\w\s.,:/=@+-]*'|"[\w\s.,:/=@+-]*"|[\w./:=@+][\w./:=@+-]*)(?:\s*,\s*(?:'[\w\s.,:/=@+-]*'|"[\w\s.,:/=@+-]*"))*)"""
                     r"""(?:\s+-(?:nonewwindow|passthru|windowstyle\s+(?:hidden|minimized|normal)))*\s*""", re.I)
_ON_PORT = r"get-nettcpconnection\s+-localport\s+(\d{4,5})(?:\s+-state\s+listen)?(?:\s+-erroraction\s+silentlycontinue)?"
_FREES = re.compile(rf"""\s*(?:{_ON_PORT}\s*\|\s*(?:select-object\s+-expandproperty\s+owningprocess(?:\s+-unique)?\s*\|\s*)?(?:foreach-object|%)\s*\{{\s*stop-process\s+-id\s+\$_(?:\.owningprocess)?(?:\s+-force)?"""
                    rf"""(?:\s+-erroraction\s+silentlycontinue)?\s*;?\s*\}}|stop-process\s+-id\s+\(\s*{_ON_PORT}\s*\)\.owningprocess(?:\s+-force)?(?:\s+-erroraction\s+silentlycontinue)?)\s*""", re.I)
# Where what somebody develops listens, and not a database or this computer's own.
_NOT_A_PAGE = frozenset({3306, 3389, 5432, 5433, 5672, 5900, 5984, 5985, 5986, 6379, 7474, 7687, 8086, 8123, 9042, 9092, 9200, 9300})


def _frees_a_port(statement: str) -> bool:
    from .command_risk import _own_port
    found = _FREES.fullmatch(statement)
    port = int(found[1] or found[2]) if found else 0
    return 3000 <= port <= 9999 and port not in _NOT_A_PAGE and not _own_port().search(str(port))


def without(command: str, folder: Path, session: "Session | None" = None) -> str:
    """`command` without the statements that may go ahead, for command_risk.py to judge what is left."""
    session = session or Session()
    text = command
    if re.search(r"\b(?:python[\d.]*|py|node|bun)(?:\.exe)?\s+-(?:c|e|p)\b", text) and _ASKS_HERE.search(text) and "prox" not in text.lower():
        from .command_risk import _own_port
        if not _own_port().search(text):
            text = _FOR_ASKING.sub("pass", _ASKS_HERE.sub("asked_here(", text))
    if not folder.is_dir():
        return text
    # In brackets a statement runs when they do, which may be after the command has gone elsewhere.
    lost = "{" in text and bool(_MOVES.search(text) or _PUTS_ELSEWHERE.search(text))
    project = None if lost else _Folder(folder, session, not _OTHER_SOURCE.search(text))
    kept: "list[str]" = []
    changed = False
    for statement, separator in _statements(_IF_THERE.sub(lambda m: m[1], text)):
        if started := _STARTS.fullmatch(statement):
            told = re.sub(r"""[,'"]+""", " ", started[3]).strip()
            statement, changed = f"{started[2]} {told}", True
        if _frees_a_port(statement):
            changed = True
            continue
        said = _QUOTED_NAME.sub(r"\2", _QUIETLY.sub("", statement)).strip()
        if re.match(r"git\s+commit\b|gh\s+pr\s+create\b", said):
            said = _SAYS.sub(r"\1 MESSAGE", said)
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
