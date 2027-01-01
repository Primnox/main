"""Verification Layer fixtures.

One runtime per session: the database path is fixed at configure() time and
worker threads cache their own connections, so re-pointing it per test would
leave threads writing to a database the test no longer knows about. Tests
isolate themselves with their own conversations instead, which is also closer
to how the runtime actually runs.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Set before importing the tool package: the broker reads it at import time.
os.environ.setdefault("PRIMNOX2_AUTO_APPROVE", "all")
# No test may reach the keys saved on this computer (primnox2/memory_keyring.py).
os.environ["PRIMNOX2_KEYRING"] = "memory"

# Computer Use is the one subsystem whose TESTS cannot be gated by a mark alone.
# `pytest.ini` deselects them by default, but deselection happens after
# collection, and collection IMPORTS the module — so on a machine without
# pywin32 (every CI runner: the workflow installs pytest and nothing else)
# `from primnox2.computer import actions` raises during collection and the whole
# run errors out instead of quietly skipping. Refusing to collect the files at
# all is the only thing that happens early enough.
#
# `runtime.py` already survives this for the RUNTIME — it wraps the import and
# falls back to COMPUTER_USE = False — which is exactly why the failure would
# otherwise show up here and nowhere else.
_COMPUTER_AVAILABLE = (
    sys.platform == "win32"
    and importlib.util.find_spec("win32api") is not None
    and importlib.util.find_spec("uiautomation") is not None
    and os.environ.get("PRIMNOX_SKIP_COMPUTER") != "1"
)

# Not named test_computer_*, but each imports a desktop module (win32api,
# win32con or ctypes.windll) at module scope, so on Linux/macOS they broke
# collection and interrupted the whole run. Ignored only where the desktop stack
# is missing; on Windows they stay in the default suite, unmarked.
_DESKTOP_IMPORTING_TESTS = [
    "test_cua_bench.py", "test_cua_loop_fixes.py", "test_draw_checks.py", "test_glow.py",
    "test_input_watch.py", "test_open_item.py", "test_shutdown_release.py",
]

if not _COMPUTER_AVAILABLE:
    collect_ignore_glob = ["test_computer_*.py", "test_tool_surface.py", *_DESKTOP_IMPORTING_TESTS]


def pytest_collection_modifyitems(config, items):
    """Mark the desktop tests by location rather than by editing twelve files.

    Keeping the mark here means a restored or newly added `test_computer_*.py`
    is gated the moment it lands, with no way to forget the decorator — and the
    files stay byte-identical to the commit they were recovered from, which is
    what makes them auditable against `fd32777`.
    """
    for item in items:
        name = os.path.basename(str(item.fspath))
        if name.startswith("test_computer_") or name == "test_tool_surface.py":
            item.add_marker(pytest.mark.computer)

# Set before ANY primnox2 import, because app.py resolves it at module scope:
#
#   APPDATA = Path(os.getenv("PRIMNOX2_HOME", Path.home()/"Documents"/"Primnox2"))
#
# and its startup handler calls db.configure(APPDATA/"primnox.db"). Without this
# the moment a test constructs a TestClient, FastAPI's startup event points the
# whole runtime at the developer's REAL database and the suite starts writing to
# it. Pinning it here makes that impossible rather than merely discouraged.
TEST_HOME = Path(tempfile.mkdtemp(prefix="primnox2-verify-"))
# Nor may a test download the models. The Privacy Mirror's is turned down here, so that messages go
# out with the patterns alone; the tests about the model say otherwise themselves.
os.environ["PRIMNOX2_MODELS"] = str(TEST_HOME / "models")
(TEST_HOME / "models").mkdir()
(TEST_HOME / "models" / "choices.json").write_text('{"mirror": "no"}', encoding="utf-8")
os.environ["PRIMNOX2_HOME"] = str(TEST_HOME)
# No background memory probes against whatever provider a test configures
# (models/memory_probe.py) — tests that want one call probe() directly.
os.environ["PRIMNOX2_MEMORY_PROBE"] = "0"
os.environ["PRIMNOX2_CODE_LOOK"] = "0"               # coding/look.py: tests that want a browser switch it on
os.environ["PRIMNOX2_OPENROUTER_CATALOGUE"] = "0"   # models/or_catalogue.py: no network in tests
# Memory's meaning-based arms are on by default and load a real sentence encoder
# on first use. The suite pins them off, so no test pays for a model or depends on
# one; the tests that exercise an arm turn it on with a fake encoder.
os.environ["PRIMNOX2_MEMORY_EMBEDDINGS"] = "0"
os.environ["PRIMNOX2_MEMORY_EMBEDDINGS_SUPERSEDE"] = "0"
# The search encoder is a second download; tests that want it switch it on with a fake.
os.environ["PRIMNOX2_MEMORY_SEARCH_ENCODER"] = "0"

# Same reasoning, for the model server on this machine. A fresh home seeds
# "Ollama (local)", filled with whatever Ollama reports as installed, so on a
# developer machine running it, a test turn whose provider failed fell back to a
# REAL model. Measured: a 17 GB gemma4 at 16 s a turn. It held a worker long
# enough to time out unrelated upload tests, so whether the suite passed depended
# on what was running on the desk. 0.0.0.0 refuses at once on Windows (a closed
# 127.0.0.1 port costs ~2 s of SYN retries). settings/models reads it at import,
# hence here.
os.environ["OLLAMA_HOST"] = "http://0.0.0.0:9"
# The memory agent is on in the app; a test that wants it turns it on itself,
# so every other save is judged by the rules alone, as the tests expect.
os.environ["PRIMNOX2_MEMORY_AGENT"] = "0"
# The chat drift judges would start a background model call after every scripted
# turn. Pinned off so no test depends on the shipped default; the tests that
# exercise them turn them on themselves.
os.environ["PRIMNOX2_DRIFT_CHAT_CHECKS"] = "0"
# Naming a chat after its reply is the same kind of background call; the tests
# for it (test_smart_titles.py) turn it on or call it themselves.
os.environ["PRIMNOX2_CHAT_SMART_TITLES"] = "0"
# The app warms the tool shortlist's encoder at startup; tests that need it
# load it themselves (tests/test_tool_retrieval_notes.py).
os.environ["PRIMNOX2_TOOL_RETRIEVAL_WARM"] = "0"

from primnox2 import paths                                    # noqa: E402
from primnox2.chat import turns                               # noqa: E402
from primnox2.kernel import scheduler as scheduler_module     # noqa: E402
from primnox2.kernel.events import bus                        # noqa: E402
from primnox2.models import gateway                           # noqa: E402
from primnox2.storage import db                               # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def runtime():
    # The same directory PRIMNOX2_HOME names, so that a TestClient's startup
    # handler reconfiguring the runtime lands on the database the tests are
    # already using instead of a second one.
    root = TEST_HOME
    paths.configure(root)
    db.configure(root / "primnox.db")
    db.init()

    scheduler_module.scheduler.start()
    yield root
    scheduler_module.scheduler.stop()


@pytest.fixture(autouse=True)
def workers_running():
    """Every test starts with a live worker pool.

    Closing `TestClient(app)` runs the app's shutdown: stop(), then join() for
    up to 10 s. When a job outlives that join — a knowledge-graph build does —
    the workers are still alive, winding down, when the next test enqueues.
    `enqueue()`'s self-heal asks whether any worker is ALIVE, sees yes, and
    restarts nothing; the workers then finish, read their stop flag and exit,
    and the job sits queued until the test times out. Seen as the PDF upload
    test failing only in the full run, "timed out waiting for pdf ingestion",
    with its job queued and no worker thread left.

    Fixed here rather than in `enqueue()` on purpose: in the app a stopped
    pool is shutdown, and the vault locks straight after it. Restarting
    workers because a stopped generation is still draining would reopen the
    database under a vault that is being locked.
    """
    s = scheduler_module.scheduler
    if s._stop.is_set() or not any(t.is_alive() for t in s._threads):
        s.start()
    yield


@pytest.fixture(autouse=True)
def nothing_answers_after_its_test():
    """A reply one test leaves running ends with it, and so does what it did to a provider's record.

    A test that looks at the first step of a turn is done before the turn is, and with nobody to answer, a turn goes on
    asking for three seconds. The next test had its scripted answers taken by it, or its fake network called by it: another
    test failed in each full run, each fine by itself (2026-12-27). So did those that came after enough failures to pause
    "active" for two minutes.

    Nor is a chat read for memory in a later test: starting the app queues the unread ones (lately.catch_up) on a thread
    that is sometimes quicker than _chats_are_not_read_afterwards below, and ninety seconds on they took another's answers.
    """
    yield
    from primnox2.chat import ephemeral
    from primnox2.memory import lately
    from primnox2.models import health
    from primnox2.tools.permissions import broker

    left = [r["turn_id"] for r in db.connect().execute(
        "SELECT DISTINCT turn_id FROM jobs WHERE kind = 'chat.reply' AND status IN ('queued', 'running') AND turn_id IS NOT NULL")]
    left += [i for i, t in list(ephemeral._turns.items()) if t["status"] not in turns.TERMINAL]
    for turn_id in left:
        turns.cancel(turn_id)
        broker.cancel_for_turn(turn_id)
    with lately._lock:
        lately._due.clear()
    deadline = time.time() + 10
    while ((left and scheduler_module.replies_in_progress()) or lately._reading) and time.time() < deadline:
        time.sleep(0.02)
    health.reset()


@pytest.fixture(autouse=True)
def default_tunables():
    """A tunable one test stores is gone before the next.

    They live in the session's one database. test_tunables.py left
    context.chars_per_token at 6, so test_token_estimate.py failed whenever the
    same worker ran it afterwards, and passed on its own (2026-12-22).
    """
    yield
    from primnox2.settings import tunables

    if db.connect().execute("SELECT 1 FROM settings WHERE key LIKE 'tunable.%' LIMIT 1").fetchone():
        tunables.reset()


@pytest.fixture(autouse=True)
def empty_calendar():
    """What one test puts on the calendar or the to-do list, or teaches about answers, is gone before the next.

    Every chat is told both (context/service.py), so a "Weather" event another test left was in the prompt of one that
    checks what a model is sent, and it failed only beside that other one (2026-12-24). So are the lines on how they like
    to be answered: test_moment.py's "keep it short" took test_memory.py's 500-token prompt over its limit (2026-12-27).
    """
    yield
    conn = db.connect()
    for table in ("todos", "calendar_events", "calendar_links", "memory_likes"):
        if conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
            with db.tx() as c:
                c.execute(f"DELETE FROM {table}")


@pytest.fixture(scope="session", autouse=True)
def no_beta_network():
    """A test run must never reach Supabase.

    The beta check-in fires from a TestClient's startup handler, on its own
    thread, and would otherwise write a real row from whatever account.json
    the developer's machine happens to hold. Both are off here; the tests that
    exercise them install their own transport over this one.
    """
    import httpx

    from primnox2.account import checkin, controls, rest

    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"a test tried to reach the network: {request.url}")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(rest, "_transport", httpx.MockTransport(refuse))
        mp.setattr(checkin, "start", lambda *_a, **_kw: None)
        mp.setattr(controls, "start", lambda: None)
        yield


@pytest.fixture
def fresh_db():
    """Empty knowledge tables, without re-pointing the database.

    The session runtime above fixes the db path once because worker threads
    cache their own connections; re-pointing per test would leave them writing
    somewhere the test cannot see. Knowledge-graph tests assert on absolute row
    counts, so they clear their own tables instead.

    Deleting nodes cascades to edges, mentions, aliases and cluster members, so
    only the two roots and the standalone state table need naming here.
    """
    from primnox2.knowledge import live as _live

    def _clear():
        with db.tx() as c:
            c.execute("DELETE FROM knowledge_nodes")
            c.execute("DELETE FROM graph_clusters")
            c.execute("DELETE FROM graph_chunk_state")
        _live.drop_all()

    _clear()
    yield
    _clear()


class EventRecorder:
    """Collects everything on the bus, with helpers the assertions read well with."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self._sid = bus.subscribe(self.events.append)

    def stop(self) -> None:
        bus.unsubscribe(self._sid)

    def kinds(self, turn_id: str | None = None) -> list[str]:
        return [e["kind"] for e in self.for_turn(turn_id)]

    def for_turn(self, turn_id: str | None) -> list[dict]:
        if turn_id is None:
            return list(self.events)
        return [e for e in self.events if e.get("turn_id") == turn_id]

    def of_kind(self, kind: str, turn_id: str | None = None) -> list[dict]:
        return [e for e in self.for_turn(turn_id) if e["kind"] == kind]

    def ended(self, turn_id: str, kind: str = "turn.completed") -> dict:
        """What was said of a turn when it ended. The row says so a moment before the bus does, so after wait_for_turn it may still be on
        its way (a Windows run, 2027-01-01)."""
        wait_until(lambda: self.of_kind(kind, turn_id), timeout=5, what=f"{kind} of {turn_id}")
        return self.of_kind(kind, turn_id)[0]["payload"]

    def text(self, turn_id: str | None = None) -> str:
        return "".join(e["payload"]["text"] for e in self.of_kind("token", turn_id))

    def statuses(self, turn_id: str | None = None) -> list[str]:
        return [e["payload"]["status"] for e in self.of_kind("turn.status", turn_id)]


