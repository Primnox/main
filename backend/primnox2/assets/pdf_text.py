"""A PDF's text, page by page, up to a limit.

A PDF lists its pages, and may list one page any number of times. Measured 2026-12-28 with a 350 KB file that
listed one page 60,000 times: its text would have been 480 MB, and the reader was still at it after 100 seconds. Such
a file arrives by mail like any other, so reading stops at far more text than a file of its size can hold, at more than
any book has, or at a time only a file made for it takes. What was read until then is kept, and whoever asked is told
how far it got.

pypdf stops a single page that unpacks to too much by itself.
"""
from __future__ import annotations

import io
import time
from pathlib import Path

# A 3,000-page textbook has about 9 million characters.
MAX_CHARS = 20_000_000
# Real text packs to a third or a fifth of its size, and a PDF holds more than its text.
MAX_RATIO, SUSPECT = 20, 1_000_000
# The 5,000 pages of a processor's manual take two to three minutes.
MAX_SECONDS = 300.0


def read(source: "bytes | str | Path") -> tuple[list[str], int]:
    """The text of each page read, in order, and how many pages the file has."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(source) if isinstance(source, bytes) else str(source))
    size = len(source) if isinstance(source, bytes) else Path(source).stat().st_size
    most = min(MAX_CHARS, max(SUSPECT, MAX_RATIO * size))
    total, texts, chars, ends = len(reader.pages), [], 0, time.monotonic() + MAX_SECONDS
    for page in reader.pages:
        if chars > most or time.monotonic() > ends:
            break
        texts.append(page.extract_text() or "")
        chars += len(texts[-1])
    return texts, total


def cut_note(read_pages: int, total: int) -> str:
    """Said in the text itself, so that a model doesn't take the first part for all of it."""
    return "" if read_pages >= total else (f"[Primnox read the first {read_pages:,} of this PDF's {total:,} pages and stopped there, "
                                           "because it holds far more text than a document of its size should.]")
