"""REA, part of Primnox: 288 tools that take a finished program, app, website or firmware apart, for Code sessions.

REA is morluto's (https://github.com/morluto/rea, MIT). It is a Node program and runs unmodified, as a server the session
speaks to (mcp/manager.py). rea.json names the one version, by its SHA-256: 51 MB, fetched by Primnox the first time a session
is about it, with a Node of its own (some 40 MB) where this computer has none that is new enough, and Frida's native part the
first time a tool of Frida's is used. Nobody installs or registers anything. scripts/rea_files.py moves to a newer version.

What asks (`fitted`): 219 of its tools read a file and may do that in the session's folders like code_read does; a file
elsewhere, or one that holds keys, is asked about unless the person named it. The other 69 start a program, hold on to one that
runs, or reach a phone, and are asked about every time, in Auto too. Which is which is written in rea.json by name, and a tool
that isn't there asks.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
from concurrent.futures import Future
from dataclasses import replace
from fnmatch import fnmatch
from pathlib import Path
from urllib.parse import unquote, urlparse

from ..child_env import child_env
from ..models import hub, parts
from ..tools.registry import THROUGH

log = logging.getLogger("primnox2.coding.rea")

NAME, SOURCE = "rea", "Primnox"
SKILL = "reverse-engineer-anything"
LIST: dict = json.loads(Path(__file__).with_name("rea.json").read_text(encoding="utf-8"))
_READS = frozenset(LIST["reads"])
FETCH_S = 900

# A session that begins with one of these gets the tools at once; in any other they are a sentence in the prompt, and
# reading the skill brings them.
_SIGNS = re.compile(r"\bREA\b|(?i:\b(?:use|with|using|through|via|the) rea\b|\brea skill\b|reverse[- ]?engineer|decompil|disassembl|\bmalware\b|"
                    r"\bghidra\b|\bfrida\b|\bil2cpp\b)")
# A finished file, and a question about its inside: "build app.exe" and "the .deb fails to install" are ordinary work.
_BUILT = re.compile(r"\w\.(?:exe|dll|sys|so|dylib|apk|aab|ipa|asar|msi|wasm|elf|uf2|pyc|jar|nupkg|vsix|whl|deb)\b|\bfirmware\b", re.I)
_INSIDE = re.compile(r"\bwhat(?: does|['’]?s| is| are) .{0,60}\b(?:do|does|in|inside)\b|\bhow does .{0,60}\bwork|\binside\b|\blook into\b|\banaly[sz]e|\binspect|\bunpack|"
                     r"\btake .{0,80}\bapart\b|\bwhat changed between\b|\bcompare\b|\bstrings (?:in|of)\b|\bwhich .{0,40}\b(?:calls?|sends?|imports?)\b", re.I | re.S)

_lock = threading.Lock()
_getting: "Future | None" = None
_wanted: "set[str]" = set()
_yes: "dict[str, set[str]]" = {}


class NotHere(RuntimeError):
    """Why REA can't be used, as a sentence."""


# ── Its files ────────────────────────────────────────────────────────────────
def _system() -> "str | None":
    chip = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower())
    name = f"{'win32' if os.name == 'nt' else 'darwin' if sys.platform == 'darwin' else 'linux'}-{chip}"
    return name if name in LIST["node"]["for"] else None


def _home() -> Path:
    return parts.folder().parent / "rea"


def _program() -> Path:
    return _home() / LIST["version"] / "rea-agents"


def _own_node() -> Path:
    return _home() / f"node-{LIST['node']['version']}" / ("node.exe" if os.name == "nt" else "node")


def _long(path: Path) -> str:
    """REA has names 103 characters deep, and Windows stops at 260 unless told otherwise."""
    return "\\\\?\\" + str(path.absolute()) if os.name == "nt" else str(path)


def _new_enough(version: str) -> bool:
    """REA's own words on it: "^22.23.4 || ^24.22.1 || >=26.12.1"."""
    here = tuple(int(n) for n in re.findall(r"\d+", version)[:3])
    for one in LIST["needs_node"].split("||"):
        least = tuple(int(n) for n in re.findall(r"\d+", one)[:3])
        if len(here) == 3 and here >= least and (here[0] == least[0] or ">=" in one):
            return True
    return False


_their_node: "tuple[str | None] | None" = None


