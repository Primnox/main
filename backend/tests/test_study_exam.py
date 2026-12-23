"""Practice exams: questions from a course's own pages, taken in one go and
marked at the end with the page to read again (study/exam.py)."""
from __future__ import annotations

import json
import re
import threading

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.models.oneshot import JsonResult
from primnox2.study import checks, course_map, courses, exam, lessons, material, outline, review, routes
from test_study_checks import verdicts
from test_study_course_map import _add, _pdf

try:
    from conftest import wait_until
except ImportError:  # pragma: no cover - conftest is always on sys.path in this suite
    from tests.conftest import wait_until

# topic: what its page says, and a question on it.
FACTS = {
    "Photosynthesis": ("Plants store the energy of sunlight as glucose, which they build from water and carbon dioxide.",
                       "What do plants store sunlight's energy as?", "glucose", ["starch and salt", "oxygen", "chlorophyll"]),
    "Respiration": ("Cells release energy by breaking glucose down with oxygen inside the mitochondria.",
                    "Where do cells break glucose down with oxygen?", "inside the mitochondria", ["inside the nucleus", "in the cell wall", "in the vacuole"]),
    "Osmosis": ("Water moves through a membrane towards the side where more is dissolved until both sides are even.",
                "Which way does water move through a membrane?", "towards the side where more is dissolved",
                ["away from any salt at all", "always downwards", "it never moves"]),
    "Mitosis": ("A cell copies its chromosomes and then splits, so both daughters carry the same genes as the parent.",
                "What do the daughters of a splitting cell carry?", "the same genes as the parent",
                ["half of the genes each", "no genes at all", "twice as many genes"]),
}


def _page(topic: str) -> list[str]:
    return [topic, FACTS[topic][0], "Every sentence on this page is here to be read by a student."]


class Model:
    """Writes the right question for whatever page it is shown, and answers it
    blind. `bad` topics get one whose proof isn't on the page; `unsure` ones
    are answered with two letters."""

    def __init__(self, *, bad=(), unsure=(), silent_after: int = 99):
        self.bad, self.unsure, self.silent_after = set(bad), set(unsure), silent_after
        self.topics: list[str] = []
        self.gate: threading.Event | None = None

    def __call__(self, messages, schema, **_kw):
        text = messages[-1]["content"]
        if schema is checks.SOLVE_SCHEMA:
            marks = []
            for part in re.split(r"\n\nQuestion (?=\d)", text)[1:]:
                n, question = re.match(r"(\d+): (.*)", part).groups()
                topic, answer = next((t, f[2]) for t, f in FACTS.items() if f[1] == question)
                right = [line[0] for line in part.splitlines()[1:] if line[3:].lower() == answer.lower()]
                marks.append(verdicts(int(n), part, right + (["A", "B", "C"] if topic in self.unsure else [])))
            return JsonResult({"questions": marks}, None, "", 1, 0)
        assert schema is exam.SCHEMA
        topic = re.match(r"Topic: (\w+)", text)[1]
        if len(self.topics) >= self.silent_after:
            return JsonResult(None, "Ollama isn't running.", "", 1, 0, None, "error")
        if self.gate and self.topics:
            self.gate.wait(10)
        self.topics.append(topic)
        said, question, answer, wrong = FACTS[topic]
        page = int(re.search(rf"Page (\d+):\n{topic}", text)[1])
        return JsonResult({"questions": [{"page": page, "question": question, "answer": answer, "wrong": wrong,
                                          "quote": "Nothing here says so at all" if topic in self.bad else said}]}, None, "", 1, 0)


@pytest.fixture
def biology():
    """A course with one lecture: four topics, each a page and its exercises."""
    course = courses.create("Biology")
    marks = [(t, 0, 2 * n + 1) for n, t in enumerate(FACTS)]
    pages = [page for t in FACTS for page in (_page(t), ["Exercises", f"Explain {t.lower()} to a friend, then write down what they asked you."])]
    _add(course, "lecture.pdf", _pdf(pages, marks))
    wait_until(lambda: course_map.view(course["id"])["reading"] == 0, what="the course map")
    return course["id"]


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def _stored(exam_id: str) -> list[dict]:
    return json.loads(exam._row(exam_id)["questions_json"])


def test_a_question_for_each_topic_in_the_order_of_the_course(biology):
    made = exam.create(biology, questions=5, scope="all", background=False, call=Model())
    assert made["status"] == "ready" and made["total"] == 4 and made["minutes"] == 6
    assert [q["title"] for q in _stored(made["id"])] == list(FACTS)
    assert "4 of the 5 questions" in made["reason"]


def test_nothing_about_the_answers_is_told_before_the_end(biology):
    made = exam.create(biology, questions=5, scope="all", background=False, call=Model())
    assert all(set(q) == {"kind", "question", "choices", "frame"} for q in made["questions"])
    assert made["right"] is None
    picked = exam.answer(made["id"], 0, 1, seconds=30)
    assert picked == {"answered": 1, "total": 4}


