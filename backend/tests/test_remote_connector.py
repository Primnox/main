"""The remote-control connector reaches this PC's own backend (remote/connector.py)."""
import asyncio
import json
import threading
import time

import pytest

from primnox2.remote import connector
from primnox2.remote.connector import local_address


def test_the_connector_reaches_this_pcs_backend_on_the_port_it_was_started_on():
    # The shell starts the backend on 4109 or, when that is taken, a free port (PRIMNOX2_PORT).
    assert local_address({"PRIMNOX2_PORT": "51234"}) == "http://127.0.0.1:51234"
    assert local_address({}) == "http://127.0.0.1:4109"
    assert local_address({"PRIMNOX2_REMOTE_LOCAL": "http://127.0.0.1:9/", "PRIMNOX2_PORT": "51234"}) == "http://127.0.0.1:9"


def test_the_largest_reply_it_sends_fits_the_relays_frame():
    # 10 MiB passed the check, came to 17.8 sealed, and the relay closed the PC's socket on it.
    from primnox2.remote import connector, crypto
    session = crypto.Session(b"s" * 32, b"w" * 16, b"d" * 16)
    frame = session.seal({"t": "res", "id": 10**9, "status": 200, "ctype": "application/octet-stream", "disposition": "x" * 500,
                          "body": crypto.b64(b"\0" * connector.MAX_REPLY_BYTES)})
    assert len(frame) + 200 < connector.MAX_FRAME


# ── what goes wrong around it ────────────────────────────────────────────────
# A real socket to a small relay, since what these are about is how a connection starts and ends.

class Relay:
    """Lets PCs in, or does with them what a test says, and keeps what each said first."""

    def __init__(self, answer=None):
        self.hellos: list[dict] = []
        self.answer = answer or (lambda n, hello: None)

    async def __call__(self, ws):
        import json
        hello = json.loads(await ws.recv())
        self.hellos.append(hello)
        verdict = self.answer(len(self.hellos), hello)
        if verdict:
            code, words = verdict
            if words:
                await ws.send(json.dumps({"t": "error", "message": words}))
            await ws.close(code)
            return
        await ws.send('{"t":"ready"}')
        await ws.wait_closed()


@pytest.fixture
def relay_at():
    """Starts a relay on a thread of its own; gives its address."""
    stops = []

    def start(relay):
        from websockets.asyncio.server import serve
        up, box = threading.Event(), {}

        def run():
            async def go():
                box["stop"], box["loop"] = asyncio.Event(), asyncio.get_running_loop()
                async with serve(relay, "127.0.0.1", 0) as server:
                    box["port"] = server.sockets[0].getsockname()[1]
                    up.set()
                    await box["stop"].wait()
            asyncio.run(go())

        t = threading.Thread(target=run, daemon=True)
        t.start()
        assert up.wait(5)
        stops.append((box, t))
        return f"http://127.0.0.1:{box['port']}"

    yield start
    for box, t in stops:
        box["loop"].call_soon_threadsafe(box["stop"].set)
        t.join(5)


@pytest.fixture
def pc(tmp_path):
    made = []

    def make(server, token=lambda: "tok", **kw):
        c = connector.Connector(tmp_path, token=token, server=server, **kw)
        c._device = lambda: "pc-device-0001"
        made.append(c)
        return c

    yield make
    for c in made:
        c.stop()


def until(what, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.01)
    return False


def test_a_sign_in_that_could_not_be_read_once_is_tried_again(relay_at, pc):
    # The keychain refused one read: the thread ended, and the switch said on while nothing tried again.
    asked = []

    def token():
        asked.append(1)
        if len(asked) == 1:
            raise OSError("the credential store is busy")
        return "tok"

    c = pc(relay_at(Relay()), token)
    c.start()
    assert until(lambda: c.state == "online"), c.view()


