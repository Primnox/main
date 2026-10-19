"""How long each beat stays on screen.

With captions only (V1), time comes from reading speed. When a local voice is
installed, its word timestamps replace the estimate and nothing else changes:
the renderer only ever sees a duration per beat and offsets per step.
"""
from __future__ import annotations

DEFAULT_WPM = 160
MIN_BEAT_S = 2.0
MAX_BEAT_S = 20.0
TAIL_S = 0.6          # a breath after the last word, before the next beat starts


def beat_durations(captions: list[str], *, wpm: float = DEFAULT_WPM,
                   min_s: float = MIN_BEAT_S, max_s: float = MAX_BEAT_S,
                   word_timings: list[list[float]] | None = None) -> list[float]:
    """Seconds per beat. `word_timings[i]` is the start time of each word of
    caption i as spoken; when present, the beat lasts as long as the speech."""
    out = []
    for i, caption in enumerate(captions):
        spoken = word_timings[i] if word_timings and i < len(word_timings) else None
        if spoken:
            out.append(max(spoken) + TAIL_S)
            continue
        words = len(caption.split())
        out.append(min(max_s, max(min_s, words / wpm * 60.0 + TAIL_S)))
    return out


def step_offsets(duration: float, n_steps: int) -> list[float]:
    """When each engine step inside a beat appears: evenly spread, first at 0."""
    if n_steps <= 1:
        return [0.0]
    gap = duration / n_steps
    return [round(k * gap, 3) for k in range(n_steps)]
