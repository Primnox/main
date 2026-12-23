"""The course's next lesson, written while this one is studied (study/ahead.py),
and the model call that gives way to whoever needs it (oneshot.complete_json_spare)."""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.models import local_slots, oneshot
from primnox2.settings import tunables
from primnox2.study import ahead, course_map, courses, lessons, outline, routes
from test_study_course_map import BOOK, _add, _book_pages, _map, _no_model, _pdf
from test_study_lessons import Model

try:
    from conftest import wait_until
except ImportError:  # pragma: no cover
    from tests.conftest import wait_until


@pytest.fixture(autouse=True)
def on_this_computer(monkeypatch):
    monkeypatch.setattr(outline.oneshot, "complete_json_any", _no_model)
    monkeypatch.setattr(oneshot, "active_is_local", lambda: True)
    outline._asked_at.clear()
    ahead._failed.clear()


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def _listed(client) -> set[str]:
    return {r["id"] for r in client.get("/lessons").json()["lessons"]}


def _course() -> dict:
    course = courses.create("CS 201")
    _add(course, "book.pdf", _pdf(_book_pages(), BOOK))
    _map(course)
    return course


def _lesson(course: dict, topic: str = "Trees: introduction") -> dict:
    return lessons.create(topic, course_id=course["id"], background=False, call=Model())


def _topic(course: dict, title: str) -> dict:
    return next(t for t in course_map.view(course["id"])["topics"] if t["title"] == title)


def test_the_next_topic_is_written_out_of_sight_and_is_there_when_it_is_started(client):
    course = _course()
    here = _lesson(course)
    made = ahead.prepare(here["id"], call=Model())
    after = _topic(course, "Binary search trees")
    assert (after["state"], after["ahead"], after["lesson_id"]) == ("new", "ready", made)
    seen = course_map.view(course["id"])
    assert (seen["done"], seen["other_lessons"]) == (0, []), "it says nothing about the student"
    assert here["id"] in _listed(client) and made not in _listed(client)
    # Started by its topic, as a screen that hasn't heard of it would.
    opened = client.post("/lessons", json={"topic": after["ask"], "depth": "beginner", "course_id": course["id"]}).json()
    assert opened["id"] == made and opened["status"] == "ready" and opened["lesson"]["beats"]
    assert made in _listed(client)
    assert _topic(course, "Binary search trees")["state"] == "started"


def test_opening_it_from_the_map_makes_it_a_lesson_like_any_other(client):
    course = _course()
    made = ahead.prepare(_lesson(course)["id"], call=Model())
    assert client.get(f"/lessons/{made}").status_code == 200
    assert _topic(course, "Binary search trees")["ahead"] is None
    assert made in _listed(client)


def test_it_starts_half_way_once_and_only_on_a_model_on_this_computer(client, monkeypatch):
    course = _course()
    here = _lesson(course)
    asked: list[str] = []
    monkeypatch.setattr(ahead, "prepare", lambda lesson_id, **_: asked.append(lesson_id))
    half = (here["beats"] + 1) // 2 - 1
    assert half > 0

    def step(n):
        assert client.post(f"/lessons/{here['id']}/step", json={"step": n}).status_code == 200

    step(half - 1)
    time.sleep(0.1)
    assert asked == []
    step(half)
    wait_until(lambda: asked == [here["id"]], what="the next lesson to be started")
    asked.clear()
    monkeypatch.setattr(oneshot, "active_is_local", lambda: False)
    step(here["beats"] - 1)
    monkeypatch.setattr(oneshot, "active_is_local", lambda: True)
    monkeypatch.setattr(tunables, "get", lambda key, _get=tunables.get: 0 if key == "drawing.ahead" else _get(key))
    step(here["beats"] - 1)
    time.sleep(0.2)
    assert asked == [], "never on a paid model, nor where it was switched off"


def test_nothing_is_written_twice_or_beside_another_lesson(monkeypatch):
    course = _course()
    here = _lesson(course)
    monkeypatch.setitem(lessons._running, "ls_other", 1)
    assert ahead.prepare(here["id"], call=Model()) is None
    monkeypatch.delitem(lessons._running, "ls_other")
    assert ahead.prepare(here["id"], call=Model())
    assert ahead.prepare(here["id"], call=Model()) is None, "it is there"
    assert ahead.prepare(lessons.create("AVL rotations", quick=True)["id"], call=Model()) is None, "no course, no next"


