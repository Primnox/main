"""Read-only previews of stored assets — one shape per family of format.

Why this is a server concern. The browser renders PDFs and images natively and
needs nothing from us; Word, Excel and PowerPoint it cannot read at all. The
libraries that *can* read them are already installed here — the sandbox writes
these formats with the very same ones — so the alternative is shipping a
second, JavaScript copy of each parser to the client. This is the cheaper half
of the job by a wide margin.

Nothing here can modify an asset. Every function reads bytes and returns a
description of them; there is no write path to reach even by accident.

Every parser is optional. A missing library downgrades one format to
`unsupported`, which the UI renders as "no preview, download it" — never as a
broken page.
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from . import unpacked

# Generous enough for a real document, bounded enough that a pathological file
# cannot hand the client a hundred megabytes of JSON.
MAX_TEXT_CHARS = 200_000
# The viewer draws only the rows on screen, so this is what is sent, not what is drawn.
MAX_ROWS_PER_SHEET = 2_000
MAX_COLS = 60
MAX_BLOCKS = 2_000
MAX_SLIDES = 200
# Formats, widths and charts mean reading a workbook whole. Past this it is read row by row
# without them: 40,000 rows (1 MB) took 4.7 s with its look, and only the first are shown.
MAX_STYLED_BYTES = 1024 * 1024
MAX_STYLED_XML = 40 * 1024 * 1024     # and unpacked: rows that are all alike shrink to almost nothing

TEXTUAL = {".txt", ".md", ".markdown", ".log", ".py", ".js", ".ts", ".tsx", ".jsx",
           ".json", ".html", ".htm", ".css", ".xml", ".yml", ".yaml", ".ini",
           ".toml", ".sql", ".sh", ".bat", ".ps1", ".rst", ".c", ".h", ".cpp",
           ".java", ".rs", ".go", ".rb", ".php"}
TABULAR = {".csv", ".tsv"}
# Renderable in a frame rather than read as source. Kept out of TEXTUAL, which
# still owns `.css`, `.js` and the rest — those are source when you open them,
# whereas a page is a thing to look at.
WEB = {".html", ".htm"}
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico"}
# Played by the browser's own player, which reads the file in ranges.
VIDEOS = {".mp4", ".webm", ".m4v", ".mov"}
AUDIO = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".opus"}


def describe(asset: dict) -> dict:
    """What the client needs to display this asset, and nothing more."""
    name = asset.get("original_name") or ""
    suffix = Path(name).suffix.lower()
    base = {"asset_id": asset.get("id"), "name": name,
            "bytes": asset.get("bytes"), "mime": asset.get("mime")}

    # Handed straight to the browser, which already knows these. Sending the
    # bytes through here would only add a copy.
    if suffix == ".pdf" or (asset.get("mime") or "") == "application/pdf":
        return {**base, "kind": "pdf"}
    if suffix in IMAGES or (asset.get("mime") or "").startswith("image/"):
        return {**base, "kind": "image"}
    if suffix in VIDEOS or (asset.get("mime") or "").startswith("video/"):
        return {**base, "kind": "video"}
    if suffix in AUDIO or (asset.get("mime") or "").startswith("audio/"):
        return {**base, "kind": "audio"}

    path = Path(asset.get("path") or "")
    if not path.is_file():
        return {**base, "kind": "missing"}

    try:
        if suffix in TABULAR:
            # The display name comes from the asset, never from the path: files
            # are stored content-addressed, so `path.stem` is a sha256 and the
            # viewer labelled the sheet with 64 hex characters.
            return {**base, **_delimited(path, "\t" if suffix == ".tsv" else ",",
                                         Path(name).stem)}
        if suffix == ".xlsx" or suffix == ".xlsm":
            return {**base, **_spreadsheet(path)}
        if suffix == ".docx":
            return {**base, **_word(path)}
        if suffix == ".pptx":
            # `_image_blobs` is raw picture bytes, kept out of the payload: it
            # is not JSON-serialisable, and a deck of photographs would be tens
            # of megabytes on a request that only needs to describe the deck.
            # The viewer fetches each picture from /assets/{id}/slide-image/{n}.
            deck = _slides(path)
            deck.pop("_image_blobs", None)
            return {**base, **deck}
        # Before TEXTUAL, which would otherwise catch it. A generated deck is
        # meant to be WATCHED, and `.html` sitting in TEXTUAL meant the
        # `frontend-slides` skill's whole output — an animated 16:9
        # presentation — arrived in the viewer as its own markup. The source is
        # still carried so the viewer can offer it; it is just no longer the
        # only thing on offer.
        if suffix in WEB:
            return {**base, **_web(path, suffix)}
        if suffix in TEXTUAL:
            return {**base, **_text(path, suffix)}
        if suffix in (".db", ".sqlite", ".sqlite3"):
            return {**base, **_sqlite(path)}
    except Exception as exc:
        # A file that cannot be parsed is still a file the user may download.
        # Reporting why beats rendering an empty viewer.
        return {**base, "kind": "unreadable", "error": f"{type(exc).__name__}: {exc}",
                "reason": str(exc) if isinstance(exc, unpacked.TooLarge) else _why(path)}

    return {**base, "kind": "unsupported"}


def _why(path: Path) -> str:
    """Why it will not open, for a person. The library's own words stay in `error`."""
    with path.open("rb") as f:
        if f.read(4) == b"\xd0\xcf\x11\xe0":
            return ("It is password-protected or in an older Office format. Save it without a password "
                    "as .docx, .xlsx or .pptx, then add it again.")
    return "It may be damaged. Download it to open it elsewhere."


