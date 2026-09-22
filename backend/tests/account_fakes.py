"""A fake GitHub (and, with `install(..., module=supabase)`, a fake Supabase) for the account tests: an httpx MockTransport that answers
from a script and records every request, so tests can assert on what was — and
was not — sent. Nothing in the account suite touches the real network or the
real OS keyring."""
from __future__ import annotations

import base64
import json
from typing import Any, Callable

import httpx

from primnox2.account import github, tokens


class FakeKeyring:
    def __init__(self):
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service, user):
        return self.store.get((service, user))

    def set_password(self, service, user, value):
        self.store[(service, user)] = value

    def delete_password(self, service, user):
        self.store.pop((service, user), None)


Reply = tuple[int, Any] | Callable[[httpx.Request], tuple[int, Any]]


class FakeGitHub:
    def __init__(self):
        self.requests: list[httpx.Request] = []
        self._routes: dict[tuple[str, str], list[Reply]] = {}

    def on(self, method: str, path: str, *replies: Reply) -> "FakeGitHub":
        """Queue replies for a route; the last one repeats once the queue runs dry."""
        self._routes[(method, path)] = list(replies)
        return self

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        # A route may name its query too (Supabase's /auth/v1/token serves
        # several grant types); the exact path+query wins over the bare path.
        query = request.url.query.decode() if isinstance(request.url.query, bytes) else str(request.url.query)
        key = (request.method, f"{request.url.path}?{query}") if query else None
        if key not in self._routes:
            key = (request.method, request.url.path)
        queue = self._routes.get(key)
        if not queue:
            return httpx.Response(404, json={"message": f"no fake for {key}"})
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        status, body = reply(request) if callable(reply) else reply
        return httpx.Response(status, json=body)

    def install(self, monkeypatch, module=github) -> "FakeGitHub":
        """Answer for `module`'s HTTP calls — github by default, or supabase."""
        monkeypatch.setattr(module, "_transport", httpx.MockTransport(self.handler))
        return self

    # ── assertions helpers ──────────────────────────────────────────────
    def paths(self) -> list[str]:
        return [f"{r.method} {r.url.path}" for r in self.requests]

    def calls(self, method: str, path: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == method and r.url.path == path]

    def body(self, request: httpx.Request) -> dict:
        raw = request.content.decode("utf-8")
        if request.headers.get("content-type", "").startswith("application/json"):
            return json.loads(raw)
        return dict(pair.split("=", 1) for pair in raw.split("&") if pair)

    def all_text(self) -> str:
        """Every byte sent, decoded where possible — for "was this secret sent" checks."""
        parts = []
        for r in self.requests:
            parts.append(str(r.url))
            parts.append(r.content.decode("utf-8", "replace"))
            parts.extend(f"{k}: {v}" for k, v in r.headers.items())
        return "\n".join(parts)


def signed_in_tokens(expires_at: float = 9e12) -> tokens.Tokens:
    return tokens.Tokens(access_token="ghu_live", refresh_token="ghr_live",
                         access_expires_at=expires_at, refresh_expires_at=9e12)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")
