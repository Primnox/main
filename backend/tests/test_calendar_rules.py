"""Reminders, and events that come again (agenda/rules.py).

Until 2026-12-23 "remind me to submit my assignment at 9pm" was a silent entry, and "class every Tuesday" one Tuesday.
"""
import time
from datetime import datetime, timedelta

import pytest

from primnox2.agenda import rules, service as agenda
from primnox2.storage import db
from primnox2.tools import registry, runtime
from primnox2.tools.registry import ToolContext

CTX = ToolContext(conversation_id="c", turn_id="t")
NOW = datetime(2026, 12, 23, 15, 50).astimezone()     # a Wednesday


class Clock:
    def __init__(self):
        self.at = NOW

    def go(self, **by):
        self.at += timedelta(**by)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    with db.tx() as c:
        c.execute("DELETE FROM calendar_events")
    k = Clock()
    monkeypatch.setattr(agenda, "now_ms", lambda: int(k.at.timestamp() * 1000))
    monkeypatch.setattr(agenda, "local_now", lambda: k.at)
    return k


def said() -> list[str]:
    return [e["title"] for e in agenda.reminders()["due"]]


def ok() -> None:
    for e in agenda.reminders()["due"]:
        assert agenda.settle(e["id"], e["for"])


def days(first: str, last: str, title: str | None = None) -> list[str]:
    begin = datetime.fromisoformat(first).astimezone()
    end = datetime.fromisoformat(last).astimezone() + timedelta(days=1)
    return [e["start"][:16] for e in agenda.in_range(begin, end) if title in (None, e["title"])]


# ── reminders ────────────────────────────────────────────────────────────────
def test_it_speaks_ten_minutes_before_once_and_not_again(clock):
    agenda.create("Dentist", "2026-12-23T16:30")
    assert said() == []
    clock.go(minutes=30)
    assert said() == ["Dentist"]
    assert said() == ["Dentist"], "it stays until it is seen, however many windows ask"
    ok()
    clock.go(minutes=10)
    assert said() == []


def test_remind_me_at_six_is_said_at_six(clock):
    out = runtime.execute("calendar_add", {"title": "Call mum", "start": "2026-12-23T18:00", "remind_minutes": 0}, CTX)["output"]
    assert "reminder when it starts" in out and "pops up on this computer" in out and "phone" in out
    clock.go(hours=2, minutes=9)
    assert said() == []
    clock.go(minutes=1)
    assert said() == ["Call mum"]


def test_in_five_minutes_waits_the_five_minutes(clock):
    """The usual ten minutes' notice would have been given at once, of something said a second ago."""
    agenda.create("Check the oven", "2026-12-23T15:55")
    assert said() == []
    clock.go(minutes=5)
    assert said() == ["Check the oven"]


def test_again_in_ten_minutes(clock):
    agenda.create("Dentist", "2026-12-23T16:30")
    clock.go(minutes=30)
    e = agenda.reminders()["due"][0]
    assert agenda.settle(e["id"], e["for"], snooze=10)
    assert said() == []
    assert not agenda.settle(e["id"], e["for"] + 1), "about another day's"
    clock.go(minutes=10)
    assert said() == ["Dentist"]


def test_what_passed_while_it_was_closed_is_said_if_it_still_matters(clock):
    agenda.create("Dentist", "2026-12-23T16:30")
    agenda.create("Bank", "2026-12-23T23:00")
    clock.go(hours=12)
    assert said() == ["Dentist", "Bank"]
    clock.go(hours=6)
    assert said() == ["Bank"]


def test_nothing_is_said_of_the_past_or_when_asked_not_to(clock):
    agenda.create("Logged", "2026-12-22T10:00")
    agenda.create("Quiet", "2026-12-23T16:30", remind_minutes=-1)
    clock.go(hours=1)
    assert said() == []
    assert agenda.reminders()["next"] is None


def test_an_all_day_one_is_said_in_the_morning(clock):
    agenda.create("Holiday", "2026-12-24")
    clock.go(hours=9)
    assert said() == [], "not at midnight"
    clock.go(hours=8, minutes=10)
    assert said() == ["Holiday"]


def test_moved_it_is_said_again_and_renamed_it_is_not(clock):
    e = agenda.create("Dentist", "2026-12-23T16:30")
    clock.go(minutes=30)
    ok()
    agenda.update(e["id"], title="Dentist, MG Road")
    assert said() == []
    agenda.update(e["id"], start="2026-12-23T17:30")
    clock.go(hours=1)
    assert said() == ["Dentist, MG Road"]


def test_events_from_before_there_were_reminders_are_said_too(clock):
    e = agenda.create("Old entry", "2026-12-23T16:30")
    with db.tx() as c:
        c.execute("DELETE FROM calendar_rules")
    assert said() == []
    clock.go(minutes=35)
    assert said() == ["Old entry"]
    agenda.delete(e["id"])
    assert said() == []


