"""When something is, in the words people use (agenda/when.py): the same time as the box people type in gives them."""
from datetime import datetime

import pytest

from primnox2.agenda import service as agenda
from primnox2.agenda import when

NOW = datetime(2026, 12, 24, 14, 20)          # a Thursday


def said(text: str, hint: str = "") -> str:
    got = when.read(text, NOW, hint)
    if got is None:
        return "nothing"
    clock = "" if got.minutes is None else f"{got.minutes // 60:02d}:{got.minutes % 60:02d}"
    return " ".join(x for x in (got.day.isoformat() if got.day else "", clock) if x)


@pytest.mark.parametrize("text,at", [
    # Refused until 2026-12-24.
    ("the 30th", "2026-12-30"), ("by the 30th", "2026-12-30"), ("on the 30th at 5pm", "2026-12-30 17:00"), ("the 5th", "2027-01-05"),
    ("in 2 days", "2026-12-26"), ("in two weeks", "2027-01-07"), ("in an hour", "2026-12-24 15:20"), ("next week", "2026-12-31"),
    ("end of the month", "2026-12-31"), ("this weekend", "2026-12-26"), ("next month", "2027-01-01"), ("31/12", "2026-12-31"),
    ("christmas", "2026-12-25"), ("new year's eve", "2026-12-31"), ("New Year’s Day", "2027-01-01"), ("5pm", "17:00"),
    # Read as another time.
    ("8pm friday", "2026-12-25 20:00"), ("noon tomorrow", "2026-12-25 12:00"), ("tomorrow at 5", "2026-12-25 17:00"),
    ("tomorrow evening", "2026-12-25 19:00"), ("monday morning", "2026-12-28 09:00"), ("tonight", "2026-12-24 20:00"),
    # And the rest.
    ("friday", "2026-12-25"), ("by friday", "2026-12-25"), ("next friday", "2027-01-01"), ("friday week at 8pm", "2027-01-01 20:00"), ("a week on monday", "2027-01-04"), ("tomorrow", "2026-12-25"),
    ("day after tomorrow", "2026-12-26"), ("sunday 6am", "2026-12-27 06:00"), ("every tuesday at 6pm", "2026-12-29 18:00"),
    ("25 dec 8pm", "2026-12-25 20:00"), ("dec 25 8pm", "2026-12-25 20:00"), ("jan 5th 10:30", "2027-01-05 10:30"),
    ("Friday, December 25, 8:00 PM", "2026-12-25 20:00"), ("tomorrow, 5 p.m.", "2026-12-25 17:00"), ("3 march", "2027-03-03"),
    ("2026-12-30 at 5pm", "2026-12-30 17:00"), ("friday 28 novemberT10:00", "2027-11-28 10:00"), ("2026-12-30 7:00", "2026-12-30 07:00"),
    ("5 to 6pm friday", "2026-12-25 17:00"), ("friday 9 to 5pm", "2026-12-25 09:00"), ("5:30", "17:30"), ("05:30", "05:30"), ("20:00", "20:00"),
    ("at 9", "21:00"), ("tomorrow at 9", "2026-12-25 09:00"), ("30/12/2026", "2026-12-30"), ("12/30/2026", "2026-12-30"),
    ("thursday 5pm", "2026-12-24 17:00"), ("thursday 9am", "2026-12-31 09:00"), ("29 feb", "2028-02-29"), ("the 31st", "2026-12-31"),
    ("kal shaam 7 baje", "2026-12-25 19:00"), ("aaj raat 9 baje", "2026-12-24 21:00"),
    # Nothing in them of when.
    ("asap", "nothing"), ("not a day", "nothing"), ("30", "nothing"), ("may", "nothing"), ("half an hour", "nothing"), ("", "nothing"),
])
def test_everyday_words(text, at):
    assert said(text) == at


def test_what_it_is_says_which_eight():
    assert said("friday at 8", "Dinner with Meera") == "2026-12-25 20:00"
    assert said("friday at 8", "Dentist") == "2026-12-25 08:00"


@pytest.mark.parametrize("text", ["3/4", "30 feb", "31/31", "25:00 pm", "the 45th"])
def test_what_could_be_two_or_is_none_is_asked_about(text):
    with pytest.raises(when.Unclear) as told:
        said(text)
    assert "?" in str(told.value)
    with pytest.raises(agenda.EventError):
        agenda.parse(text)


# ── as events ────────────────────────────────────────────────────────────────
def test_a_time_of_ten_characters_is_kept():
    """"friday 8pm" is ten characters long, which was how an all-day date was told."""
    for start in ("friday 8pm", "8pm friday", "friday 10pm"):
        e = agenda.create("Dinner", start)
        assert not e["all_day"] and e["start"][11:13] in ("20", "22"), start
    assert agenda.create("Mom's birthday", "3 march")["all_day"]
    assert agenda.create("Trip", "3 march", "5 march")["end"][5:] == "03-05"
    assert agenda.create("Call", "tomorrow 5pm", "6pm")["end"][11:16] == "18:00"
    assert agenda.create("Party", "tomorrow 10pm", "1am")["end"][:10] > agenda.create("x", "tomorrow")["start"]


def test_moved_by_a_day_it_keeps_its_time_and_by_a_time_its_day():
    e = agenda.create("Dinner", "2027-03-05T20:00", "2027-03-05T22:00")
    e = agenda.update(e["id"], start="2027-03-06")
    assert (e["start"][:16], e["end"][:16]) == ("2027-03-06T20:00", "2027-03-06T22:00")
    e = agenda.update(e["id"], start="at 9")
    assert (e["start"][:16], e["end"][:16]) == ("2027-03-06T21:00", "2027-03-06T23:00")
    whole = agenda.create("Market", "2027-03-07")
    whole = agenda.update(whole["id"], start="5pm")
    assert not whole["all_day"] and (whole["start"][:16], whole["end"][:16]) == ("2027-03-07T17:00", "2027-03-07T18:00")
    yoga = agenda.create("Yoga", "2027-03-03T07:00", repeat="weekly")
    one = agenda.update(f"{yoga['id']}@2027-03-10", start="8am")
    assert one["start"][:16] == "2027-03-10T08:00" and one["end"][:16] == "2027-03-10T09:00"
