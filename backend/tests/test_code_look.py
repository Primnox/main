"""Code sees the pages it builds (coding/look.py): pictures for the model and what a ruler finds.

2026-12-22: a dashboard was handed over with the first row of its table fallen apart. Only its words
had been read back."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from primnox2.coding import browser, look, sessions
from primnox2.coding import tools as code_tools
from primnox2.tools.registry import ToolContext
from test_blank_replies import _code_turn, _reply

ROW = "<tr{}><td>1</td><td>{}</td><td>41</td></tr>"
BROKEN = """<!doctype html><title>Till</title><style>body{margin:20px;font:16px sans-serif;background:#fff} .top{display:flex}
.pale{color:#bbb} .cut{width:60px;overflow:hidden;white-space:nowrap} details p{margin:0} .hero{background:#123;color:#345}</style>
<table>""" + ROW.format(' class="top"', "Flat white") + "".join(ROW.format("", n) for n in ("Latte", "Mocha", "Tea")) + """</table>
<p class="pale">Counted at half past five</p><div class="cut">A very long name for a drink</div><button></button>
<details><summary>Closed question</summary><p>An answer nobody sees yet</p></details><div style="width:1800px;height:4px;background:red"></div>
<script>nothing.here()</script>"""
FINE = """<!doctype html><meta name="viewport" content="width=device-width"><title>Fine</title><style>body{margin:20px;font:16px/1.5 sans-serif;color:#222;background:#fff} button{padding:10px 16px}</style>
<h1>All is well</h1><p>Every word can be read.</p><details><summary>Why?</summary><p>Because.</p></details><button>Go on</button>"""

CHROMIUM = next((p for p in ("/opt/pw-browsers/chromium",) if Path(p).is_file()), None) or look.browser()
needs_a_browser = pytest.mark.skipif(not CHROMIUM, reason="needs Edge, Chrome or Chromium")


@pytest.fixture
def ctx(tmp_path):
    return ToolContext(conversation_id=sessions.create(str(tmp_path), mode="auto")["id"])


@pytest.fixture
def eyes(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_CODE_LOOK", "1")
    monkeypatch.setenv("PRIMNOX2_BROWSER", str(CHROMIUM))
    yield
    browser.shutdown()


@needs_a_browser
def test_what_is_wrong_is_named(eyes, ctx, tmp_path):
    (tmp_path / "index.html").write_text(BROKEN)
    r = code_tools._browser({"url": "index.html"}, ctx)
    said = r["output"]
    assert r["status"] == "success" and r["url"].startswith("http://127.0.0.1:")     # in the browser beside the session, at an address of its own
    for fault in ('A table row that is not laid out as one (its cells no longer line up): <tr.top> "1 Flat white 41"', "Script error at line",
                  "nothing is not defined", "scrolls sideways", 'too faint for its background', "<p.pale>", "Text cut off by its box: <div.cut>",
                  "Buttons and links with no name", 'No <meta name="viewport">'):
        assert fault in said, fault
    assert "An answer nobody sees yet" not in said


@needs_a_browser
def test_a_page_with_nothing_wrong_is_not_nagged_about(eyes, ctx, tmp_path):
    from PIL import Image
    (tmp_path / "index.html").write_text(FINE)
    r = code_tools._browser({"url": "index.html"}, ctx)
    assert "Measured" not in r["output"] and [says.split(",")[0] for says, _ in r["pictures"]] == ["desktop", "phone"]
    assert [Image.open(p).size[0] for _, p in r["pictures"]] == [1360, 390]


SCENE = """<!doctype html><meta name="viewport" content="width=device-width"><title>Scene</title><style>body{margin:0;height:%dvh}
canvas{position:%s;top:0;left:0;width:100vw;height:100vh;display:block}</style><canvas></canvas><script>
const c = document.querySelector('canvas'), g = c.getContext('2d'); (function draw() { const p = scrollY / (document.documentElement.scrollHeight - innerHeight);
g.fillStyle = p < .1 ? '#f00' : p < .5 ? '#0f0' : p < .9 ? '#00f' : '#fff'; g.fillRect(0, 0, c.width, c.height); requestAnimationFrame(draw); })()</script>"""
INNER = """<!doctype html><meta name="viewport" content="width=device-width"><title>Inner</title><style>body{margin:0;height:100vh;overflow:hidden} main{height:100vh;overflow-y:auto}
section{height:100vh}</style><main><section style="background:#f00"></section><section style="background:#0f0"></section><section style="background:#00f"></section></main>"""


def _middles(path: str, columns: int = 1) -> "list[str]":
    from PIL import Image
    im = Image.open(path).convert("RGB")
    names = {(1, 0, 0): "red", (0, 1, 0): "green", (0, 0, 1): "blue", (1, 1, 1): "white", (0, 0, 0): "black"}
    return [names[tuple(int(v > 127) for v in im.getpixel((round(im.width * (i + .5) / columns), im.height // 2)))] for i in range(columns)]


@needs_a_browser
@pytest.mark.parametrize("page,desktop", [(SCENE % (500, "fixed"), ["red", "green", "blue", "white"]), (SCENE % (500, "sticky"), ["red", "green", "blue", "white"]),
                                          (INNER, ["red", "green", "blue"])], ids=["fixed", "sticky", "a part that scrolls"])
def test_a_page_that_changes_as_it_is_scrolled_is_seen_at_each_stop(eyes, ctx, tmp_path, page, desktop):
    """2026-12-30: of an ice block in three.js only the first screen was in the pictures, with black under it."""
    (tmp_path / "index.html").write_text(page)
    r = code_tools._browser({"url": "index.html"}, ctx)
    wide, phone = [p for says, p in r["pictures"] if says.startswith("desktop")], [p for says, p in r["pictures"] if says.startswith("phone")]
    assert [_middles(p)[0] for p in wide] == desktop
    assert [_middles(p, len(desktop)) for p in phone] == [desktop]
    assert "scrolled 0% of the way" in r["output"] and "scrolled 100% of the way" in r["output"] and "changes as it is scrolled" in r["output"]


@needs_a_browser
def test_a_header_that_stays_or_a_see_through_layer_is_an_ordinary_page(eyes, ctx, tmp_path):
    (tmp_path / "index.html").write_text(FINE + """<header style="position:fixed;top:0;left:0;right:0;height:60px;background:#eee">Shop</header>
<div style="position:fixed;inset:0;pointer-events:none"></div><p style="height:2400px">Long</p>""")
    r = code_tools._browser({"url": "index.html"}, ctx)
    assert [says for says, _ in r["pictures"]][:2] == ["desktop, 1360 px wide, from 0 px down", "desktop, 1360 px wide, from 1500 px down"]


@needs_a_browser
def test_the_browser_and_its_profile_are_gone_afterwards(eyes, ctx, tmp_path, monkeypatch):
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "t"))
    (tmp_path / "t").mkdir()
    (tmp_path / "index.html").write_text(FINE)
    code_tools._browser({"url": "index.html"}, ctx)
    assert not list((tmp_path / "t").glob("primnox-look-*"))


def test_a_file_outside_the_project_is_not_opened(ctx, tmp_path):
    (tmp_path.parent / "secret.html").write_text(FINE)
    for asked in ("../secret.html", str(tmp_path.parent / "secret.html"), "file:///etc/hosts.html"):
        assert code_tools._browser({"url": asked}, ctx)["status"] != "success"


def test_only_pages_on_this_computer_are_looked_at(ctx, monkeypatch):
    import httpx
    monkeypatch.setenv("PRIMNOX2_CODE_LOOK", "1")
    asked = []
    monkeypatch.setattr(look, "look", lambda url: asked.append(url))
    monkeypatch.setattr(httpx, "get", lambda url, **k: httpx.Response(200, text="<p>hi</p>", headers={"content-type": "text/html"}, request=httpx.Request("GET", url)))
    for url in ("https://example.com/", "http://localhost.example.com/", "5173", "http://127.0.0.1:8000/a"):
        code_tools._browser({"url": url}, ctx)
    assert asked == ["http://localhost:5173/", "http://127.0.0.1:8000/a"]


def test_without_a_browser_the_words_are_still_read(ctx, tmp_path, monkeypatch):
    monkeypatch.setenv("PRIMNOX2_CODE_LOOK", "1")
    monkeypatch.setattr(look, "browser", lambda: None)
    (tmp_path / "index.html").write_text(FINE)
    r = code_tools._browser({"url": "index.html"}, ctx)
    assert r["status"] == "success" and "No browser was found" in r["output"] and "All is well" in r["output"] and r["pictures"] == []


# ── In a turn ────────────────────────────────────────────────────────────────

def _call(name, **args):
    return [{"index": 0, "function": {"name": name, "arguments": json.dumps(args)}}]


@pytest.fixture
def seen(monkeypatch, tmp_path):
    """A look that finds a picture, without a browser; and a model that takes pictures."""
    from PIL import Image

    from primnox2.models import gateway
    monkeypatch.setenv("PRIMNOX2_CODE_LOOK", "1")
    at = tmp_path.parent / f"{tmp_path.name}-shot.jpg"
    Image.new("RGB", (40, 30), "teal").save(at)
    monkeypatch.setattr(look, "browser", lambda: "a browser")
    monkeypatch.setattr(look, "look", lambda url: {"pictures": [("desktop, 1360 px wide", str(at))], "wide": ["Text too faint: <p>"], "phone": [], "errors": []})
    monkeypatch.setattr(gateway, "_can_see", lambda base, model: True)
    yield
    os.unlink(at)


def _pictures(body):
    return [m for m in body["messages"] if isinstance(m.get("content"), list) and any(p["type"] == "image_url" for p in m["content"])]


def test_the_model_is_shown_the_page_after_the_tools_answer(seen, monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text(FINE)
    sent, _turn = _code_turn(monkeypatch, tmp_path, _reply("", thinking="", calls=_call("code_browser", url="index.html")), _reply("Done.", thinking=""))
    *_, answer, shown = sent[1]["messages"]
    assert answer["role"] == "tool" and "Text too faint" in answer["content"]
    assert shown["role"] == "user" and _pictures(sent[1]) == [shown] and "desktop, 1360 px wide" in json.dumps(shown)
    assert "pictured" not in json.dumps(sent[1])


@pytest.mark.parametrize("own_calls", [True, False])
def test_a_model_that_cannot_see_is_told_so_and_not_that_pictures_follow_alone(seen, monkeypatch, tmp_path, own_calls):
    """It was told "pictures of it follow", got none, and could make up what they showed."""
    from primnox2.models import gateway
    monkeypatch.setattr(gateway, "_can_see", lambda base, model: False)
    if not own_calls:
        monkeypatch.setattr(gateway, "_takes_tools", lambda *a: False)
    (tmp_path / "index.html").write_text(FINE)
    call = _reply("", thinking="", calls=_call("code_browser", url="index.html")) if own_calls else \
        _reply('<tool name="code_browser">\n{"url": "index.html"}\n</tool>', thinking="")
    sent, _turn = _code_turn(monkeypatch, tmp_path, call, _reply("Done.", thinking=""))
    said = json.dumps(sent[1]["messages"], ensure_ascii=False)
    assert "Text too faint" in said and said.count("this model reads words only") == 1
    assert not _pictures(sent[1]) and "[the pictures:" not in said and "pictured" not in said


def test_what_is_wrong_arrives_whole(seen, monkeypatch, tmp_path):
    """Kept back as a reference, it cost another step after every look."""
    (tmp_path / "index.html").write_text(FINE)
    many = [f"Text too faint: <p.n{n}> and a good deal more about it, so that this is long" for n in range(60)]
    first = look.look("")["pictures"]
    monkeypatch.setattr(look, "look", lambda url: {"pictures": first, "wide": many, "phone": [], "errors": []})
    sent, _turn = _code_turn(monkeypatch, tmp_path, _reply("", thinking="", calls=_call("code_browser", url="index.html")), _reply("Done.", thinking=""))
    assert "<p.n59>" in sent[1]["messages"][-2]["content"]


def test_only_the_last_two_looks_are_sent_again(seen, monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text(FINE)
    looks = [_reply("", thinking=f"look {n}", calls=_call("code_browser", url="index.html")) for n in range(4)]
    sent, _turn = _code_turn(monkeypatch, tmp_path, *looks, _reply("Done.", thinking=""))
    assert [len(_pictures(b)) for b in sent] == [0, 1, 2, 2, 2]
    assert json.dumps(sent[-1]).count("no longer sent") == 2


def test_a_page_nobody_looked_at_is_not_finished(seen, monkeypatch, tmp_path):
    write = _reply("", thinking="", calls=_call("code_write", path="index.html", content=FINE))
    sent, turn = _code_turn(monkeypatch, tmp_path, write, _reply("All done!", thinking=""),
                            _reply("", thinking="", calls=_call("code_browser", url="index.html")), _reply("Looked at it, and it is right.", thinking=""))
    assert "have not looked at it since" in sent[2]["messages"][-1]["content"]
    assert turn["assistant_message"]["text"] == "Looked at it, and it is right."


def test_it_is_asked_once_and_not_for_a_page_already_seen(seen, monkeypatch, tmp_path):
    write = _reply("", thinking="", calls=_call("code_write", path="index.html", content=FINE))
    sent, turn = _code_turn(monkeypatch, tmp_path, write, _reply("Done.", thinking=""))
    assert sum("have not looked" in str(m["content"]) for m in sent[-1]["messages"]) == 1 and turn["status"] == "completed"
    (tmp_path / "b").mkdir()
    sent, _turn = _code_turn(monkeypatch, tmp_path / "b", write, _reply("", thinking="", calls=_call("code_browser", url="index.html")), _reply("Done.", thinking=""))
    assert len(sent) == 3
