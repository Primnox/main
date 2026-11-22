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


# Measured 2026-11-21 (scenario CUA-009): the desktop tools were hidden and the
# model said it could not use Nimbus.
def test_browser_requests_keep_the_desktop_tools():
    from primnox2.cognition.tool_domain import wants_desktop
    for text in ("In Nimbus use find-in-page to count occurrences of the word 'domain' on example.com.",
                 "reload the page in firefox", "draft it in gmail", "go to the address bar",
                 "In Arc search for Ada Lovelace"):
        assert wants_desktop(text), text


def test_a_single_word_of_a_window_title_names_it():
    from primnox2.cognition.tool_domain import names_open_window
    titles = [("Example Domain — Primnox's Nimbus", "firefox.exe")]
    assert names_open_window("count the links in nimbus", titles)


def test_plain_questions_still_do_not_want_the_desktop():
    from primnox2.cognition.tool_domain import wants_desktop
    for text in ("What is the capital of France?", "write me a poem about rain",
                 "explain recursion simply"):
        assert not wants_desktop(text), text


def test_questions_about_running_programs_want_the_desktop():
    """Measured 2026-11-21 (GEN-189523498-014): no match, sandboxed tasklist
    hung 300 s twice instead of list_windows."""
    from primnox2.cognition.tool_domain import wants_desktop
    for text in ("Which programs are running in windows right now?",
                 "list my open apps", "what windows do I have open"):
        assert wants_desktop(text), text
