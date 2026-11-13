"""Tasks and reminders: the stores, the schedule, firing, and the model's tools.

The firing tests call `reminders.fire_due(now=...)` with an explicit clock
rather than sleeping, and check both the rows and the `reminder.fired` event
the app is told about — a reminder that changed state without telling anyone
is the bug this subsystem exists to not have.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from primnox2.agenda import reminders, service, tasks
from primnox2.app import app
from primnox2.kernel.events import bus
from primnox2.storage import db
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext

CTX = ToolContext(job_id="job_test", turn_id=None, conversation_id=None)


def local(*args) -> datetime:
    return datetime(*args).astimezone()


@pytest.fixture(autouse=True)
def clean():
    # The background loop would fire these tests' fixed-date reminders on the
    # real clock; the tests fire them on their own clock instead.
    reminders.stop()

    def wipe():
        with db.tx() as c:
            c.execute("DELETE FROM tasks")
            c.execute("DELETE FROM reminders")
    wipe()
    yield
    wipe()


@pytest.fixture
def fired_events():
    seen: list[dict] = []
    sid = bus.subscribe(lambda e: seen.append(e) if e["kind"] == "reminder.fired" else None)
    yield seen
    bus.unsubscribe(sid)


# ── tasks ────────────────────────────────────────────────────────────────────
def test_a_task_with_a_due_day_and_one_with_a_due_time():
    day = tasks.create("Pay rent", due="2026-12-01", list_name="Home", priority="urgent")
    timed = tasks.create("Submit DBMS assignment", due="2026-11-14T19:00")
    assert day["due"] == "2026-12-01" and day["due_all_day"] and day["priority"] == "high"
    assert day["list"] == "Home"
    assert timed["due"].startswith("2026-11-14T19:00") and not timed["due_all_day"]
    assert tasks.create("No date")["due"] is None


@pytest.mark.parametrize("bad, message", [
    ({"title": "  "}, "needs a title"),
    ({"title": "x", "due": "next tuesday"}, "isn't a date"),
    ({"title": "x", "priority": "asap"}, "isn't one of low, normal, high"),
])
def test_bad_tasks_are_refused(bad, message):
    with pytest.raises(tasks.TaskError, match=message):
        tasks.create(bad.pop("title"), **bad)


def test_views_sort_overdue_first_and_separate_done():
    now = local(2026, 11, 13, 12, 0)
    late = tasks.create("Late", due="2026-11-12T09:00")
    today_day = tasks.create("Today, any time", due="2026-11-13")
    today_timed = tasks.create("Today at 3", due="2026-11-13T15:00")
    later = tasks.create("Next week", due="2026-11-19")
    far = tasks.create("Next month", due="2026-12-20")
    undated = tasks.create("Someday")
    done = tasks.set_done(tasks.create("Finished")["id"])

    ids = lambda ts: [t["id"] for t in ts]
    assert ids(tasks.query("open", now=now)) == [late["id"], today_timed["id"], today_day["id"], later["id"],
                                                  far["id"], undated["id"]]
    assert ids(tasks.query("today", now=now)) == [late["id"], today_timed["id"], today_day["id"]]
    assert ids(tasks.query("overdue", now=now)) == [late["id"]]
    assert ids(tasks.query("upcoming", now=now, days=7)) == [late["id"], today_timed["id"], today_day["id"],
                                                              later["id"]]
    assert ids(tasks.query("done", now=now)) == [done["id"]]
    # A due DAY is not overdue until the day is over.
    assert not tasks.overdue(today_day, now) and tasks.overdue(late, now)


def test_update_changes_only_what_is_passed_and_can_clear_the_due_date():
    t = tasks.create("Draft", due="2026-11-20", notes="outline", priority="low")
    t = tasks.update(t["id"], title="Draft v2")
    assert (t["title"], t["due"], t["notes"], t["priority"]) == ("Draft v2", "2026-11-20", "outline", "low")
    t = tasks.update(t["id"], clear_due=True, list_name="inbox")
    assert t["due"] is None and t["list"] is None


def test_completing_or_deleting_a_task_cancels_its_reminders_and_delete_is_undoable():
    now = service.local_now()
    t = tasks.create("Call the bank")
    r = reminders.create(None, in_minutes=30, task_id=t["id"], now=now)
    assert r["text"] == "Call the bank" and r["task_title"] == "Call the bank"
    tasks.set_done(t["id"])
    assert reminders.get(r["id"])["status"] == "cancelled"
    assert tasks.set_done(t["id"], False)["done"] is False

    r2 = reminders.create("ring them", in_minutes=30, task_id=t["id"], now=now)
    tasks.delete(t["id"])
    assert tasks.get(t["id"]) is None and reminders.get(r2["id"])["status"] == "cancelled"
    assert tasks.query("all") == []
    assert tasks.restore(t["id"])["title"] == "Call the bank"


def test_lists_count_open_tasks():
    tasks.create("a", list_name="College")
    tasks.create("b", list_name="college")
    tasks.set_done(tasks.create("c", list_name="College")["id"])
    tasks.create("d")
    names = {(l["name"], l["open"]) for l in tasks.lists()}
    assert ("Inbox", 1) in names
    assert sum(n for name, n in names if name.lower() == "college") == 2
    assert [t["title"] for t in tasks.query("open", list_name="COLLEGE")] == ["a", "b"]
    assert [t["title"] for t in tasks.query("open", list_name="Inbox")] == ["d"]


# ── the schedule ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("repeat, anchor, after, expected", [
    ("daily", (2026, 11, 13, 9), (2026, 11, 13, 12), (2026, 11, 14, 9)),
    ("daily", (2026, 11, 13, 9), (2026, 11, 13, 8), (2026, 11, 13, 9)),
    # Friday 9:00 → after Friday noon, the next weekday is Monday.
    ("weekdays", (2026, 11, 13, 9), (2026, 11, 13, 12), (2026, 11, 16, 9)),
    # An anchor on a Saturday starts on the Monday after it.
    ("weekdays", (2026, 11, 14, 9), (2026, 11, 13, 12), (2026, 11, 16, 9)),
    ("weekly", (2026, 11, 13, 9), (2026, 11, 20, 9, 0, 1), (2026, 11, 27, 9)),
    # The 31st in a 30-day month is its last day, and back to the 31st after.
    ("monthly", (2026, 10, 31, 9), (2026, 11, 1), (2026, 11, 30, 9)),
    ("monthly", (2026, 10, 31, 9), (2026, 11, 30, 10), (2026, 12, 31, 9)),
    ("monthly", (2026, 1, 31, 9), (2026, 2, 1), (2026, 2, 28, 9)),
])
def test_next_occurrence(repeat, anchor, after, expected):
    assert reminders.next_occurrence(local(*anchor), repeat, local(*after)) == local(*expected)


def test_a_daily_reminder_keeps_its_wall_clock_time():
    # Whatever this machine's zone does over the next year (DST or not), the
    # local hour stays put — the schedule is never "add 24 hours".
    anchor = local(2026, 3, 1, 9, 30)
    t = anchor
    for _ in range(366):
        t = reminders.next_occurrence(anchor, "daily", t)
        assert (t.hour, t.minute) == (9, 30)


# ── reminders ────────────────────────────────────────────────────────────────
def test_a_reminder_needs_a_future_time_and_text():
    now = local(2026, 11, 13, 12, 0)
    with pytest.raises(reminders.ReminderError, match="has already passed"):
        reminders.create("x", at="2026-11-13T11:00", now=now)
    with pytest.raises(reminders.ReminderError, match="needs a time"):
        reminders.create("x", now=now)
    with pytest.raises(reminders.ReminderError, match="needs some text"):
        reminders.create("", in_minutes=5, now=now)
    with pytest.raises(reminders.ReminderError, match="not both"):
        reminders.create("x", at="2026-11-14T09:00", in_minutes=5, now=now)
    with pytest.raises(reminders.ReminderError, match="isn't one of"):
        reminders.create("x", in_minutes=5, repeat="hourly", now=now)
    # A bare day means 09:00 that day.
    assert reminders.create("x", at="2026-11-14", now=now)["at"].startswith("2026-11-14T09:00")


def test_a_repeating_reminder_whose_time_passed_today_starts_tomorrow():
    now = local(2026, 11, 13, 12, 0)
    r = reminders.create("Stand-up", at="2026-11-13T09:00", repeat="every day", now=now)
    assert r["repeat"] == "daily" and r["at"].startswith("2026-11-14T09:00")


def test_firing_marks_the_row_and_announces_it_once(fired_events):
    now = local(2026, 11, 13, 12, 0)
    r = reminders.create("Drink water", in_minutes=10, now=now)
    assert reminders.fire_due(now=now) == []                      # not due yet
    fired = reminders.fire_due(now=now + timedelta(minutes=10))
    assert [f["reminder_id"] for f in fired] == [r["id"]] and fired[0]["late"] is False
    assert [e["payload"]["reminder_id"] for e in fired_events] == [r["id"]]
    assert fired_events[0]["scope"] == "system" and fired_events[0]["sequence"] is not None
    row = reminders.get(r["id"])
    assert row["status"] == "done" and row["alert"] and row["fire_count"] == 1
    assert reminders.fire_due(now=now + timedelta(hours=1)) == []   # never twice
    assert [a["id"] for a in reminders.query("alerts")] == [r["id"]]
    reminders.dismiss(r["id"])
    assert reminders.query("alerts") == []


def test_a_reminder_missed_while_off_fires_once_late_and_a_repeating_one_skips_ahead(fired_events):
    created = local(2026, 11, 10, 8, 0)
    once = reminders.create("Once", at="2026-11-10T09:00", now=created)
    daily = reminders.create("Daily", at="2026-11-10T09:00", repeat="daily", now=created)
    # The app was closed for three days.
    back = local(2026, 11, 13, 12, 0)
    fired = {f["reminder_id"]: f for f in reminders.fire_due(now=back)}
    assert set(fired) == {once["id"], daily["id"]} and all(f["late"] for f in fired.values())
    assert len(fired_events) == 2
    nxt = reminders.get(daily["id"])
    assert nxt["status"] == "pending" and nxt["at"].startswith("2026-11-14T09:00") and nxt["fire_count"] == 1


def test_snooze_a_repeating_reminder_keeps_its_schedule():
    now = local(2026, 11, 13, 8, 0)
    r = reminders.create("Pills", at="2026-11-13T09:00", repeat="daily", now=now)
    reminders.fire_due(now=local(2026, 11, 13, 9, 0))
    snoozed = reminders.snooze(r["id"], 15, now=local(2026, 11, 13, 9, 1))
    assert snoozed["at"].startswith("2026-11-13T09:16") and not snoozed["alert"]
    reminders.fire_due(now=local(2026, 11, 13, 9, 16))
    assert reminders.get(r["id"])["at"].startswith("2026-11-14T09:00")


def test_update_rearms_and_cancel_stops_it(fired_events):
    now = local(2026, 11, 13, 12, 0)
    r = reminders.create("Gym", in_minutes=5, now=now)
    reminders.fire_due(now=now + timedelta(minutes=5))
    again = reminders.update(r["id"], at="2026-11-14T18:00", now=now + timedelta(minutes=6))
    assert again["status"] == "pending" and again["at"].startswith("2026-11-14T18:00")
    reminders.cancel(r["id"])
    assert reminders.fire_due(now=local(2026, 11, 15)) == [] and len(fired_events) == 1


def test_the_loop_fires_a_due_reminder_on_its_own(fired_events):
    reminders.stop()
    with db.tx() as c:   # due a second ago, written directly so no clock is faked
        ts = service.now_ms()
        c.execute("INSERT INTO reminders (id,text,fire_at,anchor_at,status,created_at,updated_at)"
                  " VALUES ('rem_loop','loop',?,?,'pending',?,?)", (ts - 1000, ts - 1000, ts, ts))
    reminders.start()
    try:
        deadline = service.now_ms() + 5000
        while not fired_events and service.now_ms() < deadline:
            reminders._wake.wait(0.05)
    finally:
        assert reminders.stop()
    assert [e["payload"]["reminder_id"] for e in fired_events] == ["rem_loop"]


# ── tools ────────────────────────────────────────────────────────────────────
def test_task_tools_round_trip():
    added = runtime.execute("task_add", {"title": "Finish DBMS assignment", "due": "2026-11-14T19:00",
                                          "list": "College", "priority": "high"}, CTX)
    assert added["status"] == "success" and "Finish DBMS assignment" in added["output"]
    task_id = tasks.query("all")[0]["id"]
    assert task_id in added["output"]

    listed = runtime.execute("task_list", {"view": "all"}, CTX)["output"]
    assert "Now:" in listed and "Finish DBMS assignment" in listed and "College" in listed

    moved = runtime.execute("task_update", {"task_id": task_id, "due": "2026-11-15"}, CTX)
    assert moved["status"] == "success" and tasks.get(task_id)["due"] == "2026-11-15"

    done = runtime.execute("task_complete", {"task_id": task_id}, CTX)
    assert done["status"] == "success" and tasks.get(task_id)["done"]
    assert runtime.execute("task_complete", {"task_id": task_id, "done": False}, CTX)["status"] == "success"
    assert runtime.execute("task_delete", {"task_id": task_id}, CTX)["status"] == "success"
    assert tasks.get(task_id) is None
    missing = runtime.execute("task_complete", {"task_id": "task_nope"}, CTX)
    assert missing["status"] == "error" and "Nothing was changed" in missing["output"]


def test_task_add_with_a_reminder_creates_both():
    out = runtime.execute("task_add", {"title": "Renew passport", "remind_in_minutes": 60}, CTX)
    assert out["status"] == "success" and "Reminder" in out["output"]
    task = tasks.query("all")[0]
    assert [r["task_id"] for r in reminders.query("pending")] == [task["id"]]


def test_task_add_with_a_bad_reminder_adds_nothing():
    out = runtime.execute("task_add", {"title": "x", "remind_at": "2001-01-01T09:00"}, CTX)
    assert out["status"] == "error" and "Nothing was added" in out["output"]
    assert tasks.query("all") == [] and reminders.query("all") == []


def test_reminder_tools_round_trip():
    set_ = runtime.execute("reminder_add", {"text": "Stretch", "in_minutes": 20}, CTX)
    assert set_["status"] == "success" and "in 20 min" in set_["output"]
    rid = reminders.query("pending")[0]["id"]
    listed = runtime.execute("reminder_list", {}, CTX)["output"]
    assert "Stretch" in listed and rid in listed and "Now:" in listed
    moved = runtime.execute("reminder_update", {"reminder_id": rid, "repeat": "weekdays"}, CTX)
    assert moved["status"] == "success" and reminders.get(rid)["repeat"] == "weekdays"
    assert runtime.execute("reminder_cancel", {"reminder_id": rid}, CTX)["status"] == "success"
    assert reminders.get(rid)["status"] == "cancelled"
    bad = runtime.execute("reminder_add", {"text": "x", "at": "yesterday"}, CTX)
    assert bad["status"] == "error" and "Nothing was set" in bad["output"]


# ── HTTP ─────────────────────────────────────────────────────────────────────
@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_http_tasks_crud(client):
    created = client.post("/todos", json={"title": "Buy milk", "due": "2026-11-20", "list": "Home"}).json()
    assert created["due"] == "2026-11-20" and created["list"] == "Home"
    assert client.post("/todos", json={"title": ""}).status_code == 400
    listed = client.get("/todos", params={"view": "all"}).json()
    assert [t["title"] for t in listed["tasks"]] == ["Buy milk"] and {"name": "Home", "open": 1} in listed["lists"]
    patched = client.patch(f"/todos/{created['id']}", json={"done": True}).json()
    assert patched["done"] is True
    patched = client.patch(f"/todos/{created['id']}", json={"due": None}).json()
    assert patched["due"] is None
    assert client.patch("/todos/task_missing", json={"title": "x"}).status_code == 404
    assert client.delete(f"/todos/{created['id']}").status_code == 200
    assert client.delete(f"/todos/{created['id']}").status_code == 404
    assert client.post(f"/todos/{created['id']}/restore").json()["title"] == "Buy milk"
    due = client.get("/todos/due", params={"start": "2026-11-01T00:00", "end": "2026-12-01T00:00"}).json()
    assert due["tasks"] == []          # it was finished above; the calendar shows only open ones


def test_http_reminders(client):
    r = client.post("/reminders", json={"text": "Call mum", "in_minutes": 30}).json()
    assert r["status"] == "pending"
    assert client.post("/reminders", json={"text": "x", "at": "2001-01-01T00:00"}).status_code == 400
    assert [x["id"] for x in client.get("/reminders").json()["reminders"]] == [r["id"]]
    snoozed = client.post(f"/reminders/{r['id']}/snooze", json={"minutes": 5}).json()
    assert snoozed["status"] == "pending"
    assert client.post(f"/reminders/{r['id']}/dismiss").status_code == 200
    assert client.delete(f"/reminders/{r['id']}").json()["status"] == "cancelled"
    assert client.delete("/reminders/rem_missing").status_code == 404


# ── claims the scheduler believes only with a tool behind them ───────────────
# A model that says "I'll remind you at 6" and calls nothing has set nothing,
# and the person finds out at 6:05. These run whole scripted turns through the
# scheduler, the way a reply really reaches the screen.
def _final_text(conversation_id: str, turn_id: str) -> str:
    from primnox2.chat import turns
    row = next(t for t in turns.get_history(conversation_id) if t["turn_id"] == turn_id)
    return (row.get("assistant_message") or {}).get("text") or ""


@pytest.mark.parametrize("claim", [
    "Done! I'll remind you at 6pm to call your mum.",
    "Reminder set for tomorrow morning.",
    "I've set a reminder for 9am.",
    "I've added 'finish the essay' to your tasks.",
    "Your task has been added for Friday.",
    "I've marked it as done.",
    # Said by free/gemini-3.8-flash with no tool called; the task stayed open.
    "Marked the DBMS assignment as done. Was there anything else on the College list?",
    "That one's now marked complete.",
])
def test_a_task_or_reminder_claimed_without_its_tool_is_challenged(conversation, scripted, claim):
    from conftest import run_turn, wait_for_turn
    state = scripted(claim, "I haven't set that up yet.")
    tid = run_turn(conversation, "remind me at 6 to call mum and add the essay to my tasks")
    assert wait_for_turn(tid) == "completed"
    text = _final_text(conversation, tid)
    assert claim not in text and "haven't set that up" in text and state["n"] == 2


def test_a_calendar_add_does_not_back_a_reminder_claim(conversation, scripted):
    """Added without `remind_minutes_before`, the event has no reminder, so this half of the reply is false."""
    from conftest import run_turn, wait_for_turn
    state = scripted('<tool name="calendar_add">\n{"title": "Dentist", "start": "2026-11-27T15:00"}\n</tool>',
                     "Added the dentist to your calendar, and I'll remind you an hour before.",
                     "Added the dentist to your calendar. No reminder is set.")
    tid = run_turn(conversation, "dentist on the 27th at 3, remind me an hour before")
    assert wait_for_turn(tid) == "completed"
    assert "No reminder is set" in _final_text(conversation, tid) and state["n"] == 3


def test_a_calendar_add_with_its_reminder_backs_the_claim(conversation, scripted):
    from conftest import run_turn, wait_for_turn
    from primnox2.agenda import service as agenda
    state = scripted('<tool name="calendar_add">\n{"title": "Dentist", "start": "2026-11-27T15:00", "remind_minutes_before": 60}\n</tool>',
                     "Added the dentist to your calendar, and I'll remind you an hour before.")
    tid = run_turn(conversation, "dentist on the 27th at 3, remind me an hour before")
    assert wait_for_turn(tid) == "completed"
    assert "I'll remind you an hour before" in _final_text(conversation, tid) and state["n"] == 2
    [rem] = reminders.query("pending")
    assert agenda.get(rem["event_id"])["remind_minutes_before"] == 60


def test_a_real_reminder_and_task_back_their_claims(conversation, scripted):
    from conftest import run_turn, wait_for_turn
    state = scripted(
        '<tool name="task_add">\n{"title": "Finish the essay", "due": "2026-11-27", "remind_in_minutes": 90}\n</tool>',
        "I've added 'Finish the essay' to your tasks and I'll remind you in 90 minutes.")
    tid = run_turn(conversation, "add finish the essay for the 27th and remind me in 90 minutes")
    assert wait_for_turn(tid) == "completed"
    assert "I'll remind you in 90 minutes" in _final_text(conversation, tid) and state["n"] == 2
    task = tasks.query("all")[0]
    assert task["title"] == "Finish the essay"
    assert [r["task_id"] for r in reminders.query("pending")] == [task["id"]]


def test_a_task_without_a_reminder_does_not_back_a_reminder_claim(conversation, scripted):
    from conftest import run_turn, wait_for_turn
    state = scripted('<tool name="task_add">\n{"title": "Pay rent"}\n</tool>',
                     "Added to your tasks, and I'll remind you on the 1st.",
                     "Added 'Pay rent' to your tasks; I haven't set a reminder.")
    tid = run_turn(conversation, "add pay rent and remind me on the 1st")
    assert wait_for_turn(tid) == "completed"
    assert "haven't set a reminder" in _final_text(conversation, tid) and state["n"] == 3


@pytest.mark.parametrize("reply", [
    "You have no reminders set.",                          # a read
    "I haven't set a reminder for that.",                  # a denial
    "That reminder was already set yesterday.",            # an earlier turn
    "Want me to add it to your tasks?",                    # an offer
    "Should I mark it as done?",                           # a question
    "I haven't marked it done yet.",                       # a denial
])
def test_task_and_reminder_replies_that_claim_nothing_new_are_left_alone(conversation, scripted, reply):
    from conftest import run_turn, wait_for_turn
    state = scripted(reply)
    tid = run_turn(conversation, "what reminders do I have?")
    assert wait_for_turn(tid) == "completed"
    assert reply in _final_text(conversation, tid) and state["n"] == 1


def test_privacy_placeholders_are_stored_as_the_real_text():
    """A cloud model saw §FIRSTNAME_1§; the reminder on this device says the name."""
    real = {"§FIRSTNAME_1§": "Priya"}
    ctx = ToolContext(job_id="job_test", rehydrate=lambda s: "".join(
        real.get(part, part) for part in __import__("re").split(r"(§[A-Z_]+\d+§)", s)))
    runtime.execute("reminder_add", {"text": "Call §FIRSTNAME_1§", "in_minutes": 30}, ctx)
    runtime.execute("task_add", {"title": "Gift for §FIRSTNAME_1§", "notes": "ask §FIRSTNAME_1§'s sister"}, ctx)
    assert reminders.query("pending")[0]["text"] == "Call Priya"
    task = tasks.query("all")[0]
    assert (task["title"], task["notes"]) == ("Gift for Priya", "ask Priya's sister")


def test_http_null_list_moves_a_task_back_to_the_inbox(client):
    created = client.post("/todos", json={"title": "x", "list": "College"}).json()
    assert client.patch(f"/todos/{created['id']}", json={"title": "y"}).json()["list"] == "College"
    assert client.patch(f"/todos/{created['id']}", json={"list": None}).json()["list"] is None


# What free/gemini-3.8-flash actually sent for "every weekday at 9:30 remind me
# about stand-up", one refused call after another. Each one means one thing.
@pytest.mark.parametrize("args", [
    {"repeat": "every weekday", "at": "2026-11-16T09:30"},
    {"repeat": "every weekday at 9:30", "at": "2026-11-16T09:30"},
    {"repeat": "weekdays", "at": "09:30"},
    {"repeat": "every weekday", "at": "9:30am"},
    # The third run: a minute from now was only there to satisfy "needs a time".
    {"repeat": "weekdays at 09:30", "in_minutes": 1},
    {"repeat": "every weekday at 9:30am"},
])
def test_what_a_real_model_sent_for_every_weekday_at_930(args):
    now = local(2026, 11, 13, 12, 0)          # a Friday
    r = reminders.create("stand-up", now=now, **args)
    assert r["repeat"] == "weekdays" and r["at"].startswith("2026-11-16T09:30")


@pytest.mark.parametrize("at, expected", [
    ("09:30", (2026, 11, 14, 9, 30)),         # already past today: tomorrow
    ("6pm", (2026, 11, 13, 18, 0)),
    ("6:15 PM", (2026, 11, 13, 18, 15)),
    ("12am", (2026, 11, 14, 0, 0)),
])
def test_a_bare_time_is_the_next_time_the_clock_shows_it(at, expected):
    r = reminders.create("x", at=at, now=local(2026, 11, 13, 12, 0))
    assert r["fire_at"] == int(local(*expected).timestamp() * 1000)


def test_a_repeat_without_a_time_says_where_the_time_goes():
    out = runtime.execute("reminder_add", {"text": "stand-up", "repeat": "every weekday"}, CTX)
    assert out["status"] == "error" and "the first time it goes off" in out["output"]
    bad = runtime.execute("reminder_add", {"text": "x", "in_minutes": 5, "repeat": "hourly"}, CTX)
    assert "at=2026-11-16T09:30, repeat=weekdays" in bad["output"]
    assert reminders.query("all") == []


def test_completing_says_a_reminder_was_cancelled_only_when_one_was():
    plain = runtime.execute("task_add", {"title": "No reminder"}, CTX)
    tid = tasks.query("all")[0]["id"]
    out = runtime.execute("task_complete", {"task_id": tid}, CTX)["output"]
    assert "cancelled" not in out and "No reminder" in plain["output"]
    runtime.execute("task_add", {"title": "With one", "remind_in_minutes": 30}, CTX)
    tid2 = next(t["id"] for t in tasks.query("open") if t["title"] == "With one")
    assert "1 pending reminder cancelled." in runtime.execute("task_complete", {"task_id": tid2}, CTX)["output"]


def test_a_time_in_repeat_also_moves_an_existing_reminder():
    now = local(2026, 11, 13, 8, 0)
    r = reminders.create("gym", at="2026-11-13T18:00", repeat="daily", now=now)
    moved = reminders.update(r["id"], repeat="every day at 7pm", now=now)
    assert moved["repeat"] == "daily" and moved["at"].startswith("2026-11-13T19:00")


def test_results_name_the_day_so_a_friday_reminder_for_monday_is_not_tomorrow(monkeypatch):
    friday = local(2026, 11, 13, 12, 0)
    monkeypatch.setattr(service, "local_now", lambda: friday)
    out = runtime.execute("reminder_add", {"text": "stand-up", "at": "09:30", "repeat": "weekdays"}, CTX)["output"]
    assert "next goes off Monday 16 Nov 2026 09:30 (on Monday, in 2 days)" in out and "tomorrow" not in out
    out = runtime.execute("task_add", {"title": "Essay", "due": "2026-11-14T19:00"}, CTX)["output"]
    assert "due Sat 14 Nov 19:00 (tomorrow)" in out
    late = runtime.execute("task_add", {"title": "Lab", "due": "2026-11-12"}, CTX)["output"]
    assert "(yesterday, overdue)" in late


# ── subtasks and the board ───────────────────────────────────────────────────
def test_subtasks_live_in_their_parents_list_and_go_one_level_deep():
    parent = tasks.create("Launch Primnox", list_name="Primnox")
    step = tasks.create("Record the demo", parent_id=parent["id"])
    assert step["parent_id"] == parent["id"] and step["list"] == "Primnox"
    with pytest.raises(tasks.TaskError, match="one level deep"):
        tasks.create("Too deep", parent_id=step["id"])
    with pytest.raises(tasks.TaskError, match="no task"):
        tasks.create("Orphan", parent_id="task_missing")
    counted = {t["id"]: t["subtasks"] for t in tasks.with_subtask_counts(tasks.query("all"))}
    assert counted[parent["id"]] == [0, 1] and counted[step["id"]] == [0, 0]


def test_finishing_a_task_finishes_its_open_subtasks_and_their_reminders():
    now = service.local_now()
    parent = tasks.create("Move flat")
    a = tasks.create("Book van", parent_id=parent["id"])
    b = tasks.create("Pack books", parent_id=parent["id"])
    tasks.set_done(a["id"])
    r = reminders.create(None, in_minutes=60, task_id=b["id"], now=now)
    done = tasks.set_done(parent["id"])
    assert done["subtasks_finished"] == 1 and done["reminders_cancelled"] == 1
    assert tasks.get(b["id"])["done"] and reminders.get(r["id"])["status"] == "cancelled"


def test_deleting_a_task_takes_its_subtasks_and_restore_brings_back_those_only():
    parent = tasks.create("Trip")
    a = tasks.create("Tickets", parent_id=parent["id"])
    b = tasks.create("Visa", parent_id=parent["id"])
    tasks.delete(b["id"])                         # gone earlier, on its own
    gone = tasks.delete(parent["id"])
    assert gone["subtasks_deleted"] == 1 and tasks.get(a["id"]) is None
    tasks.restore(parent["id"])
    assert tasks.get(a["id"]) is not None and tasks.get(b["id"]) is None


def test_doing_is_an_open_started_task():
    t = tasks.create("Write report")
    assert tasks.set_doing(t["id"])["doing"] is True
    assert tasks.set_doing(t["id"], False)["doing"] is False
    done = tasks.set_done(tasks.set_doing(t["id"])["id"])
    assert done["done"] and not done["doing"]
    reopened = tasks.set_doing(t["id"])           # dragged back to Doing
    assert reopened["doing"] and not reopened["done"]


def test_subtask_and_doing_tools():
    runtime.execute("task_add", {"title": "Launch"}, CTX)
    parent = tasks.query("all")[0]["id"]
    out = runtime.execute("task_add", {"title": "Record demo", "parent_id": parent}, CTX)
    assert out["status"] == "success" and out["output"].startswith("Added subtask:")
    listed = runtime.execute("task_list", {}, CTX)["output"]
    assert "Launch · 0/1 subtasks done" in listed and "\n    - [" in listed and "Record demo" in listed
    started = runtime.execute("task_update", {"task_id": parent, "doing": "true"}, CTX)
    assert "(doing) Launch" in started["output"]
    finished = runtime.execute("task_complete", {"task_id": parent}, CTX)["output"]
    assert "Its 1 open subtask marked done too." in finished


def test_http_subtasks_and_doing(client):
    parent = client.post("/todos", json={"title": "Exam prep"}).json()
    sub = client.post("/todos", json={"title": "Past papers", "parent_id": parent["id"]}).json()
    assert sub["parent_id"] == parent["id"]
    assert [t["title"] for t in client.get(f"/todos/{parent['id']}/subtasks").json()["tasks"]] == ["Past papers"]
    row = next(t for t in client.get("/todos").json()["tasks"] if t["id"] == parent["id"])
    assert row["subtasks"] == [0, 1]
    assert client.patch(f"/todos/{parent['id']}", json={"doing": True}).json()["doing"] is True
    assert client.get("/todos/task_missing/subtasks").status_code == 404
