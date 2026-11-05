"""Primnox Core — the rule-based engine, tested without the runtime.

Every test runs against a fixed clock, so time-dependent behaviour (reminders,
day plans, "last touched 3 days ago") is exact rather than approximately right.
"""
from __future__ import annotations

import json
import statistics
import time
from datetime import datetime, timedelta

import pytest

from primnox2.engine import MemoryStore, PrimnoxCore, ToolResult
from primnox2.engine import emotion, nlu, planner, reasoning
from primnox2.engine.__main__ import BENCH_SCRIPT
from primnox2.engine.extract import extract
from primnox2.engine.timeparse import parse_when

THURSDAY_0930 = datetime(2026, 11, 5, 9, 30)


class Chat:
    """A conversation with a controllable clock."""

    def __init__(self, memory: MemoryStore | None = None, *, now: datetime = THURSDAY_0930,
                 tools: tuple[str, ...] = ()) -> None:
        self.now = now
        self.core = PrimnoxCore(memory or MemoryStore(), clock=lambda: self.now, tools=tools)
        self.history: list[tuple[str, str]] = []

    def say(self, text: str, *, advance: timedelta = timedelta(minutes=1), **kw):
        self.now += advance
        reply = self.core.respond(text, self.history, **kw)
        if reply.action is None:
            self.history += [("user", text), ("assistant", reply.text)]
        return reply


# ── understanding ────────────────────────────────────────────────────────
@pytest.mark.parametrize("text, intent", [
    ("I'm bored.", "bored"),
    ("Continue where we left off.", "continue"),
    ("Help me organise the day", "plan_day"),
    ("What do you think?", "opinion"),
    ("remind me to call mom in 20 minutes", "reminder"),
    ("what's 12 * 7", "math"),
    ("should I learn rust or go?", "decide"),
    ("what are my tasks", "task_list"),
    ("what is my name", "recall"),
    ("forget that I like jazz", "forget"),
    ("tell me a joke", "creative_joke"),
    ("I feel really sad today", "mood"),
    ("you are so dumb", "insult"),
    ("help me plan a trip to goa", "plan_goal"),
])
def test_intents(text, intent):
    assert nlu.parse(text, THURSDAY_0930).intent == intent


@pytest.mark.parametrize("text, expected, has_time", [
    ("in 20 minutes", datetime(2026, 11, 5, 9, 50), True),
    ("in half an hour", datetime(2026, 11, 5, 10, 0), True),
    ("tomorrow at 5pm", datetime(2026, 11, 6, 17, 0), True),
    ("at 7", datetime(2026, 11, 5, 19, 0), True),        # "at 7" means the evening
    ("at 7am", datetime(2026, 11, 6, 7, 0), True),       # already past today, so tomorrow
    ("friday at 3:30 pm", datetime(2026, 11, 6, 15, 30), True),
    ("next monday", datetime(2026, 11, 9, 9, 0), False),
    ("tonight", datetime(2026, 11, 5, 20, 0), True),
])
def test_time_expressions(text, expected, has_time):
    when = parse_when(text, THURSDAY_0930)
    assert when is not None and when.at == expected and when.has_time is has_time


def test_no_time_in_plain_numbers():
    assert parse_when("i have 3 tasks", THURSDAY_0930) is None


def test_emotion_respects_negation_and_intensity():
    assert emotion.detect("I am not tired").primary is None
    assert emotion.detect("not happy at all").primary == "sadness"
    assert emotion.detect("I am SO TIRED!!!").intensity > emotion.detect("I am tired").intensity
    assert emotion.detect("good morning").negative is False


def test_fact_extraction():
    got = {(l.relation, l.key, l.value) for l in extract("Hey, I'm Aniketh and I love chess and football")}
    assert got == {("name", "", "Aniketh"), ("likes", "", "chess"), ("likes", "", "football")}
    assert [(l.relation, l.value) for l in extract("I don't like jazz anymore")] == [("dislikes", "jazz")]
    assert extract("I am tired") == []                      # a mood is not a name
    assert extract("I want to know the time") == []         # a request is not a goal
    assert extract("I love you") == []
    sister = extract("remember that my sister is called Riya")[0]
    assert (sister.key, sister.value, sister.explicit) == ("sister", "Riya", True)


