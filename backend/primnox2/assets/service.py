"""Asset Service — CRS §2.6.

Chat never parses a file. A file becomes an Asset, ingestion happens as a job,
and chat only ever sees an `asset_id`.

V1 parsed uploads inline in the HTTP handler, on the event loop, which is why
a large PDF froze the whole app and a scanned one silently sent the model an
empty string. Here the handler hashes and returns; everything expensive runs
on a worker and reports through events.

Content addressing means identical bytes deduplicate to one asset (§2.6). Two
uploads of the same PDF cost one ingestion, and the second upload is instant.
"""
from __future__ import annotations

import hashlib
import io
import json
import mimetypes
import logging
import re
import threading
import time
from pathlib import Path

from .. import paths
from ..chat import ephemeral
from ..ids import ASSET, new_id
from ..kernel import scheduler
from ..kernel.events import bus
from ..storage import db
from . import ocr, pictures

log = logging.getLogger("primnox2.assets")

now_ms = lambda: int(time.time() * 1000)

# Target size of a retrieval chunk, in characters. Small enough that a hit is
# specific, large enough that a paragraph is not split mid-thought.
CHUNK_CHARS = 1200
CHUNK_OVERLAP = 150

_EXT_KIND = {
    ".pdf": "pdf",
    ".pptx": "pptx", ".docx": "docx", ".xlsx": "xlsx",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".gif": "image",
    ".bmp": "image", ".webp": "image", ".tiff": "image",
    ".mp3": "audio", ".wav": "audio", ".m4a": "audio", ".flac": "audio",
    ".mp4": "video", ".mov": "video", ".mkv": "video", ".avi": "video",
    ".zip": "archive", ".tar": "archive", ".gz": "archive", ".7z": "archive",
    ".py": "code", ".js": "code", ".ts": "code", ".tsx": "code", ".jsx": "code",
    ".rs": "code", ".go": "code", ".java": "code", ".c": "code", ".h": "code",
    ".cpp": "code", ".cs": "code", ".rb": "code", ".sh": "code", ".sql": "code",
    ".html": "code", ".css": "code", ".json": "code", ".yaml": "code", ".yml": "code",
    ".txt": "text", ".md": "text", ".rst": "text", ".csv": "text", ".log": "text",
}

# Decoded as text directly. Everything else needs an extractor.
_TEXTUAL = {"text", "code"}


def kind_for(name: str) -> str:
    return _EXT_KIND.get(Path(name).suffix.lower(), "other")


# ── Ingestion ────────────────────────────────────────────────────────────────
class NotKept(RuntimeError):
    """An incognito chat keeps no files."""


def ingest_bytes(
    data: bytes,
    original_name: str,
    *,
    source: str = "upload",
    conversation_id: str | None = None,
    turn_id: str | None = None,
) -> dict:
    """Hash, store, register, and queue extraction. Returns immediately.

    The expensive half — extraction, chunking — is an `asset.ingest` job, so
    this stays fast enough to call from a request handler.
    """
    # Before anything is written (CRS §11.2.4). Until 2026-12-24 the file and its row were there by the time
    # `attach` found no such turn: a long page, a PDF from the web and a picture of a window stayed behind.
    if ephemeral.is_incognito(conversation_id):
        raise NotKept("an incognito chat keeps no files or pictures")

    sha = hashlib.sha256(data).hexdigest()

    existing = db.connect().execute(
        "SELECT * FROM assets WHERE sha256=?", (sha,)
    ).fetchone()
    if existing is not None:
        # §2.6 — identical bytes are one asset. Re-uploading a file the user
        # already has is free and produces no second ingestion.
        asset = dict(existing)
        if turn_id:
            attach(turn_id, asset["id"])
            # No ingest job runs for bytes already stored, so nothing else
            # would tell the turn it has this file until the chat is reopened.
            if conversation_id and asset.get("status") == "ready":
                bus.emit("asset.ready", {
                    "asset_id": asset["id"], "kind": asset["kind"],
                    "name": original_name or asset["original_name"],
                }, conversation_id=conversation_id, turn_id=turn_id)
        return {**asset, "deduplicated": True}

    path = paths.asset_path(sha)
    if not path.exists():
        path.write_bytes(data)

    aid = new_id(ASSET)
    kind = kind_for(original_name)
    mime = mimetypes.guess_type(original_name)[0]

    with db.tx() as c:
        c.execute(
            "INSERT INTO assets (id,kind,source,original_name,path,sha256,bytes,mime,status,created_at)"
            " VALUES (?,?,?,?,?,?,?,?, 'ingesting', ?)",
            (aid, kind, source, original_name, str(path), sha, len(data), mime, now_ms()),
        )
    if turn_id:
        attach(turn_id, aid)

    scheduler.enqueue(
        None, "asset.ingest",
        {"asset_id": aid, "conversation_id": conversation_id, "turn_id": turn_id},
        # Ingestion is pure: same bytes in, same text out. Safe to retry after
        # a crash, which is what lets the boot sweep requeue it (§10.3.1).
        idempotent=True, max_attempts=3, priority=5,
    )
    return {
        "id": aid, "kind": kind, "source": source, "original_name": original_name,
        "sha256": sha, "bytes": len(data), "mime": mime, "status": "ingesting",
        "deduplicated": False,
    }


