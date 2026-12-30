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

  One plan, validated whole before any step runs, shown to the user as one
  card in plain words, and asked every time — changing someone's files is
  outside any window grant, and the plan IS the thing being approved.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from ..assets import unpacked
from . import pptx_text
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

OPS = ("make_folder", "write_file", "rename", "move", "trash")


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
    raise Refused(f"{text!r} is outside the folders Primnox can reach. It works only "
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
    if path == roots()[root] and op != "make_folder":
        raise Refused(f"{DISPLAY[root]} itself cannot be renamed, moved or deleted.")

    if op == "make_folder":
        if state.kind(path):
            raise Refused(f"{shown(path)} already exists.")
        _parent_exists(path, state)
        state.add(path, "folder")
        return op, {"path": path}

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
    if path.is_file():
        # Measured: "list_folder Documents/cua_scn/expenses.csv" answered "is not
        # a folder", and the model spent another call on read_file. It wanted
        # the file, so it gets the file.
        return _read_file({"path": args.get("path")}, ctx)
    if not path.is_dir():
        message = (f"{shown(path)} does not exist. List its parent folder to see what is there.")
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

# ── Reading ──────────────────────────────────────────────────────────────────
# Ported from Hermes Agent's read_file / search_files. Measured 2026-11-22 on
# real requests: "how much did I spend on food in October? it's in
# Documents\cua_scn\expenses.csv" ended with "none of my tools can read its
# contents", because list_folder only lists and the sandbox cannot see the
# user's folders. Reading is the commonest file job a person has ("summarise
# my notes", "find the number I saved", "check my essay"), so it gets its own
# read-only tools inside the same six folders, with no prompt: reading changes
# nothing, exactly like list_folder.

READ_LINES = 400
READ_CHARS = 40_000
SEARCH_FILES = 3_000
SEARCH_HITS = 40
# Measured 2026-11-24 (EV-004, RG-025): a 40,000-line log (about 3 MB) was
# skipped by a folder search for the error code, so "found nothing".
SEARCH_MAX_BYTES = 16_000_000
_TEXT_SUFFIXES = {".txt", ".md", ".csv", ".tsv", ".json", ".log", ".ini", ".cfg", ".yaml", ".yml",
                  ".xml", ".html", ".htm", ".py", ".js", ".ts", ".tsx", ".java", ".c", ".cpp", ".h",
                  ".cs", ".go", ".rs", ".kt", ".sql", ".sh", ".ps1", ".bat", ".srt", ".rtf", ".tex"}


_SHEET_SUFFIXES = {".xlsx", ".xlsm"}
SHEET_ROWS = 5_000


def _docx_text(path: Path) -> str:
    """Paragraphs and tables in document order. Measured 2026-11-24 (ST-021): a fee
    table in a .docx came back as nothing, because only paragraphs were read, and
    the reply said "The file doesn't list any fees"."""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    unpacked.check(path)
    document = docx.Document(str(path))
    out: list[str] = []
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            out.append(Paragraph(child, document).text)
        elif tag == "tbl":
            for row in Table(child, document).rows:
                cells: list[str] = []
                for cell in row.cells:
                    value = " ".join(cell.text.split())
                    if not cells or cells[-1] != value:  # a merged cell repeats itself
                        cells.append(value)
                out.append(" | ".join(cells))
    return "\n".join(out)


def _sheet_text(path: Path) -> str:
    """Every sheet, one row per line, cells separated by " | ". Measured 2026-11-24
    (ST-022): "The file reader doesn't handle .xlsx ... could you upload it"."""
    from ..assets.sheet_rows import open_pair, sheet_rows
    try:
        book, formulas = open_pair(path)
    except unpacked.TooLarge:
        raise
    except Exception as e:
        raise Refused(f"{shown(path)} cannot be read as a spreadsheet ({type(e).__name__}).") from e
    out: list[str] = []
    try:
        for sheet in book.worksheets:
            out.append(f"[sheet: {sheet.title}]")
            for n, row in enumerate(sheet_rows(sheet, formulas[sheet.title])):
                if n >= SHEET_ROWS:
                    out.append(f"… sheet {sheet.title} has more rows; only the first {SHEET_ROWS} are shown.")
                    break
                cells = ["" if v is None else str(v) for v in row]
                while cells and cells[-1] == "":
                    cells.pop()
                if cells:
                    out.append(" | ".join(cells))
    finally:
        book.close()
        formulas.close()
    return "\n".join(out)


# A scan takes up to a minute and a half to read and a long PDF five seconds, and either is asked for in parts. Kept in memory
# only, not many, and not for long.
_SCANS_KEPT_S, _SCANS_KEPT, _SLOW_S = 600.0, 8, 1.0
_scans: dict[tuple, str] = {}


def _pdf_text(path: Path, scans: bool) -> str:
    from ..assets import pdf_text
    there = path.stat()
    key = (str(path), there.st_mtime_ns, there.st_size)
    if key in _scans:
        return _scans[key]
    began = time.monotonic()
    got = pdf_text.read(path, scans=scans)
    text = "\n".join([*got.notes(), pdf_text.marked(got)])
    if not text.strip():
        text = ("[This PDF has no text: its pages are pictures, and Primnox found no words in them that it could read.]" if got.drawn
                else "[This PDF is empty: there is nothing on its pages.]") if scans else ""
    if scans and (got.looked or time.monotonic() - began > _SLOW_S):
        while len(_scans) >= _SCANS_KEPT:
            _scans.pop(next(iter(_scans)), None)
        _scans[key] = text
        gone = threading.Timer(_SCANS_KEPT_S, _scans.pop, (key, None))
        gone.daemon = True
        gone.start()
    return text


def _file_text(path: Path, scans: bool = False) -> str:
    """`scans`: read scanned pages of a PDF too. Not while a whole folder is looked through: that would take hours."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _pdf_text(path, scans)
    if suffix == ".docx":
        return _docx_text(path)
    if suffix in _SHEET_SUFFIXES:
        return _sheet_text(path)
    if suffix in pptx_text.SUFFIXES:
        try:
            return pptx_text.deck_text(path)
        except unpacked.TooLarge:
            raise
        except ValueError as e:
            raise Refused(f"{shown(path)} cannot be read: {e}.") from e
    raw = path.read_bytes()
    if b"\x00" in raw[:4096]:
        raise Refused(f"{shown(path)} is not a text file, so it cannot be read as text.")
    return raw.decode("utf-8", errors="replace")


def _lines(text: str) -> list[str]:
    """The lines as they are numbered for a model. One that is longer than an answer may be comes in parts: a file that is a
    single line of 50,000 characters was "(empty)… read on with start_line 1", for ever."""
    most = READ_CHARS // 4
    return [line[at:at + most] for line in text.splitlines() for at in range(0, max(1, len(line)), most)]


def _read_file(args: dict, ctx: ToolContext) -> dict:
    try:
        path, _ = resolve(args.get("path") or "")
        if not path.is_file():
            raise Refused(f"{shown(path)} is not a file. list_folder shows what is in a folder.")
        try:
            text = _file_text(path, scans=True)
        except unpacked.TooLarge as exc:
            raise Refused(f"{shown(path)} was not opened. {exc}") from exc
    except Refused as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    except Exception as exc:
        msg = (f"{shown(path)} is locked with a password. Ask for a copy without one." if type(exc).__name__ == "FileNotDecryptedError"
               else f"{shown(path)} could not be read ({type(exc).__name__}).")
        return {"status": "error", "summary": msg, "output": msg}
    lines = _lines(text)
    start = max(1, int(args.get("start_line") or 1))
    chunk, used = [], 0
    for n in range(start, len(lines) + 1):
        line = f"{n:>5}| {lines[n - 1]}"
        if len(chunk) >= READ_LINES or used + len(line) > READ_CHARS:
            break
        chunk.append(line)
        used += len(line) + 1
    end = start + len(chunk) - 1
    # Measured 2026-11-24 (ST-018, ST-019, EV-004): 400 of 803 lines read, and the
    # reply said flatly that the file does not mention the thing asked about. The
    # unread part has to be impossible to miss, and so does the way to reach it.
    more = ""
    if end < len(lines):
        rel = json.dumps(shown(path))
        more = (f"\n\nNOT READ YET: lines {end + 1}-{len(lines)} of {len(lines)}. What you are looking for "
                f"may be there. Before saying the file does not contain something, read on with "
                f'<tool name="read_file">{{"path": {rel}, "start_line": {end + 1}}}</tool> '
                f"or jump to it with search_files, giving this file as the path and a word to look for.")
    head = (f"{shown(path)}: {len(lines)} line(s)" + (f", showing {start}-{end}" if more or start > 1 else "")
            + " (each line starts with its number and '| ', which is not part of the file)")
    return {"status": "success", "summary": head.split(" (each line")[0],
            "output": head + "\n" + ("\n".join(chunk) or "(empty)") + more}


def _search_files(args: dict, ctx: ToolContext) -> dict:
    try:
        root, _ = resolve(args.get("path") or "Documents")
    except Refused as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    if not root.is_dir() and not root.is_file():
        msg = f"{shown(root)} is not a folder or a file."
        return {"status": "error", "summary": msg, "output": msg}
    needle = (args.get("text") or "").strip().lower()
    name_part = (args.get("name") or "").strip().lower()
    if not needle and not name_part:
        msg = "Say what to look for: text inside files, part of a file name, or both."
        return {"status": "error", "summary": msg, "output": msg}
    hits: list[str] = []
    seen = silent = 0
    # A single file is searched on its own: the way into the part of a long
    # document that read_file has not shown yet.
    for path in ([root] if root.is_file() else root.rglob("*")):
        if seen >= SEARCH_FILES or len(hits) >= SEARCH_HITS:
            break
        if not path.is_file():
            continue
        seen += 1
        if name_part and name_part not in path.name.lower():
            continue
        if not needle:
            hits.append(shown(path))
            continue
        suffix = path.suffix.lower()
        try:
            if path != root and (suffix not in _TEXT_SUFFIXES | {".pdf", ".docx"} | _SHEET_SUFFIXES
                                 | pptx_text.SUFFIXES or path.stat().st_size > SEARCH_MAX_BYTES):
                continue
            text = _file_text(path, scans=path == root)
        except Exception:
            continue
        if suffix == ".pdf" and not text.strip():
            silent += 1
        for n, line in enumerate(_lines(text), 1):
            if needle in line.lower():
                hits.append(f"{shown(path)}:{n}: {line.strip()[:200]}")
                if len(hits) >= SEARCH_HITS:
                    break
    what = " and ".join(x for x in (f"text {needle!r}" if needle else "",
                                    f"names with {name_part!r}" if name_part else "") if x)
    head = f"{len(hits)} match(es) for {what} in {shown(root)} ({seen} file(s) looked at)"
    capped = "\n… stopped at the match limit; narrow the search." if len(hits) >= SEARCH_HITS else ""
    # Measured 2026-11-24 (RV-010): a PDF Primnox had downloaded one turn
    # earlier ("saved in your Library") was looked for here, 0 matches, and the
    # reply asked to search Desktop and Downloads next. What Primnox saves
    # itself (downloads, decks, charts, documents it made) is in the Library,
    # not in these folders.
    library = ("\nNot found here. Files Primnox saved itself (downloaded PDFs, decks, charts, documents "
               "it made) are in Primnox's Library, not in these folders: look there with search_assets."
               if not hits and root.is_dir() else "")
    scans = (f"\nNot searched: {silent} PDF{'' if silent == 1 else 's'} without text, most likely scans. read_file reads the words in one."
             if silent else "")
    return {"status": "success", "summary": head,
            "output": head + "\n" + ("\n".join(hits) or "(nothing found)") + capped + scans + library}


register(ToolSpec(
    name="read_file",
    description=("Read a file on the user's computer (inside Desktop, Documents, Downloads, "
                 "Pictures, Music, Videos): text, CSV, code, PDF, Word (with its tables), "
                 "Excel (.xlsx, every sheet) or PowerPoint. Returns numbered lines, up to 400 at a time."),
    parameters={
        "path": {"type": "string", "required": True,
                 "description": "The file, e.g. 'Documents/notes.txt'."},
        "start_line": {"type": "integer", "required": False,
                       "description": "Line to start from, for a long file."},
    },
    danger=LOW,
    available=available,
    handler=_read_file,
))

register(ToolSpec(
    name="search_files",
    description=("Search the user's files for text inside them, or for part of a file name, "
                 "through a folder and all its subfolders. Use it to find which file holds something."),
    parameters={
        "path": {"type": "string", "required": False,
                 "description": ("The folder to search, e.g. 'Documents' (the default), or one file, "
                                 "to find the lines in a long file that mention something.")},
        "text": {"type": "string", "required": False,
                 "description": "Words to find inside files (not case-sensitive)."},
        "name": {"type": "string", "required": False,
                 "description": "Part of a file name to find."},
    },
    danger=LOW,
    available=available,
    handler=_search_files,
))

register(ToolSpec(
    name="change_files",
    description=("Change files and folders on the user's computer, inside Desktop, "
                 "Documents, Downloads, Pictures, Music and Videos, as one plan the user "
                 "approves. Never overwrites; deleting goes to the Recycle Bin."),
    parameters={
        "steps": {"type": "array", "required": True,
                  "description": ("Steps in order, each an object with 'op' and its paths: "
                                  "{\"op\": \"make_folder\", \"path\": \"Documents/New\"}, "
                                  "{\"op\": \"write_file\", \"path\": \"Documents/New/a.txt\", "
                                  "\"text\": \"...\"}, {\"op\": \"rename\", \"path\": \"...\", "
                                  "\"to\": \"new name\"}, {\"op\": \"move\", \"path\": \"...\", "
                                  "\"to\": \"Desktop\"}, {\"op\": \"trash\", \"path\": \"...\"}.")},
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
