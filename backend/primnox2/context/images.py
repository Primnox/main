"""Pictures attached to a message, and those inside its documents, for a model that can see them.

Until 2026-12-21 a picture reached the model only as the text local OCR found
in it: "what's wrong in this screenshot" got a list of words, and a chart or a
photo with no text got nothing. Claude Code sends the image itself.

The image rides beside the message as `images` (a list of {"mime", "data"}),
never in its text, so everything that measures, scrubs or stores text is
unchanged. models/gateway.py turns it into each provider's own image part for a
model that can see (`Capabilities.vision`), drops it for one that can't (the OCR
text is still there), and refuses the message before a cloud request when the Privacy
Mirror is on: text can be scrubbed of personal details, a picture can't. (A Code
session goes without the Mirror, so there the picture is sent.)

Of a document a model got the words only, so a chart in a PDF or a photo in a Word file wasn't there for it (until 2026-12-30).
Now the pages with something to see on them come as pictures too (assets/page_drawer.py), and those in a Word or PowerPoint file.
Each has `says`, which stands before it: "Page 3 of plan.pdf". With the Mirror on they aren't sent, and the words go as before.
"""
from __future__ import annotations

import base64
import io
import logging
import re
from pathlib import Path

log = logging.getLogger("primnox2.context")

# It was 1568, past which some providers scale a picture down themselves. A screenshot of a whole screen has words 12 px high, and at 1568 they
# couldn't all be read. DeepSeek V4.1 Flash, the whole of a 2560 x 1440 and a 3840 x 2160 one right: 13 of 14 times at 2048, 0 of 16 at 2000
# (it read 41B for 418), for 16% more tokens than at 1568 (2027-01-01). Most providers take 4 to 20 images;
# four is plenty for one message and bounds the request.
MAX_SIDE = 2048
MAX_IMAGES = 4
MAX_SOURCE_BYTES = 30 * 1024 * 1024
# Sent as they are when Pillow is missing and they are small enough already.
_PASS_THROUGH = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".gif": "image/gif", ".webp": "image/webp"}
_RAW_LIMIT = 4 * 1024 * 1024
# Pages of a document that has words besides, and of a scan whose words couldn't be read: then they are all there is of it.
MAX_PAGES, MAX_SCAN_PAGES = 4, 8
# What one costs, so that a small window isn't filled with them. A page of 1,212 x 1,568 is 2,500 for Claude and less for others.
PAGE_TOKENS = 1800
# An icon or a bullet inside a document isn't worth one of the four.
SMALLEST = 48

_memo: dict[tuple[str, float], dict | None] = {}


def _encode(path: Path) -> dict | None:
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if size > MAX_SOURCE_BYTES:
        return None
    try:
        from PIL import Image
    except ImportError:
        mime = _PASS_THROUGH.get(path.suffix.lower())
        if mime and size <= _RAW_LIMIT:
            return {"mime": mime, "data": base64.b64encode(path.read_bytes()).decode()}
        return None
    try:
        return _shrunk(Image, path)
    except Exception as exc:                                  # noqa: BLE001 - a damaged image is just not sent
        log.debug("image %s not sent to the model: %s", path.name, exc)
        return None


def _shrunk(Image, source, smallest: int = 0) -> "dict | None":  # noqa: N803 - the module, which may be missing
    with Image.open(source) as im:
        if max(im.size) < smallest:
            return None
        im.load()
        frame = im.convert("RGBA") if im.mode in ("P", "LA") else im
        if max(frame.size) > MAX_SIDE:
            frame = frame.copy()
            frame.thumbnail((MAX_SIDE, MAX_SIDE))
        has_alpha = frame.mode in ("RGBA", "LA")
        out = io.BytesIO()
        if has_alpha:
            frame.save(out, format="PNG", optimize=True)
            mime = "image/png"
        else:
            frame.convert("RGB").save(out, format="JPEG", quality=85)
            mime = "image/jpeg"
    return {"mime": mime, "data": base64.b64encode(out.getvalue()).decode()}


def of_bytes(data: bytes, name: str) -> "dict | None":
    """A picture that isn't a file of the chat (a page somebody looks at), ready to send."""
    try:
        from PIL import Image
        return {**got, "name": name} if (got := _shrunk(Image, io.BytesIO(data))) else None
    except Exception as exc:                                  # noqa: BLE001 - as _encode: a damaged one is just not sent
        log.debug("picture %s not sent to the model: %s", name, exc)
        return None


def for_assets(attached: list[dict]) -> list[dict]:
    """The pictures among a message's attachments, ready to send, at most MAX_IMAGES."""
    out = []
    for asset in attached:
        if asset.get("kind") not in ("image", "screenshot") or len(out) >= MAX_IMAGES:
            continue
        path = Path(asset.get("path") or "")
        try:
            key = (str(path), path.stat().st_mtime)
        except OSError:
            continue
        if key not in _memo:
            _memo[key] = _encode(path)
        if _memo[key] is not None:
            out.append({**_memo[key], "name": asset.get("original_name") or path.name})
    return out


def may_look(provider, model: str, conversation_id: "str | None") -> bool:
    """Whether this chat's model may be shown what is in a document: it can see, and the Privacy Mirror doesn't hold pictures back."""
    from ..coding import sessions
    from ..models import gateway
    from ..settings import service as settings
    try:
        if not gateway._can_see(getattr(provider, "base_url", "") or "", model or "", wait_s=gateway.LIST_WAIT_S):
            return False
        return bool(getattr(provider, "is_local", False)) or not settings.mirror_on() or sessions.folder_for(conversation_id) is not None
    except Exception:                                         # noqa: BLE001 - then its words are what it gets, as before
        log.debug("couldn't tell whether the model may look", exc_info=True)
        return False


