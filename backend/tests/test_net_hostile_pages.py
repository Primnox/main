"""Pages made to hurt whoever fetches them: small ones that unpack into gigabytes, and ones that never
finish. The address of a fetch comes from the model, whose input can come from another web page."""
from __future__ import annotations

import gzip
import threading
import time
import tracemalloc
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from primnox2.integrations import net

TEXT = b"<p>Hello there.</p>" * 5000


def _bomb(megabytes: int) -> bytes:
    pack = zlib.compressobj(9, zlib.DEFLATED, 31)
    return b"".join(pack.compress(bytes(2**20)) for _ in range(megabytes)) + pack.flush()


def _raw_deflate(data: bytes) -> bytes:
    pack = zlib.compressobj(9, zlib.DEFLATED, -15)
    return pack.compress(data) + pack.flush()


PAGES = {
    "/plain": (None, TEXT),
    "/gzip": ("gzip", gzip.compress(TEXT)),
    "/twice": ("gzip, gzip", gzip.compress(gzip.compress(TEXT))),
    "/deflate": ("deflate", zlib.compress(TEXT)),
    "/raw-deflate": ("deflate", _raw_deflate(TEXT)),
    "/cut": ("gzip", gzip.compress(TEXT)[:-30]),
    "/unasked": ("br", b"not text"),
    "/not-gzip": ("gzip", b"this was never packed"),
    "/bomb": ("gzip", _bomb(300)),
    "/bomb-twice": ("gzip, gzip", gzip.compress(_bomb(300))),
    "/layers": (", ".join(["gzip"] * 3000), b"x"),
}


class _Site(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        try:
            if self.path == "/drip-headers":
                self.wfile.write(b"HTTP/1.1 200 OK\r\nX-Slow: ")
                self._drip()
            if self.path == "/round":
                time.sleep(0.4)
                self.send_response(302)
                self.send_header("Location", "/round")
                self.end_headers()
                return
            encoding, body = PAGES.get(self.path, (None, b""))
            self.send_response(200)
            if encoding:
                self.send_header("Content-Encoding", encoding)
            self.end_headers()
            if self.path == "/drip":
                self._drip()
            self.wfile.write(body)
        except OSError:
            pass

    def _drip(self):
        while True:
            self.wfile.write(b"a")
            self.wfile.flush()
            time.sleep(0.05)


@pytest.fixture
def site(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Site)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # The site stands in for a public one; what may be reached is test_net_guard's.
    monkeypatch.setattr(net, "_check_public", lambda _url: "127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "*")
    yield f"http://site.test:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("path", ["/plain", "/gzip", "/twice", "/deflate", "/raw-deflate"])
def test_a_page_reads_the_same_however_it_is_packed(site, path):
    resp, body = net.fetch_public(site + path, max_bytes=5_000_000)
    assert resp.status_code == 200 and body == TEXT


def test_a_page_cut_short_gives_what_arrived(site):
    _, body = net.fetch_public(site + "/cut", max_bytes=5_000_000)
    assert body and TEXT.startswith(body)


def test_a_packing_not_asked_for_is_left_as_it_came(site):
    assert net.fetch_public(site + "/unasked", max_bytes=100)[1] == b"not text"


@pytest.mark.parametrize("path", ["/not-gzip", "/layers"])
def test_a_page_that_cannot_be_unpacked_says_so(site, path):
    with pytest.raises(net.IntegrationError, match="site.test sent a page that couldn't be unpacked"):
        net.fetch_public(site + path, max_bytes=100)


@pytest.mark.parametrize("path", ["/bomb", "/bomb-twice"])
def test_a_small_page_cannot_fill_the_memory(site, path):
    tracemalloc.start()
    try:
        _, body = net.fetch_public(site + path, max_bytes=3_000_000)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert len(body) == 3_000_000
    assert peak < 20_000_000


@pytest.mark.parametrize("path", ["/drip", "/drip-headers", "/round"])
def test_a_page_that_never_finishes_is_stopped(site, path, monkeypatch):
    monkeypatch.setattr(net, "TOTAL_S", 1.0)
    began = time.monotonic()
    with pytest.raises(net.IntegrationError, match="site.test was still sending after 1 seconds"):
        net.fetch_public(site + path, max_bytes=3_000_000)
    assert time.monotonic() - began < 4


def test_nothing_is_left_running_after_a_fetch(site):
    before = threading.active_count()
    for _ in range(5):
        net.fetch_public(site + "/plain", max_bytes=100)
    time.sleep(0.3)
    assert not [t for t in threading.enumerate() if isinstance(t, threading.Timer)] and threading.active_count() <= before + 1
