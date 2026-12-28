"""Remote control (primnox2/remote/): the seal, what a browser using this PC
may ask, the switch in Settings, and a link from hello to answered request.

The relay itself is tested in web/server/src/relay.test.ts; here the
connector is driven with a stand-in for the relay socket and for this PC's
own backend, so each test can see every frame it sends."""
import asyncio
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.remote import connector as conn_mod
from primnox2.remote import crypto, policy, routes as remote_routes, store


# ── the seal ─────────────────────────────────────────────────────────────────

def _ends(secret=b"k" * 32):
    nw, nd = b"w" * 16, b"d" * 16
    return crypto.Session(secret, nw, nd, "web"), crypto.Session(secret, nw, nd, "desk")


def test_a_frame_opens_on_the_other_side_only():
    web, desk = _ends()
    frame = web.seal({"t": "req", "id": 1})
    assert desk.open(frame) == {"t": "req", "id": 1}
    back = desk.seal({"t": "res", "id": 1})
    assert web.open(back)["t"] == "res"
    # A side can't open its own frames: each direction has its own key.
    other_web, _ = _ends()
    with pytest.raises(crypto.SealError):
        other_web.open(other_web.seal({"t": "x"}))


def test_a_replayed_or_reordered_frame_is_refused():
    web, desk = _ends()
    a, b = web.seal({"n": 1}), web.seal({"n": 2})
    with pytest.raises(crypto.SealError):
        desk.open(b)                 # skipped one
    assert desk.open(a)["n"] == 1
    with pytest.raises(crypto.SealError):
        desk.open(a)                 # the same one again
    assert desk.open(b)["n"] == 2


def test_a_tampered_frame_or_wrong_key_is_refused():
    web, desk = _ends()
    frame = web.seal({"t": "req"})
    raw = bytearray(crypto.unb64(frame[3:]))
    raw[-1] ^= 1
    with pytest.raises(crypto.SealError):
        desk.open("s1." + crypto.b64(bytes(raw)))
    web2, _ = _ends(b"x" * 32)
    _, desk2 = _ends()
    with pytest.raises(crypto.SealError):
        desk2.open(web2.seal({"t": "req"}))


def test_the_browser_side_derives_the_same_frames():
    """frontend/tests/remote-seal.test.ts checks this exact frame, so the two halves stay in step."""
    web, _ = _ends(bytes(range(32)))
    assert web.seal({"t": "hi"}) == "s1.AAAAAAAAAAAAAAAAs3k+UN1/N82Z7lY8BXdrIUTXggZdb3z7ttY="


def test_both_ends_of_a_key_exchange_reach_the_same_secret():
    a, a_pub = crypto.new_key()
    b, b_pub = crypto.new_key()
    assert len(a_pub) == 65 and crypto.shared(a, b_pub) == crypto.shared(b, a_pub)
    with pytest.raises(crypto.SealError):
        crypto.shared(a, b"not a key")


# ── what a browser using this PC may ask ─────────────────────────────────────

@pytest.mark.parametrize("method, path", [
    ("POST", "/remote/enable"), ("GET", "/remote"), ("POST", "/remote/disconnect"),
    ("POST", "/account/signout"), ("POST", "/account/backup/disable"), ("GET", "/account/oauth/callback?code=1"),
    ("POST", "/vault/phrase"), ("POST", "/vault/disable"),
    ("GET", "/models/export"), ("POST", "/models/import"),
    ("POST", "/models/clis/claude/install"), ("POST", "/code/sessions/abc/page"), ("POST", "/integrations/google/authorize"),
    ("GET", "/conversations/../remote"), ("GET", "/code//x"), ("GET", "/x/%2e%2e/remote"),
    ("TRACE", "/health"), ("GET", "relative"),
    # The same addresses with letters written as codes, which the backend reads as the letters.
    ("GET", "/%76ault/words"), ("GET", "/remot%65"), ("POST", "/account/%62ackup/disable"),
    ("GET", "/models/expor%74"), ("GET", "/%2E%2E/remote"),
])
def test_what_stays_on_the_pc(method, path):
    why = policy.refused(method, path)
    assert why and why.endswith(".")


