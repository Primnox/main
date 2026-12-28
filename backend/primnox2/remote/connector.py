"""The connection to the relay, and the links through it.

One thread with its own event loop, so a slow network never touches the
server's loop. While remote control is on and someone is signed in, it keeps
one WebSocket open to the relay (reconnecting with backoff, which is normal:
laptops sleep, Wi-Fi drops, Render restarts). Each browser that opens a link
gets a Link: a hello, then sealed frames, each one a request this PC makes to
its own backend on 127.0.0.1 and answers.

The requests go over loopback, not straight into the app object, on purpose:
they pass through the same middleware, origin checks and routes as the
desktop window's own, plus the remote rule in app.py. Nothing here decides
what a request may do except policy.py.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import secrets as _secrets
import threading
import time
from pathlib import Path

from .. import local_key
from . import crypto, policy, store

log = logging.getLogger("primnox2.remote")

DEFAULT_SERVER = "https://main-2ubb.onrender.com"


def local_address(env=os.environ) -> str:
    """This PC's own backend, on whichever port the shell started it (PRIMNOX2_PORT)."""
    return (env.get("PRIMNOX2_REMOTE_LOCAL") or f"http://127.0.0.1:{env.get('PRIMNOX2_PORT') or 4109}").rstrip("/")


LOCAL = local_address()
# A reply bigger than this is refused with a sentence rather than sealed:
# the relay closes a socket on a frame past 16 MiB, and base64 adds a third,
# twice (the body, then the sealed frame around it). At 10 MiB, one reply of
# 9.5 came to 17 and cut every browser off this PC.
MAX_REPLY_BYTES = 8 * 1024 * 1024
MAX_FRAME = 16 * 1024 * 1024
REQUEST_TIMEOUT_S = 300.0
# A frame goes out in pieces of this many characters. In one piece, a large file on a slow line held back
# this PC's own ping and its answer to the relay's for as long as it took, and both ends hung up on it.
PIECE = 64 * 1024
# How often a copy that another one replaced asks whether the relay is free again.
STANDBY_S = 60.0
# How soon a PC nobody is signed in on looks again. Only a file is read, so this is how long
# remote control takes to come on after signing in.
SIGNED_OUT_S = 5.0
# How long a browser that is sent off may take to hear it, behind a file that is on its way to it.
BYE_S = 10.0
MAX_TUNNELS_PER_LINK = 12
# Browsers (tabs) using this PC at once.
MAX_LINKS = 32
# The relay's close codes that mean something here (web/server/src/relay.ts).
REPLACED, SIGN_IN_REFUSED, IN_USE = 4000, 4004, 4006
UNREACHABLE = "Primnox Web’s server can’t be reached. Primnox keeps trying."
ANOTHER_COPY = "Another copy of Primnox on this PC is using remote control. This one takes over once that one closes."


def server_url() -> str:
    return os.getenv("PRIMNOX2_REMOTE_SERVER", DEFAULT_SERVER).rstrip("/")


def relay_url(base: str) -> str:
    if base.startswith("https://"):
        return "wss://" + base[len("https://"):] + "/relay"
    if base.startswith("http://"):
        return "ws://" + base[len("http://"):] + "/relay"
    return base


class Link:
    def __init__(self, link_id: str):
        self.id = link_id
        self.session: crypto.Session | None = None
        self.ready = False
        self.since = 0.0
        # Disconnected at this PC: out of the list, and nothing it still asks is done.
        self.leaving = False
        self.lock = asyncio.Lock()
        self.tasks: set[asyncio.Task] = set()
        self.tunnels: dict[str, asyncio.Queue] = {}
        self.browser = ""


