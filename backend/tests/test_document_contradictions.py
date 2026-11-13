"""Facts that disagree across uploaded documents (launch-video gap 6).

Until this, the only disagreement Primnox looked for was a chat against a
stored memory; two files with different budgets for the same project sat side
by side, and whichever was retrieved first was believed.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.knowledge import contradictions, facts
from primnox2.storage import db

PLAN = ("Atlas project plan.\n\nThe budget for Atlas is $50,000. Atlas launches with 12 engineers. "
        "Atlas supports SSO through Okta. In 2023 revenue was $5M. The owner of Atlas is Priya. "
        "The deadline for Atlas is March 3. Revenue grew 12% in Q3.")
UPDATE = ("Board update. The budget for Atlas is $75,000. Atlas launches with 15 engineers. "
          "Atlas does not support SSO through Okta. In 2024 revenue was $6M. "
          "The owner of Atlas is Priya Raman. The deadline for Atlas is April 10. Revenue grew 9% in Q4.")


def _doc(i: str, name: str, text: str) -> dict:
    return {"id": i, "original_name": name, "extracted_text": text}


def test_three_kinds_of_disagreement_between_two_files():
    found = contradictions.find([_doc("a", "Atlas plan.docx", PLAN), _doc("b", "Board update.pdf", UPDATE)])
    pairs = {(c.kind, c.a.text, c.b.text) for c in found}
    assert pairs == {
        ("value", "The budget for Atlas is $50,000.", "The budget for Atlas is $75,000."),
        ("value", "The deadline for Atlas is March 3.", "The deadline for Atlas is April 10."),
        ("number", "Atlas launches with 12 engineers.", "Atlas launches with 15 engineers."),
        ("negation", "Atlas supports SSO through Okta.", "Atlas does not support SSO through Okta."),
    }
    assert {c.a.name for c in found} == {"Atlas plan.docx"} and {c.b.name for c in found} == {"Board update.pdf"}


@pytest.mark.parametrize("a, b", [
    ("In 2023 revenue was $5M.", "In 2024 revenue was $6M."),          # a different year, not a clash
    ("Revenue grew 12% in Q3.", "Revenue grew 9% in Q4."),               # a different quarter
    ("The owner of Atlas is Priya.", "The owner of Atlas is Priya Raman."),  # the same, said more fully
    ("The budget for Atlas is $50,000.", "The budget for Atlas is $50,000."),
    ("The budget for Atlas is $50,000.", "The budget for Orion is $75,000."),
])
def test_what_only_looks_like_a_disagreement_is_left_alone(a, b):
    assert contradictions.find([_doc("a", "one.txt", a), _doc("b", "two.txt", b)]) == []


def test_a_file_that_revises_itself_is_not_contradicting_anything():
    text = "The budget for Atlas is $50,000. Later: the budget for Atlas is $75,000."
    assert contradictions.find([_doc("a", "plan.txt", text)]) == []


@pytest.fixture
def uploaded():
    """Two uploaded, extracted documents, as ingestion leaves them."""
    from primnox2.assets import service as assets
    made = []
    for name, text in (("Atlas plan.txt", PLAN), ("Board update.txt", UPDATE)):
        asset = assets.ingest_bytes(text.encode(), name)
        with db.tx() as c:
            c.execute("UPDATE assets SET status='ready', extracted_text=? WHERE id=?", (text, asset["id"]))
        made.append(asset["id"])
    yield made
    with db.tx() as c:
        c.executemany("DELETE FROM assets WHERE id=?", [(i,) for i in made])


def test_the_route_reports_them_across_uploaded_documents(uploaded):
    body = TestClient(app).get("/knowledge/contradictions").json()
    mine = [c for c in body["contradictions"] if c["a"]["asset_id"] in uploaded]
    assert {c["kind"] for c in mine} == {"value", "number", "negation"}
    budget = next(c for c in mine if "budget" in c["a"]["text"])
    assert budget["a"]["name"] == "Atlas plan.txt" and budget["b"]["name"] == "Board update.txt"


def test_the_graph_draws_each_as_a_contradiction_between_the_two_files(uploaded):
    graph = facts.build()
    marks = [n for n in graph["nodes"] if n["file_type"] == "contradiction"]
    assert any(n["label"].startswith("Contradiction: the budget of Atlas") for n in marks)
    budget = next(n for n in marks if "budget" in n["label"])
    linked = {e["source"] for e in graph["edges"] if e["target"] == budget["id"] and e["relation"] == "contradicts"}
    assert linked == {"doc:Atlas plan.txt", "doc:Board update.txt"}