def attach(turn_id: str, asset_id: str) -> None:
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO turn_assets (turn_id, asset_id) VALUES (?,?)",
                  (turn_id, asset_id))


# ── Extraction ───────────────────────────────────────────────────────────────
# Share of control characters (not tab, newline, carriage return or form feed)
# above which a "text" file is treated as binary. Logs with colour codes stay
# well under it.
BINARY_CONTROL_SHARE = 0.10
_SAMPLE_CHARS = 8192


def _decode_text(raw: bytes) -> tuple[str, dict]:
    """A text file's characters, in whatever Windows saved it as.

    Live probe, 2026-11-20: everything was read as UTF-8 with replacement, so
    Notepad's "Unicode" (UTF-16) and ANSI (Windows-1252) saves reached the
    model garbled, and a binary file named .txt reached it as 10 KB of
    control characters."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
    sample = text[:_SAMPLE_CHARS]
    controls = sum(1 for ch in sample if ord(ch) < 32 and ch not in "\t\n\r\f" or ch == "\x7f")
    if "\x00" in sample or (sample and controls / len(sample) > BINARY_CONTROL_SHARE):
        return "", {"binary": True}
    return text, {}


def text_without_keeping(data: bytes, name: str) -> str:
    """What a PDF or a text file says, for a chat that keeps no files; "" for any other kind."""
    kind = kind_for(name)
    return (_extract_text(data, kind)[0] or "") if kind == "pdf" or kind in _TEXTUAL else ""


_SCAN = {"incognito": "reading those takes a file on the disk, which an incognito chat doesn't make",
         "looked": "Primnox found no words in them that it could read",
         "failed": "the text reader of Windows, which Primnox reads them with, didn't work",
         "unread": "Primnox can read those only on Windows"}


# For a model that gets no pictures, of one without words in it. Told "no words were read from this picture", one went on to turn the photo into
# letters with Python, 47 times in 7 minutes and at the person's cost, and another said it could see it was a boarding pass (2027-01-01).
UNSEEN = ("a picture, and you can't see pictures in this chat; no words could be read from it either. Asked what is on it, say so in a sentence or two, "
          "and that a model that can see pictures can be chosen in the menu under the message. Don't say or guess what is on it, from its name either, and "
          "don't try to find out with code: that can't be done. What needs no eyes, do with run_python as asked: make it black and white, smaller, "
          "another format, turned or cropped to a size")


def why_no_text(meta: "dict | str | None", kind: str = "") -> str:
    """Why a file has no text, said to a model. "needs OCR" let it make a scan's words up, or send the person to a program."""
    meta = json.loads(meta or "{}") if not isinstance(meta, dict) else meta
    if meta.get("scan"):
        # What would help, too: on a Mac it was the end of it, while the model next in the list could have read it (2026-12-30).
        helps = ("" if meta["scan"] == "incognito" else
                 " A model that can see pictures can look at them: a hosted one with the Privacy Mirror off, or one on this computer.")
        return f"a scan: its pages are pictures, and {_SCAN[meta['scan']]}. Tell the person so, and don't guess what it says.{helps}"
    if "ocr_required" in meta:
        return ("no words were read from this picture" if kind in ("image", "screenshot")
                else "no text in it: it is empty, or has only pictures, which Primnox doesn't read in this kind of file. "
                     "Tell the person so, and don't guess what it says")
    return ("locked with a password: ask the person for a copy without one" if "locked" in meta
            else "empty: there is nothing on its pages" if "empty" in meta
            else "not readable text: it looks like a binary file" if "binary" in meta
            else "could not be opened: the file may be damaged, or not really this kind of file" if "damaged" in meta
            else "no text could be extracted")


