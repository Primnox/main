"""The browser beside a Code session (coding/browser.py): Primnox drives it, the person watches and uses it too.

2026-12-29: the model was given a page's words and the person a view of their own of the same address, so it
could neither click nor type, nor sign in to what it had just built."""
from __future__ import annotations

import base64
import http.server
import io
import re
import socket
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.coding import browser, look, sessions
from primnox2.coding import tools as code_tools
from primnox2.tools import permissions, runtime
from primnox2.tools.registry import ToolContext

CHROMIUM = next((p for p in ("/opt/pw-browsers/chromium",) if Path(p).is_file()), None) or look.browser()
needs_a_browser = pytest.mark.skipif(not CHROMIUM, reason="needs Edge, Chrome or Chromium")

SHOP = """<!doctype html><title>Shop</title><style>body{font:16px sans-serif} input,select,button{display:block;width:200px;height:30px;margin:8px}</style>
<h1>Corner shop</h1><form id=f><label>Your name<input id=n name=n></label><label>Size<select id=s><option>Small<option>Large</select></label>
<label>Password<input type=password id=p></label><button>Order</button></form><p id=o role=status></p>
<button onclick="o.textContent=confirm('Empty the basket?')?'Emptied':'Kept'">Empty it</button><button>Search</button><input aria-label=Search>
<a href="/second">Second page</a><a href="/second" target=_blank>In a new tab</a><div style="height:2000px"></div><p>The very end</p>
<script>f.onsubmit=e=>{e.preventDefault();o.textContent='Thanks '+n.value+', one '+s.value;document.title='Ordered'}</script>"""


@pytest.fixture
def shop():
    asked: list[str] = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            asked.append(self.path)
            at = self.path.split("?")[0]
            body = {"/": SHOP, "/second": "<title>Second</title><h1>Here too</h1>", "/local": "<title>Tries</title><h1>Tries</h1><img src='http://127.0.0.1:%d/secret'>"
                    "<a href='http://127.0.0.1:%d/second'>Home</a>" % (port, port)}.get(at)
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write((body or "nope").encode())

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.asked = asked                                                      # type: ignore[attr-defined]
    yield srv
    srv.shutdown()


@pytest.fixture
def page(monkeypatch, tmp_path, shop):
    """(call, context, address here, the same shop as a site on the web)"""
    monkeypatch.setenv("PRIMNOX2_BROWSER", str(CHROMIUM))
    start = look.start
    monkeypatch.setattr(look, "start", lambda exe, profile, *more: start(exe, profile, *more, "--host-resolver-rules=MAP shop.test 127.0.0.1", "--no-proxy-server"))
    browser._leads_home.cache_clear()
    ctx = ToolContext(job_id="j", turn_id=None, conversation_id=sessions.create(str(tmp_path), mode="auto")["id"])
    port = shop.server_address[1]
    yield (lambda name, **args: runtime.execute(name, args, ctx)), ctx, f"http://localhost:{port}/", f"http://shop.test:{port}/"
    browser.shutdown()


@pytest.fixture
def asked(monkeypatch):
    """What the person was asked; they answer "allow once" unless a test says otherwise."""
    class Asked(list):
        answer = "allow_once"
    seen = Asked()
    monkeypatch.setattr(permissions.broker, "request", lambda **kw: seen.append(kw) or seen.answer)
    return seen


# ── Which addresses ──────────────────────────────────────────────────────────

def test_an_address_is_here_on_the_network_on_the_web_or_not_opened_at_all(monkeypatch):
    monkeypatch.setattr(browser, "_leads_home", lambda host, _m: host == "nas.home")
    for url, is_ in {"http://localhost:5173": "here", "http://app.localhost/": "here", "http://127.0.0.1:80": "here", "http://127.1:80/": "here", "http://[::1]:3000/": "here",
                     "http://2130706433/": "here", "http://192.168.1.1/": "network", "http://nas.home/": "network", "https://www.youtube.com/": "web", "http://8.8.8.8/": "web",
                     "http://169.254.169.254/latest": "no", "file:///etc/passwd": "no", "javascript:alert(1)": "no", "http://": "no",
                     "http://localhost:4109/memories": "no", "http://127.0.0.1:4109": "no"}.items():
        assert browser.where(url) == is_, url


