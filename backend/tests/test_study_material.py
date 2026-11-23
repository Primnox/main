"""Course material: Library documents a course holds, read page by page, and
the pages a lesson started in the course quotes and cites."""
from __future__ import annotations

import io
import json
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.assets import service as assets
from primnox2.models.oneshot import JsonResult
from primnox2.study import generate, lessons, material, plan_schema, routes, validate

try:
    from conftest import wait_until
except ImportError:  # pragma: no cover - conftest is always on sys.path in this suite
    from tests.conftest import wait_until

ROTATION = "A single rotation restores the balance of an AVL tree after an insert."
PAGES = [
    "Chapter 4. Trees. A binary search tree keeps smaller keys to the left of each node.",
    "AVL trees. Every node stores a balance factor, the height of its left subtree minus its right. "
    + ROTATION + " Left and right rotations move one node up and its parent down.",
    "Chapter 5. Heaps. A binary heap is a complete tree where each parent is at most its children.",
]


def _pdf(pages: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    for text in pages:
        y = 800
        # One short line at a time, so a page's words come back in order.
        words = text.split()
        while words:
            line, words = words[:10], words[10:]
            pdf.drawString(40, y, " ".join(line))
            y -= 16
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


def _flat(text: str) -> str:
    """A PDF wraps a sentence over lines; what it says is the same."""
    return " ".join(text.split())


def _library(data: bytes, name: str) -> str:
    asset = assets.ingest_bytes(data, name)
    wait_until(lambda: assets.get(asset["id"])["status"] == "ready", what=f"{name} ingestion")
    return asset["id"]


def _textbook(name: str = "algorithms.pdf") -> str:
    # Unique bytes per test: identical bytes are one asset across the suite.
    return _library(_pdf(PAGES + [f"Index {uuid.uuid4().hex}"]), name)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def _course(client, name="Algorithms") -> str:
    return client.post("/courses", json={"name": name, "code": "CS 201",
                                         "subject": "computer_science"}).json()["id"]


def _ready(client, course_id: str) -> list[dict]:
    wait_until(lambda: all(s["state"] == "ready" for s in
                           client.get(f"/courses/{course_id}/sources").json()["sources"]),
               what="course material read")
    return client.get(f"/courses/{course_id}/sources").json()["sources"]


def test_a_course_takes_library_documents_reads_their_pages_and_lets_them_go(client):
    course = _course(client)
    book = _textbook()
    listed = client.post(f"/courses/{course}/sources", json={"asset_id": book}).json()["sources"]
    assert [(s["asset_id"], s["name"], s["unit"]) for s in listed] == [(book, "algorithms.pdf", "page")]
    # Adding it again doesn't list it twice.
    client.post(f"/courses/{course}/sources", json={"asset_id": book})
    [source] = _ready(client, course)
    assert source["pages"] == 4
    assert ROTATION in _flat(dict(material.pages(book))[2])

    left = client.delete(f"/courses/{course}/sources/{book}").json()["sources"]
    assert left == []
    assert client.delete(f"/courses/{course}/sources/{book}").status_code == 404


@pytest.mark.parametrize("asset, says", [
    ("asset_gone", "isn't in your Library"),
    ("image", "can't read the text"),
])
def test_a_document_a_lesson_couldnt_quote_is_refused_with_a_reason(client, asset, says):
    course = _course(client)
    if asset == "image":
        asset = assets.ingest_bytes(b"\x89PNG not really " + uuid.uuid4().bytes, "diagram.png")["id"]
    res = client.post(f"/courses/{course}/sources", json={"asset_id": asset})
    assert res.status_code == 400 and says in res.json()["detail"]


def test_slides_and_plain_text_are_read_as_slides_and_parts(client):
    from pptx import Presentation

    deck = Presentation()
    for text in ("Welcome to week 3", f"Dijkstra relaxes every edge out of the closest node {uuid.uuid4().hex}"):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_textbox(0, 0, 100, 100).text_frame.text = text
    buf = io.BytesIO()
    deck.save(buf)
    slides = _library(buf.getvalue(), "week3.pptx")
    notes = _library(("Syllabus\n" + "\n".join(f"Week {i}: topic {i}" for i in range(400))
                      + uuid.uuid4().hex).encode(), "syllabus.txt")
    course = _course(client)
    for a in (slides, notes):
        client.post(f"/courses/{course}/sources", json={"asset_id": a})
    by_name = {s["name"]: s for s in _ready(client, course)}
    assert (by_name["week3.pptx"]["unit"], by_name["week3.pptx"]["pages"]) == ("slide", 2)
    assert by_name["syllabus.txt"]["unit"] == "part" and by_name["syllabus.txt"]["pages"] > 1
    assert "Dijkstra relaxes" in dict(material.pages(slides))[2]


def test_the_pages_picked_for_a_topic_are_the_ones_about_it(client):
    course = _course(client)
    book = _textbook()
    client.post(f"/courses/{course}/sources", json={"asset_id": book})
    picked = material.pick(course, "AVL rotations")
    assert picked[0]["page"] == 2 and ROTATION in _flat(picked[0]["text"])
    assert picked[0]["name"] == "algorithms.pdf" and picked[0]["unit"] == "page"
    assert all(p["page"] != 3 for p in picked)  # heaps say nothing about rotations
    assert material.pick(course, "photosynthesis in leaves") == []
    # Every page says "tree"; none is about red-black trees, so none is quoted.
    assert material.pick(course, "red-black tree colouring") == []
    assert material.pick(_course(client, "Empty"), "AVL rotations") == []


def test_a_long_page_is_cut_to_the_part_about_the_topic(client):
    filler = " ".join(f"Unrelated sentence number {i} about nothing much." for i in range(80))
    book = _library(_pdf([filler + " " + ROTATION + " " + filler, uuid.uuid4().hex]), "long.pdf")
    course = _course(client)
    client.post(f"/courses/{course}/sources", json={"asset_id": book})
    [page] = material.pick(course, "AVL rotation")
    assert ROTATION in _flat(page["text"]) and len(page["text"]) <= material.PART_CHARS


class Model:
    """Plans a two-part diagram and cites the rotation sentence from the
    page the lesson was given."""

    def __init__(self, asset_id: str):
        self.asset_id = asset_id
        self.users: list[str] = []
        self.outline_tokens: list[int] = []

    def __call__(self, messages, schema, **kw):
        self.users.append(messages[-1]["content"])
        if schema is plan_schema.OUTLINE_SCHEMA:
            self.outline_tokens.append(kw["max_tokens"])
            outline = {"title": "AVL rotations", "concepts": [],
                       "engine": {"name": "diagram", "params": {},
                                  "ops": [{"op": "add", "args": {"id": "a", "label": "Unbalanced"}},
                                          {"op": "add", "args": {"id": "b", "label": "Balanced"}},
                                          {"op": "connect", "args": {"from": "a", "to": "b",
                                                                     "label": "rotate"}}]},
                       "beat_goals": []}
            return JsonResult(outline, None, json.dumps(outline), 1, 1, "fake")
        # A different caption each beat: the same one twice is refused as a repeat.
        says = ("One rotation puts the tree back in balance.",
                "Afterwards no node's two subtrees differ in height by more than one.")
        self.narrated = getattr(self, "narrated", 0) + 1
        data = {"say": says[(self.narrated - 1) % len(says)], "draw": [], "connect": [],
                "highlight": [], "defines": [],
                "sources": [{"asset_id": self.asset_id, "page": 2,
                             "quote": "a single rotation restores the balance of an AVL tree"}]}
        return JsonResult(data, None, json.dumps(data), 1, 1, "fake")


def test_a_lesson_started_in_a_course_quotes_and_cites_its_material(client):
    course = _course(client)
    book = _textbook("Weiss - Data Structures.pdf")
    client.post(f"/courses/{course}/sources", json={"asset_id": book})
    model = Model(book)
    made = lessons.create("AVL rotations", depth="beginner", style="clean", background=False,
                          call=model, course_id=course)
    assert made["status"] == "ready" and made["reason"] is None  # every citation passed
    assert ROTATION in _flat(model.users[0]) and "Weiss - Data Structures.pdf" in model.users[0]
    lesson = made["lesson"]
    cited = [s for b in lesson["beats"] for s in b["beat"]["sources"]]
    assert cited and all((s["asset_id"], s["page"]) == (book, 2) for s in cited)
    [page] = [m for m in lesson["material"] if m["page"] == 2]
    assert (page["asset_id"], page["name"], page["unit"]) == (book, "Weiss - Data Structures.pdf", "page")


def test_a_lesson_given_pages_has_room_for_the_longer_outline_they_lead_to(client):
    # Measured on Gemma 4: with the textbook page a hash-table outline ran past
    # 900 tokens and was cut off mid-JSON; without it, a third of that.
    limits = generate.Limits()
    assert limits.outline_tokens_with_sources > limits.outline_tokens
    with_pages, without = _course(client), _course(client, "No material yet")
    book = _textbook()
    client.post(f"/courses/{with_pages}/sources", json={"asset_id": book})
    for course, tokens in ((with_pages, limits.outline_tokens_with_sources), (without, limits.outline_tokens)):
        model = Model(book)
        lessons.create("AVL rotations", depth="beginner", style="clean", background=False, call=model,
                       course_id=course)
        assert model.outline_tokens == [tokens]


def test_a_lesson_outside_a_course_has_no_material(client):
    made = client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()
    assert not made["lesson"].get("material")


def test_a_document_a_course_uses_stays_in_the_library(client):
    course = _course(client)
    book = _textbook()
    client.post(f"/courses/{course}/sources", json={"asset_id": book})
    assert assets.delete(book) is False
    client.delete(f"/courses/{course}/sources/{book}")
    assert assets.delete(book) is True


def test_deleting_a_course_lets_its_material_go(client):
    course = _course(client)
    book = _textbook()
    client.post(f"/courses/{course}/sources", json={"asset_id": book})
    client.delete(f"/courses/{course}")
    assert client.get(f"/courses/{course}/sources").status_code == 404
    assert assets.delete(book) is True


def test_a_quote_with_straight_quotes_matches_a_page_with_curly_ones():
    plan = {"title": "t", "level": "detailed", "concepts": [], "engine": None,
            "beats": [{"steps": None, "say": "x", "draw": [], "connect": [], "highlight": [],
                       "predict": None, "defines": [],
                       "sources": [{"asset_id": "a", "page": 1, "quote": "the tree's \"balance\" - restored"}]}]}
    page = "Now the tree’s “balance” – restored, at last."
    report = validate.validate(plan, page_text=lambda a, p: page if (a, p) == ("a", 1) else None)
    assert not [f for f in report.findings if f.rule == "citation"]
