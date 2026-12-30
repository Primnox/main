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
import re
import time
from collections import Counter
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
# A scanned page can have text of its own over the picture: the name of a scanning app, or what a court prints along the top
# ("Case 1:20-cv-01234 Document 12 Filed 03/04/21 Page 3 of 20"). So much of it at most, and most of the page is the picture.
# With no more than a page number, a smaller picture will do.
STAMP_LETTERS, SCAN_COVERS = 200, 0.6
NUMBER_LETTERS, NUMBER_COVERS = 20, 0.25
# What the picture of a page has to say more than the page's own text, and what makes it a page of words, not a photo with a sign.
SAYS_MORE, SAYS_MUCH = 20, 20
_PAINTS = re.compile(rb"(?:^|\s)(?:f\*?|F|[Bb]\*?|S|s|sh|Do|EI)(?=\s|$)")
# What a font without a table of its letters gives: "\x06\x18\x08".
_NO_LETTER = re.compile("[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f\ue000-\uf8ff\ufffd]")


class Read(NamedTuple):
    pages: list[str]            # the text of each page read, in order
    total: int                  # how many pages the file has
    scanned: list[int] = []     # the numbers of those read from a picture of the page
    unread: list[int] = []      # and of those that are a picture whose words weren't read, or that are broken
    looked: bool = False        # whether the reader looked at any page: it can be missing, or fail
    shown: int = 0              # the pictures on scanned pages: the page itself, not a picture in the document
    drawn: bool = False         # whether there is a page without text that has something on it

    def notes(self) -> list[str]:
        """Said in the text itself: a model takes the first part for all of it, and a misread figure for a sure one."""
        return [note for note in (cut_note(len(self.pages), self.total), self._scan_note(), self._unread_note()) if note]

    def _scan_note(self) -> str:
        return self.scanned and (f"[Scanned: Primnox read {_named(self.scanned, self.total)} from pictures of the pages, on this computer. "
                                 "A letter or a figure can be wrong, so say so where one matters.]")

    def _unread_note(self) -> str:
        one = len(self.unread) == 1
        return self.unread and (f"[Not read: {_named(self.unread, self.total)}, which {'is a picture' if one else 'are pictures'}, or can't be read. "
                                f"Only text that lies over {'it' if one else 'them'} is here. Tell the person if it matters, and don't guess "
                                "what else is there, unless you see the page itself.]")


class _Page(NamedTuple):
    """A page whose words are in what is drawn on it."""
    shows: int                  # how many pictures it shows
    unread: bool                # whether to say so when nobody reads it: a line drawn on an empty page is no loss
    behind: "frozenset[int]" = frozenset()      # its large pictures


def read(source: "bytes | str | Path", scans: bool = False, scan_seconds: "float | None" = None) -> Read:
    """A PDF's text. `scans`: read scanned pages as well, which takes about as long as it takes to look at them. Only a file on
    the disk: Windows would need a copy of any other, and an incognito chat writes none."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(source) if isinstance(source, bytes) else str(source))
    size = len(source) if isinstance(source, bytes) else Path(source).stat().st_size
    most = min(MAX_CHARS, max(SUSPECT, MAX_RATIO * size))
    total, texts, chars, ends = len(reader.pages), [], 0, time.monotonic() + MAX_SECONDS
    bare: dict[int, _Page] = {}
    typed: dict[int, str] = {}
    broken = 0
    for n, page in enumerate(reader.pages):
        if chars > most or time.monotonic() > ends:
            break
        raw = ""
        try:
            raw = page.extract_text() or ""
            texts.append(_letters_only(raw))
        except Exception as exc:  # noqa: BLE001 - one page of three hundred made the whole document "damaged" (2026-12-30)
            log.debug("couldn't read page %s", n + 1, exc_info=True)
            texts.append("")
            broken, wrong = broken + 1, exc
            bare[n] = _Page(0, True)
        if said := _filled_in(page):
            typed[n] = said
        chars += len(texts[-1]) + len(said)
        if scans and n not in bare and _letters(texts[-1]) < STAMP_LETTERS and (seen := _is_picture(page, raw, texts[-1], ends)):
            bare[n] = seen
    if broken and broken == len(texts) and not typed:
        raise wrong
    # A picture behind the text of several pages is the design of a slide deck, and none of them a scan.
    uses = Counter(ref for page in bare.values() for ref in page.behind)
    bare = {n: page for n, page in bare.items() if not page.behind or _letters(texts[n]) < NUMBER_LETTERS or any(uses[ref] == 1 for ref in page.behind)}
    seen = {}
    if scans and bare and not isinstance(source, bytes):
        seen = ocr.read_pages(Path(source), list(bare), scan_seconds or SCAN_SECONDS)
    got = _with_scans(texts, total, bare, seen)
    for n, said in typed.items():
        texts[n] = "\n".join(filter(None, (texts[n].strip(), said)))
    return got


def marked(got: Read) -> str:
    """The text with each page under its number, as a deck's slides are. "What is on page 3?" was a guess: the pages came as one
    text (2026-12-30). A page without a word has no number here, and a file of one page needs none."""
    if got.total < 2:
        return "\n\n".join(got.pages).strip()
    return "\n\n".join(f"--- Page {n} ---\n{text.strip()}" for n, text in enumerate(got.pages, 1) if text.strip())


def of_page(path: "str | Path", n: int) -> "tuple[str, int]":
    """The words of one page, and how many pages there are. For a file read before pages were marked."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    total = len(reader.pages)
    if not 0 < n <= total:
        return "", total
    page = reader.pages[n - 1]
    return "\n".join(filter(None, (_letters_only(page.extract_text() or "").strip(), _filled_in(page)))), total


