"""A note the user asks for is offered the tool that saves one.

Relay run, 2026-11-19: "make a note of my groceries" was answered with
session_note — task scratch, never shown in Notes — and the reply said
"Noted", so the person assumed it was saved. The retriever's examples and the
two descriptions now steer note requests to create_workspace / update_workspace.

Needs the sentence encoder (torch + transformers + the MiniLM weights); skipped
where it cannot load, as on CI, where the shortlist is off and every tool is shown.
"""
from __future__ import annotations

import time

import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from primnox2.tools import retrieval  # noqa: E402
from primnox2.tools import runtime  # noqa: E402,F401  — registers the tools


@pytest.fixture(scope="module", autouse=True)
def encoder():
    retrieval.warm()
    deadline = time.time() + 120
    while retrieval._encoder is None and time.time() < deadline:
        time.sleep(0.5)
    if retrieval._encoder is None:
        pytest.skip("the retrieval encoder could not load here")


@pytest.mark.parametrize("request_text, first", [
    ("hey can u make a note of my groceries, milk, eggs and bananas", "create_workspace"),
    ("jot down a quick packing list for my weekend trip", "create_workspace"),
    ("add bread to that", "update_workspace"),
    ("take eggs off it", "update_workspace"),
])
def test_note_requests_rank_the_saving_tool_first(request_text, first):
    assert retrieval.candidates(request_text)[0] == first


def test_the_descriptions_send_notes_to_notes():
    from primnox2.tools.registry import get
    assert "Notes" in get("create_workspace").description
    assert "create_workspace" in get("session_note").description
