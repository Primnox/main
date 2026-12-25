"""Somebody's other calendars, by the link each gives out: Google's "secret address", Outlook's published calendar,
iCloud's public one. Or a calendar file, once.

Connecting Google itself asks for a client id and secret from its developer console, which a person who runs a bakery
does not have and should not need. The link takes a minute, works for every calendar there is, and only reads.

The link is a password: whoever has it reads the calendar. It is kept in the system's keyring as any key is, sent only
to the host it names, and never shown again, not in an error either. What it leads to is kept in the database, so the
calendar is there without the network, and fetched again when it is looked at and older than FRESH.
"""
from __future__ import annotations

import logging
import re
import threading
from datetime import datetime
from urllib.parse import urlsplit

from ..ids import new_id
from ..integrations import store
from ..storage import db
from . import ics

log = logging.getLogger("primnox2.agenda")

FRESH = 30 * 60_000
MAX_BYTES = 8_000_000
MOST = 20
SECRET = "calendar_link"

_busy: set[str] = set()
_lock = threading.Lock()


class LinkError(ValueError):
    pass


NOT_ONE = ("That link doesn't lead to a calendar. In Google Calendar it is the “Secret address in iCal format”, in "
           "Outlook the link that ends in .ics, and in iCloud the one you get after switching on Public Calendar.")


def _tidy(url: str) -> str:
    text = str(url or "").strip().strip("<>\"'")
    text = re.sub(r"^webcals?://", "https://", text, flags=re.I)
    parts = urlsplit(text)
    if parts.scheme.lower() != "https" or not parts.hostname:
        raise LinkError("Paste the whole link. It starts with https:// or webcal://.")
    # Outlook gives two, side by side; the page is the one people take.
    if (parts.hostname.endswith((".office365.com", ".office.com", ".live.com"))) and parts.path.endswith(".html"):
        text = text.replace(".html", ".ics", 1)
    return text


def _fetch(url: str) -> str:
    from ..integrations import net

    try:
        resp, body = net.fetch_public(url, max_bytes=MAX_BYTES + 1)
    except net.IntegrationError as exc:
        # Its message may hold the address, and the address is the key.
        raise LinkError(re.sub(r"https?://([^/\s]+)\S*", r"\1", str(exc))) from None
    host = urlsplit(url).hostname
    if resp.status_code in (401, 403, 404, 410):
        raise LinkError(f"{host} says there is no calendar at that link any more. It may have been reset: copy it again.")
    if resp.status_code >= 400:
        raise LinkError(f"{host} couldn't give the calendar just now (error {resp.status_code}). Try again later.")
    if len(body) > MAX_BYTES:
        raise LinkError("That calendar is too big for Primnox: more than 8 MB.")
    return _read(body.decode("utf-8", "replace"), NOT_ONE)


def _read(text: str, otherwise: str) -> str:
    try:
        ics.parse(text)
    except ics.NotACalendar:
        raise LinkError(otherwise) from None
    return text


def _public(row) -> dict:
    return {"id": row["id"], "name": row["name"], "host": row["host"], "error": row["error"], "fetched_at": row["fetched_at"]}


def all_() -> list[dict]:
    return [_public(r) for r in db.connect().execute("SELECT * FROM calendar_links ORDER BY created_at")]


def add(url: str = "", *, text: str = "", name: str = "") -> dict:
    """By its link, or (text) from a file, which stays as it was that day."""
    from .service import now_ms

    if db.connect().execute("SELECT COUNT(*) FROM calendar_links").fetchone()[0] >= MOST:
        raise LinkError(f"At most {MOST} calendars can be added. Remove one first.")
    lid, host = new_id("calink"), None
    if text:
        if len(text) > MAX_BYTES:
            raise LinkError("That file is too big for Primnox: more than 8 MB.")
        body = _read(text, "That isn't a calendar file. One ends in .ics.")
    else:
        url = _tidy(url)
        host = urlsplit(url).hostname
        body = _fetch(url)
        store.set_secret(SECRET, lid, url)       # raises NoKeyring, before there is a row without its link
    # What the calendar calls itself, before what its file happened to be called.
    said = ics.parse(body)[0] or " ".join(str(name or "").split())[:80] or host or "A calendar file"
    with db.tx() as c:
        ts = now_ms()
        c.execute("INSERT INTO calendar_links (id,name,host,body,fetched_at,error,created_at) VALUES (?,?,?,?,?,NULL,?)",
                  (lid, said, host, body, ts, ts))
    return next(r for r in all_() if r["id"] == lid)


def remove(link_id: str) -> bool:
    store.delete_secret(SECRET, link_id)
    with db.tx() as c:
        return c.execute("DELETE FROM calendar_links WHERE id=?", (link_id,)).rowcount > 0


def refresh(link_id: str) -> None:
    from .service import now_ms

    body = error = None
    try:
        url = store.get_secret(SECRET, link_id)
        if not url:
            raise LinkError("Primnox no longer has this calendar's link. Remove it, and paste the link again.")
        body = _fetch(url)
    except LinkError as exc:
        error = str(exc)
    except Exception:                                           # noqa: BLE001
        log.warning("a calendar could not be read again", exc_info=True)
        error = "This calendar couldn't be read just now."
    with db.tx() as c:
        # What was read before stays: an hour without the network must not empty the week.
        c.execute("UPDATE calendar_links SET body=COALESCE(?, body), error=?, fetched_at=? WHERE id=?",
                  (body, error, now_ms(), link_id))


def _look_again(ids: list[str]) -> None:
    with _lock:
        ids = [i for i in ids if i not in _busy]
        _busy.update(ids)

    def run() -> None:
        for i in ids:
            try:
                refresh(i)
            finally:
                _busy.discard(i)

    if ids:
        threading.Thread(target=run, name="calendar-links", daemon=True).start()


def between(start: datetime, end: datetime) -> list[dict]:
    from .service import now_ms

    out: list[dict] = []
    old: list[str] = []
    for r in db.connect().execute("SELECT * FROM calendar_links ORDER BY created_at").fetchall():
        if r["host"] and now_ms() - r["fetched_at"] > FRESH:
            old.append(r["id"])
        try:
            found = ics.between(r["body"], start, end)
        except Exception:                                       # noqa: BLE001: one calendar's oddity isn't an empty week
            log.warning("a calendar could not be shown", exc_info=True)
            continue
        out += [{**e, "id": f"link:{r['id']}:{e['id']}", "source": "link", "calendar": r["name"]} for e in found]
    _look_again(old)
    return out