# ── coming again ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("repeat, expected", [
    ("daily", ["2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02", "2027-01-03"]),
    ("weekdays", ["2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01"]),
    ("weekly", ["2026-12-30"]), ("fortnightly", []), ("monthly", []), ("yearly", []),
])
def test_which_days_of_the_next_week(repeat, expected):
    agenda.create("Class", "2026-12-23T18:00", repeat=repeat)
    assert [d[:10] for d in days("2026-12-28", "2027-01-03")] == expected


def test_months_and_years_keep_to_the_calendar():
    agenda.create("Rent", "2027-01-31", repeat="monthly")
    assert days("2027-01-01", "2027-04-30", "Rent") == ["2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30"]
    agenda.create("Leap", "2024-02-29", repeat="yearly")
    assert days("2027-01-01", "2028-12-31", "Leap") == ["2027-02-28", "2028-02-29"]


def test_an_old_daily_event_is_still_there_and_ends_when_it_should():
    agenda.create("Meds", "2019-01-01T09:00", repeat="daily", repeat_until="2027-01-02")
    assert days("2026-12-31", "2027-01-10", "Meds") == ["2026-12-31T09:00", "2027-01-01T09:00", "2027-01-02T09:00"]


def test_one_that_runs_past_midnight_shows_on_the_next_day():
    agenda.create("Night shift", "2026-12-21T22:00", "2026-12-22T06:00", repeat="daily")
    assert days("2026-12-25", "2026-12-25", "Night shift") == ["2026-12-24T22:00", "2026-12-25T22:00"]


def test_each_week_is_reminded_of_in_its_turn(clock):
    agenda.create("Class", "2026-12-23T18:00", repeat="weekly")
    clock.go(hours=2)
    assert said() == ["Class"]
    ok()
    clock.go(days=6)
    assert said() == []
    clock.go(days=1)
    e = agenda.reminders()["due"][0]
    assert e["start"].startswith("2026-12-30T18:00") and e["id"].endswith("@2026-12-30")


def test_away_for_a_week_it_is_said_once_not_seven_times(clock):
    agenda.create("Meds", "2026-12-23T18:00", repeat="daily")
    clock.go(days=7, hours=4)
    assert [e["start"][:16] for e in agenda.reminders()["due"]] == ["2026-12-30T18:00"]
    ok()
    assert said() == []


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="Windows has one time zone per PC")
def test_a_class_at_nine_is_at_nine_after_the_clocks_change(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Lisbon")
    time.tzset()
    try:
        agenda.create("Class", "2027-03-24T09:00", "2027-03-24T10:00", repeat="weekly")
        assert days("2027-03-24", "2027-04-02") == ["2027-03-24T09:00", "2027-03-31T09:00"]
    finally:
        monkeypatch.undo()
        time.tzset()


# ── just this one, or all of them ────────────────────────────────────────────
def one(day: str) -> dict:
    begin = datetime.fromisoformat(day).astimezone()
    return next(e for e in agenda.in_range(begin, begin + timedelta(days=1)) if e["repeat"])


@pytest.fixture
def class_():
    return agenda.create("Class", "2026-12-23T18:00", "2026-12-23T19:30", repeat="weekly", location="Room 4")


def test_moving_one_leaves_the_others(class_):
    moved = agenda.update(one("2026-12-30")["id"], start="2026-12-31T10:00")
    assert (moved["start"][:16], moved["end"][:16], moved["repeat"], moved["location"]) == ("2026-12-31T10:00", "2026-12-31T11:30", None, "Room 4")
    assert days("2026-12-23", "2027-01-08") == ["2026-12-23T18:00", "2026-12-31T10:00", "2027-01-06T18:00"]


def test_moving_all_from_one_keeps_the_earlier_ones(class_):
    agenda.delete(one("2027-01-06")["id"])
    agenda.update(one("2026-12-30")["id"], start="2026-12-31T17:00", all=True)
    assert days("2026-12-20", "2027-01-16") == ["2026-12-24T17:00", "2026-12-31T17:00", "2027-01-14T17:00"]
    assert one("2026-12-31")["end"][:16] == "2026-12-31T18:30"


def test_taking_out_one_and_taking_out_all(class_):
    agenda.delete(one("2026-12-30")["id"])
    assert days("2026-12-23", "2027-01-08") == ["2026-12-23T18:00", "2027-01-06T18:00"]
    assert agenda.get(class_["id"] + "@2026-12-30") is None
    agenda.delete(one("2027-01-06")["id"], all=True)
    assert days("2026-12-23", "2027-01-08") == []


def test_until_said_of_one_day_is_about_all_of_them(class_):
    agenda.update(one("2026-12-30")["id"], repeat_until="2027-01-06")
    assert [d[:10] for d in days("2026-12-23", "2027-02-28")] == ["2026-12-23", "2026-12-30", "2027-01-06"]
    agenda.update(class_["id"], repeat="never")
    assert [d[:10] for d in days("2026-12-23", "2027-02-28")] == ["2026-12-23"]


# ── said by a model ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("words, rule", [
    ("every tuesday", "weekly"), ("every friday night", "weekly"), ("each day", "daily"), ("every weekday", "weekdays"),
    ("Mon-Fri", "weekdays"), ("every other week", "fortnightly"), ("every 2 weeks", "fortnightly"), ("each month", "monthly"),
    ("annually", "yearly"), ("birthday", "yearly"), ("never", None), ("", None),
])
def test_repeat_in_a_models_words(words, rule):
    assert rules.clean_repeat(words) == rule


