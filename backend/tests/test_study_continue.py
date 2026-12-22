"""Going on with a lesson that was cut short.

The app closed, the day's money ran out, or the model went away: what had been
written was kept and the rest was not, and the only way on was a new lesson
from the start. Now the plan is saved with the lesson, so only the missing
steps are asked for, and what the learner did on it stays.
"""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.models import oneshot, spend
from primnox2.models.oneshot import JsonResult
from primnox2.storage import db
from primnox2.study import generate, lessons, plan_schema, prompts, review, routes, state

AVL = {"title": "AVL rotations", "concepts": ["AVL tree"], "beat_goals": [],
       "engine": {"name": "avl", "params": {},
                  "ops": [{"op": "insert", "args": {"key": k}} for k in (30, 20, 10)]}}
NOTES = {"title": "Photosynthesis", "concepts": [], "engine": None,
         "beat_goals": ["Light reaches the leaf", "Water comes up from the roots", "Sugar is made"]}


class Closed(BaseException):
    """The app went away in the middle of a call."""


class Model:
    """Writes `Step n.` for each step it is asked for; `then` is what happens
    from the `after`th step on: an error to give, or an exception to raise."""

    def __init__(self, outline=AVL, *, after=99, then=None, word="Step", bad=()):
        self.outline, self.after, self.then, self.word, self.bad = outline, after, then, word, set(bad)
        self.asked: list[str] = []          # the learner's half of each narration call
        self.systems: list[str] = []
        self.outlines = 0

    def __call__(self, messages, schema, **kw):
        if schema is plan_schema.OUTLINE_SCHEMA:
            self.outlines += 1
            return JsonResult(self.outline, None, json.dumps(self.outline), 1, 1, "fake")
        assert schema is prompts.NARRATION_SCHEMA
        n = len(self.asked)
        if n >= self.after:
            if isinstance(self.then, type):
                raise self.then
            return JsonResult(None, self.then, "", 0, 0, "fake", "error")
        self.asked.append(messages[1]["content"])
        self.systems.append(messages[0]["content"])
        data = {"say": f"{self.word} {n + 1}.", "draw": [], "connect": [], "sources": [], "defines": [],
                "highlight": ["n99"] if n in self.bad else []}      # not drawn: fails its checks
        return JsonResult(data, None, json.dumps(data), 1, 1, "fake")


@pytest.fixture(autouse=True)
def a_fresh_start():
    lessons._asked_at.clear()


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def todo(lesson):
    """(steps to write, how many aren't there at all, whether it goes on by itself)"""
    u = lesson["unwritten"]
    return u and (u["steps"], u["missing"], u["auto"])


def says(lesson):
    return [b["beat"]["say"] for b in sorted(lesson["lesson"]["beats"], key=lambda b: b["index"])]


def closed_while_writing(topic="AVL rotations", outline=AVL, after=1):
    with pytest.raises(Closed):
        lessons.create(topic, background=False, call=Model(outline, after=after, then=Closed))
    lessons._asked_at.clear()               # the app that opens next has asked nobody yet
    return lessons.get(lessons.list_lessons()[0]["id"])


def test_a_lesson_the_app_closed_on_goes_on_from_the_step_it_was_at():
    cut = closed_while_writing()
    assert cut["status"] == "partial" and says(cut) == ["Step 1."]
    assert todo(cut) == (3, 3, True)
    assert not {"rest", "left"} & set(cut["lesson"])       # Primnox's own bookkeeping stays with it

    model = Model(word="More")
    done = lessons.resume(cut["id"], auto=True, background=False, call=model)
    assert done["status"] == "ready" and done["reason"] is None and done["unwritten"] is None
    assert says(done) == ["Step 1.", "More 1.", "More 2.", "More 3."]
    assert model.outlines == 0 and len(model.asked) == 3
    assert "Step 1." in model.asked[0], "it is told what the lesson has already said"
    whole = lessons.create("AVL rotations", background=False, call=Model())
    assert [b["beat"]["predict"] for b in done["lesson"]["beats"]] == \
        [b["beat"]["predict"] for b in whole["lesson"]["beats"]]
    assert [b["frames"] for b in done["lesson"]["beats"]] == [b["frames"] for b in whole["lesson"]["beats"]]


def test_closing_before_the_first_step_was_written_loses_nothing_either():
    cut = closed_while_writing(after=0)
    assert cut["status"] == "failed" and cut["unwritten"]["auto"]
    model = Model()
    assert lessons.resume(cut["id"], auto=True, background=False, call=model)["beats"] == 4
    assert model.outlines == 0


def test_a_lesson_drawn_freehand_goes_on_with_the_goals_it_was_planned_with():
    cut = closed_while_writing("photosynthesis", NOTES)
    model = Model(NOTES, word="More")
    done = lessons.resume(cut["id"], background=False, call=model)
    assert says(done) == ["Step 1.", "More 1.", "More 2."]
    assert "This beat teaches: Water comes up from the roots" in model.asked[0]
    assert "This beat teaches: Sugar is made" in model.asked[1]


