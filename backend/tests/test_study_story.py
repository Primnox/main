"""A lesson told as a story: what a scene may say, and when one is written.

The model is faked. The checks are the point: a story that puts a number in
before the lesson has shown it, or answers the question a step ends on, would
teach the wrong thing in the most memorable way there is.
"""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.models import oneshot, spend
from primnox2.models.oneshot import JsonResult
from primnox2.study import lessons, routes, state, story


@pytest.fixture
def lesson():
    return lessons.create("AVL rotations", quick=True)


@pytest.fixture(autouse=True)
def nothing_pending():
    story._failed.clear()
    story._writing.clear()


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def told(n, *, cast=(("the seesaw", "the AVL tree"),), **scenes):
    """A story of `n` scenes, some of them replaced: told(4, s2="…") changes the second."""
    return {"title": "The seesaw keeper", "cast": [{"in_story": a, "in_lesson": b} for a, b in cast],
            "scenes": [{"step": i, "text": scenes.get(f"s{i}", f"The keeper looks at the seesaw once more, number {i}.")}
                       for i in range(1, n + 1) if scenes.get(f"s{i}", "") is not None]}


class Teller:
    def __init__(self, *replies):
        self.replies, self.calls, self.kw = list(replies), [], []

    def __call__(self, messages, schema, **kw):
        assert schema is story.SCHEMA
        self.calls.append(messages)
        self.kw.append(kw)
        r = self.replies.pop(0)
        return JsonResult(None, r, "", 0, 0, "fake", "error") if isinstance(r, str) \
            else JsonResult(r, None, json.dumps(r), 1, 1, "fake")


def tell(lesson, *replies, **kw):
    model = Teller(*replies)
    return story.tell(lesson["id"], background=False, call=model, **kw), model


# ── writing one ──────────────────────────────────────────────────────────────
def test_every_step_becomes_a_scene_and_the_story_is_kept(lesson):
    n = lesson["beats"]
    assert story.get(lesson["id"])["status"] == "none"
    out, model = tell(lesson, told(n))
    assert out["status"] == "ready" and out["story"]["title"] == "The seesaw keeper"
    assert len(out["story"]["scenes"]) == n and not any(s["plain"] for s in out["story"]["scenes"])
    assert out["story"]["cast"] == [{"in_story": "the seesaw", "in_lesson": "the AVL tree"}]
    again, silent = tell(lesson)
    assert again == out and silent.calls == []


