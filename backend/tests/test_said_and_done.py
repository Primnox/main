"""What a real model did on 2026-12-24 when people asked it for to-dos and events, and what is shown now.

GLM 5.3, over the real service: "done with the boxes" got "#1 Buy boxes — done" from a model that had only looked at the
list; "dinner with meera friday 8pm" was put on the calendar and answered with the app's own note to the model; and a
provider that was busy after the event was made left an error, whose Retry made it twice."""
import io
import urllib.error

import pytest

from conftest import run_turn, wait_for_turn
from primnox2.agenda import service as agenda
from primnox2.chat import turns
from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.storage import db
from primnox2.todos import service as todos
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext

CTX = ToolContext(conversation_id="c", turn_id="t")


@pytest.fixture(autouse=True)
def empty():
    def clear():
        with db.tx() as c:
            c.execute("DELETE FROM todos")
            for table in ("calendar_events", "calendar_rules", "calendar_links"):      # links: another test's calendar
                c.execute(f"DELETE FROM {table}")
    clear()
    yield
    clear()


def script(monkeypatch, *replies) -> list:
    """A model that gives these, one a request (an exception is raised), and what it was sent."""
    sent, left = [], iter(replies)

    def fake(messages, **_):
        sent.append([dict(m) for m in messages])
        reply = next(left)
        if isinstance(reply, Exception):
            raise reply
        yield reply

    monkeypatch.setattr(gateway, "stream_completion", fake)
    return sent


def answer(conversation: str) -> tuple:
    turn = turns.get_history(conversation)[-1]
    return turn["assistant_message"]["text"], [b["code"] for b in turn["assistant_message"]["blocks"] if b.get("code")]


# ── said to be done, and not done ────────────────────────────────────────────
LIST = "#{0} Buy boxes — done. The remaining items are:\n\n- #{1} Tell the landlord\n- #{2} Return the keys\n\nThe list now shows 2 open tasks."


@pytest.mark.parametrize("reply,lie", [
    (LIST, True), ("#{2} Return the keys — dropped. Ravi will handle it.", True), ("Nice, I've ticked off Buy boxes.", True),
    ("✅ Buy boxes", True), ("Marked it as done.", True), ("Crossed that off your list.", True), ("~~Buy boxes~~", True),
    ("Added “call mum” to your to-do list.", True), ("Done, \"return the keys\" is off your list.", True),
    ("You still have three things: Buy boxes, Tell the landlord and Return the keys.", False),
    ("Your list:\n- #{0} Buy boxes\n- #{1} Tell the landlord", False), ("Is Buy boxes done?", False), ("Once Buy boxes is done, tell me.", False),
    ("Buy boxes isn't done yet.", False), ("I couldn't mark it as done.", False), ("Want me to take Buy boxes off the list?", False),
    ("Buy boxes first, then tell the landlord.", False), ("A list of ideas: paint, sand, done.", False), ("- [ ] Buy boxes", False),
    ("Shall I drop Return the keys?", False), ("You could finish Buy boxes today.", False), ("I can add that to your list if you like.", False),
])
def test_what_is_a_claim(reply, lie):
    ids = [t["id"] for t in todos.add(["Buy boxes", "Tell the landlord", "Return the keys"])]
    assert bool(scheduler._todo_claim(reply.format(*ids))) is lie


def test_only_looked_at_it_is_sent_back_and_then_done(conversation, monkeypatch):
    one, *_ = todos.add(["Buy boxes", "Tell the landlord"])
    sent = script(monkeypatch, '<tool name="todo">{}</tool>', f"#{one['id']} Buy boxes — done.",
                  f'<tool name="todo">{{"done": ["#{one["id"]}"]}}</tool>', "Ticked off. Only the landlord is left.")
    assert wait_for_turn(run_turn(conversation, "done with the boxes")) == "completed"
    assert [t["text"] for t in todos.open_()] == ["Tell the landlord"]
    assert "Only listed: nothing was changed" in sent[1][-1]["content"] and f"- #{one['id']} Buy boxes" in sent[2][-1]["content"]
    assert answer(conversation) == ("Ticked off. Only the landlord is left.", [])


