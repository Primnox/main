"""The user's own files: reading a folder, and changing files after one approval.

Until this, the only way Primnox could touch a file on the user's computer was
to click through File Explorer, one model call per click, sixteen steps a
message. Measured through the app on 2026-09-25: "In Documents, make a folder
called PrimnoxTest with three text files in it, rename beta.txt to notes.txt,
and move the whole folder to the Desktop" failed three times out of three. The
model used the sandbox, which cannot see the user's folders, and then told
the user the folder was on their Desktop.

So file work gets real file operations, bounded tightly:

  Only inside the six known folders — Desktop, Documents, Downloads,
  Pictures, Music, Videos — resolved through SHGetKnownFolderPath, so a
  OneDrive-redirected Documents is the one used. A path counts as inside only
  if its REAL path does, after junctions and symlinks: a junction in
  Documents pointing at C:\\Windows is outside.

  Never overwrite, never delete for good. `trash` is the Recycle Bin.

  `save_file` copies a file Primnox made (a sandbox run's output, an asset)
  into those folders: the sandbox keeps its own files apart by design, and
  this is the one way out, on the same terms.

  One plan, validated whole before any step runs, shown to the user as one
  card in plain words, and asked every time — changing someone's files is
  outside any window grant, and the plan IS the thing being approved.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path

from .registry import HIGH, LOW, ToolContext, ToolSpec, register

# Known-folder GUIDs, from KnownFolders.h.
_KNOWN = {
    "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "music": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
}
DISPLAY = {key: key.capitalize() for key in _KNOWN}

# A plan longer than this is a plan nobody can check on one card.
MAX_STEPS = 100
MAX_TEXT_CHARS = 1_000_000
LISTED = 200

OPS = ("make_folder", "write_file", "save_file", "rename", "move", "trash")


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def parse(cls, text: str) -> "_GUID":
        value = uuid.UUID(text)
        data4 = (ctypes.c_ubyte * 8).from_buffer_copy(value.bytes[8:])
        return cls(value.time_low, value.time_mid, value.time_hi_version, data4)


def _known_folder(guid: str) -> Path:
    shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
    found = ctypes.c_wchar_p()
    result = shell32.SHGetKnownFolderPath(ctypes.byref(_GUID.parse(guid)), 0, None,
                                          ctypes.byref(found))
    try:
        if result != 0 or not found.value:
            raise OSError(f"SHGetKnownFolderPath failed ({result:#x})")
        return Path(found.value)
    finally:
        ole32.CoTaskMemFree(found)


def roots() -> dict[str, Path]:
    """The user's folders, by name, as their real paths."""
    return {name: Path(os.path.realpath(_known_folder(guid))) for name, guid in _KNOWN.items()}


def available() -> bool:
    return sys.platform == "win32"


class Refused(ValueError):
    """A path or plan this module will not act on, said in words."""


def _within(path: Path, root: Path) -> bool:
    here, base = os.path.normcase(str(path)), os.path.normcase(str(root))
    return here == base or here.startswith(base.rstrip("\\/") + os.sep)


def resolve(text: str) -> "tuple[Path, str]":
    """(real path, the root it is under) for what the model wrote.

    Accepts "Documents/x", "~/Desktop/x" and "C:\\Users\\me\\Desktop\\x" alike.
    A path is inside only if its real path is, so `..` and junctions are
    judged by where they lead rather than how they are spelled.
    """
    raw = (text or "").strip().strip('"').strip("'")
    if not raw:
        raise Refused("A step has no path.")
    known = roots()
    if raw.startswith("~"):
        raw = raw.lstrip("~").lstrip("/\\")
    parts = Path(raw).parts
    if not Path(raw).is_absolute() and parts and parts[0].lower() in known:
        candidate = known[parts[0].lower()].joinpath(*parts[1:])
    elif Path(raw).is_absolute():
        candidate = Path(raw)
    else:
        raise Refused(f"{text!r} does not say which folder it is in. Start it with "
                      f"one of {', '.join(DISPLAY.values())}, e.g. 'Documents/{raw}'.")
    real = Path(os.path.realpath(candidate))
    for name, root in known.items():
        if _within(real, root):
            return real, name
    raise Refused(f"{text!r} is outside the folders Primnox may change. It works only "
                  f"inside {', '.join(DISPLAY.values())}.")


def shown(path: Path) -> str:
    """A path as the user knows it: 'Documents\\PrimnoxTest'."""
    for name, root in roots().items():
        if _within(path, root):
            rest = os.path.relpath(path, root)
            return DISPLAY[name] if rest == "." else f"{DISPLAY[name]}\\{rest}"
    return str(path)


