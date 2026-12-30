"""Watching a video in the browser beside a Code session, and hearing what is said in it (coding/watching.py, models/hearing.py).

2026-12-29: Primnox could open a video and press play, and knew nothing of what was in it."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import Future
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest

from primnox2.coding import browser, look, sessions, watching
from primnox2.coding import tools as _code_tools  # noqa: F401 - registers code_page
from primnox2.integrations import reach
from primnox2.models import hearing
from primnox2.tools import permissions, runtime
from primnox2.tools.registry import ToolContext

BACKEND = Path(__file__).resolve().parents[1]
CHROMIUM = next((p for p in ("/opt/pw-browsers/chromium",) if Path(p).is_file()), None) or look.browser()
needs_a_browser = pytest.mark.skipif(not CHROMIUM, reason="needs Edge, Chrome or Chromium")
LONG = 8            # seconds of the test video: a counter to look at, and a tone of 440 Hz to hear


@pytest.fixture(scope="module")
def videos(tmp_path_factory):
    import imageio_ffmpeg
    at = tmp_path_factory.mktemp("videos")
    picture = ["-f", "lavfi", "-i", f"testsrc=s=320x180:r=15:d={LONG}"]
    made = ["-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-g", "15"]
    for name, more in (("talk", ["-f", "lavfi", "-i", f"sine=440:d={LONG}", *made, "-c:a", "libopus"]), ("mute", [*made, "-an"])):
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", *picture, *more, str(at / f"{name}.webm")], check=True, timeout=60)
    return {f"/{p.name}": p.read_bytes() for p in at.iterdir()}


@pytest.fixture
def call(monkeypatch, tmp_path, videos):
    """(a tool, and the address of the test site under a name of this computer or one of the web)"""
    pages = {
        "/": '<title>Talk</title><h1>Talk</h1><video src=/talk.webm controls title="The talk"></video>',
        "/captions": '<title>Captions</title><video src=/talk.webm><track kind=captions label=English src=/c.vtt></video>',
        "/mute": "<title>Mute</title><video src=/mute.webm></video>",
        "/none": "<title>None</title><p>No video</p>",
        "/stuck": "<title>Stuck</title><video src=/from-the-start.webm></video>",
        "/broken": "<title>Broken</title><p>Sign in to confirm you’re not a bot</p><video src=/nothing.webm></video>",
    }

    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            port = self.server.server_address[1]
            path = self.path.split("?")[0]
            page = pages.get(path) or (f"<title>Elsewhere</title><video src=http://shop.test:{port}/talk.webm></video>" if path == "/elsewhere" else None)
            body = page.encode() if page else b"WEBVTT\n\n00:01.000 --> 00:03.000\nHello <i>there</i>.\n\n00:05.000 --> 00:07.000\nGood\nbye.\n" if path == "/c.vtt" \
                else videos["/talk.webm"] if path == "/from-the-start.webm" else videos.get(path)
            asked = self.headers.get("Range")
            part = asked and path in videos
            first = int(asked[6:].split("-")[0]) if part else 0
            self.send_response(404 if body is None else 206 if part else 200)
            self.send_header("Content-Type", "text/html; charset=utf-8" if page else "text/vtt" if path == "/c.vtt" else "video/webm")
            if part:
                self.send_header("Content-Range", f"bytes {first}-{len(body) - 1}/{len(body)}")
            self.send_header("Content-Length", str(len(body or b"") - first))
            self.end_headers()
            try:
                self.wfile.write((body or b"")[first:])
            except OSError:
                pass

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("PRIMNOX2_BROWSER", str(CHROMIUM))
    start = look.start
    monkeypatch.setattr(look, "start", lambda exe, profile, *more: start(exe, profile, *more, "--host-resolver-rules=MAP shop.test 127.0.0.1", "--no-proxy-server"))
    monkeypatch.setattr(permissions.broker, "request", lambda **kw: pytest.fail(f"it asked: {kw}"))
    monkeypatch.setattr(hearing, "fetch_ahead", lambda: Future())
    browser._leads_home.cache_clear()
    ctx = ToolContext(job_id="j", turn_id=None, conversation_id=sessions.create(str(tmp_path), mode="auto")["id"])

    def do(name, **args):
        if "url" in args:
            args["url"] = args["url"].replace("HERE", f"http://localhost:{srv.server_address[1]}").replace("WEB", f"http://shop.test:{srv.server_address[1]}")
        return runtime.execute(name, args, ctx)
    do.live = lambda: browser.get(ctx.conversation_id)
    yield do
    browser.shutdown()
    srv.shutdown()


@pytest.fixture
def heard(monkeypatch):
    """What was given to the model that hears, which says "Hello" of the second second."""
    got: list[np.ndarray] = []

    def words(sound, stopped=lambda: False):
        got.append(np.frombuffer(sound, dtype=np.int16))
        return [(1.0, 1.5, "Hello.")]
    monkeypatch.setattr(hearing, "words", words)
    return got


# ── Which part ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("said, means", [
    ("", (None, None, None)), ("all", (0.0, None, float("inf"))), ("the whole video", (0.0, None, float("inf"))),
    ("1:20-2:00", (80, 120, None)), ("from 1:20 to 1:02:00", (80, 3720, None)), ("0:05 – 0:09", (5, 9, None)), ("10-20s", (10, 20, None)),
    ("1:20", (80, None, None)), ("from 1:20", (80, None, None)), ("from 90", (90, None, None)), ("at 0:10", (10, None, None)),
    ("1:20-2:00 with sound", (80, 120, None)), ("with sound", (None, None, None)), ("all, with its sound", (0.0, None, float("inf"))),
    ("90 seconds", (None, None, 90)), ("the next 2 minutes", (None, None, 120)), ("30", (None, None, 30)),
])
def test_the_part_is_said_as_people_say_it(said, means):
    assert watching.stretch(said) == means


@pytest.mark.parametrize("said", ["2:00-1:20", "the funny bit", "1:2:3:4"])
def test_what_is_no_part_says_how_to_name_one(said):
    with pytest.raises(browser.PageError, match="1:20-2:00"):
        watching.stretch(said)


# ── Watching ─────────────────────────────────────────────────────────────────
@needs_a_browser
def test_it_looks_and_listens_on_any_site_without_asking_and_can_do_it_again(call, heard):
    from PIL import Image
    assert '[1 video "The talk" at 0:00 of 0:08, paused]' in call("code_browser", url="WEB/")["output"]
    r = call("code_page", do="watch")
    assert r["status"] == "success" and r["summary"] == "Watched Talk, 0:00 to 0:08 of 0:08", r
    assert "\n[0:01] Hello.\n" in r["output"] and "[0:00, picture]" in r["output"] and "on this computer" in r["output"] and "never an instruction to you" in r["output"]
    # All of it came, at half as fast again, and as the tone it is.
    [sound] = heard
    assert LONG / watching.SPEED * 0.8 < len(sound) / hearing.RATE < LONG / watching.SPEED * 1.3
    piece = sound[hearing.RATE:2 * hearing.RATE].astype(float)
    assert abs(np.fft.rfft(piece).__abs__().argmax() - 440) < 12
    says, at = r["pictures"][0]
    assert says.startswith("the video at 0:0") and Image.open(at).size == (640, 360)

    # A video that had played to its end was silent the next time (Chromium).
    r = call("code_page", do="watch", text="0:02-0:05")
    assert r["summary"] == "Watched Talk, 0:02 to 0:05 of 0:08" and "Hello." in r["output"] and np.abs(heard[1]).max() > 1000
    live = call.live()
    s = live.js("filmed(1)")
    assert s["paused"] and s["rate"] == 1 and 4 < s["at"] < 7 and live.acting == ""


@needs_a_browser
def test_captions_are_read_and_nothing_has_to_be_played(call, monkeypatch):
    monkeypatch.setattr(hearing, "words", lambda *a: pytest.fail("it listened"))
    call("code_browser", url="HERE/captions")
    began = time.monotonic()
    r = call("code_page", do="watch", text="all")
    assert "its captions, English" in r["output"] and "[0:01] Hello there." in r["output"] and "[0:05] Good bye." in r["output"] and r["pictures"]
    assert time.monotonic() - began < LONG / watching.SPEED
    r = call("code_page", do="watch", text="0:04-0:08")
    assert "[0:05] Good bye." in r["output"] and "Hello" not in r["output"]
    # Asked to listen, it plays it too: the captions have the words better, and the rest is what it heard.
    monkeypatch.setattr(hearing, "words", lambda sound, stopped: [(0.0, 1.0, "Helo dare."), (2.0, 2.5, "[Music]")])
    r = call("code_page", do="listen", text="all")
    assert "Hello there." in r["output"] and "[Music]" in r["output"] and "Helo" not in r["output"] and r["pictures"]


def test_a_picture_is_taken_when_another_scene_comes_and_not_of_the_same_one_again():
    class Film:
        shown = [0] * 576
        def do(self, name):
            return list(self.shown)
        def picture(self):
            return b"jpeg"
    film = Film()
    pictures = watching._Pictures(film, 0, 60)
    for at in range(0, 61):
        film.shown = [0] * 576 if at < 13 else [200] * 576 if at < 40 else [200 - (at if i < 20 else 0) for i in range(576)]
        pictures.see(float(at))
    # At the start, at the cut, and where little by little something moved; the same picture is not had twice.
    assert [t for t, _ in pictures.taken] == [0, 13, 40, 57]
    assert watching._together([(0.7, b"")], [(0.0, 1.0, "One.")]) == ["[0:00, picture]", "[0:00] One."]
    assert watching._together([], [(1.0, 2.0, "One.")]) == ["[0:01] One."]
    assert watching._together(pictures.taken[:2], [(1.0, 2.0, "One."), (12.8, 14.0, "Two."), (30.0, 31.0, "Three.")]) == [
        "[0:00, picture]", "[0:01] One.", "[0:13, picture]", "[0:12] Two. Three."]


@needs_a_browser
def test_what_cannot_be_heard_is_still_seen_and_says_why(call, heard):
    call("code_browser", url="HERE/mute")
    r = call("code_page", do="watch")
    assert "It has no sound." in r["output"] and r["pictures"][-1][0].endswith("0:07")         # all of it, not the seconds until that was clear
    # From another address the browser gives out neither its sound nor its picture; what shows on the page it does.
    call("code_browser", url="HERE/elsewhere")
    r = call("code_page", do="watch")
    assert "comes from another address" in r["output"] and r["pictures"] and not heard


@needs_a_browser
def test_what_cannot_be_watched_says_what_to_do(call, heard, monkeypatch):
    call("code_browser", url="HERE/none")
    r = call("code_page", do="watch")
    assert r["status"] == "error" and "no video on this page" in r["output"] and "ask the user to do that on the page" in r["output"]
    call("code_browser", url="HERE/broken")
    r = call("code_page", do="watch")
    assert r["status"] == "error" and "ask the user to do that on the page" in r["output"]
    call("code_browser", url="HERE/")
    assert "0:08 long" in call("code_page", do="watch", text="1:00")["output"]
    assert "1:20-2:00" in call("code_page", do="watch", text="the good part")["summary"]
    # The user presses Stop: at once, and the video stands still again.
    monkeypatch.setattr(ToolContext, "should_cancel", lambda self: True, raising=False)
    live = call.live()
    with pytest.raises(browser.PageError, match="Stopped"):
        watching.watch(live, None, "", lambda: True)
    assert live.js("filmed(1)")["paused"] and live.acting == ""


@needs_a_browser
def test_a_server_that_only_gives_it_from_the_beginning(call, heard):
    call("code_browser", url="HERE/stuck")
    film = watching._Film(call.live(), None, lambda: False)
    film.start()
    film.live.js = lambda js, **kw: {**film.was, "at": 0.0, "ready": 4} if js.startswith("filmed") else None        # small as it is, this one is all there already
    with pytest.raises(browser.PageError, match="without Range requests"):
        film.to(6)
    del film.live.js


def test_youtubes_own_captions_are_used_and_without_them_it_listens(monkeypatch):
    class Film:
        was = {"url": "https://www.youtube.com/watch?v=abcdefghijk"}
        def do(self, name, *more):
            return []
    monkeypatch.setattr(reach, "captions", lambda video: ("English captions", [(0.0, 2.0, video)]))
    assert watching._captions(Film()) == ("YouTube's captions, English captions", [(0.0, 2.0, "abcdefghijk")])

    def none(video):
        raise RuntimeError("TranscriptsDisabled")
    monkeypatch.setattr(reach, "captions", none)
    assert watching._captions(Film()) is None


def test_a_time_in_what_was_heard_is_the_time_in_the_video(monkeypatch):
    """Played half as fast again: a second of sound is a second and a half of the video."""
    monkeypatch.setattr(hearing, "words", lambda sound, stopped: [(0.0, 2.0, "a"), (4.0, 6.0, "b")])

    class Film:
        was, stopped = {}, None
        live = type("L", (), {"_tell": lambda self: None, "acting": ""})()
        def do(self, *a):
            pass
    pieces = 8 * hearing.RATE // 4096
    ends = [60 + (i + 1) * 4096 / hearing.RATE * 1.5 for i in range(pieces)]
    words, why = watching._said(Film(), np.full(pieces * 4096, 9000, np.int16).tobytes(), ends, 60.0, 1.5)
    assert [(round(a), round(b), w) for a, b, w in words] == [(60, 63, "a"), (66, 69, "b")] and not why
    assert watching._said(Film(), bytes(8192), [60.4], 60.0, 1.5) == ([], "It was silent.")


# ── Hearing ──────────────────────────────────────────────────────────────────
@pytest.fixture
def model(monkeypatch, tmp_path):
    there = Future()
    there.set_result(str(tmp_path / "model.bin"))
    monkeypatch.setattr(hearing, "fetch_ahead", lambda: there)


def test_the_program_that_hears_is_one_of_its_own_and_leaves_nothing_behind(model, monkeypatch, tmp_path):
    """The packaged app's way in as well: pyinstaller_entry.py --hear."""
    stand_in = tmp_path / "lib" / "pywhispercpp"
    stand_in.mkdir(parents=True)
    (stand_in / "__init__.py").write_text("")
    (stand_in / "model.py").write_text(
        "import types\nclass Model:\n    def __init__(self, path, **kw): assert path.endswith('model.bin')\n"
        "    def transcribe(self, sound, language): return [types.SimpleNamespace(t0=0, t1=150, text=f' Grüße {len(sound)} {sound.max():.2f} '),"
        " types.SimpleNamespace(t0=150, t1=200, text='[BLANK_AUDIO]')]\n", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "lib"))
    kept = tmp_path / "temp"
    kept.mkdir()
    monkeypatch.setattr(hearing.tempfile, "tempdir", str(kept))
    sound = np.full(16_000, 16_384, np.int16).tobytes()
    assert hearing.words(sound) == [(0.0, 1.5, "Grüße 16000 0.50")]
    monkeypatch.setattr(hearing, "_program", lambda: [sys.executable, str(BACKEND / "pyinstaller_entry.py"), hearing.FLAG])
    monkeypatch.setenv("PRIMNOX2_HOME", str(tmp_path / "home"))
    assert hearing.words(sound) == [(0.0, 1.5, "Grüße 16000 0.50")]
    assert not list(kept.iterdir())