def test_a_pc_that_starts_offline_is_not_told_to_sign_in(relay_at, pc):
    here = []
    c = pc(relay_at(Relay()), lambda: "tok" if here else "")
    c._signed_in, c._why_no_token = (lambda: True), (lambda: "auth_unreachable")
    c.start()
    assert until(lambda: c.error)
    assert c.state == "connecting" and c.error == "Primnox’s sign-in service can’t be reached. Primnox keeps trying."
    here.append(1)
    assert until(lambda: c.state == "online")


def test_nobody_signed_in_is_said_and_signing_in_is_enough(relay_at, pc, monkeypatch):
    monkeypatch.setattr(connector, "SIGNED_OUT_S", 0.05)
    who = []
    c = pc(relay_at(Relay()), lambda: "tok" if who else "")
    c.start()
    assert until(lambda: c.state == "signed_out") and c.error.startswith("Sign in to your Primnox account")
    who.append(1)
    assert until(lambda: c.state == "online")


def test_the_relays_own_words_are_shown(relay_at, pc):
    words = "This account already has 4 PCs connected. Turn off remote control on one of them first."
    c = pc(relay_at(Relay(lambda n, hello: (4005, words))))
    c.start()
    assert until(lambda: c.error) and c.error == words


def test_a_refused_token_is_not_offered_again(relay_at, pc):
    # Judged by this PC's clock it was still good, so it was offered for as long as the clock was behind.
    dropped = []
    relay = Relay(lambda n, hello: (4004, "Your sign-in has expired. Sign in to Primnox again.") if hello["token"] == "old" else None)
    c = pc(relay_at(relay), lambda: "new" if dropped else "old")
    c._token_refused = lambda: dropped.append(1)
    c.start()
    assert until(lambda: c.state == "online") and [h["token"] for h in relay.hellos] == ["old", "new"]


def test_a_copy_that_was_replaced_waits_its_turn(relay_at, pc, monkeypatch):
    # Two copies threw each other off once a second, and every browser with them.
    monkeypatch.setattr(connector, "STANDBY_S", 0.05)
    relay = Relay(lambda n, hello: {1: (4000, None), 2: (4006, None)}.get(n))
    c = pc(relay_at(relay))
    c.start()
    assert until(lambda: len(relay.hellos) >= 2) and until(lambda: c.state == "online")
    assert [h.get("standby") for h in relay.hellos] == [None, True, True]


def test_a_replaced_copy_says_so_and_leaves_the_other_alone(relay_at, pc):
    relay = Relay(lambda n, hello: (4000, None))
    c = pc(relay_at(relay))
    c.start()
    assert until(lambda: c.error == connector.ANOTHER_COPY)
    time.sleep(1.2)                                          # it used to be back within the second
    assert len(relay.hellos) == 1


def test_switching_it_on_starts_one_that_had_ended(tmp_path, monkeypatch):
    from primnox2.remote import store
    store.set_enabled(tmp_path, True)
    started = []

    class Quiet(connector.Connector):
        def start(self):
            started.append(self)

    monkeypatch.setattr(connector, "Connector", Quiet)
    monkeypatch.setattr(connector, "_current", Quiet(tmp_path))      # never ran: as one whose thread is gone
    connector.apply(tmp_path)
    assert len(started) == 1 and connector.current() is started[0]


