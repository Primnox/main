"""Review: finished lessons' questions, brought back in time (study/review.py).

Over HTTP on a bare app, like the lesson tests. `clock` moves the days: every
time here comes from service.now_ms.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.models.oneshot import JsonResult
from primnox2.storage import db
from primnox2.study import courses, lessons, practice, recall, review, routes, service

HOUR = 3600 * 1000


class Clock:
    def __init__(self):
        self.now = datetime(2026, 3, 10, 18, 0)

    def ms(self):
        return int(self.now.timestamp() * 1000)

    def forward(self, **kw):
        self.now += timedelta(**kw)

    def in_days(self, days):
        """A date picked in the course form: that day's midnight, here."""
        day = self.now + timedelta(days=days)
        return int(datetime(day.year, day.month, day.day).timestamp() * 1000)


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(service, "now_ms", c.ms)
    return c


@pytest.fixture
def client(clock, monkeypatch):
    with db.tx() as c:
        for table in ("study_lessons", "study_courses", "study_course_lessons", "study_review_lessons",
                      "study_cards", "study_reviews", "study_attempts"):
            c.execute(f"DELETE FROM {table}")
    review._asked_at.clear()
    # Writing questions is a model call on a thread; tests that want one run it here.
    monkeypatch.setattr(review.threading, "Thread", lambda **kw: type("T", (), {"start": lambda self: None})())
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def finish(client, topic="AVL rotations", course_id=None):
    lesson = client.post("/lessons", json={"topic": topic, "quick": True, "course_id": course_id}).json()
    client.post(f"/lessons/{lesson['id']}/step", json={"step": lesson["beats"] - 1})
    return lesson["id"]


def right(q):
    return practice.make(practice_skill(q), q["seed"]).answer


def practice_skill(q):
    return next(k for k, v in practice.NAMES.items() if v == q["about"])


def answer(client, q, correct=True):
    n = right(q)
    out = client.post(f"/review/cards/{q['card_id']}/answer",
                      json={"seed": q["seed"], "choice": n if correct else (n + 1) % len(q["choices"])})
    assert out.status_code == 200, out.text
    return out.json()


def ask(client, **params):
    out = client.get("/review/session", params=params)
    assert out.status_code == 200, out.text
    return out.json()["questions"]


def text_lesson(title="Photosynthesis", says=(
        "Chlorophyll in the leaf absorbs red and blue light and reflects green light.",
        "The light splits water, which releases oxygen into the air."), finished=True, engine=None, asks=None):
    """A lesson the model wrote, as it is stored."""
    beats = [{"index": i, "beat": {"say": say, "defines": ["Chlorophyll"] if i == 0 else [], "draw": [],
                                   "predict": (asks or {}).get(i)},
              "frames": [{"objects": [{"id": f"o{i}"}], "links": []}], "duration_s": 5, "step_offsets": [0]}
             for i, say in enumerate(says)]
    lid = f"ls_{title.lower().replace(' ', '_')}"
    ts = service.now_ms()
    with db.tx() as c:
        c.execute("INSERT INTO study_lessons (id, title, topic, status, current_step, lesson_json, created_at,"
                  " updated_at) VALUES (?,?,?,?,?,?,?,?)",
                  (lid, title, title, "ready", len(beats) - 1 if finished else 0,
                   json.dumps({"title": title, "engine": engine, "beats": beats}), ts, ts))
    return lid


WRITTEN = {"questions": [{"step": 1, "question": "Where does the oxygen that plants release come from?",
                          "answer": "water", "quote": "The light splits water, which releases oxygen"}]}


def says(data, **kw):
    return lambda *a, **k: JsonResult(data, None if data else "no", "", 1, 1, "fake", **kw)