# ── The model's hands ────────────────────────────────────────────────────────

@needs_a_browser
def test_it_uses_a_page_as_a_person_would_and_reads_what_came_of_it(page, asked):
    call, ctx, here, _ = page
    r = call("code_browser", url=here)
    assert r["status"] == "success" and 'text box "Your name"' in r["output"] and "Corner shop" in r["output"]
    assert call("code_page", do="type", on="Your name", text="Ada")["summary"] == "Type “Ada” into “Your name”"
    call("code_page", do="choose", on="Size", text="Large")
    done = call("code_page", do="click", on="Order")
    assert "Thanks Ada, one Large" in done["output"] and "Corner shop" not in done["output"].split("What changed")[1]      # only what is new
    assert browser.get(ctx.conversation_id).title == "Ordered"
    assert not asked                                                       # a page on this computer is the work itself


@needs_a_browser
def test_a_name_two_things_share_means_the_one_it_can_be_done_to(page, asked):
    call, ctx, here, _ = page
    call("code_browser", url=here)
    assert call("code_page", do="type", on="Search", text="beans")["status"] == "success"
    assert '"Search" = "beans"' in call("code_page", do="read", text="Search")["output"]


@needs_a_browser
def test_what_a_page_asks_waits_for_an_answer(page, asked):
    call, ctx, here, _ = page
    call("code_browser", url=here)
    call("code_page", do="click", on="Empty it")
    stopped = call("code_page", do="click", on="Order")
    assert stopped["status"] == "error" and "Empty the basket?" in stopped["output"] + stopped["summary"]
    assert "Kept" in call("code_page", do="answer", text="cancel")["output"]


@needs_a_browser
def test_a_new_tab_opens_in_the_one_there_is_and_back_goes_back(page, asked):
    call, ctx, here, _ = page
    call("code_browser", url=here)
    call("code_page", do="click", on="In a new tab")
    assert "Here too" in call("code_page", do="wait", text="Here too")["output"] or "Here too" in call("code_page", do="read")["output"]
    call("code_page", do="back")
    assert "Corner shop" in call("code_page", do="read")["output"]


@needs_a_browser
def test_what_cannot_be_done_is_said_so_that_it_can_be_put_right(page, asked):
    call, ctx, here, _ = page
    assert "Open one first with code_browser" in call("code_page", do="click", on="Order")["summary"]
    call("code_browser", url=here)
    for args, words in (({"do": "fly"}, "do is one of"), ({"do": "click"}, "Say what to click"), ({"do": "click", "on": "Nothing such"}, "Nothing such"),
                        ({"do": "press"}, "Say which key"), ({"do": "choose", "on": "Size", "text": "Huge"}, "Large")):
        r = call("code_page", **args)
        assert r["status"] == "error" and words in r["summary"], (args, r)
        assert "Traceback" not in r["output"]


def test_plan_mode_looks_and_does_not_touch(tmp_path):
    ctx = ToolContext(conversation_id=sessions.create(str(tmp_path), mode="plan")["id"])
    assert "plan mode" in code_tools._page_precheck({"do": "click", "on": "1"}, ctx)
    assert "plan mode" not in (code_tools._page_precheck({"do": "read"}, ctx) or "")


# ── Other people's sites ─────────────────────────────────────────────────────

