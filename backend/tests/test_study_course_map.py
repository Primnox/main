"""The course map: a document's topics read out of the document (study/outline.py),
and a course laid out from them with how far the student is (study/course_map.py)."""
from __future__ import annotations

import io
import time
from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.assets import service as assets
from primnox2.models.oneshot import JsonResult
from primnox2.study import course_map, courses, lessons, material, outline, routes
from primnox2.study.outline import Topic

try:
    from conftest import wait_until
except ImportError:  # pragma: no cover - conftest is always on sys.path in this suite
    from tests.conftest import wait_until

# title, depth, page: a small textbook with the things real ones have.
BOOK = [("Preface", 0, 2), ("1 Trees", 0, 3), ("1.1 Introduction", 1, 3), ("1.2 Binary search trees", 1, 4),
        ("1.3 AVL trees", 1, 6), ("1.3.1 Rotations", 2, 6), ("1.3.2 Insertion", 2, 7), ("1.4 Exercises", 1, 8),
        ("2 Graphs", 0, 9), ("2.1 Breadth-first search", 1, 9), ("2.2 Shortest paths", 1, 11),
        ("2.3 Chapter summary", 1, 12), ("Index", 0, 13)]
WANTED = [Topic("Trees: introduction", "Trees", 3, 3), Topic("Binary search trees", "Trees", 4, 5),
          Topic("AVL trees", "Trees", 6, 7), Topic("Breadth-first search", "Graphs", 9, 10),
          Topic("Shortest paths", "Graphs", 11, 11)]


def _pdf(pages: list[list[str]], marks=()) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    for n, lines in enumerate(pages, 1):
        for title, depth, page in marks:
            if page == n:
                pdf.bookmarkPage(title)
                pdf.addOutlineEntry(title, title, depth)
        for i, line in enumerate(lines):
            pdf.drawString(40, 800 - 16 * i, line)
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


def _book_pages(headings: bool = True) -> list[list[str]]:
    pages = [["The Book of Structures"]] + [[f"Some prose for page {n} that is not a heading at all."] for n in range(2, 14)]
    for title, _, page in BOOK:
        if headings:
            pages[page - 1].insert(-1, title)
    return pages


def _add(course: dict, name: str, data: bytes) -> str:
    asset = assets.ingest_bytes(data, name)
    wait_until(lambda: assets.get(asset["id"])["status"] == "ready", what=f"{name} ingestion")
    material.attach(course["id"], asset["id"])
    return asset["id"]


def _map(course: dict) -> dict:
    wait_until(lambda: course_map.view(course["id"])["reading"] == 0, what="the course map")
    return course_map.view(course["id"])


def _no_model(*_a, **_k) -> JsonResult:
    return JsonResult(None, "The local model didn't answer.", "", 1, 0, None, "error")


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    monkeypatch.setattr(outline.oneshot, "complete_json_any", _no_model)
    outline._asked_at.clear()


# ── a document's own topics ──────────────────────────────────────────────────
def test_bookmarks_become_one_topic_a_lesson_under_their_chapters():
    from pypdf import PdfReader
    assert outline.from_bookmarks(PdfReader(io.BytesIO(_pdf(_book_pages(), BOOK)))) == WANTED


def test_a_part_a_lone_chapter_and_the_books_own_title_are_seen_through():
    from pypdf import PdfReader
    marks = [("A Book", 0, 1), ("I Basics", 1, 2), ("1 Sets", 2, 2), ("1.1 Unions", 3, 2), ("1.2 Subsets", 3, 9),
             ("II Structures", 1, 20), ("2 Graphs", 2, 20), ("2.1 Paths", 3, 20), ("2.2 Cycles", 3, 38)]
    got = outline.from_bookmarks(PdfReader(io.BytesIO(_pdf([["x"]] * 40, marks))))
    assert [(t.group, t.title) for t in got] == [("Sets", "Unions"), ("Sets", "Subsets"),
                                                 ("Graphs", "Paths"), ("Graphs", "Cycles")]


