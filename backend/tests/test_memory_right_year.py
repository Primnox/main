"""What is still to come isn't written down for the year that is ending (memory/right_year.py)."""
from __future__ import annotations

from datetime import date

import pytest

from primnox2.memory.right_year import right_day, right_year

TODAY = date(2026, 12, 23)


@pytest.mark.parametrize("wrote,meant", [
    ("Their sister's wedding is on 21 February 2026.", "Their sister's wedding is on 21 February 2027."), ("Has an exam on January 14, 2026.", "Has an exam on January 14, 2027."), ("Flight to Hanoi is on 2026-03-12.", "Flight to Hanoi is on 2027-03-12."),
    ("Is moving to Berlin on 1st of March 2026", "Is moving to Berlin on 1st of March 2027"), ("Is allergic to nuts. Sister's wedding is on 14 Feb 2026.", "Is allergic to nuts. Sister's wedding is on 14 Feb 2027.")])
def test_what_is_coming_is_next_year(wrote, meant):
    assert right_year(wrote, TODAY) == meant


@pytest.mark.parametrize("text", [
    "Broke up with Kiran on 22 February 2026.", "Works at Zoho since 12 March 2026.", "Their dog was born on 3 May 2026.", "Birthday is 9 August 1998.", "Their baby's birthday is 9 August 2026.", "Moved to Pune on 1 June 2026.",
    "Exam is on 14 January 2027.", "The wedding is on 24 December 2026.", "Is on holiday until 22 December 2026.", "Has a lease from 1 June 2026.", "Got the job at Zoho on 3 March 2026 and is happy there.", "Is 31 February 2026 a day?",
    "Their passport is from 4 May 2019.", "Exam is on 14 February.", "Their father died on 2 April 2026 and the family is still grieving."])
def test_and_nothing_else_changes(text):
    assert right_year(text, TODAY) == text


def test_a_day_the_model_worked_out():
    assert right_day(date(2026, 3, 12), TODAY) == date(2027, 3, 12)
    for when in (None, date(2026, 12, 20), date(2027, 3, 12), date(2026, 11, 1), date(2025, 1, 1)):
        assert right_day(when, TODAY) == when


def test_through_the_tool():
    from primnox2.chat import turns
    from primnox2.memory import service as memory
    from primnox2.tools import builtins
    from primnox2.tools.registry import ToolContext
    this = date.today()
    past = date(this.year, this.month, 1).replace(day=15)
    past = past.replace(year=past.year - 1) if (this - past).days < 3 else past
    if not 3 <= (this - past).days <= 360:
        pytest.skip("not in this month")
    cid = turns.create_conversation()["id"]
    ctx = ToolContext(conversation_id=cid, turn_id=turns.create_turn(cid, "x")["turn_id"])
    builtins._remember({"text": f"The zebra parade is on {past.day} {past:%B} {past.year}."}, ctx)
    assert any(f"{past:%B} {past.year + 1}" in m["text"] for m in memory.live() if "zebra parade" in m["text"])