def _extract_text(path: "Path | bytes", kind: str, scan_seconds: "float | None" = None) -> tuple[str | None, dict]:
    """Return (text, metadata). `None` text means "needs OCR", not "empty".

    That distinction is the whole point of this function. V1 collapsed them and
    sent the model an empty string for every scanned PDF, which reads to the
    user as the model ignoring their document.
    """
    meta: dict = {}

    if kind in _TEXTUAL:
        try:
            return _decode_text(path if isinstance(path, bytes) else path.read_bytes())
        except OSError as exc:
            return None, {"error": str(exc)}

    if kind == "pdf":
        try:
            import pypdf.errors
        except ImportError:
            return None, {"ocr_required": True, "reason": "no pdf extractor installed"}
        try:
            from . import pdf_text
            got = pdf_text.read(path, scans=True, scan_seconds=scan_seconds)
            meta["page_count"] = got.total
            text = pdf_text.marked(got)
            if got.scanned:
                meta["ocr"] = True
                meta["scan_pictures"] = got.shown
            if got.unread:
                meta["unread"] = len(got.unread)            # for read_old_scans
            if not text and not got.drawn:
                return None, {**meta, "empty": True}
            if not text:
                # A PDF with pages but no extractable text is a scan.
                meta["ocr_required"] = True
                meta["scan"] = ("incognito" if isinstance(path, bytes) else "looked" if got.looked
                                else "failed" if ocr.available() else "unread")
                return None, meta
            return "\n\n".join([*got.notes(), text]), meta
        except pypdf.errors.FileNotDecryptedError:
            return None, {"locked": True}
        except Exception as exc:
            # A file that won't open is damaged, or not a PDF at all; OCR would
            # not help. Filed as "needs OCR", the model told the user to run it.
            return None, {"damaged": True, "reason": f"{type(exc).__name__}: {exc}"}

    if kind == "pptx":
        # Every uploaded .pptx measured live landed here as {"unsupported":
        # True} — python-pptx was a declared dependency (requirements.txt),
        # installed, and never called from this function. The model was
        # correctly telling the truth when it said it had no file content:
        # nothing had ever been extracted, regardless of what model was
        # asked to read it.
        #
        # Plain text only, deliberately simpler than assets/preview.py's
        # `_slides()` — that function exists to reproduce a slide's LAYOUT
        # for the visual viewer (shape positions as fractions of the slide,
        # run styling) and returns a rich per-shape structure built for
        # that, not for a model. Re-flattening it back to text would carry
        # geometry this call has no use for.
        #
        # The same text read_file gives (tools/pptx_text.py): grouped shapes,
        # charts, picture alt text and speaker notes too. Measured 2026-12-20
        # on an 84-slide lecture deck: the topics sat in grouped shapes and the
        # notes, so the model wrote 30 python-pptx scripts to dig them out.
        try:
            from pptx import Presentation
            from ..tools import pptx_text
        except ImportError:
            return None, {"unsupported": True, "reason": "python-pptx not installed"}
        try:
            from . import unpacked
            unpacked.check(path)
            deck = Presentation(str(path))
            meta["slide_count"] = len(deck.slides)
            # Under the Library's own "--- Slide N ---" headers, which study
            # (study/material.py) and retrieval below count on; a slide with
            # nothing on it gets none, as before.
            slides = re.split(r"(?m)^<!-- Slide number: (\d+) -->$", pptx_text.deck_text(path))
            text = "\n\n".join(f"--- Slide {n} ---\n{body.strip()}"
                                for n, body in zip(slides[1::2], slides[2::2]) if body.strip()).strip()
            if not text:
                # Slides with only images and no text frame — a photo deck,
                # not a scan, but the same honest answer applies: there is
                # content, this function cannot read it.
                meta["ocr_required"] = True
                return None, meta
            return text, meta
        except Exception as exc:
            return None, {"unsupported": True, "reason": f"{type(exc).__name__}: {exc}"}

    if kind == "docx":
        try:
            import docx
        except ImportError:
            return None, {"unsupported": True, "reason": "python-docx not installed"}
        try:
            from . import unpacked
            unpacked.check(path)
            document = docx.Document(str(path))
            parts = [p.text.strip() for p in document.paragraphs if p.text.strip()]
            for table in document.tables:
                for row in table.rows:
                    cells = [(c.text or "").strip() for c in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))
            text = "\n".join(parts).strip()
            if not text:
                meta["ocr_required"] = True
                return None, meta
            return text, meta
        except Exception as exc:
            return None, {"unsupported": True, "reason": f"{type(exc).__name__}: {exc}"}

    if kind == "xlsx":
        try:
            import openpyxl
        except ImportError:
            return None, {"unsupported": True, "reason": "openpyxl not installed"}
        try:
            # Bytes, not the path — assets are stored content-addressed (no
            # `.xlsx` on the file on disk) and openpyxl decides the format
            # from the filename it is given, same reason preview.py's own
            # `_spreadsheet()` reads it this way.
            from .sheet_rows import open_pair, sheet_rows
            wb, formulas = open_pair(path.read_bytes())
            sheets = []
            for ws in wb.worksheets:
                rows = []
                for row in sheet_rows(ws, formulas[ws.title]):
                    if row is None or all(v is None for v in row):
                        continue
                    rows.append(" | ".join("" if v is None else str(v) for v in row))
                if rows:
                    sheets.append(f"--- Sheet: {ws.title} ---\n" + "\n".join(rows))
            formulas.close()
            wb.close()
            meta["sheet_count"] = len(wb.sheetnames)
            text = "\n\n".join(sheets).strip()
            # An empty workbook is genuinely empty, not a scan — nothing
            # here is analogous to a PDF page image or a photo-only slide,
            # so this returns "" rather than asking for OCR.
            return text, meta
        except Exception as exc:
            return None, {"unsupported": True, "reason": f"{type(exc).__name__}: {exc}"}

    if kind in ("image", "screenshot"):
        # The words in the picture, read on this computer. The model is told
        # that is all it has, so it does not describe what it cannot see.
        found = ocr.read_text(path)
        if found:
            return ("Text read from this picture (only the text; you cannot see the picture itself):\n"
                    + found), {"ocr": True}
        return None, {"ocr_required": True}

    if kind in ("audio", "video"):
        return None, {"transcription_required": True}

    return None, {"unsupported": True}


def _chunk(text: str) -> list[str]:
    """Split on paragraph boundaries, with overlap so a sentence spanning a
    boundary is still retrievable from one chunk."""
    if not text:
        return []
    from ..settings import tunables
    chunk_chars = tunables.get("assets.chunk_chars")
    overlap = tunables.get("assets.chunk_overlap")
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 2 <= chunk_chars:
            current = f"{current}\n\n{para}" if current else para
            continue
        if current:
            chunks.append(current)
        if len(para) <= chunk_chars:
            current = para
            continue
        # A single paragraph longer than a chunk is cut on a stride, keeping
        # an overlap so nothing falls between two cuts.
        step = chunk_chars - overlap
        for i in range(0, len(para), step):
            piece = para[i:i + chunk_chars]
            if piece:
                chunks.append(piece)
        current = ""
    if current:
        chunks.append(current)
    return chunks


