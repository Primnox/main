"""Asking about the drawing: engine facts, answer checks, branches.

The model is faked. What is under test is that the answer can only use what
the engine computed: facts come from the engine state at the learner's step,
invented numbers and unknown objects are sent back, and a second failure shows
the facts instead of an unchecked answer.
"""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.models.oneshot import JsonResult
from primnox2.study import ask, engines, lessons, routes


def reply(answer, on_topic=True, refers_to=()):
    data = {"answer": answer, "on_topic": on_topic, "refers_to": list(refers_to)}
    return JsonResult(data, None, json.dumps(data), 1, 1, "fake")


class Script:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, messages, schema, **kw):
        self.calls.append(messages)
        item = self.replies.pop(0)
        return JsonResult(None, item, "", 1, 1, "fake") if isinstance(item, str) else item


def avl_lesson():
    return lessons.create("AVL rotations", quick=True)


def answers_only(model):
    """The reply model, with the judges switched off: a judge call gets "not judged"
    and does not use up a scripted reply."""
    def call(messages, schema, **kw):
        if schema is not ask.ASK_SCHEMA:
            return JsonResult(None, "judge off in this test", "", 1, 1, "fake")
        return model(messages, schema, **kw)
    return call


def unbalanced_step(lesson):
    """The AVL beat that ends on "30 is out of balance"."""
    return next(b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])


# ── facts ────────────────────────────────────────────────────────────────────
def test_avl_facts_come_from_the_engine_state():
    state = engines.run("avl", [("insert", {"key": k}) for k in (30, 20, 10)])[3].state  # unbalanced
    fact = ask.describe("avl", state, {"id": "n30", "kind": "engine"})
    assert fact == ("n30: key 30, the root, balance +2 (left height minus right height), "
                    "left child 20, no right child, out of balance.")


def test_search_facts_name_the_value_and_the_pointers():
    steps = engines.run("search", [("binary_search", {"target": 23})], array=[2, 5, 8, 12, 16, 23, 38])
    mid = next(s for s in steps if s.kind == "mid")
    assert ask.describe("search", mid.state, {"id": "i3", "kind": "engine"}) == \
        "i3: position 3 holds 12; the mid pointer is here."
    assert ask.describe("search", mid.state, {"id": "p:lo", "kind": "engine"}) == "p:lo: the lo pointer, at position 0."


def test_graph_facts_say_neighbours_visits_and_the_frontier():
    steps = engines.run("graph", [("bfs", {"start": "a"})], nodes=["a", "b", "c"],
                        edges=[["a", "b"], ["a", "c"]])
    after_a = next(s for s in steps if s.kind == "visit")
    assert ask.describe("graph", after_a.state, {"id": "v:a", "kind": "engine"}) == \
        "v:a: node a, connected to b, c, visited 1st."
    assert "waiting in the frontier" in ask.describe("graph", after_a.state, {"id": "v:b", "kind": "engine"})


def test_a_note_is_described_by_its_own_text():
    assert ask.describe("avl", {}, {"id": "note", "kind": "library", "text": "Left is taller"}) == \
        "note: a note on the board that says “Left is taller”."


def test_the_board_at_a_step_is_rebuilt_from_the_saved_lesson():
    lesson = avl_lesson()
    board = ask.board_at(lesson["lesson"], unbalanced_step(lesson))
    assert "out of balance" in board.facts["n30"]
    assert board.steps_so_far[-1].startswith("30 is out of balance")


# ── checks ───────────────────────────────────────────────────────────────────
@pytest.fixture
def board():
    lesson = avl_lesson()
    return ask.board_at(lesson["lesson"], unbalanced_step(lesson))


def test_an_answer_from_the_facts_passes(board):
    assert ask.check(board, "why +2?", {"answer": "30's left side is two levels taller than its right.",
                                        "on_topic": True, "refers_to": ["n30"]}, 90) == []


@pytest.mark.parametrize("data,needle", [
    ({"answer": "Node 45 is unbalanced.", "on_topic": True, "refers_to": []}, "45"),
    ({"answer": "Its balance is -3.", "on_topic": True, "refers_to": []}, "-3"),
    ({"answer": "Look at node 30.", "on_topic": True, "refers_to": ["n99"]}, "n99"),
    ({"answer": "", "on_topic": True, "refers_to": []}, "empty"),
    ({"answer": "word " * 120, "on_topic": True, "refers_to": []}, "120 words"),
])
def test_an_answer_that_goes_beyond_the_board_is_sent_back(board, data, needle):
    problems = ask.check(board, "why?", data, 90)
    assert any(needle in p for p in problems), problems


def test_a_number_from_the_question_may_be_repeated(board):
    assert ask.check(board, "what if I insert 25?", {"answer": "25 would go left of 30.",
                                                     "on_topic": True, "refers_to": []}, 90) == []


