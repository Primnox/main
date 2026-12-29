"""Which of OpenRouter's suppliers to pass over for a model, because their replies arrive blank.

OpenRouter sends a request to any of the companies that run a model, usually a
cheap one. Some of them lift the model's own tool-call markup out of the reply
and send nothing in its place: the model worked, the words were paid for, and the
turn had no answer. Recorded 2026-12-17 on DeepSeek V4.1 Flash: 7 of 20 replies,
all of them from the three below.

Learned here, per model, from what comes back. One blank reply passes a supplier
over for a few minutes, so that asking again goes to another; a second within a
week passes it over for that week. Never so many that a model has nobody left.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from urllib.parse import urlsplit

log = logging.getLogger("primnox2.suppliers")

HOST = "openrouter.ai"
# By the start of the model's name. Known before anyone here had a blank from them.
KNOWN = {"deepseek/deepseek-v4.1-flash": ("relace", "pearl-research", "sail-research")}
# OpenRouter's short names that are not the long one in lower case (its /providers list, 2026-12-17).
_SLUGS = {"google": "google-vertex", "moonshot ai": "moonshotai", "inferencenet": "inference-net", "atlascloud": "atlas-cloud",
          "openinference": "open-inference", "aionlabs": "aion-labs", "paretoalpha": "pareto-alpha", "mancer 2": "mancer",
          "thinking machines": "thinkingmachines", "sakana ai": "sakana", "ant digital": "antdigital",
          "claude platform on aws": "claude-on-aws", "voyageai by mongodb": "voyageai"}
SOON_S, LONG_S = 10 * 60, 7 * 24 * 3600
MOST = 6
_KEY = "openrouter.blank"
_lock = threading.Lock()


# Which app a request comes from, as OpenRouter wants it told (openrouter.ai/docs/app-attribution): without it, everybody's
# own list there said "App: Unknown". Asked for by the owner on 2026-12-29, who knows that OpenRouter shows a public page
# with an app's total use. Nothing about the person. The same as the web's (web/client/src/model/providers/index.ts).
APP = {"HTTP-Referer": "https://primnox.tech", "X-OpenRouter-Title": "Primnox"}


def app_headers(base_url: str) -> dict[str, str]:
    """Only for OpenRouter itself: no other service is told."""
    return dict(APP) if is_openrouter(base_url) else {}


def is_openrouter(base_url: str) -> bool:
    host = (urlsplit(base_url or "").hostname or "").lower()
    return host == HOST or host.endswith("." + HOST)


def _store():
    from ..settings import models as profile_store
    return profile_store


def _slug(name: str) -> str:
    low = " ".join((name or "").lower().split())
    return _SLUGS.get(low) or re.sub(r"[^a-z0-9]+", "-", low).strip("-")


def _seen() -> dict:
    saved = _store()._read(_KEY, {})
    return saved if isinstance(saved, dict) else {}


def blank(model: str, supplier: "str | None") -> None:
    """This supplier's reply for `model` arrived with nothing in it. Never raises."""
    slug = _slug(supplier or "")
    if not slug or not model:
        return
    try:
        now = time.time()
        with _lock:
            seen = _seen()
            times = [t for t in seen.get(model, {}).get(slug, []) if isinstance(t, (int, float)) and now - t < LONG_S]
            seen.setdefault(model, {})[slug] = [*times, now][-5:]
            _store()._write(_KEY, dict(list(seen.items())[-50:]))
        log.warning("%s sent a blank reply for %s (%d this week)", supplier, model, len(times) + 1)
    except Exception:                                         # noqa: BLE001
        log.debug("a blank reply was not kept", exc_info=True)


def quick(model: str) -> dict:
    """OpenRouter's `provider` settings that ask for a quick company to run the model (models.speed).

    Left to itself OpenRouter weighs the price and passes over speed. Measured 2026-12-22 on DeepSeek
    V4.1 Flash, where 60 companies offer it: 108 to 356 tokens a second from one conversation to the
    next. The quickest of those that charge about the usual price: 160 to 370, with the prompt cache
    kept from step to step. The quickest of all: 455 to 750, for about ten times as much."""
    from ..settings import tunables
    from . import or_catalogue
    speed = tunables.get("models.speed")
    if speed == 2:
        return {"sort": "throughput"}
    usual = or_catalogue.usual_price(model) if speed == 1 else None
    if not usual:
        return {}
    return {"sort": "throughput", "max_price": {"prompt": usual[0], "completion": usual[1]}}


def to_skip(model: str) -> list[str]:
    known = [s for start, names in KNOWN.items() if (model or "").lower().lstrip("~").startswith(start) for s in names]
    try:
        now, recent = time.time(), []
        for slug, times in _seen().get(model, {}).items():
            times = [t for t in times if isinstance(t, (int, float)) and now - t < LONG_S]
            if times and (len(times) > 1 or now - times[-1] < SOON_S):
                recent.append((times[-1], slug))
        # The latest first: the one that just failed must be among them.
        learned = [slug for _, slug in sorted(recent, reverse=True)]
    except Exception:                                         # noqa: BLE001 - no database yet
        learned = []
    return list(dict.fromkeys([*learned, *known]))[:MOST]