# ── reasoning ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text, answer", [
    ("what is 12 * 7", "84"), ("15% of 80", "12"), ("5 plus 3 times 2", "11"),
    ("square root of 144", "12"), ("2 to the power of 10", "1,024"), ("(3+4)/2", "3.5"),
])
def test_arithmetic_is_exact(text, answer):
    assert reasoning.fmt_number(reasoning.safe_eval(reasoning.extract_expression(text))) == answer


def test_arithmetic_refuses_what_is_not_arithmetic():
    with pytest.raises(reasoning.MathError):
        reasoning.safe_eval("10 / 0")
    with pytest.raises(reasoning.MathError):
        reasoning.safe_eval("__import__('os').system('echo hi')")
    with pytest.raises(reasoning.MathError):
        reasoning.safe_eval("9 ** 9999")


def test_opinions_push_back_on_harm_and_back_goals():
    mem = MemoryStore()
    assert reasoning.opinion("should I pull an all nighter", mem).stance == -1
    mem.add_fact("goal", "learn japanese", now=THURSDAY_0930)
    verdict = reasoning.opinion("should I take a japanese class", mem)
    assert verdict.stance == 1 and verdict.basis == "goal"


# ── planning ─────────────────────────────────────────────────────────────
def test_day_plan_keeps_fixed_times_and_priority_order():
    mem = MemoryStore()
    mem.add_task("finish essay", now=THURSDAY_0930)
    mem.add_task("fix smart paste", now=THURSDAY_0930, priority="urgent")
    mem.add_task("call mom", now=THURSDAY_0930, due=datetime(2026, 11, 5, 11, 0), fixed=True)
    fixed, flexible, overdue = planner.split_fixed(mem.open_tasks(), THURSDAY_0930)
    meeting = [(datetime(2026, 11, 5, 14, 0), datetime(2026, 11, 5, 15, 0), "Standup")]
    blocks, leftover = planner.plan_day(flexible, meeting, THURSDAY_0930, fixed=fixed)
    titles = [b.title for b in blocks if b.kind == "task"]
    assert titles == ["fix smart paste", "finish essay"]            # urgent first
    call = next(b for b in blocks if b.title == "call mom")
    assert call.start == datetime(2026, 11, 5, 11, 0) and call.kind == "fixed"
    for b in blocks:                                                 # nothing overlaps the meeting
        if b.kind == "task":
            assert b.end <= meeting[0][0] or b.start >= meeting[0][1]
    assert not leftover and not overdue


def test_tired_user_starts_with_a_quick_win():
    mem = MemoryStore()
    mem.add_task("write report", now=THURSDAY_0930, minutes=90)
    mem.add_task("reply to email", now=THURSDAY_0930, minutes=15)
    blocks, _ = planner.plan_day(mem.open_tasks(), [], THURSDAY_0930, tired=True)
    assert [b.title for b in blocks if b.kind == "task"][0] == "reply to email"


def test_calendar_listing_is_parsed():
    out = ("Now: Thu 05 Nov 2026 09:30.\nShowing Thu 05 Nov to Fri 06 Nov 2026.\n"
           "- [ev1] Thu 05 Nov 14:00–15:00 · Standup (Primnox)\n"
           "- [ev2] Fri 06 Nov 10:00–11:00 · Dentist (Primnox)")
    events = planner.parse_calendar_output(out, THURSDAY_0930)
    assert events == [(datetime(2026, 11, 5, 14, 0), datetime(2026, 11, 5, 15, 0), "Standup")]


# ── the four behaviours from the brief ───────────────────────────────────
def test_im_bored_understands_the_person():
    chat = Chat()
    chat.say("I love chess and coding")
    reply = chat.say("I'm bored.")
    assert reply.intent == "bored"
    assert "you're into chess" in reply.text or "you're into coding" in reply.text
    again = chat.say("another one")
    first_ideas = {l for l in reply.text.splitlines() if l.startswith("•")}
    assert not first_ideas & {l for l in again.text.splitlines() if l.startswith("•")}


def test_im_bored_with_no_profile_asks_what_they_are_into():
    reply = Chat().say("I'm bored")
    assert "What are you into?" in reply.text