# ── answering ────────────────────────────────────────────────────────────────
def test_a_bad_answer_is_repaired_with_the_exact_problem(board):
    model = Script(reply("Node 45 is the problem."), reply("Node 30 is two levels taller on the left.",
                                                          refers_to=["n30"]))
    out = ask.answer(board, "why?", ["n30"], max_words=90, repair_rounds=1, call=model)
    assert out.checked and out.repairs == 1 and out.refers_to == ["n30"]
    assert "45" in model.calls[1][-1]["content"]


def test_two_bad_answers_give_the_facts_not_an_unchecked_answer(board):
    model = Script(reply("Node 45."), reply("Node 46."))
    out = ask.answer(board, "why?", ["n30"], max_words=90, repair_rounds=1, call=model)
    assert not out.checked
    assert "couldn't give a checked answer" in out.answer
    assert board.facts["n30"] in out.answer


def test_the_model_being_down_still_answers_with_the_facts(board):
    out = ask.answer(board, "why?", ["n30"], max_words=90, repair_rounds=1, call=Script("connection refused"))
    assert not out.checked and "connection refused" in out.answer and board.facts["n30"] in out.answer


def test_an_off_topic_question_comes_back_flagged(board):
    model = Script(reply("That's outside this lesson; it's about AVL trees.", on_topic=False))
    out = ask.answer(board, "what's the weather like?", [], max_words=90, repair_rounds=1, call=model)
    assert out.checked and out.on_topic is False


def test_the_prompt_carries_the_selection_and_the_facts(board):
    model = Script(reply("30 is out of balance.", refers_to=["n30"]))
    ask.answer(board, "why +2?", ["n30"], max_words=90, repair_rounds=1, call=model)
    user = model.calls[0][1]["content"]
    assert "The learner selected:\n- n30: key 30" in user
    assert "Question: why +2?" in user


# ── routes ───────────────────────────────────────────────────────────────────
@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_asking_keeps_a_branch_on_the_lesson(client, monkeypatch):
    lesson = avl_lesson()
    step = unbalanced_step(lesson)
    monkeypatch.setattr(ask.oneshot, "complete_json",
                        answers_only(Script(reply("Its left side is two levels taller.", refers_to=["n30"]))))
    r = client.post(f"/lessons/{lesson['id']}/ask", json={"question": "why +2?", "selected": ["n30"], "step": step})
    assert r.status_code == 200, r.text
    branch = r.json()
    assert branch["refers_to"] == ["n30"] and branch["checked"] and branch["on_topic"]
    assert client.get(f"/lessons/{lesson['id']}").json()["branches"] == [branch]

    assert client.delete(f"/lessons/{lesson['id']}/branches/{branch['id']}").json() == {"deleted": True}
    assert client.get(f"/lessons/{lesson['id']}").json()["branches"] == []


@pytest.mark.parametrize("body,needle", [
    ({"question": "  ", "selected": [], "step": 0}, "Type a question"),
    ({"question": "why?", "selected": ["n99"], "step": 0}, "on the drawing"),
    ({"question": "why?", "selected": [], "step": 99}, "isn't in this lesson"),
])
def test_a_bad_question_says_what_to_change(client, body, needle):
    lesson = avl_lesson()
    r = client.post(f"/lessons/{lesson['id']}/ask", json=body)
    assert r.status_code == 400 and needle in r.json()["detail"]


def test_before_the_prediction_is_answered_the_tutor_gives_a_hint_not_the_answer(client, monkeypatch):
    lesson = avl_lesson()
    step = unbalanced_step(lesson)
    model = Script(reply("Look at which side is taller.", refers_to=["n30"]),
                   reply("Rotate right: the left side is taller.", refers_to=["n30"]))
    monkeypatch.setattr(ask.oneshot, "complete_json", answers_only(model))
    client.post(f"/lessons/{lesson['id']}/ask", json={"question": "which rotation?", "selected": [], "step": step})
    assert "Don't give its answer away" in model.calls[0][0]["content"]

    client.post(f"/lessons/{lesson['id']}/predict", json={"step": step, "choice": 0})
    client.post(f"/lessons/{lesson['id']}/ask", json={"question": "which rotation?", "selected": [], "step": step})
    assert "Don't give its answer away" not in model.calls[1][0]["content"]


# ── what "Keeping in mind" holds is what the tutor is told ───────────────────
@pytest.fixture
def asking(client, monkeypatch):
    """Ask at the unbalanced step and get back the two messages the model was sent."""
    lesson = avl_lesson()
    step = unbalanced_step(lesson)
    client.post(f"/lessons/{lesson['id']}/step", json={"step": step})

    class Ask:
        id, at = lesson["id"], step

        def __call__(self, question="why?", selected=(), step=step, answer="Its left side is taller."):
            model = Script(reply(answer, refers_to=selected or ["n30"]))
            monkeypatch.setattr(ask.oneshot, "complete_json", answers_only(model))
            r = client.post(f"/lessons/{self.id}/ask",
                            json={"question": question, "selected": list(selected), "step": step})
            assert r.status_code == 200, r.text
            self.branch = r.json()
            return model.calls[0][0]["content"], model.calls[0][1]["content"]

        def change(self, what, key, **more):
            r = client.post(f"/lessons/{self.id}/state/{what}", json={"key": key, **more})
            assert r.status_code == 200, r.text
    return Ask()


