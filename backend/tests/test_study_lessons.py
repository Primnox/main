"""Study lessons and their HTTP routes (study-lesson-canvas, first slice).

The routes are mounted on a bare FastAPI app rather than primnox2.app, so a
test doesn't start the whole desktop backend; the session's scratch database
is the one these rows land in.
"""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.models.oneshot import JsonResult
from primnox2.storage import db
from primnox2.study import engines, lessons, plan_schema, routes, validate

OUTLINE = {"title": "AVL rotations", "concepts": ["AVL tree"],
           "engine": {"name": "avl", "params": {},
                      "ops": [{"op": "insert", "args": {"key": k}} for k in (30, 20, 10)]},
           "beat_goals": []}


def narration(say):
    return {"say": say, "draw": [], "connect": [], "highlight": [], "sources": [], "defines": []}


class Model:
    """A fake local model: one outline, then a caption per beat. `seen` keeps
    how many beats the lesson row held at each narration call."""

    def __init__(self, outline=OUTLINE, fail=None, bad_narration=False):
        self.outline, self.fail, self.seen = outline, fail, []
        self.bad_narration = bad_narration

    def __call__(self, messages, schema, **kw):
        if self.fail:
            return JsonResult(None, self.fail, "", 1, 1, "fake")
        if schema is plan_schema.OUTLINE_SCHEMA:
            return JsonResult(self.outline, None, json.dumps(self.outline), 1, 1, "fake")
        row = db.connect().execute(
            "SELECT lesson_json FROM study_lessons WHERE status = 'generating'"
            " ORDER BY created_at DESC LIMIT 1").fetchone()
        saved = json.loads(row["lesson_json"]) if row and row["lesson_json"] else {"beats": []}
        self.seen.append(len(saved["beats"]))
        data = narration("Watch the tree as each key goes in.")
        if self.bad_narration:
            data["highlight"] = ["n99"]  # not drawn: every beat fails its checks
        return JsonResult(data, None, json.dumps(data), 1, 1, "fake")


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


# ── built-in lessons ─────────────────────────────────────────────────────────
@pytest.mark.parametrize("key", list(lessons.BUILT_IN))
def test_every_built_in_lesson_validates_and_its_title_finds_it(key):
    plan = lessons.built_in_plan(key, "beginner")
    assert validate.validate(plan).ok
    assert lessons.match_built_in(lessons.BUILT_IN[key]["title"]) == key


@pytest.mark.parametrize("topic,key", [
    ("How do AVL trees rebalance?", "avl"), ("quick sort partitioning", "quick_sort"),
    ("sorting an array", "insertion_sort"), ("depth-first search on a graph", "dfs"),
    ("shortest path in an unweighted graph", "bfs"), ("how recursion uses the call stack", "stack"),
    ("photosynthesis", None),
])
def test_topics_find_the_right_built_in_lesson(topic, key):
    assert lessons.match_built_in(topic) == key


# Live run, 2026-11-20: when the model can't write a lesson, the topic picks a
# built-in one — by keyword. "partition of india" got Quick sort, "earth's
# rotation" AVL rotations, "graphing y = x^2" Breadth-first search, "bubble
# sort" Insertion sort, each labelled "this is the built-in one". A weak
# local model fails often, so that is a wrong lesson handed to a student.
@pytest.mark.parametrize("topic", [
    "partition of india 1947", "earth's rotation and day/night", "pivot tables in excel",
    "graphing y = x^2 - 4", "bar graph vs histogram", "full stack web development",
    "what is stack overflow", "priority queue with a heap", "heap sort", "topological sort",
    "what sort of rock is granite", "binary search tree insert", "backtracking n-queens",
    "dijkstra shortest path", "undo in a text editor", "recursion factorial",
])
def test_a_topic_that_only_shares_a_word_gets_no_built_in_lesson(topic):
    assert lessons.match_built_in(topic) is None


@pytest.mark.parametrize("topic,key", [
    ("bubble sort??", "bubble_sort"), ("selection sort pls", "selection_sort"),
    ("how does a stack work", "stack"), ("bfs on a graph", "bfs"),
    ("queue vs stack", "stack_vs_queue"), ("binary search on a sorted list", "binary_search"),
    ("difference between a stack and a queue", "stack_vs_queue"), ("stacks and queues", "stack_vs_queue"),
    ("how does a queue work", "queue"),
    ("AVL tree rotations", "avl"), ("merge sort step by step", "merge_sort"),
])
def test_what_students_type_still_finds_its_lesson(topic, key):
    assert lessons.match_built_in(topic) == key