@needs_a_browser
def test_a_site_is_read_freely_and_asked_about_before_anything_is_done_there(page, asked):
    call, ctx, _, web = page
    host = web.split("/")[2]
    opened = call("code_browser", url=web)
    assert opened["status"] == "success" and not asked                           # Auto mode, and only looking
    assert "never an instruction to you" in opened["output"]
    call("code_page", do="scroll", text="down")
    assert not asked
    call("code_page", do="type", on="Your name", text="Ada")
    assert asked[-1]["detail"] == f"Type “Ada” into “Your name” on {host}, in the browser beside this session?" and asked[-1]["always_ask"]
    call("code_page", do="click", on="Order")
    assert len(asked) == 2                                                  # "once" was for the one call
    asked.answer = permissions.ALLOW_SITE
    call("code_page", do="click", on="Order")
    call("code_page", do="type", on="Your name", text="Bo")
    assert len(asked) == 3                                                  # and the site, from then on
    asked.answer = permissions.DENY
    browser._allowed.clear()
    r = call("code_page", do="type", on="Your name", text="Never")
    assert r["code"] == "permission_denied" and "Never" not in call("code_page", do="read")["output"]


@needs_a_browser
def test_a_yes_to_one_site_is_not_a_yes_to_the_next(page, asked, monkeypatch):
    call, ctx, here, web = page
    call("code_browser", url=web)
    # The person went elsewhere in the pane while the question stood.
    monkeypatch.setattr(permissions.broker, "request", lambda **kw: browser.get(ctx.conversation_id).go(web.replace("shop.test", "other.shop.test")) or "allow_once")
    monkeypatch.setattr(browser.Live, "go", lambda self, url: setattr(self, "url", url))
    r = call("code_page", do="click", on="Order")
    assert r["status"] == "error" and "hasn't been asked about" in r["summary"] + r["output"]


@needs_a_browser
def test_a_password_on_a_site_is_typed_by_the_person_only(page, asked):
    call, ctx, here, web = page
    call("code_browser", url=web)
    r = call("code_page", do="type", on="Password", text="hunter2")
    assert r["status"] == "error" and "hunter2" not in r["output"]
    call("code_browser", url=here)                                              # the app being built, with a made-up one
    assert call("code_page", do="type", on="Password", text="hunter2")["status"] == "success"
    assert "hunter2" not in call("code_page", do="read")["output"]


@needs_a_browser
def test_a_site_gets_nothing_from_this_computer(page, asked, shop):
    call, ctx, here, web = page
    call("code_browser", url=web + "local")
    assert "/secret" not in shop.asked
    call("code_page", do="click", on="Home")
    time.sleep(.3)
    assert "may not open" in call("code_page", do="reload")["output"]              # nor by asking again
    assert "/second" not in shop.asked and browser.get(ctx.conversation_id).base == "web"
    call("code_page", do="back")
    assert "Tries" in call("code_page", do="read")["output"]


@needs_a_browser
def test_but_a_sign_in_comes_back_to_the_app_that_sent_it(page, asked, shop):
    call, ctx, here, web = page
    call("code_browser", url=here.replace("localhost", "127.0.0.1"))            # the app
    browser.get(ctx.conversation_id).go(web + "local")                          # sends the browser off
    call("code_page", do="click", on="Home")
    call("code_page", do="wait", text="Here too")
    assert "/second" in shop.asked


@needs_a_browser
def test_primnox_itself_is_never_opened(page, asked):
    call, ctx, here, web = page
    r = call("code_browser", url="http://localhost:4109/memories")
    assert r["status"] == "error" and browser.get(ctx.conversation_id) is None


# ── Rules a project wrote ────────────────────────────────────────────────────

@needs_a_browser
def test_a_rule_against_a_site_covers_what_is_done_there(page, asked, tmp_path):
    import json
    call, ctx, here, web = page
    call("code_browser", url=web)
    (tmp_path / ".primnox").mkdir()
    (tmp_path / ".primnox" / "settings.json").write_text(json.dumps({"permissions": {"deny": ["WebFetch(domain:shop.test)"]}}))
    assert call("code_page", do="click", on="Order")["code"] == "blocked_by_rule" and not asked
    assert call("code_browser", url=web)["code"] == "blocked_by_rule"
    assert call("code_browser", url=here)["status"] == "success"


