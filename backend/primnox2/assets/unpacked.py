"""How much an Office file is once it is unpacked, asked before anything opens it.

A .docx, .xlsx or .pptx is a zip, and a zip can hold a thousand times its own size. Measured 2026-12-22 with
2 MB files made for it: the Word one took more than 4.8 GB of memory before it failed, and the workbook was
still being read six minutes later. Files like that arrive by mail, so opening one must cost nothing.

What a zip says about its sizes is its maker's word, so parts are counted as they come out, a piece at a
time. An ordinary 100 MB deck of photographs adds a third of a second.
"""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path

MB = 1024 * 1024
# Word files and decks are built whole in memory, about eight times the size of their XML. A 1,000-page
# document has 20 to 50 MB of it.
MAX_XML = 100 * MB
# A workbook is read row by row, so a million rows by ten columns, about 500 MB, may be.
MAX_SHEET_XML = 600 * MB
MAX_ALL = 1024 * MB
# Past this size, real parts shrink 5 to 20 times and one written to be a bomb about 1,000.
SUSPECT, MAX_RATIO = 30 * MB, 250
# Deflate's own limit: one byte can't become more than this many.
_MOST = 1032


class TooLarge(ValueError):
    """Its text is a sentence for the person."""


def _size(z: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> int:
    """What comes out of one part, counted up to `limit`."""
    if info.compress_type == zipfile.ZIP_STORED:
        return info.compress_size
    if info.compress_type == zipfile.ZIP_DEFLATED and info.compress_size * _MOST <= MB:
        return info.file_size if info.file_size <= MB else MB
    probe = copy.copy(info)
    probe.file_size = 1 << 62       # or the reader stops where the zip says to, and never sees the rest
    size = 0
    with z.open(probe) as part:
        while piece := part.read(MB):
            size += len(piece)
            if size > limit:
                break
    return size


def check(source: bytes | str | Path, *, sheets: bool = False) -> int:
    """Raise TooLarge for a file that unpacks to far more than it should. Returns the size of its XML."""
    with zipfile.ZipFile(io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source) as z:
        xml = total = 0
        most_xml = MAX_SHEET_XML if sheets else MAX_XML
        for info in z.infolist():
            is_xml = info.filename.lower().endswith((".xml", ".rels", ".vml"))
            left = min(MAX_ALL - total, most_xml - xml) if is_xml else MAX_ALL - total
            size = _size(z, info, left)
            total += size
            xml += size if is_xml else 0
            if size > left or (size > SUSPECT and size > MAX_RATIO * max(info.compress_size, 1)):
                raise TooLarge("It unpacks to far more than a file of its size should, so Primnox left it closed. "
                               "If you trust it, open it in its own app and save a copy, then add that.")
        return xml
