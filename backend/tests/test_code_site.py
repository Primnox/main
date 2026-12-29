"""See the page (coding/site.py): what a made web page is given an address for, and all it is not."""
from __future__ import annotations

import http.client
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from primnox2.coding import site

PAGE = "<!doctype html><title>Corner shop</title><link rel=stylesheet href=/style.css><script src=app.js></script>"


@pytest.fixture
def shop(tmp_path):
    root = tmp_path / "shop"
    (root / "public" / "img").mkdir(parents=True)
    (root / ".git").mkdir()
    for name, text in {
        "index.html": PAGE, "app.js": "let a", "data.json": "{}", "design-tokens.json": "{}", ".env": "KEY=1", ".git/config": "x",
        "server.py": "x", "db.sqlite": "x", "credentials.json": "{}", "token.json": "{}", "key.pem": "x",
        "google.json": '{"private_key": "-----BEGIN PRIVATE KEY-----"}',
        "public/index.html": PAGE, "public/style.css": "body{}", "public/img/a.svg": "<svg/>", "public/my page.html": PAGE,
        "vite.html": '<script type="module" src="/src/main.tsx"></script>', "list.html": "{% for a in b %}",
    }.items():
        (root / name).write_text(text)
    (tmp_path / "outside.html").write_text("outside")
    yield root
    site.shutdown()


def ask(url: str, path: str, method: str = "GET", **heads):
    at = urlsplit(url)
    c = http.client.HTTPConnection("127.0.0.1", at.port, timeout=5)
    c.request(method, path, headers={"Host": at.netloc, **heads})
    r = c.getresponse()
    body = r.read()
    c.close()
    return r, body


def test_the_page_and_what_it_is_made_of(shop):
    url = site.address(shop, "index.html")
    assert url.startswith("http://127.0.0.1:") and url.endswith("/index.html")
    r, body = ask(url, "/")
    assert (r.status, body.decode()) == (200, PAGE)
    # Always the newest, and only for this page: another site open on the PC can't load it.
    assert r.getheader("Cache-Control") == "no-store" and r.getheader("Cross-Origin-Resource-Policy") == "same-origin"
    assert r.getheader("Access-Control-Allow-Origin") is None
    assert ask(url, "/app.js?v=2")[0].getheader("Content-Type").startswith("text/javascript")
    assert ask(url, "/data.json")[0].status == 200 and ask(url, "/design-tokens.json")[0].status == 200
    r, body = ask(url, "/app.js", "HEAD")
    assert (r.status, r.getheader("Content-Length"), body) == (200, "5", b"")
    assert site.address(shop, "index.html") == url                # one address a folder, whatever is opened


def test_a_part_of_a_file_is_given_when_one_is_asked_for(shop):
    """A video on a page can't be moved along without: the browser goes back to its beginning."""
    (shop / "talk.webm").write_bytes(bytes(range(100)))
    url = site.address(shop, "index.html")
    assert ask(url, "/talk.webm")[0].getheader("Accept-Ranges") == "bytes"
    for asked, given, where in (("bytes=10-19", bytes(range(10, 20)), "10-19"), ("bytes=90-", bytes(range(90, 100)), "90-99"),
                                ("bytes=-5", bytes(range(95, 100)), "95-99"), ("bytes=95-500", bytes(range(95, 100)), "95-99")):
        r, body = ask(url, "/talk.webm", Range=asked)
        assert (r.status, body, r.getheader("Content-Range")) == (206, given, f"bytes {where}/100"), asked
    for odd in ("bytes=200-300", "bytes=1-2,5-6", "bytes=-", "lines=1-2"):
        r, body = ask(url, "/talk.webm", Range=odd)
        assert (r.status, len(body)) == (200, 100), odd


def test_a_page_in_a_folder_finds_its_own_files_from_the_top(shop):
    url = site.address(shop, "public/index.html")
    assert ask(url, "/style.css")[1] == b"body{}"
    r, _ = ask(url, "/public")
    assert (r.status, r.getheader("Location")) == (301, "/public/")
    assert ask(url, "/public/")[0].status == 200
    assert site.address(shop, "public\\my page.html").endswith("/public/my%20page.html")
    assert ask(url, "/public/my%20page.html")[0].status == 200


@pytest.mark.parametrize("path", [
    "/.env", "/.git/config", "/server.py", "/db.sqlite", "/key.pem", "/credentials.json", "/token.json", "/google.json",
    "/../outside.html", "/%2e%2e/outside.html", "/public/..%2f..%2foutside.html", "/..%5coutside.html", "/C:/Windows/win.ini",
    "/%00", "/public/img", "/nothing.html",
])
def test_nothing_else_is_given_out(shop, path):
    assert ask(site.address(shop, "index.html"), path)[0].status == 404


def test_only_under_its_own_address_and_only_to_read(shop):
    url = site.address(shop, "index.html")
    assert ask(url, "/", Host="evil.example")[0].status == 403          # a name made to lead here (DNS rebinding)
    assert ask(url, "/", "POST")[0].status == 501 and ask(url, "/", "PUT")[0].status == 501


@pytest.mark.skipif(os.name == "nt", reason="making links needs a permission on Windows")
def test_a_link_leads_nowhere_the_folder_does_not(shop):
    (shop / "out.html").symlink_to(shop.parent / "outside.html")
    (shop / "env.txt").symlink_to(shop / ".env")
    url = site.address(shop, "index.html")
    assert ask(url, "/out.html")[0].status == 404 and ask(url, "/env.txt")[0].status == 404


def test_on_the_whole_home_folder_a_page_gets_its_own_folder_only(shop, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: shop))
    url = site.address(shop, "public/index.html")
    assert url.endswith("/index.html") and "/public/" not in url
    assert ask(url, "/img/a.svg")[0].status == 200 and ask(url, "/data.json")[0].status == 404


@pytest.mark.parametrize("page, says", [
    ("gone.html", "no longer in the project"), ("../outside.html", "no longer in the project"), ("app.js", "no longer in the project"),
    ("vite.html", "needs its project running"), ("list.html", "needs its project running"),
])
def test_what_cannot_be_shown_says_why(shop, page, says):
    with pytest.raises(site.NotAPage, match=says):
        site.address(shop, page)


def test_only_so_many_folders_keep_an_address(shop, tmp_path):
    first = site.address(shop, "index.html")
    for i in range(site.KEPT):
        folder = tmp_path / f"p{i}"
        folder.mkdir()
        (folder / "index.html").write_text("x")
        site.address(folder, "index.html")
    assert len(site._sites) == site.KEPT
    with pytest.raises(OSError):
        ask(first, "/")


def test_the_route(shop):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    client = TestClient(app, base_url="http://127.0.0.1:4109")
    made = client.post("/code/sessions", json={"folder": str(shop)}).json()
    sid = (made.get("session") or made)["id"]
    r = client.post(f"/code/sessions/{sid}/page", json={"path": "index.html"})
    assert r.status_code == 200 and ask(r.json()["url"], "/")[0].status == 200
    r = client.post(f"/code/sessions/{sid}/page", json={"path": "vite.html"})
    assert r.status_code == 400 and r.json()["detail"].startswith("This page needs its project running.")
