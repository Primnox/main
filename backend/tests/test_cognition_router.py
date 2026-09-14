"""Cognition: the Router — which domains a turn's retrieval may touch."""
from __future__ import annotations

from primnox2.cognition.router import route


def test_user_memory_and_conversation_are_always_in_scope():
    decision = route("what's the weather like")
    assert {"user_memory", "conversation"} <= decision.domains


def test_session_context_is_always_in_scope():
    """Same reasoning as user_memory/conversation: session context is, by
    construction, already scoped to this one conversation, so it has none
    of the "pulls in content from outside" failure mode corpus does."""
    decision = route("what's the weather like")
    assert "session" in decision.domains


def test_the_exact_reported_bug_does_not_open_corpus_on_the_word_files_alone():
    """"files" was the exact word that seeded 48 nodes of Primnox's own
    source into an unrelated conversation. It is not, on its own, a code
    signal — it is an ordinary word about the user's own documents."""
    decision = route("read these files for me")
    assert "corpus" not in decision.domains


def test_a_snake_case_identifier_opens_corpus():
    decision = route("what does update_workspace do")
    assert "corpus" in decision.domains
    assert "update_workspace" in decision.reason or "identifier" in decision.reason


def test_a_call_shape_opens_corpus():
    decision = route("what does render_slide_json() return")
    assert "corpus" in decision.domains


def test_a_file_extension_opens_corpus():
    decision = route("what's in gateway.py")
    assert "corpus" in decision.domains


def test_an_inline_code_span_opens_corpus():
    decision = route("what does `_retrieve` do")
    assert "corpus" in decision.domains


def test_a_code_vocabulary_term_opens_corpus():
    decision = route("I think there's a bug somewhere")
    assert "corpus" in decision.domains


def test_ordinary_conversation_leaves_corpus_closed():
    for text in [
        "hi",
        "what's my favorite ice cream flavor again",
        "remember that my dog's name is Biscuit",
        "can you help me plan my day",
    ]:
        decision = route(text)
        assert "corpus" not in decision.domains, f"{text!r} should not have opened corpus"