def _with_scans(texts: list[str], total: int, bare: "dict[int, _Page]", seen: "dict[int, str]") -> Read:
    scanned, unread, shown = [], [], 0
    for n, page in bare.items():
        new = _not_there_yet(seen.get(n, ""), texts[n])
        had, found = _letters(texts[n]), _letters(new)
        if found > (SAYS_MORE if had else 0):
            # What the page says as text is right to the letter, so it stays, with the rest under it.
            texts[n] = "\n".join(filter(None, (texts[n].strip(), new)))
            scanned.append(n + 1)
            # A sign in the photo behind a slide's words doesn't make the photo a page.
            shown += page.shows if found >= SAYS_MUCH and found > had else 0
        elif n not in seen and page.unread:
            unread.append(n + 1)
    return Read(texts, total, scanned, unread, bool(seen), shown, any(not _letters(texts[n]) for n in bare))


def _letters(text: str) -> int:
    return sum(ch.isalnum() for ch in text)


def _letters_only(text: str) -> str:
    """A page's text, or nothing where its font doesn't say which letters it draws."""
    # Half of an emoji, which some fonts give, can't be saved: the whole message failed.
    text = text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    if (no := len(_NO_LETTER.findall(text))) and 3 * no > sum(not ch.isspace() for ch in text):
        return ""
    return _NO_LETTER.sub("", text) if no else text


def _not_there_yet(read: str, text: str) -> str:
    """The lines read from the picture of a page that its text doesn't have. A slide's own words came a second time, misread."""
    have = set(re.findall(r"\w+", text.lower()))
    if not have:
        return read

    def there(line: str) -> bool:
        words = re.findall(r"\w+", line.lower())
        return len(words) > 1 and sum(w in have for w in words) >= 0.7 * len(words)
    return "\n".join(line for line in read.splitlines() if not there(line))


_PASSWORD, _HIDDEN = 1 << 13, 2


def _filled_in(page) -> str:
    """What was typed into a form's fields and put on the page as a note. A viewer shows it, but it is no part of the page's text:
    of a filled-in tax form a model got the questions and none of the answers, and wasn't told (2026-12-30)."""
    said = []
    try:
        for note in page.get("/Annots") or ():
            note = note.get_object()
            kind = note.get("/Subtype")
            if int(note.get("/F", 0)) & _HIDDEN:
                continue
            if kind in ("/FreeText", "/Text") and (words := str(note.get("/Contents") or "").strip()):
                said.append(("Written on the page: " if kind == "/FreeText" else "Comment: ") + words)
            elif kind == "/Widget" and (value := _value(note)):
                said.append(f"{_asked(note)}: {value}")
    except Exception:  # noqa: BLE001 - what the page itself says is there
        log.debug("couldn't look at a page's fields", exc_info=True)
    if not said:
        return ""
    return "\n".join(["[Filled in on this page:]", *(_letters_only(" / ".join(line.split("\r"))) for line in said)])