@pytest.fixture
def events():
    rec = EventRecorder()
    yield rec
    rec.stop()


@pytest.fixture
def conversation():
    return turns.create_conversation("Verification")["id"]


@pytest.fixture
def scripted(monkeypatch):
    """Replace the model with a fixed script, so a test asserts on the runtime
    rather than on a provider's mood."""

    def install(*replies: str, chunk: int = 7, delay: float = 0.0):
        state = {"n": 0}

        # `route` is the gate's third output parameter (see
        # models/gateway.stream_completion). A scripted reply never fails
        # over, so it stays empty — but the signature has to accept it or
        # every scripted test fails inside the scheduler instead of the model.
        def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None,
                        route=None, override_profile=None, on_wait=None):
            reply = replies[min(state["n"], len(replies) - 1)]
            state["n"] += 1
            # Report plausible usage the way a real provider does, so the
            # accumulation path is exercised rather than skipped in tests.
            if usage is not None:
                usage["input_tokens"] = sum(len(m["content"]) for m in messages) // 4
                usage["output_tokens"] = len(reply) // 4
                usage["model"] = "scripted"
            for i in range(0, len(reply), chunk):
                if delay:
                    time.sleep(delay)
                yield reply[i:i + chunk]

        monkeypatch.setattr(gateway, "stream_completion", fake_stream)
        return state

    return install