def _run_ingest(sched, job: dict) -> None:
    """`asset.ingest` — hash → store → extract → chunk → ready."""
    payload = json.loads(job["payload"])
    asset_id = payload["asset_id"]
    conversation_id = payload.get("conversation_id")

    row = db.connect().execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
    if row is None:
        sched._finish(job["id"], "failed", error=f"asset {asset_id} vanished")
        return

    # The turn goes with it. The client files `asset.ready` under the turn it
    # names and drops an event that names none — so a PDF a tool had just made
    # showed nowhere, not on the reply and not in Files, until the chat was
    # reopened and history carried it.
    scope = ({"conversation_id": conversation_id, "turn_id": payload.get("turn_id")}
             if conversation_id else {"scope": "ambient"})
    bus.emit("job.started", {"job_id": job["id"], "kind": "asset.ingest",
                             "label": f"Reading {row['original_name']}"}, **scope)

    try:
        result = _ingest(row, asset_id, conversation_id, scope)
    except Exception as exc:  # noqa: BLE001 — whatever broke, the file must not stay `ingesting`
        log.exception("couldn't read asset %s", asset_id)
        fail_asset(asset_id, f"{type(exc).__name__}: {exc}", conversation_id)
        sched._finish(job["id"], "failed", error=f"{type(exc).__name__}: {exc}")
        return
    sched._finish(job["id"], "completed", result=result)
    if result["goes_on"]:
        # A long scan stops after a minute and a half, so that a message doesn't wait for it. The rest comes now.
        threading.Thread(target=read_old_scans, name="old-scans", daemon=True).start()


def _ingest(row, asset_id: str, conversation_id: str | None, scope: dict, scan_seconds: "float | None" = None) -> dict:

    text, meta = _extract_text(Path(row["path"]), row["kind"], *([scan_seconds] if scan_seconds else []))
    if (shown := pictures.count(row["path"], row["original_name"])) is not None:
        # Its words are all a model gets of a document: so that it knows there is more. A scanned page is no picture in it,
        # or a new document made from a scan would be sent back for having lost them.
        meta["pictures"] = max(0, shown - meta.get("scan_pictures", 0))
    chunks = _chunk(text or "")

    with db.tx() as c:
        c.execute("DELETE FROM asset_chunks WHERE asset_id=?", (asset_id,))       # of the pages read the first time
        for ordinal, chunk in enumerate(chunks):
            c.execute(
                "INSERT INTO asset_chunks (id,asset_id,ordinal,text) VALUES (?,?,?,?)",
                (new_id("chunk"), asset_id, ordinal, chunk),
            )
        c.execute(
            "UPDATE assets SET status='ready', extracted_text=?, page_count=?, metadata=?, ingested_at=?"
            " WHERE id=?",
            (text, meta.get("page_count"), json.dumps(meta), now_ms(), asset_id),
        )

    # Index it into the knowledge graph, so the next turn reaches this document
    # through citations rather than by pasting it whole into the prompt. Done
    # here rather than on first use because the whole premise is that the graph
    # exists BEFORE the question — building it lazily would put a tree-sitter
    # parse on the latency path of the reply.
    #
    # Best effort, and deliberately quiet: an asset that fails to index is still
    # a perfectly good asset, and the context service falls back to its text.
    try:
        from ..knowledge import importer as knowledge_importer
        from ..knowledge import service as knowledge_service

        if text and knowledge_importer.available():
            knowledge_service.request_build(
                Path(row["path"]),
                scope=knowledge_service.scope_for_asset(asset_id),
                conversation_id=conversation_id,
                asset_id=asset_id,
            )
    except Exception as exc:  # pragma: no cover - never block ingestion
        print(f"assets: graph indexing skipped for {asset_id}: {exc}")

    # `ready` with no text is a real, useful state: the asset exists, its bytes
    # are stored, and the metadata says why there is no text yet.
    bus.emit("asset.ready", {
        "asset_id": asset_id, "kind": row["kind"], "name": row["original_name"],
        "chars": len(text or ""), "chunks": len(chunks),
        "ocr_required": bool(meta.get("ocr_required")),
    }, **scope)
    return {"chars": len(text or ""), "chunks": len(chunks), "unread": meta.get("unread", 0), "goes_on": "unread" in meta and "ocr" in meta}