def test_it_is_marked_with_the_page_that_says_so(biology):
    made = exam.create(biology, questions=5, scope="all", background=False, call=Model())
    right = [q["answer"] for q in _stored(made["id"])]
    exam.answer(made["id"], 0, right[0])
    exam.answer(made["id"], 1, right[1])
    exam.answer(made["id"], 1, (right[1] + 1) % 3, seconds=80)
    exam.answer(made["id"], 2, right[2], seconds=50)
    exam.answer(made["id"], 2, None)
    done = exam.finish(made["id"], seconds=90)
    assert (done["status"], done["right"], done["answered"], done["seconds"]) == ("finished", 1, 2, 90)
    q = done["questions"][1]
    assert q["title"] == "Respiration" and q["where"] | {"asset_id": ""} == {
        "asset_id": "", "name": "lecture.pdf", "unit": "page", "page": 3}
    assert "mitochondria" in q["why"] and q["choices"][q["answer"]] == "Inside the mitochondria"
    with pytest.raises(exam.ExamError, match="finished"):
        exam.answer(made["id"], 0, 0)
    missed = {t["title"] for t in course_map.view(biology)["topics"] if t["exam_missed"]}
    assert missed == {"Respiration", "Osmosis", "Mitosis"}


def test_a_question_that_fails_its_checks_isnt_asked(biology):
    made = exam.create(biology, questions=5, scope="all", background=False, call=Model(bad=["Osmosis"], unsure=["Mitosis"]))
    assert [q["title"] for q in _stored(made["id"])] == ["Photosynthesis", "Respiration"]


def test_none_that_pass_is_said_plainly(biology):
    made = exam.create(biology, questions=5, scope="all", background=False, call=Model(bad=FACTS))
    assert made["status"] == "failed" and "checks" in made["reason"]


def test_a_model_that_is_gone_is_asked_twice_and_no_more(biology):
    call = Model(silent_after=1)
    made = exam.create(biology, questions=5, scope="all", background=False, call=call)
    assert made["status"] == "ready" and made["total"] == 1 and "Ollama isn't running." in made["reason"]


def test_the_next_exam_asks_something_else(biology):
    first = exam.create(biology, questions=5, scope="all", background=False, call=Model())
    again = exam.create(biology, questions=5, scope="all", background=False, call=Model())
    assert first["total"] == 4 and again["status"] == "failed", "this model knows one question a topic"


