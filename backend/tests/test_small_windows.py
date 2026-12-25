"""A model with a small window still knows what was said before (tools/runtime.py _small_prompt, context/compaction.py)."""
from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

import primnox2.app  # noqa: F401 - registers every tool
from primnox2.chat import turns
from primnox2.context import compaction, service as context
from primnox2.storage import db
from primnox2.tools import runtime


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path
    db.configure(tmp_path / "s.db")
    db.init()
    yield
    db.configure(was)


def chat(n, first="my sister is called Divya"):
    cid = turns.create_conversation()["id"]
    for k in range(n):
        turns.complete(turns.create_turn(cid, first if k == 0 else f"question number {k} about something ordinary, a line long")["turn_id"], f"Answer number {k}. " + "It goes on for a bit so that it takes some room. " * 4)
    return cid


def offered(prompt):
    return set(re.findall(r'^<tool name="([\w.-]+)">\{', prompt, re.M))


@pytest.mark.parametrize("window", [4_096, 8_192, 12_000, 16_384, 32_768])
def test_the_talk_has_a_good_part_of_every_window(window):
    """On 8k no earlier message was sent at all: the instructions and tools took more than there was."""
    cid, budget = chat(60), int(window * 0.75)
    b = context.build(cid, "and what was my last question?", budget=budget, extra_system=runtime.system_prompt(conversation_id=cid, user_text="and what was my last question?", budget=budget))
    assert b.included_turns >= 8 and b.room >= 0.4 * budget and b.tokens <= budget
    assert b.messages[-3]["content"].startswith("question number 59")


def test_a_small_window_gets_the_tools_a_talk_needs():
    cid = chat(1)
    small = offered(runtime.system_prompt(conversation_id=cid, user_text="hi", budget=6_144))
    assert {"remember", "recall_memory", "forget_memory", "search_past_chats", "web_search"} <= small and len(small) <= 10
    assert "calendar_add" in offered(runtime.system_prompt(conversation_id=cid, user_text="add dentist on friday at 3 to my calendar", budget=6_144))
    assert "artifact_create" in offered(runtime.system_prompt(conversation_id=cid, user_text="make me a poster for the play", budget=6_144))
    assert len(offered(runtime.system_prompt(conversation_id=cid, user_text="hi", budget=12_288))) > 12, "16k holds the usual ones"
    assert runtime.system_prompt(conversation_id=cid, user_text="hi") == runtime.system_prompt(conversation_id=cid, user_text="hi", budget=98_304)


def test_the_smallest_has_none_and_says_so():
    prompt = runtime.system_prompt(conversation_id=chat(1), user_text="remember that i like tea", budget=3_072)
    assert offered(prompt) == set() and "larger window" in prompt and "Today is" in prompt and len(prompt) < 900


def test_what_is_off_stays_off_on_a_small_window():
    inc = turns.create_conversation(incognito=True)["id"]
    prompt = runtime.system_prompt(incognito=True, conversation_id=inc, user_text="hi", budget=6_144)
    assert not offered(prompt) & {"remember", "forget_memory", "run_python"} and "incognito" in prompt and "call `remember`" not in prompt
    off = turns.create_conversation(memory_off=True)["id"]
    prompt = runtime.system_prompt(conversation_id=off, user_text="hi", budget=6_144)
    assert "remember" not in offered(prompt) and "call `remember`" not in prompt


def summarise(cid, budget, room, say="THE EARLY PART: their sister is called Divya."):
    asked = []

    def model(messages, schema, **kw):
        asked.append(messages[-1]["content"])
        return SimpleNamespace(data={"summary": say})
    return compaction.compact(cid, budget, call=model, room=room), asked


def test_what_does_not_fit_is_in_the_summary():
    """On 16k 29 turns of 73 were left out and none was summarised: all of them were thought to fit half the window."""
    cid, budget = chat(40), 12_288
    preamble = "a rule or a tool, in a few words. " * 800                                   # the tools and rules of a chat that has made things
    b = context.build(cid, "hi", budget=budget, extra_system=preamble)
    assert b.dropped_turns > 5 and compaction.due(b.tokens, budget, b.dropped_turns, b.room)
    row, asked = summarise(cid, budget, b.room)
    assert row and "Divya" in asked[0]
    b = context.build(cid, "hi", budget=budget, extra_system=preamble)
    assert b.summarized_turns == row["turns"] >= b.dropped_turns and any("THE EARLY PART" in m["content"] for m in b.messages)
    assert b.included_turns + b.summarized_turns >= 40, "every turn is in one or the other"


def test_nothing_is_summarised_while_it_all_fits():
    cid = chat(5)                       # 770, not the 800 above: what is said about cards grew by 258 tokens, and five turns only just fitted
    b = context.build(cid, "hi", budget=12_288, extra_system="a rule or a tool, in a few words. " * 770)
    assert b.dropped_turns == 0 and not compaction.due(b.tokens, 12_288, 0, b.room) and summarise(cid, 12_288, b.room) == (None, [])


def test_no_room_no_summary():
    assert not compaction.due(9_000, 6_144, 30, 0), "it would take the place of the last thing said"
    assert compaction.due(6_000, 6_144, 30, 4_000)


def test_a_skill_that_would_fill_the_window_is_not_put_in():
    """The longest one asked for by name of its trade, music, is 10,000 tokens: 32k (Ollama's here) has room for it."""
    from primnox2.kernel.scheduler import SKILL_SHARE
    from primnox2.skills import loader
    cost = {name: context.estimate_tokens(s.body) for name, s in loader.all_skills().items()}
    fits = lambda window: {n for n, c in cost.items() if c <= int(window * 0.75) * SKILL_SHARE}          # noqa: E731
    assert {"music", "frontend-slides", "ui-design"} <= fits(32_768) and "music" not in fits(16_384) and "ui-design" in fits(16_384)
    assert max(cost[n] for n in fits(8_192)) < 2_800


def test_a_summary_that_is_behind_catches_up():
    cid, budget = chat(60), 3_072
    reads = []

    def model(messages, schema, **kw):
        reads.append(messages[-1]["content"])
        return SimpleNamespace(data={"summary": f"up to call {len(reads)}"})
    assert compaction.schedule(cid, 3_000, budget, 40, incognito=False, call=model, wait=True, room=2_200)
    assert 2 <= len(reads) <= compaction.CATCH_UP and "up to call 1" in reads[1], "each with what the last one wrote"
    assert 2 <= 60 - compaction.stored(cid)["turns"] <= 14, "all but the ones that fit, after one reply"


def test_a_summary_is_written_without_thinking(monkeypatch):
    """Seventy seconds and 17,354 tokens of counting words, for a summary of 900."""
    from primnox2.models import gateway
    seen = []

    def model(messages, schema, **kw):
        seen.append((gateway.effort_for_request(False), gateway.effort_for_request(True)))
        return SimpleNamespace(data={"summary": "x"})
    compaction.compact(chat(40), 3_072, call=model, room=2_200)
    assert seen == [("none", "auto")] and gateway.effort_for_request(False) == "auto"
