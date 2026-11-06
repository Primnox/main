"""Concepts for the Atlas and You: what the model may add from course
material (only what is on the page), the course map built from lessons,
material and the curriculum order, mastery from graded answers, and the
routes."""
from __future__ import annotations

import io
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.assets import service as assets
from primnox2.memory import service as memory
from primnox2.models.oneshot import JsonResult
from primnox2.storage import db
from primnox2.study import atlas_routes, concepts, courses, lessons, material, progress

try:
    from conftest import wait_until
except ImportError:  # pragma: no cover - conftest is always on sys.path in this suite
    from tests.conftest import wait_until

PAGES = [
    "Chapter 4. Trees. A binary search tree keeps smaller keys to the left of each node. "
    "Tree height is the longest path from the root down to a leaf.",
    "AVL trees. An AVL tree is a binary search tree that keeps itself balanced. Every node stores a "
    "balance factor, the height of its left subtree minus its right. A single rotation restores the "
    "balance of an AVL tree after an insert.",
    "Chapter 5. Heaps. A binary heap is a complete tree where each parent is at most its children. "
    "A priority queue is usually built on a binary heap.",
]

ANSWER = {
    "concepts": [
        {"name": "binary search tree", "page": 1,
         "quote": "A binary search tree keeps smaller keys to the left of each node."},
        {"name": "AVL tree", "page": 2, "quote": "An AVL tree is a binary search tree that keeps itself balanced."},
        # Wrong page, and a quote that isn't on any page: the page is corrected, the quote dropped.
        {"name": "Balance factors", "page": 3, "quote": "The balance factor is the key idea of AVL trees."},
        {"name": "binary heap", "page": 3, "quote": ""},
        {"name": "priority queue", "page": 3, "quote": ""},
        {"name": "splay tree", "page": 2, "quote": ""},       # not on the pages
        {"name": "Introduction", "page": 1, "quote": ""},     # a heading word
    ],
    "needs": [
        {"concept": "AVL tree", "needs": "binary search tree"},
        {"concept": "priority queue", "needs": "binary heap"},
        {"concept": "binary search tree", "needs": "AVL tree"},   # closes a loop: dropped on the map
        {"concept": "AVL tree", "needs": "red-black tree"},       # not a concept found
        {"concept": "AVL tree", "needs": "AVL trees"},            # itself
    ],
}


