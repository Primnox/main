"""Questions the model writes into a lesson nothing here can compute, and the
two checks each one passes before anybody is asked it (study/checks.py)."""
from __future__ import annotations

import json

import pytest

from primnox2.models.oneshot import JsonResult
from primnox2.settings import tunables
from primnox2.study import checks, lessons, plan_schema, prompts, review

SAYS = ["Sunlight lands on a leaf and warms it.",
        "Chlorophyll in the chloroplasts captures the light.",
        "The captured light splits water, which lets oxygen out into the air.",
        "Carbon dioxide joins in and the plant builds glucose from it.",
        "The glucose is stored as starch for the night."]
LESSON = {"engine": None, "beats": [
    {"index": i, "beat": {"say": say, "predict": None, "steps": [], "draw": [], "defines": []}, "frames": [[]]}
    for i, say in enumerate(SAYS)]}
OXYGEN = {"step": 2, "question": "What gas leaves the leaf when water is split?", "answer": "oxygen",
          "quote": "lets oxygen out into the air", "wrong": ["nitrogen", "hydrogen"]}
STARCH = {"step": 4, "question": "How does the plant keep its sugar overnight?", "answer": "stored as starch",
          "quote": "The glucose is stored as starch", "wrong": ["burned at once", "sent back to the air"]}


def verdicts(n: int, asked: str, right) -> dict:
    """What a model says of each choice of a question it was asked about."""
    return {"question": n, **{line[0]: "right" if line[0] in right else "wrong" for line in asked.splitlines()[1:] if line}}


def model(*questions, right=None):
    """A model that writes `questions`, then answers them blind: correctly, or
    with `right`, {question number: letters}."""
    asked = []

    def call(messages, schema, **_kw):
        asked.append(messages[-1]["content"])
        if schema is checks.SCHEMA:
            return JsonResult({"questions": list(questions)}, None, "", 1, 0)
        assert schema is checks.SOLVE_SCHEMA
        marks = []
        for part in messages[-1]["content"].split("Question ")[1:]:
            n = int(part.split(":")[0])
            answers = {q["answer"].lower() for q in questions if isinstance(q, dict) and "answer" in q}
            letters = [line[0] for line in part.splitlines()[1:] if line[3:].lower() in answers]
            marks.append(verdicts(n, part, (right or {}).get(n, letters)))
        return JsonResult({"questions": marks}, None, "", 1, 0)
    call.asked = asked
    return call


def ask(*questions, limit=3, **kw):
    return checks.write("Photosynthesis", LESSON, limit=limit, timeout_s=5, call=model(*questions, **kw))


def test_a_question_comes_just_before_the_step_that_answers_it():
    got = ask(OXYGEN, STARCH)
    assert list(got) == [1, 3]
    choices = [c["text"] for c in got[1]["choices"]]
    assert sorted(choices) == ["Hydrogen", "Nitrogen", "Oxygen"] and choices[got[1]["answer"]] == "Oxygen"
    assert ask(OXYGEN) == {1: got[1]}, "its choices keep their order"


@pytest.mark.parametrize("change, why", [
    ({"quote": "releases helium into the air"}, "its proof isn't in the lesson"),
    ({"answer": "helium"}, "nor is its answer"),
    ({"step": 0, "question": "What lands on the leaf?", "answer": "sunlight", "quote": "Sunlight lands on a leaf"}, "nothing comes before it"),
    ({"step": 1, "question": "What catches it inside the leaf?", "answer": "chlorophyll", "quote": "captures the light",
      "wrong": ["water", "starch"]}, None),
    ({"step": 3, "question": "What does the plant take in?", "answer": "light", "quote": "Carbon dioxide joins in"}, "not what that step says"),
    ({"step": 2, "question": "What splits the water?", "answer": "the light", "quote": "The captured light splits water"}, "the step before said it"),
    ({"wrong": ["water", "nitrogen"]}, "the step says one of the others as well"),
    ({"wrong": ["oxygen gas", "nitrogen"]}, "one choice is another in more words"),
    ({"wrong": ["nitrogen"]}, "one other choice is a coin toss"),
    ({"wrong": "nitrogen"}, "not a list"),
    ({"question": "In this step, what gas leaves?"}, "it talks about the lesson"),
    ({"question": "What two gases leave the leaf?"}, "the answer is one"),
    ({"question": "What splits, and what leaves the leaf?"}, "the answer is half of it"),
])
def test_what_code_can_tell_is_wrong_is_dropped(change, why):
    got = ask({**OXYGEN, **change})
    assert list(got) == ([0] if why is None else []), why


