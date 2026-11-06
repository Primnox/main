"""The Add material screen's view of a course's files being read: progress
page by page, the headings found, and the problems code can see for itself.

Real PDFs, made with reportlab and read through the real Library path into
the test profile, never the user's.
"""
from __future__ import annotations

import io
import threading
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.assets import service as assets
from primnox2.study import import_routes, material, reading, routes

try:
    from conftest import wait_until
except ImportError:  # pragma: no cover - conftest is always on sys.path in this suite
    from tests.conftest import wait_until

BOOK = [
    ("Chapter 1 Foundations", ["Big-O notation counts the steps an algorithm takes as its input grows.",
                               "Figure 1.1 Growth of common functions."]),
    ("1.1 Arrays", ["An array keeps its items next to each other, so reading one is a single step."]),
    ("Chapter 2 Trees", ["A binary search tree keeps smaller keys to the left of each node.",
                         "Figure 2.1 A binary search tree."]),
    ("2.1 AVL trees", ["Every node stores a balance factor, the height of its left subtree minus its right.",
                       "Figure 2.2 A rotation."]),
    ("Chapter 3 Graphs", ["Breadth-first search visits nodes in order of their distance from the start."]),
    ("3.1 Shortest paths", ["Dijkstra relaxes every edge out of the closest unvisited node."]),
]


def _pdf(pages, bookmarks: bool = False, text: bool = True) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    for n, (heading, lines) in enumerate(pages):
        if text:
            pdf.drawString(40, 800, heading)
            for i, line in enumerate(lines):
                pdf.drawString(40, 770 - 18 * i, line)
        else:
            # A scan: marks on the page and no text layer.
            pdf.rect(40, 500, 400, 260, fill=1)
        if bookmarks:
            key = f"p{n}"
            pdf.bookmarkPage(key)
            pdf.addOutlineEntry(heading, key, level=0 if heading.startswith("Chapter") else 1)
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


def _library(data: bytes, name: str) -> str:
    asset = assets.ingest_bytes(data, name)
    wait_until(lambda: assets.get(asset["id"])["status"] in ("ready", "failed"), what=f"{name} ingestion")
    return asset["id"]


def _book(name: str, **kw) -> str:
    # Unique bytes per test: identical bytes are one asset across the suite.
    return _library(_pdf(BOOK + [("Index", [uuid.uuid4().hex])], **kw), name)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    app.include_router(import_routes.router)
    return TestClient(app)


def _course(client) -> str:
    return client.post("/courses", json={"name": "Data Structures", "code": "CS 201",
                                         "subject": "computer_science"}).json()["id"]


def _settled(client, course: str) -> dict:
    wait_until(lambda: not client.get(f"/courses/{course}/import").json()["busy"], what="material read")
    return client.get(f"/courses/{course}/import").json()


def test_an_empty_course_has_nothing_to_read(client):
    course = _course(client)
    view = client.get(f"/courses/{course}/import").json()
    assert view["files"] == [] and view["outline"] == [] and view["problems"] == []
    assert view["found"] == {"pages": 0, "chapters": 0, "sections": 0, "figures": 0}
    assert [s["state"] for s in view["steps"]] == ["idle", "idle", "idle"]
    assert client.get("/courses/nope/import").status_code == 404


def test_headings_and_figures_are_found_in_the_pages(client):
    course = _course(client)
    book = _book("textbook.pdf")
    client.post(f"/courses/{course}/sources", json={"asset_id": book})
    view = _settled(client, course)
    [f] = view["files"]
    assert (f["name"], f["state"], f["pages_read"], f["pages_total"]) == ("textbook.pdf", "ready", 7, 7)
    assert f["outline"] == "pages"
    titles = [(h["level"], h["title"]) for h in view["outline"]]
    assert titles == [(1, "Chapter 1: Foundations"), (2, "1.1 Arrays"), (1, "Chapter 2: Trees"),
                      (2, "2.1 AVL trees"), (1, "Chapter 3: Graphs"), (2, "3.1 Shortest paths")]
    assert all(h["read"] for h in view["outline"])
    assert view["found"] == {"pages": 7, "chapters": 3, "sections": 3, "figures": 3}
    assert [s["state"] for s in view["steps"]] == ["done", "done", "done"]
    assert view["steps"][1]["done"] == view["steps"][1]["of"] == 7
    assert view["problems"] == []


