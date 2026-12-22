"""The steps of a turn share a connection to the provider (primnox2/models/keep_alive.py). A real server
that counts the connections made to it; everything goes through the gateway's own `_open`."""
from __future__ import annotations

import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from primnox2.models import gateway, keep_alive, local_slots


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(keep_alive, "KEEPS", {"http"})      # https in life; the pool is the same
    for name in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.delenv(name, raising=False)
    seen = {"connections": 0, "asked": [], "do": "stream"}

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            seen["connections"] += 1
            super().setup()

        def _chunk(self, data: bytes):
            self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            seen["asked"].append((body, self.headers.get("Authorization")))
            do = seen["do"]
            if do == "vanish":
                self.close_connection = True
                self.connection.shutdown(socket.SHUT_RDWR)
                return
            self.send_response(429 if do == "limit" else 200)
            if do in ("limit", "plain"):
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")
                return
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self._chunk(b'data: {"content": "one"}\n\n')
            if do == "hang":
                self.wfile.flush()
                time.sleep(3)
            self._chunk(b"data: [DONE]\n\n")
            self._chunk(b"")
            if do == "then close":
                self.close_connection = True

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{server.server_port}/v1/chat"
    yield seen
    keep_alive.close_all()
    server.shutdown()


def ask(provider, words=b"hi", key="k"):
    """One step as the gateway takes it: read to [DONE], and no further."""
    req = urllib.request.Request(provider["url"], data=words, headers={"Authorization": f"Bearer {key}"})
    lines = []
    with gateway._open(req, timeout=5) as resp:
        for raw in gateway._bounded_stream(resp, 5):
            lines.append(raw)
            if b"[DONE]" in raw:
                break
    time.sleep(0.05)            # a tool runs here; the last bytes are read meanwhile
    return b"".join(lines)


def test_the_steps_of_a_turn_share_a_connection(provider):
    for i in range(5):
        assert b"one" in ask(provider, f"step {i}".encode(), key=f"key-{i}")
    assert provider["connections"] == 1
    # The connection is shared; what is said on it is not.
    assert provider["asked"] == [(f"step {i}".encode(), f"Bearer key-{i}") for i in range(5)]


def test_a_refusal_keeps_it_too(provider):
    provider["do"] = "limit"
    for _ in range(2):
        with pytest.raises(urllib.error.HTTPError) as e:
            ask(provider)
        assert e.value.code == 429 and e.value.read() == b"{}"
        e.value.close()
    provider["do"] = "stream"
    ask(provider)
    assert provider["connections"] == 1


def test_one_the_provider_has_closed_is_not_used(provider):
    provider["do"] = "then close"
    ask(provider)
    time.sleep(0.2)
    ask(provider)
    assert len(provider["asked"]) == 2 and provider["connections"] == 2


def test_an_old_one_is_not_used(provider, monkeypatch):
    ask(provider)
    monkeypatch.setattr(keep_alive, "IDLE_S", 0.0)
    ask(provider)
    assert provider["connections"] == 2


def test_a_reply_that_was_stopped_leaves_nothing_behind(provider):
    ask(provider)
    provider["do"] = "hang"
    started = time.monotonic()
    req = urllib.request.Request(provider["url"], data=b"x")
    with pytest.raises(local_slots.Abandoned):
        def reply():
            with gateway._open(req, timeout=5) as resp:
                yield from gateway._bounded_stream(resp, 5)
        list(gateway.stoppable(reply(), lambda: time.monotonic() - started > 0.6))
    assert time.monotonic() - started < 2.5
    provider["do"] = "stream"
    assert ask(provider).count(b"one") == 1        # not the rest of the reply that was cut
    assert provider["connections"] == 2


def test_a_question_that_may_have_been_heard_is_never_asked_twice(provider):
    ask(provider)
    provider["do"] = "vanish"
    with pytest.raises(urllib.error.URLError):
        ask(provider, b"costs money")
    assert [w for w, _ in provider["asked"]].count(b"costs money") == 1


def test_a_reply_left_half_way_is_closed_so_it_is_not_paid_for(provider):
    provider["do"] = "hang"
    with gateway._open(urllib.request.Request(provider["url"], data=b"x"), timeout=5) as resp:
        resp.readline()
        started = time.monotonic()
    assert time.monotonic() - started < 0.1        # and nobody waits for that
    time.sleep(0.8)
    assert not any(keep_alive._idle.values())


def test_two_at_once_have_one_each(provider):
    provider["do"] = "stream"
    threads = [threading.Thread(target=ask, args=(provider, bytes([65 + i]))) for i in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(w for w, _ in provider["asked"]) == [bytes([65 + i]) for i in range(6)]
    assert sum(len(w) for w in keep_alive._idle.values()) <= keep_alive.MOST_IDLE


def test_everything_else_gets_a_connection_of_its_own(provider):
    provider["do"] = "plain"
    for _ in range(2):
        urllib.request.urlopen(urllib.request.Request(provider["url"], data=b"x"), timeout=5).read()
    assert provider["connections"] == 2 and not keep_alive._idle