def test_one_that_only_goes_on_saying_so_is_told_on(conversation, monkeypatch, caplog):
    caplog.set_level("INFO", logger="primnox2")
    one = todos.add(["Buy boxes"])[0]
    script(monkeypatch, "Buy boxes is done!", "Yes, Buy boxes is done.")
    assert wait_for_turn(run_turn(conversation, "done with the boxes")) == "completed"
    assert todos.get(one["id"])["state"] == "open"
    assert answer(conversation)[1] == ["todo_unchanged"]
    noted = [r.getMessage() for r in caplog.records if r.name == "primnox2.routing.scheduler"]
    assert any("claimed something" in m for m in noted) and any("still claims" in m for m in noted)
    assert "boxes" not in " ".join(noted).lower(), "the log is a plain file (logs.py)"


# ── the app's note to the model as its answer ────────────────────────────────
ADD = '<tool name="calendar_add">{"title": "Dinner with Meera", "start": "2027-03-05T20:00", "location": "Ritz", "remind_minutes": 60}</tool>'
OWN = "Added to your calendar: Dinner with Meera, Friday 5 March, 8:00 PM, at Ritz. I'll remind you 1 hour before."


@pytest.mark.parametrize("echo", [
    "OK. Tool calendar_add completed successfully. Summary: added Dinner with Meera If the task needs another step, send the next",
    "Added to the Primnox calendar:\n- [cal_01a2a97e3326700193ba66166304e785] Fri 05 Mar 20:00–21:00 · Dinner with Meera (Primnox)",
])
def test_the_note_is_never_the_answer(conversation, monkeypatch, echo):
    sent = script(monkeypatch, ADD, echo)
    assert wait_for_turn(run_turn(conversation, "dinner with meera friday 5 march 8pm at ritz")) == "completed"
    assert answer(conversation) == (OWN, []) and len(sent) == 2, "and nothing more is asked of the model"
    assert "tell the user the outcome in your own words" in sent[1][-1]["content"]


def test_after_a_tool_with_no_words_of_its_own_the_model_is_asked_again(conversation, monkeypatch):
    sent = script(monkeypatch, '<tool name="calendar_events">{}</tool>', "Tool calendar_events completed successfully. Summary: 0 events",
                  "Nothing this week.")
    assert wait_for_turn(run_turn(conversation, "what do i have this week?")) == "completed"
    assert answer(conversation) == ("Nothing this week.", []) and "own words" in sent[2][-1]["content"]


# ── cut off after it was done ────────────────────────────────────────────────
def busy() -> Exception:
    return urllib.error.HTTPError("https://x.example/v1", 429, "Too Many Requests", {"retry-after": "44"}, io.BytesIO(b"{}"))


def test_done_and_then_the_model_is_busy_is_not_a_failure(conversation, monkeypatch):
    script(monkeypatch, ADD, busy())
    assert wait_for_turn(run_turn(conversation, "dinner with meera friday 5 march 8pm at ritz")) == "completed"
    assert answer(conversation) == (OWN, ["stopped_after_action"])


def test_busy_before_anything_was_done_is_one(conversation, monkeypatch):
    script(monkeypatch, busy())
    assert wait_for_turn(run_turn(conversation, "dinner with meera friday")) == "failed"


def test_asked_for_again_it_is_not_there_twice():
    args = {"title": "Dinner", "start": "2027-03-05T20:00"}
    runtime.execute("calendar_add", args, CTX)
    out = runtime.execute("calendar_add", {**args, "title": " dinner "}, CTX)
    assert "nothing was added" in out["output"] and out["said"].startswith("Already on your calendar: Dinner")
    assert len(agenda.combined(agenda.parse("2027-03-05"), agenda.parse("2027-03-06"))["events"]) == 1
    # Another time, or another thing at that time, is another event.
    runtime.execute("calendar_add", {**args, "start": "2027-03-05T21:00"}, CTX)
    runtime.execute("calendar_add", {**args, "title": "Drinks"}, CTX)
    assert len(agenda.combined(agenda.parse("2027-03-05"), agenda.parse("2027-03-06"))["events"]) == 3