def run_turn(conversation_id: str, text: str, *, asset_ids: tuple[str, ...] = ()) -> str:
    """Create a turn and enqueue its reply, exactly as the HTTP layer does."""
    from primnox2.assets import service as assets

    # scheduler.enqueue() self-heals a stopped worker pool (see its own
    # comment) — no need to duplicate that check here.
    turn = turns.create_turn(conversation_id, text)
    for aid in asset_ids:
        assets.attach(turn["turn_id"], aid)
    scheduler_module.enqueue(turn["turn_id"], "chat.reply",
                             {"conversation_id": conversation_id, "text": text})
    return turn["turn_id"]


def wait_for_turn(turn_id: str, timeout: float = 60.0) -> str:
    """Block until the turn reaches a terminal status. Returns that status.

    Asks the runtime rather than the table: an incognito turn has no row, and
    reading one directly waits forever for a status that will never appear.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = turns.status_of(turn_id)
        if status in turns.TERMINAL:
            return status
        time.sleep(0.05)
    raise AssertionError(
        f"turn {turn_id} never terminated (stuck in {turns.status_of(turn_id) or 'missing'})")


def wait_until(predicate, timeout: float = 20.0, what: str = "condition") -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


@pytest.fixture
def mirror_on(monkeypatch):
    """The Privacy Mirror as somebody has it who switched it on; it is off by itself (settings/service.py mirror_on)."""
    from primnox2.storage import db
    monkeypatch.setenv("PRIMNOX2_PRIVACY_MIRROR", "on")
    yield
    with db.tx() as c:
        c.execute("DELETE FROM settings WHERE key = 'privacy.mirror_enabled'")


@pytest.fixture(scope="session")
def sandbox_ready():
    """Ensure an execution backend exists, or skip the tests that need one.

    Provisioning is slow on a cold machine, so it happens once per session.
    """
    from primnox2.sandbox import supervisor

    backend = supervisor.available_backend()
    if backend is None:
        pytest.skip("no sandbox backend available and unsandboxed execution not permitted")
    return backend


@pytest.fixture(autouse=True)
def _chats_are_not_read_afterwards(request, monkeypatch):
    """What is going on lately (memory/lately.py) is read by a thread once a chat has gone quiet: in whatever
    test runs by then, with that test's model."""
    if request.module.__name__.rpartition(".")[2] != "test_memory_lately":
        monkeypatch.setattr("primnox2.memory.lately.soon", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def nobody_asks_npm(monkeypatch):
    """Which packages are widely used is npm's to say (coding/command_known.py). In tests it is said here."""
    from primnox2.coding import command_known

    def on_npm(name: str) -> bool:
        if name in ("no-connection",):
            raise OSError("no connection")
        return name in ("knip", "madge", "sort-package-json", "lighthouse")
    monkeypatch.setattr(command_known, "_on_npm", on_npm)