def _of_field(note, key: str):
    """A field's own word, or the one of the field it is a part of."""
    for _ in range(8):
        if key in note:
            return note[key]
        if "/Parent" not in note:
            return None
        note = note["/Parent"].get_object()
    return None


def _value(note) -> str:
    kind, value = _of_field(note, "/FT"), _of_field(note, "/V")
    if kind == "/Btn":
        now = str(note.get("/AS") or "/Off")
        return "" if now == "/Off" else "ticked" + (f" ({now[1:]})" if now.lower() not in ("/yes", "/on", "/1") else "")
    if kind == "/Sig":
        return "signed" if value else ""
    if value is None or int(_of_field(note, "/Ff") or 0) & _PASSWORD:
        return ""
    value = value.get_object()
    return ", ".join(map(str, value)) if isinstance(value, list) else "" if isinstance(value, dict) else str(value).strip()


def _asked(note) -> str:
    """What a field asks for: the words shown beside the mouse, or its name, "topmostSubform[0].Page1[0].f1_01[0]" down to "f1_01"."""
    name = str(_of_field(note, "/TU") or _of_field(note, "/T") or "").strip()
    return re.sub(r"\[\d+\]", "", name.split(".")[-1] if " " not in name else name)[:120] or "Field"


def _is_picture(page, raw: str, text: str, ends: float) -> "_Page | None":
    """A page whose words are in what is drawn on it, or None for one that has them as text.

    Without a letter, anything drawn counts: some programs save each letter as a shape, or in a font that doesn't say what
    it is (`raw` then has signs that are no letters)."""
    try:
        shows, letters = pictures.on_page(page, ends), _letters(text)
        share, behind = _covered(page, ends)
        if not letters:
            content = page.get_contents()
            drawn = raw.strip() or content is not None and _PAINTS.search(content.get_data())
            return _Page(shows, bool(shows or share or raw.strip())) if drawn else None
        needed = NUMBER_COVERS if letters < NUMBER_LETTERS and re.search(r"\d", text) else SCAN_COVERS
        return _Page(shows, True, frozenset(behind)) if share >= needed else None
    except Exception:  # noqa: BLE001 - its text could be read, so the file is no loss for a picture that can't
        log.debug("couldn't look at a page's pictures", exc_info=True)
        return None


def _covered(page, ends: float) -> "tuple[float, set[int]]":
    """The share of a page its pictures lie on, and which the large ones are. Strips add up; one over another counts twice."""
    from pypdf.generic import ContentStream

    whole = max(1.0, abs(float(page.cropbox.width) * float(page.cropbox.height)))
    share, large = 0.0, set()

    def shown(part: float, thing=None) -> None:
        nonlocal share
        share += part / whole
        if part / whole >= SCAN_COVERS and (ref := getattr(thing, "indirect_reference", None)) is not None:
            large.add(ref.idnum)

    def walk(stream, resources, size: float, depth: int) -> None:
        """`size`: how large a square of one by one is here. A turn doesn't change it."""
        things = (resources.get_object().get("/XObject") if resources is not None else None) or {}
        things, kept = things.get_object() if things else {}, []
        for operands, operator in ContentStream(stream, page.pdf).operations:
            if operator == b"q":
                kept.append(size)
            elif operator == b"Q" and kept:
                size = kept.pop()
            elif operator == b"cm":
                size *= _size(operands)
            elif operator == b"INLINE IMAGE":
                shown(size)
            elif operator == b"Do" and time.monotonic() < ends and (thing := things.get(operands[0])) is not None:
                thing = thing.get_object()
                if thing.get("/Subtype") == "/Image":
                    shown(size, thing)
                elif depth < 4:
                    walk(thing, thing.get("/Resources", resources), size * _size(thing.get("/Matrix")), depth + 1)
    if (content := page.get_contents()) is not None:
        walk(content, page.get("/Resources"), 1.0, 0)
    return share, large


def _size(matrix) -> float:
    if not matrix or len(matrix) < 4:
        return 1.0
    a, b, c, d = map(float, matrix[:4])
    return abs(a * d - b * c)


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