def in_document(asset: dict, most: int = MAX_IMAGES, slide: "int | None" = None) -> list[dict]:
    """The pictures inside a Word or PowerPoint file."""
    from ..assets import office_pictures
    try:
        from PIL import Image
    except ImportError:
        return []
    out, name = [], asset["original_name"]
    for where, data in office_pictures.find(asset["path"], name, slide):
        if len(out) >= most:
            break
        try:
            if got := _shrunk(Image, io.BytesIO(data), SMALLEST):
                out.append({**got, "name": name, "says": f"{where} in {name}" if "slide" not in where else f"{where} of {name}"})
        except Exception as exc:                              # noqa: BLE001 - drawings of old Office, which nothing here opens
            log.debug("a picture in a document not shown: %s", exc)
    return out


_PAGE = r"(?:pages?|pp?\.|pgs?\.?|seiten?|p[a\u00e1]ginas?|pagin[ae]|\u092a\u0947\u091c|\u092a\u0943\u0937\u094d\u0920|\u0441\u0442\u0440\w*\.?)"
_ASKED = re.compile(rf"(?<!\w){_PAGE}\s*(?:no\.?\s*|n\u00ba\s*|#\s*)?((?:\d{{1,4}})(?:\s*(?:,|-|\u2013|&|to|and|or|bis|und|y|e|et|a|\u00e0|\u0914\u0930)\s*\d{{1,4}})*)(?!\w)"
                    rf"|(\d{{1,4}})(?:st|nd|rd|th|\.|\u00aa|e|\u00e8me)\s+{_PAGE}|\u7b2c?\s*(\d{{1,4}})\s*[\u9875\u9801\u30da]", re.IGNORECASE)
_FIRST, _LAST = re.compile(rf"\bfirst {_PAGE}", re.IGNORECASE), re.compile(rf"\blast {_PAGE}", re.IGNORECASE)


def pages_asked_for(text: str) -> list[int]:
    """"What is on page 3?" 3; "pages 2-4 and 9" 2, 3, 4, 9; "the last page" -1."""
    out: list[int] = []
    for found in _ASKED.finditer(text or ""):
        run = found.group(1) or found.group(2) or found.group(3)
        numbers = [int(n) for n in re.findall(r"\d+", run)]
        for i, n in enumerate(numbers):
            out.append(n)
            between = re.split(r"\d+", run)[i + 1].strip().lower() if i + 1 < len(numbers) else ""
            if between in ("-", "\u2013", "to", "bis", "a", "\u00e0") and n < numbers[i + 1] <= n + 20:
                out += range(n + 1, numbers[i + 1])
    out += [1] * bool(_FIRST.search(text or "")) + [-1] * bool(_LAST.search(text or ""))
    return list(dict.fromkeys(n for n in out if n))


_MARK = re.compile(r"^--- Page (\d+) ---$", re.MULTILINE)


def page_texts(text: str) -> "dict[int, str]":
    """A PDF's text by page, where it was read with the pages marked (assets/pdf_text.py `marked`)."""
    marks = list(_MARK.finditer(text or ""))
    return {int(m.group(1)): text[m.end():marks[i + 1].start() if i + 1 < len(marks) else None].strip() for i, m in enumerate(marks)}


def _first(text: str, asked: str) -> list[int]:
    """Which pages to show before others: those named, then those that speak of what is asked."""
    from ..assets.service import _significant_terms
    terms = set(_significant_terms(asked))
    speaks = {n: sum(t in words for t in terms) for n, said in page_texts(text).items() if (words := said.lower())} if terms else {}
    return pages_asked_for(asked) + sorted((n for n, hits in speaks.items() if hits), key=lambda n: (-speaks[n], n))


def of_documents(attached: list[dict], asked: str, room: int) -> "tuple[list[dict], dict[str, str]]":
    """The pictures out of a message's documents, `room` at most, and what to say of each document beside its words."""
    from ..assets import page_drawer
    pictures: list[dict] = []
    notes: dict[str, str] = {}
    for asset in attached:
        left, name = room - len(pictures), asset["original_name"]
        if asset.get("kind") == "pdf":
            text = asset.get("extracted_text") or ""
            got = page_drawer.draw(asset["path"], first=_first(text, asked), most=max(0, min(left, MAX_PAGES if text else MAX_SCAN_PAGES)))
            pictures += [{**p, "name": name, "says": _page(n, got.total, name)} for n, p in sorted(got.shown.items())]
            if note := _which(got, bool(text)):
                notes[asset["id"]] = note
        elif left > 0 and (inside := in_document(asset, min(left, MAX_IMAGES))):
            pictures += inside
            notes[asset["id"]] = (("[" if asset.get("extracted_text") else "[No words were found in it. ")
                                  + f"{'A picture' if len(inside) == 1 else f'{len(inside)} pictures'} out of it "
                                  f"{'comes' if len(inside) == 1 else 'come'} with this message.]")
    return pictures, notes


def _page(n: int, total: int, name: str) -> str:
    return f"Page {n} of {total} of {name}"


def _which(got, words: bool) -> str:
    from ..assets.pdf_text import _named
    if not got.shown and not got.pictured:
        return ""
    there, more = sorted(got.shown), [n for n in got.pictured if n not in got.shown]
    said = ""
    if there:
        said = (f"{_named(there, got.total)[0].upper()}{_named(there, got.total)[1:]} {'comes' if len(there) == 1 else 'come'} with this message as "
                f"{'a picture' if len(there) == 1 else 'pictures'}" + (", because of what is drawn there. " if words else
                                                                      ": its words couldn't be taken out, so read them there. "))
    if more:
        said += (f"{'More' if there else 'Charts or pictures'} to see on {_named(more, got.total)}: "
                 'read_asset with "page" shows you one.')
    return f"[{said.strip()}]"