def test_a_pdfs_bookmarks_name_chapters_before_their_pages_are_read(client, monkeypatch):
    """Paused on page 3: the progress says so, and the chapters past it are
    named by the bookmarks but not yet read."""
    from pypdf import PageObject

    course = _course(client)
    book = _book("bookmarked.pdf", bookmarks=True)
    gate, reached = threading.Event(), threading.Event()
    real = PageObject.extract_text
    calls = {"n": 0}

    def slow(self, *a, **kw):
        calls["n"] += 1
        if calls["n"] == 3:
            reached.set()
            gate.wait(20)
        return real(self, *a, **kw)

    monkeypatch.setattr(PageObject, "extract_text", slow)
    try:
        client.post(f"/courses/{course}/sources", json={"asset_id": book})
        assert reached.wait(20)
        view = client.get(f"/courses/{course}/import").json()
        [f] = view["files"]
        assert (f["state"], f["pages_read"], f["pages_total"], f["outline"]) == ("reading", 2, 7, "bookmarks")
        assert view["busy"] is True
        assert view["reading_now"] == {"asset_id": book, "name": "bookmarked.pdf", "page": 2, "of": 7,
                                       "chapter": "Chapter 1 Foundations", "chapter_number": 1, "chapters": 3}
        read = {h["title"]: h["read"] for h in view["outline"]}
        assert read["Chapter 1 Foundations"] and read["1.1 Arrays"]
        assert not read["Chapter 2 Trees"] and not read["Chapter 3 Graphs"]
        assert view["steps"][1] == {"key": "pages", "title": "Split into pages", "state": "active", "done": 2, "of": 7}
        # Nothing is saved until the whole file is read: a lesson never quotes half a book.
        assert material._cached(book) == []
    finally:
        gate.set()
    view = _settled(client, course)
    assert view["files"][0]["pages_read"] == 7 and all(h["read"] for h in view["outline"])
    assert material.reading_progress(book) is None


def test_a_scan_with_no_text_layer_is_a_problem_to_check(client):
    course = _course(client)
    scan = _library(_pdf([("", [])] * 2 + [("", [uuid.uuid4().hex])], text=False), "scanned notes.pdf")
    client.post(f"/courses/{course}/sources", json={"asset_id": scan})
    view = _settled(client, course)
    [f] = view["files"]
    assert f["state"] == "no_text"
    [problem] = view["problems"]
    assert problem["kind"] == "no_text" and problem["asset_ids"] == [scan]
    assert problem["message"].startswith("scanned notes.pdf has no text layer. It looks like a scan")
    assert problem["chips"] == ["scanned notes.pdf", "PDF · 3 pages"]


def test_the_same_book_under_two_names_is_flagged(client):
    course = _course(client)
    pages = BOOK + [("Index", [uuid.uuid4().hex])]
    first = _library(_pdf(pages), "Weiss 4th edition.pdf")
    # Different bytes (bookmarks added), same pages of text.
    second = _library(_pdf(pages, bookmarks=True), "weiss-copy.pdf")
    other = _book("lecture notes.pdf")
    for a in (first, second, other):
        client.post(f"/courses/{course}/sources", json={"asset_id": a})
    view = _settled(client, course)
    same = [p for p in view["problems"] if p["kind"] == "same_text"]
    assert len(same) == 1
    assert set(same[0]["asset_ids"]) == {first, second}
    assert "have the same text on 7 pages" in same[0]["message"]


def test_slides_are_counted_and_their_titles_are_headings(client):
    from pptx import Presentation

    deck = Presentation()
    for text in ("Lecture 9 Balanced trees", "Rotations\nA right rotation lifts the left child.",
                 f"Balance factors\nLeft height minus right height {uuid.uuid4().hex}"):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_textbox(0, 0, 100, 100).text_frame.text = text
    buf = io.BytesIO()
    deck.save(buf)
    slides = _library(buf.getvalue(), "week9.pptx")
    course = _course(client)
    client.post(f"/courses/{course}/sources", json={"asset_id": slides})
    view = _settled(client, course)
    [f] = view["files"]
    assert (f["unit"], f["pages_read"], f["pages_total"]) == ("slide", 3, 3)
    assert [(h["level"], h["title"]) for h in view["outline"]] == [
        (1, "Lecture 9: Balanced trees"), (2, "Rotations"), (2, "Balance factors")]


def test_a_sentence_about_a_chapter_is_not_a_heading():
    asset = {"id": f"t_{uuid.uuid4().hex}", "kind": "text"}
    found = reading._scan(asset, [(1, "Chapter 4 covers trees in depth\nChapter 5: Heaps\n# Revision plan\n"
                                      "3.2 Hashing\n2.5 is the answer.")])
    assert [(h["level"], h["title"]) for h in found["headings"]] == [
        (1, "Chapter 5: Heaps"), (1, "Revision plan"), (2, "3.2 Hashing")]
