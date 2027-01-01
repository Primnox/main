"""Blood Browser (integrations/blood.py): a page is looked at, and what opens it can reach the internet and nothing else."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import sys
import tarfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from primnox2.context import images
from primnox2.integrations import blood, net, web
from primnox2.tools.registry import ToolContext

CTX = ToolContext(conversation_id=None)
REAL = pytest.mark.skipif(sys.platform != "win32" or os.environ.get("PRIMNOX2_REAL_BLOOD") != "1", reason="fetches the browser and runs it on Windows")


def _jpeg(size=(1280, 1600)) -> bytes:
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", size, "teal").save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def browser(monkeypatch):
    """The browser answering at once. `asked`: what it was started with, and what stood in its files."""
    asked: list[dict] = []
    page = {"markdown": "# Ledger\n\nWhat the scripts wrote.", "data": {"title": "Ledger", "url": "https://example.com/ledger", "height": 4000},
            "screenshot": {"base64": base64.b64encode(_jpeg()).decode()}}
    end = {"code": 0, "said": ""}

    def run(work, arguments, should_cancel):
        asked.append({"arguments": arguments, **{f.name: f.read_text(encoding="utf-8") for f in work.iterdir() if f.is_file()}})
        (work / "page.json").write_text(json.dumps(page), encoding="utf-8")
        return end["code"], end["said"]
    monkeypatch.setattr(blood, "_run", run)
    monkeypatch.setattr(net, "_check_public", lambda url: "93.184.216.34")
    monkeypatch.setattr(images, "may_look", lambda *a: True)
    return asked, page, end


def test_a_page_is_shown_to_the_model_and_kept_in_the_chat(browser):
    from primnox2.assets import service as assets
    got = web._look_at_page({"url": "example.com/ledger"}, CTX)
    assert got["status"] == "success" and got["summary"] == "Ledger"
    [[says, picture]] = got["pictures"]
    assert says == "Ledger, part 1 of 3" and picture["mime"] == "image/jpeg"
    assert "What the scripts wrote." in got["output"] and "part 2" in got["output"]
    kept = assets.get(got["result_ref"])
    assert kept["original_name"] == "Ledger.jpg" and kept["source"] == "screenshot"


def test_a_model_that_reads_words_only_is_told_not_to_describe_it(browser, monkeypatch):
    monkeypatch.setattr(images, "may_look", lambda *a: False)
    got = web._look_at_page({"url": "https://example.com/ledger"}, CTX)
    assert "pictures" not in got and "Never say how the page looks" in got["output"] and got["result_ref"]


def test_an_incognito_chat_keeps_no_picture(browser, monkeypatch):
    monkeypatch.setattr(web.ephemeral, "is_incognito", lambda c: True)
    got = web._look_at_page({"url": "https://example.com/ledger"}, CTX)
    assert got["result_ref"] is None and got["pictures"] and "The user sees" not in got["output"]


def test_nothing_from_a_model_or_a_page_is_on_the_command_line(browser):
    """It goes through cmd.exe, where an & in an address would start a second command."""
    asked, *_ = browser
    web._look_at_page({"url": 'https://example.com/?a=1&calc.exe&b="%PATH%"', "part": 3}, CTX)
    [started] = asked
    line = " ".join(started["arguments"])
    assert "calc" not in line and "example.com" not in line and "--block-private-networks" in line
    assert started["url.txt"] == 'https://example.com/?a=1&calc.exe&b="%PATH%"\n'
    assert "3200" in started["scroll.json"]


@pytest.mark.parametrize("url", ["http://127.0.0.1:4109/memories", "http://localhost/", "http://169.254.169.254/latest", "http://192.168.1.1/", "file:///C:/Windows/win.ini",
                                 "https://me:secret@example.com/"])
def test_private_addresses_never_reach_the_browser(url, monkeypatch):
    monkeypatch.setattr(blood, "look", lambda *a: pytest.fail("it was opened"))
    assert web._look_at_page({"url": url}, CTX)["status"] == "error"


@pytest.mark.parametrize("code, said, words", [(4, "page 1: dns_failed: no address", "no site"), (4, "blocked: 10.0.0.1 is on a private network", "private network"),
                                               (5, "", "too long"), (6, "something else", "couldn't show")])
def test_what_went_wrong_is_said_in_words(browser, code, said, words):
    browser[2].update(code=code, said=said)
    got = web._look_at_page({"url": "https://example.com"}, CTX)
    assert got["status"] == "error" and words in got["output"]


def test_it_is_off_with_web_access(browser, monkeypatch):
    monkeypatch.setattr(web, "enabled", lambda: False)
    assert web._look_at_page({"url": "https://example.com"}, CTX)["summary"] == "web access is off"


# ── fetching it ──────────────────────────────────────────────────────────────
def _package(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return out.getvalue()


@pytest.fixture
def served(monkeypatch, tmp_path):
    """npm, answering with this."""
    import contextlib

    import httpx
    body = {"now": b""}

    @contextlib.contextmanager
    def stream(method, url, **_):
        assert url.startswith("https://registry.npmjs.org/") and blood.VERSION in url
        yield httpx.Response(200, content=body["now"], request=httpx.Request(method, url))
    monkeypatch.setattr(httpx, "stream", stream)
    monkeypatch.setattr(blood, "_folder", lambda: tmp_path / "browser" / "v")
    return body


def test_only_what_it_expects_is_ever_unpacked(served, monkeypatch, tmp_path):
    good = _package({"package/bin/blood-browser.exe": b"MZ", "package/LICENSE": b"MIT", "package/NOTICES.txt": b"n", "package/../../evil.txt": b"x"})
    served["now"] = good
    with pytest.raises(blood.CantLook, match="isn't the browser"):
        blood.program()
    assert not (tmp_path / "browser").exists()

    monkeypatch.setattr(blood, "SHA512", base64.b64encode(hashlib.sha512(good).digest()).decode())
    assert blood.program().read_bytes() == b"MZ"
    assert sorted(f.name for f in tmp_path.rglob("*") if f.is_file()) == ["LICENSE", "NOTICES.txt", "blood-browser.exe"]
    served["now"] = b"not fetched twice"
    assert blood.program().is_file()


# ── on Windows, as it is ─────────────────────────────────────────────────────
@REAL
def test_a_real_page_on_windows():
    seen = blood.look("https://example.com/")
    assert seen.title == "Example Domain" and "domain" in seen.words.lower()
    from PIL import Image
    with Image.open(io.BytesIO(seen.picture)) as im:
        assert im.size == (blood.WIDTH, blood.HEIGHT)
        low, high = im.convert("L").getextrema()
        assert high - low > 100, "the picture is blank"


@REAL
def test_in_its_container_it_finds_neither_files_nor_this_computer(tmp_path):
    """Without its own switch for that, so that it is the container that says no."""
    secret = tmp_path / "secret.html"
    secret.write_text("<h1>the person's own</h1>", encoding="utf-8")
    hits = []

    class Here(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<h1>this computer</h1>")

        def log_message(self, *a):
            pass
    server = HTTPServer(("127.0.0.1", 0), Here)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    import tempfile
    from pathlib import Path
    try:
        for n, url in enumerate((secret.as_uri(), f"http://127.0.0.1:{server.server_port}/")):
            work = Path(tempfile.mkdtemp(prefix="primnox-page-"))
            (work / "temp").mkdir()
            (work / "url.txt").write_text(url + "\n", encoding="utf-8")
            code, said = blood._run(work, ["text", "--urls-file", "url.txt", "--timeout", "8000", "-o", "out.txt"], None)
            read = (work / "out.txt").read_text(encoding="utf-8") if (work / "out.txt").is_file() else ""
            assert code != 0 and "own" not in read and "this computer" not in read, (url, code, said, read)
        assert not hits
    finally:
        server.shutdown()


@REAL
def test_stop_ends_it():
    began = time.monotonic()
    with pytest.raises(blood.CantLook, match="Stopped"):
        blood.look("https://example.com/", should_cancel=lambda: True)
    assert time.monotonic() - began < 20