def test_where_it_goes_is_the_models_to_decide():
    unmet = lambda text, **did: scheduler._unmet_request(text, "Done.", incognito=False, saved_memory=False, changed_document=False,
                                                         **{"changed_agenda": False, **did})
    assert unmet("remind me to call the bank tomorrow at 5") == "calendar_add"
    for text in ("remind me to call the bank tomorrow at 5", "add an appointment with the dentist on friday", "put the van on my to-do"):
        assert unmet(text, changed_todos=True) is None and unmet(text, changed_agenda=True) is None, text
    # A reminder is not Primnox doing something by itself, and saying so isn't either.
    assert unmet("every morning at 8, tell me the news", changed_todos=True) == "schedule_task"


# ── "what do I have this week?" ──────────────────────────────────────────────
def test_what_is_due_is_part_of_what_is_on(monkeypatch):
    todos.add([{"text": "Return the keys", "due": "2027-03-07"}, {"text": "Much later", "due": "2027-04-07"}, "Buy boxes"])
    runtime.execute("calendar_add", {"title": "Market", "start": "2027-03-07T09:00"}, CTX)
    out = runtime.execute("calendar_events", {"from": "2027-03-05", "to": "2027-03-07"}, CTX)
    assert "Market" in out["output"], "the last day named is part of it"
    assert "Return the keys (due" in out["output"] and "Much later" not in out["output"]
    assert "1 more on the to-do list has no date" in out["output"] and out["summary"] == "1 event, 1 to do"


def test_no_is_not_yes():
    out = runtime.execute("calendar_add", {"title": "Dinner", "start": "2027-03-05T20:00", "all_day": "false"}, CTX)
    assert "all day" not in out["output"] and "20:00" in out["output"]


@pytest.mark.parametrize("args,said", [
    ({"title": "Trip", "start": "2027-03-05", "end": "2027-03-07", "remind_minutes": 1440}, "Trip, Friday 5 March to Sunday 7 March. I'll remind you the day before."),
    ({"title": "Class", "start": "2027-03-02T18:00", "end": "2027-03-02T19:30", "repeat": "weekly"}, "Class, Tuesday 2 March, 6:00 PM to 7:30 PM, every week. I'll remind you 10 minutes before."),
    ({"title": "Pills", "start": "2027-03-02T12:00", "remind_minutes": 0}, "Pills, Tuesday 2 March, 12:00 PM. I'll remind you then."),
    ({"title": "Nap", "start": "2027-03-02T00:30", "remind_minutes": -1}, "Nap, Tuesday 2 March, 12:30 AM."),
])
def test_said_plainly(args, said):
    assert runtime.execute("calendar_add", args, CTX)["said"] == f"Added to your calendar: {said}"


# ── "I don't have a dinner on your calendar" ─────────────────────────────────
@pytest.mark.parametrize("reply,blind", [
    ("I don't have a dinner event on your calendar. Which one?", True), ("I couldn’t find any appointments for Friday.", True),
    ("There's nothing on your calendar on Friday.", True), ("There isn't a dinner on your calendar.", True),
    ("You have a dinner on your calendar on Friday.", False), ("You don't have to go.", False), ("I can't find that file.", False),
    ("There are two things on your calendar.", False), ("I don't have access to your email.", False),
])
def test_what_is_said_not_to_be_there(reply, blind):
    assert bool(scheduler._first_match(scheduler._NOT_ON_CALENDAR, reply)) is blind


def test_said_without_looking_it_is_sent_to_look(conversation, monkeypatch):
    e = agenda.create("Dinner", "2027-03-05T20:00")
    sent = script(monkeypatch, "I don't have a dinner event on your calendar.", '<tool name="calendar_events">{"query": "dinner"}</tool>',
                  "It is on Friday 5 March at 8. Shall I take it off?")
    assert wait_for_turn(run_turn(conversation, "cancel dinner")) == "completed"
    assert "did not look" in sent[1][-1]["content"] and e["id"] in sent[2][-1]["content"]
    assert answer(conversation)[0].startswith("It is on Friday")