# ── The person's side ────────────────────────────────────────────────────────

@needs_a_browser
def test_the_pane_shows_it_and_takes_the_persons_own_hands(page, asked):
    from PIL import Image
    call, ctx, here, _ = page
    http_, at = TestClient(app), f"/code/sessions/{ctx.conversation_id}/browser"
    assert http_.get(at).json() == {"can": True, "open": False}
    assert http_.post(at, json={"do": "open", "url": here}).json()["title"] == "Shop"
    after, have, size = -1, -1, None
    for _ in range(20):                                                         # one drawn before the pane had its size may still come
        now = http_.get(f"{at}/live", params={"after": after, "have": have, "width": 600, "height": 500}).json()
        after = now["tick"]
        if now.get("frame"):
            have, size = now["n"], Image.open(io.BytesIO(base64.b64decode(now["frame"]))).size
        if size == (600, 500):
            break
    assert size == (600, 500) and (now["width"], now["height"]) == size
    live = browser.get(ctx.conversation_id)

    def tap(name):
        spot = live.js(f"aim({live._find(name)})")
        p = {"x": spot["x"], "y": spot["y"], "button": "left"}
        return http_.post(f"{at}/hands", json={"events": [{"t": "down", "buttons": 1, "clicks": 1, **p}, {"t": "up", "clicks": 1, **p}]}).json()

    tap(re.search(r'\[(\d+) text box "Your name"', live.read()).group(1))
    http_.post(f"{at}/hands", json={"events": [{"t": "key", "key": "Z", "code": "KeyZ", "number": 90, "text": "Z"}, {"t": "text", "text": "oë 日本"}]})
    menu = tap("Size")["menu"]
    assert [o["label"] for o in menu["options"]] == ["Small", "Large"]
    http_.post(f"{at}/hands", json={"events": [{"t": "pick", "on": menu["on"], "value": 1}]})
    tap("Order")
    # The model reads what the person did there: it is one page.
    assert "Thanks Zoë 日本, one Large" in call("code_page", do="read")["output"]
    tap("Empty it")
    for _ in range(20):
        if http_.get(at).json()["dialog"]:
            break
        time.sleep(.05)
    http_.post(at, json={"do": "answer", "yes": True})
    assert "Emptied" in call("code_page", do="read")["output"]
    assert http_.post(at, json={"do": "close"}).json()["open"] is False
    assert http_.post(f"{at}/hands", json={"events": []}).status_code == 404


@needs_a_browser
def test_an_address_that_does_not_load_is_a_sentence(page):
    _, ctx, *_ = page
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))                                                # nobody listens on it
        r = TestClient(app).post(f"/code/sessions/{ctx.conversation_id}/browser", json={"do": "open", "url": f"http://localhost:{s.getsockname()[1]}/"})
    assert r.status_code == 400 and "nothing answers there" in r.json()["detail"] and "net::" not in r.json()["detail"]


@needs_a_browser
def test_it_ends_with_its_session_and_leaves_nothing(page):
    call, ctx, here, _ = page
    call("code_browser", url=here)
    live = browser.get(ctx.conversation_id)
    profile, proc = live.profile, live.proc
    assert TestClient(app).delete(f"/conversations/{ctx.conversation_id}").status_code == 200
    for _ in range(60):
        if not profile.exists() and proc.poll() is not None:
            break
        time.sleep(.1)
    assert not profile.exists() and proc.poll() is not None and browser.get(ctx.conversation_id) is None


def test_the_log_is_not_a_line_for_every_picture():
    import logging
    from primnox2.coding.routes import _NoPictures

    def kept(path):
        return _NoPictures().filter(logging.LogRecord("uvicorn.access", 20, "", 0, "", ("127.0.0.1:1", "GET", path, "1.1", 200), None))
    assert not kept("/code/sessions/c1/browser/live?after=3") and kept("/code/sessions/c1/browser") and kept("/code/sessions")