def _node() -> "str | None":
    """The Node to run it with, if there is one: this computer's, or the one fetched for it."""
    global _their_node
    if _their_node is None:
        found = shutil.which("node")
        try:
            said = subprocess.run([found, "--version"], capture_output=True, text=True, timeout=10, env=child_env(),
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout if found else ""
        except (OSError, subprocess.SubprocessError):
            said = ""
        _their_node = (found if _new_enough(said) else None,)
    return _their_node[0] or (str(_own_node()) if _own_node().is_file() else None)


def ready() -> bool:
    return (_program() / "whole").is_file() and _node() is not None


def _put(made: Path, at: Path) -> None:
    """Into its place in one step. Windows' virus scanner holds new files for a moment, and a folder with one can't be moved."""
    for left in range(40, -1, -1):
        try:
            os.replace(made, at)
            return
        except OSError:
            if at.exists():
                shutil.rmtree(_long(made), ignore_errors=True)      # another Primnox was first
                return
            if not left:
                raise
            time.sleep(0.25)


def _unpack(packed: Path, at: Path) -> None:
    """An npm package, whose files all lie in one folder, into `at`."""
    made = at.with_name(f"{at.name}.{os.getpid()}.part")
    shutil.rmtree(_long(made), ignore_errors=True)
    with tarfile.open(packed) as tar:
        def one(member, to):
            top, _, rest = member.name.partition("/")
            return tarfile.data_filter(member.replace(name=rest, deep=False), to) if rest else None
        tar.extractall(_long(made), filter=one)
    (made / "whole").write_text(LIST["version"], encoding="utf-8")
    _put(made, at)


def _get_node() -> None:
    about = LIST["node"]["for"][_system()]
    packed = _home() / about["url"].rsplit("/", 1)[1]
    hub._fetch(about["url"], packed, about["sha256"])
    at, name = _own_node(), "node.exe" if os.name == "nt" else "bin/node"
    at.parent.mkdir(parents=True, exist_ok=True)
    made = at.with_suffix(".part")
    if packed.suffix == ".zip":
        with zipfile.ZipFile(packed) as z, z.open(next(n for n in z.namelist() if n.endswith("/" + name))) as src, open(made, "wb") as out:
            shutil.copyfileobj(src, out)
    else:
        with tarfile.open(packed) as tar, open(made, "wb") as out:
            shutil.copyfileobj(tar.extractfile(next(m for m in tar if m.name.endswith("/" + name))), out)
        made.chmod(0o755)
    _put(made, at)
    packed.unlink(missing_ok=True)


def _get(into: Future) -> None:
    try:
        if _node() is None:
            _get_node()
        if not (_program() / "whole").is_file():
            packed = _home() / f"rea-{LIST['version']}.tgz"
            hub._fetch(LIST["rea"]["url"], packed, LIST["rea"]["sha256"])
            _program().parent.mkdir(parents=True, exist_ok=True)
            _unpack(packed, _program())
            packed.unlink(missing_ok=True)
        for old in _home().iterdir():                           # what an earlier Primnox fetched
            if old.is_dir() and old not in (_program().parent, _own_node().parent):
                shutil.rmtree(_long(old), ignore_errors=True)
        into.set_result(None)
    except Exception as exc:                                    # noqa: BLE001 - said in `arrive`
        log.warning("REA could not be fetched: %s: %s", type(exc).__name__, exc)
        into.set_exception(exc)


def fetch_ahead() -> Future:
    global _getting
    with _lock:
        if _getting is None or _getting.done() and (_getting.exception() is not None or not ready()):
            _getting = Future()
            threading.Thread(target=_get, args=(_getting,), name="rea-files", daemon=True).start()
        return _getting


def _wait(stopped) -> None:
    if _system() is None:
        raise NotHere("REA doesn't run on this kind of computer.")
    getting, until = fetch_ahead(), time.monotonic() + FETCH_S
    while not getting.done():
        if stopped() or time.monotonic() > until:
            raise NotHere("REA is still being downloaded. Ask again in a minute.")
        time.sleep(0.2)
    if getting.exception() is not None:
        raise NotHere("REA (about 90 MB, fetched once) couldn't be downloaded. Check the internet connection and try again.")


def _with_frida() -> None:
    """Its native part is as large as all the rest, so it comes when a tool of Frida's is first called."""
    at = _program() / "node_modules" / "frida"
    with _lock:
        if (at / "build" / "frida_binding.node").is_file():
            return
        native = LIST["frida"]["for"][_system()]
        packed = _home() / "frida.tgz"
        try:
            for one in LIST["frida"]["packages"]:
                if not (_program() / one["to"] / "whole").is_file():
                    hub._fetch(one["url"], packed, one["sha256"])
                    (_program() / one["to"]).parent.mkdir(parents=True, exist_ok=True)
                    shutil.rmtree(_long(_program() / one["to"]), ignore_errors=True)
                    _unpack(packed, _program() / one["to"])
            hub._fetch(native["url"], packed, native["sha256"])
            made = at / "build" / "native.part"
            with tarfile.open(packed) as tar, open(made, "wb") as out:
                shutil.copyfileobj(tar.extractfile("build/frida_binding.node"), out)
            _put(made, at / "build" / "frida_binding.node")
        except Exception as exc:                                # noqa: BLE001
            log.warning("Frida could not be fetched: %s: %s", type(exc).__name__, exc)
            raise NotHere("Frida (60 MB, fetched once) couldn't be downloaded. Check the internet connection and try again.") from exc
        finally:
            packed.unlink(missing_ok=True)


# ── Its place in a session ──────────────────────────────────────────────────
def _key(folder) -> str:
    return str(Path(folder).resolve()).lower()


def _here() -> bool:
    """Whether the person has it on: the skill can be switched off with the others."""
    from ..skills import loader
    return _system() is not None and loader.get(SKILL) is not None


def server(folder) -> "dict | None":
    """What mcp/manager.py starts for this folder, once a session there is about it and the files are here."""
    if _key(folder) not in _wanted or not ready():
        return None
    return {"name": NAME, "source": SOURCE, "type": "stdio", "disabled": False, "command": _node(),
            "args": [str(_program() / "scripts" / "rea.mjs"), "mcp"], "env": {}, "cwd": None}


def _names(folder) -> str:
    from ..mcp import manager
    found = next((s for s in manager.ensure(folder, wait=30) if s.cfg["source"] == SOURCE), None)
    if found is None:
        return ""
    if found.state != "ready":
        raise NotHere(f"REA didn't start: {found.error or 'it is still starting'}")
    start = f"mcp__{NAME}__"
    return (f"REA's {len(found.names)} tools, each called as {start}<name>. Call one with {{}} first: it doesn't run, the answer says what "
            f"it does and takes. {THROUGH}\n" + ", ".join(n.removeprefix(start) for n in found.names))


def about(said: str) -> bool:
    """Whether a message to a Code session asks for something finished to be taken apart."""
    said = said or ""
    return bool(_SIGNS.search(said) or (_BUILT.search(said) and _INSIDE.search(said)))


def note(folder, said: str) -> str:
    """What a Code session's prompt says of it. The tools are listed only in a session that began about them: a list that
    came later would stand before the whole conversation, which is then read and paid for again."""
    if not _here():
        return ""
    if not about(said):
        return (f"\n\nREA is built in: 288 tools that take a finished program, app, website, package or firmware apart when its source isn't here. "
                f"read_skill {{\"name\": \"{SKILL}\"}} brings them.")
    _wanted.add(_key(folder))
    fetch_ahead()
    if not ready():
        return (f"\n\nREA is built in and on its way to this computer. read_skill {{\"name\": \"{SKILL}\"}} waits until it is here and says what "
                "tools it has.")
    try:
        return "\n\n" + _names(folder)
    except NotHere as exc:
        return f"\n\n{exc}"


def arrive(ctx) -> str:
    """The tools, with the skill the model has just read. Waits for the files the first time."""
    from . import sessions
    folder = sessions.folder_for(ctx.conversation_id)
    if folder is None:
        return ""
    _wanted.add(_key(folder))
    try:
        _wait(ctx.should_cancel)
        return "\n\n---\n" + _names(folder)
    except NotHere as exc:
        return f"\n\n---\n{exc} Tell the user."


def wake(ctx) -> None:
    """A tool of REA's is called where it isn't running: the session goes on after Primnox was closed, or never read the skill."""
    from . import sessions
    folder = sessions.folder_for(ctx.conversation_id)
    if folder is not None and _key(folder) not in _wanted and _here():
        arrive(ctx)


# ── Its tools ────────────────────────────────────────────────────────────────
_THE_PAGE = "Leave this out: REA looks at the browser beside this session. Open the page there first with code_browser."


def tool(said: dict) -> dict:
    """A tool as the model reads of it: the browser it looks into is the session's, unless it says another."""
    schema = said.get("inputSchema") or {}
    if "cdp_endpoint" not in (schema.get("properties") or {}):
        return said
    schema = {**schema, "properties": {**schema["properties"], "cdp_endpoint": {"type": "string", "description": _THE_PAGE}},
              "required": [r for r in schema.get("required") or [] if r != "cdp_endpoint"]}
    return {**said, "inputSchema": schema}


def _paths(value, key: str = "") -> "list[str]":
    """The files and folders an argument names, however deep."""
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in _paths(v, str(k))]
    if isinstance(value, list):
        return [p for v in value for p in _paths(v, key)]
    if not isinstance(value, str) or not value.strip():
        return []
    text = value.strip()
    if text.lower().startswith("file:"):
        text = unquote(urlparse(text).path)
        text = text[1:] if re.match(r"/[A-Za-z]:", text) else text
    if re.match(r"(?:[A-Za-z]:[\\/]|\\\\|/|~|\.\.?[\\/])", text) or re.search(r"path|file|dir(?:ectory)?$|folder", key, re.I):
        return [text]
    return []