def test_a_contents_page_gives_the_same_topics_on_the_same_pages():
    # Printed page 1 is the document's page 5: a cover, a preface and two pages of contents come first.
    entries = [f"{title} {'. ' * 12}{page - 2}" for title, _, page in BOOK if page > 2]
    pages = [(1, "The Book of Structures"), (2, "Contents\nPreface ii\n" + "\n".join(entries[:6])),
             (3, "Contents\n" + "\n".join(entries[6:])), (4, "Preface")]
    pages += [(n + 2, "\n".join(lines)) for n, lines in enumerate(_book_pages(), 1) if n > 2]
    moved = [Topic(t.title, t.group, t.first + 2, t.last + 2) for t in WANTED]
    assert outline.from_contents(pages) == moved


def test_a_title_over_two_lines_in_the_contents_is_one_title():
    found, _ = outline._entries("Contents\n1.2 A bound on the number of\ncomparisons . . . . 14\n1.3 Heaps 20")
    assert found == [("1.2 A bound on the number of comparisons", 14), ("1.3 Heaps", 20)]


def test_a_contents_page_whose_numbers_match_nothing_is_not_guessed_at():
    listed = "Contents\n" + "\n".join(f"{i}.1 Topic number {w} . . . {i * 9}" for i, w in
                                      enumerate(("alpha", "beta", "gamma", "delta", "epsilon"), 1))
    assert outline.from_contents([(1, listed)] + [(n, "nothing of the kind") for n in range(2, 50)]) == []


def test_numbered_headings_that_run_on_are_topics_and_a_numbered_list_is_not():
    pages = [(n, "\n".join(x)) for n, x in enumerate(_book_pages(), 1)]
    pages[7] = (8, "1.4 Exercises\n1. Let A be a tree with\nthree nodes\n7. Show that it balances\n3. Prove the rest of it")
    got = outline.from_headings(pages)
    assert [(t.title, t.first) for t in got] == [(t.title, t.first) for t in WANTED]
    assert outline.from_headings([(1, "1. Buy milk\n5. Post the letter\n9. Call home")]) == []


@pytest.mark.parametrize("raw, said", [
    ("Chapter 4: Trees", "Trees"), ("3.2.1 Binary search", "Binary search"), ("LINEAR ALGEBRA", "Linear algebra"),
    ("♥Linear-Time Selection", "Linear-Time Selection"), ("Slide 12: Rotations", "Rotations"),
    ("2-3 trees", "2-3 trees"), ("Proving an ``If and Only If''", "Proving an “If and Only If”")])
def test_a_title_loses_its_number_but_not_its_meaning(raw, said):
    assert outline.clean(raw) == said


@pytest.mark.parametrize("raw", ["Contents", "Index", "1.6 Discussion and Exercises", "Practice Problems", "References",
                                 "Thank you!", "Questions?", "Table of Contents", "Appendix A", "Glossary of terms"])
def test_what_isnt_something_to_learn_is_left_out(raw):
    nodes = [outline._Node(t, i + 1, 0) for i, t in enumerate(["Sets", raw, "Graphs"])]
    assert [t.title for t in outline._topics(nodes, 3)] == ["Sets", "Graphs"]


# ── with the model ───────────────────────────────────────────────────────────
DECK = [["Lecture 3: Trees"], ["Agenda", "what we do today"], ["Rotations", "a single rotation moves a node up"],
        ["Rotations (cont.)", "a double rotation bends the other way"], ["Heaps", "a heap is a complete tree"],
        ["Heap sort", "take the root away again and again"], ["Thank you!"]]


def test_a_deck_is_titles_until_the_model_says_what_belongs_together():
    course = courses.create("Structures")
    asset = _add(course, "Lecture 3.pdf", _pdf(DECK))
    seen = _map(course)
    assert [t["title"] for t in seen["topics"]] == ["Rotations", "Heaps", "Heap sort"]
    assert seen["topics"][0]["places"][0] | {"asset_id": 0} == {
        "asset_id": 0, "name": "Lecture 3.pdf", "unit": "page", "first": 3, "last": 4}
    asked = []

    def model(messages, _schema, **_kw):
        asked.append(messages[-1]["content"])
        return JsonResult({"topics": [
            {"title": "Agenda", "first": 2, "last": 2},                         # not a topic
            {"title": "Balancing with rotations", "first": 3, "last": 4},
            {"title": "Quantum entanglement", "first": 4, "last": 4},           # not on that page
            {"title": "Heaps and heap sort", "first": 5, "last": 90},           # runs past the end
        ]}, None, "", 1, 0)
    got = outline.build(asset, call=model)
    assert "[page 3] Rotations a single rotation" in asked[0]
    assert got["how"] == "model" and got["topics"] == [
        Topic("Balancing with rotations", "", 3, 4), Topic("Heaps and heap sort", "", 5, 6)]


