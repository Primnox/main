"""Parallel local replies ("split KV") and the line in front of them.

Ollama answers OLLAMA_NUM_PARALLEL requests at a time (1 unless set) and queues
the rest silently, while the scheduler runs several turns at once. These pin
that Primnox never sends more than there are slots, that a waiting turn is
told how many replies are ahead, that Stop works while waiting, and the rule
that picks the slot count when Primnox starts Ollama itself.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from primnox2.kernel.events import bus
from primnox2.models import gateway, local_slots, ollama_server


# ── The gate on its own ─────────────────────────────────────────────────────

def test_one_slot_serves_one_request_and_tells_the_next_it_is_waiting():
    gate = local_slots.Gate(lambda: 1)
    gate.acquire()
    seen: list[int] = []
    second = threading.Thread(target=lambda: gate.acquire(lambda n: seen.append(n) or True))
    second.start()
    time.sleep(0.3)
    assert second.is_alive() and seen == [1]       # one reply ahead of it
    gate.release()
    second.join(timeout=3)
    assert not second.is_alive() and seen[-1] == 0  # sent: no longer waiting
    gate.release()


def test_two_slots_serve_two_at_once_and_the_third_waits_its_turn():
    gate = local_slots.Gate(lambda: 2)
    gate.acquire()
    gate.acquire()                                  # both in flight, nobody waited
    assert gate.snapshot() == {"slots": 2, "busy": 2, "waiting": 0}
    seen: list[int] = []
    third = threading.Thread(target=lambda: gate.acquire(lambda n: seen.append(n) or True))
    third.start()
    time.sleep(0.3)
    assert third.is_alive() and seen == [1]
    gate.release()
    third.join(timeout=3)
    assert seen[-1] == 0
    gate.release()
    gate.release()


def test_the_line_is_first_come_first_served():
    gate = local_slots.Gate(lambda: 1)
    gate.acquire()
    order: list[str] = []

    def wait(name: str, seen: list[int]):
        gate.acquire(lambda n: seen.append(n) or True)
        order.append(name)
        time.sleep(0.05)
        gate.release()

    first_seen: list[int] = []
    second_seen: list[int] = []
    a = threading.Thread(target=wait, args=("first", first_seen))
    a.start()
    time.sleep(0.2)
    b = threading.Thread(target=wait, args=("second", second_seen))
    b.start()
    time.sleep(0.2)
    assert first_seen[0] == 1 and second_seen[0] == 2   # one and two replies ahead
    gate.release()
    a.join(timeout=5)
    b.join(timeout=5)
    assert order == ["first", "second"]


def test_giving_up_the_wait_leaves_the_slot_count_right():
    gate = local_slots.Gate(lambda: 1)
    gate.acquire()
    with pytest.raises(local_slots.Abandoned):
        gate.acquire(lambda n: False)               # the user pressed Stop
    assert gate.snapshot() == {"slots": 1, "busy": 1, "waiting": 0}
    gate.release()
    gate.acquire()                                  # the slot is free again
    gate.release()


def test_the_slot_count_comes_from_the_setting_then_the_server_then_ollamas_variable(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MODELS_OLLAMA_PARALLEL", "3")
    assert local_slots.capacity() == 3
    monkeypatch.setenv("PRIMNOX2_MODELS_OLLAMA_PARALLEL", "0")
    monkeypatch.setattr(ollama_server, "managed_slots", lambda: 2)
    assert local_slots.capacity() == 2
    monkeypatch.setattr(ollama_server, "managed_slots", lambda: None)
    monkeypatch.setenv("OLLAMA_NUM_PARALLEL", "4")
    assert local_slots.capacity() == 4
    monkeypatch.delenv("OLLAMA_NUM_PARALLEL")
    assert local_slots.capacity() == 1              # Ollama's own default


# ── Through the app: two chats, one slot ────────────────────────────────────

@pytest.fixture()
def slow_ollama():
    """An Ollama that takes `delay` seconds per reply and records how many
    requests it was working on at once."""
    state = {"now": 0, "most": 0, "total": 0, "delay": 1.5}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            with lock:
                state["now"] += 1
                state["total"] += 1
                state["most"] = max(state["most"], state["now"])
            try:
                time.sleep(state["delay"])
                self.send_response(200)
                self.end_headers()
                for chunk in ({"message": {"content": "done"}, "done": False},
                              {"message": {"content": ""}, "done": True,
                               "prompt_eval_count": 3, "eval_count": 1}):
                    self.wfile.write((json.dumps(chunk) + "\n").encode())
            finally:
                with lock:
                    state["now"] -= 1

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/v1", state
    server.shutdown()


def _use_local(monkeypatch, url: str, slots: int):
    monkeypatch.setenv("PRIMNOX_BASE_URL", url)
    monkeypatch.setenv("PRIMNOX_MODEL", "gemma4:e2b")
    monkeypatch.setenv("PRIMNOX_PROVIDER_KIND", "ollama")
    monkeypatch.delenv("PRIMNOX_PROVIDER", raising=False)
    monkeypatch.setenv("PRIMNOX2_MODELS_OLLAMA_PARALLEL", str(slots))


def _two_turns_at_once():
    from conftest import run_turn, wait_for_turn
    from primnox2.chat import turns
    waiting: dict[str, list[int]] = {}
    sid = bus.subscribe(lambda e: waiting.setdefault(e.get("turn_id"), []).append(e["payload"]["ahead"])
                        if e.get("kind") == "turn.waiting" else None)
    try:
        a = run_turn(turns.create_conversation("one")["id"], "hi")
        time.sleep(0.4)
        b = run_turn(turns.create_conversation("two")["id"], "hello")
        assert wait_for_turn(a) == "completed" and wait_for_turn(b) == "completed"
    finally:
        bus.unsubscribe(sid)
    return a, b, waiting


def test_with_one_slot_the_second_chat_waits_in_primnox_and_says_so(monkeypatch, slow_ollama):
    url, state = slow_ollama
    _use_local(monkeypatch, url, slots=1)
    first, second, waiting = _two_turns_at_once()
    assert state["most"] == 1                       # Ollama never had two at once
    assert waiting.get(second) == [1, 0]            # "1 ahead", then sent
    assert first not in waiting                     # the first never waited


def test_with_two_slots_both_chats_run_at_once(monkeypatch, slow_ollama):
    url, state = slow_ollama
    _use_local(monkeypatch, url, slots=2)
    _, _, waiting = _two_turns_at_once()
    assert state["most"] == 2 and waiting == {}


# ── Choosing the slot count for an Ollama Primnox starts ────────────────────

def _measured(**on_gpu_by_slots):
    def measure(n):
        share = on_gpu_by_slots.get(str(n))
        return None if share is None else {"size": 100, "vram": int(share * 100), "on_gpu": share}
    return measure


@pytest.mark.parametrize("fit,expected", [
    ({"1": 1.0, "2": 1.0, "3": 1.0, "4": 1.0}, 4),  # small model, big GPU: the cap
    ({"1": 1.0, "2": 1.0, "3": 0.93}, 2),           # the third slot spills: keep two
    ({"1": 1.0, "2": 0.97}, 1),                     # only one fits entirely
    ({"1": 0.8}, 1),                                # spills already: more would spill more
    ({"1": 0.0}, 2),                                # no GPU: weights shared, two replies
    ({}, 1),                                        # could not load it: stay safe
])
def test_auto_keeps_the_largest_count_that_still_fits_in_vram(fit, expected):
    assert ollama_server.decide(_measured(**fit))[0] == expected


def test_an_ollama_already_running_is_never_restarted(monkeypatch):
    monkeypatch.setattr(ollama_server, "managed_slots", lambda: None)
    monkeypatch.setattr(ollama_server, "is_running", lambda base=None, timeout=2.0: True)
    started = []
    monkeypatch.setattr(ollama_server, "_start", lambda slots: started.append(slots))
    result = ollama_server.ensure_running("gemma4:e2b")
    assert result["managed"] is False and "OLLAMA_NUM_PARALLEL" in result["note"] and started == []


def test_primnox_starts_ollama_with_the_chosen_slots(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MODELS_OLLAMA_PARALLEL", "3")
    monkeypatch.setattr(ollama_server, "managed_slots", lambda: None)
    monkeypatch.setattr(ollama_server, "is_running", lambda base=None, timeout=2.0: False)
    monkeypatch.setattr(ollama_server.shutil, "which", lambda name: "/usr/bin/ollama")
    started = []
    monkeypatch.setattr(ollama_server, "_start", lambda slots: started.append(slots))
    assert ollama_server.ensure_running("gemma4:e2b") == {"managed": True, "slots": 3, "auto": False}
    assert started == [3]


def test_stop_while_waiting_cancels_without_ever_sending_the_request(monkeypatch, slow_ollama):
    from conftest import run_turn, wait_for_turn
    from primnox2.chat import turns
    url, state = slow_ollama
    state["delay"] = 3.0
    _use_local(monkeypatch, url, slots=1)
    first = run_turn(turns.create_conversation("one")["id"], "hi")
    time.sleep(0.4)
    second = run_turn(turns.create_conversation("two")["id"], "hello")
    time.sleep(1.0)                                 # waiting behind the first
    turns.cancel(second)
    assert wait_for_turn(second) == "cancelled"
    assert wait_for_turn(first) == "completed"
    time.sleep(0.5)
    assert state["total"] == 1                      # only the first was ever sent