def test_the_model_is_given_each_step_and_told_not_to_answer_its_question(lesson):
    _, model = tell(lesson, told(lesson["beats"]))
    system, user = (m["content"] for m in model.calls[0])
    ask = next(b["beat"]["predict"]["question"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    assert f"It ends on this question, which the reader answers: {ask}" in user
    assert f"Step {lesson['beats']}: " in user and f"{lesson['beats']} scenes" in system


def test_a_number_from_a_later_step_is_sent_back_and_only_that_scene_is_asked_for(lesson):
    n = lesson["beats"]
    # 50 is the fifth key to go in: nobody has heard of it in the first scene.
    out, model = tell(lesson, told(n, s1="Guest 30 sits down, and 50 is already waiting."),
                      {"title": "x", "cast": [], "scenes": [{"step": 1, "text": "Guest 30 sits down alone."}]})
    sent_back = model.calls[1][-1]["content"]
    assert "Scene 1: it mentions 50, which the lesson hasn't shown by then" in sent_back and "Scene 2" not in sent_back
    assert out["story"]["title"] == "The seesaw keeper"
    assert [s["plain"] for s in out["story"]["scenes"]] == [False] * n
    assert out["story"]["scenes"][0]["text"] == "Guest 30 sits down alone."


def test_a_scene_that_answers_its_steps_question_is_not_told(lesson):
    beat = next(b for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    answer = beat["beat"]["predict"]["choices"][beat["beat"]["predict"]["answer"]]["text"]
    spoiler = {f"s{beat['index'] + 1}": f"The keeper knew what to do: {answer.lower()}."}
    out, model = tell(lesson, told(lesson["beats"], **spoiler), told(lesson["beats"], **spoiler))
    assert "gives away the answer" in model.calls[1][-1]["content"]
    scene = out["story"]["scenes"][beat["index"]]
    assert scene == {"text": beat["beat"]["say"], "plain": True}, "the lesson's own words take its place"


@pytest.mark.parametrize("bad", ["", None, "word " * 90])
def test_a_missing_or_endless_scene_falls_back_to_the_lessons_words(lesson, bad):
    n = lesson["beats"]
    out, _ = tell(lesson, told(n, s3=bad), told(n, s3=bad))
    assert [i for i, s in enumerate(out["story"]["scenes"]) if s["plain"]] == [2]


def test_a_story_that_is_mostly_not_one_is_not_shown(lesson):
    out, _ = tell(lesson, told(1), told(1))
    assert out["status"] == "failed" and out["story"] is None and "Try again" in out["reason"]


def test_the_cast_only_names_what_is_in_the_lesson(lesson):
    out, _ = tell(lesson, told(lesson["beats"], cast=(("the seesaw", "a node"), ("a dragon", "quantum entanglement"),
                                                       ("", "balance"), ("the keeper", "rebalancing by rotation"))))
    assert [c["in_lesson"] for c in out["story"]["cast"]] == ["a node", "rebalancing by rotation"]


# ── the reader's own world ───────────────────────────────────────────────────
def test_it_can_be_told_again_about_something_the_reader_likes(lesson):
    n = lesson["beats"]
    tell(lesson, told(n))
    out, model = tell(lesson, {**told(n), "title": "Extra time"}, about="  football ", again=True)
    assert "“football”" in model.calls[0][0]["content"]
    assert out["story"]["about"] == "football" and out["story"]["title"] == "Extra time"


def test_what_the_learner_said_about_themselves_is_told_to_the_writer(lesson):
    state.edit(lesson["id"], "level", "I am eleven")
    _, model = tell(lesson, told(lesson["beats"]))
    assert "Their level, as they put it: I am eleven" in model.calls[0][0]["content"]


def test_when_telling_it_again_fails_the_first_one_stays(lesson):
    first, _ = tell(lesson, told(lesson["beats"]))
    out, _ = tell(lesson, "The model is gone.", again=True)
    assert out["status"] == "ready" and out["story"] == first["story"]
    assert out["reason"] == "The story couldn’t be written (The model is gone). Try again."


# ── when there is none ───────────────────────────────────────────────────────
def test_with_nobody_to_write_it_the_reason_is_what_to_change(lesson):
    out, _ = tell(lesson, oneshot.NO_LOCAL_MODEL)
    assert out["status"] == "failed" and out["reason"] == oneshot.NO_LOCAL_MODEL
    limit = f"{spend.LIMIT_WORDS}1.00 for paid models is used up, so nothing was sent."
    out, _ = tell(lesson, limit)
    assert out["limit_reached"] and out["reason"] == limit


def test_a_story_of_other_words_is_written_again(lesson, client):
    tell(lesson, told(lesson["beats"]))
    longer = client.post(f"/lessons/{lesson['id']}/insert", json={"value": 25}).json()
    assert story.get(lesson["id"])["status"] == "none"
    out, model = tell(longer, told(longer["beats"]))
    assert len(out["story"]["scenes"]) == longer["beats"] and len(model.calls) == 1


def test_a_lesson_still_being_written_waits(lesson):
    lessons._running[lesson["id"]] = 1
    try:
        lessons._update(lesson["id"], status="generating")
        out, model = tell(lesson)
        assert out["status"] == "waiting" and model.calls == []
    finally:
        lessons._running.pop(lesson["id"])


def test_a_lesson_with_no_engine_is_checked_against_its_own_words():
    outline = {"title": "Photosynthesis", "concepts": ["chlorophyll"], "engine": None,
               "beat_goals": ["Light reaches the leaf", "Water rises 90 metres"]}
    made = lessons.create("photosynthesis", background=False, call=lambda m, s, **k: JsonResult(
        outline if "beat_goals" in s["properties"] else None, None if "beat_goals" in s["properties"] else "no", "", 1, 1, "f"))
    out, model = tell(made, told(2, s1="A cook lights 90 stoves.", s2="Ninety, or 90, floors up."),
                      told(2, s1="A cook lights the stove."))
    assert "Scene 1: it mentions 90" in model.calls[1][-1]["content"]
    assert [s["plain"] for s in out["story"]["scenes"]] == [False, False]


# ── over http ────────────────────────────────────────────────────────────────
def test_the_routes(client, lesson, monkeypatch):
    model = Teller(told(lesson["beats"]))
    monkeypatch.setattr(oneshot, "complete_json_any", model)
    monkeypatch.setattr(story.threading, "Thread", Inline)
    url = f"/lessons/{lesson['id']}/story"
    assert client.get(url).json() == {"status": "none", "story": None, "reason": None, "limit_reached": False}
    assert client.post(url, json={}).json()["status"] == "ready"
    assert client.get(url).json()["story"]["title"] == "The seesaw keeper"
    r = client.post(url, json={"about": "x" * 81, "again": True})
    assert r.status_code == 400 and "under 80 characters" in r.json()["detail"]
    assert client.get("/lessons/ls_missing/story").status_code == 404
    assert client.post("/lessons/ls_missing/story", json={}).status_code == 404


class Inline:
    def __init__(self, target, args=(), **_kw):
        self.start = lambda: target(*args)


def test_two_asks_at_once_write_one_story(lesson, monkeypatch):
    inside = {}

    class Nested(Teller):
        def __call__(self, messages, schema, **kw):
            inside["status"] = story.tell(lesson["id"], background=False, call=Teller())["status"]
            return super().__call__(messages, schema, **kw)
    story.tell(lesson["id"], background=False, call=Nested(told(lesson["beats"])))
    assert inside["status"] == "writing" and story.get(lesson["id"])["status"] == "ready"