def test_what_the_learner_did_meanwhile_stays(client):
    cut = closed_while_writing(after=3)
    step = next(b["index"] for b in cut["lesson"]["beats"] if b["beat"]["predict"])
    client.post(f"/lessons/{cut['id']}/step", json={"step": step})
    client.post(f"/lessons/{cut['id']}/predict", json={"step": step, "choice": 0})
    client.post(f"/lessons/{cut['id']}/objects",
                json={"objects": [{"id": "co_meanwhile", "kind": "note", "x": 0, "y": 0, "w": 9, "h": 9, "data": {"text": "hm"}}]})
    done = lessons.resume(cut["id"], background=False, call=Model())
    assert done["current_step"] == step and len(done["attempts"]) == 1 and len(done["objects"]) == 1


def test_only_the_steps_the_model_never_answered_for_are_asked_again():
    gone = lessons.create("AVL rotations", background=False, call=Model(after=2, then="The model is gone."))
    assert gone["status"] == "ready" and says(gone)[:2] == ["Step 1.", "Step 2."]
    assert gone["reason"] == "2 of 4 steps use simpler wording from Primnox. The model is gone."
    assert todo(gone) == (2, 0, False), "it was asked a moment ago"
    model = Model(word="Again")
    assert lessons.resume(gone["id"], auto=True, background=False, call=model)["reason"] == gone["reason"]
    assert model.asked == []

    lessons._asked_at[gone["id"]] -= lessons.RETRY_MS
    assert lessons.get(gone["id"])["unwritten"]["auto"]
    done = lessons.resume(gone["id"], auto=True, background=False, call=model)
    assert says(done) == ["Step 1.", "Step 2.", "Again 1.", "Again 2."] and done["reason"] is None


def test_it_can_stop_again_and_still_go_on():
    cut = closed_while_writing()
    again = lessons.resume(cut["id"], background=False, call=Model(word="More", after=1, then="gone"))
    assert again["unwritten"]["steps"] == 2 and again["reason"].startswith("2 of 4 steps")
    assert lessons.resume(cut["id"], background=False, call=Model())["unwritten"] is None


def test_wording_that_failed_its_checks_is_tried_again_only_when_asked():
    made = lessons.create("AVL rotations", background=False, call=Model(bad=[0, 1]))     # the step, and its repair
    assert todo(made) == (1, 0, False) and "accuracy checks" in made["reason"]
    lessons._asked_at.clear()
    assert todo(lessons.get(made["id"])) == (1, 0, False)
    done = lessons.resume(made["id"], background=False, call=Model(word="Better"))
    assert says(done)[0] == "Better 1." and done["unwritten"] is None and done["reason"] is None


def test_going_on_by_itself_leaves_the_refused_wording_for_the_learner_to_ask_about():
    made = lessons.create("AVL rotations", background=False, call=Model(bad=[0, 1], after=3, then="gone"))
    lessons._asked_at.clear()
    assert made["unwritten"]["steps"] == 3
    model = Model(word="More")
    done = lessons.resume(made["id"], auto=True, background=False, call=model)
    assert len(model.asked) == 2 and todo(done) == (1, 0, False)
    assert done["reason"].startswith("1 of 4 steps") and "accuracy checks" in done["reason"]


def test_with_the_days_money_spent_it_waits_until_there_is_more(monkeypatch):
    limit = f"{spend.LIMIT_WORDS}1.00 for paid models is used up, so nothing was sent."
    reached = {"reached": True}
    monkeypatch.setattr(spend, "summary", lambda: reached)
    monkeypatch.setattr(oneshot, "active_is_local", lambda: False)
    made = lessons.create("AVL rotations", background=False, call=Model(after=2, then=limit))
    lessons._asked_at.clear()
    assert made["limit_reached"] and todo(lessons.get(made["id"])) == (2, 0, False)
    reached["reached"] = False
    assert todo(lessons.get(made["id"])) == (2, 0, True)


def test_a_lesson_nobody_could_write_is_written_in_its_own_place(client):
    failed = lessons.create("photosynthesis", background=False,
                            call=lambda *a, **k: JsonResult(None, oneshot.NO_LOCAL_MODEL, "", 0, 0))
    assert failed["status"] == "failed"
    lessons._asked_at.clear()
    assert todo(lessons.get(failed["id"])) == (0, 0, True)
    done = lessons.resume(failed["id"], auto=True, background=False, call=Model(NOTES))
    assert done["id"] == failed["id"] and done["status"] == "ready" and done["title"] == "Photosynthesis"


def test_an_answer_that_was_no_use_is_not_asked_for_again_by_itself():
    failed = lessons.create("photosynthesis", background=False,
                            call=lambda *a, **k: JsonResult(None, "That wasn't valid JSON.", "", 0, 0))
    lessons._asked_at.clear()
    assert todo(lessons.get(failed["id"])) == (0, 0, False)