def test_the_learners_own_goal_and_level_reach_the_tutor(asking):
    asking.change("edit", "goal", text="Pass Friday's exam on rotations")
    asking.change("edit", "level", text="I know plain search trees already")
    system, user = asking()
    assert "The learner's goal: Pass Friday's exam on rotations" in user
    assert "I know plain search trees already" in system and "new to this" not in system


def test_taking_the_level_or_the_step_out_takes_it_out_of_the_question(asking):
    system, user = asking()
    assert "new to this" in system and "The step on screen:" in user
    asking.change("remove", "level")
    asking.change("remove", "focus")
    system, user = asking()
    assert "new to this" not in system and "The step on screen:" not in user
    asking.change("restore", "level")
    asking.change("restore", "focus")
    system, user = asking()
    assert "new to this" in system and "The step on screen:" in user


def test_a_reworded_focus_is_about_the_step_it_was_reworded_at(client, asking):
    asking.change("edit", "focus", text="why 30 leans left")
    assert "What the learner is on: why 30 leans left" in asking()[1]
    client.post(f"/lessons/{asking.id}/step", json={"step": 0})
    focus = next(i for i in client.get(f"/lessons/{asking.id}/state").json()["items"] if i["key"] == "focus")
    assert focus["status"] == "open" and focus["text"].startswith("Step 1 of ")
    assert "why 30 leans left" not in asking(step=0)[1]


def test_a_fact_taken_out_is_not_told_unless_the_learner_points_at_it(asking):
    assert "- n20: key 20" in asking()[1]
    asking.change("remove", "fact:n20")
    assert "n20: key 20" not in asking()[1]
    assert "The learner selected:\n- n20: key 20" in asking(selected=["n20"])[1]


def test_a_follow_up_is_asked_with_the_questions_before_it(asking):
    asking("why is 30 out of balance?", answer="Its left side is two levels taller.")
    earlier = asking.branch["id"]
    _, user = asking("and what fixes it?")
    assert (f"At step {asking.at + 1} they asked “why is 30 out of balance?” and were told: "
            "Its left side is two levels taller.") in user
    asking.change("remove", f"question:{earlier}")
    assert "why is 30 out of balance?" not in asking("and then?")[1]


def test_an_answer_that_was_only_the_facts_is_not_built_on(asking, client, monkeypatch):
    monkeypatch.setattr(ask.oneshot, "complete_json", answers_only(Script("connection refused")))
    client.post(f"/lessons/{asking.id}/ask", json={"question": "why +2?", "selected": [], "step": asking.at})
    _, user = asking("and now?")
    assert "they asked “why +2?”" in user and "couldn't answer just now" not in user


def test_a_question_outside_the_lesson_is_not_kept_in_mind(client, monkeypatch):
    lesson = avl_lesson()
    monkeypatch.setattr(ask.oneshot, "complete_json",
                        answers_only(Script(reply("That's outside this lesson.", on_topic=False))))
    client.post(f"/lessons/{lesson['id']}/ask", json={"question": "will it rain?", "selected": [], "step": 0})
    assert not [i for i in client.get(f"/lessons/{lesson['id']}/state").json()["items"]
                if i["key"].startswith("question:")]


def test_taking_out_the_prediction_lets_the_tutor_answer_it(asking):
    assert "Don't give its answer away" in asking()[0]
    asking.change("remove", f"predict:{asking.at}")
    assert "Don't give its answer away" not in asking()[0]


def test_what_the_lesson_worked_out_can_be_removed_but_not_reworded(client, asking):
    for key in ("fact:n30", f"predict:{asking.at}"):
        r = client.post(f"/lessons/{asking.id}/state/edit", json={"key": key, "text": "node 30 is fine"})
        assert r.status_code == 400 and "remove it instead" in r.json()["detail"]


def test_earlier_questions_give_way_first_when_the_brief_is_full(board, monkeypatch):
    kept = ask.Kept(asked=tuple(ask.Asked(0, f"question {n}", "x" * 400) for n in range(6)))
    monkeypatch.setattr(ask, "_budget_chars", lambda: 1500)
    steps, others, asked = ask._fit(board, ["n30"], 300, kept)
    assert len(asked) < 6 and others == [v for k, v in board.facts.items() if k != "n30"]
    assert not asked or asked[-1].startswith("At step 1 they asked “question 5”")