class Connector:
    def __init__(self, home: Path, *, token=None, local: str | None = None, server: str | None = None):
        from ..account import identity, state
        self.home = Path(home)
        self._token = token or (lambda: identity.access_token(self.home))
        self._signed_in = lambda: bool((state.load(self.home).get("account") or {}).get("user_id"))
        self._why_no_token = lambda: identity.last_session_problem
        self._token_refused = lambda: identity.forget_access_token(self.home)
        self._device = lambda: state.load(self.home)["device_id"]
        self.local = (local or LOCAL).rstrip("/")
        self.server = (server or server_url()).rstrip("/")
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Event | None = None
        self._ws = None
        self.links: dict[str, Link] = {}
        self._sending: set[asyncio.Task] = set()
        self.state = "off"
        self.error: str | None = None
        self.since: float | None = None
        self._http = None

    # ── lifecycle ────────────────────────────────────────────────────────────

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        started = threading.Event()

        def run() -> None:
            loop = asyncio.new_event_loop()
            self._loop = loop
            self._stop = asyncio.Event()
            started.set()
            try:
                loop.run_until_complete(self._main())
            finally:
                with contextlib.suppress(Exception):
                    loop.run_until_complete(loop.shutdown_asyncgens())
                loop.close()
                self._loop = None

        self.state = "connecting"
        self.error = None
        self._thread = threading.Thread(target=run, name="primnox2-remote", daemon=True)
        self._thread.start()
        started.wait(5)

    def stop(self, timeout: float = 5.0) -> None:
        loop, ev = self._loop, self._stop
        if loop and ev:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(ev.set)
                ws = self._ws
                if ws is not None:
                    asyncio.run_coroutine_threadsafe(ws.close(), loop)
        if self._thread:
            self._thread.join(timeout)
        self._thread = None
        self.state = "off"
        self.links.clear()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def disconnect(self, link_id: str | None = None) -> None:
        """Send one browser off, or all of them. Each stays off until somebody at it asks to come back."""
        loop = self._loop
        if not loop:
            return
        for link in list(self.links.values()):
            if not link.leaving and link_id in (None, link.id):
                link.leaving = True
                asyncio.run_coroutine_threadsafe(self._dismiss(link), loop)

    def view(self) -> dict:
        here = sorted((l for l in list(self.links.values()) if l.ready and not l.leaving), key=lambda l: l.since)
        return {
            "state": self.state,
            "error": self.error,
            "online_since": self.since,
            "browsers_connected": len(here),
            "browsers": [{"id": l.id, "name": l.browser, "since": l.since} for l in here],
        }

    # ── the relay connection ─────────────────────────────────────────────────

    async def _main(self) -> None:
        import httpx

        # trust_env off: a proxy set on this PC is for the internet. Asked for 127.0.0.1, it looks at
        # itself, and every request of every browser came back 502 while the PC showed as online.
        self._http = httpx.AsyncClient(
            base_url=self.local, timeout=httpx.Timeout(REQUEST_TIMEOUT_S, connect=10.0), trust_env=False,
            headers={"Origin": policy.ORIGIN, **local_key.headers()})
        delay = 1.0
        standby = False
        try:
            while not self._stop.is_set():
                code = None
                try:
                    token = await asyncio.to_thread(self._token)
                    if token:
                        self.state = "connecting"
                        code = await self._connected(token, standby)
                    elif not self._signed_in():
                        self.state = "signed_out"
                        self.error = "Sign in to your Primnox account on this PC to use it from Primnox Web."
                        delay = 1.0
                        await self._wait(SIGNED_OUT_S)
                        continue
                    else:
                        # Signed in, and no token: "not now", mostly a PC that started before its Wi-Fi. It was
                        # told to sign in, and asked again only every half minute.
                        self.state = "connecting"
                        self.error = ("This PC’s sign-in has ended. Sign out in Settings › Account, then sign in again."
                                      if self._why_no_token() == "session_ended" else
                                      "Primnox’s sign-in service can’t be reached. Primnox keeps trying.")
                except asyncio.CancelledError:
                    raise
                except Exception as exc:                    # noqa: BLE001
                    # Everything lands here, reading the sign-in included: that was outside, and one refusal
                    # by the keychain ended this thread, and remote control with it, until the next start.
                    log.info("remote control: relay unreachable (%s)", type(exc).__name__)
                    self.error = UNREACHABLE
                finally:
                    self._ws = None
                    await self._drop_all()
                if self._stop.is_set():
                    break
                was_online = self.since is not None
                if was_online:
                    delay = 1.0                             # a first try again, not a tenth
                self.state = "connecting"
                self.since = None
                # Two copies of Primnox share this PC's id, and the relay keeps the newest. Each came straight
                # back and threw the other off, once a second, with every browser on it.
                standby = code in (REPLACED, IN_USE) or (standby and not was_online)
                if code in (REPLACED, IN_USE):
                    self.error = ANOTHER_COPY
                    delay = 1.0
                    await self._wait(STANDBY_S)
                    continue
                if code == SIGN_IN_REFUSED:
                    # It may only have run out, on a PC whose clock is slow: the next try asks for a new one.
                    self._token_refused()
                await self._wait(delay)
                delay = min(delay * 2, 60.0)
        finally:
            await self._drop_all()
            await self._http.aclose()
            self.state = "off"

    async def _connected(self, token: str, standby: bool) -> int | None:
        """One connection to the relay, for as long as it lasts. The code it was closed with."""
        from websockets.asyncio.client import connect
        from websockets.exceptions import ConnectionClosed

        said = None
        async with connect(relay_url(self.server), max_size=MAX_FRAME, open_timeout=20,
                           ping_interval=20, ping_timeout=20, close_timeout=5,
                           user_agent_header="Primnox desktop") as ws:
            self._ws = ws
            hello = {"t": "auth", "role": "desk", "token": token, "device": self._device(), "name": store.name_of(self.home)}
            if standby:
                hello["standby"] = True
            try:
                await ws.send(_json(hello))
                # recv, not `async for`: that ends quietly on some closes and raises on the relay's own, so
                # its words ("This account already has 4 PCs connected") were lost under "can't be reached".
                while True:
                    msg = _parse(await ws.recv())
                    if msg is None:
                        continue
                    if msg.get("t") == "ready":
                        self.state, self.error, self.since = "online", None, time.time()
                    elif msg.get("t") == "error":
                        said = str(msg.get("message") or "")[:300] or None
                    else:
                        await self._on(ws, msg)
            except ConnectionClosed as closed:
                self.error = said or UNREACHABLE
                return closed.rcvd.code if closed.rcvd else None

    async def _wait(self, seconds: float) -> None:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._stop.wait(), timeout=seconds)

    async def _on(self, ws, msg: dict) -> None:
        t = msg.get("t")
        link_id = msg.get("link")
        if not isinstance(link_id, str):
            return
        if t == "open":
            if len(self.links) < MAX_LINKS:
                self.links[link_id] = Link(link_id)
            else:
                # Said, or the browser waits out its whole time limit for a PC that will never answer.
                with contextlib.suppress(Exception):
                    await ws.send(_json({"t": "drop", "link": link_id}))
        elif t == "closed":
            link = self.links.pop(link_id, None)
            if link:
                self._cancel(link)
        elif t == "from":
            link = self.links.get(link_id)
            data = msg.get("data")
            if link and not link.leaving and isinstance(data, str):
                await self._frame(ws, link, data)

    # ── one link ─────────────────────────────────────────────────────────────

    async def _frame(self, ws, link: Link, data: str) -> None:
        if link.session is None:
            await self._hello(ws, link, data)
            return
        try:
            msg = link.session.open(data)
        except crypto.SealError:
            # Not from the browser this link was opened for. Nothing it said is
            # acted on, and the link is closed rather than resynchronised.
            await self._drop(link)
            return
        if not link.ready:
            await self._greet(ws, link, msg)
            return
        t = msg.get("t")
        if t == "req":
            self._spawn(link, self._request(ws, link, msg))
        elif t == "ws":
            if len(link.tunnels) < MAX_TUNNELS_PER_LINK:
                self._spawn(link, self._tunnel(ws, link, msg))
            else:
                await self._send(ws, link, {"t": "ws_close", "id": msg.get("id"), "code": 1013})
        elif t == "ws_msg":
            q = link.tunnels.get(str(msg.get("id")))
            if q is not None and isinstance(msg.get("data"), str):
                q.put_nowait(msg["data"])
        elif t == "ws_close":
            q = link.tunnels.get(str(msg.get("id")))
            if q is not None:
                q.put_nowait(None)

    async def _hello(self, ws, link: Link, data: str) -> None:
        """The browser's public key and nonce; ours back, and the link's keys from both."""
        h = crypto.read_hello(data) or {}
        try:
            peer = crypto.unb64(h.get("pub", ""))
            nw = crypto.unb64(h.get("nonce", ""))
            if len(nw) != crypto.NONCE_BYTES:
                raise crypto.SealError("bad nonce")
            private, public = crypto.new_key()
            secret = crypto.shared(private, peer)
        except Exception:                                   # noqa: BLE001
            await self._drop(link)
            return
        nd = _secrets.token_bytes(crypto.NONCE_BYTES)
        link.session = crypto.Session(secret, nw, nd, "desk")
        await ws.send(_json({"t": "to", "link": link.id,
                             "data": crypto.hello({"pub": crypto.b64(public), "nonce": crypto.b64(nd)})}))

    async def _greet(self, ws, link: Link, msg: dict) -> None:
        """The browser's first sealed frame: the keys agree. Say who this PC is."""
        if msg.get("t") != "hi":
            await self._drop(link)
            return
        said = msg.get("browser")
        link.browser = store.clean_name(said if isinstance(said, str) else "") or "A browser"
        link.since = time.time()
        link.ready = True
        await self._send(ws, link, {"t": "ready", "name": store.name_of(self.home), "device": self._device()})

    async def _request(self, ws, link: Link, msg: dict) -> None:
        rid = msg.get("id")
        method = str(msg.get("method") or "GET").upper()
        path = str(msg.get("path") or "")
        why = policy.refused(method, path)
        if why:
            await self._reply(ws, link, rid, 403, {"detail": why})
            return
        try:
            body = crypto.unb64(msg["body"]) if isinstance(msg.get("body"), str) else None
        except Exception:                                   # noqa: BLE001
            await self._reply(ws, link, rid, 400, {"detail": "That request arrived damaged. Try again."})
            return
        headers = {}
        if isinstance(msg.get("ctype"), str):
            headers["Content-Type"] = msg["ctype"][:200]
        try:
            r = await self._http.request(method, path, content=body, headers=headers)
        except Exception:                                   # noqa: BLE001
            await self._reply(ws, link, rid, 502, {"detail": "Primnox on your PC didn’t answer. Check it’s still running."})
            return
        if len(r.content) > MAX_REPLY_BYTES:
            await self._reply(ws, link, rid, 413, {
                "detail": "That’s too large to send to Primnox Web. Open it on the PC instead."})
            return
        out = {"t": "res", "id": rid, "status": r.status_code, "body": crypto.b64(r.content)}
        ctype = r.headers.get("content-type")
        if ctype:
            out["ctype"] = ctype
        disp = r.headers.get("content-disposition")
        if disp:
            out["disposition"] = disp
        await self._send(ws, link, out)

    async def _reply(self, ws, link: Link, rid, status: int, obj: dict) -> None:
        import json
        await self._send(ws, link, {"t": "res", "id": rid, "status": status, "ctype": "application/json",
                                    "body": crypto.b64(json.dumps(obj).encode("utf-8"))})

    async def _tunnel(self, ws, link: Link, msg: dict) -> None:
        from websockets.asyncio.client import connect
        tid = str(msg.get("id") or "")
        path = str(msg.get("path") or "")
        if not tid or tid in link.tunnels:
            return
        if policy.socket_refused(path):
            await self._send(ws, link, {"t": "ws_close", "id": tid, "code": 1008})
            return
        q: asyncio.Queue = asyncio.Queue()
        link.tunnels[tid] = q
        local = "ws" + self.local[len("http"):] + path
        try:
            async with connect(local, origin=policy.ORIGIN, subprotocols=local_key.protocols(), proxy=None,
                               max_size=MAX_FRAME, open_timeout=10) as lws:
                await self._send(ws, link, {"t": "ws_open", "id": tid})

                async def up() -> None:
                    while True:
                        item = await q.get()
                        if item is None:
                            await lws.close()
                            return
                        await lws.send(item)

                pump = asyncio.create_task(up())
                try:
                    async for data in lws:
                        if isinstance(data, bytes):
                            data = data.decode("utf-8", "replace")
                        await self._send(ws, link, {"t": "ws_msg", "id": tid, "data": data})
                finally:
                    pump.cancel()
                code = lws.close_code or 1000
        except asyncio.CancelledError:
            raise
        except Exception:                                   # noqa: BLE001
            code = 1011
        finally:
            link.tunnels.pop(tid, None)
        with contextlib.suppress(Exception):
            await self._send(ws, link, {"t": "ws_close", "id": tid, "code": code})

    async def _send(self, ws, link: Link, obj: dict) -> None:
        if link.session is None or self.links.get(link.id) is not link:
            return
        # A browser that leaves has its requests cancelled. Cancelled halfway through a frame, one left the
        # relay waiting for the rest, and nothing got through to any other browser: a frame begun is finished.
        step = asyncio.create_task(self._seal_and_send(ws, link, obj))
        self._sending.add(step)
        step.add_done_callback(self._sending.discard)
        await asyncio.shield(step)

    async def _seal_and_send(self, ws, link: Link, obj: dict) -> None:
        # Seal and send as one step: the other end checks the counters arrive in order.
        async with link.lock:
            if self.links.get(link.id) is not link:         # it left while this waited its turn
                return
            frame = _json({"t": "to", "link": link.id, "data": link.session.seal(obj)})
            await ws.send(frame if len(frame) <= PIECE else
                          [frame[i:i + PIECE] for i in range(0, len(frame), PIECE)])

    def _spawn(self, link: Link, coro) -> None:
        task = asyncio.create_task(coro)
        link.tasks.add(task)
        task.add_done_callback(link.tasks.discard)

    def _cancel(self, link: Link) -> None:
        for q in link.tunnels.values():
            q.put_nowait(None)
        for task in list(link.tasks):
            task.cancel()

    async def _dismiss(self, link: Link) -> None:
        """Disconnected at this PC. The browser is told: a link that only closes looks like a lost
        connection to it, and it was back a second later."""
        self._cancel(link)
        ws = self._ws
        if ws is not None and link.ready:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._send(ws, link, {"t": "bye"}), BYE_S)
        await self._drop(link)

    async def _drop(self, link: Link) -> None:
        if self.links.pop(link.id, None) is None:
            return
        self._cancel(link)
        ws = self._ws
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.send(_json({"t": "drop", "link": link.id}))

    async def _drop_all(self) -> None:
        for link in list(self.links.values()):
            self._cancel(link)
        self.links.clear()


def _json(obj: dict) -> str:
    import json
    return json.dumps(obj, separators=(",", ":"))


def _parse(raw) -> dict | None:
    import json
    try:
        v = json.loads(raw)
    except Exception:                                       # noqa: BLE001
        return None
    return v if isinstance(v, dict) else None


# ── the one connector this process runs ──────────────────────────────────────

_current: Connector | None = None
_guard = threading.Lock()


def current() -> Connector | None:
    return _current


def apply(home: Path) -> None:
    """Start or stop the connector to match the switch in remote.json."""
    global _current
    with _guard:
        on = store.load(home)["enabled"]
        if on and _current is not None and not _current.running:
            _current = None                                 # it ended by itself: switching it on again has to work
        if on and _current is None:
            _current = Connector(home)
            _current.start()
        elif not on and _current is not None:
            _current.stop()
            _current = None


def restart(home: Path) -> None:
    """After a rename: the relay learns a PC's name when it connects."""
    global _current
    with _guard:
        if _current is not None:
            _current.stop()
            _current = None
    apply(home)


def shutdown() -> None:
    global _current
    with _guard:
        if _current is not None:
            _current.stop()
            _current = None