@pytest.mark.parametrize("method, path", [
    ("GET", "/conversations"), ("POST", "/conversations/c1/turns"), ("GET", "/code/sessions"),
    ("POST", "/code/sessions"), ("POST", "/permissions/req_1"), ("GET", "/account"),
    ("GET", "/vault"), ("GET", "/models"), ("POST", "/models/OpenRouter/activate"),
    ("GET", "/search?q=a%2Fb"), ("POST", "/models/My%20model%20100%25/activate"),
])
def test_what_a_browser_using_this_pc_can_do(method, path):
    assert policy.refused(method, path) is None


def test_only_the_event_stream_and_terminals_open_as_sockets():
    assert policy.socket_refused("/ws") is None
    assert policy.socket_refused("/code/sessions/conv_1/pty?tab=2") is None
    assert policy.socket_refused("/code/sessions/../pty")
    assert policy.socket_refused("/other")


def test_the_server_refuses_it_again_for_the_remote_origin():
    c = TestClient(app)
    r = c.post("/remote/disable", headers={"Origin": policy.ORIGIN})
    assert r.status_code == 403 and r.json()["detail"] == "Remote control can only be changed on the PC itself."
    r = c.get("/models/export", headers={"Origin": policy.ORIGIN})
    assert r.status_code == 403
    assert c.get("/health", headers={"Origin": policy.ORIGIN}).status_code == 200


# ── Settings on the PC ───────────────────────────────────────────────────────

@pytest.fixture
def started(monkeypatch):
    """What the routes asked the connector to do, instead of it connecting anywhere."""
    calls = []
    monkeypatch.setattr(conn_mod, "apply", lambda h: calls.append(store.load(h)["enabled"]))
    monkeypatch.setattr(conn_mod, "restart", lambda h: calls.append("restart"))
    return calls


@pytest.fixture
def home(tmp_path, monkeypatch, started):
    monkeypatch.setattr(remote_routes, "_home", lambda: tmp_path)
    return tmp_path


def test_turning_it_on_needs_a_signed_in_account(home, started, monkeypatch):
    c = TestClient(app)
    r = c.post("/remote/enable")
    assert r.status_code == 400 and r.json()["detail"].startswith("Sign in to your Primnox account")
    monkeypatch.setattr(remote_routes, "_signed_in", lambda h: True)
    r = c.post("/remote/enable")
    assert r.status_code == 200 and r.json()["enabled"] is True
    assert started == [True]
    assert c.post("/remote/disable").json()["enabled"] is False and started == [True, False]


def test_renaming(home, started):
    c = TestClient(app)
    v = c.post("/remote/name", json={"name": "  Desk\u0007 PC  "}).json()
    assert v["name"] == "Desk PC" and started == ["restart"]
    v = c.post("/remote/name", json={"name": ""}).json()
    assert v["name"] == store.default_name()


def test_a_damaged_file_means_off(tmp_path):
    (tmp_path / "remote.json").write_text("{not json", encoding="utf-8")
    assert store.load(tmp_path)["enabled"] is False


# ── a link, end to end ──────────────────────────────────────────────────────

class FakeRelay:
    """The relay socket the connector writes to: every frame it sends, kept."""

    def __init__(self):
        self.sent: list[dict] = []

    async def send(self, raw: str) -> None:
        self.sent.append(json.loads(raw))

    def frames(self, link):
        return [m["data"] for m in self.sent if m.get("t") == "to" and m.get("link") == link]


def _connector(home, handler):
    c = conn_mod.Connector(home, token=lambda: "tok", local="http://127.0.0.1:4109", server="http://relay")
    c._device = lambda: "pc-device-0001"
    c._http = httpx.AsyncClient(base_url="http://127.0.0.1:4109", transport=httpx.MockTransport(handler),
                                headers={"Origin": policy.ORIGIN})
    return c