def test_continue_where_we_left_off_survives_a_restart(tmp_path):
    path = tmp_path / "memory.json"
    chat = Chat(MemoryStore(path))
    chat.say("I'm working on Primnox, an AI OS")
    chat.say("I finished the memory layer")
    chat.say("the dynamic island toggle")                # answers "what's the next step?"

    # A new process: fresh engine, same memory file, no conversation history.
    later = Chat(MemoryStore(path), now=chat.now + timedelta(days=1))
    reply = later.say("Continue where we left off.")
    assert "Primnox" in reply.text
    assert "finished the memory layer" in reply.text
    assert "the dynamic island toggle" in reply.text


def test_continue_with_nothing_saved_asks():
    assert "What are you working on at the moment?" in Chat().say("continue where we left off").text


def test_organise_the_day_from_tasks():
    chat = Chat()
    chat.say("add a task to fix smart paste, urgent")
    chat.say("add a task: finish essay")
    chat.say("remind me to call mom in 20 minutes")
    reply = chat.say("Help me organise the day")
    lines = reply.text.splitlines()
    assert any("fix smart paste" in l for l in lines)
    order = [l for l in lines if "smart paste" in l or "finish essay" in l]
    assert "smart paste" in order[0]
    assert any(l.startswith("⏰") and "call mom" in l for l in lines)


def test_organise_the_day_with_an_empty_list_asks_for_it_then_plans():
    chat = Chat()
    ask = chat.say("plan my day")
    assert "What's on your plate today?" in ask.text
    plan = chat.say("gym, finish essay and call the bank at 4pm")
    assert plan.intent == "slot_tasks"
    assert "gym" in plan.text and "finish essay" in plan.text and "16:00" in plan.text


def test_what_do_you_think_gives_an_actual_opinion_from_context():
    chat = Chat()
    chat.say("I'm thinking of quitting my job")
    reply = chat.say("What do you think?")
    assert "runway" in reply.text
    after_ideas = Chat()
    after_ideas.say("I'm bored")
    pick = after_ideas.say("what do you think?")
    assert "I'd go with" in pick.text


# ── memory ───────────────────────────────────────────────────────────────
def test_memory_is_silent_and_recallable():
    chat = Chat()
    ack = chat.say("I'm Maya, I live in Lisbon and I love jazz")
    assert "memory" not in ack.text.lower()                # it does not announce saving
    assert "Maya" in chat.say("what is my name").text
    about = chat.say("what do you know about me").text
    assert "Lisbon" in about and "jazz" in about


def test_a_change_of_mind_replaces_the_old_fact():
    chat = Chat()
    chat.say("I love jazz")
    chat.say("I don't like jazz anymore")
    assert chat.core.memory.values("likes") == []
    assert chat.core.memory.values("dislikes") == ["jazz"]


def test_forget():
    chat = Chat()
    chat.say("I love chess and coding")
    chat.say("forget that I like coding")
    assert chat.core.memory.values("likes") == ["chess"]


def test_forget_everything_needs_confirmation():
    chat = Chat()
    chat.say("I love chess")
    assert "confirm" in chat.say("forget everything").text
    assert chat.core.memory.values("likes") == ["chess"]
    chat.say("yes, forget everything")
    assert chat.core.memory.values("likes") == []


def test_memory_file_round_trip_and_corruption(tmp_path):
    path = tmp_path / "m.json"
    mem = MemoryStore(path)
    mem.set_profile("name", "Aniketh")
    mem.save()
    assert MemoryStore(path).name == "Aniketh"
    path.write_text("{not json", encoding="utf-8")
    assert MemoryStore(path).name is None
    assert (tmp_path / "m.corrupt.json").exists()          # kept, not silently overwritten


def test_name_question_is_answered_by_a_bare_name():
    chat = Chat()
    assert "What should I call you?" in chat.say("hey").text
    chat.say("Aniketh")
    assert chat.core.memory.name == "Aniketh"


# ── personality and proactivity ──────────────────────────────────────────
def test_roasts_back_then_apologises():
    chat = Chat()
    roast = chat.say("you are so dumb")
    assert roast.intent == "insult"
    assert chat.say("lol ok").text.startswith("(Also, sorry")


def test_humour_can_be_switched_off():
    chat = Chat()
    chat.say("stop joking, be serious")
    assert chat.say("you are useless").text.startswith("Noted.")