def test_a_proxy_on_this_pc_is_not_asked_for_this_pc(tmp_path, monkeypatch):
    # With one set, the PC showed as online and answered every browser 502.
    from websockets.asyncio.server import serve
    for name in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)

    said: list[dict] = []                                    # to the browser, before the seal

    async def go():
        async def own(ws):                                   # this PC's backend: its event stream
            await ws.send("hello")
            await ws.wait_closed()

        async def health(connection, request):
            return connection.respond(200, "fine") if request.path == "/health" else None

        async with serve(own, "127.0.0.1", 0, process_request=health) as server:
            local = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            c = connector.Connector(tmp_path, token=lambda: "", local=local, server="http://127.0.0.1:9")
            c._stop = asyncio.Event()
            main = asyncio.create_task(c._main())            # makes the client it asks with
            while c._http is None:
                await asyncio.sleep(0.01)

            async def keep(ws, link, obj):
                said.append(obj)
            monkeypatch.setattr(c, "_send", keep)
            link = connector.Link("lnk_1")
            await c._request(None, link, {"id": 1, "method": "GET", "path": "/health"})
            tunnel = asyncio.create_task(c._tunnel(None, link, {"id": "t1", "path": "/ws"}))
            for _ in range(300):
                if len(said) >= 3:
                    break
                await asyncio.sleep(0.01)
            tunnel.cancel()
            c._stop.set()
            await main

    asyncio.run(go())
    assert said[0]["status"] == 200
    assert [m["t"] for m in said[1:3]] == ["ws_open", "ws_msg"] and said[2]["data"] == "hello"


def test_a_large_frame_leaves_room_for_the_pings(tmp_path):
    # In one piece, a file on a slow line held this PC's pong back until the relay hung up on it.
    from primnox2.remote import crypto
    sent = []

    class Socket:
        async def send(self, frame):
            sent.append(frame)

    async def go():
        c = connector.Connector(tmp_path, token=lambda: "", server="http://relay")
        link = c.links["lnk_1"] = connector.Link("lnk_1")
        link.session = crypto.Session(b"s" * 32, b"w" * 16, b"d" * 16)
        await c._send(Socket(), link, {"t": "res", "id": 1, "body": "x" * 400_000})
        await c._send(Socket(), link, {"t": "res", "id": 2, "body": "x"})

    asyncio.run(go())
    assert isinstance(sent[0], list) and max(map(len, sent[0])) <= connector.PIECE
    assert '"link":"lnk_1"' in "".join(sent[0]) and isinstance(sent[1], str)


def test_a_browser_that_leaves_mid_file_does_not_take_the_others_with_it(tmp_path):
    # Its answer was cancelled between two pieces. The relay went on waiting for the rest of that frame, and
    # nothing for any other browser got through until the PC connected again.
    import socket as sockets

    from websockets.asyncio.client import connect
    from websockets.asyncio.server import serve

    from primnox2.remote import crypto

    async def go():
        got, read = [], asyncio.Event()

        async def relay(ws):
            await read.wait()
            async for raw in ws:
                got.append(json.loads(raw)["link"])

        # Small buffers: loopback would take the whole file at once, and there would be no halfway.
        listener = sockets.socket()
        listener.setsockopt(sockets.SOL_SOCKET, sockets.SO_RCVBUF, 8192)
        listener.bind(("127.0.0.1", 0))
        async with serve(relay, sock=listener, max_size=None, max_queue=1):
            line = sockets.create_connection(listener.getsockname())
            line.setsockopt(sockets.SOL_SOCKET, sockets.SO_SNDBUF, 8192)
            async with connect("ws://127.0.0.1", sock=line, max_size=None) as ws:
                c = connector.Connector(tmp_path, token=lambda: "", server="http://relay")
                for name in ("leaves", "stays"):
                    link = c.links[name] = connector.Link(name)
                    link.session = crypto.Session(b"s" * 32, b"w" * 16, b"d" * 16)
                c._spawn(c.links["leaves"], c._send(ws, c.links["leaves"], {"t": "res", "body": "x" * 3_000_000}))
                await asyncio.sleep(0.2)
                halfway = bool(c.links["leaves"].tasks)
                await c._on(ws, {"t": "closed", "link": "leaves"})
                await asyncio.sleep(0)
                read.set()                                      # before anything can fail, or the relay waits for good
                assert halfway
                await asyncio.wait_for(c._send(ws, c.links["stays"], {"t": "res", "body": "x"}), 5)
                for _ in range(100):
                    if "stays" in got:
                        break
                    await asyncio.sleep(0.02)
        assert got == ["leaves", "stays"]

    asyncio.run(go())
