"""Practice, Review and Exam: the question bank, marking, FSRS scheduling.

The model is faked. What is under test is that nothing it says is kept
unchecked: a rubric point stands only on words copied from the lesson or its
course pages, a mark only on words copied from the learner's answer, and when
either fails twice the learner gets the lesson's own words instead.
"""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.models.oneshot import JsonResult
from primnox2.storage import db
from primnox2.study import courses, fsrs, lessons, marking, practice, practice_routes, questions
from primnox2.study.validate import _norm

ROTATE = "Rotate right at 30. 20 moves up, and the keys stay in the same order."
PAGE = {"asset_id": "as_book", "page": 308, "name": "Data structures.pdf", "unit": "page",
        "text": "13.2 Balance. An AVL tree keeps, at every node, the heights of the two subtrees within "
                "one of each other. After an insertion, a rotation restores that."}


def ok(data) -> JsonResult:
    return JsonResult(data, None, json.dumps(data), 1, 1, "fake")


class Script:
    """Replies in order; a string is a model error."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, messages, schema, **kw):
        self.calls.append(messages)
        item = self.replies.pop(0)
        return JsonResult(None, item, "", 1, 1, "fake") if isinstance(item, str) else item


def short_item(question="Why does a rotation keep a binary search tree's keys in order?",
               evidence="the keys stay in the same order", second="20 moves up"):
    return {"question": question,
            "answer": "A rotation only changes which node is the parent. The keys stay in the same order, so "
                      "the tree is still a search tree.",
            "points": [{"text": "The keys stay in the same order", "evidence": evidence},
                       {"text": "A child moves up to be the parent", "evidence": second}]}


def card_item():
    return {"front": "What happens to the key order in a rotation?", "back": "The keys stay in the same order.",
            "evidence": "the keys stay in the same order"}


def bank_reply(*shorts, cards=None):
    return ok({"questions": list(shorts), "cards": cards if cards is not None else [card_item()]})


def avl_lesson(course_id=None):
    lesson = lessons.create("AVL rotations", quick=True)
    if course_id:
        courses.assign(lesson["id"], course_id)
    return lesson


def new_course(name="Data structures"):
    return courses.create(name, code="CS 201", subject="computer_science")


def rows(lesson_id, kind=None):
    sql = "SELECT * FROM study_questions WHERE lesson_id = ? AND deleted_at IS NULL"
    args = [lesson_id]
    if kind:
        sql += " AND kind = ?"
        args.append(kind)
    return db.connect().execute(sql, args).fetchall()


# ── FSRS ─────────────────────────────────────────────────────────────────────
DAY = fsrs.DAY_MS


def test_recall_is_ninety_percent_after_stability_days():
    assert fsrs.recall(10, 10) == pytest.approx(0.9)
    assert fsrs.recall(0, 10) == 1
    assert fsrs.interval_days(10) == 10
    assert fsrs.interval_days(0.2) == 1 and fsrs.interval_days(10_000) == fsrs.MAX_DAYS


def test_a_new_card_steps_through_minutes_before_days():
    now = 1_000_000_000_000
    options = fsrs.preview(fsrs.Card(), now)
    assert [options[g].due_at - now for g in (1, 2, 3)] == [fsrs.AGAIN_STEP_MS, fsrs.HARD_STEP_MS,
                                                             fsrs.GOOD_FIRST_STEP_MS]
    assert options[fsrs.EASY].state == fsrs.REVIEW
    assert options[fsrs.EASY].due_at - now == round(fsrs.W[3]) * DAY
    assert options[1].difficulty > options[3].difficulty > options[4].difficulty

    learning = options[fsrs.GOOD]
    graduated = fsrs.review(learning, fsrs.GOOD, now + 10 * fsrs.MINUTE_MS)
    assert graduated.state == fsrs.REVIEW
    assert graduated.due_at - (now + 10 * fsrs.MINUTE_MS) == fsrs.interval_days(graduated.stability) * DAY


def test_a_review_grows_more_when_recall_had_fallen_further_and_buttons_are_ordered():
    t0 = 1_000_000_000_000
    card = fsrs.Card(state=fsrs.REVIEW, stability=5.0, difficulty=5.0, reps=3, due_at=t0 + 5 * DAY,
                     last_review_at=t0)
    on_time = fsrs.review(card, fsrs.GOOD, t0 + 5 * DAY)
    late = fsrs.review(card, fsrs.GOOD, t0 + 15 * DAY)
    assert late.stability > on_time.stability > card.stability
    options = fsrs.preview(card, t0 + 5 * DAY)
    days = [round((options[g].due_at - (t0 + 5 * DAY)) / DAY) for g in (2, 3, 4)]
    assert days[0] <= days[1] < days[2]
    lapse = options[fsrs.AGAIN]
    assert lapse.state == fsrs.RELEARNING and lapse.lapses == 1 and lapse.stability < card.stability
    assert fsrs.recall_now(card, t0 + 5 * DAY) == pytest.approx(0.9)


def test_wait_labels_read_like_the_buttons():
    assert fsrs.wait_label(60_000) == "1 min"
    assert fsrs.wait_label(9 * 60_000) == "9 min"
    assert fsrs.wait_label(3 * 3_600_000) == "3 hours"
    assert fsrs.wait_label(11 * DAY) == "11 days"
    assert fsrs.wait_label(120 * DAY) == "4 months"


# ── the bank: what code makes ────────────────────────────────────────────────
def test_a_lessons_predictions_join_the_bank_with_the_caption_that_reveals_them():
    lesson = avl_lesson()
    assert questions.sync(lesson["id"])
    choice = sorted(rows(lesson["id"], "choice"), key=lambda r: r["step"])
    assert len(choice) == 3
    first = choice[0]
    assert first["prompt"] == "30 is out of balance. Which move fixes it?"
    assert first["answer"] == "Rotate right at 30"
    assert first["explain"] == ROTATE
    assert first["context"].startswith("Insert 10.")
    view = questions.view(first, reveal=False)
    assert "answer" not in view and "correct" not in view
    assert view["figure"]["objects"]                       # the tree as it stood
    assert questions.sync(lesson["id"])                     # idempotent
    assert len(rows(lesson["id"], "choice")) == 3


def test_terms_a_lesson_defines_become_cards_with_their_caption():
    lesson = avl_lesson()
    data = json.loads(db.connect().execute("SELECT lesson_json FROM study_lessons WHERE id = ?",
                                           (lesson["id"],)).fetchone()[0])
    data["beats"][3]["beat"]["defines"] = ["rotation"]
    with db.tx() as c:
        c.execute("UPDATE study_lessons SET lesson_json = ? WHERE id = ?", (json.dumps(data), lesson["id"]))
    questions.sync(lesson["id"])
    card = rows(lesson["id"], "card")
    assert [(r["prompt"], r["answer"]) for r in card] == [("What does “rotation” mean?", ROTATE)]


# ── the bank: what the model writes ──────────────────────────────────────────
def test_model_items_are_kept_only_when_their_evidence_is_copied_exactly():
    lesson = avl_lesson()
    model = Script(bank_reply(short_item(), short_item("How do rotations keep order?", evidence="keys never move")))
    model.replies.append(bank_reply(short_item()))  # the repair resends; the bad one still fails
    out = questions.ensure([lesson["id"]], call=model, background=False)[0]
    assert out["status"] == "ready" and out["short"] == 1 and out["card"] == 1
    assert len(model.calls) == 2
    assert "isn't copied exactly" in model.calls[1][-1]["content"]
    short = rows(lesson["id"], "short")[0]
    points = json.loads(short["points_json"])
    assert [p["text"] for p in points] == ["The keys stay in the same order", "A child moves up to be the parent"]
    source = json.loads(short["source_json"])
    assert source["type"] == "lesson" and source["quote"] == "the keys stay in the same order"
    assert _norm(source["before"] + source["marked"] + source["after"]).endswith(_norm(ROTATE))
    # Asked once: a second ensure doesn't call the model.
    questions.ensure([lesson["id"]], call=Script(), background=False)


def test_a_number_the_lesson_never_says_is_refused():
    lesson = avl_lesson()
    row = db.connect().execute("SELECT * FROM study_lessons WHERE id = ?", (lesson["id"],)).fetchone()
    corpus = questions.corpus_for(row, json.loads(row["lesson_json"]))
    item = short_item(question="Why does inserting 999 keys in order need rotations?")
    kept, problems = questions.check_short(item, corpus)
    assert kept is None and any("999" in p for p in problems)
    kept, problems = questions.check_short(short_item(), corpus)
    assert kept and not problems


def test_a_point_quoting_the_course_page_cites_that_page():
    lesson = avl_lesson()
    data = json.loads(db.connect().execute("SELECT lesson_json FROM study_lessons WHERE id = ?",
                                           (lesson["id"],)).fetchone()[0])
    data["material"] = [PAGE]
    with db.tx() as c:
        c.execute("UPDATE study_lessons SET lesson_json = ? WHERE id = ?", (json.dumps(data), lesson["id"]))
    item = short_item(evidence="the heights of the two subtrees within one of each other")
    questions.ensure([lesson["id"]], call=Script(bank_reply(item)), background=False)
    source = json.loads(rows(lesson["id"], "short")[0]["source_json"])
    assert source["type"] == "page" and source["page"] == 308 and source["name"] == "Data structures.pdf"
    assert source["marked"] == "the heights of the two subtrees within one of each other"
    assert source["before"].endswith("at every node, ")


def test_a_model_that_cant_answer_leaves_the_predictions_and_says_so():
    lesson = avl_lesson()
    out = questions.ensure([lesson["id"]], call=Script("Ollama isn't running."), background=False)[0]
    assert out["status"] == "failed" and "Ollama isn't running" in out["reason"]
    assert out["choice"] == 3 and out["short"] == 0
    again = questions.rewrite(lesson["id"], call=Script(bank_reply(short_item())), background=False)[0]
    assert again["status"] == "ready" and again["short"] == 1


# ── marking ──────────────────────────────────────────────────────────────────
POINTS = ["Sorted input makes the plain tree a chain of height n", "Searching the chain takes n steps",
          "Every node's subtrees differ in height by at most one"]
ANSWER = "The plain tree turns into a line, so a search can take 1000 steps. The AVL tree sorts the keys."


def marking_reply(*awarded, quotes=None, wrong=(), mistake="treats balancing as sorting"):
    quotes = quotes or ["The plain tree turns into a line", "a search can take 1000 steps", ""]
    return ok({"points": [{"point": i + 1, "awarded": a, "quote": quotes[i] if a else "", "note": "ok"}
                          for i, a in enumerate(awarded)],
               "wrong": [{"quote": w, "note": "Both trees keep keys in order."} for w in wrong],
               "mistake": mistake})


def mark(model, answer=ANSWER):
    return marking.mark_short("Why does the plain tree get slow?", "It becomes a chain.", POINTS, answer,
                              call=model)


def test_a_checked_marking_is_counted_by_code():
    m = mark(Script(marking_reply(True, True, False, wrong=["The AVL tree sorts the keys"])))
    assert (m.score, m.out_of, m.verdict, m.checked, m.marked_by) == (2, 3, "partly", True, "model")
    assert m.marks[0]["quote"] == "The plain tree turns into a line"
    assert m.wrong == [{"quote": "The AVL tree sorts the keys", "note": "Both trees keep keys in order."}]
    assert m.mistake == "treats balancing as sorting"


def test_a_mark_without_the_learners_own_words_goes_back_then_falls_back():
    bad = marking_reply(True, True, True, quotes=["The plain tree turns into a line", "a search can take 1000 steps",
                                                  "subtrees differ by one"])
    model = Script(bad, bad)
    m = mark(model)
    assert len(model.calls) == 2 and "not copied exactly" in model.calls[1][-1]["content"]
    assert m.verdict == "unmarked" and not m.checked and m.score == 0
    assert "compare your answer" in m.reason


def test_notes_may_not_invent_numbers_and_an_empty_answer_needs_no_model():
    reply = marking_reply(True, False, False)
    reply.data["points"][1]["note"] = "It takes 512 steps."
    model = Script(reply, marking_reply(True, False, False))
    assert mark(model).score == 1 and "512" in model.calls[1][-1]["content"]
    empty = mark(Script(), answer="  ")
    assert empty.verdict == "wrong" and empty.reason == "No answer was written."


def test_a_full_answer_names_no_mistake():
    m = mark(Script(marking_reply(True, True, True, quotes=["The plain tree turns into a line",
                                                            "a search can take 1000 steps",
                                                            "The AVL tree sorts the keys"])))
    assert m.verdict == "right" and m.mistake is None


# ── practice ─────────────────────────────────────────────────────────────────
def _practice(course=None, model=None):
    course = course or new_course()
    lesson = avl_lesson(course["id"])
    session = practice.start_practice(course["id"], call=model or Script(bank_reply(short_item())),
                                      background=False, size=4)
    return course, lesson, session


def test_practice_sets_hide_answers_until_answered_and_mark_choices_by_the_engine():
    course, lesson, session = _practice()
    assert session["title"] in ("Practice · CS 201", f"Targeted practice · {lesson['title']}")
    assert len(session["questions"]) == 4
    assert any(q["kind"] == "short" for q in session["questions"])
    assert all("answer" not in q for q in session["questions"])
    choice = next(q for q in session["questions"] if q["kind"] == "choice")
    row = questions.get(choice["id"])
    out = practice.answer_practice(session["id"], choice["id"], choice=row["correct"])
    a = out["answers"][choice["id"]]
    assert a["verdict"] == "right" and a["marked_by"] == "code"
    shown = next(q for q in out["questions"] if q["id"] == choice["id"])
    assert shown["answer"] == row["answer"] and shown["explain"]


def test_a_written_answer_that_loses_marks_becomes_a_card_and_can_be_disputed():
    course, lesson, session = _practice()
    short = next(q for q in session["questions"] if q["kind"] == "short")
    answer = "A child moves up. Rotations sort the keys."
    reply = ok({"points": [{"point": 1, "awarded": False, "quote": "", "note": "Say the order is kept."},
                           {"point": 2, "awarded": True, "quote": "A child moves up", "note": "Right."}],
                "wrong": [{"quote": "Rotations sort the keys", "note": "The order never changes."}],
                "mistake": "treats balancing as sorting"})
    out = practice.answer_practice(session["id"], short["id"], answer=answer, call=Script(reply))
    a = out["answers"][short["id"]]
    assert (a["score"], a["out_of"], a["verdict"]) == (1, 2, "partly")
    card = db.connect().execute("SELECT * FROM study_cards WHERE question_id = ?", (short["id"],)).fetchone()
    assert card["reason"] == "practice" and card["state"] == "new"
    fixed = practice.correct_mark(a["id"], awarded=[True, True])
    assert (fixed["score"], fixed["verdict"], fixed["marked_by"]) == (2, "right", "you")


def test_the_same_mistake_twice_is_named_and_the_set_turns_to_it():
    course = new_course("Patterns course")
    _, lesson, first = _practice(course)
    short = next(q for q in first["questions"] if q["kind"] == "short")
    reply = lambda label: ok({"points": [{"point": 1, "awarded": False, "quote": "", "note": "Missing."},
                                         {"point": 2, "awarded": False, "quote": "", "note": "Missing."}],
                              "wrong": [], "mistake": label})
    one = practice.answer_practice(first["id"], short["id"], answer="It sorts them again.",
                                   call=Script(reply("treats balancing as sorting")))
    assert one["pattern"] is None
    second = practice.start_practice(course["id"], call=Script(), background=False, size=4)
    short2 = next(q for q in second["questions"] if q["kind"] == "short")
    model = Script(reply("confuses balancing with sorting"))
    out = practice.answer_practice(second["id"], short2["id"], answer="Balancing sorts them.", call=model)
    assert "treats balancing as sorting" in model.calls[0][0]["content"]   # told its earlier words
    assert out["pattern"]["count"] == 2 and out["pattern"]["label"] == "confuses balancing with sorting"
    assert [o["where"] for o in out["pattern"]["occurrences"]][0].startswith("Practice")
    assert practice.same_mistake("treats balancing as sorting", "confuses balance with sorted order")
    assert not practice.same_mistake("treats balancing as sorting", "forgets the base case")


# ── review ───────────────────────────────────────────────────────────────────
def test_a_missed_prediction_becomes_a_card_due_now_and_rating_schedules_it():
    lesson = avl_lesson()
    step = next(b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    lessons.record_attempt(lesson["id"], step, 1)          # wrong: rotate left
    now = practice._now()
    state = practice.review_state(now, now - 3_600_000, now + 3_600_000)
    card = next(c for c in state["cards"] if c["lesson_id"] == lesson["id"] and c["reason"] == "prediction")
    assert card["prompt"] == "30 is out of balance. Which move fixes it?"
    assert card["note"] == "Rotate left at 30" and "you picked “Rotate left at 30”" in card["why"]
    assert card["options"]["1"]["label"] == "1 min" and card["recall"] is None
    out = practice.rate(card["question_id"], fsrs.GOOD, typed="rotate right", duration_ms=12_000, now=now)
    assert out["state"] == fsrs.LEARNING and out["label"] == "10 min"
    later = practice.rate(card["question_id"], fsrs.GOOD, now=now + 10 * fsrs.MINUTE_MS)
    assert later["state"] == fsrs.REVIEW and later["label"].endswith("days")
    logged = db.connect().execute("SELECT * FROM study_reviews WHERE question_id = ? ORDER BY created_at",
                                  (card["question_id"],)).fetchall()
    assert [r["rating"] for r in logged] == [3, 3] and logged[0]["typed"] == "rotate right"


def test_a_due_review_says_how_far_recall_has_fallen():
    lesson = avl_lesson()
    questions.sync(lesson["id"])
    q = rows(lesson["id"], "choice")[0]
    now = practice._now()
    with db.tx() as c:
        c.execute("INSERT INTO study_cards (question_id, reason, state, stability, difficulty, reps, due_at,"
                  " last_review_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (q["id"], "practice", "review", 3.0, 5.0, 2, now - 9 * DAY, now - 13 * DAY, now, now))
    state = practice.review_state(now, now - 3_600_000, now + 3_600_000)
    card = next(c for c in state["cards"] if c["question_id"] == q["id"])
    assert card["recall"] == pytest.approx(fsrs.recall(13, 3.0), rel=1e-3)
    assert f"about {round(card['recall'] * 100)}%" in card["why"]
    assert card["options"]["3"]["stability"] > 3.0


# ── exams ────────────────────────────────────────────────────────────────────
def test_an_exam_reveals_nothing_until_submitted_then_marks_and_finds_weak_spots():
    course = new_course("Exam course")
    lesson = avl_lesson(course["id"])
    exam = practice.start_exam(course["id"], 15, call=Script(bank_reply(short_item())), background=False)
    assert exam["state"] == "open" and exam["ends_at"] - exam["started_at"] == 15 * 60_000
    assert len(exam["questions"]) == 4                     # all there is: 3 predictions and a short answer
    assert [q["kind"] for q in exam["questions"]][:3] == ["choice"] * 3
    assert all("answer" not in q and "source" not in q for q in exam["questions"])
    choice = exam["questions"][0]
    short = next(q for q in exam["questions"] if q["kind"] == "short")
    right = questions.get(choice["id"])["correct"]
    practice.save_exam_answer(exam["id"], choice["id"], choice=right, flagged=True)
    saved = practice.save_exam_answer(exam["id"], short["id"], answer="The keys stay in the same order.")
    assert saved["flags"] == [choice["id"]] and saved["answers"][short["id"]]["answer"].startswith("The keys")
    marker = Script(ok({"points": [{"point": 1, "awarded": True, "quote": "The keys stay in the same order",
                                    "note": "Yes."},
                                   {"point": 2, "awarded": False, "quote": "", "note": "Which node moves up?"}],
                        "wrong": [], "mistake": ""}))
    done = practice.submit_exam(exam["id"], call=marker, background=False)
    assert done["state"] == "done" and done["results"]["out_of"] == 5
    assert done["results"]["score"] == 2                    # 1 choice + 1 of 2 points; 2 choices blank
    assert done["results"]["weak"][0]["lesson_id"] == lesson["id"]
    assert done["questions"][0]["answer"]                   # revealed now
    with pytest.raises(practice.PracticeError):
        practice.save_exam_answer(exam["id"], choice["id"], choice=0)
    assert db.connect().execute("SELECT reason FROM study_cards WHERE question_id = ?",
                                (short["id"],)).fetchone()["reason"] in ("exam", "practice")


def test_an_exam_needs_enough_questions():
    course = new_course("Empty course")
    with pytest.raises(practice.PracticeError, match="enough questions"):
        practice.start_exam(course["id"], 15, background=False)
    with pytest.raises(practice.PracticeError):
        practice.start_exam(course["id"], 45, background=False)


# ── routes ───────────────────────────────────────────────────────────────────
@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(practice_routes.router)
    return TestClient(app)


def test_the_routes_start_practice_review_and_an_exam(client, monkeypatch):
    course = new_course("Routes course")
    lesson = avl_lesson(course["id"])
    monkeypatch.setattr(questions.oneshot, "complete_json", Script(*[bank_reply(short_item())] * 3))
    questions.ensure([lesson["id"]], background=False)
    r = client.get("/practice/bank", params={"course_id": course["id"]})
    assert r.status_code == 200 and r.json()["lessons"][0]["short"] == 1
    r = client.post("/practice/sessions", json={"course_id": course["id"], "size": 3})
    assert r.status_code == 200, r.text
    session = r.json()["session"]
    choice = next(q for q in session["questions"] if q["kind"] == "choice")
    r = client.post(f"/practice/sessions/{session['id']}/answer", json={"question_id": choice["id"], "choice": 0})
    assert r.status_code == 200 and choice["id"] in r.json()["answers"]
    r = client.post(f"/practice/sessions/{session['id']}/answer", json={"question_id": "sq_nope", "choice": 0})
    assert r.status_code == 400
    assert client.get("/reviews/summary").status_code == 200
    r = client.post("/exams", json={"course_id": course["id"], "minutes": 15})
    assert r.status_code == 200, r.text
    assert client.get("/exams", params={"course_id": course["id"]}).json()["exams"][0]["state"] == "open"
    assert client.get("/practice/sessions/ss_missing").status_code == 404
