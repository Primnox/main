"""Cognition: the tool-domain classifier — whether a turn's own words signal
desktop-control intent, independent of whether a control session is live."""
from __future__ import annotations

from primnox2.cognition.tool_domain import wants_desktop


def test_a_plain_chat_message_does_not_want_desktop():
    assert wants_desktop("what's the capital of France?") is False


def test_mentioning_a_window_wants_desktop():
    assert wants_desktop("please click the save button in that window") is True


def test_mentioning_an_application_by_shape_wants_desktop():
    assert wants_desktop("open notepad and type this in") is True


def test_empty_or_missing_text_does_not_want_desktop():
    assert wants_desktop("") is False
    assert wants_desktop(None) is False


def test_a_code_question_with_no_desktop_words_does_not_want_desktop():
    """The two classifiers (this one and cognition/router.py's code signal)
    answer different questions — code-shaped text alone is not a desktop
    signal, the same way "files" alone is not a corpus signal there."""
    assert wants_desktop("what does update_workspace() do?") is False