# ── Planning ─────────────────────────────────────────────────────────────────

class _Plan:
    """The disk as the plan will leave it, step by step, without touching it."""

    def __init__(self) -> None:
        self.made: dict[str, str] = {}      # normcase path -> "folder" | "file"
        self.gone: set[str] = set()

    @staticmethod
    def _key(path: Path) -> str:
        return os.path.normcase(str(path))

    def kind(self, path: Path) -> "str | None":
        key = self._key(path)
        if key in self.made:
            return self.made[key]
        if any(key == g or key.startswith(g + os.sep) for g in self.gone):
            return None
        for made, kind in self.made.items():
            if kind == "folder" and key.startswith(made + os.sep):
                return None             # inside a folder the plan made: only what it made exists
        if path.is_dir():
            return "folder"
        return "file" if path.exists() else None

    def add(self, path: Path, kind: str) -> None:
        key = self._key(path)
        self.gone.discard(key)
        self.made[key] = kind

    def remove(self, path: Path) -> None:
        key = self._key(path)
        for made in [m for m in self.made if m == key or m.startswith(key + os.sep)]:
            del self.made[made]
        self.gone.add(key)

    def relocate(self, source: Path, target: Path) -> None:
        old, new = self._key(source), self._key(target)
        kind = self.kind(source) or "file"
        carried = {m[len(old):]: k for m, k in self.made.items() if m.startswith(old + os.sep)}
        self.remove(source)
        self.add(target, kind)
        for rest, k in carried.items():
            self.made[new + rest] = k


def plan(steps: object) -> "list[tuple[str, dict]]":
    """Every step checked against the plan's own effects, before any runs.
    Returns (op, resolved arguments) per step; raises Refused on the first
    problem, naming the step."""
    if not isinstance(steps, list) or not steps:
        raise Refused("change_files needs a list of steps.")
    if len(steps) > MAX_STEPS:
        raise Refused(f"{len(steps)} steps is more than one plan may hold ({MAX_STEPS}). "
                      "Split it, so each plan is small enough to check.")
    state, resolved = _Plan(), []
    for index, step in enumerate(steps, 1):
        try:
            resolved.append(_check(step, state))
        except Refused as exc:
            raise Refused(f"Step {index}: {exc} Nothing has been changed.")
    return resolved


def _check(step: object, state: _Plan) -> "tuple[str, dict]":
    if not isinstance(step, dict):
        raise Refused("it is not an object.")
    op = (step.get("op") or step.get("verb") or "").strip().lower()
    if op not in OPS:
        raise Refused(f"{op!r} is not something change_files does ({', '.join(OPS)}).")
    path, root = resolve(step.get("path") or "")
    if path == roots()[root] and op not in ("make_folder", "save_file"):
        raise Refused(f"{DISPLAY[root]} itself cannot be renamed, moved or deleted.")

    if op == "make_folder":
        if state.kind(path):
            raise Refused(f"{shown(path)} already exists.")
        _parent_exists(path, state)
        state.add(path, "folder")
        return op, {"path": path}

    if op == "save_file":
        source, label = _asset_file(step.get("asset_id"))
        if state.kind(path) == "folder":
            path = path / label
        if state.kind(path):
            raise Refused(f"{shown(path)} already exists, and files are never overwritten.")
        _parent_exists(path, state)
        state.add(path, "file")
        return op, {"path": path, "source": source, "name": label}

    if op == "write_file":
        text = step.get("text")
        text = "" if text is None else str(text)
        if len(text) > MAX_TEXT_CHARS:
            raise Refused(f"the text for {shown(path)} is longer than {MAX_TEXT_CHARS:,} characters.")
        if state.kind(path):
            raise Refused(f"{shown(path)} already exists, and files are never overwritten.")
        _parent_exists(path, state)
        state.add(path, "file")
        return op, {"path": path, "text": text}

    if not state.kind(path):
        raise Refused(f"{shown(path)} does not exist.")

    if op == "trash":
        state.remove(path)
        return op, {"path": path}

    if op == "rename":
        new_name = str(step.get("to") or step.get("name") or "").strip()
        if not new_name or any(c in new_name for c in '\\/:*?"<>|'):
            raise Refused(f"{new_name!r} is not a name a file or folder can have.")
        target = path.with_name(new_name)
    else:  # move
        target, _ = resolve(step.get("to") or "")
        if state.kind(target) == "folder":
            target = target / path.name
    if state.kind(target):
        raise Refused(f"{shown(target)} already exists, and nothing is ever overwritten.")
    if _within(target, path):
        raise Refused(f"{shown(path)} cannot be moved inside itself.")
    _parent_exists(target, state)
    state.relocate(path, target)
    return op, {"path": path, "to": target}


