"""When a question comes back (study/schedule.py)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from primnox2.study import schedule as s

TODAY = date(2026, 3, 10)


def test_it_is_fsrs_5():
    """The same six answers through the reference implementation (py-fsrs
    4.1.1, no learning steps, no fuzz): (rating, days since the last answer,
    stability, difficulty, days until the next)."""
    memory = None
    for rating, gap, stability, difficulty, wait in [
            (3, 0, 3.173, 5.2824, 3), (3, 3, 10.7389, 5.273, 11), (1, 11, 2.1858, 6.7906, 2),
            (3, 0, 3.0771, 6.7742, 3), (4, 1, 9.0502, 6.2368, 9), (2, 20, 16.6755, 6.8308, 17)]:
        memory = s.answer(memory, rating, gap)
        assert memory.stability == pytest.approx(stability, abs=1e-4)
        assert memory.difficulty == pytest.approx(difficulty, abs=1e-4)
        assert s.days_until(memory, 0.9) == wait


def test_stability_is_the_days_until_ninety_percent():
    memory = s.Memory(12.0, 5.0)
    assert s.recall_chance(memory, 12) == pytest.approx(0.9)
    assert s.recall_chance(memory, 0) == 1
    assert s.days_until(memory, 0.9) == 12
    assert s.days_until(memory, 0.95) < 12 < s.days_until(memory, 0.8)


def test_waits_are_whole_days_and_never_none_or_forever():
    assert s.days_until(s.Memory(0.01, 10), 0.9) == 1
    assert s.days_until(s.Memory(1e6, 1), 0.9) == s.MAX_DAYS


def test_a_rating_outside_the_four_is_refused():
    with pytest.raises(ValueError):
        s.answer(None, 5, 0)


def due(natural, exam=None, answered=None, slot=0):
    d = s.due_day(TODAY + timedelta(days=natural), today=TODAY, slot=slot,
                  exam=None if exam is None else TODAY + timedelta(days=exam),
                  answered=None if answered is None else TODAY + timedelta(days=answered))
    return (d - TODAY).days


def test_an_exam_pulls_a_question_forward_to_the_days_before_it():
    assert due(40) == 40
    assert due(40, exam=10) == 9
    assert {due(40, exam=10, slot=n) for n in range(6)} == {9, 8, 7}
    assert due(4, exam=10) == 4                      # already before it


def test_an_exam_that_is_past_or_today_changes_nothing():
    assert due(40, exam=0) == 40
    assert due(40, exam=-3) == 40


def test_a_question_answered_in_the_last_days_is_not_asked_again_for_the_exam():
    assert due(40, exam=1, answered=0) == 40
    assert due(40, exam=2, answered=0) == 1
    assert due(1, exam=2, answered=0) == 1           # missed today: tomorrow, as ever