def test_every_chat_is_told_the_coming_week():
    from datetime import timedelta
    from primnox2.context import service as context

    def told(**how) -> str:
        return "\n".join(str(m["content"]) for m in context.build(turns.create_conversation("a", **how)["id"], "hello").messages)
    assert "On the user's calendar" not in told()
    now = agenda.local_now()
    for n, name in ((1, "Dentist"), (3, "Market"), (30, "Far away")):
        agenda.create(name, (now + timedelta(days=n)).isoformat(), location="MG Road" if n == 1 else None)
    agenda.create("Pills", (now + timedelta(hours=1)).isoformat(), repeat="daily")
    said = told()
    assert "Dentist, at MG Road" in said and "Market" in said and "Far away" not in said
    assert said.count("Pills") == 1 and "Pills (every day)" in said
    assert "Dentist" not in told(incognito=True) and "Dentist" not in told(memory_off=True)


# ── the odd ones: the model decides, and is given what it needs to ───────────
# Fourteen things people say, tried with Qwen 3.5 4B over the real service on 2026-12-25. What the app got in the way of:

def week(**more) -> dict:
    """Two dinners and a class, and what they are called."""
    return {"meera": agenda.create("Dinner with Meera", "2027-03-05T20:00", location="Ritz"),
            "team": agenda.create("Team dinner", "2027-03-12T19:00"),
            "class": agenda.create("Guitar class", "2027-03-02T18:00", repeat="weekly"), **more}


@pytest.fixture
def march(monkeypatch):
    from datetime import datetime
    now = datetime(2027, 3, 1, 9, 0).astimezone()
    monkeypatch.setattr(agenda, "local_now", lambda: now)


@pytest.mark.parametrize("said,which", [
    ("Dinner with Meera", "meera"), ("dinner with meera", "meera"), ("Fri 5 Mar 20:00 Dinner with Meera, at Ritz", "meera"),
    ("meera", "meera"), ("team dinner", "team"), ("dinner on friday 12 march", "team"), ("the dinner at Ritz", "meera"),
    ("guitar class", "class"), ("guitar", "class"),
])
def test_an_event_is_meant_by_its_name(march, said, which):
    e = week()[which]
    out = runtime.execute("calendar_update", {"event_id": said, "notes": "bring the book"}, CTX)
    assert out["status"] == "success", out["output"]
    assert agenda.get(e["id"].split("@")[0]) is not None and e["title"] in out["output"]


def test_two_that_fit_are_shown_and_none_is_changed(march):
    both = week()
    out = runtime.execute("calendar_update", {"event_id": "dinner", "start": "9pm"}, CTX)
    assert out["status"] == "error" and both["meera"]["id"] in out["output"] and both["team"]["id"] in out["output"]
    assert "Decide which" in out["output"] and agenda.get(both["meera"]["id"])["start"][11:16] == "20:00"


def test_none_that_fits_says_what_there_is(march):
    both = week()
    out = runtime.execute("calendar_update", {"event_id": "dentist", "start": "9pm"}, CTX)
    assert out["status"] == "error" and "nothing was changed" in out["output"] and both["meera"]["id"] in out["output"]


def test_a_name_is_asked_about_as_the_event_it_is(march):
    from primnox2.tools import registry
    week()
    prompt = registry.get("calendar_delete").prompt
    assert "Dinner with Meera" in prompt({"event_id": "dinner with meera"}) and "the others stay" in prompt({"event_id": "guitar class"})


def test_several_changes_go_in_one_step_and_what_was_listed_is_whole(conversation, monkeypatch):
    a, b = agenda.create("Dentist", "2027-03-05T10:00"), agenda.create("Dinner", "2027-03-05T20:00")
    move = '<tool name="calendar_update">{{"event_id": "{}", "start": "{}"}}</tool>'
    sent = script(monkeypatch, '<tool name="calendar_events">{"from": "2027-03-05", "to": "2027-03-05"}</tool>',
                  move.format(a["id"], "2027-03-05T11:00") + "\n" + move.format(b["id"], "2027-03-05T21:00"), "Both are an hour later.")
    assert wait_for_turn(run_turn(conversation, "push everything on friday 5 march back an hour")) == "completed"
    assert a["id"] in sent[1][-1]["content"] and b["id"] in sent[1][-1]["content"] and "truncated" not in sent[1][-1]["content"]
    assert [agenda.get(e["id"])["start"][11:16] for e in (a, b)] == ["11:00", "21:00"] and len(sent) == 3