def _asset_file(asset_id: object) -> "tuple[Path, str]":
    """(stored bytes, original name) of a file Primnox made or was given."""
    from ..assets import service as assets
    asset = assets.get(str(asset_id or "").strip()) if asset_id else None
    if asset is None:
        raise Refused(f"there is no file {asset_id!r} to save (give the asset_id of a file "
                      "a run made or a file in this chat).")
    source = Path(asset["path"] or "")
    if not source.is_file():
        raise Refused(f"{asset['original_name']} is no longer stored, so it cannot be saved.")
    name = Path(str(asset.get("original_name") or source.name)).name
    if not name or any(c in name for c in '\\/:*?"<>|'):
        name = source.name
    return source, name


def free_name(folder: Path, name: str) -> Path:
    """`report.pptx`, or `report (2).pptx` if that is taken, and so on."""
    candidate, stem, suffix = folder / name, Path(name).stem, Path(name).suffix
    n = 2
    while candidate.exists():
        candidate = folder / f"{stem} ({n}){suffix}"
        n += 1
    return candidate


def save_asset(asset_id: str, folder: str) -> str:
    """Save one file Primnox made into Desktop, Documents or Downloads.

    For the app's own "Save to…" button: the click is the approval, so this is
    the same `save_file` step a plan would run, checked the same way, with the
    name made free first (the button never asks about a clash)."""
    source, label = _asset_file(asset_id)
    root = (folder or "").strip().lower()
    if root not in _KNOWN:
        raise Refused(f"{folder!r} is not one of {', '.join(DISPLAY.values())}.")
    target = free_name(roots()[root], label)
    [(op, args)] = plan([{"op": "save_file", "asset_id": asset_id, "path": str(target)}])
    _run(op, args)
    return shown(args["path"])


def _parent_exists(path: Path, state: _Plan) -> None:
    if state.kind(path.parent) != "folder":
        raise Refused(f"the folder {shown(path.parent)} does not exist (make it in an "
                      "earlier step).")


# ── Doing ────────────────────────────────────────────────────────────────────

def _to_recycle_bin(path: Path) -> None:
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", ctypes.c_void_p), ("wFunc", ctypes.c_uint),
                    ("pFrom", ctypes.c_wchar_p), ("pTo", ctypes.c_wchar_p),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", ctypes.c_int),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p)]
    FO_DELETE = 3
    FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 0x4, 0x10, 0x40, 0x400
    operation = SHFILEOPSTRUCTW(
        wFunc=FO_DELETE, pFrom=str(path) + "\0",
        fFlags=FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI)
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if result != 0 or operation.fAnyOperationsAborted:
        raise OSError(f"the Recycle Bin refused it (code {result:#x})")


def _run(op: str, args: dict) -> str:
    path = args["path"]
    if op == "make_folder":
        path.mkdir()
        return f"made the folder {shown(path)}"
    if op == "write_file":
        with open(path, "x", encoding="utf-8", newline="") as handle:
            handle.write(args["text"])
        return f"created {shown(path)}"
    if op == "save_file":
        # "x": a file that appeared since the plan was checked is not replaced.
        with open(args["source"], "rb") as src, open(path, "xb") as dst:
            shutil.copyfileobj(src, dst)
        return f"saved {args['name']} to {shown(path)}"
    if op == "trash":
        _to_recycle_bin(path)
        return f"moved {shown(path)} to the Recycle Bin"
    target = args["to"]
    if target.exists():
        raise FileExistsError(f"{shown(target)} appeared since the plan was checked")
    os.rename(path, target)
    return (f"renamed {shown(path)} to {target.name}" if op == "rename"
            else f"moved {shown(path)} to {shown(target)}")


def _describe_step(op: str, args: dict) -> str:
    path = shown(args["path"])
    if op == "make_folder":
        return f"Make a folder {path}"
    if op == "write_file":
        return f"Create {path} ({len(args['text']):,} characters)"
    if op == "save_file":
        return f"Save {args['name']} (made by Primnox) as {path}"
    if op == "trash":
        return f"Move {path} to the Recycle Bin"
    if op == "rename":
        return f"Rename {path} to {args['to'].name}"
    return f"Move {path} to {shown(args['to'])}"


