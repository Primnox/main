"""Stop takes effect while the model is saying nothing at all."""
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from primnox2.models import gateway, local_slots


class _Silent(BaseHTTPRequestHandler):
    """Answers 200, sends one line, then nothing."""
    release = threading.Event()

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"data: first\n")
        self.wfile.flush()
        self.release.wait(20)

    def log_message(self, *args):
        pass


@pytest.fixture
def silent_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Silent)
    server.daemon_threads = True
    _Silent.release = threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    _Silent.release.set()
    server.shutdown()


def test_stop_ends_a_silent_reply_within_seconds(silent_server):
    pressed = threading.Event()
    lines = []

    def read():
        resp = urllib.request.urlopen(silent_server, timeout=30)
        yield from gateway._bounded_stream(resp, 30)

    started = time.monotonic()
    threading.Timer(1.0, pressed.set).start()
    with pytest.raises(local_slots.Abandoned):
        for line in gateway.stoppable(read(), pressed.is_set):
            lines.append(line)
    assert lines == [b"data: first\n"]
    assert time.monotonic() - started < 6


def test_the_total_deadline_still_applies(silent_server):
    resp = urllib.request.urlopen(silent_server, timeout=30)
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        list(gateway._bounded_stream(resp, 1.0))
    assert time.monotonic() - started < 6


class _NoHeaders(BaseHTTPRequestHandler):
    """Says nothing at all, like the CLI bridge before the first word."""

    def do_GET(self):
        _Silent.release.wait(20)

    def log_message(self, *args):
        pass


def test_stop_ends_the_wait_before_anything_is_sent():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _NoHeaders)
    server.daemon_threads = True
    _Silent.release = threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    pressed = threading.Event()

    def read():
        yield gateway._open(f"http://127.0.0.1:{server.server_address[1]}/", timeout=30)

    try:
        started = time.monotonic()
        threading.Timer(1.0, pressed.set).start()
        with pytest.raises(local_slots.Abandoned):
            list(gateway.stoppable(read(), pressed.is_set))
        assert time.monotonic() - started < 6
    finally:
        _Silent.release.set()
        server.shutdown()