def reprocess_unsupported() -> dict:
    """Re-run extraction for assets stored before Office document support
    existed.

    A one-time catch-up, not something a normal upload ever needs. Every
    `.pptx`/`.docx`/`.xlsx` uploaded before the extraction branches above
    existed was stamped `kind='other'` at upload time — `kind_for()`
    hadn't been taught the extension yet — and stayed that way forever:
    the schema migration that widened `assets.kind`'s CHECK constraint
    only makes room for NEW uploads to be classified correctly, it cannot
    reach back and reclassify a row that was already written with the old
    answer. Measured against the real database: 18 `.pptx` files sitting
    at `extracted_text: NULL` with no path back to being read, unless
    something explicitly asks `kind_for()` again for their filename and
    re-extracts.

    Only touches a row that `kind_for(original_name)` now classifies
    differently AND that reclassification actually yields text —
    `kind_for()` alone is not enough of a test: `.zip` was always
    `kind='archive'` rather than `'other'`, and `_extract_text()` has no
    branch for "archive" either, so re-running it would have "corrected"
    the stored kind while extracting nothing, and reported the row as
    fixed when it was not. A row whose new kind cannot extract anything
    is left exactly as it was — still `kind='other'`, still honestly
    unread — so a second run does not think there is nothing left to do.
    Applying the same reasoning to an already-successfully-reprocessed row
    (its stored `kind` is no longer `'other'`) is what makes this safe to
    call more than once.
    """
    rows = db.connect().execute("SELECT * FROM assets WHERE kind='other'").fetchall()
    done: list[dict] = []
    for row in rows:
        new_kind = kind_for(row["original_name"])
        if new_kind == row["kind"]:
            continue
        path = Path(row["path"])
        if not path.is_file():
            continue  # the bytes are gone; nothing here can be redone

        text, meta = _extract_text(path, new_kind)
        if not text:
            continue  # the new kind classifies differently but still cannot be read

        chunks = _chunk(text)
        with db.tx() as c:
            c.execute("DELETE FROM asset_chunks WHERE asset_id=?", (row["id"],))
            for ordinal, chunk in enumerate(chunks):
                c.execute(
                    "INSERT INTO asset_chunks (id,asset_id,ordinal,text) VALUES (?,?,?,?)",
                    (new_id("chunk"), row["id"], ordinal, chunk),
                )
            c.execute(
                "UPDATE assets SET kind=?, extracted_text=?, metadata=?, ingested_at=?"
                " WHERE id=?",
                (new_kind, text, json.dumps(meta), now_ms(), row["id"]),
            )

        # Same best-effort, deliberately quiet indexing _run_ingest() does for
        # a fresh upload — a reprocessed asset should not read to the model
        # as a second-class citizen of one that was uploaded after this fix.
        try:
            from ..knowledge import importer as knowledge_importer
            from ..knowledge import service as knowledge_service

            if knowledge_importer.available():
                knowledge_service.request_build(
                    path, scope=knowledge_service.scope_for_asset(row["id"]),
                    conversation_id=None, asset_id=row["id"],
                )
        except Exception:  # pragma: no cover - never block reprocessing
            pass

        done.append({"id": row["id"], "original_name": row["original_name"], "kind": new_kind})
    return {"reprocessed": len(done), "assets": done}


def fail_asset(asset_id: str, reason: str, conversation_id: str | None = None) -> None:
    """The file can't be read. Final: nothing retries it, and every reply
    waiting on it fails at once naming it (scheduler._await_assets). The row
    and the event change together, so a client never sees one without the other."""
    scope = {"conversation_id": conversation_id} if conversation_id else {"scope": "ambient"}
    with db.tx() as c:
        row = c.execute("SELECT original_name FROM assets WHERE id=?", (asset_id,)).fetchone()
        c.execute("UPDATE assets SET status='failed', metadata=? WHERE id=?",
                  (json.dumps({"error": reason}), asset_id))
        pending = bus.emit("asset.failed", {"asset_id": asset_id, "reason": reason,
                                            "name": row["original_name"] if row else None},
                           **scope, conn=c)
    bus.deferred_fanout([pending])


def failed_for_turn(turn_id: str) -> list[dict]:
    """Files a turn references that can never be read: {name, reason}."""
    rows = db.connect().execute(
        "SELECT a.original_name, a.metadata FROM assets a JOIN turn_assets ta ON ta.asset_id = a.id"
        " WHERE ta.turn_id=? AND a.status = 'failed'",
        (turn_id,),
    ).fetchall()
    out = []
    for r in rows:
        try:
            reason = (json.loads(r["metadata"] or "{}") or {}).get("error")
        except ValueError:
            reason = None
        out.append({"name": r["original_name"], "reason": reason or "it couldn't be read"})
    return out


def sweep_on_boot() -> int:
    """Fail files left `ingesting` that no job will finish (its job ended, or
    never got queued). Run after db.sweep_on_boot(), which requeues the
    interrupted ingest jobs that CAN still finish them."""
    with db.tx() as c:
        orphans = c.execute(
            "SELECT id FROM assets a WHERE status='ingesting' AND NOT EXISTS ("
            "  SELECT 1 FROM jobs j WHERE j.kind='asset.ingest'"
            "   AND j.status IN ('queued','running')"
            "   AND json_extract(j.payload, '$.asset_id') = a.id)"
        ).fetchall()
    for r in orphans:
        fail_asset(r["id"], "Primnox stopped before it finished reading this file. Attach it again.")
    return len(orphans)


# As much as a book of a thousand pages takes, for one that nobody waits for.
OLD_SCAN_SECONDS = 1200.0
_reading_old = threading.Lock()