def _describe_plan(args: dict) -> str:
    """The card the user approves: every step, in words."""
    try:
        steps = plan(args.get("steps"))
    except Refused as exc:
        return f"Primnox asked to change files, but the plan cannot run: {exc}"
    lines = [f"{index}. {_describe_step(op, step)}" for index, (op, step) in enumerate(steps, 1)]
    return ("Primnox wants to change files on this computer:\n\n" + "\n".join(lines)
            + "\n\nNothing will be overwritten. Anything sent to the Recycle Bin can be "
              "restored from there.")


def _precheck(args: dict, ctx: ToolContext) -> "str | None":
    try:
        plan(args.get("steps"))
    except Refused as exc:
        return str(exc)
    return None


def _change_files(args: dict, ctx: ToolContext) -> dict:
    try:
        steps = plan(args.get("steps"))
    except Refused as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    done: list[str] = []
    for index, (op, step) in enumerate(steps, 1):
        try:
            done.append(f"{index}. {_run(op, step)}")
        except OSError as exc:
            report = "\n".join(done + [f"{index}. FAILED — {_describe_step(op, step)}: {exc}",
                                       f"Steps {index + 1}-{len(steps)} did not run."
                                       if index < len(steps) else ""]).strip()
            return {"status": "error", "summary": f"stopped at step {index} of {len(steps)}",
                    "output": report}
    return {"status": "success", "summary": f"made {len(steps)} changes to the user's files",
            "output": "\n".join(done) + "\n\nThese changes are on the user's computer."}


def _list_folder(args: dict, ctx: ToolContext) -> dict:
    try:
        path, _ = resolve(args.get("path") or "")
    except Refused as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    if not path.is_dir():
        message = f"{shown(path)} is not a folder."
        return {"status": "error", "summary": message, "output": message}
    needle = (args.get("find") or "").strip().lower()
    entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    if needle:
        entries = [p for p in entries if needle in p.name.lower()]
    lines = []
    for entry in entries[:LISTED]:
        try:
            stat = entry.stat()
        except OSError:
            continue
        when = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
        lines.append(f"{entry.name}\\  (folder, {when})" if entry.is_dir()
                     else f"{entry.name}  ({stat.st_size:,} bytes, {when})")
    more = (f"\n… and {len(entries) - LISTED} more; pass find='<part of a name>' to narrow it."
            if len(entries) > LISTED else "")
    head = f"{shown(path)}: {len(entries)} item(s){' matching ' + repr(needle) if needle else ''}"
    return {"status": "success", "summary": head,
            "output": head + "\n" + ("\n".join(lines) or "(empty)") + more}


register(ToolSpec(
    name="list_folder",
    description=("List a folder on the user's computer (Desktop, Documents, Downloads, "
                 "Pictures, Music, Videos): its files and folders, with sizes and dates."),
    parameters={
        "path": {"type": "string", "required": True,
                 "description": "The folder, e.g. 'Documents' or 'Downloads/Invoices'."},
        "find": {"type": "string", "required": False,
                 "description": "Only list names containing this."},
    },
    danger=LOW,
    available=available,
    handler=_list_folder,
))

register(ToolSpec(
    name="change_files",
    description=("Change files and folders on the user's computer, inside Desktop, "
                 "Documents, Downloads, Pictures, Music and Videos, as one plan the user "
                 "approves. Never overwrites; deleting goes to the Recycle Bin. Files a "
                 "sandbox run made are saved here with save_file."),
    parameters={
        "steps": {"type": "array", "required": True,
                  "description": ("Steps in order, each an object with 'op' and its paths: "
                                  "{\"op\": \"make_folder\", \"path\": \"Documents/New\"}, "
                                  "{\"op\": \"write_file\", \"path\": \"Documents/New/a.txt\", "
                                  "\"text\": \"...\"}, {\"op\": \"rename\", \"path\": \"...\", "
                                  "\"to\": \"new name\"}, {\"op\": \"move\", \"path\": \"...\", "
                                  "\"to\": \"Desktop\"}, {\"op\": \"trash\", \"path\": \"...\"}, "
                                  "{\"op\": \"save_file\", \"asset_id\": \"<id of a file a run made>\", "
                                  "\"path\": \"Desktop\"} (copies a file Primnox made out of the "
                                  "sandbox; a folder keeps its name).")},
    },
    # Outside any window grant, so nothing else would ask, and the plan is the
    # thing being approved — hence always, like control_window and launch_app.
    danger=HIGH,
    always_ask=True,
    available=available,
    prompt=_describe_plan,
    precheck=_precheck,
    handler=_change_files,
))