def test_the_blind_answer_must_be_the_one_meant_and_only_that():
    first = ask(OXYGEN)[1]
    letter, other = checks.LETTERS[first["answer"]], checks.LETTERS[(first["answer"] + 1) % 3]
    assert ask(OXYGEN, right={1: [letter]}) == {1: first}
    assert ask(OXYGEN, right={1: [letter, other]}) == {}, "two are true, which leaves one wrong choice"
    assert ask(OXYGEN, right={1: [other]}) == {} and ask(OXYGEN, right={1: []}) == {}
    assert ask(OXYGEN, STARCH, right={1: [other]}).keys() == {3}, "the other is still good"


def test_a_choice_that_might_be_right_goes_and_the_question_stays():
    more = {**OXYGEN, "wrong": ["nitrogen", "hydrogen", "helium"]}
    first = ask(more)[1]
    texts = [c["text"] for c in first["choices"]]
    assert sorted(texts) == ["Helium", "Hydrogen", "Nitrogen", "Oxygen"]
    also = texts.index("Hydrogen")
    left = ask(more, right={1: [checks.LETTERS[first["answer"]], checks.LETTERS[also]]})[1]
    kept = [c["text"] for c in left["choices"]]
    assert kept == [t for t in texts if t != "Hydrogen"] and kept[left["answer"]] == "Oxygen"


def test_what_the_page_says_elsewhere_is_no_wrong_answer():
    page = ("To remove it, find a node, w, that has less than two children. "
            "For example, choosing w such that w.x is the smallest value greater than u.x will work.")
    raw = {"step": 1, "question": "How is a node with two children removed?", "answer": "find a node that has less than two children",
           "quote": "find a node, w, that has less than two children",
           "wrong": ["Choose w such that w.x is the smallest value greater than u.x", "Move every key one place left", "Swap both of its subtrees"]}
    item = checks.recall._checked(raw, {1: page})
    got = checks.with_choices(item, raw, page[:60], page)["choices"]
    assert len(got) == 3 and not any("smallest" in c for c in got)


def test_the_blind_check_isnt_told_the_answer():
    call = model(OXYGEN)
    checks.write("Photosynthesis", LESSON, limit=3, timeout_s=5, call=call)
    assert len(call.asked) == 2 and "Question 1: What gas" in call.asked[1]
    assert "answer" not in call.asked[1].lower()


def test_there_are_never_more_than_asked_for_and_they_are_spread_out():
    many = {i: {"question": str(i)} for i in range(8)}
    assert sorted(checks._spread(many, 3)) == [0, 4, 7] and sorted(checks._spread(many, 1)) == [4]
    assert ask(OXYGEN, STARCH, limit=1).keys() == {3} and ask(OXYGEN, limit=0) == {}


def test_a_model_that_fails_costs_nothing():
    gone = JsonResult(None, "gone", "", 1, 0, None, "error")
    assert checks.write("x", LESSON, limit=3, timeout_s=5, call=lambda *_a, **_k: gone) is None
    write = model(OXYGEN)
    assert checks.write("x", LESSON, limit=3, timeout_s=5,
                        call=lambda m, s, **k: write(m, s, **k) if s is checks.SCHEMA else gone) is None
    assert ask(OXYGEN, {"step": "two"}, "nonsense", None).keys() == {1}


# ── in a lesson ──────────────────────────────────────────────────────────────
GOALS = ["Sunlight", "Chlorophyll", "Water splits", "Glucose", "Starch"]


def whole_model(*questions, silent_from: int = 99):
    """A model that plans a freehand lesson, writes its steps, then its questions."""
    quiz = model(*questions)
    said = []

    def call(messages, schema, **kw):
        if schema is plan_schema.OUTLINE_SCHEMA:
            return JsonResult({"title": "Photosynthesis", "concepts": [], "engine": None, "beat_goals": GOALS}, None, "", 1, 0)
        if schema is prompts.NARRATION_SCHEMA:
            n = next(i for i, g in enumerate(GOALS) if f"This beat teaches: {g}" in messages[-1]["content"])
            if n >= silent_from:
                return JsonResult(None, "The model is gone.", "", 1, 0, None, "error")
            said.append(n)
            return JsonResult({"say": SAYS[n], "draw": [{"id": f"w{n}", "shape": "box", "text": GOALS[n]}], "connect": [],
                               "highlight": [], "sources": [], "defines": []}, None, "", 1, 0)
        return quiz(messages, schema, **kw)
    call.said, call.quiz = said, quiz
    return call


