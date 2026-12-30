"""A word from the browsers when one of them has saved something, and to them when this PC has.

Supabase Realtime's broadcast, the channel the person's browsers already share (frontend/src/web/engine/io.ts supabaseLive).
What is said there is sealed like a record, touches no database, and is a hint only: with it a message typed in a browser is
here within a second, without it at the next look, twenty seconds later. So every failure here is quiet.
"""
from __future__ import annotations

import json
import logging
import queue
import threading
import time
from pathlib import Path
from typing import Callable

from . import seal

log = logging.getLogger("primnox2.sync")

BEAT_S = 25.0


def address() -> str:
    from ..account.supabase import ANON_KEY, URL
    return "ws" + URL[len("http"):] + f"/realtime/v1/websocket?apikey={ANON_KEY}&vsn=1.0.0"


class Live:
    def __init__(self, home: Path, user_id: str, key: bytes, heard: Callable[[], None], *, url: "str | None" = None, token: "Callable[[], str] | None" = None):
        from ..account import identity
        self._key, self._heard, self._url = key, heard, url
        self._token = token or (lambda: identity.access_token(home))
        self.topic = f"realtime:pnx-live-{user_id}"
        self._out: "queue.Queue[str]" = queue.Queue(50)
        self._stop = threading.Event()
        self._ws = None
        self.joined = False

    def start(self) -> None:
        threading.Thread(target=self._run, name="primnox2-sync-live", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:                       # noqa: BLE001
                pass

    def say(self, what: dict) -> None:
        if self.joined:
            try:
                self._out.put_nowait(seal.seal_live(self._key, what))
            except queue.Full:
                pass

    def _run(self) -> None:
        wait = 2.0
        while not self._stop.is_set():
            began = time.monotonic()
            try:
                self._once()
            except Exception as exc:                # noqa: BLE001
                log.info("no word from the browsers for now (%s)", type(exc).__name__)
            self._ws, self.joined = None, False
            wait = 2.0 if time.monotonic() - began > 120 else min(wait * 2, 300.0)
            self._stop.wait(wait)

    def _once(self) -> None:
        from websockets.sync.client import connect
        token = self._token()
        if not token:
            return
        with connect(self._url or address(), open_timeout=15, close_timeout=2, max_size=4 * 1024 * 1024, user_agent_header="Primnox desktop") as ws:
            self._ws = ws
            n = 1
            ws.send(json.dumps({"topic": self.topic, "event": "phx_join", "ref": "1", "join_ref": "1", "payload": {
                "config": {"broadcast": {"self": False, "ack": False}, "presence": {"key": ""}, "postgres_changes": [], "private": False}, "access_token": token}}))
            beat = time.monotonic() + BEAT_S
            while not self._stop.is_set():
                try:
                    self._on(json.loads(ws.recv(timeout=0.5)))
                except TimeoutError:
                    pass
                except ValueError:
                    continue
                while self.joined and not self._out.empty():
                    n += 1
                    ws.send(json.dumps({"topic": self.topic, "event": "broadcast", "ref": str(n), "join_ref": "1",
                                        "payload": {"type": "broadcast", "event": "m", "payload": {"b": self._out.get_nowait()}}}))
                if time.monotonic() >= beat:
                    n += 1
                    beat = time.monotonic() + BEAT_S
                    ws.send(json.dumps({"topic": "phoenix", "event": "heartbeat", "ref": str(n), "payload": {}}))

    def _on(self, m) -> None:
        if not isinstance(m, dict) or m.get("topic") != self.topic:
            return
        payload = m.get("payload") if isinstance(m.get("payload"), dict) else {}
        if m.get("event") == "phx_reply" and m.get("ref") == "1":
            if payload.get("status") != "ok":
                raise ConnectionError("not let in")
            self.joined = True
            self._heard()                           # something may have been said while nobody was listening
        elif m.get("event") in ("phx_error", "phx_close"):
            raise ConnectionError("the channel was closed")
        elif m.get("event") == "broadcast":
            inner = payload.get("payload") if isinstance(payload.get("payload"), dict) else {}
            try:
                said = seal.open_live(self._key, inner.get("b"))
            except seal.SealError:
                return
            if isinstance(said, dict) and "p" in said:
                self._heard()