def test_a_document_with_no_headings_waits_for_a_model_and_gives_up_in_the_end():
    course = courses.create("Prose")
    asset = _add(course, "notes.txt", b"cells divide and then they grow and divide again until there are many\n" * 60)
    assert _map(course)["topics"] == []
    have = outline.stored([asset])[asset]
    assert have["how"] == "waiting" and have["tries"] == 1
    assert not outline.is_wanted(asset, have), "asked a moment ago"
    outline._asked_at.clear()
    assert outline.is_wanted(asset, have)
    outline.build(asset)
    outline.build(asset)
    have = outline.stored([asset])[asset]
    assert have["how"] == "none" and not outline.is_wanted(asset, have)


# ── the course ───────────────────────────────────────────────────────────────
def test_notes_make_the_map_and_the_book_fills_in(monkeypatch):
    monkeypatch.setattr(course_map, "BOOK_PAGES", 10)
    course = courses.create("Structures")
    _add(course, "Textbook.pdf", _pdf(_book_pages(), BOOK))
    assert not any(t["extra"] for t in _map(course)["topics"]), "a book on its own is the course"
    _add(course, "Lecture 10.pdf", _pdf([["Lecture 10"], ["Shortest paths"], ["Spanning trees"], ["Flows"], ["Cuts"]]))
    _add(course, "Lecture 2.pdf", _pdf([["Lecture 2"], ["AVL trees and rotations"], ["Red-black trees"], ["B-trees"], ["Tries"]]))
    seen = _map(course)
    main = [t for t in seen["topics"] if not t["extra"]]
    assert [t["title"] for t in main] == ["AVL trees and rotations", "Red-black trees", "B-trees", "Tries",
                                          "Shortest paths", "Spanning trees", "Flows", "Cuts"]
    assert [p["name"] for p in main[0]["places"]] == ["Lecture 2.pdf", "Textbook.pdf"], "one topic, two places"
    assert main[0]["group"] == "Lecture 2"
    assert [t["title"] for t in seen["topics"] if t["extra"]] == ["Trees: introduction", "Binary search trees",
                                                                  "Breadth-first search"]
    assert seen["total"] == 8


def _course_with_book(exam_at=None) -> dict:
    course = courses.create("Structures", exam_at=exam_at)
    _add(course, "Textbook.pdf", _pdf(_book_pages(), BOOK))
    _map(course)
    return course


def _state(course: dict) -> dict[str, str]:
    return {t["title"]: t["state"] for t in course_map.view(course["id"])["topics"]}


def test_lessons_taken_in_the_course_move_the_map_on():
    course = _course_with_book()
    seen = course_map.view(course["id"])
    assert (seen["total"], seen["done"], seen["next"]) == (5, 0, "tree introduction")
    row = lessons.create("Breadth-first search", quick=True, course_id=course["id"])
    seen = course_map.view(course["id"])
    assert _state(course)["Breadth-first search"] == "started" and seen["next"] == "breadth first search", "finish what is open"
    lessons.set_step(row["id"], row["beats"] - 1)
    if _state(course)["Breadth-first search"] != "done":      # its last step asks something
        lessons.record_attempt(row["id"], row["beats"] - 1, 0)
    seen = course_map.view(course["id"])
    assert (seen["done"], seen["next"]) == (1, "tree introduction") and seen["other_lessons"] == []
    other = lessons.create("Merge sort", quick=True, course_id=course["id"])
    assert course_map.view(course["id"])["other_lessons"] == [other["id"]]


def test_a_lesson_in_another_course_changes_nothing_here():
    course, elsewhere = _course_with_book(), courses.create("Other")
    lessons.create("Breadth-first search", quick=True, course_id=elsewhere["id"])
    assert set(_state(course).values()) == {"new"}


@pytest.mark.parametrize("title,topic", [
    ("Code Samples", False), ("List of Data Structures", False), ("Sample Second Midterm", False), ("Online Resources", False),
    ("Sample Final Exam", False), ("Sample complexity bounds", True), ("List decoding", True), ("Code generation", True)])
