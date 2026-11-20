"""The shared MiniLM encoder: warmed at startup, and a failed load is not forever.

Memory search (memory/embeddings.py) and the tool shortlist both use it.
Found while checking a relay run, 2026-11-20: nothing warmed it at startup
(warm()'s docstring said startup called it; nothing did), and one failed load
set `_failed` for the life of the process with nothing logged, so memory
search stayed on word matching until restart without saying so.

(Chat sends the full tool catalogue on purpose — scheduler.py explains the
measurement — so this is about memory search, not the chat's tool list.)

These tests replace the real model with a stand-in, so they need no torch.
"""
from __future__ import annotations

import logging

import pytest

from primnox2.tools import retrieval


@pytest.fixture
def fresh(monkeypatch):
    for name, value in (("_encoder", None), ("_loading", False), ("_failed", False), ("_failed_at", None)):
        monkeypatch.setattr(retrieval, name, value)
    monkeypatch.setattr(retrieval, "_done", retrieval.threading.Event())
    clock = {"now": 1000.0}
    monkeypatch.setattr(retrieval, "_now", lambda: clock["now"])
    return clock


def _load_and_wait():
    retrieval._done.clear()
    retrieval._load()
    retrieval._done.wait(5)


def test_a_failed_load_is_logged_and_not_retried_every_turn(fresh, monkeypatch, caplog):
    calls = []

    def broken():
        calls.append(1)
        raise OSError("couldn't reach the model host")

    monkeypatch.setattr(retrieval, "_build_encoder", broken)
    with caplog.at_level(logging.WARNING, logger="primnox2.tools.retrieval"):
        _load_and_wait()
    assert retrieval._encoder is None and len(calls) == 1
    assert "couldn't reach the model host" in caplog.text
    retrieval._load()                   # the next turn, straight after
    assert len(calls) == 1
    assert retrieval.candidates("compute 2**20") is None    # unnarrowed, not an error


def test_a_failed_load_is_retried_after_the_backoff(fresh, monkeypatch):
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError("transient")
        return lambda texts: [[0.0] for _ in texts]

    monkeypatch.setattr(retrieval, "_build_encoder", flaky)
    _load_and_wait()
    assert retrieval._encoder is None
    fresh["now"] += retrieval.RETRY_S + 1
    _load_and_wait()
    assert len(attempts) == 2 and retrieval._encoder is not None


def test_startup_warms_the_shortlist(monkeypatch):
    from primnox2 import app as app_module
    called = []
    monkeypatch.setattr(retrieval, "warm", lambda: called.append(1))
    monkeypatch.setattr(app_module, "_retrieval_warm_started", False)
    monkeypatch.delenv("PRIMNOX2_TOOL_RETRIEVAL_WARM", raising=False)
    app_module._spawn_retrieval_warm_once()
    app_module._spawn_retrieval_warm_once()          # once per process
    assert called == [1]


def test_startup_warm_can_be_switched_off(monkeypatch):
    from primnox2 import app as app_module
    called = []
    monkeypatch.setattr(retrieval, "warm", lambda: called.append(1))
    monkeypatch.setattr(app_module, "_retrieval_warm_started", False)
    monkeypatch.setenv("PRIMNOX2_TOOL_RETRIEVAL_WARM", "0")
    app_module._spawn_retrieval_warm_once()
    assert called == []