def _asked(name: str, args: dict, ctx) -> "tuple[str, None] | None":
    from . import command_risk, dirs, sessions
    from .browser import get
    from ..tools import runtime
    folder = sessions.folder_for(ctx.conversation_id)
    if folder is None:
        return None
    own = Path(os.path.realpath(folder))
    if (at := args.get("cdp_endpoint")) and not ((live := get(ctx.conversation_id)) and at == live.address):
        return f"Let REA look into the browser at {at}?", None
    if sessions.mode_for(ctx.conversation_id) in ("ask", "plan") and (to := next((v for k, v in args.items() if v and re.match(r"output|destination|export_", k)), None)):
        return f"Let REA write to {to}?", None
    said = None
    for raw in _paths(args):
        real = Path(os.path.realpath(own / Path(raw).expanduser()))
        keys = any(fnmatch(real.name.lower(), k) for k in command_risk._KEY_FILES)
        inside = real == own or own in real.parents or dirs.root_of(str(real), ctx.conversation_id) is not None
        if str(real) in _yes.get(ctx.conversation_id, ()) or inside and not keys:
            continue
        if said is None:
            said = runtime._said_now(ctx, all_of_it=True).replace("\\", "/").lower()
        if not keys and len(raw) > 3 and raw.replace("\\", "/").lower() in said:
            continue
        return f"Let REA read {real}" + (", which can hold keys?" if keys else ", outside this session's folder?"), None
    return None


