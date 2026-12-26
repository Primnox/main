"""What the engine writes about itself (primnox2/logs.py).

Its INFO lines went nowhere: uvicorn sets up only its own loggers (2026-12-26). They are kept now, in a plain file
outside the encrypted database, so what they may say is held here too."""
from __future__ import annotations

import ast
import io
import logging
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from primnox2 import logs
from primnox2.integrations import web

PACKAGE = Path(logs.__file__).parent


@pytest.fixture
def written(monkeypatch):
    """The log as run.py starts it, into a buffer; Primnox's loggers as they were afterwards."""
    own, out = logging.getLogger("primnox2"), io.StringIO()
    before, level = own.handlers[:], own.level
    own.handlers[:] = []
    monkeypatch.setattr(sys, "stderr", out)
    logs.start()
    yield out
    own.handlers[:] = before
    own.setLevel(level)


def test_a_line_at_info_is_kept_with_its_time_and_who_said_it(written):
    logging.getLogger("primnox2.routing.health").info("circuit %s -> closed", "groq")
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \S+ INFO primnox2\.routing\.health: circuit groq -> closed\n", written.getvalue())


def test_started_twice_a_line_is_there_once(written):
    logs.start()
    logging.getLogger("primnox2.account").warning("once")
    assert written.getvalue().count("once") == 1


def test_other_peoples_libraries_stay_as_quiet_as_they_were(written):
    # httpx says each address at INFO, and a search's is the words searched for.
    logging.getLogger("httpx").info("HTTP Request: GET https://example.com/?q=divorce+lawyer")
    logging.getLogger("primnox2.models").debug("too much")
    assert written.getvalue() == ""


def test_a_search_that_fails_is_not_written_with_its_words(written, monkeypatch):
    class Refuses:
        def __init__(self, *a, **k): pass

        def text(self, query, **k):
            raise RuntimeError(f"https://html.example.com/?q={query} timed out")

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=Refuses))
    monkeypatch.setattr(web.store, "get_secret", lambda *a: None)
    with pytest.raises(web.net.IntegrationError):
        web._search_results("divorce lawyer pune", 5)
    assert "failed (RuntimeError)" in written.getvalue()
    assert "divorce" not in written.getvalue()


@pytest.mark.parametrize("logger, line, args", [
    ("uvicorn.access", '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:1", "GET", "/search?q=divorce+lawyer", "1.1", 200)),
    ("uvicorn.error", '%s - "WebSocket %s" [accepted]', ("127.0.0.1:1", "/ws?after=divorce")),
])
def test_what_was_searched_for_is_not_in_the_request_line(logger, line, args, monkeypatch):
    logs.hide_queries()
    logs.hide_queries()
    log, out = logging.getLogger(logger), io.StringIO()
    handler = logging.StreamHandler(out)
    monkeypatch.setattr(log, "level", logging.INFO)
    log.addHandler(handler)
    try:
        log.info(line, *args)
        log.info(line, *(a.split("?")[0] if isinstance(a, str) else a for a in args))
    finally:
        log.removeHandler(handler)
    first, second = out.getvalue().splitlines()
    assert "divorce" not in first and "?…" in first, "which address was asked for is still said"
    assert "?" not in second


def test_a_reply_that_could_not_be_shown_leaves_its_markup_and_no_words():
    said = '<|tool_call|>[TOOL_CALLS] {"name": "remember", "text": "Asha is ill"}\n<think>divorce lawyer</think>```json'
    kept = logs.markup_only(said)
    assert not re.search(r"Asha|ill|divorce|lawyer|remember", kept)
    for shape in ("<|tool_call|", "[TOOL_CALLS]", "<think", "</think", "```json", '{"·": "·"'):
        assert shape in kept


def test_no_info_line_quotes_anything():
    """`%r` is how a line quotes. The name a person gave a model profile is the one thing that may be."""
    quoting = []
    for path in sorted(PACKAGE.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "info"
                    and node.args and isinstance(node.args[0], ast.Constant) and "%r" in str(node.args[0].value)
                    and "profile %r" not in node.args[0].value):
                quoting.append(f"{path.relative_to(PACKAGE)}:{node.lineno}")
    assert not quoting, "says what somebody wrote, in a plain file (logs.py)"
