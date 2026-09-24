"""Supabase's database over HTTP (PostgREST), as the signed-in person.

Every request carries that person's own access token, so row-level security
decides what it may touch — the same rules Primnox Web runs under. There is no
service key in this app and there must never be one: a desktop build is handed
to other people, and a key that overrides RLS in their copy overrides it for
everyone's rows.

Nothing here is required for Primnox to work. Callers treat failure as
"not now": the app is local-first and must run identically with no network,
an expired session, or a table that doesn't exist yet.
"""
from __future__ import annotations

import httpx

from .supabase import ANON_KEY, URL

_TIMEOUT = httpx.Timeout(15.0)
_transport: httpx.BaseTransport | None = None      # tests swap in a MockTransport


class RestError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status

    @property
    def missing_table(self) -> bool:
        """The migration hasn't been run against this project. Worth saying out
        loud once rather than retrying for ever."""
        return self.code in ("PGRST205", "42P01")

    @property
    def denied(self) -> bool:
        """RLS said no, or the token expired. Either way, not something the
        caller can fix by trying harder."""
        return self.status in (401, 403) or self.code == "42501"


def upsert(table: str, row: dict, *, bearer: str, on_conflict: str | None = None) -> None:
    """Insert or update one row, keyed by `on_conflict` (the table's own
    primary key when omitted). Returns nothing: the caller already knows what
    it wrote, and asking for it back would mean reading rows RLS may filter."""
    params = {"on_conflict": on_conflict} if on_conflict else {}
    _send("POST", table, params=params, json=[row], bearer=bearer,
          prefer="resolution=merge-duplicates,return=minimal")


def delete(table: str, match: dict, *, bearer: str) -> None:
    _send("DELETE", table, params={k: f"eq.{v}" for k, v in match.items()},
          bearer=bearer, prefer="return=minimal")


def _send(method: str, table: str, *, bearer: str, params: dict | None = None,
          json: object = None, prefer: str = "") -> None:
    headers = {
        "apikey": ANON_KEY,
        "Authorization": f"Bearer {bearer}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    try:
        with httpx.Client(transport=_transport, timeout=_TIMEOUT) as c:
            resp = c.request(method, f"{URL}/rest/v1/{table}", params=params or {},
                             json=json, headers=headers)
    except httpx.HTTPError as exc:
        raise RestError("unreachable", "Can't reach Primnox's service right now.", 502) from exc
    if resp.status_code < 400:
        return
    body: dict = {}
    try:
        parsed = resp.json()
        if isinstance(parsed, dict):
            body = parsed
    except ValueError:
        pass
    raise RestError(str(body.get("code") or resp.status_code),
                    str(body.get("message") or f"Request failed ({resp.status_code}).").strip(),
                    resp.status_code)
