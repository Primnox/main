"""Questions the model writes about a lesson, and how they are checked (study/recall.py)."""
from __future__ import annotations

import json

import pytest

from primnox2.models import oneshot
from primnox2.models.oneshot import JsonResult
from primnox2.study import recall

SAYS = ["Chlorophyll in the leaf absorbs red and blue light and reflects green light.",
        "The light splits water, which releases oxygen into the air.",
        "The Calvin cycle uses 18 ATP to build one glucose from carbon dioxide."]
LESSON = {"title": "Photosynthesis", "engine": None, "concepts": ["Calvin cycle"], "beats": [
    {"index": i, "beat": {"say": say, "defines": ["Chlorophyll"] if i == 0 else [], "draw": []}, "frames": []}
    for i, say in enumerate(SAYS)]}

GOOD = {"step": 1, "question": "Where does the oxygen that plants release come from?", "answer": "water",
        "quote": "The light splits water, which releases oxygen"}


def model(*questions, **kw):
    data = {"questions": list(questions)}
    return lambda messages, schema, **_: JsonResult(data, None, json.dumps(data), 1, 1, "fake", **kw)


def write(*questions, limit=5):
    return recall.write("Photosynthesis", LESSON, limit=limit, timeout_s=1, call=model(*questions))


def test_a_question_quoted_from_the_lesson_is_kept():
    items, answered = write(GOOD)
    assert answered and items == [recall.Item(1, GOOD["question"], "water")]


def test_a_quote_on_the_wrong_step_is_put_on_the_right_one():
    items, _ = write({**GOOD, "step": 2})
    assert [i.step for i in items] == [1]


@pytest.mark.parametrize("change", [
    {"quote": "Plants get their oxygen from carbon dioxide"},          # not in the lesson
    {"quote": "water"},                                                # proves nothing
    {"answer": "carbon dioxide"},                                      # not in that step
    {"answer": ""},
    {"answer": "water that has been split by the energy of the light that the leaf took in"},
    {"question": "Does splitting water release the oxygen?"},          # says its own answer
    {"question": "Where the oxygen comes from"},                       # not a question
    {"question": "What does step 1 say releases oxygen?"},             # needs the lesson in view
    {"question": "In this lesson, what releases oxygen?"},
    {"step": 2, "quote": "The Calvin cycle uses 18 ATP", "question": "How much ATP does one glucose take?",
     "answer": "36 ATP"},                                              # a number nobody said
])
def test_a_question_that_fails_a_check_is_dropped(change):
    assert write({**GOOD, **change})[0] == []


def test_the_same_question_or_answer_twice_is_kept_once_and_the_limit_holds():
    other = {"step": 2, "question": "How much ATP does the Calvin cycle spend on one glucose?", "answer": "18 ATP",
             "quote": "The Calvin cycle uses 18 ATP to build one glucose"}
    assert len(write(GOOD, {**GOOD, "question": "What do plants split to make oxygen?"}, other)[0]) == 2
    assert len(write(GOOD, other, limit=1)[0]) == 1


def test_nonsense_from_the_model_is_no_questions_not_a_crash():
    assert write("nope", {}, {"step": "x", "question": None, "answer": 3, "quote": []}) == ([], True)


@pytest.mark.parametrize("result", [
    JsonResult(None, "The local model didn't answer.", "", 1, 1, "m", "error"),
    JsonResult(None, oneshot.NO_LOCAL_MODEL, "", 0, 0, "m"),
])
def test_no_model_to_ask_is_told_apart_from_a_bad_reply(result):
    assert recall.write("t", LESSON, limit=5, timeout_s=1, call=lambda *a, **k: result) == ([], False)
    bad = JsonResult(None, "The model's answer wasn't valid JSON, even after one repair.", "", 2, 1, "m")
    assert recall.write("t", LESSON, limit=5, timeout_s=1, call=lambda *a, **k: bad) == ([], True)


def test_without_a_model_the_captions_become_blanks():
    items = recall.basic(LESSON, limit=5)
    assert [(i.step, i.answer) for i in items] == [(0, "Chlorophyll"), (2, "Calvin cycle")]
    assert items[0].question == "_____ in the leaf absorbs red and blue light and reflects green light."
    assert len(recall.basic(LESSON, limit=1)) == 1


@pytest.mark.parametrize("answer, typed, same", [
    ("The Calvin cycle", "calvin cycle.", True), ("red and blue light", "Red, blue light", True),
    ("chloroplasts", "chloroplast", True), ("glass", "glas", False), ("water", "", False),
    ("not hot", "hot", False), ("water", "carbon dioxide", False),
])
def test_what_counts_as_the_same_answer(answer, typed, same):
    assert recall.matches(answer, typed) is same


def test_the_model_only_suggests_and_nonsense_is_no_opinion():
    def says(data):
        return recall.judge("q", "water", "…", "h2o", timeout_s=1,
                            call=lambda *a, **k: JsonResult(data, None if data else "no", "", 1, 1, "m"))
    assert says({"verdict": "right", "missing": "well done"}) == {"verdict": "right", "missing": ""}
    assert says({"verdict": "partly", "missing": "You left out the light."})["missing"] == "You left out the light."
    assert says({"verdict": "brilliant", "missing": ""}) is None
    assert says(None) is None
