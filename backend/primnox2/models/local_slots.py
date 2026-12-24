"""How many replies the local model works on at once, and who waits.

Ollama answers `OLLAMA_NUM_PARALLEL` requests at a time and queues the rest
without saying so. Unset, that is 1: measured on Ollama 0.40.14, whose startup
log reports `OLLAMA_NUM_PARALLEL:1`. The scheduler runs three turns at once,
so a second chat sat on "Thinking" behind the first with no way to tell it
was waiting, not working. Primnox now sends Ollama no more requests than it
has slots, holds the rest itself, and tells each waiting turn how many
replies are ahead of it.

One copy of the weights serves every slot; each slot gets its own KV cache
("split KV"). More slots cost memory per slot, not another copy of the model,
which is why `ollama_server.choose_slots` can measure how many still fit.

The slot count, in order:
  models.ollama_parallel   1-8 when the user chose a number;
  the managed server       the count Primnox started Ollama with;
  OLLAMA_NUM_PARALLEL      what an Ollama started elsewhere was given, when
                           this process can see the same variable;
  1                        Ollama's own default.
"""
from __future__ import annotations

import os
import threading
from typing import Callable, Iterator

# Called while a request waits, with how many replies must finish first, and
# once more with 0 when it is sent. Returning False abandons the wait.
OnWait = Callable[[int], bool]

WAIT_POLL_S = 1.0


class Abandoned(Exception):
    """The caller stopped waiting for a slot (the user pressed Stop).
    Not a provider failure: nothing was sent."""


def capacity() -> int:
    from ..settings import tunables
    chosen = int(tunables.get("models.ollama_parallel"))
    if chosen > 0:
        return chosen
    from . import ollama_server
    managed = ollama_server.managed_slots()
    if managed:
        return managed
    raw = os.getenv("OLLAMA_NUM_PARALLEL", "").strip()
    if raw.isdigit() and int(raw) > 0:
        return int(raw)
    return 1


class Gate:
    """First come, first served, at most `capacity()` requests in flight.

    `reentrant=True` lets a thread that already holds a slot through without
    taking another: a drift judge holds one around a call that takes its own
    (models/oneshot.py), and with one slot it would wait forever on itself.
    Each thread keeps a stack, so every release undoes exactly its acquire."""

    def __init__(self, capacity_of: Callable[[], int] = capacity) -> None:
        self._capacity = capacity_of
        self._cv = threading.Condition()
        self._busy = 0
        self._people = 0            # replies somebody waits for, in the line right now
        self._line: list[int] = []
        self._next = 0
        self._held = threading.local()

    def _stack(self) -> list[bool]:
        if not hasattr(self._held, "stack"):
            self._held.stack = []
        return self._held.stack

    def person_waits(self) -> bool:
        """Is a reply in the line? What works in the background steps aside for it (models/oneshot.py)."""
        with self._cv:
            return self._people > 0

    def acquire(self, on_wait: OnWait | None = None, *, reentrant: bool = False, person: bool = False) -> None:
        stack = self._stack()
        if reentrant and stack:
            stack.append(True)          # nested: no new slot, nothing to free later
            return
        waited = counted = False
        with self._cv:
            ticket = self._next
            self._next += 1
            self._line.append(ticket)
            try:
                while True:
                    cap = max(1, self._capacity())
                    place = self._line.index(ticket)
                    if place == 0 and self._busy < cap:
                        break
                    # Replies that must finish before this one starts.
                    ahead = max(1, self._busy - cap + 1 + place)
                    waited = True
                    if person and not counted:
                        self._people += 1
                        counted = True
                    if on_wait is not None and on_wait(ahead) is False:
                        raise Abandoned()
                    self._cv.wait(WAIT_POLL_S)
                self._busy += 1
            finally:
                self._line.remove(ticket)
                self._people -= counted
                self._cv.notify_all()
        stack.append(False)
        if waited and on_wait is not None:
            on_wait(0)

    def release(self) -> None:
        stack = self._stack()
        if stack and stack.pop():
            return                      # the matching acquire took no slot
        with self._cv:
            self._busy = max(0, self._busy - 1)
            self._cv.notify_all()

    def snapshot(self) -> dict:
        with self._cv:
            return {"slots": max(1, self._capacity()), "busy": self._busy, "waiting": len(self._line)}


GATE = Gate()


class slot:
    """`with local_slots.slot():` around any one request to the local model.

    Chat streams went through the gate and nothing else did: Study's planner
    (models/oneshot.py), the memory head, agent and verifier posted to Ollama
    directly, so they took slots the gate did not know were taken and Ollama
    queued the overflow silently — the thing this module exists to stop."""

    def __enter__(self):
        GATE.acquire(reentrant=True)
        return self

    def __exit__(self, *exc):
        GATE.release()
        return False


def gated(open_stream: Callable[[], Iterator[str]], on_wait: OnWait | None = None) -> Iterator[str]:
    """A provider stream that holds one local slot from before its request is
    sent until its last token (or until the caller closes it)."""
    GATE.acquire(on_wait, person=True)
    try:
        yield from open_stream()
    finally:
        GATE.release()
