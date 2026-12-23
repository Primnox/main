"""Text that used to hold the whole app still.

A Python pattern lets nothing else run while it matches, so one that starts over at every character of a long run
stops every window, chat and download at once. Measured 2026-12-22 on 400,000 characters: a reply of one long word,
230 s; a message of dots, 70 s; a 78 KB list of contacts going to a cloud model, 75 s. Each text here is one of
those, and each limit is a few times what the reading takes now, and far under what it took."""
from __future__ import annotations

import time

import pytest

from primnox2.artifacts import export
from primnox2.chat import turns
from primnox2.coding import repomap
from primnox2.cognition import router
from primnox2.kernel import scheduler
from primnox2.knowledge import flowchart, live
from primnox2.memory import directives
from primnox2.models import auto_effort
from primnox2.privacy import mirror
from primnox2.skills import finder
from primnox2.tools import native_calls, runtime

N = 200_000
RUNS = {
    "one long word": "a" * N, "a picture as letters": "deadBEEF09+/" * (N // 12), "digits": "9" * N,
    "dots": "a." * (N // 2), "dashes": "a-" * (N // 2), "slashes": "1/" * (N // 2), "backslashes": "\\" * N,
    "blank lines": "\n" * N, "spaces": " " * N, "brackets": "[" * N, "round brackets": "(" * N, "braces": '{"a":' * (N // 5),
    "at signs": "@" * N, "underscores": "a_" * (N // 2), "commas": "1," * (N // 2), "markdown": "**a" * (N // 3),
    "cited": "[1] " * (N // 4), "a plan again and again": "<plan> " * (N // 7),
    "a call again and again": '<invoke name="web_search"> ' * (N // 27),
    "a function again and again": "<function=web_search> " * (N // 22),
    "channels": "to=functions.web_search " * (N // 24), "modifiers": "public\n" * (N // 7), "arrows": "a-->" * (N // 4),
}
READERS = {
    "the privacy filter": lambda t: mirror.ScrubSession().scrub(t),
    "the privacy filter, before its model": mirror._regex_redact,
    "tool calls": runtime.parse_calls,
    "what a reply shows": runtime.visible_text,
    "a plan": runtime.parse_plan,
    "other models' calls": native_calls.strip,
    "names of files": live._PATHLIKE.findall,
    "a chat's title": turns._unmark,
    "sources": scheduler._strip_breadcrumbs,
    "an order to remember": directives.is_directive,
    "is it about code": router.route,
    "how hard to think": lambda t: auto_effort.choose(t, code=True),
    "a skill": finder.fit,
    "a document's links": export._links,
    "a diagram": lambda t: flowchart.parse("graph TD\n" + t),
    "a file's names": lambda t: [p.findall(t) for pats in repomap.LANGS.values() for p in pats],
}


@pytest.mark.parametrize("reader", READERS)
def test_no_long_run_holds_the_app(reader, monkeypatch):
    monkeypatch.setattr(mirror, "_pipeline", None)
    slow = {}
    for name, text in RUNS.items():
        began = time.process_time()
        READERS[reader](text)
        took = time.process_time() - began
        if took > 4:
            slow[name] = round(took, 1)
    assert not slow


def test_a_list_of_contacts_is_hidden_quickly_and_wholly(monkeypatch):
    monkeypatch.setattr(mirror, "_pipeline", None)
    people = [(f"person{i}@mail{i % 50}.com", f"10.{i % 250}.7.9") for i in range(4_000)]
    session = mirror.ScrubSession()
    began = time.process_time()
    sent = session.scrub("\n".join(f"{i},{mail},{ip}" for i, (mail, ip) in enumerate(people)))
    assert time.process_time() - began < 5
    assert "@" not in sent and not any(ip in sent for _, ip in people)
    assert people[3999][0] in session.rehydrate(sent)


DEEP = {
    "brackets": "[" * N, "braces": '{"a":' * N, "citations": "[1] " * N, "sums": "web_search(query=" + "1+" * N + "1)",
    "minus signs": "```tool_code\nweb_search(query=" + "-" * N + "1)\n```",
    "a call full of brackets": "<function=web_search>" + "[" * N + "</function>",
    "a call never closed": '<tool name="web_search">' + '{"a":' * N,
    "a number of 100,000 digits": '<tool name="web_search">{"a":' + "9" * 100_000 + "}</tool>",
}


@pytest.mark.parametrize("text", DEEP.values(), ids=DEEP)
def test_a_reply_nested_thousands_deep_is_only_a_bad_reply(text):
    """It raised RecursionError out of the readers, and the turn was lost with what had been written."""
    for call in runtime.parse_calls(text):
        assert call["name"] == "web_search"
    runtime.visible_text(text)
    assert native_calls.parse(text) is None