async def _open(c, relay, link, browser="Chrome on Windows"):
    """Hello both ways and the browser's hi, as the browser does; the browser's session."""
    c._ws = relay
    await c._on(relay, {"t": "open", "link": link})
    private, public = crypto.new_key()
    nw = b"n" * 16
    await c._on(relay, {"t": "from", "link": link,
                        "data": crypto.hello({"pub": crypto.b64(public), "nonce": crypto.b64(nw)})})
    reply = crypto.read_hello(relay.frames(link)[-1])
    web = crypto.Session(crypto.shared(private, crypto.unb64(reply["pub"])), nw, crypto.unb64(reply["nonce"]), "web")
    await c._on(relay, {"t": "from", "link": link, "data": web.seal({"t": "hi", "browser": browser})})
    return web


def test_a_link_says_who_the_pc_is_then_answers_a_request(tmp_path):
    seen = []

    def backend(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, req.url.path, req.headers.get("origin"), req.content))
        return httpx.Response(200, json={"sessions": []})

    async def go():
        c = _connector(tmp_path, backend)
        relay = FakeRelay()
        web = await _open(c, relay, "lnk_1")
        ready = web.open(relay.frames("lnk_1")[-1])
        assert ready == {"t": "ready", "name": store.name_of(tmp_path), "device": "pc-device-0001"}
        await c._on(relay, {"t": "from", "link": "lnk_1", "data": web.seal(
            {"t": "req", "id": 7, "method": "POST", "path": "/code/sessions?x=1",
             "ctype": "application/json", "body": crypto.b64(b'{"folder":"C:/w"}')})})
        await asyncio.gather(*c.links["lnk_1"].tasks)
        res = web.open(relay.frames("lnk_1")[-1])
        assert res["t"] == "res" and res["id"] == 7 and res["status"] == 200
        assert json.loads(crypto.unb64(res["body"])) == {"sessions": []}
        assert seen == [("POST", "/code/sessions", policy.ORIGIN, b'{"folder":"C:/w"}')]
        # Nothing readable crossed the relay after the hellos.
        assert all("sessions" not in f and "folder" not in f for f in relay.frames("lnk_1"))
        await c._http.aclose()

    asyncio.run(go())


def test_a_refused_request_never_reaches_the_backend(tmp_path):
    def backend(req):
        raise AssertionError("should not be asked")

    async def go():
        c = _connector(tmp_path, backend)
        relay = FakeRelay()
        web = await _open(c, relay, "lnk_1")
        web.open(relay.frames("lnk_1")[-1])
        await c._on(relay, {"t": "from", "link": "lnk_1", "data": web.seal(
            {"t": "req", "id": 1, "method": "POST", "path": "/remote/disable"})})
        await asyncio.gather(*c.links["lnk_1"].tasks)
        res = web.open(relay.frames("lnk_1")[-1])
        assert res["status"] == 403
        assert json.loads(crypto.unb64(res["body"]))["detail"] == "Remote control can only be changed on the PC itself."
        await c._http.aclose()

    asyncio.run(go())


def test_a_bad_hello_or_a_forged_frame_gets_nothing(tmp_path):
    def backend(req):
        raise AssertionError("should not be asked")

    async def go():
        c = _connector(tmp_path, backend)
        relay = FakeRelay()
        c._ws = relay
        await c._on(relay, {"t": "open", "link": "lnk_1"})
        await c._on(relay, {"t": "from", "link": "lnk_1", "data": crypto.hello({"pub": "AAAA", "nonce": "x"})})
        assert "lnk_1" not in c.links and {"t": "drop", "link": "lnk_1"} in relay.sent

        # A good hello, then a frame sealed with other keys: dropped, unanswered.
        await c._on(relay, {"t": "open", "link": "lnk_2"})
        _, public = crypto.new_key()
        await c._on(relay, {"t": "from", "link": "lnk_2",
                            "data": crypto.hello({"pub": crypto.b64(public), "nonce": crypto.b64(b"n" * 16)})})
        nd = crypto.unb64(crypto.read_hello(relay.frames("lnk_2")[-1])["nonce"])
        forger = crypto.Session(b"z" * 32, b"n" * 16, nd, "web")
        await c._on(relay, {"t": "from", "link": "lnk_2", "data": forger.seal({"t": "hi"})})
        assert "lnk_2" not in c.links and {"t": "drop", "link": "lnk_2"} in relay.sent
        await c._http.aclose()

    asyncio.run(go())