def read_old_scans() -> int:
    """Read the scans that came in before Primnox could (2026-12-30) or while the reader didn't work, and the rest of those that
    were too long: attaching one again finds the file that is here already, and it would have stayed as it is for good. One after
    the other, and not as jobs: a shelf of them would hold every worker, and a message would wait."""
    if not ocr.available() or not _reading_old.acquire(blocking=False):
        return 0
    try:
        return sum(_read_old_scan(r) for r in db.connect().execute(
            "SELECT * FROM assets WHERE kind='pdf' AND status='ready' AND metadata IS NOT NULL ORDER BY created_at DESC").fetchall())
    finally:
        _reading_old.release()


def _read_old_scan(r) -> bool:
    meta = json.loads(r["metadata"])
    waits = meta.get("unread") or (meta.get("ocr_required") and meta.get("scan") != "looked")
    if not waits or meta.get("looked_long"):
        return False
    try:
        done = _ingest(r, r["id"], None, {"scope": "ambient"}, OLD_SCAN_SECONDS)
        now = (get(r["id"]) or {}).get("metadata") or {}
        with db.tx() as c:
            if now.get("ocr") or now.get("scan") == "looked":       # the reader works: what it couldn't read now, it can't
                c.execute("UPDATE assets SET metadata=json_set(metadata, '$.looked_long', 1) WHERE id=?", (r["id"],))
            if done["chars"]:                   # a course had put down that its pages say nothing
                c.execute("DELETE FROM study_source_pages WHERE asset_id = ?", (r["id"],))
        return bool(done["chars"]) and done["unread"] < (meta.get("unread") or 1)
    except Exception:  # noqa: BLE001 - one that breaks, or was deleted meanwhile, leaves the others
        log.warning("couldn't read the old scan %s", r["id"], exc_info=True)
        return False


# ── Reads ────────────────────────────────────────────────────────────────────
def get(asset_id: str) -> dict | None:
    row = db.connect().execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["metadata"] = json.loads(d["metadata"]) if d["metadata"] else {}
    return d


def for_turn(turn_id: str) -> list[dict]:
    rows = db.connect().execute(
        "SELECT a.* FROM assets a JOIN turn_assets ta ON ta.asset_id = a.id"
        " WHERE ta.turn_id=? ORDER BY a.created_at",
        (turn_id,),
    )
    return [dict(r) for r in rows]


def pending_for_turn(turn_id: str) -> list[str]:
    """Assets a turn references that are not `ready` yet (§2.6).

    A turn must wait on these or fail explicitly. Proceeding with empty content
    is prohibited.
    """
    rows = db.connect().execute(
        "SELECT a.id FROM assets a JOIN turn_assets ta ON ta.asset_id = a.id"
        " WHERE ta.turn_id=? AND a.status = 'ingesting'",
        (turn_id,),
    )
    return [r["id"] for r in rows]


def delete(asset_id: str) -> bool:
    """Remove an asset that was uploaded but never sent.

    Only the un-sent case: `attach()` writes a `turn_assets` row when a
    message is actually submitted, and content addressing means there is
    exactly one row per unique sha256 (a second upload of the same bytes
    returns the existing id, per the module docstring) — so "no turn_assets
    row" is an honest, cheap check for "nothing depends on this asset yet",
    not an approximation of it.

    Attach a message to it before this runs and it stops being deletable —
    intentional: a turn that referenced an asset needs it to keep meaning
    what it meant when it was sent. A Study course's material is kept the
    same way, since its lessons quote it. Returns False rather than raising, so a
    UI's "remove attachment" action can call this best-effort without a
    turn's history becoming reason to show the user an error over a chip
    they were just trying to clear.

    Composer state (what's pending in a browser tab that has not sent yet)
    is not visible here — two tabs could theoretically upload the identical
    file at once, one removes before the other sends, and this would delete
    out from under the second. Narrow and accepted: this is a single-user
    desktop app, not a shared multi-tenant one, and the alternative is a
    certain, permanent leak on every ordinary "wrong file, remove it" click.
    """
    row = db.connect().execute(
        "SELECT path FROM assets WHERE id=?", (asset_id,)).fetchone()
    if row is None:
        return False
    referenced = db.connect().execute(
        "SELECT 1 FROM turn_assets WHERE asset_id=? UNION ALL"
        " SELECT 1 FROM study_course_sources WHERE asset_id=? LIMIT 1", (asset_id, asset_id)).fetchone()
    if referenced is not None:
        return False
    with db.wiping(), db.tx() as c:
        c.execute("DELETE FROM asset_chunks WHERE asset_id=?", (asset_id,))
        c.execute("DELETE FROM assets WHERE id=?", (asset_id,))
    try:
        Path(row["path"]).unlink(missing_ok=True)
    except OSError:
        pass  # DB row is gone either way; a stray file on disk is the safe side to fail on
    return True


# A long tool result, kept for the model to read back ("web_search-output.txt"). The Library leaves these out, by the
# same name (frontend lib/crs.ts `isScratch`).
_SCRATCH = re.compile(r"[a-z0-9_]+-output\.txt")


def scratch_of(conversation_id: str) -> list[str]:
    return [r["id"] for r in db.connect().execute(
        "SELECT DISTINCT a.id, a.original_name FROM assets a JOIN turn_assets ta ON ta.asset_id = a.id"
        "  JOIN turns t ON t.id = ta.turn_id WHERE t.conversation_id = ? AND a.source = 'tool_output'",
        (conversation_id,)) if _SCRATCH.fullmatch(r["original_name"] or "")]