def test_what_a_book_says_about_itself_is_no_topic(title, topic):
    assert outline._worth_it(title) is topic


def test_known_and_skipped_topics_are_kept_and_can_be_taken_back():
    course = _course_with_book()
    first, second = "tree introduction", "binary search tree"
    seen = course_map.mark(course["id"], [first], "known")
    assert (seen["done"], seen["total"], seen["next"]) == (1, 5, second)
    seen = course_map.mark(course["id"], [second, "no such topic"], "skipped")
    assert (seen["done"], seen["total"], seen["next"]) == (1, 4, "avl tree")
    seen = course_map.mark(course["id"], [first, second], None)
    assert (seen["done"], seen["total"], seen["next"]) == (0, 5, first)
    with pytest.raises(course_map.MapError):
        course_map.mark(course["id"], [first], "eaten")


def test_a_lesson_from_the_map_reads_the_pages_its_topic_is_on():
    course = _course_with_book()
    where = course_map.places(course["id"], "Shortest paths")
    assert list(where.values()) == [(11, 11)]
    picked = material.pick(course["id"], "Shortest paths", within=where)
    assert picked[0]["page"] == 11
    seen = []

    def call(messages, *_a, **_k):
        seen.append(messages)
        return JsonResult(None, "stop here", "", 1, 0, None, "error")
    lessons.create("Shortest paths", course_id=course["id"], background=False, call=call)
    assert "Some prose for page 11" in str(seen[0])


def test_a_section_that_says_nothing_alone_names_its_chapter():
    t = {"title": "Searching", "group": "B-Trees", "key": "searching"}
    assert course_map.lesson_topic(t) == "Searching (B-Trees)"
    assert course_map.lesson_topic({**t, "group": "Introduction"}) == "Searching"
    assert course_map.lesson_topic({"title": "AVL trees", "group": "Trees", "key": "avl tree"}) == "AVL trees"
    long = {"title": "Building a deque from two stacks", "group": "Lists", "key": "building deque from two stack"}
    assert course_map.lesson_topic(long) == long["title"]


def test_the_pace_keeps_the_last_days_for_review():
    today = date(2026, 5, 1)

    def exam(days: int) -> int:
        return int(datetime.combine(today + timedelta(days=days), datetime.min.time()).timestamp() * 1000)
    assert course_map._pace(exam(23), 40, today) == {"days": 23, "left": 40, "a_day": 2.0}
    assert course_map._pace(exam(1), 5, today)["a_day"] == 5.0
    assert course_map._pace(exam(-1), 5, today) is None and course_map._pace(None, 5, today) is None
    assert course_map._pace(exam(9), 0, today) is None


def test_removing_the_material_or_the_course_takes_its_map():
    course = _course_with_book()
    asset = material.list_sources(course["id"])[0]["asset_id"]
    course_map.mark(course["id"], ["avl tree"], "known")
    material.detach(course["id"], asset)
    assert course_map.view(course["id"])["topics"] == [] and outline.stored([asset]) == {}
    courses.delete(course["id"])
    assert course_map.view(course["id"]) is None


def test_the_routes_say_what_went_wrong():
    app = FastAPI()
    app.include_router(routes.router)
    client = TestClient(app)
    course = _course_with_book()
    assert client.get(f"/courses/{course['id']}/map").json()["total"] == 5
    marked = client.post(f"/courses/{course['id']}/topics", json={"keys": ["avl tree"], "mark": "known"}).json()
    assert marked["done"] == 1
    bad = client.post(f"/courses/{course['id']}/topics", json={"keys": ["avl tree"], "mark": "eaten"})
    assert bad.status_code == 400 and "marked as known" in bad.json()["detail"]
    for r in (client.get("/courses/crs_gone/map"), client.post("/courses/crs_gone/topics", json={"keys": []})):
        assert r.status_code == 404 and r.json()["detail"].endswith("any more.")


def test_a_long_book_is_read_quickly():
    pages = [(n, "\n".join([f"{n // 20 + 1}.{n % 20 + 1} Section about {n}"] + ["words and more words " * 5] * 35)) for n in range(1, 1201)]
    started = time.monotonic()
    assert outline.from_contents(pages) == []
    outline.from_headings(pages)
    assert time.monotonic() - started < 20
