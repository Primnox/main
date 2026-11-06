# backend/llm_gate.py
"""Primnox's own queue in front of the local model, so waiting is visible and chat comes first.

Ollama serves `slots` conversations at once (see ollama_manager) and silently queues the rest, so the user
cannot tell why a reply is late. Primnox therefore never sends more local-model requests than there are
slots, and knows when one has to wait:
  - chat (think_stream) may use any free slot;
  - background work (think(): proactive checks, skills, summaries) may use at most slots - 1, so one slot
    is always left for the user's next message;
  - a chat turn that has to wait gets its position in line, which brain.py shows in the app.
A slot is held for a whole turn (all tool steps), which also lets Ollama reuse that conversation's KV cache.
"""
import threading
from contextlib import contextmanager


class LLMGate:
    def __init__(self):
        self._cv = threading.Condition()
        self._active = {"chat": 0, "background": 0}
        self._queue = []                       # tickets in arrival order: (ticket, kind)
        self._next = 0

    def capacity(self):
        try:
            import ollama_manager
            if ollama_manager._PROC.get("slots"):
                return int(ollama_manager._PROC["slots"])
        except Exception:
            pass
        try:
            from settings_manager import load_settings
            p = load_settings().get("ollama_parallel", "auto")
            return max(1, int(p)) if str(p).isdigit() else 1
        except Exception:
            return 1

    def _allowed(self, kind, cap):
        busy = self._active["chat"] + self._active["background"]
        if busy >= cap:
            return False
        if kind == "background" and cap >= 2 and self._active["background"] >= cap - 1:
            return False                       # keep one slot free for chat
        return True

    def _first_of_kind_in_line(self, ticket, kind):
        # chat tickets only wait behind earlier chat tickets; background behind any earlier ticket
        for t, k in self._queue:
            if t == ticket:
                return True
            if kind == "background" or k == "chat":
                return False
        return True

    def try_acquire(self, kind):
        with self._cv:
            if not self._queue and self._allowed(kind, self.capacity()):
                self._active[kind] += 1
                return True
            return False

    def position(self, kind="chat"):
        """How many requests are ahead of a new request of `kind` (busy slots count as one each)."""
        with self._cv:
            ahead = sum(1 for _, k in self._queue if kind == "background" or k == "chat")
            return ahead + 1

    def acquire(self, kind, timeout=None):
        with self._cv:
            ticket = self._next
            self._next += 1
            self._queue.append((ticket, kind))
            try:
                while not (self._first_of_kind_in_line(ticket, kind) and self._allowed(kind, self.capacity())):
                    if not self._cv.wait(timeout=1.0 if timeout is None else timeout) and timeout is not None:
                        return False
                self._active[kind] += 1
                return True
            finally:
                self._queue = [(t, k) for t, k in self._queue if t != ticket]
                self._cv.notify_all()

    def release(self, kind):
        with self._cv:
            self._active[kind] = max(0, self._active[kind] - 1)
            self._cv.notify_all()

    @contextmanager
    def slot(self, kind):
        self.acquire(kind)
        try:
            yield
        finally:
            self.release(kind)


GATE = LLMGate()