# ── text ─────────────────────────────────────────────────────────────────────
def _text(path: Path, suffix: str) -> dict:
    raw = path.read_bytes()[: MAX_TEXT_CHARS * 2]
    text = raw.decode("utf-8", "replace")
    truncated = len(text) > MAX_TEXT_CHARS
    language = {".md": "markdown", ".markdown": "markdown"}.get(
        suffix, suffix.lstrip(".") or "text")
    return {"kind": "text", "language": language,
            "text": text[:MAX_TEXT_CHARS], "truncated": truncated}


# ── html ─────────────────────────────────────────────────────────────────────
def _web(path: Path, suffix: str) -> dict:
    """A page, plus its source.

    Both, because they answer different questions: the frame shows what the deck
    looks like, and the source is how you check what it actually does before
    trusting it. Neither alone is enough for a file a language model wrote.

    The bytes are NOT inlined here — the viewer points a frame at the ordinary
    download URL, so a deck with embedded images streams rather than arriving
    base64'd inside a JSON envelope.
    """
    raw = path.read_bytes()[: MAX_TEXT_CHARS * 2]
    text = raw.decode("utf-8", "replace")
    return {"kind": "web", "language": suffix.lstrip(".") or "html",
            "text": text[:MAX_TEXT_CHARS],
            "truncated": len(text) > MAX_TEXT_CHARS}


# ── csv / tsv ────────────────────────────────────────────────────────────────
def _delimited(path: Path, delimiter: str, display_name: str) -> dict:
    text = path.read_bytes().decode("utf-8", "replace")
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows: list[list[str]] = []
    total = 0
    for row in reader:
        total += 1
        if len(rows) < MAX_ROWS_PER_SHEET:
            rows.append([c for c in row[:MAX_COLS]])
    header, body = (rows[0], rows[1:]) if rows else ([], [])
    return {"kind": "sheets", "sheets": [{
        "name": display_name, "header": header, "rows": body,
        "total_rows": max(total - 1, 0),
        "truncated": total - 1 > len(body),
    }]}


# ── xlsx ─────────────────────────────────────────────────────────────────────
def _spreadsheet(path: Path) -> dict:
    # Handed the bytes, not the path. Assets are stored content-addressed —
    # the file on disk is named after its sha256 and has no extension — and
    # openpyxl decides the format from the filename, so it refuses a perfectly
    # good workbook it cannot see a `.xlsx` on. python-docx and python-pptx
    # sniff the zip instead, which is why only this one needed it.
    #
    # read_only keeps a large workbook from being materialised in full, and
    # data_only asks for the last computed value rather than the formula —
    # a preview should show what the sheet says, not how it says it.
    from .sheet_rows import open_pair, sheet_rows
    data = path.read_bytes()
    grids: list = []
    if len(data) <= MAX_STYLED_BYTES and unpacked.check(data, sheets=True) <= MAX_STYLED_XML:
        from . import office_view
        try:
            grids = office_view.workbook(data, MAX_ROWS_PER_SHEET, MAX_COLS)
        except Exception:
            grids = []      # the plain rows below still show
    wb, formulas = open_pair(data)
    sheets = []
    for n, ws in enumerate(wb.worksheets):
        if n < len(grids) and grids[n] is None:
            continue        # a sheet its author hid
        rows: list[list] = []
        total = 0
        for row in sheet_rows(ws, formulas[ws.title]):
            if row is None or all(v is None for v in row):
                continue
            total += 1
            if len(rows) < MAX_ROWS_PER_SHEET + 1:
                rows.append(["" if v is None else _cell(v) for v in row[:MAX_COLS]])
        header, body = (rows[0], rows[1:]) if rows else ([], [])
        sheets.append({"name": ws.title, "header": header, "rows": body,
                       "total_rows": max(total - 1, 0),
                       "truncated": max(total - 1, 0) > len(body),
                       **({"grid": grids[n]} if n < len(grids) else {})})
    wb.close()
    formulas.close()
    return {"kind": "sheets", "sheets": sheets}