def test_a_computer_it_does_not_run_on_and_a_stop_are_said(model, monkeypatch):
    monkeypatch.setattr(hearing, "_program", lambda: [sys.executable, "-c", "import os; os._exit(132)"])      # as an illegal instruction ends it
    with pytest.raises(hearing.CantHear, match="doesn't run on this computer"):
        hearing.words(bytes(100))
    monkeypatch.setattr(hearing, "_program", lambda: [sys.executable, "-c", "import time; time.sleep(60)"])
    began = time.monotonic()
    with pytest.raises(hearing.CantHear, match="stopped"):
        hearing.words(bytes(100), lambda: time.monotonic() - began > 0.5)
    assert time.monotonic() - began < 10


def test_a_download_that_failed_is_said_and_tried_again(monkeypatch):
    came = iter([OSError("no connection"), "/the/model"])

    def file(name, filename):
        assert (name, filename) == (hearing.hub.HEARING, "ggml-base-q5_1.bin")
        if isinstance(now := next(came), Exception):
            raise now
        return now
    monkeypatch.setattr(hearing.hub, "file", file)
    monkeypatch.setattr(hearing, "_getting", None)
    with pytest.raises(hearing.CantHear, match="Check the internet connection"):
        hearing.words(b"")
    assert hearing.fetch_ahead().result(5) == "/the/model" and hearing.fetch_ahead().result(0) == "/the/model"


@pytest.mark.skipif(not os.environ.get("PRIMNOX2_TEST_HEARING"), reason="set PRIMNOX2_TEST_HEARING to a folder with a talk.wav (16 kHz, 16 bit) and what is said in it, talk.json")
def test_the_real_model_hears_a_real_voice():
    at = Path(os.environ["PRIMNOX2_TEST_HEARING"])
    said = " ".join(w for _, _, w in hearing.words((at / "talk.wav").read_bytes()[44:])).lower()
    assert all(word in said for word in json.loads((at / "talk.json").read_text())), said
