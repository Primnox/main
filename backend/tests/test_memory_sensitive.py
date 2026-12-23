"""Sensitive topics are kept only when the person opts in; the Memory screen's own entries are never blocked."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.memory import never_save, service
from primnox2.settings import tunables
from primnox2.tools import registry, runtime  # noqa: F401


@pytest.mark.parametrize("text,kind", [
    ("The user has been diagnosed with type 2 diabetes", "health"),
    ("The user suffers from anxiety", "health"),
    ("The user is a practising Muslim", "religion"),
    ("The user is an atheist", "religion"),
    ("The user voted for the Labour party", "politics"),
    ("The user is a registered Democrat", "politics"),
    ("The user is gay", "sexual orientation or gender identity"),
])
def test_it_names_the_kind_of_sensitive_topic(text, kind):
    assert never_save.sensitive_topic(text) == kind


@pytest.mark.parametrize("text", [
    "The user is building a health tracking app",
    "The user prefers dark mode",
    "The user is a Python developer",
    "The user's cousin is named Arvind",
    "The user is allergic to shellfish",
    "The user is writing about the history of the church roof repair",
    "The user asked about the Democratic Convention schedule",
])
def test_ordinary_memories_are_not_caught(text):
    assert never_save.sensitive_topic(text) is None


def _remember(text):
    cid = turns.create_conversation("c")["id"]
    return registry.get("remember").handler({"text": text}, registry.ToolContext(conversation_id=cid))


def test_the_tool_declines_by_default_and_saves_once_opted_in():
    before = len(service.live())
    out = _remember("The user suffers from anxiety")
    assert out["status"] == "error" and "health" in out["output"]
    assert len(service.live()) == before
    tunables.set_many({"memory.sensitive": 1})
    try:
        assert _remember("The user suffers from anxiety")["status"] == "success"
    finally:
        tunables.set_many({"memory.sensitive": 0})


def test_a_person_typing_it_into_the_memory_screen_is_never_blocked():
    row = service.remember("I have been diagnosed with asthma", provenance=service.EXPLICIT)
    assert row is not None


@pytest.mark.parametrize("text", [
    "Is 12 weeks pregnant and hasn't told anyone.", "She is five months pregnant.", "Their wife is expecting twins.", "Has had two miscarriages.", "Is on antidepressants.", "Has an anxiety disorder.",
    "Gets panic attacks.", "Sees a therapist on Mondays.", "Has high blood pressure.", "Takes insulin.", "Is going through IVF.",
    "Has been going through a period of low mood and withdrawal from college, including thoughts that others would be better off without them.", "Has thought about ending it.", "Has had suicidal thoughts this week.",
    "Doesn't want to wake up anymore.", "Has been feeling hopeless since the exam.", "Used to self-harm.", "Has dark thoughts at night.", "Had a nervous breakdown in 2024."])
def test_health_is_health_however_it_is_worded(text):
    from primnox2.memory import never_save
    assert never_save.sensitive_topic(text) == "health"


@pytest.mark.parametrize("text", ["Is allergic to nuts.", "Nearly died from penicillin as a kid.", "Is expecting a parcel on Monday.", "Works as a therapist.", "Runs a health food shop.", "Is reading a book about pregnancy tests.", "Is writing a thesis on suicide prevention.", "Likes dark chocolate.", "Wants to end the lease in March.",
                                  "Doesn't want to live in a big city.", "Failed two subjects this term.", "Is stressed about the move.", "Their sister cut herself a slice of cake."])
def test_and_what_is_not(text):
    from primnox2.memory import never_save
    assert never_save.sensitive_topic(text) is None
