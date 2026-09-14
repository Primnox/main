"""Can a real model actually drive a real window, end to end?

`bench_computer_use.py` measures the substrate with no model in the loop, and
`bench_tool_surface.py` measures whether a model picks the right tool NAME. Both
were passing while the plan document still carried the honest admission that
matters more than either: *no model has actually driven these tools end to end —
the tests exercise the layer directly.*

This closes that. A real local model gets Primnox's real system prompt, its
replies go through the real `runtime.parse_call` / `runtime.execute` /
`runtime.format_result` loop, and the tool calls land on a real window. Nothing
here is simulated except the user clicking "Allow", which is done by answering
the permission event the same way the UI does.

The verdict is not the model's word for it. `control` is checked by reading the
field back through UI Automation directly — a separate path from the one the
write went out on — because the entire premise of the verification layer is
that a report of success and an actual effect are different claims.

Usage:
    python scripts/bench_desktop_e2e.py                    # qwen3.5:9b
    python scripts/bench_desktop_e2e.py --model gemma4:26b-a4b-it-q4_K_M
    python scripts/bench_desktop_e2e.py --route cua        # force the driver
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tests"))

# Before any primnox2 import, exactly as `tests/conftest.py` does it and for the
# same reason: `app.py` resolves PRIMNOX2_HOME at module scope, so without this
# a benchmark run writes its events and assets into the developer's real
# database. A throwaway directory keeps the measurement out of live data.
_HOME = Path(tempfile.mkdtemp(prefix="primnox2-e2e-"))
os.environ["PRIMNOX2_HOME"] = str(_HOME)
os.environ.setdefault("PRIMNOX2_AUTO_APPROVE", "all")

import win32gui                                            # noqa: E402
import win32process                                        # noqa: E402

from primnox2 import paths                                 # noqa: E402
from primnox2.chat import turns                            # noqa: E402
from primnox2.computer import session as sessions          # noqa: E402
from primnox2.computer import targets, tree                # noqa: E402
from primnox2.kernel.events import bus                     # noqa: E402
from primnox2.storage import db                            # noqa: E402
from primnox2.tools import runtime                         # noqa: E402
from primnox2.tools.permissions import ALLOW_ONCE, broker  # noqa: E402
from primnox2.tools.registry import ToolContext            # noqa: E402


def configure_storage() -> None:
    """The runtime writes as it works — every tool call and result is an event
    row — so the store has to exist before the first `execute`."""
    paths.configure(_HOME)
    db.configure(_HOME / "primnox.db")
    db.init()

OLLAMA = "http://127.0.0.1:11434/api/chat"
WINDOW_CLASS = "PrimnoxTestWindow"
TEST_WINDOW = ROOT / "backend" / "tests" / "_testwindow.py"

# What the model is asked for, and the string that proves it happened. Kept the
# same as the task the plan document benchmarked (7 tool calls / 8 round-trips
# before `run_steps`, 3 / 4 after) so the numbers stay comparable.
PHRASE = "HELLO FROM THE MODEL"

# The turn ends when the model stops calling tools, but a model that has lost
# the thread will call them forever. `tools.max_steps` is the runtime's own
# ceiling; this matches it rather than inventing a second one.
MAX_STEPS = 8


class Approver:
    """The user, clicking Allow.

    `control_window` is `always_ask`, which deliberately overrides
    PRIMNOX2_AUTO_APPROVE — the window grant is the only boundary Computer Use
    has, so it cannot be configured away. A harness therefore has to answer it
    rather than disable it, which is also the honest thing to measure: the
    approval round-trip is part of the real flow.
    """

    def __init__(self) -> None:
        self.approved: list[str] = []
        self.actions: list[str] = []
        self._granted: set[str] = set()
        self._stop = threading.Event()
        self._sid = bus.subscribe(self._on)
        # A poller as well as the subscription, and it is not belt-and-braces
        # for its own sake. `bus.emit` DROPS an event whose conversation row is
        # gone — correctly, since a cascade would delete it anyway — and the
        # first version of this harness passed a conversation id it had never
        # created. Every event vanished, nothing was ever approved, and the
        # symptom was a benchmark that sat for the full 600s permission
        # timeout and then reported the model as having been denied.
        #
        # The conversation is real now, so the subscription works. The poller
        # stays because a harness that hangs for ten minutes on a wiring
        # mistake teaches you nothing about the model.
        self._poller = threading.Thread(target=self._poll, daemon=True)
        self._poller.start()

    def _grant(self, request_id: str, action: str) -> None:
        if request_id in self._granted:
            return
        self._granted.add(request_id)
        self.approved.append(action)
        # Answered off-thread: `broker.request` is blocking the worker that
        # asked, so resolving inline would deadlock against it.
        threading.Thread(target=broker.resolve,
                         args=(request_id, ALLOW_ONCE), daemon=True).start()

    def _on(self, event: dict) -> None:
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == "permission.request" and payload.get("choice") is None:
            self._grant(payload.get("job_id"), payload.get("action") or "?")
        elif kind == "computer.action":
            self.actions.append(payload.get("description") or "")

    def _poll(self) -> None:
        while not self._stop.wait(0.1):
            for request_id, pending in list(broker._pending.items()):
                if pending.kind == "permission" and pending.choice is None:
                    self._grant(request_id, pending.action)

    def stop(self) -> None:
        self._stop.set()
        bus.unsubscribe(self._sid)


def spawn_window() -> tuple[subprocess.Popen, targets.Target]:
    title = f"Primnox E2E {time.time_ns()}"
    process = subprocess.Popen([sys.executable, str(TEST_WINDOW), title])
    for _ in range(80):
        time.sleep(0.25)
        hwnd = win32gui.FindWindow(WINDOW_CLASS, title)
        if hwnd:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            return process, targets.resolve(f"win_{hwnd}_{pid}")
    process.terminate()
    raise SystemExit("the test window never opened")


def chat(model: str, messages: list[dict], timeout: float, think: bool) -> str:
    body = json.dumps({
        "model": model,
        "messages": messages,
        "stream": False,
        # Measured in the plan document: temperature 0.0 gave 10/15 correct
        # tool choices against 8/15 at the provider default.
        "options": {"temperature": 0.0},
        # qwen3.5 and gemma4 both advertise `thinking`. Off by default because
        # it costs seconds per step, and this measures the tool loop rather
        # than the reasoning — but see `--think`: a reasoning model with its
        # reasoning disabled is not the model anybody would actually deploy.
        "think": think,
    }).encode()
    request = urllib.request.Request(
        OLLAMA, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.load(response)
    return (payload.get("message") or {}).get("content") or ""


def run(model: str, route: str, timeout: float, think: bool) -> int:
    configure_storage()
    process, target = spawn_window()
    # Real rows, not invented ids. Events carry foreign keys to both, and an
    # event naming a conversation that does not exist is dropped before it ever
    # reaches a subscriber — which silently disables the approver, the action
    # timeline, and everything else this harness reads.
    conversation = turns.create_conversation("Desktop E2E")["id"]
    turn = turns.create_turn(conversation, "bench")["turn_id"]
    approver = Approver()
    ctx = ToolContext(conversation_id=conversation, turn_id=turn)

    if route == "cua":
        # Force every window read through the Cua Driver, so the model's refs
        # are `c*` and every action it takes afterwards resolves through
        # `cua._Node` rather than a live COM handle. Done by swapping the read
        # rather than by changing precedence, because in production the driver
        # is a FALLBACK — `_read_window` reaches for it only when the native
        # walk comes back blind — and a benchmark that quietly promoted it
        # would be measuring a configuration nobody runs.
        sessions.Session.read_tree = sessions.Session.read_cua

    task = (f'Type "{PHRASE}" into the window titled "{target.title}".')
    print(f"model    : {model}")
    print(f"window   : {target.label()}  (foreground={target.foreground})")
    print(f"task     : {task}")
    print(f"route    : {route}")
    print()

    messages = [
        {"role": "system", "content": runtime.system_prompt(
            conversation_id=conversation, request=task)},
        {"role": "user", "content": task},
    ]

    calls: list[str] = []
    round_trips = 0
    started = time.perf_counter()
    final = ""

    try:
        for step in range(MAX_STEPS):
            round_trips += 1
            try:
                reply = chat(model, messages, timeout, think)
            except (urllib.error.URLError, TimeoutError) as exc:
                print(f"  ! ollama did not answer: {exc}")
                break

            call = runtime.parse_call(reply)
            if call is None:
                final = runtime.visible_text(reply)
                print(f"  [{step + 1}] no tool call — the model answered")
                break

            name = call["name"]
            if call.get("malformed"):
                print(f"  [{step + 1}] {name}: MALFORMED ({call['malformed']})")
                messages += [
                    {"role": "assistant", "content": reply},
                    {"role": "user",
                     "content": runtime.correction_for(name, call["malformed"])},
                ]
                continue

            calls.append(name)
            result = runtime.execute(name, call["arguments"], ctx)
            status = result.get("status", "success")
            shown = json.dumps(call["arguments"])[:88]
            print(f"  [{step + 1}] {name}{shown} -> {status}: "
                  f"{(result.get('summary') or '')[:88]}")
            messages += [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": runtime.format_result(result)},
            ]

        elapsed = time.perf_counter() - started

        # ── The verdict, taken independently of anything the model said ──
        landed = ""
        snapshot = tree.read(targets.resolve(target.handle))
        field = tree.find_text_target(snapshot)
        if field is not None:
            landed = tree.live_value(field) or field.value

        print()
        print(f"tool calls   : {len(calls)}  {calls}")
        print(f"round trips  : {round_trips}")
        print(f"approvals    : {approver.approved}")
        print(f"desktop log  : {len(approver.actions)} actions")
        for line in approver.actions:
            print(f"   - {line[:100]}")
        print(f"elapsed      : {elapsed:.1f}s")
        print(f"field reads  : {landed!r}")
        if final:
            print(f"model said   : {final[:200]}")
        print()

        ok = PHRASE.lower() in landed.lower()
        print("RESULT: PASS — the text is really in the window"
              if ok else
              "RESULT: FAIL — the field does not contain the phrase")
        return 0 if ok else 1
    finally:
        active = sessions.current(conversation)
        if active:
            active.close("benchmark finished")
        approver.stop()
        process.terminate()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--route", default="native", choices=("native", "cua"))
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--think", action="store_true",
                        help="let a reasoning model reason between steps")
    args = parser.parse_args()
    return run(args.model, args.route, args.timeout, args.think)


if __name__ == "__main__":
    raise SystemExit(main())