def drop_scratch(ids: "list[str]") -> int:
    """These go with the last chat that used them. Until 2026-12-24 they outlived it, where nobody could see them."""
    return sum(delete(i) for i in ids)


def drop_left_scratch() -> int:
    """The ones whose chat is gone already, or was incognito. Ten minutes old at least: a new one is filed under its
    turn a moment after it is written."""
    return drop_scratch([r["id"] for r in db.connect().execute(
        "SELECT id, original_name FROM assets a WHERE source = 'tool_output' AND created_at < ?"
        "   AND NOT EXISTS (SELECT 1 FROM turn_assets ta WHERE ta.asset_id = a.id)",
        (now_ms() - 600_000,)).fetchall() if _SCRATCH.fullmatch(r["original_name"] or "")])


def list_assets(limit: int = 5000) -> list[dict]:
    # Two hundred, once: the Files screen and Search could not reach anything older, and said nothing of it.
    # Seven short columns each, so five thousand are about a megabyte.
    rows = db.connect().execute(
        "SELECT id,kind,source,original_name,bytes,status,created_at FROM assets a"
        # One row per file: its older versions are in its history, not beside it.
        " WHERE NOT EXISTS (SELECT 1 FROM asset_versions v WHERE v.asset_id = a.id)"
        "    OR EXISTS (SELECT 1 FROM asset_versions v WHERE v.asset_id = a.id AND v.version ="
        "               (SELECT MAX(version) FROM asset_versions w WHERE w.lineage_id = v.lineage_id))"
        " ORDER BY created_at DESC LIMIT ?", (limit,),
    )
    return [dict(r) for r in rows]


def search(query: str, limit: int = 8) -> list[dict]:
    """Substring search over chunks.

    Deliberately not embeddings yet: the retrieval interface is what the rest
    of the system depends on, and it should not change when the ranking behind
    it is upgraded. `asset_embeddings` exists for that upgrade.
    """
    if not query.strip():
        return []
    like = f"%{query.strip()}%"
    # The NAME counts too. Measured 2026-11-24 (RV-010): "search my saved files
    # for that pdf" searched for "dummy.pdf", which is the file's name and not
    # in its text, and came back empty for a PDF downloaded one turn earlier.
    # A name match comes first, as its opening chunk.
    rows = db.connect().execute(
        "SELECT c.asset_id, c.ordinal, c.text, a.original_name"
        "  FROM asset_chunks c JOIN assets a ON a.id = c.asset_id"
        " WHERE (c.text LIKE ? OR (a.original_name LIKE ? AND c.ordinal = 0)) AND a.status='ready'"
        " ORDER BY (a.original_name LIKE ?) DESC, c.asset_id, c.ordinal LIMIT ?",
        (like, like, like, limit),
    )
    found = [dict(r) for r in rows]
    # A file still being read has no chunks yet, so it matched nothing and was
    # reported as not there at all. Say it is there, and not ready.
    pending = db.connect().execute(
        "SELECT id, original_name, status FROM assets WHERE original_name LIKE ? AND status != 'ready'"
        " ORDER BY created_at DESC LIMIT ?", (like, limit)).fetchall()
    for r in pending:
        found.append({"asset_id": r["id"], "ordinal": 0, "original_name": r["original_name"],
                      "text": f"(this file is saved but its text is not ready yet: status {r['status']}; "
                              "try read_asset on it in a moment)"})
    return found[:limit]


def find(q: str, limit: int = 20) -> list[dict]:
    """Library files whose name and text have every word of `q` (chat/words.py), for the search box.
    `search` above is the model's, by passage. A changed file is found once, in its newest version."""
    from ..chat import words
    from ..chat.turns import snippet

    wanted, whole = words.terms(q), words.phrase(q)
    if not wanted:
        return []
    said = " AND ".join(words.says("(a.original_name || ' ' || COALESCE(a.extracted_text, ''))", t) for t in wanted)
    rows = db.connect().execute(
        "SELECT a.id, a.original_name, a.kind, a.created_at, a.extracted_text FROM assets a"
        f" WHERE {said} AND NOT EXISTS (SELECT 1 FROM asset_versions v JOIN asset_versions n"
        "   ON n.lineage_id = v.lineage_id AND n.version > v.version WHERE v.asset_id = a.id)"
        " ORDER BY a.created_at DESC", [words.like(t) for t in wanted]).fetchall()
    rows.sort(key=lambda r: not words.has_all(f"{r['original_name']} {r['extracted_text'] or ''}", [whole]))
    return [{"id": r["id"], "name": r["original_name"], "kind": r["kind"], "created_at": r["created_at"],
             "snippet": snippet(*words.best_line([r["extracted_text"] or ""], q))} for r in rows[:limit]]


# Same vocabulary knowledge/graph.py's own _STOPWORDS uses, replicated here
# rather than imported — that name is a private helper of a different
# module's fallback path, and cognition/conflict.py's own docstring already
# gives the reason this codebase keeps doing that rather than reaching
# across a module boundary for it: "what's ported here is the judgement,
# not the schema".
_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "this", "that", "these", "those", "here", "there",
    "for", "with", "from", "into", "onto", "about", "over", "under",
    "and", "or", "but", "not", "no", "nor",
    "have", "has", "had", "do", "does", "did",
    "will", "would", "can", "could", "should", "shall", "may", "might", "must",
    "you", "your", "yours", "me", "my", "mine", "we", "our", "ours",
    "it", "its", "they", "their", "them", "he", "him", "his", "she", "her",
    "what", "which", "who", "whom", "whose", "when", "where", "why", "how",
    "please", "just", "some", "any", "all", "each", "every", "other",
}

