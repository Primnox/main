"""Links between items, reminders that belong to calendar events, and today.

Everything a person keeps in Primnox (tasks, events, reminders, notes, chats)
should lead to whatever it belongs with: linked by hand or by the model, the
chat it was made in, its reminders and steps.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from primnox2.agenda import reminders, service as agenda, tasks
from primnox2.app import app
from primnox2.chat import turns
from primnox2.links import service as links
from primnox2.storage import db
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext
from primnox2.workspaces import service as workspaces

CTX = ToolContext(job_id="job_test", turn_id=None, conversation_id=None)


def local(*args) -> datetime:
    return datetime(*args).astimezone()


@pytest.fixture(autouse=True)
def clean():
    reminders.stop()

    def wipe():
        with db.tx() as c:
            for table in ("links", "tasks", "reminders", "calendar_events"):
                c.execute(f"DELETE FROM {table}")
    wipe()
    yield
    wipe()


def future(days=3, hour=15):
    d = datetime.now().astimezone() + timedelta(days=days)
    return d.replace(hour=hour, minute=0, second=0, microsecond=0)


# ── links ────────────────────────────────────────────────────────────────────
def test_a_link_reads_from_both_ends_once():
    task = tasks.create("Prepare slides")
    event = agenda.create("Project review", future().isoformat(timespec="minutes"))
    links.link(task["id"], event["id"])
    links.link(event["id"], task["id"])                       # the same pair: one row
    assert db.connect().execute("SELECT COUNT(*) FROM links").fetchone()[0] == 1
    assert [(i["kind"], i["title"], i["how"]) for i in links.linked(task["id"])] == [("event", "Project review", "linked")]
    assert [i["title"] for i in links.linked(event["id"])] == ["Prepare slides"]
    assert links.unlink(event["id"], task["id"]) and links.linked(task["id"]) == []


@pytest.mark.parametrize("a, b, message", [
    ("task_x", "task_x", "itself"),
    ("google:abc", "task_x", "Google Calendar events can't be linked"),
    ("banana", "task_x", "isn't the id of"),
])
def test_bad_links_are_refused(a, b, message):
    with pytest.raises(links.LinkError, match=message):
        links.link(a, b)


def test_a_link_to_something_deleted_disappears():
    task = tasks.create("Call the venue")
    event = agenda.create("Wedding", future().isoformat(timespec="minutes"))
    links.link(task["id"], event["id"])
    agenda.delete(event["id"])
    assert links.linked(task["id"]) == []
    assert db.connect().execute("SELECT COUNT(*) FROM links").fetchone()[0] == 0     # swept when read


def test_facts_are_links_too_steps_reminders_and_the_chat_it_was_made_in():
    conv = turns.create_conversation("Planning")["id"]
    turn = turns.create_turn(conv, "plan the move")
    parent = tasks.create("Move flat", origin_turn_id=turn["turn_id"])
    step = tasks.create("Book van", parent_id=parent["id"])
    rem = reminders.create(None, in_minutes=60, task_id=parent["id"])
    note = workspaces.create("markdown", "Moving checklist", {"note.md": "- boxes"}, origin_turn_id=turn["turn_id"])
    found = {(i["id"], i["how"]) for i in links.linked(parent["id"])}
    assert {(step["id"], "step"), (rem["id"], "reminder"), (conv, "made_in")} <= found
    assert (parent["id"], "part_of") in {(i["id"], i["how"]) for i in links.linked(step["id"])}
    assert (parent["id"], "about") in {(i["id"], i["how"]) for i in links.linked(rem["id"])}
    made_here = {i["id"] for i in links.linked(conv) if i["how"] == "made_here"}
    assert {parent["id"], note["workspace_id"]} <= made_here


def test_search_finds_items_of_every_kind():
    tasks.create("Quarterly report draft")
    agenda.create("Quarterly review", future().isoformat(timespec="minutes"))
    reminders.create("Quarterly numbers due", in_minutes=30)
    kinds = {i["kind"] for i in links.search("quarterly")}
    assert {"task", "event", "reminder"} <= kinds and links.search("  ") == []


def test_search_lists_an_event_once_not_again_as_its_own_reminder():
    event = agenda.create("Physics viva", future().isoformat(timespec="minutes"))
    reminders.set_for_event(event, 15)
    assert [i["id"] for i in links.search("physics viva")] == [event["id"]]


# ── event reminders ──────────────────────────────────────────────────────────
def test_an_event_reminder_moves_with_the_event_and_goes_with_it():
    start = future(days=2, hour=15)
    event = agenda.create("Dentist", start.isoformat(timespec="minutes"))
    rem = reminders.set_for_event(event, 30)
    assert rem["fire_at"] == int((start - timedelta(minutes=30)).timestamp() * 1000) and rem["event_id"] == event["id"]
    assert agenda.get(event["id"])["remind_minutes_before"] == 30
    later = start + timedelta(days=1, hours=2)
    agenda.update(event["id"], start=later.isoformat(timespec="minutes"), title="Dentist (moved)")
    moved = reminders.get(rem["id"])
    assert moved["fire_at"] == int((later - timedelta(minutes=30)).timestamp() * 1000) and moved["text"] == "Dentist (moved)"
    agenda.delete(event["id"])
    assert reminders.get(rem["id"])["status"] == "cancelled"


def test_one_reminder_per_event_and_none_removes_it():
    event = agenda.create("Standup", future().isoformat(timespec="minutes"))
    reminders.set_for_event(event, 10)
    reminders.set_for_event(event, 5)
    assert [r["before_min"] for r in reminders.query("pending")] == [5]
    reminders.set_for_event(event, None)
    assert reminders.query("pending") == [] and agenda.get(event["id"])["remind_minutes_before"] is None


def test_an_all_day_event_reminder_counts_back_from_nine():
    day = future(days=4).date()
    event = agenda.create("Holiday", day.isoformat(), all_day=True)
    rem = reminders.set_for_event(event, 60)
    assert datetime.fromtimestamp(rem["fire_at"] / 1000).astimezone().hour == 8


def test_a_reminder_for_an_event_already_started_is_refused():
    soon = datetime.now().astimezone() + timedelta(minutes=10)
    event = agenda.create("Call", soon.isoformat(timespec="minutes"))
    with pytest.raises(reminders.ReminderError, match="already past"):
        reminders.set_for_event(event, 60)


# ── tools ────────────────────────────────────────────────────────────────────
def test_calendar_add_with_a_reminder_sets_both_or_neither():
    start = future(days=1, hour=11).isoformat(timespec="minutes")
    out = runtime.execute("calendar_add", {"title": "Lab viva", "start": start, "remind_minutes_before": 15}, CTX)
    assert out["status"] == "success" and "reminder 15 min before" in out["output"] and out["reminder_set"]
    soon = (datetime.now().astimezone() + timedelta(minutes=5)).isoformat(timespec="minutes")
    bad = runtime.execute("calendar_add", {"title": "Too late", "start": soon, "remind_minutes_before": 60}, CTX)
    assert bad["status"] == "error" and "Nothing was added" in bad["output"]
    assert [e["title"] for e in agenda.in_range(local(2000, 1, 1), local(2100, 1, 1))] == ["Lab viva"]


def test_calendar_update_can_change_or_remove_the_reminder():
    event = agenda.create("Gym", future().isoformat(timespec="minutes"))
    out = runtime.execute("calendar_update", {"event_id": event["id"], "remind_minutes_before": "20"}, CTX)
    assert out["reminder_set"] and agenda.get(event["id"])["remind_minutes_before"] == 20
    runtime.execute("calendar_update", {"event_id": event["id"], "remind_minutes_before": -1}, CTX)
    assert agenda.get(event["id"])["remind_minutes_before"] is None


def test_link_tools():
    task = tasks.create("Slides")
    event = agenda.create("Review", future().isoformat(timespec="minutes"))
    out = runtime.execute("link_items", {"first_id": task["id"], "second_id": event["id"]}, CTX)
    assert out["status"] == "success" and "Review" in out["output"]
    listed = runtime.execute("linked_items", {"item_id": task["id"]}, CTX)["output"]
    assert event["id"] in listed and "event: Review" in listed
    assert runtime.execute("link_items", {"first_id": task["id"], "second_id": "cal_missing"}, CTX)["status"] == "error"


# ── HTTP ─────────────────────────────────────────────────────────────────────
@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_http_links_today_and_event_reminders(client):
    start = future(days=1, hour=10).isoformat(timespec="minutes")
    event = client.post("/calendar/events", json={"title": "Viva", "start": start, "remind_minutes_before": 30}).json()
    assert event["remind_minutes_before"] == 30
    patched = client.patch(f"/calendar/events/{event['id']}", json={"remind_minutes_before": None}).json()
    assert patched["remind_minutes_before"] is None
    task = client.post("/todos", json={"title": "Revise chapter 3", "due": datetime.now().astimezone().date().isoformat()}).json()
    assert client.post("/links", json={"a": task["id"], "b": event["id"]}).status_code == 200
    assert [i["title"] for i in client.get("/links", params={"id": event["id"]}).json()["items"]] == ["Revise chapter 3"]
    assert client.post("/links", json={"a": task["id"], "b": "cal_gone"}).status_code == 404
    assert any(i["id"] == task["id"] for i in client.get("/links/search", params={"q": "revise"}).json()["items"])
    assert client.delete("/links", params={"a": task["id"], "b": event["id"]}).json() == {"removed": True}
    today = client.get("/today").json()
    assert [t["title"] for t in today["tasks"]] == ["Revise chapter 3"] and "events" in today