def test_overdue_reminder_is_raised_proactively():
    chat = Chat()
    chat.say("remind me to call mom in 10 minutes")
    reply = chat.say("bye", advance=timedelta(hours=1))
    assert "call mom" in reply.text and "was due" in reply.text


def test_stress_pattern_is_noticed():
    chat = Chat()
    for _ in range(3):
        last = chat.say("I'm so stressed today", advance=timedelta(hours=5))
    assert "this week" in last.text


# ── tools ────────────────────────────────────────────────────────────────
def test_reminder_uses_the_calendar_tool_when_offered():
    chat = Chat(tools=("calendar_add",))
    first = chat.say("remind me to call mom tomorrow at 5pm")
    assert first.action is not None and first.action.name == "calendar_add"
    assert first.action.args["start"] == "2026-11-06T17:00"
    done = chat.say("remind me to call mom tomorrow at 5pm", advance=timedelta(0),
                    tool_results=[ToolResult("calendar_add", True, "Added", "added")])
    assert done.action is None and "on your calendar" in done.text
    assert len(chat.core.memory.open_tasks()) == 1               # not filed twice


def test_reminder_without_a_time_asks_then_sets():
    chat = Chat()
    assert "When should I remind you?" in chat.say("remind me to water the plants").text
    reply = chat.say("at 6pm")
    assert "water the plants" in reply.text and "18:00" in reply.text


def test_plan_day_reads_the_calendar_first():
    chat = Chat(tools=("calendar_events",))
    chat.say("add a task: finish essay")
    first = chat.say("organise my day")
    assert first.action is not None and first.action.name == "calendar_events"
    listing = "- [ev1] Thu 05 Nov 10:00–12:00 · Lecture (Primnox)"
    plan = chat.say("organise my day", advance=timedelta(0),
                    tool_results=[ToolResult("calendar_events", True, listing, "1 events")])
    assert "Lecture (calendar)" in plan.text
    essay = next(l for l in plan.text.splitlines() if "finish essay" in l)
    assert essay.split()[1] >= "12:00"                           # placed after the lecture


def test_unknown_facts_use_web_search_and_report_snippets():
    chat = Chat(tools=("web_search",))
    first = chat.say("what is quantum computing?")
    assert first.action is not None and first.action.name == "web_search"
    out = ("1. Quantum computing - Wikipedia\n   https://en.wikipedia.org/wiki/Quantum_computing\n"
           "   A quantum computer exploits quantum mechanical phenomena.")
    summary = chat.say("what is quantum computing?", advance=timedelta(0),
                       tool_results=[ToolResult("web_search", True, out, "1 results")])
    assert "Wikipedia" in summary.text and "snippets" in summary.text


def test_without_web_it_says_it_does_not_know():
    reply = Chat().say("what is the capital of peru?")
    assert "don't know" in reply.text


def test_explicit_remember_mirrors_into_primnox_memory():
    chat = Chat(tools=("remember",))
    first = chat.say("remember that my sister is called Riya")
    assert first.action.name == "remember"
    assert first.action.args == {"text": "Their sister is Riya.", "asked_by_user": True, "category": "personal"}
    done = chat.say("remember that my sister is called Riya", advance=timedelta(0),
                    tool_results=[ToolResult("remember", True, "Remembered", "saved to memory")])
    assert "Riya" in done.text and "Memory tab" in done.text


# ── speed ────────────────────────────────────────────────────────────────
def test_a_turn_takes_milliseconds():
    chat = Chat()
    timings = []
    for msg in BENCH_SCRIPT:
        t0 = time.perf_counter()
        chat.say(msg)
        timings.append(time.perf_counter() - t0)
    assert statistics.mean(timings) < 0.01, f"mean turn {statistics.mean(timings) * 1000:.2f} ms"


def test_replies_are_deterministic():
    a, b = Chat(), Chat()
    assert [a.say(m).text for m in BENCH_SCRIPT] == [b.say(m).text for m in BENCH_SCRIPT]


def test_every_reply_has_a_trace_of_its_reasoning():
    reply = Chat().say("should I learn rust or go?")
    assert any(line.startswith("intent: decide") for line in reply.trace)
    assert any(line.startswith("decision:") for line in reply.trace)
    json.dumps(reply.trace)
