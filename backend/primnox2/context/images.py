"""Pictures attached to a message, for a model that can see them.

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
"""
from __future__ import annotations

import base64
import io
import logging
from pathlib import Path

log = logging.getLogger("primnox2.context")

# Anthropic's guidance: past ~1.15 megapixels (1568 px on the long side) an image
# is scaled down anyway, and only costs more tokens and upload. Most providers
# take 4 to 20 images; four is plenty for one message and bounds the request.
MAX_SIDE = 1568
MAX_IMAGES = 4
MAX_SOURCE_BYTES = 30 * 1024 * 1024
# Sent as they are when Pillow is missing and they are small enough already.
_PASS_THROUGH = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".gif": "image/gif", ".webp": "image/webp"}
_RAW_LIMIT = 4 * 1024 * 1024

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
        with Image.open(path) as im:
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
    except Exception as exc:                                  # noqa: BLE001 - a damaged image is just not sent
        log.debug("image %s not sent to the model: %s", path.name, exc)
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