def test_one_browser_too_many_is_told_no(tmp_path):
    # Its "open" was ignored, and the browser waited out its whole time limit.
    async def go():
        c = _connector(tmp_path, lambda r: httpx.Response(200))
        relay = FakeRelay()
        for i in range(conn_mod.MAX_LINKS + 1):
            await c._on(relay, {"t": "open", "link": f"lnk_{i}"})
        last = f"lnk_{conn_mod.MAX_LINKS}"
        assert len(c.links) == conn_mod.MAX_LINKS and last not in c.links
        assert relay.sent == [{"t": "drop", "link": last}]
        # Room again once one closes.
        await c._on(relay, {"t": "closed", "link": "lnk_0"})
        await c._on(relay, {"t": "open", "link": "lnk_new"})
        assert "lnk_new" in c.links
        await c._http.aclose()

    asyncio.run(go())


def test_the_pc_lists_who_is_using_it_and_sends_one_off(tmp_path):
    async def go():
        c = _connector(tmp_path, lambda r: httpx.Response(200))
        c._loop = asyncio.get_running_loop()
        relay = FakeRelay()
        await c._on(relay, {"t": "open", "link": "lnk_0"})      # it hasn't said who it is: not listed yet
        first, second = await _open(c, relay, "lnk_1"), await _open(c, relay, "lnk_2", "Safari\u0007 on   iOS")
        for web, link in ((first, "lnk_1"), (second, "lnk_2")):
            web.open(relay.frames(link)[-1])
        here = c.view()["browsers"]
        assert [(b["id"], b["name"]) for b in here] == [("lnk_1", "Chrome on Windows"), ("lnk_2", "Safari on iOS")]
        assert time.time() - 5 < here[0]["since"] <= here[1]["since"] and c.view()["browsers_connected"] == 2

        c.disconnect("lnk_1")
        # Gone from the list in the same answer, and nothing it asks from then on is done.
        assert [b["id"] for b in c.view()["browsers"]] == ["lnk_2"]
        await asyncio.sleep(0.05)
        # Told, before the link goes: one that only closed was back a second later.
        assert first.open(relay.frames("lnk_1")[-1]) == {"t": "bye"}
        assert relay.sent[-1] == {"t": "drop", "link": "lnk_1"}
        assert "lnk_1" not in c.links and "lnk_2" in c.links
        c.disconnect("lnk_1")                                   # pressed twice, or it had just left
        c.disconnect()
        await asyncio.sleep(0.05)
        assert c.links == {} and second.open(relay.frames("lnk_2")[-1]) == {"t": "bye"}
        await c._http.aclose()

    asyncio.run(go())


def test_what_a_browser_sent_off_still_asks_is_not_done(tmp_path):
    async def go():
        c = _connector(tmp_path, lambda r: pytest.fail("should not be asked"))
        c._loop = asyncio.get_running_loop()
        relay = FakeRelay()
        web = await _open(c, relay, "lnk_1")
        async with c.links["lnk_1"].lock:                       # a file is on its way to it
            c.disconnect("lnk_1")
            await c._on(relay, {"t": "from", "link": "lnk_1", "data": web.seal(
                {"t": "req", "id": 1, "method": "POST", "path": "/conversations"})})
            assert not c.links["lnk_1"].tasks
        await asyncio.sleep(0.05)
        assert c.links == {}
        await c._http.aclose()

    asyncio.run(go())


def test_disconnecting_from_settings(home, monkeypatch):
    asked = []

    class Live:
        def disconnect(self, link_id):
            asked.append(link_id)

        def view(self):
            return {"state": "online", "error": None, "online_since": 1.0, "browsers_connected": 0, "browsers": []}

    c = TestClient(app)
    monkeypatch.setattr(conn_mod, "current", lambda: None)
    assert c.get("/remote").json()["connection"]["browsers"] == []
    monkeypatch.setattr(conn_mod, "current", Live)
    assert c.post("/remote/disconnect", json={"browser": "lnk_1"}).status_code == 200
    assert c.post("/remote/disconnect", json={}).status_code == 200
    assert c.post("/remote/disconnect").status_code == 200
    assert asked == ["lnk_1", None, None]
