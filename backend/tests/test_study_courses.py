"""Study courses: lessons grouped under a course, and the course's subject
reaching the model that plans a lesson started inside it."""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.models.oneshot import JsonResult
from primnox2.study import lessons, plan_schema, routes

OUTLINE = {"title": "Sets", "concepts": [],
           "engine": {"name": "diagram", "params": {},
                      "ops": [{"op": "add", "args": {"id": "a", "label": "Set A"}},
                              {"op": "add", "args": {"id": "b", "label": "Set B"}},
                              {"op": "connect", "args": {"from": "a", "to": "b", "label": "subset of"}}]},
           "beat_goals": []}


class Model:
    def __init__(self):
        self.systems: list[str] = []
        self.users: list[str] = []

    def __call__(self, messages, schema, **kw):
        self.systems.append(messages[0]["content"])
        self.users.append(messages[-1]["content"])
        if schema is plan_schema.OUTLINE_SCHEMA:
            return JsonResult(OUTLINE, None, json.dumps(OUTLINE), 1, 1, "fake")
        data = {"say": "Here is the next part.", "draw": [], "connect": [], "highlight": [],
                "sources": [], "defines": []}
        return JsonResult(data, None, json.dumps(data), 1, 1, "fake")


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_a_course_is_made_listed_edited_and_offers_its_subjects(client):
    made = client.post("/courses", json={"name": "Discrete maths", "code": "MA 204", "subject": "maths",
                                         "exam_at": 1793000000000}).json()
    assert (made["code"], made["subject_label"]) == ("MA 204", "Maths")
    out = client.get("/courses").json()
    assert any(c["id"] == made["id"] for c in out["courses"])
    assert {"key": "maths", "label": "Maths"} in out["subjects"]
    edited = client.post(f"/courses/{made['id']}", json={"name": "Discrete mathematics", "code": "MA 204",
                                                         "subject": "maths", "exam_at": None}).json()
    assert edited["name"] == "Discrete mathematics" and edited["exam_at"] is None


@pytest.mark.parametrize("body, says", [
    ({"name": ""}, "name"),
    ({"name": "x", "subject": "astrology"}, "Subject must be"),
    ({"name": "x", "code": "A" * 20}, "code"),
])
def test_a_bad_course_says_what_to_fix(client, body, says):
    res = client.post("/courses", json=body)
    assert res.status_code == 400 and says in res.json()["detail"]


def test_a_lesson_started_in_a_course_belongs_to_it_and_the_model_hears_the_subject(client):
    course = client.post("/courses", json={"name": "Discrete maths", "code": "MA 204", "subject": "maths"}).json()
    model = Model()
    made = lessons.create("Subsets", depth="beginner", style="clean", background=False, call=model,
                          course_id=course["id"])
    assert made["course_id"] == course["id"]
    # The course is the learner's text, so it rides in the user message, where
    # a cloud call's Privacy Mirror reaches it (study/prompts.py, _brief_block).
    assert "MA 204 Discrete maths, a maths course" in model.users[0]
    assert "MA 204" not in model.systems[0]
    row = next(r for r in client.get("/lessons").json()["lessons"] if r["id"] == made["id"])
    assert row["course_id"] == course["id"]


def test_a_lesson_moves_between_courses_and_out(client):
    a = client.post("/courses", json={"name": "A"}).json()
    b = client.post("/courses", json={"name": "B"}).json()
    lesson = client.post("/lessons", json={"topic": "AVL rotations", "quick": True, "course_id": a["id"]}).json()
    assert lesson["course_id"] == a["id"]
    moved = client.post(f"/lessons/{lesson['id']}/course", json={"course_id": b["id"]}).json()
    assert moved["course_id"] == b["id"]
    out = client.post(f"/lessons/{lesson['id']}/course", json={"course_id": None}).json()
    assert out["course_id"] is None
    assert client.post(f"/lessons/{lesson['id']}/course", json={"course_id": "crs_gone"}).status_code == 400


def test_deleting_a_course_keeps_its_lessons(client):
    course = client.post("/courses", json={"name": "Gone soon"}).json()
    lesson = client.post("/lessons", json={"topic": "binary search", "quick": True,
                                           "course_id": course["id"]}).json()
    assert client.delete(f"/courses/{course['id']}").json() == {"deleted": True}
    assert client.get(f"/lessons/{lesson['id']}").json()["course_id"] is None
    assert all(c["id"] != course["id"] for c in client.get("/courses").json()["courses"])
    assert client.post("/lessons", json={"topic": "binary search", "quick": True,
                                         "course_id": course["id"]}).status_code == 400


def test_a_course_says_how_many_documents_it_holds(client):
    made = client.post("/courses", json={"name": "Counted"}).json()
    assert made["documents"] == 0