def _cell(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ── docx ─────────────────────────────────────────────────────────────────────
def _word(path: Path) -> dict:
    from . import office_view

    blocks, pictures = office_view.document(path, MAX_BLOCKS)
    return {"kind": "document", "blocks": blocks, "images": len(pictures), **({"cut": True} if len(blocks) >= MAX_BLOCKS else {})}


# ── pptx ─────────────────────────────────────────────────────────────────────
# A deck is a LAYOUT, and the first reader threw the layout away: it collected a
# title and a flat list of lines per slide, so a slide whose whole content was a
# chart and two captions came back as two captions, and a slide that was one
# full-bleed photograph came back empty.
#
# Every shape carries its own box, as a FRACTION of the slide rather than in EMU,
# so the viewer draws into whatever width it has (office_view.py). Pictures are
# referenced by index and fetched separately, so a thirty-slide deck of
# photographs does not arrive as one enormous JSON payload.
def _slides(path: Path) -> dict:
    from . import office_view

    slides, images, width, height = office_view.deck(path, MAX_SLIDES)
    return {"kind": "slides", "slides": slides,
            "aspect": round(width / height, 5) if width and height else 16 / 9,
            "width_pt": round(width, 2) or 960,
            "images": len(images), "_image_blobs": images}


def slide_image(asset_path: Path, ref: int) -> tuple[bytes, str] | None:
    """One picture out of a deck or a Word file, by the index the preview handed out.

    Re-read rather than cached: previews are already re-derived on every open,
    and holding decks of image bytes in memory to save a parse is the wrong
    trade for a viewer someone opens occasionally.
    """
    import zipfile

    from . import office_view
    try:
        with zipfile.ZipFile(asset_path) as z:
            is_word = "word/document.xml" in z.namelist()
        blobs = office_view.document(asset_path, MAX_BLOCKS)[1] if is_word else _slides(asset_path)["_image_blobs"]
    except Exception:
        return None
    if ref < 0 or ref >= len(blobs):
        return None
    entry = blobs[ref]
    return entry["blob"], entry["content_type"]


# ── sqlite ───────────────────────────────────────────────────────────────────
def _sqlite(path: Path) -> dict:
    """Opened read-only through a URI, so previewing a database can never
    write to one — not even a journal file beside it."""
    import sqlite3

    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        sheets = []
        for table in names:
            # `table` comes straight from sqlite_master — i.e. from whatever
            # file the user (or a document they were sent) uploaded, not from
            # our own schema. SQLite has no placeholder syntax for
            # identifiers, only values, so the only safe way to interpolate
            # one is to quote-and-escape it ourselves: a table named
            # `x"; ATTACH DATABASE '...' AS y; --` would otherwise break out
            # of the quoted identifier and run as SQL against this
            # connection. Doubling embedded `"` is the SQL-standard escape
            # for a quoted identifier.
            quoted = table.replace('"', '""')
            cursor = conn.execute(f'SELECT * FROM "{quoted}" LIMIT {MAX_ROWS_PER_SHEET}')
            header = [d[0] for d in cursor.description][:MAX_COLS]
            rows = [["" if v is None else str(v) for v in row[:MAX_COLS]]
                    for row in cursor.fetchall()]
            total = conn.execute(f'SELECT COUNT(*) FROM "{quoted}"').fetchone()[0]
            sheets.append({"name": table, "header": header, "rows": rows,
                           "total_rows": total, "truncated": total > len(rows)})
    finally:
        conn.close()
    return {"kind": "sheets", "sheets": sheets}


def to_json(value) -> str:
    return json.dumps(value, default=str)