# A generic word about DOCUMENT STRUCTURE, not about what a document
# actually says. "slide" is the one that was measured causing a real,
# live wrong answer: `_extract_text()`'s own "--- Slide N ---" headers
# (this module's own formatting, not user content) put the word in EVERY
# .pptx chunk regardless of topic, so a query merely mentioning "the slide
# deck" matched every attached deck equally and let an unrelated file's
# chunks crowd the relevant one out of the token budget. The rest of this
# set is the same failure mode pre-empted rather than waited for — "file",
# "document", "read" are exactly as generic across an asset library as
# "slide" turned out to be across one conversation's decks.
_STRUCTURAL_WORDS = {
    "slide", "slides", "deck", "decks", "page", "pages",
    # A deck's speaker notes come under "### Notes:" on every slide that has them.
    "notes",
    "file", "files", "document", "documents", "attachment", "attachments",
    "attached", "upload", "uploaded", "read", "say", "says", "said",
    "tell", "show", "presentation", "pptx", "docx", "xlsx",
}


def _significant_terms(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words
            if len(w) > 2 and w not in _STOPWORDS and w not in _STRUCTURAL_WORDS]


def search_conversation(conversation_id: str, query: str, limit: int = 8) -> list[dict]:
    """Substring search over chunks, scoped to assets attached somewhere in
    THIS conversation.

    The missing half of `search()`'s own "boring first implementation": a
    file attached three turns ago has no way back into a later turn's
    context otherwise. `knowledge_service.request_build()` was the intended
    fallback for that and has never worked for any document — graphify is a
    source-code AST parser (tree-sitter across ~25 languages), not a prose
    indexer, so asking it to index a slide deck's text was always going to
    produce zero graph nodes regardless of extraction working correctly.
    Measured against the real database: 0 of 33 asset indexing jobs, across
    its entire history, ever produced a single node. Re-attaching the same
    file to a new turn was the only path that ever worked.

    Scoped to this conversation on purpose, unlike `search()` — an unscoped
    match risks the exact failure this whole architecture pass started
    from: a word from one document surfacing in an unrelated conversation.
    A file the user attached HERE is fair game; one attached in a different
    chat is not, no matter how well the words match. The join reaches
    `turn_assets` -> `turns` rather than a denormalised `conversation_id`
    on `asset_chunks` — the same conversation-scoping information already
    exists through the tables that record what was actually attached where,
    so nothing new needs to be kept in sync.

    `query` is filtered to its significant terms rather than searched as one
    literal substring or one arbitrary word: a whole sentence is almost
    never a verbatim substring of its own answer (that would make every
    real question return nothing), and a single unfiltered word is the
    exact shape of the original bug this session traces back to — "files"
    alone matched 48 nodes of Primnox's own source before the equivalent
    fix in knowledge/graph.py existed. A chunk matching ANY significant term
    is returned; the relevance gate downstream still gets the final say.

    Results are RANKED by how many distinct terms actually matched — not
    returned in whatever order SQLite happens to produce them. Measured
    live: asked about "CO3_DT_Entropy... Gini Index" in a conversation with
    nine attached decks, an unrelated one ("CO2 - Session 5") matched too
    (both mention slide/deck structure — see `_STRUCTURAL_WORDS` above) and
    its chunks, appearing first in id order, filled the whole token budget
    before the actually-relevant deck's chunks were ever reached. A file
    whose OWN NAME contains a query term is boosted further — a deck
    literally named after the topic asked about is strong, cheap evidence
    of relevance no chunk-text match alone captures.
    """
    terms = _significant_terms(query)
    if not terms:
        return []
    conditions = " OR ".join(["c.text LIKE ?"] * len(terms))
    params = [f"%{t}%" for t in terms]
    # A wider candidate pool than `limit` — ranking needs something to rank.
    # Bounded (not everything matching) for the same reason knowledge/
    # graph.py's own fallback caps its seed count: a query that happens to
    # match hundreds of chunks should still cost a fixed amount of work.
    candidate_cap = max(limit * 10, 50)
    rows = db.connect().execute(
        "SELECT DISTINCT c.asset_id, c.ordinal, c.text, a.original_name"
        "  FROM asset_chunks c"
        "  JOIN assets a ON a.id = c.asset_id"
        "  JOIN turn_assets ta ON ta.asset_id = c.asset_id"
        "  JOIN turns t ON t.id = ta.turn_id"
        f" WHERE t.conversation_id = ? AND a.status='ready' AND ({conditions})"
        " ORDER BY c.asset_id, c.ordinal LIMIT ?",
        [conversation_id, *params, candidate_cap],
    ).fetchall()

    def _score(row) -> int:
        text = row["text"].lower()
        name = row["original_name"].lower()
        return sum(2 if t in name else 1 for t in terms if t in text)

    ranked = sorted((dict(r) for r in rows), key=_score, reverse=True)
    return ranked[:limit]


scheduler.register("asset.ingest", _run_ingest)
