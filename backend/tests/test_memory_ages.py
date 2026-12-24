"""An age is worked out on the PC (memory/ages.py)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from primnox2.memory import ages, service as memory

TODAY = date(2026, 12, 23)


@pytest.mark.parametrize("fact,said", [
    ("Was born on 14 March 1998.", " (28 years old now)"), ("Birthday is 24 December 1996.", " (29 years old now)"), ("Birthday is December 23, 1996.", " (30 years old now)"), ("Date of birth: 1998-03-14", " (28 years old now)"),
    ("Was born in march 1998.", " (28 years old now)"), ("Was born in December 1998.", " (27 or 28 years old now)"), ("Was born in 1998.", " (27 or 28 years old now)"), ("DOB 14/03/1998", " (28 years old now)"),
    ("Has a dog named Bruno, whose birthday is 23 December (born 2022).", " (3 or 4 years old now)")])
def test_how_old_they_are_now(fact, said):
    assert ages.now(fact, TODAY) == said


@pytest.mark.parametrize("fact", ["Birthday is 9 August.", "Lives in Pune since 1998.", "Was born in Pune.", "Their sister's wedding is on 14 February 2027.", "Was born on 31 February 1998.", "Was born in 2030.", "Born in 1700, like nobody.", ""])
def test_and_nothing_where_there_is_none(fact):
    assert ages.now(fact, TODAY) == ""


def test_it_stands_beside_the_date_in_the_prompt_and_not_in_the_store():
    memory.remember("Zebra Otto was born on 14 March 1998.")
    try:
        assert "1998. (" in memory.render_for_prompt(said="how old is zebra otto") and "years old now)" in memory.render_for_prompt(said="how old is zebra otto")
        assert all("years old" not in m["text"] for m in memory.live() if "Zebra Otto" in m["text"])
    finally:
        [memory.forget(m["id"]) for m in memory.live() if "Zebra Otto" in m["text"]]


# ── said some time ago ───────────────────────────────────────────────────────
SAID = int(datetime(2026, 12, 24, 12).timestamp() * 1000)


@pytest.mark.parametrize("text, days, says", [
    ("Is 29 years old", 30, ""), ("Is 29 years old", 200, " (said in December 2026: 29 or 30 by now)"), ("Daughter Asha is 3 years old", 800, " (said in December 2026: 5 or 6 by now)"), ("Has a 5-month-old son named Kiran", 200, " (said in December 2026: about 12 months old by now)"),
    ("Turned 30 in May 2026", 200, " (31 years old now)"), ("Son Kiran is in class 4", 400, " (said in December 2026)"), ("Is looking for a job", 120, " (said in December 2026)"), ("Is reading Dune", 120, " (said in December 2026)"), ("Wants to visit Japan", 30, ""),
    ("Has an interview at Google on Thursday", 8, " (said on 24 December 2026)"), ("Exam is tomorrow", 1, " (said on 24 December 2026)"), ("Exam is on 5 January 2027", 30, ""), ("Goes to the gym on Tuesday and Friday", 30, ""), ("Plays cricket on Sundays", 400, ""),
    ("Lives in Pune", 800, ""), ("Works at Zoho", 800, ""), ("Pays for Netflix", 800, ""), ("Has two kids", 800, ""), ("Weighs 80 kg", 800, ""), ("Born on 3 May 1998", 800, "")])
def test_what_moves_on_says_when_it_was_said(text, days, says):
    """ "Daughter Asha is 3 years old" still said 3 two years later (2026-12-24)."""
    assert ages.since(text, SAID, date(2026, 12, 24) + timedelta(days=days)) == says


def test_and_so_it_stands_in_the_prompt():
    from primnox2.memory import service as memory
    from primnox2.storage import db
    kept = memory.remember("Daughter Asha is 3 years old")["id"]
    with db.tx() as c:
        c.execute("UPDATE memories SET created_at = created_at - ?, updated_at = updated_at - ? WHERE id = ?", (800 * 86_400_000, 800 * 86_400_000, kept))
    try:
        assert "3 years old (said in" in memory.render_for_prompt() and "5 or 6 by now)" in memory.render_for_prompt()
    finally:
        memory.forget(kept)
