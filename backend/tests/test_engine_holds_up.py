"""What the engine bench (scripts/engine_bench) found on 2026-12-22, each kept as a fast test."""
from __future__ import annotations

import errno
import http.client
import os
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
from pathlib import Path

import pytest

from primnox2.context import compaction
from primnox2.models import failures, gateway, health, routing
from test_model_failover import FakeProvider, http_error


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    health.reset()
    monkeypatch.setattr(gateway, "AGAIN_AFTER_S", (0.5, 0.5))
    yield
    health.reset()


class Hosted(FakeProvider):
    """A hosted provider that fails `times` times, then answers."""
    is_local = False

    def __init__(self, times, error, **kw):
        super().__init__(**kw)
        self.times, self.error = times, error

    def stream(self, messages, model=None, usage=None, thinking=False, on_thinking=None):
        if messages[-1]["content"] != "hi":             # the title of another test's chat, on a thread of its own: failed once under load
            yield "{}"
            return
        self.calls += 1
        if self.calls <= self.times:
            raise self.error()
        yield from self.tokens


def route(monkeypatch, *providers):
    monkeypatch.setenv("PRIMNOX2_PRIVACY_MIRROR", "off")
    chain = [routing.Candidate(provider=p, model="m", label=f"p{i}") for i, p in enumerate(providers)]
    monkeypatch.setattr(routing, "chain", lambda *a, **k: list(chain))


def KEY(p):
    return routing.Candidate(provider=p, model="m", label="p0").key


def ask():
    return "".join(gateway.stream_completion([{"role": "user", "content": "hi"}]))


@pytest.mark.parametrize("error", [lambda: http_error(502, "bad gateway"), lambda: ConnectionResetError("connection reset by peer")])
def test_a_providers_stumble_is_asked_again_and_not_held_against_it(monkeypatch, error):
    p = Hosted(2, error)
    route(monkeypatch, p)
    assert ask() == "hello world" and p.calls == 3
    assert health.circuit(KEY(p)).failure_count == 0 and not health.is_open(KEY(p))


def test_one_that_stays_down_fails_after_three_and_one_that_says_no_is_not_asked_again(monkeypatch):
    p = Hosted(99, lambda: http_error(500, "oops"))
    route(monkeypatch, p)
    with pytest.raises(Exception):
        ask()
    assert p.calls == 3
    health.reset()
    refused = Hosted(99, lambda: http_error(401, "invalid api key"))
    route(monkeypatch, refused)
    with pytest.raises(Exception):
        ask()
    assert refused.calls == 1


def test_with_another_to_go_to_it_is_asked_once_more_only_and_a_local_one_not_at_all(monkeypatch):
    down, other = Hosted(99, lambda: http_error(503, "unavailable")), Hosted(0, None, base_url="https://other.test/v1")
    route(monkeypatch, down, other)
    assert ask() == "hello world" and (down.calls, other.calls) == (2, 1)
    health.reset()
    local = FakeProvider(raises=ConnectionRefusedError("connection refused"))
    route(monkeypatch, local)
    with pytest.raises(Exception):
        ask()
    assert local.calls == 1


def test_stop_ends_the_wait_before_asking_again(monkeypatch):
    monkeypatch.setattr(gateway, "AGAIN_AFTER_S", (30.0, 30.0))
    p = Hosted(99, lambda: http_error(502, "x"))
    route(monkeypatch, p)
    began = time.monotonic()
    with pytest.raises(Exception):
        list(gateway.stream_completion([{"role": "user", "content": "hi"}], on_wait=lambda _n: False))
    assert time.monotonic() - began < 3 and p.calls == 1


def test_a_summary_that_keeps_failing_is_tried_less_and_less(monkeypatch):
    tries = []

    def fails(cid, budget, **_):
        tries.append(1)
        compaction._give_it_a_rest(cid)
    monkeypatch.setattr(compaction, "compact", fails)
    cid = "conv_rest"
    for _ in range(40):
        compaction.schedule(cid, 100, 100, 0, incognito=False, wait=True)
    assert len(tries) == 5          # at 1, 4, 9, 18 and 35: forty replies used to be forty tries


