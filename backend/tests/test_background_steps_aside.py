"""What a model on this PC does in the background gives way to a reply somebody waits for (models/oneshot.py).

With one slot, the next message stood behind the reading of a chat or its summary for as long as that took; and a summary that
needed more than two minutes was cut off every time, so on a slow PC a long chat never had one (2026-12-24)."""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from primnox2.chat import turns
from primnox2.context import compaction
from primnox2.memory import lately
from primnox2.models import gateway, local_slots, oneshot

SCHEMA = {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}


@pytest.fixture
def slow(monkeypatch):
    """An Ollama that takes `slow.takes` seconds, and sees when it is hung up on."""
    state = SimpleNamespace(takes=0.0, asked=0, says='{"summary": "They plan a trip."}')

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            state.asked += 1
            time.sleep(state.takes)
            raw = json.dumps({"message": {"role": "assistant", "content": state.says}, "done": True}).encode()
            try:
                self.send_response(200)
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            except OSError:
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_port}/v1"
    monkeypatch.setattr(gateway, "active_provider", lambda: (SimpleNamespace(base_url=state.url, is_local=True), "small"))
    monkeypatch.setattr(local_slots, "GATE", local_slots.Gate(lambda: 1))
    yield state
    server.shutdown()


def in_the_background(work):
    out = {}
    thread = threading.Thread(target=lambda: out.update(result=work()), daemon=True)
    thread.start()
    time.sleep(0.4)
    return thread, out


def test_it_gives_way_to_a_reply_at_once(slow):
    slow.takes = 6.0
    thread, out = in_the_background(lambda: oneshot.complete_json([{"role": "user", "content": "sum up"}], SCHEMA, background=True))
    began = time.monotonic()
    said = list(local_slots.gated(lambda: iter(["Hello."])))
    assert said == ["Hello."] and time.monotonic() - began < 2.5
    thread.join(3)
    assert out["result"].data is None and out["result"].unanswered == "later"


def test_what_somebody_waits_for_does_not(slow):
    slow.takes = 1.2
    thread, out = in_the_background(lambda: oneshot.complete_json([{"role": "user", "content": "plan a lesson"}], SCHEMA))
    list(local_slots.gated(lambda: iter(["Hello."])))
    thread.join(5)
    assert out["result"].data == {"summary": "They plan a trip."}


def test_nor_for_other_work_in_the_background(slow):
    slow.takes = 0.8
    ask = lambda: oneshot.complete_json([{"role": "user", "content": "x"}], SCHEMA, background=True)        # noqa: E731
    first, a = in_the_background(ask)
    second, b = in_the_background(ask)
    first.join(5)
    second.join(5)
    assert a["result"].ok and b["result"].ok


def test_it_may_take_its_time(slow, monkeypatch):
    asked = []
    monkeypatch.setattr(oneshot, "_post_and_step_aside", lambda url, payload, timeout: asked.append(timeout) or {"message": {"content": slow.says}})
    assert oneshot.complete_json([{"role": "user", "content": "x"}], SCHEMA, timeout_s=60, background=True).ok and asked == [oneshot.BACKGROUND_S]


def test_a_server_that_is_off_or_answers_an_error_is_said_as_ever(slow):
    off = oneshot.complete_json([{"role": "user", "content": "x"}], SCHEMA, model="m", base_url="http://127.0.0.1:9/v1", background=True)
    assert off.unanswered == "error" and "didn't answer" in off.error


def _long_chat():
    cid = turns.create_conversation("Long")["id"]
    for n in range(8):
        turns.complete(turns.create_turn(cid, f"question {n} " + "and so on " * 150)["turn_id"], "as it was " * 150)
    return cid


def test_a_summary_put_off_is_asked_for_after_the_next_reply(slow):
    """Counted as a failure it would have rested for twice as many replies each time."""
    cid = _long_chat()
    slow.takes = 6.0
    thread, out = in_the_background(lambda: compaction.compact(cid, 4_000))
    list(local_slots.gated(lambda: iter(["Hello."])))
    thread.join(3)
    assert out["result"] is None and cid not in compaction._failed and compaction.stored(cid) is None
    slow.takes = 0.0
    assert compaction.compact(cid, 4_000)["text"] == "They plan a trip."


def test_a_chat_whose_reading_was_put_off_is_read_later(slow, monkeypatch):
    again = []
    monkeypatch.setattr(lately, "soon", lambda cid, incognito=False: again.append(cid))
    cid = turns.create_conversation("News")["id"]
    turns.complete(turns.create_turn(cid, "my interview at infosys is tomorrow and i'm so nervous")["turn_id"], "You've got this.")
    slow.takes = 6.0
    thread, out = in_the_background(lambda: lately.read(cid))
    list(local_slots.gated(lambda: iter(["Hello."])))
    thread.join(3)
    assert out["result"] == 0 and again == [cid] and lately._through(cid) == 0