def _pdf(pages: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    for text in pages:
        y = 800
        words = text.split()
        while words:
            line, words = words[:10], words[10:]
            pdf.drawString(40, y, " ".join(line))
            y -= 16
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


def _fake(answer: dict | None = None, *, raw: str = "{}", error: str | None = None, calls: list | None = None):
    def call(msgs, schema, *, max_tokens=0, timeout_s=0):
        if calls is not None:
            calls.append(msgs)
        if error:
            return JsonResult(None, error, raw, 1, 0, "fake")
        return JsonResult(answer, None, raw, 1, 0, "fake")
    return call


def _course_with_book(pages=PAGES) -> tuple[str, str]:
    course = courses.create(f"Data structures {uuid.uuid4().hex[:6]}", code="CS 201", subject="computer_science")
    asset = assets.ingest_bytes(_pdf(pages + [f"Index {uuid.uuid4().hex}"]), "ds-book.pdf")
    wait_until(lambda: assets.get(asset["id"])["status"] == "ready", what="book ingestion")
    material.attach(course["id"], asset["id"])
    wait_until(lambda: material.list_sources(course["id"])[0]["state"] == "ready", what="book pages")
    return course["id"], asset["id"]


def _by_key(m: dict) -> dict[str, dict]:
    return {c["key"]: c for c in m["concepts"]}


# ── names and checks ─────────────────────────────────────────────────────────
def test_spellings_of_one_concept_share_a_key():
    assert concepts.key_of("AVL trees") == concepts.key_of("AVL-tree") == concepts.key_of("avl  tree") == "avl tree"
    assert concepts.key_of("Priority Queues") == "priority queue"


def test_check_keeps_only_what_is_on_the_pages():
    pages = {1: PAGES[0], 2: PAGES[1], 3: PAGES[2]}
    found, edges, dropped = concepts.check(ANSWER, pages, known={})
    keys = [f["key"] for f in found]
    assert keys == ["binary search tree", "avl tree", "balance factor", "binary heap", "priority queue"]
    by = {f["key"]: f for f in found}
    assert by["balance factor"]["page"] == 2               # moved to the page that says it
    assert by["balance factor"]["quote"] is None           # paraphrase, not a quote
    assert by["avl tree"]["quote"].startswith("An AVL tree is") and by["avl tree"]["quote_page"] == 2
    assert any("splay tree" in d and "not on the pages" in d for d in dropped)
    assert any("Introduction" in d for d in dropped)
    assert any("red-black" in d for d in dropped)
    # Edges join concepts that passed; the self-edge goes; a loop is the map's to drop.
    assert edges == [("binary search tree", "avl tree"), ("binary heap", "priority queue"),
                     ("avl tree", "binary search tree")]


def test_check_quote_must_be_copied_and_about_the_concept():
    pages = {7: "A stack is a list where the last item added is the first one removed. Stacks are everywhere."}
    good = {"concepts": [{"name": "stack", "page": 7,
                          "quote": "A stack is a list where the last item  added is the first one removed."}],
            "needs": []}
    assert concepts.check(good, pages, {})[0][0]["quote_page"] == 7      # spacing doesn't matter
    elsewhere = {"concepts": [{"name": "stack", "page": 7, "quote": "Stacks are everywhere, honestly, in every program."}],
                 "needs": []}
    assert concepts.check(elsewhere, pages, {})[0][0]["quote"] is None
    off_topic = {"concepts": [{"name": "stack", "page": 7, "quote": "the last item added is the first one removed"}],
                 "needs": []}
    assert concepts.check(off_topic, pages, {})[0][0]["quote"] is None     # doesn't name it


def test_check_limits_and_skips_what_was_found_before():
    pages = {1: "A queue keeps items in order. A deque allows both ends. A heap keeps the least on top."}
    data = {"concepts": [{"name": n, "page": 1, "quote": ""} for n in ("queue", "deque", "heap")], "needs": [
        {"concept": "deque", "needs": "list"}]}
    found, edges, _ = concepts.check(data, pages, known={"queue": "Queue", "list": "List"}, limit=1)
    assert [f["key"] for f in found] == ["deque"]
    assert edges == [("list", "deque")]                        # an earlier batch's concept is fine


def test_acyclic_drops_the_edge_that_closes_a_loop_in_order():
    edges = [("a", "b", "m"), ("b", "c", "m"), ("c", "a", "m"), ("a", "b", "m"), ("x", "x", "m"), ("a", "c", "k")]
    assert concepts.acyclic(edges) == [("a", "b", "m"), ("b", "c", "m"), ("a", "c", "k")]


def test_batches_are_stable_and_bounded():
    pages = [(n, "x" * 2000) for n in range(1, 12)] + [(12, "  "), (13, "short")]
    runs = concepts.batches(pages)
    assert runs == concepts.batches(pages)
    assert all(sum(len(t) for _, t in b) <= concepts.BATCH_CHARS for b in runs)
    assert [n for b in runs for n, _ in b] == [n for n in range(1, 14) if n != 12]


def test_layout_puts_prerequisites_left_and_splits_tall_ranks():
    keys = [f"k{i}" for i in range(10)]
    names = {k: k.upper() for k in keys}
    pos, size = concepts.lay_out(keys, [("k0", "k1"), ("k1", "k2")], names, {})
    assert pos["k0"]["x"] < pos["k1"]["x"] < pos["k2"]["x"]
    assert pos["k0"]["rank"] == 0 and pos["k2"]["rank"] == 2
    # Eight concepts at rank 0 don't fit one column of seven.
    xs_rank0 = {pos[k]["x"] for k in keys if pos[k]["rank"] == 0}
    assert len(xs_rank0) == 2
    assert all(0 < p["x"] < size["w"] and 0 < p["y"] < size["h"] for p in pos.values())
    assert len({(p["x"], p["y"]) for p in pos.values()}) == len(keys)


# ── reading a document ───────────────────────────────────────────────────────
def test_extract_saves_checked_concepts_and_resumes():
    course_id, asset_id = _course_with_book()
    calls: list = []
    assert concepts.extract(asset_id, call=_fake(ANSWER, calls=calls)) == "done"
    assert len(calls) == 1 and "[page 2]" in calls[0][1]["content"]
    rows = db.connect().execute("SELECT key, page, quote FROM study_material_concepts WHERE asset_id = ?"
                                " ORDER BY key", (asset_id,)).fetchall()
    assert [r["key"] for r in rows] == ["avl tree", "balance factor", "binary heap", "binary search tree",
                                        "priority queue"]
    run = concepts._run_row(asset_id)
    assert run["state"] == "done" and run["batches_done"] == run["batches_total"] == 1
    docs = concepts.documents(course_id)
    assert docs[0]["state"] == "done" and docs[0]["concepts"] == 5
    # Done is done: another read makes no call.
    calls.clear()
    concepts.extract(asset_id, call=_fake(ANSWER, calls=calls))
    assert calls == []


def test_extract_stops_when_the_model_cant_be_reached_and_skips_bad_json():
    _, asset_id = _course_with_book([f"Page {i}. " + "Recursion calls itself on a smaller case. " * 60
                                     for i in range(12)])
    total = len(concepts.batches(material.pages(asset_id)))
    assert total > 2
    assert concepts.extract(asset_id, call=_fake(error="The local model didn't answer.", raw="")) == "failed"
    assert concepts._run_row(asset_id)["error"] == "The local model didn't answer."
    assert concepts._run_row(asset_id)["batches_done"] == 0
    # An answer that wasn't JSON: that run of pages is skipped, the read goes on.
    assert concepts.extract(asset_id, call=_fake(error="not JSON", raw="{oops"), max_batches=2) == "paused"
    run = concepts._run_row(asset_id)
    assert run["batches_done"] == 2 and run["batches_skipped"] == 2


# ── the course map ───────────────────────────────────────────────────────────
def test_course_map_joins_lessons_material_and_curriculum():
    course_id, asset_id = _course_with_book()
    concepts.extract(asset_id, call=_fake(ANSWER))
    lesson = lessons.create("AVL rotations", quick=True, course_id=course_id)
    m = concepts.course_map(course_id)
    by = _by_key(m)
    # From the lesson, the material, and the curriculum order (only names some text says).
    assert {"avl tree", "rotation", "binary heap", "priority queue", "tree height", "balance factor"} <= set(by)
    assert "red black tree" not in by and "bst ordering" not in by and "splay tree" not in by
    assert by["avl tree"]["name"] == "AVL tree"
    edges = {(e["from"], e["to"]) for e in m["edges"]}
    assert ("binary search tree", "avl tree") in edges and ("avl tree", "binary search tree") not in edges
    assert ("tree height", "avl tree") in edges                        # curriculum
    assert ("binary heap", "priority queue") in edges
    # Where each one is: the lesson that teaches it, the pages that say it.
    assert by["avl tree"]["lessons"][0]["id"] == lesson["id"]
    assert by["avl tree"]["sources"][0]["ranges"] == [[2, 2]]
    assert by["avl tree"]["quote"]["page"] == 2
    # Chapters from the material's headings.
    labels = {g["label"]: g for g in m["groups"]}
    assert "Trees" in labels and "Heaps" in labels and labels["Heaps"]["number"] == 5
    assert "binary heap" in labels["Heaps"]["keys"]
    # Laid out: every concept placed, a prerequisite left of what needs it.
    assert all(c["pos"] for c in m["concepts"])
    assert by["binary search tree"]["pos"]["x"] < by["avl tree"]["pos"]["x"]
    assert m["documents"][0]["state"] == "done"


def test_states_come_from_answers_and_gaps_only_from_evidence():
    course_id, asset_id = _course_with_book()
    concepts.extract(asset_id, call=_fake(ANSWER))
    made = lessons.create("AVL rotations", quick=True, course_id=course_id)
    by = _by_key(concepts.course_map(course_id))
    assert by["avl tree"]["state"] == concepts.LEARNING
    # The material covers binary search trees, the AVL lesson builds on them,
    # and no lesson has taught them: a gap.
    assert by["binary search tree"]["state"] == concepts.GAP
    assert "AVL tree" in by["binary search tree"]["why"]
    # Nothing builds on heaps yet: not started, not a gap.
    assert by["binary heap"]["state"] == concepts.NOT_STARTED

    plan = lessons.get(made["id"])["lesson"]
    predicts = [b for b in plan["beats"] if b["beat"].get("predict")]
    assert len(predicts) >= 2
    for b in predicts:
        wrong = (b["beat"]["predict"]["answer"] + 1) % len(b["beat"]["predict"]["choices"])
        lessons.record_attempt(made["id"], b["index"], wrong)
    by = _by_key(concepts.course_map(course_id))
    assert by["avl tree"]["state"] == concepts.GAP                      # in the material, keeps missing
    assert by["avl tree"]["answered"] == len(predicts) and by["avl tree"]["right"] == 0
    assert len(by["avl tree"]["evidence"]) == len(predicts)

    for b in predicts:  # put right, but the first answers stay what they were
        lessons.record_attempt(made["id"], b["index"], b["beat"]["predict"]["answer"])
    by = _by_key(concepts.course_map(course_id))
    assert by["avl tree"]["state"] == concepts.SHAKY


def test_a_lesson_answered_right_is_mastered_without_material():
    course = courses.create(f"Algorithms {uuid.uuid4().hex[:6]}")
    made = lessons.create("Binary search", quick=True, course_id=course["id"])
    plan = lessons.get(made["id"])["lesson"]
    predicts = [b for b in plan["beats"] if b["beat"].get("predict")]
    for b in predicts:
        lessons.record_attempt(made["id"], b["index"], b["beat"]["predict"]["answer"])
    by = _by_key(concepts.course_map(course["id"]))
    main = by["binary search"]
    if len(predicts) >= concepts.MASTERY_MIN_ANSWERS:
        assert main["state"] == concepts.MASTERED
    else:
        assert main["state"] == concepts.LEARNING
    # Never a gap without material.
    assert all(c["state"] != concepts.GAP for c in by.values())


def test_results_from_other_study_tables_count_when_they_exist():
    course = courses.create(f"Graphs {uuid.uuid4().hex[:6]}")
    lessons.create("Breadth-first search", quick=True, course_id=course["id"])
    with db.tx() as c:
        c.execute("CREATE TABLE study_test_practice (concept TEXT, correct INTEGER, created_at INTEGER,"
                  " course_id TEXT, deleted_at INTEGER)")
        c.executemany("INSERT INTO study_test_practice VALUES (?,?,?,?,NULL)",
                      [("Breadth-first search", 1, 1, course["id"]), ("breadth first search", 1, 2, course["id"]),
                       ("Breadth-first search", 0, 3, "crs_other")])
    try:
        main = _by_key(concepts.course_map(course["id"]))["breadth first search"]
        assert main["answered"] == 2 and main["state"] == concepts.MASTERED
        assert {e["source"] for e in main["evidence"]} == {"test_practice"}
    finally:
        with db.tx() as c:
            c.execute("DROP TABLE study_test_practice")


# ── routes ───────────────────────────────────────────────────────────────────
@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(atlas_routes.router)
    return TestClient(app)


def test_atlas_route_starts_reading_and_returns_the_map(client, monkeypatch):
    course_id, asset_id = _course_with_book()
    monkeypatch.setattr(concepts.oneshot, "complete_json", _fake(ANSWER))
    assert client.get("/courses/crs_missing/atlas").status_code == 404
    first = client.get(f"/courses/{course_id}/atlas").json()
    assert first["documents"][0]["state"] in ("running", "done")
    wait_until(lambda: concepts.documents(course_id)[0]["state"] == "done", what="concept read")
    m = client.get(f"/courses/{course_id}/atlas").json()
    assert {"binary heap", "avl tree"} <= set(_by_key(m))
    assert client.post(f"/courses/{course_id}/atlas/find").status_code == 200


def test_you_lists_mastery_habits_and_only_study_memories(client):
    course = courses.create(f"Discrete maths {uuid.uuid4().hex[:6]}", code="MA 204", subject="maths")
    made = lessons.create("AVL rotations", quick=True, course_id=course["id"])
    plan = lessons.get(made["id"])["lesson"]
    step = next(b for b in plan["beats"] if b["beat"].get("predict"))
    lessons.record_attempt(made["id"], step["index"], step["beat"]["predict"]["answer"])
    lessons.record_attempt(made["id"], step["index"], step["beat"]["predict"]["answer"])
    memory.remember("I revise for exams late in the evening")
    memory.remember("I prefer Postgres over MySQL")
    out = client.get("/study/you").json()
    mine = next(c for c in out["courses"] if c["id"] == course["id"])
    assert mine["total"] >= 1 and mine["chapters"][0]["concepts"]
    assert any(a["first"] for a in out["answers"]) and any(not a["first"] for a in out["answers"])
    assert out["activity"] == sorted(out["activity"]) and len(out["activity"]) >= 3
    texts = [m["text"] for m in out["memories"]]
    assert "I revise for exams late in the evening" in texts
    assert "I prefer Postgres over MySQL" not in texts


def test_about_study_needs_a_study_word_or_a_specific_name():
    assert progress._about_study("Studies weekday evenings", []) == "studies"
    assert progress._about_study("Picks things up faster from analogies than proofs", []) == "analogies"
    assert progress._about_study("Struggles with nested-loop cost", ["Nested loop cost"]) == "Nested loop cost"
    assert progress._about_study("Runs the unit test suite before pushing", []) is None
