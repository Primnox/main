"""When to ask something again: FSRS-5, the scheduler current Anki uses.

A memory is two numbers. *Stability* is how many days it takes for the chance
of remembering to fall to 90%; *difficulty*, 1 to 10, is how slowly stability
grows. Each answer updates both, and the next day to ask is the one where the
chance of remembering reaches the retention asked for (`review.retention`).

The weights are FSRS-5's published defaults, fitted by its authors on several
hundred million Anki reviews. Fitting them to one person needs about a
thousand reviews; until someone here has that many, the defaults are better.

Pure: no database and no clock. Days are given, never read.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4

W = (0.40255, 1.18385, 3.173, 15.69105, 7.1949, 0.5345, 1.4604, 0.0046, 1.54575, 0.1192,
     1.01925, 1.9395, 0.11, 0.29605, 2.2698, 0.2315, 2.9898, 0.51655, 0.6621)
DECAY = -0.5
FACTOR = 19 / 81
MIN_STABILITY = 0.01
MAX_DAYS = 365


@dataclass(frozen=True)
class Memory:
    stability: float
    difficulty: float


def recall_chance(memory: Memory, days: float) -> float:
    """The chance of remembering, `days` after the last answer."""
    return (1 + FACTOR * max(days, 0.0) / memory.stability) ** DECAY


def _clamp_difficulty(d: float) -> float:
    return min(max(d, 1.0), 10.0)


def _first_difficulty(rating: int) -> float:
    return _clamp_difficulty(W[4] - math.exp(W[5] * (rating - 1)) + 1)


def _next_difficulty(d: float, rating: int) -> float:
    moved = d - W[6] * (rating - 3) * (10 - d) / 9          # smaller moves near the top
    return _clamp_difficulty(W[7] * _first_difficulty(EASY) + (1 - W[7]) * moved)


def answer(memory: Memory | None, rating: int, days: float) -> Memory:
    """The memory after an answer given `days` after the last one."""
    if rating not in (AGAIN, HARD, GOOD, EASY):
        raise ValueError(f"rating is 1 to 4; got {rating!r}")
    if memory is None:
        return Memory(max(W[rating - 1], MIN_STABILITY), _first_difficulty(rating))
    s, d = memory.stability, memory.difficulty
    if days < 1:
        # Asked again the same day: worth a little, not a day's worth.
        stability = s * math.exp(W[17] * (rating - 3 + W[18]))
    else:
        r = recall_chance(memory, days)
        if rating == AGAIN:
            lapsed = W[11] * d ** -W[12] * ((s + 1) ** W[13] - 1) * math.exp(W[14] * (1 - r))
            # Never worth more than a miss and a right answer on the same day.
            stability = min(lapsed, s / math.exp(W[17] * W[18]))
        else:
            bonus = W[15] if rating == HARD else W[16] if rating == EASY else 1.0
            stability = s * (1 + math.exp(W[8]) * (11 - d) * s ** -W[9]
                             * (math.exp(W[10] * (1 - r)) - 1) * bonus)
    return Memory(max(stability, MIN_STABILITY), _next_difficulty(d, rating))


def days_until(memory: Memory, retention: float) -> int:
    """Whole days until the chance of remembering falls to `retention`."""
    days = memory.stability / FACTOR * (retention ** (1 / DECAY) - 1)
    return min(max(round(days), 1), MAX_DAYS)


# The last look before an exam is spread over this many days: every question due
# the day before it is one long evening, and the first one missed has no day left.
EXAM_SPREAD = 3


def due_day(natural: date, *, answered: date | None, today: date, exam: date | None, slot: int = 0) -> date:
    """The day to ask, given the day the memory alone would choose.

    An exam still to come pulls it forward: a question due the week after the
    exam is a question never asked. `slot` (any whole number, fixed per
    question) picks which of the last days this one gets. A question already
    answered that close to the exam isn't pulled forward again."""
    if exam is None or exam <= today:
        return natural
    last_look = exam - timedelta(days=1 + slot % EXAM_SPREAD)
    if answered is not None and answered >= last_look:
        return natural
    return min(natural, last_look)