def test_one_that_came_to_nothing_leaves_no_trace_and_is_not_tried_at_every_step(client):
    course = _course()
    here = _lesson(course)
    before = _listed(client)
    assert ahead.prepare(here["id"], call=_no_model) is None
    after = _topic(course, "Binary search trees")
    assert (after["state"], after["ahead"], after["lesson_id"]) == ("new", None, None)
    assert _listed(client) == before
    calls = Model()
    assert ahead.prepare(here["id"], call=calls) is None
    ahead._failed.clear()
    assert ahead.prepare(here["id"], call=calls)


def test_a_lesson_of_the_students_own_stands_before_the_one_written_ahead():
    course = _course()
    ahead.prepare(_lesson(course)["id"], call=Model())
    # At another depth it is another lesson, so it is written.
    own = lessons.create("Binary search trees", depth=lessons.LEVELS[-1], course_id=course["id"],
                         background=False, call=Model())
    assert _topic(course, "Binary search trees")["lesson_id"] == own["id"]


def test_a_deleted_course_takes_what_was_written_ahead_with_it(client):
    course = _course()
    here = _lesson(course)
    made = ahead.prepare(here["id"], call=Model())
    courses.delete(course["id"])
    assert lessons.get(made) is None
    assert here["id"] in _listed(client)


# ── a call that gives way ────────────────────────────────────────────────────
class Ollama:
    """A model that takes its time, and notices who hangs up."""

    def __init__(self):
        self.asked, self.left = 0, 0
        self.go = threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                outer.asked += 1
                while not outer.go.wait(0.02):
                    self.connection.settimeout(0.01)
                    try:
                        if self.connection.recv(1) == b"":
                            outer.left += 1
                            return
                    except TimeoutError:
                        pass
                body = json.dumps({"message": {"content": '{"ok": 1}'}}).encode()
                self.connection.settimeout(5)
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"


@pytest.fixture
def ollama(monkeypatch):
    model = Ollama()
    monkeypatch.setattr(oneshot, "_target", lambda *_a: (model.url, "gemma"))
    monkeypatch.setattr(oneshot, "QUIET_S", 0.05)
    monkeypatch.setattr(oneshot, "_LOOK_S", 0.02)
    monkeypatch.setattr(local_slots, "GATE", local_slots.Gate(lambda: 1))
    yield model
    model.go.set()
    model.server.shutdown()


def _spare(**kw) -> tuple[threading.Thread, list]:
    got: list = []
    t = threading.Thread(target=lambda: got.append(oneshot.complete_json_spare([], {}, timeout_s=20, **kw)), daemon=True)
    t.start()
    return t, got


def test_it_hangs_up_when_somebody_needs_the_model_and_asks_again_after(ollama):
    t, got = _spare()
    wait_until(lambda: ollama.asked == 1, what="the spare call")
    began = time.monotonic()
    with local_slots.slot():                                  # a chat, a question, anything
        assert time.monotonic() - began < 3, "nobody waits for it to finish"
        wait_until(lambda: ollama.left == 1, what="the model to be let go of")
        time.sleep(0.2)
        assert ollama.asked == 1, "it waits its turn"
    wait_until(lambda: ollama.asked == 2, what="the call to be made again")
    ollama.go.set()
    t.join(5)
    assert got[0].data == {"ok": 1}


def test_once_it_is_wanted_it_gives_way_to_nobody(ollama):
    wanted = threading.Event()
    t, got = _spare(wanted=wanted.is_set)
    wait_until(lambda: ollama.asked == 1, what="the spare call")
    wanted.set()
    other = threading.Thread(target=lambda: local_slots.GATE.acquire(), daemon=True)
    other.start()
    time.sleep(0.2)
    assert ollama.left == 0
    ollama.go.set()
    t.join(5)
    assert got[0].ok


def test_it_waits_for_quiet_and_stops_when_nobody_can_want_it(ollama):
    gone = threading.Event()
    with local_slots.slot():
        t, got = _spare(gone=gone.is_set)
        time.sleep(0.2)
        assert ollama.asked == 0
        gone.set()
        t.join(5)
    assert not got[0].ok and got[0].unanswered == "error"


def test_a_model_that_is_not_there_is_an_answer_not_an_exception(monkeypatch, ollama):
    monkeypatch.setattr(oneshot, "_target", lambda *_a: ("http://127.0.0.1:9", "gemma"))
    out = oneshot.complete_json_spare([], {}, timeout_s=5)
    assert not out.ok and "didn't answer" in out.error