def test_a_freehand_lesson_asks_as_it_goes_and_the_answers_count():
    made = lessons.create("photosynthesis", background=False, call=whole_model(OXYGEN, STARCH))
    assert made["status"] == "ready" and made["predictions"] == 2
    asked = {b["index"]: b["beat"]["predict"]["question"] for b in made["lesson"]["beats"] if b["beat"]["predict"]}
    assert asked == {1: OXYGEN["question"], 3: STARCH["question"]}
    right = made["lesson"]["beats"][1]["beat"]["predict"]["answer"]
    said = lessons.record_attempt(made["id"], 1, right)
    assert said["correct"] and said["answer_text"] == "Oxygen"
    assert lessons.record_attempt(made["id"], 3, (made["lesson"]["beats"][3]["beat"]["predict"]["answer"] + 1) % 3)["correct"] is False
    row = lessons.get(made["id"])
    assert (row["answered"], row["right"], row["missed_steps"]) == (2, 1, [3])


def test_a_lesson_with_an_engine_or_with_questions_switched_off_isnt_asked_about(monkeypatch):
    row = {"status": "ready"}
    assert lessons._wants_questions(row, LESSON)
    assert not lessons._wants_questions(row, {**LESSON, "engine": {"name": "avl"}})
    assert not lessons._wants_questions({"status": "partial"}, LESSON)
    monkeypatch.setattr(tunables, "get", lambda k: 0 if k == "drawing.questions" else 5)
    assert not lessons._wants_questions(row, LESSON)


def test_the_lesson_can_be_read_while_its_questions_are_written():
    seen = []

    def call(messages, schema, **kw):
        if schema is checks.SCHEMA:
            here = lessons.list_lessons()[0]
            seen.append((here["status"], lessons.get(here["id"])["questions"]))
        return write(messages, schema, **kw)
    write = whole_model(OXYGEN)
    made = lessons.create("photosynthesis", background=False, call=call)
    assert seen == [("ready", "writing")]
    assert made["questions"] is None and "asked" not in made["lesson"]


def test_a_lesson_cut_short_gets_them_when_it_is_whole_and_keeps_them_after():
    cut = lessons.create("photosynthesis", background=False, call=whole_model(OXYGEN, silent_from=3))
    assert cut["predictions"] == 0 and cut["questions"] is None
    whole = lessons.resume(cut["id"], background=False, call=whole_model(OXYGEN, STARCH))
    assert whole["predictions"] == 2
    # Asked for one step again: the plan goes back without them, and they stay.
    row = lessons._row(cut["id"])
    lesson = json.loads(row["lesson_json"])
    lessons._update(cut["id"], lesson_json=json.dumps({**lesson, "left": {"0": "refused"}}))
    again = whole_model()
    after = lessons.resume(cut["id"], background=False, call=again)
    assert again.said == [0] and after["predictions"] == 2 and not again.quiz.asked


def test_an_older_lesson_gets_them_when_it_is_opened_and_only_once():
    made = lessons.create("photosynthesis", background=False, call=whole_model())
    lesson = json.loads(lessons._row(made["id"])["lesson_json"])
    del lesson["asked"]
    lessons._update(made["id"], lesson_json=json.dumps(lesson))
    lessons._asked_at.clear()
    assert lessons.get(made["id"])["questions"] == "wanted"
    gone = lambda *_a, **_k: JsonResult(None, "gone", "", 1, 0, None, "error")  # noqa: E731
    after = lessons.resume(made["id"], auto=True, background=False, call=gone)
    assert after["predictions"] == 0 and after["status"] == "ready" and after["questions"] is None, "not again and again"
    lessons._asked_at.clear()
    call = whole_model(OXYGEN)
    after = lessons.resume(made["id"], auto=True, background=False, call=call)
    assert after["predictions"] == 1 and call.said == [], "its steps aren't written again"
    lessons._asked_at.clear()
    assert lessons.get(made["id"])["questions"] is None


def test_a_question_whose_answer_was_reworded_away_goes():
    got = checks.put(LESSON, ask(OXYGEN))
    assert got["beats"][1]["beat"]["predict"] and LESSON["beats"][1]["beat"]["predict"] is None
    reworded = json.loads(json.dumps(LESSON))
    reworded["beats"][2]["beat"]["say"] = "Water comes apart."
    assert checks.put(reworded, ask(OXYGEN))["beats"][1]["beat"]["predict"] is None


def test_review_writes_its_own_and_doesnt_ask_these_again():
    made = lessons.create("photosynthesis", background=False, call=whole_model(OXYGEN, STARCH))
    lessons.set_step(made["id"], made["beats"] - 1)
    assert review._predictions(made["lesson"], []) == []
    review.catch_up(background=False, call=lambda *_a, **_k: JsonResult({"questions": []}, None, "", 1, 0))
    row = lessons.db.connect().execute("SELECT recall FROM study_review_lessons WHERE lesson_id = ?", (made["id"],)).fetchone()
    assert row["recall"] in ("written", "basic")