def test_several_done_and_then_silence_are_all_said(conversation, monkeypatch):
    add = '<tool name="calendar_add">{{"title": "{}", "start": "{}"}}</tool>'
    script(monkeypatch, add.format("Van", "2027-03-05T09:00") + add.format("Class", "2027-03-09T18:00"), busy())
    assert wait_for_turn(run_turn(conversation, "van friday, class tuesday")) == "completed"
    assert "Van, Friday 5 March" in answer(conversation)[0] and "Class, Tuesday 9 March" in answer(conversation)[0]


def test_forget_looks_beyond_memory():
    todos.add(["Book the van"])
    out = runtime.execute("forget_memory", {"query": "van"}, CTX)
    assert "Book the van" in out["output"] and "you decide" in out["output"] and len(todos.open_()) == 1
    assert "kept elsewhere" not in runtime.execute("forget_memory", {"query": "zebra"}, CTX)["output"]


@pytest.mark.parametrize("reply,promised", [
    ("I'll add it to your calendar as a tentative event.", True), ("I’ll add that to your calendar.", True), ("Sure, I'll remind you.", True),
    ("Let me move it.", True), ("I'll take the boxes off the list.", False),
    ("Tell me the time and I'll add it.", False), ("If it's settled, I'll add it to your calendar.", False), ("I'll add it to your calendar. Which day?", False),
    ("I'll keep that in mind.", False), ("I'll add a joke at the end.", False), ("Have fun at the beach!", False),
])
def test_what_is_promised_and_not_done(reply, promised):
    assert bool(scheduler._promised_to_keep(reply)) is promised


def test_an_idea_it_promised_to_keep_is_left_to_it(conversation, monkeypatch):
    sent = script(monkeypatch, "I'll add it to your calendar as a tentative event.", "Sounds good. Say so when it's settled, and it goes in.")
    assert wait_for_turn(run_turn(conversation, "maybe i'll go to the beach on saturday, not sure yet")) == "completed"
    assert "which you decide" in sent[1][-1]["content"] and answer(conversation)[0].startswith("Sounds good")


def test_which_of_them_is_never_said_for_it(conversation, monkeypatch):
    boxes, landlord, van = todos.add(["Buy boxes", "Tell the landlord", "Book the van"])
    sent = script(monkeypatch, f"Done: #{boxes['id']}, #{van['id']} marked as done; #{landlord['id']} is for you.",
                  f'<tool name="todo">{{"done": ["#{boxes["id"]}", "#{van["id"]}"]}}</tool>', "Two done. The landlord is left.")
    assert wait_for_turn(run_turn(conversation, "did everything on the list except the landlord")) == "completed"
    asked = sent[1][-1]["content"]
    assert "you decide" in asked and '{"done"' not in asked and "Tell the landlord" in asked
    assert [t["text"] for t in todos.open_()] == ["Tell the landlord"]


@pytest.mark.parametrize("reply,claimed", [
    ("Added drinks with Ravi on Friday 26 Dec at 8:00.", True), ("Added dentist appointment to calendar.", True), ("Done! I've moved it to 9pm.", True),
    ("Cancelled. See you Friday.", False), ("The museum added a room on Friday.", False), ("I haven't added it to your calendar.", False),
    ("Removed from the menu in 2020.", False), ("It was already added on Friday.", False),
])
def test_done_at_a_time_with_nothing_called(reply, claimed):
    got = scheduler._unbacked_claim(reply, "c", acted_on_screen=True, used_desktop=False, changed_document=True, saved_memory=True,
                                    any_tool_succeeded=False, changed_agenda=False, changed_todos=False)
    assert bool(got) is claimed
