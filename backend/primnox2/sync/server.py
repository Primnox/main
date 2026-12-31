"""The web's server, as this PC uses it: the vault row, and the records (web/server/src/routes.ts).

Every refusal becomes a `Refused` with what to do about it, because the thread that calls this has nobody to show an
exception to: try again later, sign in, split the batch, or say that the account is full.
"""
from __future__ import annotations

import logging
from typing import Callable

import httpx

log = logging.getLogger("primnox2.sync")

# As frontend/src/web/engine/engine.ts has them: the server keeps room of their own for saves this small, and a slow line
# gets each through within seconds.
MOST_RECORDS, MOST_BYTES = 200, 200 * 1024
MOST_BODY = 512 * 1024
FULL = 507


class Refused(Exception):
    """`why`: offline, signed_out, full, busy (with `wait` seconds), refused (this batch, for good), server."""

    def __init__(self, why: str, wait: float = 0.0):
        super().__init__(why)
        self.why, self.wait = why, wait


class Server:
    def __init__(self, base: str, token: Callable[[], str], renewed: Callable[[str], str], *,
                 transport: "httpx.BaseTransport | None" = None):
        self._token, self._renewed = token, renewed
        self._http = httpx.Client(base_url=base.rstrip("/"), timeout=httpx.Timeout(60.0, connect=15.0),
                                  headers={"User-Agent": "Primnox desktop"}, transport=transport)

    def close(self) -> None:
        self._http.close()

    def _ask(self, method: str, path: str, **how) -> httpx.Response:
        token = self._token()
        if not token:
            raise Refused("signed_out")
        for again in (False, True):
            try:
                r = self._http.request(method, path, headers={"Authorization": f"Bearer {token}"}, **how)
            except httpx.HTTPError as exc:
                log.info("the web's server can't be reached (%s)", type(exc).__name__)
                raise Refused("offline") from None
            if r.status_code != 401:
                break
            token = "" if again else self._renewed(token)
            if not token:
                raise Refused("signed_out")
        if r.status_code < 300:
            return r
        if r.status_code == FULL:
            raise Refused("full")
        if r.status_code in (429, 409, 503):        # too many, being deleted, or starting: it says how long, or a minute
            try:
                wait = float(r.headers.get("retry-after") or 60)
            except ValueError:
                wait = 60.0
            raise Refused("busy", min(max(wait, 1.0), 600.0))
        if r.status_code in (400, 413):
            raise Refused("refused")
        raise Refused("server")

    def _read(self, r: httpx.Response):
        try:
            return r.json()
        except ValueError:                          # a hotel's sign-in page answers 200 too
            raise Refused("offline") from None

    # ── the vault ────────────────────────────────────────────────────────────
    def vault(self) -> "dict | None":
        r = self._ask("GET", "/vault")
        # `null` when there is none; an answer with nothing in it says the same.
        row = self._read(r) if r.content.strip() else None
        if row is not None and not (isinstance(row, dict) and row.get("wrapped_dek")):
            raise Refused("offline")
        return row

    def make_vault(self, row: dict) -> None:
        """The account's first. Should a browser have made one in the same moment, the server keeps that: whoever made this reads it back."""
        try:
            self._ask("POST", "/vault", json={**row, "create": True})
        except Refused as no:
            if no.why != "busy":                    # 409: there is one
                raise

    # ── the records ──────────────────────────────────────────────────────────
    def since(self, after: int) -> "tuple[list[dict], int]":
        """Everything that changed after `after`, oldest first, and where that ends. All of it before any is used: a reply can
        come before its chat, and a chat before its project. It can end before `after`: the count begins again with a store that was
        started over."""
        out: "list[dict]" = []
        while True:
            page = self._read(self._ask("GET", "/sync", params={"after": after}))
            if not isinstance(page, dict) or not isinstance(page.get("records"), list):
                raise Refused("offline")
            rows = [r for r in page["records"] if isinstance(r, dict) and isinstance(r.get("id"), str) and isinstance(r.get("seq"), int)]
            out += rows
            last = rows[-1]["seq"] if rows else after
            if not page.get("more") or last <= after:
                return out, max(rows[-1]["seq"] if rows else 0, int(page.get("head") or 0))
            after = last

    def put(self, batch: "list[dict]") -> int:
        said = self._read(self._ask("PUT", "/records", json={"records": batch}))
        return int(said.get("head") or 0) if isinstance(said, dict) else 0