# ── what a finished lesson leaves ────────────────────────────────────────────
def test_a_lesson_is_reviewed_once_it_is_finished_and_not_before(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    assert client.get("/review").json()["total"] == 0
    client.post(f"/lessons/{lesson['id']}/step", json={"step": lesson["beats"] - 1})
    client.post(f"/lessons/{lesson['id']}/step", json={"step": 0})          # looked back: still finished
    seen = client.get("/review").json()
    assert (seen["due"], seen["new"], seen["total"], seen["writing"]) == (1, 1, 1, 0)
    assert seen["lessons"] == [{"lesson_id": lesson["id"], "cards": 1, "due": 1, "strength": 0.0}]


def test_two_lessons_on_one_skill_ask_it_once_and_deleting_one_keeps_it(client):
    first, second = finish(client), finish(client)
    q, = ask(client)
    assert q["lesson_id"] == second
    client.delete(f"/lessons/{second}")
    assert [x["lesson_id"] for x in ask(client)] == [first]
    client.delete(f"/lessons/{first}")
    assert ask(client) == [] and client.get("/review").json()["total"] == 0


def test_every_built_in_lesson_can_be_reviewed(client):
    for key in lessons.BUILT_IN:
        finish(client, {"avl": "avl", "stack_vs_queue": "stack vs queue", "bfs": "bfs", "dfs": "dfs"}.get(
            key, key.replace("_", " ")))
    asked = ask(client, ahead=True)
    assert {q["about"] for q in asked} == {v for k, v in practice.NAMES.items() if not k.startswith("maths")}


def test_the_question_does_not_carry_its_answer(client):
    finish(client)
    q, = ask(client)
    assert not {"answer", "why", "after", "correct"} & set(q)
    assert q["question"] and len(q["choices"]) >= 2 and q["frame"]["objects"]


# ── answering ────────────────────────────────────────────────────────────────
def test_a_right_answer_comes_back_in_days_with_new_numbers(client, clock):
    finish(client)
    q, = ask(client)
    out = answer(client, q)
    assert out["correct"] and out["again"] is None and out["why"] and out["after"]["objects"]
    assert out["answer_text"] == q["choices"][out["answer"]]
    assert out["next"]["days"] == 3
    seen = client.get("/review").json()
    assert (seen["due"], seen["next_days"], seen["answered_today"], seen["right_today"]) == (0, 3, 1, 1)
    clock.forward(days=2)
    assert ask(client) == []
    clock.forward(days=1)
    again, = ask(client)
    assert again["card_id"] == q["card_id"] and not again["new"]
    assert (again["question"], again["frame"]) != (q["question"], q["frame"])
    assert answer(client, again)["next"]["days"] == 11


def test_a_wrong_answer_is_asked_again_now_and_tomorrow(client, clock):
    finish(client)
    q, = ask(client)
    out = answer(client, q, correct=False)
    assert not out["correct"] and out["next"]["days"] == 1
    assert out["again"]["card_id"] == q["card_id"] and out["again"]["seed"] != q["seed"]
    fixed = answer(client, out["again"])
    assert fixed["correct"] and fixed["next"]["days"] == 1
    seen = client.get("/review").json()
    assert (seen["answered_today"], seen["right_today"]) == (1, 0)     # what they first thought
    clock.forward(days=1)
    assert len(ask(client)) == 1


def test_i_dont_know_is_a_miss_that_shows_the_answer(client):
    finish(client)
    q, = ask(client)
    out = client.post(f"/review/cards/{q['card_id']}/answer", json={"seed": q["seed"], "choice": None}).json()
    assert out["correct"] is False and out["answer"] == right(q)


def test_a_guess_is_taken_back_as_if_it_had_been_a_miss(client):
    finish(client)
    q, = ask(client)
    out = answer(client, q)
    back = client.post(f"/review/answers/{out['review_id']}/guessed").json()
    assert back["correct"] is False and back["next"]["days"] == 1 and back["again"]["card_id"] == q["card_id"]
    row = db.connect().execute("SELECT * FROM study_cards").fetchone()
    assert row["reps"] == 1 and row["stability"] == pytest.approx(0.40255)
    assert client.get("/review").json()["right_today"] == 0
    # Only the last answer: an older one has been built on since.
    answer(client, back["again"])
    assert client.post(f"/review/answers/{out['review_id']}/guessed").status_code == 400


def test_practising_the_same_day_never_pushes_a_question_further_away(client):
    finish(client)
    q, = ask(client)
    answer(client, q)
    for extra in ask(client, ahead=True):
        assert answer(client, extra)["next"]["days"] == 3


def test_a_day_starts_at_four_in_the_morning(client, clock):
    finish(client)
    clock.forward(hours=8)                        # 2 am: still the same evening
    out = answer(client, ask(client)[0], correct=False)
    assert out["next"]["days"] == 1
    clock.forward(hours=1)
    assert ask(client) == []
    clock.forward(hours=1)
    assert len(ask(client)) == 1


def test_bad_answers_are_refused_with_a_sentence(client):
    lesson = finish(client)
    q, = ask(client)
    url = f"/review/cards/{q['card_id']}"
    for path, body, status in [("answer", {"seed": q["seed"], "choice": 9}, 400),
                               ("grade", {"knew": True}, 400), ("reveal", {}, 400)]:
        out = client.post(f"{url}/{path}", json=body)
        assert out.status_code == status and out.json()["detail"].endswith(".")
    client.delete(f"/lessons/{lesson}")
    gone = client.post(f"{url}/answer", json={"seed": 1, "choice": 0})
    assert gone.status_code == 404 and q["card_id"] not in gone.json()["detail"]
    assert client.post("/review/answers/rv_none/guessed").status_code == 404


def test_a_question_can_be_put_away_for_good_and_brought_back(client):
    finish(client)
    q, = ask(client)
    assert client.delete(f"/review/cards/{q['card_id']}").status_code == 200
    finish(client)                                 # the same lesson again doesn't bring it back
    assert ask(client) == []
    assert client.delete(f"/review/cards/{q['card_id']}").status_code == 404
    client.post(f"/review/cards/{q['card_id']}/restore")
    assert len(ask(client)) == 1


# ── what today holds ─────────────────────────────────────────────────────────
@pytest.fixture
def tuned(monkeypatch):
    def set_to(**values):
        real = review._tunable
        values = {f"review.{k}": v for k, v in values.items()}
        monkeypatch.setattr(review, "_tunable", lambda key: values.get(key) or real(key))
    return set_to


TOPICS = ["avl", "binary search", "merge sort", "quick sort", "bubble sort", "bfs", "dfs", "stack", "queue"]


def test_new_questions_come_a_few_a_day(client, clock, tuned):
    tuned(new_per_day=4)
    for t in TOPICS:
        finish(client, t)
    assert client.get("/review").json()["due"] == 4
    for q in ask(client):
        answer(client, q)
    seen = client.get("/review").json()
    assert (seen["due"], seen["next_days"]) == (0, 1)      # the rest wait for tomorrow
    clock.forward(days=1)
    assert client.get("/review").json()["due"] == 4


def test_a_close_exam_brings_every_question_in_before_it(client, clock, tuned):
    tuned(new_per_day=2)
    course = courses.create("Algorithms", exam_at=clock.in_days(5))["id"]
    for t in TOPICS:
        finish(client, t, course)
    assert client.get("/review").json()["due"] == 5        # nine in the two days before the last looks
    asked: set[str] = set()
    for _ in range(5):
        for q in ask(client):
            asked.add(q["card_id"])
            answer(client, q)
        clock.forward(days=1)
    assert len(asked) == 9
    seen = client.get("/review").json()["courses"][0]
    assert seen["exam_days"] == 0 and seen["asked"] == 9 and seen["ready"] > 0.93


def test_the_exam_date_pulls_forward_what_was_already_planned(client, clock):
    course = courses.create("Trees")["id"]
    finish(client, course_id=course)
    answer(client, ask(client)[0])
    clock.forward(days=3)
    assert answer(client, ask(client)[0])["next"]["days"] == 11
    courses.update(course, name="Trees", exam_at=clock.in_days(6))
    assert client.get("/review").json()["next_days"] in (3, 4, 5)
    courses.update(course, name="Trees", exam_at=None)
    assert client.get("/review").json()["next_days"] == 11


def test_a_course_can_be_reviewed_on_its_own(client, clock):
    course = courses.create("Trees", exam_at=clock.in_days(20))["id"]
    finish(client, "avl", course)
    finish(client, "merge sort")
    assert {q["about"] for q in ask(client)} == {"AVL rotations", "Merge sort"}
    assert [q["about"] for q in ask(client, course_id=course)] == ["AVL rotations"]
    view, = client.get("/review").json()["courses"]
    assert view == {"course_id": course, "cards": 1, "due": 1, "asked": 0, "exam_days": 20, "ready": 0.0}
    assert client.get("/review/session", params={"course_id": "crs_gone"}).status_code == 400


def test_one_lesson_can_be_asked_about_as_soon_as_it_is_finished(client):
    first, second = finish(client, "avl"), finish(client, "avl")
    finish(client, "merge sort")
    for lesson in (first, second):               # one card, taught by both
        asked = ask(client, lesson_id=lesson, ahead=True)
        assert len(asked) == 3 and {q["about"] for q in asked} == {"AVL rotations"}
        assert len({q["seed"] for q in asked}) == 3
    assert set(client.get("/review").json()["about"]) == {"Merge sort", "AVL rotations"}


def test_the_most_forgotten_come_first_and_lessons_are_mixed(client, clock, tuned):
    for t in ("avl", "merge sort", "bfs"):
        finish(client, t)
    got = {q["about"]: answer(client, q) for q in ask(client)}
    assert len(got) == 3
    clock.forward(days=3)
    for q in ask(client):
        answer(client, q, correct=q["about"] != "Merge sort")
    clock.forward(days=30)
    assert ask(client)[0]["about"] == "Merge sort"
    # Little to practise: each skill several times, never twice running.
    about = [q["about"] for q in ask(client, ahead=True)]
    assert len(about) == 8 and all(a != b for a, b in zip(about, about[1:]))


def test_a_round_is_kept_short_and_says_what_is_left(client, tuned):
    tuned(session=5)
    for t in TOPICS:
        finish(client, t)
    out = client.get("/review/session").json()
    assert (len(out["questions"]), out["left"]) == (5, 4)


# ── lessons nothing here computes ────────────────────────────────────────────
def test_the_model_writes_questions_for_a_lesson_without_an_engine(client):
    lid = text_lesson()
    assert client.get("/review").json()["writing"] == 1
    review.catch_up(background=False, call=says(WRITTEN))
    q, = ask(client)
    assert (q["kind"], q["choices"], q["about"], q["step"]) == ("recall", None, "Photosynthesis", 1)
    url = f"/review/cards/{q['card_id']}"
    shown = client.post(f"{url}/reveal", json={"typed": "Water."}).json()
    assert shown == {"answer_text": "water", "matches": True, "after": {"objects": [{"id": "o1"}], "links": []},
                     "why": "The light splits water, which releases oxygen into the air."}
    out = client.post(f"{url}/grade", json={"knew": True}).json()
    assert out["correct"] and out["next"]["days"] == 3
    review.catch_up(background=False, call=says(None))       # asked for once, not on every visit
    assert client.get("/review").json()["total"] == 1
    assert client.delete(f"/lessons/{lid}").status_code == 200


def test_the_model_marks_a_typed_answer_but_only_when_it_is_needed(client, monkeypatch):
    text_lesson()
    review.catch_up(background=False, call=says(WRITTEN))
    url = f"/review/cards/{ask(client)[0]['card_id']}"
    calls = []

    def judge(*a, **k):
        calls.append(a)
        return JsonResult({"verdict": "wrong", "missing": "It is split from water."}, None, "", 1, 1, "fake")
    monkeypatch.setattr(recall.oneshot, "complete_json_any", judge)
    assert client.post(f"{url}/judge", json={"typed": "the water"}).json() == {"verdict": "right", "missing": ""}
    assert calls == []
    assert client.post(f"{url}/judge", json={"typed": "the air"}).json()["verdict"] == "wrong"
    assert client.post(f"{url}/judge", json={"typed": " "}).status_code == 400
    monkeypatch.setattr(recall.oneshot, "complete_json_any", says(None))
    assert client.post(f"{url}/judge", json={"typed": "the air"}).json() == {"verdict": None, "missing": ""}


def test_no_model_is_tried_again_later_and_then_the_captions_are_used(client, clock):
    text_lesson()
    calls = []

    def nobody(*a, **k):
        calls.append(1)
        return JsonResult(None, "The local model didn't answer.", "", 1, 1, "fake", "error")
    for _ in range(3):
        review.catch_up(background=False, call=nobody)
        review.catch_up(background=False, call=nobody)       # not asked twice in the same few minutes
        clock.forward(minutes=11)
    assert len(calls) == 3
    q, = ask(client)
    assert q["question"].startswith("_____ in the leaf")


def test_old_finished_lessons_are_not_all_written_at_once(client, tuned):
    tuned(new_per_day=2)
    for n in range(10):
        text_lesson(f"Topic {n}")
    calls = []

    def model(*a, **k):
        calls.append(1)
        return JsonResult(WRITTEN, None, "", 1, 1, "fake")
    review.catch_up(background=False, call=model)
    assert len(calls) == 4


ASK = {"question": "What does the CPU connect to next?", "answer": 1, "choices": [
    {"text": "Disk", "expect": {"kind": "connect"}}, {"text": "Cache", "expect": {"kind": "connect"}},
    {"text": "Screen", "expect": {"kind": "connect"}}]}


def test_a_diagram_lessons_own_questions_come_back_with_the_choices_moved(client):
    text_lesson("Computers", engine={"name": "diagram", "params": {}, "ops": []}, asks={0: ASK, 1: ASK})
    review.catch_up(background=False, call=says({"questions": []}))
    qs = {q["kind"]: q for q in ask(client, ahead=True)}
    q = qs["predict"]                               # step 1 is the last: nothing after it shows the answer
    assert len([x for x in ask(client, ahead=True) if x["kind"] == "predict"]) == 1
    assert sorted(q["choices"]) == ["Cache", "Disk", "Screen"] and q["frame"]["objects"] == [{"id": "o0"}]
    out = client.post(f"/review/cards/{q['card_id']}/answer",
                      json={"seed": q["seed"], "choice": q["choices"].index("Cache")}).json()
    assert out["correct"] and out["why"].startswith("The light splits") and out["after"]["objects"] == [{"id": "o1"}]
    orders = {tuple(x["choices"]) for _ in range(12) for x in ask(client, ahead=True) if x["choices"]}
    assert len(orders) > 1


def test_a_maths_lesson_keeps_the_questions_the_practice_does_not_cover(client):
    engine = {"name": "maths", "params": {"expression": "(x + 1)(x + 2)"},
              "ops": [{"op": "expand", "args": {}}, {"op": "square", "args": {}}]}

    def ask_about(kind):
        return {"question": f"{kind}?", "answer": 0,
                "choices": [{"text": "a", "expect": {"kind": kind}}, {"text": "b", "expect": {"kind": kind}}]}
    text_lesson("Brackets", engine=engine, says=("One.", "Two.", "Three."),
                asks={0: ask_about("expand"), 1: ask_about("square")})
    assert sorted((q["kind"], q["question"]) for q in ask_all(client)) == [("practice", None), ("predict", "square?")]


def ask_all(client):
    client.get("/review")
    return [{**q, "question": None if q["kind"] == "practice" else q["question"]}
            for q in {x["card_id"]: x for x in ask(client, ahead=True)}.values()]


# ── around it ────────────────────────────────────────────────────────────────
def test_reviews_count_as_activity_on_the_study_home(client, clock):
    finish(client)
    before = len(client.get("/lessons").json()["recent_answers"])
    answer(client, ask(client)[0])
    recent = client.get("/lessons").json()["recent_answers"]
    assert len(recent) == before + 1 and recent[-1] == clock.ms()


def test_a_step_is_saved_even_when_review_fails(client, monkeypatch):
    lesson = client.post("/lessons", json={"topic": "bfs", "quick": True}).json()

    def broken(**kw):
        raise RuntimeError("no")
    monkeypatch.setattr(review, "catch_up", broken)
    out = client.post(f"/lessons/{lesson['id']}/step", json={"step": lesson["beats"] - 1})
    assert out.status_code == 200 and out.json()["current_step"] == lesson["beats"] - 1