@pytest.mark.parametrize("words", ["every other day", "every 3 months", "every 3 weeks", "sometimes"])
def test_what_it_cannot_do_is_refused_not_guessed(words):
    out = runtime.execute("calendar_add", {"title": "Gym", "start": "2026-12-23T18:00", "repeat": words}, CTX)
    assert out["status"] == "error" and "can repeat daily" in out["output"] and "Nothing was added" in out["output"]


def test_a_model_lists_changes_and_deletes_one_day():
    runtime.execute("calendar_add", {"title": "Yoga", "start": "2026-12-23T07:00", "repeat": "every wednesday"}, CTX)
    listed = runtime.execute("calendar_events", {"from": "2026-12-28", "to": "2027-01-10"}, CTX)["output"]
    assert "@2026-12-30]" in listed and "@2027-01-06]" in listed and "repeats every week" in listed
    assert "reminder 10 minutes" not in listed, "the usual one is not worth a line each"
    # By its name: another file's calendar, read by its link, may have something that day too.
    eid = next(line for line in listed.splitlines() if "Yoga" in line).split("[")[1].split("]")[0]
    assert "this one (the others stay)" in registry.get("calendar_delete").prompt({"event_id": eid})
    assert runtime.execute("calendar_delete", {"event_id": f"[{eid}]"}, CTX)["status"] == "success"
    assert days("2026-12-28", "2027-01-10") == ["2027-01-06T07:00"]


def test_found_by_name_it_is_one_event_the_next_one():
    agenda.create("Meds", "2026-12-01T09:00", repeat="daily")
    out = runtime.execute("calendar_events", {"query": "meds"}, CTX)["output"]
    assert out.count("Meds") == 1 and "@2026-12-2" in out


# ── over HTTP ────────────────────────────────────────────────────────────────
def test_http(clock):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    client = TestClient(app)
    made = client.post("/calendar/events", json={"title": "Class", "start": "2026-12-23T16:00", "repeat": "weekly", "remind_minutes": 5}).json()
    assert (made["repeat"], made["remind_minutes"]) == ("weekly", 5)
    assert client.get("/calendar/reminders").json()["due"] == []
    clock.go(minutes=6)
    got = client.get("/calendar/reminders").json()["due"][0]
    assert client.post(f"/calendar/reminders/{got['id']}", json={"for": got["for"]}).json() == {"settled": True}
    assert client.post(f"/calendar/reminders/{got['id']}", json={"for": got["for"]}).json() == {"settled": False}
    assert client.post(f"/calendar/reminders/{got['id']}", json={"for": "soon"}).status_code == 400
    assert client.delete(f"/calendar/events/{got['id']}").status_code == 200
    assert client.delete(f"/calendar/events/{got['id']}").json()["detail"] == "That event no longer exists. It may have been deleted."
    assert client.delete(f"/calendar/events/{made['id']}", params={"all": True}).status_code == 200
    assert client.post("/calendar/events", json={"title": "x", "start": "2026-12-23T16:00", "repeat": "every other day"}).status_code == 400


def test_a_note_added_to_one_already_seen_does_not_set_it_off_again(clock):
    """The form sends every field, changed or not."""
    e = agenda.create("Dentist", "2026-12-23T16:30")
    clock.go(minutes=32)
    ok()
    same = {k: e[k] for k in ("title", "start", "end", "all_day", "remind_minutes")}
    agenda.update(e["id"], **same, notes="Bring the X-ray", repeat="never", repeat_until="")
    clock.go(minutes=10)
    assert said() == []


def test_switched_off_it_is_silent_and_a_reply_is_told_so(clock):
    from primnox2.settings import tunables
    agenda.create("Dentist", "2026-12-23T16:05")
    clock.go(minutes=6)
    assert said() == ["Dentist"]
    tunables.set_many({"calendar.reminders": 0})
    try:
        assert said() == []
        out = runtime.execute("calendar_add", {"title": "Call mum", "start": "2026-12-23T18:00"}, CTX)["output"]
        assert "switched reminders off" in out and "pops up" not in out
    finally:
        tunables.set_many({"calendar.reminders": 1})