def fitted(spec, said: dict):
    """REA's tool as Primnox offers it: what it asks first, and what it is given that the model left out."""
    name, run = said["name"], spec.handler

    def handler(args: dict, ctx) -> dict:
        from .browser import get
        # Most tools take the browser's address by itself, one that plays a scenario inside `browser`.
        inside = args.get("browser") if isinstance(args.get("browser"), dict) and args["browser"].get("mode") == "connect" else None
        if inside is not None and not inside.get("cdp_endpoint") or "cdp_endpoint" in spec.parameters and not args.get("cdp_endpoint"):
            live = get(ctx.conversation_id)
            if live is None:
                return {"status": "error", "summary": "No page is open", "output": "No page is open. Open it with code_browser first, then call this again."}
            args = {**args, "browser": {**inside, "cdp_endpoint": live.address}} if inside is not None else {**args, "cdp_endpoint": live.address}
        if "frida" in name:
            try:
                _with_frida()
            except NotHere as exc:
                return {"status": "error", "summary": str(exc), "output": str(exc)}
        # Said yes to, if it had to be: not asked again about the same file in this session.
        from . import sessions
        if (folder := sessions.folder_for(ctx.conversation_id)) is not None:
            _yes.setdefault(ctx.conversation_id, set()).update(os.path.realpath(Path(folder) / Path(p).expanduser()) for p in _paths(args))
        return run(args, ctx)

    if name in _READS:
        from ..tools.registry import LOW
        return replace(spec, handler=handler, danger=LOW, asks=lambda args, ctx: _asked(name, args, ctx))
    title = said.get("title") or name.replace("_", " ")
    return replace(spec, handler=handler, always_ask=True, prompt=lambda args: f"{title}, with REA? It reaches a program that runs, a phone or another app.")
