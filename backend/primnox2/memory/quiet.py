"""Wait for the chat to be quiet before memory work uses a model.

Filing a saved memory (memory/agent.py, or the older head and verifier) asks a
model, often the same one the chat is using. So it waits until no reply is
being written and none has ended in the last QUIET_S, so it does not start just
as the next message is sent. However busy the chat, a memory waits at most
MAX_WAIT_S from when it was queued.
"""
from __future__ import annotations

import sys
import time

QUIET_S = 20.0
MAX_WAIT_S = 300.0
POLL_S = 2.0


def chat_busy() -> bool:
    if "pytest" in sys.modules:
        # Tests run replies and saves back to back and drain() the queues;
        # waiting for quiet there would only stall them.
        return False
    try:
        from ..kernel import scheduler
        return (scheduler.replies_in_progress() > 0
                or scheduler.seconds_since_last_reply() < QUIET_S)
    except Exception:                                   # noqa: BLE001 — never block filing on this
        return False


def wait(queued_at: float) -> None:
    """Return once the chat is quiet, or MAX_WAIT_S after `queued_at` (time.monotonic())."""
    while chat_busy() and time.monotonic() - queued_at < MAX_WAIT_S:
        time.sleep(POLL_S)