def test_more_topics_than_questions_covers_the_whole_course():
    topics = [exam.Topic(str(i), str(i), "", str(i), None, True) for i in range(40)]
    import random
    for seed in range(20):
        first = [int(t.key) for t in exam._chosen(topics, 10, random.Random(seed))]
        assert [n // 4 for n in first[:10]] == list(range(10)) and sorted(first) == list(range(40))


def test_only_what_was_covered_unless_asked_for_all(biology):
    with pytest.raises(exam.ExamError, match="nothing to ask about yet"):
        exam.create(biology, scope="covered", background=False, call=Model())
    keys = {t["title"]: t["key"] for t in course_map.view(biology)["topics"]}
    course_map.mark(biology, [keys["Osmosis"]], "known")
    course_map.mark(biology, [keys["Mitosis"]], "skipped")
    assert exam.overview(biology) | {"exams": 0} == {"covered": 1, "all": 3, "lengths": [5, 10, 20, 30], "minutes_each": 1.5, "exams": 0}
    call = Model()
    made = exam.create(biology, questions=5, scope="covered", background=False, call=call)
    assert [q["title"] for q in _stored(made["id"])] == ["Osmosis"] and set(call.topics) == {"Osmosis"}


def test_a_topic_primnox_can_compute_needs_no_model():
    course = courses.create("Structures")
    made = lessons.create("binary search", quick=True, background=False, course_id=course["id"])
    lessons.set_step(made["id"], made["beats"] - 1)
    gone = Model(silent_after=0)
    out = exam.create(course["id"], questions=5, background=False, call=gone)
    kinds = [q["kind"] for q in _stored(out["id"])]
    assert kinds == ["computed"] * 5 and gone.topics == [] and out["questions"][0]["frame"]
    assert len({json.dumps(q["frame"]) for q in out["questions"]}) == len(kinds), "each a new example"


def test_it_can_be_started_before_it_is_whole(biology, client):
    call = Model()
    call.gate = threading.Event()
    made = exam.create(biology, questions=5, scope="all", call=call)
    path = f"/exams/{made['id']}"
    wait_until(lambda: client.get(path).json()["total"] == 1, what="the first question")
    early = client.post(f"{path}/answers", json={"question": 0, "choice": 0})
    assert early.status_code == 400 and "isn't written yet" in early.json()["detail"]
    begun = client.post(f"{path}/start").json()
    assert (begun["status"], begun["total"], begun["planned"], begun["reason"]) == ("ready", 1, 5, None)
    call.gate.set()
    wait_until(lambda: made["id"] not in exam._running, what="the writer to stop")
    after = client.get(path).json()
    assert after["total"] == 1 and after["status"] == "ready", "nothing moves under the student"


def test_one_the_app_was_closed_on_keeps_its_questions(biology):
    made = exam.create(biology, questions=5, scope="all", background=False, call=Model())
    exam._update(made["id"], status="writing", reason=None)
    back = exam.get(made["id"])
    assert back["status"] == "ready" and "Primnox closed" in back["reason"]
    exam._update(made["id"], status="writing", questions_json="[]")
    assert exam.get(made["id"])["status"] == "failed"


def test_what_was_missed_on_a_finished_lesson_comes_back_in_review(biology, monkeypatch):
    from test_study_checks import whole_model
    made = lessons.create("Photosynthesis", background=False, course_id=biology, call=whole_model())
    lessons.set_step(made["id"], made["beats"] - 1)
    monkeypatch.setattr(review.recall.oneshot, "complete_json_any", lambda *_a, **_k: JsonResult(None, "gone", "", 1, 0, None, "error"))
    review.catch_up(background=False)
    before = {c.id for c in review._cards()}
    taken = exam.create(biology, questions=5, scope="all", background=False, call=Model())
    exam.finish(taken["id"])
    new = [c for c in review._cards() if c.id not in before]
    assert [json.loads(c.row["question_json"])["question"] for c in new] == [FACTS["Photosynthesis"][1]], "the rest has no lesson yet"
    shown = review.reveal(new[0].id, "glucose")
    assert shown["matches"] and "sunlight as glucose" in shown["why"]
    # Going through its lesson again takes the topic off the list.
    topic = lambda: next(t for t in course_map.view(biology)["topics"] if t["title"] == "Photosynthesis")  # noqa: E731
    assert topic()["exam_missed"]
    lessons._update(made["id"], current_step=made["beats"] - 1)
    exam._update(taken["id"], finished_at=1)
    assert not topic()["exam_missed"]


def test_over_http(biology, client):
    seen = client.get(f"/courses/{biology}/exams").json()
    assert seen["all"] == 4 and seen["exams"] == []
    bad = client.post(f"/courses/{biology}/exams", json={"questions": 7, "scope": "all"})
    assert bad.status_code == 400 and bad.json()["detail"] == "An exam has 5, 10, 20 or 30 questions."
    assert client.post("/courses/none/exams", json={}).status_code == 404
    made = exam.create(biology, questions=5, scope="all", background=False, call=Model())
    assert client.post(f"/exams/{made['id']}/answers", json={"question": 9, "choice": 0}).status_code == 400
    assert client.post(f"/exams/{made['id']}/finish", json={"seconds": 12}).json()["right"] == 0
    assert client.get(f"/courses/{biology}/exams").json()["exams"][0]["status"] == "finished"
    assert client.delete(f"/exams/{made['id']}").json() == {"deleted": True}
    gone = client.get(f"/exams/{made['id']}")
    assert gone.status_code == 404 and gone.json()["detail"] == "That practice exam doesn't exist any more."


def test_a_deleted_course_takes_its_exams(biology):
    made = exam.create(biology, questions=5, scope="all", background=False, call=Model())
    courses.delete(biology)
    assert exam.get(made["id"]) is None


@pytest.mark.parametrize("text, asked", [
    ("What does the figure show about trees?", False), ("What is Theorem 3 for?", False),
    ("Why does a balanced tree stay shallow?", True), ("What is a table used for in hashing?", True)])
def test_a_question_makes_sense_by_itself(text, asked):
    assert (exam._POINTS.search(text) is None) == asked


def test_a_models_latex_is_read_and_shown_as_plain_text():
    page = {3: "O(f(n)) denotes a set of functions, so the running time of an operation can be written with it."}
    raw = {"step": 3, "question": "What does $O(f(n))$ denote?", "answer": "a set of functions",
           "quote": "$O(f(n))$ denotes a set of functions", "wrong": ["$x^2$ and nothing else", "one exact running time"]}
    item = checks.recall._checked(raw, page)
    assert item.question == "What does O(f(n)) denote?"
    assert "X² and nothing else" in checks.with_choices(item, raw, page[3])["choices"]


def test_pages_of_exercises_and_formulas_arent_asked_about():
    assert not exam._is_prose("1.4 Exercises\nProve that every tree with n nodes has n minus one edges in it always.")
    assert not exam._is_prose("a b c d 1 2 3 4 5 6 7 8 = + - * / ( ) [ ] { }")
    assert exam._is_prose("Every node in a balanced tree has two subtrees whose heights differ by one at most.")
