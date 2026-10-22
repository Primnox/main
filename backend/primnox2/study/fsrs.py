"""Spaced repetition: when a review card comes back, FSRS-style.

Each card has a stability S (days until predicted recall falls to 90%) and a
difficulty D (1 to 10). Predicted recall after t days is
R = (1 + 19/81 · t/S) ^ -0.5, the FSRS-4.5 forgetting curve, so a card is due
when R reaches the 90% the scheduler aims for, which is t = S. A rating moves S
and D with the FSRS-4.5 formulas and its published default weights:
remembering a card when recall had fallen further makes S grow more, and a
hard card grows less.

New cards and ones just forgotten take a couple of short steps first (a
minute, a few minutes) before they leave for days. Time is continuous here:
elapsed days are fractional, so a card reviewed again after a minute barely
moves, as it should.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

# FSRS-4.5 default weights (py-fsrs 3.x, fsrs4anki 4.5).
W = (0.4872, 1.4003, 3.7145, 13.8206, 5.1618, 1.2298, 0.8975, 0.031, 1.6474, 0.1367,
     1.0461, 2.1072, 0.0793, 0.3246, 1.587, 0.2272, 2.8755)
DECAY = -0.5
FACTOR = 19 / 81          # with DECAY, makes R(S) exactly 0.9
RETENTION = 0.9
MAX_DAYS = 365

AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4
RATINGS = (AGAIN, HARD, GOOD, EASY)
RATING_NAMES = {AGAIN: "Again", HARD: "Hard", GOOD: "Good", EASY: "Easy"}

MINUTE_MS = 60_000
DAY_MS = 86_400_000
# Short steps for a card that's new or was just forgotten.
AGAIN_STEP_MS = 1 * MINUTE_MS
HARD_STEP_MS = 6 * MINUTE_MS
GOOD_FIRST_STEP_MS = 10 * MINUTE_MS

NEW, LEARNING, REVIEW, RELEARNING = "new", "learning", "review", "relearning"


@dataclass(frozen=True)
class Card:
    state: str = NEW
    stability: float | None = None
    difficulty: float | None = None
    reps: int = 0
    lapses: int = 0
    due_at: int = 0
    last_review_at: int | None = None


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def recall(elapsed_days: float, stability: float) -> float:
    return (1 + FACTOR * max(elapsed_days, 0.0) / stability) ** DECAY


def interval_days(stability: float) -> int:
    """Whole days until recall falls to the target, at least one."""
    days = stability / FACTOR * (RETENTION ** (1 / DECAY) - 1)
    return int(_clamp(round(days), 1, MAX_DAYS))


def init_stability(rating: int) -> float:
    return max(W[rating - 1], 0.1)


def init_difficulty(rating: int) -> float:
    return _clamp(W[4] - (rating - 3) * W[5], 1, 10)


def next_difficulty(d: float, rating: int) -> float:
    # A rating nudges D, and D drifts back toward a Good card's starting value.
    moved = d - W[6] * (rating - 3)
    return _clamp(W[7] * init_difficulty(GOOD) + (1 - W[7]) * moved, 1, 10)


def recall_stability(d: float, s: float, r: float, rating: int) -> float:
    hard = W[15] if rating == HARD else 1.0
    easy = W[16] if rating == EASY else 1.0
    return s * (1 + math.exp(W[8]) * (11 - d) * s ** -W[9] * (math.exp(W[10] * (1 - r)) - 1) * hard * easy)


def forget_stability(d: float, s: float, r: float) -> float:
    after = W[11] * d ** -W[12] * ((s + 1) ** W[13] - 1) * math.exp(W[14] * (1 - r))
    return min(after, s)


def recall_now(card: Card, now_ms: int) -> float | None:
    """Predicted chance of recalling the card now; None before its first review."""
    if card.stability is None or card.last_review_at is None:
        return None
    return recall((now_ms - card.last_review_at) / DAY_MS, card.stability)


def preview(card: Card, now_ms: int) -> dict[int, Card]:
    """What each rating would make of the card, now."""
    out: dict[int, Card] = {}
    if card.state == NEW or card.stability is None or card.difficulty is None:
        for g in RATINGS:
            out[g] = replace(card, stability=init_stability(g), difficulty=init_difficulty(g),
                             reps=card.reps + 1, last_review_at=now_ms)
        out[AGAIN] = replace(out[AGAIN], state=LEARNING, due_at=now_ms + AGAIN_STEP_MS)
        out[HARD] = replace(out[HARD], state=LEARNING, due_at=now_ms + HARD_STEP_MS)
        out[GOOD] = replace(out[GOOD], state=LEARNING, due_at=now_ms + GOOD_FIRST_STEP_MS)
        out[EASY] = replace(out[EASY], state=REVIEW,
                            due_at=now_ms + interval_days(out[EASY].stability) * DAY_MS)
        return out

    elapsed = (now_ms - (card.last_review_at or now_ms)) / DAY_MS
    r = recall(elapsed, card.stability)
    for g in RATINGS:
        d = next_difficulty(card.difficulty, g)
        s = forget_stability(card.difficulty, card.stability, r) if g == AGAIN \
            else recall_stability(card.difficulty, card.stability, r, g)
        out[g] = replace(card, stability=max(s, 0.1), difficulty=d, reps=card.reps + 1, last_review_at=now_ms)

    lapsed = card.state == REVIEW
    out[AGAIN] = replace(out[AGAIN], state=RELEARNING if lapsed else card.state,
                         lapses=card.lapses + (1 if lapsed else 0), due_at=now_ms + AGAIN_STEP_MS)
    if card.state in (LEARNING, RELEARNING):
        out[HARD] = replace(out[HARD], due_at=now_ms + HARD_STEP_MS)
        days = {GOOD: interval_days(out[GOOD].stability), EASY: interval_days(out[EASY].stability)}
        days[EASY] = max(days[EASY], days[GOOD] + 1)
    else:
        days = {g: interval_days(out[g].stability) for g in (HARD, GOOD, EASY)}
        # Each button means a longer wait than the one before it.
        days[HARD] = min(days[HARD], days[GOOD])
        days[GOOD] = max(days[GOOD], days[HARD] + 1)
        days[EASY] = max(days[EASY], days[GOOD] + 1)
    for g, n in days.items():
        out[g] = replace(out[g], state=REVIEW, due_at=now_ms + n * DAY_MS)
    return out


def review(card: Card, rating: int, now_ms: int) -> Card:
    if rating not in RATINGS:
        raise ValueError(f"rating must be one of {RATINGS}")
    return preview(card, now_ms)[rating]


def wait_label(ms: int) -> str:
    """How long until a card comes back, the way a button says it."""
    minutes = ms / MINUTE_MS
    if minutes < 60:
        n = max(1, round(minutes))
        return f"{n} min"
    hours = minutes / 60
    if hours < 24:
        n = round(hours)
        return f"{n} hour{'s' if n != 1 else ''}"
    days = round(ms / DAY_MS)
    if days < 60:
        return f"{days} day{'s' if days != 1 else ''}"
    months = round(days / 30)
    return f"{months} months"