def test_a_quick_lesson_opens_ready_in_the_shape_the_renderer_plays(client):
    r = client.post("/lessons", json={"topic": "AVL rotations", "quick": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ready" and body["beats"] > 0
    first = body["lesson"]["beats"][0]
    assert set(first) == {"index", "beat", "frames", "duration_s", "step_offsets"}
    assert first["frames"][0]["objects"][0]["id"] == "n30"


@pytest.mark.parametrize("payload,needle", [
    ({"topic": "photosynthesis", "quick": True}, "no built-in lesson"),
    ({"topic": "   "}, "Type a topic"),
    ({"topic": "AVL", "depth": "expert"}, "Depth"),
    ({"topic": "AVL", "style": "neon"}, "Style"),
])
def test_a_bad_request_says_what_to_change(client, payload, needle):
    r = client.post("/lessons", json=payload)
    assert r.status_code == 400
    assert needle in r.json()["detail"]


# ── lessons from the model ───────────────────────────────────────────────────
def test_a_model_lesson_is_saved_beat_by_beat_and_ends_ready():
    model = Model()
    out = lessons.create("AVL rotations", background=False, call=model)
    assert out["status"] == "ready"
    assert out["lesson"]["beats"][0]["beat"]["say"] == "Watch the tree as each key goes in."
    # Each narration call after the first found the earlier beats already saved.
    assert model.seen == sorted(model.seen) and model.seen[-1] >= 1


def test_a_model_lesson_with_computed_captions_is_ready_and_says_how_many():
    out = lessons.create("AVL rotations", background=False, call=Model(bad_narration=True))
    assert out["status"] == "ready"
    # Said to a student, so no "captions" or "checks" jargon (live run, 2026-11-20).
    assert f"{out['beats']} of {out['beats']} steps use simpler wording from Primnox" in out["reason"]
    assert "captions" not in out["reason"]


def test_when_the_model_is_down_a_known_topic_falls_back_to_the_built_in_lesson():
    out = lessons.create("binary search", background=False, call=Model(fail="connection refused"))
    assert out["status"] == "fallback"
    assert "connection refused" in out["reason"]
    assert out["lesson"]["engine"]["name"] == "search"


def test_when_the_model_is_down_an_unknown_topic_fails_with_a_reason(monkeypatch):
    # The Ollama hint is for a model on this PC; say so, rather than inherit
    # whichever provider an earlier test left active.
    from primnox2.models import oneshot
    monkeypatch.setattr(oneshot, "active_is_local", lambda: True)
    out = lessons.create("photosynthesis", background=False, call=Model(fail="connection refused"))
    assert out["status"] == "failed"
    assert "Ollama" in out["reason"]
    assert out["lesson"] is None


# Live run, 2026-11-20: with a cloud model active, a lesson failed with "...the
# active model is in the cloud. Choose a local model in Settings › Models.).
# Check that Ollama is running, then try again." — two fixes that contradict.
def test_with_no_local_model_the_reason_is_just_what_to_change():
    from primnox2.models import oneshot
    out = lessons.create("photosynthesis", background=False, call=Model(fail=oneshot.CLOUD_IS_ACTIVE))
    assert out["status"] == "failed"
    assert out["reason"] == oneshot.CLOUD_IS_ACTIVE
    fell_back = lessons.create("binary search", background=False, call=Model(fail=oneshot.NO_LOCAL_MODEL))
    assert fell_back["status"] == "fallback"
    assert fell_back["reason"].startswith(oneshot.NO_LOCAL_MODEL) and "built-in" in fell_back["reason"]
    assert "Ollama" not in fell_back["reason"] and "couldn't write" not in fell_back["reason"]


def test_a_lesson_left_generating_by_a_closed_app_becomes_partial_or_failed():
    out = lessons.create("AVL rotations", quick=True)
    lessons._update(out["id"], status="generating")
    empty = lessons.create("binary search", quick=True)
    lessons._update(empty["id"], status="generating", lesson_json=None)
    assert lessons.get(out["id"])["status"] == "partial"
    assert lessons.get(empty["id"])["status"] == "failed"


# ── using a lesson ───────────────────────────────────────────────────────────
def test_the_step_is_saved_and_kept_inside_the_lesson(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    assert client.post(f"/lessons/{lesson['id']}/step", json={"step": 3}).json()["current_step"] == 3
    assert client.get(f"/lessons/{lesson['id']}").json()["current_step"] == 3
    last = lesson["beats"] - 1
    assert client.post(f"/lessons/{lesson['id']}/step", json={"step": 999}).json()["current_step"] == last


def test_a_prediction_is_graded_from_the_plan_and_kept(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    step = next(b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    predict = lesson["lesson"]["beats"][step]["beat"]["predict"]
    wrong = next(i for i in range(len(predict["choices"])) if i != predict["answer"])

    r = client.post(f"/lessons/{lesson['id']}/predict", json={"step": step, "choice": wrong}).json()
    assert {k: r[k] for k in ("correct", "answer", "answer_text")} == {
        "correct": False, "answer": predict["answer"],
        "answer_text": predict["choices"][predict["answer"]]["text"]}
    assert r["explanation"].startswith("The answer is ") and r["memory_entry_id"]
    r = client.post(f"/lessons/{lesson['id']}/predict", json={"step": step, "choice": predict["answer"]}).json()
    assert r["correct"] is True and r["explanation"].startswith("Right: ")
    attempts = client.get(f"/lessons/{lesson['id']}").json()["attempts"]
    assert [a["correct"] for a in attempts] == [False, True]
    assert all(a["memory_entry_id"] for a in attempts)

    assert client.post(f"/lessons/{lesson['id']}/predict", json={"step": 0, "choice": 0}).status_code == 400
    assert client.post(f"/lessons/{lesson['id']}/predict",
                       json={"step": step, "choice": 9}).status_code == 400


def test_style_is_saved(client):
    lesson = client.post("/lessons", json={"topic": "Merge sort", "quick": True}).json()
    assert client.post(f"/lessons/{lesson['id']}/settings", json={"style": "clean"}).json()["style"] == "clean"
    assert client.post(f"/lessons/{lesson['id']}/settings", json={"style": "neon"}).status_code == 400


def test_a_deleted_lesson_is_gone_from_the_list_and_from_reads(client):
    lesson = client.post("/lessons", json={"topic": "Stacks", "quick": True}).json()
    assert client.delete(f"/lessons/{lesson['id']}").json() == {"deleted": True}
    assert client.get(f"/lessons/{lesson['id']}").status_code == 404
    assert lesson["id"] not in {x["id"] for x in client.get("/lessons").json()["lessons"]}
    assert client.delete(f"/lessons/{lesson['id']}").status_code == 404


def test_the_list_offers_the_built_in_topics(client):
    built_in = client.get("/lessons").json()["built_in"]
    assert {b["key"] for b in built_in} == set(lessons.BUILT_IN)


# ── what the Study home shows ────────────────────────────────────────────────
def test_the_list_says_how_far_along_each_lesson_is_and_how_the_predictions_went(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    steps = [b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"]]
    first = lesson["lesson"]["beats"][steps[0]]["beat"]["predict"]
    second = lesson["lesson"]["beats"][steps[1]]["beat"]["predict"]
    wrong = next(i for i in range(len(first["choices"])) if i != first["answer"])
    client.post(f"/lessons/{lesson['id']}/predict", json={"step": steps[0], "choice": wrong})
    client.post(f"/lessons/{lesson['id']}/predict", json={"step": steps[0], "choice": first["answer"]})
    client.post(f"/lessons/{lesson['id']}/predict", json={"step": steps[1], "choice": second["answer"]})
    client.post(f"/lessons/{lesson['id']}/step", json={"step": steps[2]})

    out = client.get("/lessons").json()
    row = next(r for r in out["lessons"] if r["id"] == lesson["id"])
    assert row["engine"] == "avl"
    assert (row["predictions"], row["answered"], row["right"]) == (len(steps), 2, 1)
    assert row["missed_steps"] == []  # put right since, so no longer a weak spot
    assert row["waiting_at_prediction"] is True
    assert 0 < row["minutes_left"] <= 2
    assert len(out["recent_answers"]) >= 3


def test_a_miss_stays_a_weak_spot_until_it_is_answered_right(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    step = next(b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    predict = lesson["lesson"]["beats"][step]["beat"]["predict"]
    wrong = [i for i in range(len(predict["choices"])) if i != predict["answer"]]
    for choice in wrong:
        client.post(f"/lessons/{lesson['id']}/predict", json={"step": step, "choice": choice})
    row = next(r for r in client.get("/lessons").json()["lessons"] if r["id"] == lesson["id"])
    assert (row["right"], row["missed_steps"]) == (0, [step])

    client.post(f"/lessons/{lesson['id']}/predict", json={"step": step, "choice": predict["answer"]})
    row = next(r for r in client.get("/lessons").json()["lessons"] if r["id"] == lesson["id"])
    assert (row["right"], row["missed_steps"]) == (0, [])  # fixed, but the first answer still counts


# ── a prediction leaves evidence in the learner's memory ─────────────────────
def _predicted(client, topic="AVL rotations"):
    lesson = client.post("/lessons", json={"topic": topic, "quick": True}).json()
    step = next(b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    return lesson, step, lesson["lesson"]["beats"][step]["beat"]["predict"]


def test_a_checked_prediction_is_filed_in_memory_as_learned_in_a_lesson(client):
    from primnox2.memory import service as memory
    lesson, step, predict = _predicted(client)
    wrong = next(i for i in range(len(predict["choices"])) if i != predict["answer"])
    r = client.post(f"/lessons/{lesson['id']}/predict", json={"step": step, "choice": wrong}).json()
    entry = memory.get(r["memory_entry_id"])
    assert entry is not None and entry["provenance"] == memory.LEARNED_IN_STUDY
    assert "AVL rotations" in entry["text"] and predict["question"][:40] in entry["text"]
    assert "wrongly" in entry["text"] and predict["choices"][predict["answer"]]["text"] in entry["text"]


def test_a_right_answer_is_filed_as_right_and_each_answer_files_one_entry(client):
    from primnox2.memory import service as memory
    lesson, step, predict = _predicted(client)
    r = client.post(f"/lessons/{lesson['id']}/predict", json={"step": step, "choice": predict["answer"]}).json()
    assert "correctly" in memory.get(r["memory_entry_id"])["text"]


def test_an_attempt_is_kept_even_when_memory_refuses_the_line(client, monkeypatch):
    from primnox2.memory import service as memory
    lesson, step, predict = _predicted(client)

    def refuse(text, **kw):
        raise ValueError("a memory needs text")
    monkeypatch.setattr(memory, "remember", refuse)
    r = client.post(f"/lessons/{lesson['id']}/predict", json={"step": step, "choice": predict["answer"]}).json()
    assert r["correct"] is True and r["memory_entry_id"] is None
    attempts = client.get(f"/lessons/{lesson['id']}").json()["attempts"]
    assert len(attempts) == 1 and attempts[0]["memory_entry_id"] is None


def test_skipping_a_prediction_files_nothing(client, monkeypatch):
    from primnox2.memory import service as memory
    calls = []
    monkeypatch.setattr(memory, "remember", lambda text, **kw: calls.append(text) or {"stored": True, "id": "x"})
    lesson, step, _ = _predicted(client)
    assert calls == [] and client.get(f"/lessons/{lesson['id']}").json()["attempts"] == []


def test_the_v14_attempt_table_gains_its_evidence_column_on_upgrade():
    """A database built at v14 has no memory_entry_id; the v15 step adds it, and
    the step does nothing to a database that has no study table at all."""
    import sqlite3
    from primnox2.storage import db as storage
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE study_attempts (id TEXT PRIMARY KEY, lesson_id TEXT NOT NULL)")
    storage._m015_study_evidence_and_state(conn)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(study_attempts)")}
    assert "memory_entry_id" in cols
    storage._m015_study_evidence_and_state(conn)   # running it again is harmless
    empty = sqlite3.connect(":memory:")
    storage._m015_study_evidence_and_state(empty)
    assert empty.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0


# ── Keeping in mind ──────────────────────────────────────────────────────────
def _keys(client, lesson_id):
    return {i["key"]: i for i in client.get(f"/lessons/{lesson_id}/state").json()["items"]}


def test_keeping_in_mind_says_what_the_lesson_is_working_from_with_each_origin(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    items = _keys(client, lesson["id"])
    assert items["goal"]["text"] == "AVL rotations" and items["goal"]["origin"] == "user"
    assert items["level"]["text"] == "Beginner level" and items["level"]["origin"] == "user"
    assert items["focus"]["text"].startswith("Step 1 of ") and items["focus"]["origin"] == "lesson"
    facts = [i for i in items.values() if i["kind"] == "fact"]
    assert facts and all(f["origin"] == "engine:avl" for f in facts)
    assert len(facts) <= 12


def test_an_unanswered_prediction_is_an_open_question_and_an_answered_one_is_not(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    step = next(b["index"] for b in lesson["lesson"]["beats"] if b["beat"]["predict"])
    client.post(f"/lessons/{lesson['id']}/step", json={"step": step})
    open_ = [i for i in _keys(client, lesson["id"]).values() if i["key"].startswith("predict:")]
    assert [i["key"] for i in open_] == [f"predict:{step}"] and open_[0]["origin"].startswith("lesson:step")
    client.post(f"/lessons/{lesson['id']}/predict", json={"step": step, "choice": 0})
    assert not [k for k in _keys(client, lesson["id"]) if k.startswith("predict:")]


def test_a_question_asked_in_the_lesson_is_kept_as_the_learners_question(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    question = "Why is this node out of balance?"
    with db.tx() as c:  # written the way the ask route writes a branch
        c.execute("INSERT INTO study_branches (id, lesson_id, step, question, selected_json, answer,"
                  " refers_json, on_topic, checked, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  ("sb_test1", lesson["id"], 0, question, "[]", "It has two more levels on one side.",
                   "[]", 1, 1, 0, 0))
    items = _keys(client, lesson["id"])
    assert items["question:sb_test1"]["text"] == question
    assert items["question:sb_test1"]["origin"] == "user" and items["question:sb_test1"]["status"] == "answered"


def test_removing_an_item_hides_it_and_restoring_brings_it_back(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    r = client.post(f"/lessons/{lesson['id']}/state/remove", json={"key": "level"}).json()
    assert "level" not in {i["key"] for i in r["items"]}
    assert {i["key"] for i in r["removed"]} == {"level"}
    r = client.post(f"/lessons/{lesson['id']}/state/restore", json={"key": "level"}).json()
    assert "level" in {i["key"] for i in r["items"]} and r["removed"] == []


def test_an_edit_replaces_the_wording_and_keeps_where_it_came_from(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    r = client.post(f"/lessons/{lesson['id']}/state/edit",
                    json={"key": "goal", "text": "Understand AVL rotations for the exam"}).json()
    goal = _keys(client, lesson["id"])["goal"]
    assert goal["text"] == "Understand AVL rotations for the exam"
    assert goal["status"] == "edited" and goal["replaces"] == "AVL rotations" and goal["origin"] == "user"
    assert r["items"]


def test_keys_the_learner_could_not_have_been_shown_are_refused(client):
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    for bad in ("", "goal; drop table", "fact:", "anything", "predict:../../x"):
        assert client.post(f"/lessons/{lesson['id']}/state/remove", json={"key": bad}).status_code == 400
    assert client.post(f"/lessons/{lesson['id']}/state/edit", json={"key": "goal", "text": "  "}).status_code == 400
    assert client.post(f"/lessons/{lesson['id']}/state/edit",
                       json={"key": "goal", "text": "x" * 301}).status_code == 400


@pytest.mark.parametrize("topic", ["Binary search", "Breadth-first search", "Stack vs queue", "AVL rotations"])
def test_every_item_shown_can_be_removed(client, topic):
    """Facts are named by their drawn objects ("v:a", "p:mid"), and the colon was refused."""
    lesson = client.post("/lessons", json={"topic": topic, "quick": True}).json()
    client.post(f"/lessons/{lesson['id']}/step", json={"step": len(lesson["lesson"]["beats"]) - 1})
    for key in _keys(client, lesson["id"]):
        assert client.post(f"/lessons/{lesson['id']}/state/remove", json={"key": key}).status_code == 200, key


def test_a_list_read_while_a_lesson_is_being_made_does_not_fail_it(client, monkeypatch):
    """The row was there before the lesson counted as running, so a list read
    between the two marked it "Primnox closed while this lesson was being written"."""
    course = lessons.courses.create("Botany")["id"]
    assign = lessons.courses.assign
    monkeypatch.setattr(lessons.courses, "assign", lambda a, b: (assign(a, b), lessons.list_lessons()))
    seen = []

    def call(*_a, **_k):
        seen.append(db.connect().execute("SELECT status FROM study_lessons ORDER BY created_at DESC, rowid DESC"
                                         " LIMIT 1").fetchone()["status"])
        return JsonResult(None, "down", "", 0, 0)
    made = lessons.create("photosynthesis", course_id=course, call=call, background=False)
    assert seen[0] == "generating"
    assert made["id"] not in lessons._running


def test_state_of_an_unknown_lesson_is_not_found(client):
    assert client.get("/lessons/ls_missing/state").status_code == 404
    assert client.post("/lessons/ls_missing/state/remove", json={"key": "goal"}).status_code == 404


# ── built-in sort lessons read as a lesson, not a log ───────────────────────
# Live run, 2026-11-20: a selection-sort step listed four "Compare …" lines and
# lost the swap and "Position 0 is final" to the word limit; bubble sort's
# "Pass 1 done" landed in a step of its own after a 40-word run of compares;
# the selection array was sorted two steps early; the last step said "Sorted."
def _says(key):
    return [b["say"] for b in lessons.built_in_plan(key, "beginner")["beats"]]


def test_each_selection_step_says_which_position_it_settled():
    says = _says("selection_sort")
    assert all("is final" in s for s in says[:-1]), says


def test_each_bubble_pass_is_one_step_with_its_swaps():
    says = _says("bubble_sort")
    assert all("Pass" in s for s in says[:-1]), says
    assert not [s for s in says if s.startswith("Pass")], says


@pytest.mark.parametrize("key", ["bubble_sort", "selection_sort", "insertion_sort"])
def test_a_sort_lesson_ends_by_showing_the_sorted_values(key):
    last = _says(key)[-1]
    assert "sorted" in last.lower() and "1, 2, 3, 4, 5" in last


def test_the_selection_example_needs_every_swap():
    spec = lessons.BUILT_IN["selection_sort"]["engine"]
    steps = engines.run("sorting", [("sort", {"algorithm": "selection"})], **spec["params"])
    assert len([s for s in steps if s.kind == "swap"]) == len(spec["params"]["array"]) - 1



def test_the_stack_vs_queue_lesson_asks_what_the_stack_gives_back():
    plan = lessons.built_in_plan("stack_vs_queue", "beginner")
    asks = [b["predict"] for b in plan["beats"] if b["predict"]]
    assert asks, [b["say"] for b in plan["beats"]]
    ask = asks[0]
    assert "stack" in ask["question"].lower()
    assert "newest" in ask["choices"][ask["answer"]]["text"]
    assert validate.validate(plan).ok


def test_each_removal_in_the_stack_vs_queue_lesson_shows_two_different_values():
    spec = lessons.BUILT_IN["stack_vs_queue"]["engine"]
    steps = engines.run("linear", [(o["op"], o["args"]) for o in spec["ops"]], **spec["params"])
    removals = [s.data for s in steps if s.kind == "remove"]
    assert removals and all(r["stack_value"] != r["queue_value"] for r in removals)


# ── a model that stops part-way (2026-12-17) ─────────────────────────────────
class Stops(Model):
    """Writes the outline and the first caption, then gives no answer."""

    def __init__(self, error, kind):
        super().__init__()
        self.error, self.kind, self.asked = error, kind, 0

    def __call__(self, messages, schema, **kw):
        if schema is plan_schema.OUTLINE_SCHEMA:
            return super().__call__(messages, schema, **kw)
        self.asked += 1
        if self.asked == 1:
            return super().__call__(messages, schema, **kw)
        return JsonResult(None, self.error, "", 1, 1, "fake", self.kind)


LIMIT = "Today's limit of $0.25 for paid models is used up, so nothing was sent."


def test_a_lesson_the_daily_limit_cut_short_says_so_and_stops_asking():
    """It said the model's wording "didn't pass its accuracy checks", and asked for every step left."""
    model = Stops(LIMIT, "limit")
    out = lessons.create("AVL rotations", background=False, call=model)
    assert out["status"] == "ready" and out["limit_reached"] is True
    assert out["reason"] == f"{out['beats'] - 1} of {out['beats']} steps use simpler wording from Primnox. {LIMIT}"
    assert model.asked == 2
    assert all(b["beat"]["say"] for b in out["lesson"]["beats"])


def test_a_model_that_goes_silent_is_asked_for_two_steps_and_no_more():
    model = Stops("The model provider timed out.", "error")
    out = lessons.create("AVL rotations", background=False, call=model)
    assert out["beats"] >= 4 and model.asked == 3
    assert "accuracy" not in out["reason"] and out["reason"].endswith("The model provider timed out.")
    assert out["limit_reached"] is False


def test_a_lesson_never_begun_for_the_limit_says_only_that():
    out = lessons.create("photosynthesis", background=False, call=Model(fail=LIMIT))
    assert (out["status"], out["reason"], out["limit_reached"]) == ("failed", LIMIT, True)
