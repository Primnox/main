"""A PDF's text, page by page, up to a limit.

A PDF lists its pages, and may list one page any number of times. Measured 2026-12-28 with a 350 KB file that
listed one page 60,000 times: its text would have been 480 MB, and the reader was still at it after 100 seconds. Such
a file arrives by mail like any other, so reading stops at far more text than a file of its size can hold, at more than
any book has, or at a time only a file made for it takes. What was read until then is kept, and whoever asked is told
how far it got.

pypdf stops a single page that unpacks to too much by itself.

A scanned page has no text, only a picture. Until 2026-12-30 a scan reached the model as "needs OCR", while the words in a
photo were read (assets/ocr.py). Now such a page is read the same way, on this computer, and the text says which pages were,
because a letter or a figure read from a picture can be wrong.
"""
from __future__ import annotations

import io
import logging
import time
from pathlib import Path
from typing import NamedTuple

from . import ocr, pictures

log = logging.getLogger("primnox2.assets.pdf_text")

# A 3,000-page textbook has about 9 million characters.
MAX_CHARS = 20_000_000
# Real text packs to a third or a fifth of its size, and a PDF holds more than its text.
MAX_RATIO, SUSPECT = 20, 1_000_000
# The 5,000 pages of a processor's manual take two to three minutes.
MAX_SECONDS = 300.0
# For scanned pages. A message waits two minutes for its file (kernel/scheduler.py ASSET_WAIT_S), then it fails: better the
# pages read by then, and a word about the rest.
SCAN_SECONDS = 90.0
# A scanning app writes its name on each page, and that is all the text the page has.
FEW_LETTERS = 40


class Read(NamedTuple):
    pages: list[str]            # the text of each page read, in order
    total: int                  # how many pages the file has
    scanned: list[int] = []     # the numbers of those read from a picture of the page
    unread: list[int] = []      # and of those that are a picture whose words weren't read
    shown: int = 0              # the pictures on scanned pages: the page itself, not a picture in the document

    def notes(self) -> list[str]:
        """Said in the text itself: a model takes the first part for all of it, and a misread figure for a sure one."""
        return [note for note in (cut_note(len(self.pages), self.total), self._scan_note(), self._unread_note()) if note]

    def _scan_note(self) -> str:
        return self.scanned and (f"[Scanned: Primnox read {_named(self.scanned, self.total)} from pictures of the pages, on this computer. "
                                 "A letter or a figure can be wrong, so say so where one matters.]")

    def _unread_note(self) -> str:
        return self.unread and (f"[Not read: {_named(self.unread, self.total)}, which {'is' if len(self.unread) == 1 else 'are'} "
                                "a picture with no text. Tell the person if it matters, and don't guess what words are there.]")


def read(source: "bytes | str | Path", scans: bool = False) -> Read:
    """A PDF's text. `scans`: read scanned pages as well, which takes about as long as it takes to look at them. Only a file on
    the disk: Windows would need a copy of any other, and an incognito chat writes none."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(source) if isinstance(source, bytes) else str(source))
    size = len(source) if isinstance(source, bytes) else Path(source).stat().st_size
    most = min(MAX_CHARS, max(SUSPECT, MAX_RATIO * size))
    total, texts, chars, ends = len(reader.pages), [], 0, time.monotonic() + MAX_SECONDS
    bare: dict[int, int] = {}       # pages with next to no text, and how many pictures each shows
    for page in reader.pages:
        if chars > most or time.monotonic() > ends:
            break
        texts.append(page.extract_text() or "")
        chars += len(texts[-1])
        if scans and _letters(texts[-1]) < FEW_LETTERS and (shows := _shows(page, ends)):
            bare[len(texts) - 1] = shows
    if not bare or isinstance(source, bytes):
        return Read(texts, total)
    return _with_scans(Path(source), texts, total, bare)


def _with_scans(path: Path, texts: list[str], total: int, bare: "dict[int, int]") -> Read:
    seen = ocr.read_pages(path, list(bare), SCAN_SECONDS)
    scanned, unread, shown = [], [], 0
    for n, shows in bare.items():
        had, found = _letters(texts[n]), _letters(seen.get(n, ""))
        # What the page says as text is right to the letter. A title over a photo stays as it is, unless the picture says more.
        if found > had + FEW_LETTERS / 2 or (found and not had):
            texts[n] = seen[n]
            scanned.append(n + 1)
            shown += 0 if had else shows
        elif n not in seen and not had:
            unread.append(n + 1)
    return Read(texts, total, scanned, unread, shown)


def _letters(text: str) -> int:
    return sum(ch.isalnum() for ch in text)


def _shows(page, ends: float) -> int:
    try:
        return pictures.on_page(page, ends)
    except Exception:  # noqa: BLE001 - its text could be read, so the file is no loss for a picture that can't
        log.debug("couldn't look at a page's pictures", exc_info=True)
        return 0


def _named(numbers: list[int], total: int) -> str:
    """"pages 1-4 and 9", or "all 12 pages"."""
    if len(numbers) == total:
        return "its one page" if total == 1 else f"all {total:,} pages"
    runs: list[list[int]] = []
    for n in numbers:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    said = [str(a) if a == b else f"{a}-{b}" for a, b in runs]
    if len(said) > 12:
        said = said[:12] + [f"{len(said) - 12} more places"]
    return ("page " if len(numbers) == 1 else "pages ") + (", ".join(said[:-1]) + " and " + said[-1] if said[1:] else said[0])


def cut_note(read_pages: int, total: int) -> str:
    """Said in the text itself, so that a model doesn't take the first part for all of it."""
    return "" if read_pages >= total else (f"[Primnox read the first {read_pages:,} of this PDF's {total:,} pages and stopped there, "
                                           "because it holds far more text than a document of its size should.]")