def test_more_chats_than_three_are_answered_at_once(scripted, monkeypatch):
    from conftest import run_turn, wait_for_turn
    from primnox2.chat import turns
    together, most, lock, go = [0], [0], threading.Lock(), threading.Event()

    def stream(messages, usage=None, **_):
        with lock:
            together[0] += 1
            most[0] = max(most[0], together[0])
            if together[0] == 6:
                go.set()
        go.wait(5)
        with lock:
            together[0] -= 1
        yield "ok"
    monkeypatch.setattr(gateway, "stream_completion", stream)
    ids = [run_turn(turns.create_conversation(f"c{i}")["id"], "hi") for i in range(6)]
    assert [wait_for_turn(t) for t in ids] == ["completed"] * 6 and most[0] == 6


def test_background_work_leaves_room_for_replies():
    from conftest import run_turn, wait_for_turn, wait_until
    from primnox2.chat import turns
    from primnox2.kernel import scheduler as sched
    hold, running = threading.Event(), []

    def slow(self, job):
        running.append(job["id"])
        hold.wait(60)                                   # let go below; ten seconds were over before the reply on a busy PC
        self._finish(job["id"], "completed")
    sched.HANDLERS["maintenance.bench"] = slow
    try:
        for _ in range(12):
            sched.enqueue(None, "maintenance.bench", {})
        wait_until(lambda: len(running) >= sched.BACKGROUND_AT_ONCE, what="background work started")
        assert wait_for_turn(run_turn(turns.create_conversation("x")["id"], "hi")) in ("completed", "failed")
        assert len(running) == sched.BACKGROUND_AT_ONCE
    finally:
        hold.set()
        wait_until(lambda: len(running) == 12, what="the rest ran")
        sched.HANDLERS.pop("maintenance.bench")


@pytest.mark.parametrize("given", [True, False])
def test_a_model_given_when_starting_outlives_the_saved_one(tmp_path, given):
    code = ("import os\nfrom pathlib import Path\nfrom primnox2 import paths\nfrom primnox2.storage import db\n"
            f"paths.configure(Path({str(tmp_path)!r})); db.configure(Path({str(tmp_path / 'p.db')!r})); db.init()\n"
            "from primnox2.settings import models\n"
            "models.save({'name': 'Saved', 'base_url': 'https://saved.test/v1', 'model': 's'}); models._write(models.ACTIVE_KEY, 'Saved')\n"
            "models.apply_active(); print(os.environ['PRIMNOX_BASE_URL'])")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PRIMNOX_")} | {"PRIMNOX2_KEYRING": "memory"}
    if given:
        env |= {"PRIMNOX_BASE_URL": "https://given.test/v1", "PRIMNOX_MODEL": "g"}
    out = subprocess.run([sys.executable, "-c", code], env=env, cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True)
    assert out.stdout.strip() == ("https://given.test/v1" if given else "https://saved.test/v1"), out.stderr


U = urllib.error.URLError


@pytest.mark.parametrize("error,kind", [
    (ConnectionResetError(errno.ECONNRESET, "Connection reset by peer"), failures.NETWORK_ERROR),
    (U(ConnectionResetError(10054, "Eine vorhandene Verbindung wurde vom Remotehost geschlossen")), failures.NETWORK_ERROR),
    (http.client.RemoteDisconnected("Remote end closed connection without response"), failures.NETWORK_ERROR),
    (http.client.IncompleteRead(b"", 10), failures.NETWORK_ERROR), (BrokenPipeError(32, "Broken pipe"), failures.NETWORK_ERROR),
    (U(ssl.SSLEOFError(8, "EOF occurred in violation of protocol")), failures.NETWORK_ERROR),
    (U(socket.gaierror(11001, "getaddrinfo failed")), failures.NETWORK_ERROR), (U(OSError(errno.EHOSTUNREACH, "No route to host")), failures.NETWORK_ERROR),
    (U(ConnectionRefusedError(111, "Connection refused")), failures.NETWORK_ERROR), (U(TimeoutError("timed out")), failures.TIMEOUT),
    (RuntimeError("overloaded_error: Overloaded"), failures.PROVIDER_5XX), (RuntimeError("api_error: Internal server error"), failures.PROVIDER_5XX),
    (U(ssl.SSLCertVerificationError("certificate verify failed")), failures.UNKNOWN), (ValueError("a bug of ours"), failures.UNKNOWN)])
def test_a_failed_connection_is_known_for_one(error, kind):
    found = failures.from_exception(error, "p", "m")
    assert found.type == kind and found.retryable is (kind != failures.UNKNOWN)