def older(lesson_id, *, beats=None):
    """The lesson as it was saved before what is missing went with it."""
    row = db.connect().execute("SELECT lesson_json FROM study_lessons WHERE id = ?", (lesson_id,)).fetchone()
    saved = json.loads(row["lesson_json"])
    del saved["rest"], saved["left"]
    if beats is not None:
        saved["beats"] = saved["beats"][:beats]
    lessons._update(lesson_id, lesson_json=json.dumps(saved))


def test_lessons_cut_short_before_this_can_go_on_too():
    made = lessons.create("AVL rotations", background=False, call=Model(after=2, then="The model is gone."))
    older(made["id"])
    assert lessons.get(made["id"])["unwritten"]["steps"] == 2
    older_cut = closed_while_writing(after=2)
    older(older_cut["id"])
    assert todo(lessons.get(older_cut["id"])) == (2, 2, True)
    done = lessons.resume(older_cut["id"], background=False, call=Model(word="More"))
    assert says(done) == ["Step 1.", "Step 2.", "More 1.", "More 2."]


def test_one_with_no_engine_from_before_this_has_nothing_to_go_on_with():
    cut = closed_while_writing("photosynthesis", NOTES)
    older(cut["id"])
    assert lessons.get(cut["id"])["unwritten"] is None


def test_the_rest_is_written_with_what_the_learner_has_said_since(client):
    cut = closed_while_writing()
    state.edit(cut["id"], "level", "I know plain search trees")
    model = Model()
    lessons.resume(cut["id"], background=False, call=model)
    assert "Their level, as they put it: I know plain search trees" in model.systems[0]


def test_an_unfinished_lesson_takes_no_value_and_is_not_reviewed_yet(client):
    cut = closed_while_writing(after=2)
    assert cut["try_value"] is None
    r = client.post(f"/lessons/{cut['id']}/insert", json={"value": 25})
    assert r.status_code == 400 and "isn’t finished" in r.json()["detail"]
    lessons.set_step(cut["id"], 1)          # the last there is, but not the end
    review.catch_up(background=False, call=lambda *a, **k: JsonResult(None, "no", "", 0, 0))
    assert db.connect().execute("SELECT 1 FROM study_review_lessons WHERE lesson_id = ?", (cut["id"],)).fetchone() is None


def test_a_value_of_your_own_keeps_what_is_still_to_be_written(client):
    made = lessons.create("AVL rotations", background=False, call=Model(after=2, then="gone"))
    more = client.post(f"/lessons/{made['id']}/insert", json={"value": 25}).json()
    assert more["beats"] > 4 and more["unwritten"]["steps"] == 2
    model = Model(word="More")
    done = lessons.resume(made["id"], background=False, call=model)
    assert len(model.asked) == 2 and says(done)[2:4] == ["More 1.", "More 2."] and done["beats"] == more["beats"]


def test_over_http(client, monkeypatch):
    cut = closed_while_writing()
    monkeypatch.setattr(oneshot, "complete_json_any", Model(word="More"))
    monkeypatch.setattr(lessons.threading, "Thread", Inline)
    r = client.post(f"/lessons/{cut['id']}/continue", json={"auto": True})
    assert r.status_code == 200 and r.json()["status"] == "ready"
    whole = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    assert client.post(f"/lessons/{whole['id']}/continue", json={}).json()["updated_at"] == whole["updated_at"]
    assert client.post("/lessons/ls_missing/continue", json={}).status_code == 404


class Inline:
    def __init__(self, target, args=(), **_kw):
        self.start = lambda: target(*args)


def test_while_it_is_written_the_lesson_says_since_when_and_is_not_started_twice(monkeypatch):
    cut = closed_while_writing()
    seen = {}

    class Looking(Model):
        def __call__(self, messages, schema, **kw):
            now = lessons.get(cut["id"])
            seen.update(status=now["status"], since=now["writing_since"], beats=now["beats"])
            seen.setdefault("todo", todo(now))
            again = lessons.resume(cut["id"], background=False, call=Model())
            seen["again"] = again["status"]
            return super().__call__(messages, schema, **kw)
    done = lessons.resume(cut["id"], background=False, call=Looking())
    assert seen["status"] == seen["again"] == "generating" and seen["since"] and seen["beats"] == 3
    assert seen["todo"] == (3, 3, False)
    assert done["writing_since"] is None and done["beats"] == 4


def test_the_reasons_a_step_is_left_are_told_apart():
    result = generate.continue_plan(lessons.built_in_plan("avl", "beginner"), {0, 1, 2}, level="beginner",
                                    call=Model(bad=[0, 1], after=2, then="gone"))
    assert result.left == {0: generate.REFUSED, 1: generate.SILENT, 2: generate.SILENT}
