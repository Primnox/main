"""A plain request to remember, remind or add to a list is not answered by
saying it was done. Measured on the relay: "remember my moms bday is march 3"
got "Noted: …" with `remember` offered and never called, and a new chat knew
nothing; "remind me to call the dentist tmrw at 10" got "I can't set that
reminder" with calendar_add offered."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.tools import runtime as _tools  # noqa: F401 — registers the built-in tools

from conftest import run_turn, wait_for_turn


@pytest.mark.parametrize("text,tool", [
    ("remember my moms bday is march 3", "remember"),
    ("pls remember i hate cilantro", "remember"),
    ("can u remember my locker code is 4412", "remember"),
    ("dont forget my sister is called Ana", "remember"),
    ("remember this for future chats: I work nights", "remember"),
    ("remind me to call the dentist tmrw at 10", "calendar_add"),
    ("set a reminder for my meds at 9pm", "calendar_add"),
    ("put it on my calendar for friday", "calendar_add"),
    ("add milk eggs n bread to my shopping list", "create_workspace"),
    ("start a note for my trip ideas", "create_workspace"),
    ("make me a csv of the 10 biggest countries by area", "artifact_create"),
    ("generate an excel csv for a house pricing dataset", "artifact_create"),
    ("make an excel sheet of my expenses", "artifact_create"),
    ("give me a spreadsheet of my workouts", "artifact_create"),
    ("can u turn this into a pdf", "run_python"),
    ("export it as a word document", "run_python"),
])
def test_a_plain_request_with_no_tool_is_challenged(text, tool):
    assert scheduler._unmet_request(text, "Noted.", incognito=False, saved_memory=False,
                                    changed_agenda=False, changed_document=False) == tool


@pytest.mark.parametrize("text", [
    "do you remember what we talked about yesterday",
    "i cant remember the name of that movie with the dog",
    "remember when we fixed the printer? how did we do it",
    "what should i add to a grocery list for tacos",
    "whats a good reminder app",
    "how do i make a csv in excel",
    "whats the difference between xlsx and csv",
    "can you remind me what the capital of australia is",
    "remind me how long division works",
    "what should i add to my grocery list for tacos",
    "make me a list of 10 movie ideas for date night",
    "give me a spreadsheet formula to sum column B",
    "turn off excel autosave",
    "summarize this email:\nHi team,\nRemember the meeting moved to 3pm.\nThanks",
])
def test_questions_that_mention_these_words_are_left_alone(text):
    assert scheduler._unmet_request(text, "Here you go.", incognito=False, saved_memory=False,
                                    changed_agenda=False, changed_document=False) is None


def test_a_sheet_answers_a_request_for_a_csv_or_excel_file():
    """A sheet downloads as .xlsx or .csv: "generate an excel csv for a house
    pricing dataset" got an HTML page that generated the rows (2026-12-20)."""
    ask = "generate an excel csv for a house pricing dataset"
    common = dict(incognito=False, saved_memory=False, changed_agenda=False)
    # An HTML page is a document, but not the file asked for.
    assert scheduler._unmet_request(ask, "Here it is.", changed_document=True, **common) == "artifact_create"
    assert scheduler._unmet_request(ask, "Here it is.", changed_document=True, made_sheet=True, **common) is None
    # A .csv written with Python is a fair answer as well.
    assert scheduler._unmet_request(ask, "Saved.", changed_document=False, made_file=True, **common) is None
    # A sheet is not a PDF.
    assert scheduler._unmet_request("turn this into a pdf", "Done.", changed_document=True, made_sheet=True,
                                    **common) == "run_python"


def test_asking_back_is_a_fair_answer():
    assert scheduler._unmet_request("remind me to call the dentist", "What time should I set it for?",
                                    incognito=False, saved_memory=False, changed_agenda=False,
                                    changed_document=False) is None


def test_incognito_is_never_challenged():
    assert scheduler._unmet_request("remember my moms bday is march 3", "Noted.", incognito=True,
                                    saved_memory=False, changed_agenda=False, changed_document=False) is None


def test_done_is_not_challenged():
    assert scheduler._unmet_request("remember my moms bday is march 3", "Saved.", incognito=False,
                                    saved_memory=True, changed_agenda=False, changed_document=False) is None


def test_a_noted_reply_gets_one_nudge_then_the_tool_runs(conversation, monkeypatch):
    sent: list[list[dict]] = []
    replies = iter(["Noted: your mom's birthday is March 3.",
                    '<tool name="remember">{"text": "Mom\'s birthday is March 3."}</tool>',
                    "Saved: your mom's birthday is March 3."])

    def fake_stream(messages, **_):
        sent.append([dict(m) for m in messages])
        yield next(replies)

    monkeypatch.setattr(gateway, "stream_completion", fake_stream)
    tid = run_turn(conversation, "remember my moms bday is march 3")
    assert wait_for_turn(tid) == "completed"
    assert len(sent) == 3
    nudge = sent[1][-1]["content"]
    assert nudge.startswith("[check] This reads like something to keep or do, and `remember` does it")
    assert "remember my moms bday is march 3" in nudge
    assert "did not see your reply above" in nudge
    row = next(t for t in turns.get_history(conversation) if t["turn_id"] == tid)
    assert (row.get("assistant_message") or {}).get("text") == "Saved: your mom's birthday is March 3."
