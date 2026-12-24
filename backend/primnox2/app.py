"""Gateway — transport only, no business logic (ARCH §4).

HTTP for commands, WebSocket for the event stream. The socket is the only way
events reach a client; no subsystem writes to it directly (CRS §12.5).

Every handler here is a thin call into a service. When a handler starts making
decisions, that decision belongs in a service instead — the shape of this file
is the guard against a second `core.py` growing in the transport layer.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import re
import shutil
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Path as PathParam, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

from . import paths
from .assets import preview
from .assets import service as assets
from .chat import turns
# At startup, not on first use: "since Primnox started" counts from its import.
from .chat import usage as usage_stats
from .cognition import session as session_context
from .kernel import scheduler
from .kernel.events import bus
from .knowledge import facts
from .knowledge import flowchart
from .knowledge import importer as knowledge_importer
from .knowledge import service as knowledge_service   # noqa: F401 — registers memory.graph_build
from .memory import hears, service as memory
from .models import spend
from .settings import cli_connections
from .settings import models as model_profiles
from .settings import service as settings_service
from .settings import tunables
from .sandbox import manager as sandbox
from .sandbox import supervisor
from .kernel.trace import recorder
from .request_body import json_object
from .storage import db, vault
from .account import backup as account_backup
from .account import checkin as account_checkin
from .account import escrow as account_escrow
from .account import routes as account_routes
from .study import routes as study_routes
from .artifacts import routes as artifact_routes
from .artifacts import service as artifacts
from .tools import registry as tool_registry
from .tools import runtime as tools          # noqa: F401 — registers builtin tools
from .tools.permissions import broker
from .workspaces import service as workspaces

CRS_VERSION = "CRS/1.0"
# Most events a reconnect replays before it asks the client to resync instead.
REPLAY_LIMIT = 5000

APPDATA = Path(os.getenv("PRIMNOX2_HOME", Path.home() / "Documents" / "Primnox2"))
_APP_ORIGINS = {"tauri://localhost", "http://tauri.localhost", "https://tauri.localhost"}
# Vite's dev servers. The installed app loads its UI from the Tauri origins
# above and never from these — trusting them there would let any page served
# on localhost:5173 or :5273 (any Vite project, any local tool) drive the
# account API: switch escrow on, sign out, read the signed-in email.
_DEV_ORIGINS = {
    "http://localhost:5273", "http://127.0.0.1:5273",
    "http://localhost:5173", "http://127.0.0.1:5173",
}


# The terminal client (primnox2/cli.py). /ws refuses an upgrade with no
# Origin, and the CLI is not a browser, so it names itself. No web page can
# send this: a browser always attaches the page's own origin, and no page is
# served from a `primnox-cli:` scheme. A local process could already send any
# Origin it liked, so admitting this one widens nothing.
_CLI_ORIGINS = {"primnox-cli://localhost"}

# Remote control's connector (remote/connector.py) makes the requests of a
# browser using this PC over loopback under this name, so the routes see them the way they
# see the window's own and the middleware below can hold them to
# remote/policy.py. Like the CLI's, no page can send it.
from .remote import policy as remote_policy  # noqa: E402
from . import local_key  # noqa: E402
_REMOTE_ORIGINS = {remote_policy.ORIGIN}


def allowed_origins(frozen: bool) -> set[str]:
    base = set(_APP_ORIGINS) if frozen else _APP_ORIGINS | _DEV_ORIGINS
    return base | _CLI_ORIGINS | _REMOTE_ORIGINS


def allowed_hosts(testing: bool) -> list[str]:
    # "testserver" is the Host header FastAPI's TestClient sends. Outside the
    # test suite it is just a single-label name, and on a LAN one of those can
    # be answered by anyone (LLMNR / NetBIOS) — the rebinding this list exists
    # to stop.
    return ["127.0.0.1", "localhost", "[::1]"] + (["testserver"] if testing else [])


ALLOWED_ORIGINS = allowed_origins(frozen=bool(getattr(sys, "frozen", False)))

app = FastAPI(title="Primnox V2")


# Registered first, so it sits inside CORS: an unexpected crash still answers
# with CORS headers and a sentence. Without it the browser hid the bare 500
# behind "Failed to fetch", which the app reads as the backend being offline.
@app.middleware("http")
async def _unexpected_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:                                              # noqa: BLE001
        import logging
        logging.getLogger("primnox2.app").exception(
            "unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            {"detail": "Something went wrong in Primnox's background service. "
                       "Try again, and restart Primnox if it keeps happening."},
            status_code=500)

# A name that resolves to 127.0.0.1 is same-origin with this server, so the
# Origin check below cannot see it (DNS rebinding). The Host header is what
# tells "the app talking to its own backend" from "a page on the internet
# pointed at your machine", and only these names are this backend's.
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=allowed_hosts(testing="pytest" in sys.modules),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(ALLOWED_ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(account_routes.router)
app.include_router(study_routes.router)
app.include_router(artifact_routes.router)
from .remote import routes as remote_routes  # noqa: E402
app.include_router(remote_routes.router)
from .account import admin_proxy  # noqa: E402
app.include_router(admin_proxy.router)

# CSRF defense for every state-changing HTTP route. CORS above governs
# whether a browser lets a page READ a cross-origin response; it does
# nothing to stop the page from SENDING the request in the first place, so
# without this a page loaded from anywhere could POST /vault/setup or PATCH
# /settings against this loopback server with no interaction beyond loading
# it. /ws already checks Origin for exactly this reason (see its handler's
# comment) — this is the same check for the HTTP side, which had never had
# one.
#
# A real browser attaches Origin to every cross-origin request for these
# methods regardless of whether it needed a preflight, which is what makes
# checking it here sufficient — there is no user session here to bind a
# CSRF token to, only the app's own known set of front-end origins.
#
# Unlike /ws, a MISSING Origin is let through rather than refused. A
# websocket upgrade is always sent by a real browser with Origin attached, so
# its absence is itself suspicious; an ordinary HTTP request has legitimate
# origin-less callers this app must keep working — the test suite's
# TestClient, and any local curl/script a developer points at their own
# loopback port. Failing open on absence still blocks every real
# cross-origin browser attack, which is the actual threat this defends
# against.
_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


#
# That leaves every program on this PC, which sends whatever Origin it likes or
# none: a command the model ran could curl this API as the person. local_key.py
# is what tells those from the window; reads need it as much as writes do.
@app.middleware("http")
async def _verify_origin(request: Request, call_next):
    if not local_key.allows(request.method, request.url.path, request.headers):
        return JSONResponse({"detail": local_key.REFUSED}, status_code=401)
    origin = request.headers.get("origin")
    if request.method in _UNSAFE_METHODS:
        if origin is not None and origin not in ALLOWED_ORIGINS:
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    # The second check of what a browser using this PC may ask (the connector
    # made the first): reads included, since some of what stays on the PC is a read.
    if origin in _REMOTE_ORIGINS:
        path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        why = remote_policy.refused(request.method, path)
        if why:
            return JSONResponse({"detail": why}, status_code=403)
    return await call_next(request)


_clients: set[WebSocket] = set()
_loop: asyncio.AbstractEventLoop | None = None
_push_sub_id: int | None = None


def _bring_back_memories() -> None:
    from .memory import service as memory_service
    try:
        memory_service.backfill_topics()                # the words a topic goes by change; not at the first thing remembered
        from .memory import erasing
        erasing.clear_out()                             # what was forgotten a month ago
        if settings_service.all_settings().get("memory.brought_back"):
            return
        back = memory_service.bring_back()
        with db.tx() as c:
            c.execute("INSERT INTO settings (key,value,updated_at) VALUES ('memory.brought_back','true',?) ON CONFLICT(key) DO NOTHING", (memory_service.now_ms(),))
        if back:
            print(f"[boot] memories brought back: {len(back)}")
    except Exception:                               # noqa: BLE001 - next start, then
        logging.getLogger("primnox2.boot").warning("could not look over the replaced memories", exc_info=True)


@app.on_event("startup")
async def _startup() -> None:
    global _loop
    _loop = asyncio.get_running_loop()
    bus.bind_loop(_loop)

    paths.configure(APPDATA)
    local_key.leave(APPDATA, int(os.getenv("PRIMNOX2_PORT") or 4109))
    from .tools import user_tools
    user_tools.load_saved()

    # Encryption (storage/vault.py prepare(), .planning/specs/sqlcipher-database.md).
    # With encryption on, primnox.db is a SQLCipher database, encrypted on disk
    # while the app runs too. Turning it on or off from Settings only records
    # the intent; prepare() converts the database here, before storage.db ever
    # opens it — the one point in the process where no other thread exists to
    # hold a connection to the file being replaced. It also finishes any
    # conversion a crash interrupted, and moves an install from the old
    # .vault-at-shutdown format over on its first start.
    #
    # Where a plaintext primnox.db and an older .vault both exist (a crash
    # before the old format's clean-shutdown lock), the plaintext is the newer
    # copy and is the one converted; the stale .vault is never decrypted over it.
    db_path = APPDATA / "primnox.db"
    try:
        db_key = vault.prepare(db_path)
    except PermissionError as exc:
        # No key in the keychain (e.g. a fresh machine) — surface this loudly
        # rather than silently booting against a stale or absent database.
        raise RuntimeError(
            f"Local vault is locked and could not be unlocked automatically: {exc}. "
            "Unlock it with the stored mnemonic before starting the server."
        ) from exc
    print(f"[boot] local vault: {vault.state(db_path)}")
    # The 12 words stay in the keychain only while beta escrow uploads them;
    # older versions kept them always. Opening the database needs only the key.
    if not account_escrow.enabled(APPDATA):
        vault.forget_phrase()

    db.configure(db_path, key=db_key)
    db.init()

    # Stored settings become environment variables here, immediately after the
    # database opens and before anything reads configuration. Later is too late:
    # `gateway.active_provider()` resolves from os.environ, so a setting applied
    # after the first turn would look like it had not saved.
    applied = settings_service.apply_to_environment()
    if applied:
        print(f"[boot] settings applied: {', '.join(applied)}")
    # After the flat settings, so an activated profile is what wins — it is the
    # more specific statement of intent, and it carries the key.
    active_profile = model_profiles.apply_active()
    # Off the startup path: the bridge can take seconds to come up.
    threading.Thread(target=cli_connections.start_bridge_for_active, args=(active_profile,),
                     name="primnox2-cli-bridge", daemon=True).start()
    if active_profile:
        print(f"[boot] model profile: {active_profile}")

    swept = db.sweep_on_boot()
    swept["executions_failed"] = sandbox.sweep_on_boot()
    swept["assets_failed"] = assets.sweep_on_boot()
    if any(swept.values()):
        print(f"[boot] swept interrupted work: {swept}")

    # Off the startup path, and once: a second daughter had retired the first.
    threading.Thread(target=_bring_back_memories, name="primnox2-memory-back", daemon=True).start()

    global _push_sub_id
    _push_sub_id = bus.subscribe(_push_to_clients)
    recorder.start()
    scheduler.scheduler.start()
    # After db.init(): the schedule reads its interval from the tunables table.
    account_backup.start_scheduler(APPDATA)
    # Beta only: says this build is still in use, on its own thread so a slow
    # network cannot delay the window. Does nothing when signed out or off.
    account_checkin.start(APPDATA)

    # Provisioning shells out to icacls across the interpreter tree and takes
    # over a minute on a cold machine. Warming it on a background thread keeps
    # startup instant while still having isolation ready before the first
    # execution asks for it.
    _spawn_sandbox_warm_once()

    # Same treatment, for the same reason: spawning the gateway and waiting for
    # it to answer takes seconds, and none of that belongs on the event loop.
    _spawn_omniroute_once()
    _spawn_local_model_warm_once()
    _spawn_retrieval_warm_once()

    # A packaged backend that was killed outright left the Cua Driver's cursor
    # on screen (it lives in the driver's process). Dev runs and tests start
    # the app over and over, and must not reach for the real driver each time.
    if tools.COMPUTER_USE and getattr(sys, "frozen", False):
        from .computer import cursor as computer_cursor
        threading.Thread(target=computer_cursor.clear_leftover, name="primnox2-cursor-clear",
                         daemon=True).start()

    # Remote control (remote/): connects to the relay only if it was switched
    # on, and on its own thread, so a slow network never holds up start-up.
    try:
        from .remote import connector as remote_connector
        remote_connector.apply(APPDATA)
    except Exception as exc:
        print(f"[boot] remote control not started: {exc}")

    # Chats of the last days that ended with Primnox, for what is going on in the person's life.
    from .memory import lately as _lately
    threading.Thread(target=_lately.catch_up, name="primnox2-lately-start", daemon=True).start()

    # Code sessions' schedules and watchers (coding/schedules.py): one that
    # came due while Primnox was closed runs once, now.
    try:
        from .coding import schedules as _code_schedules
        _code_schedules.ensure_running()
    except Exception as exc:
        print(f"[boot] schedules not started: {exc}")

    print(f"[boot] Primnox V2 ({CRS_VERSION}) on 127.0.0.1:{os.getenv('PRIMNOX2_PORT') or 4109} · db={APPDATA / 'primnox.db'}")


@app.on_event("shutdown")
async def _shutdown() -> None:
    """The mirror image of the vault-unlock in _startup(): re-encrypt
    primnox.db and remove the plaintext, but only once nothing else can be
    mid-write to it.

    stop() alone is not that guarantee — it only stops workers from claiming
    NEW jobs. join() waits (up to 10s) for whatever a worker already claimed
    to actually finish, which is what vault.lock_vault()'s "nothing else can
    be mid-write" requires. A job that is still running after 10s (a long
    model call, most likely) means lock is skipped rather than risking a
    torn write mid-encrypt — the plaintext is left as-is, exactly V1's own
    documented fallback for a shutdown it cannot cleanly complete.
    """
    local_key.forget(APPDATA)
    try:
        from .mcp import manager as _mcp_servers
        _mcp_servers.close_all()
    except Exception:
        pass
    try:
        from .coding import schedules as _code_schedules
        _code_schedules.stop()
    except Exception:
        pass
    try:
        from .remote import connector as remote_connector
        remote_connector.shutdown()
    except Exception:
        pass
    global _loop, _push_sub_id
    scheduler.scheduler.stop()
    clean = scheduler.scheduler.join(timeout=10.0)
    # The Ollama Primnox started for a local profile goes with it; one it
    # found already running is never touched.
    from .models import ollama_server
    ollama_server.shutdown()
    # The backup reads primnox.db through its own connection, which the
    # scheduler's join() knows nothing about; the vault lock below deletes
    # that file. Wait out a snapshot in progress and let no new one start.
    if not account_backup.stop(timeout=10.0):
        clean = False

    # Release every Computer Use grant before anything else unwinds. Authority
    # over the user's own applications is a live thing, not stored state: a
    # session that outlives the process that was exercising it is a window
    # somebody approved for an agent that no longer exists. Done after join()
    # so a worker mid-click finishes rather than losing its grant underneath
    # it, and guarded because Computer Use may not have loaded at all.
    if tools.COMPUTER_USE:
        from .computer import pointer as computer_pointer
        from .computer import session as computer_sessions
        computer_sessions.close_all("shutdown")
        # And take the overlay's window and thread down with them. Closing the
        # sessions only hides it: the thread is a daemon and would go on the
        # way daemons do, but this process has a lifespan that runs more than
        # once — every `with TestClient(app):` is another cycle — and a
        # top-most window belonging to a shut-down subsystem is not something
        # to leave lying on somebody's desktop between them.
        computer_pointer.shutdown()

    # Undo the startup subscription and drop the loop reference regardless of
    # whether the vault lock below runs — otherwise every new lifespan cycle
    # (each `with TestClient(app):`, and any future production restart path)
    # piles another subscriber onto the shared, module-level bus, and events
    # emitted after this loop closes hand `_push_to_clients` a dead loop:
    # `asyncio.run_coroutine_threadsafe` on a closed loop raises before the
    # coroutine it built is ever scheduled, which is swallowed by
    # `_fanout`'s per-subscriber catch and shows up only as a stray
    # "coroutine was never awaited" warning with no test failure to point at.
    if _push_sub_id is not None:
        bus.unsubscribe(_push_sub_id)
        _push_sub_id = None
    _loop = None
    _clients.clear()

    if not clean:
        print("[shutdown] a worker was still running after 10s — leaving the vault unlocked")
        return

    db_path = APPDATA / "primnox.db"
    # Only the old format needs locking: encryption switched on this session
    # and not yet converted. A SQLCipher primnox.db is already encrypted on
    # disk, and the next start converts this one too.
    if vault.state(db_path) == vault.PENDING_ENCRYPT:
        # Windows refuses to delete a file that's still open anywhere in this
        # process, even by the SAME thread — found by actually exercising
        # this path: an async request handler (this one included; FastAPI
        # runs `async def` routes on the event-loop thread, not a pool) opens
        # its own thread-local connection via storage.db.connect(), and
        # _secure_delete()'s unlink() raised WinError 32 against it. Calling
        # configure() again on the SAME path is db.py's own documented way to
        # drop the CALLING thread's cached connection; join() above already
        # got the worker threads' connections out of the way.
        db.configure(db_path)
        vault.lock_vault(db_path)
        print("[shutdown] local vault locked")


_sandbox_warm_started = False
_sandbox_warm_lock = threading.Lock()
# Set once the warm thread has an answer. `/health` reads this INSTEAD of
# calling available_backend() while warming, because that call is the ~80s
# icacls walk itself — a health check that blocks on it turns "provisioning"
# into "the app is hung", which is exactly what a first-run user would report.
_sandbox_warm_done = False


def _spawn_sandbox_warm_once() -> None:
    """`_startup()` can legitimately run more than once per process — every
    `with TestClient(app):` triggers a real ASGI startup/shutdown cycle, and
    production itself could add a restart path later. `appcontainer.provision()`
    caches its result in a marker FILE, which is correct across separate
    process launches but does nothing to stop two THREADS in the SAME process
    from both reading "not yet provisioned" and both starting their own
    machine-global `icacls /T` walk over the whole Python venv at once.

    Found by actually running many `_startup()` cycles back to back (13 in a
    row, from a CSRF test opening that many `TestClient`s): multiple
    `primnox2-sandbox-warm` threads piled up, all genuinely stuck inside the
    SAME expensive icacls call simultaneously, each fighting the others for
    disk I/O over the identical multi-thousand-file tree — turning an
    "instant startup, ~80s the first time" cost into "however many overlapping
    startups happened, each taking LONGER than 80s from the contention." A
    module-level flag guarded by a lock is enough: warming is a one-shot
    per-process concern, not a per-lifespan-cycle one.
    """
    global _sandbox_warm_started
    with _sandbox_warm_lock:
        if _sandbox_warm_started:
            return
        _sandbox_warm_started = True
    threading.Thread(target=_warm_sandbox, name="primnox2-sandbox-warm", daemon=True).start()


def _warm_sandbox() -> None:
    global _sandbox_warm_done
    try:
        backend = supervisor.available_backend()
        print(f"[boot] sandbox backend: {backend or 'NONE — execution will be refused'}")
    finally:
        # In `finally` so a provisioning failure still ends the "warming"
        # state. Otherwise the UI would sit on "preparing sandbox" forever
        # instead of reporting that execution is refused.
        _sandbox_warm_done = True


_local_warm_started = False
_local_warm_lock = threading.Lock()


def _spawn_local_model_warm_once() -> None:
    """Load the local model in the background, once per process (guarded like
    the sandbox warm above), so the first message does not wait for it."""
    global _local_warm_started
    with _local_warm_lock:
        if _local_warm_started:
            return
        _local_warm_started = True
    def warm() -> None:
        from .models import gateway, ollama_server
        # A local profile with no Ollama listening: start one, with the slot
        # count chosen in Tuning (or measured), before loading the model in it.
        provider, model = gateway.active_provider()
        if getattr(provider, "is_ollama", False):
            print(f"[boot] ollama: {ollama_server.ensure_running(model or provider.model)}")
        print(f"[boot] local model: {gateway.warm_local_model()}")

    threading.Thread(target=warm, name="primnox2-local-model-warm", daemon=True).start()


_omniroute_started = False
_omniroute_lock = threading.Lock()


_retrieval_warm_started = False
_retrieval_warm_lock = threading.Lock()


def _spawn_retrieval_warm_once() -> None:
    """Start loading the tool shortlist's encoder with the app, once.

    retrieval.warm() said it was called at startup, and nothing called it.
    Memory search shares this encoder (memory/embeddings.py) and answers by
    word matching until it is up, so it stayed lexical until something
    happened to ask. Loading runs on its own thread inside warm().
    PRIMNOX2_TOOL_RETRIEVAL_WARM=0 skips it (the test suite, which starts the
    app hundreds of times)."""
    global _retrieval_warm_started
    if os.environ.get("PRIMNOX2_TOOL_RETRIEVAL_WARM") == "0":
        return
    with _retrieval_warm_lock:
        if _retrieval_warm_started:
            return
        _retrieval_warm_started = True
    from .tools import retrieval
    retrieval.warm()


def _spawn_omniroute_once() -> None:
    """Bring the gateway up with the app, once per process.

    Guarded exactly like the sandbox warm above, and for the same measured
    reason: `_startup()` runs again for every `TestClient(app)`, and two
    threads both finding "not running" would race to spawn two gateways
    fighting for port 20128.
    """
    global _omniroute_started
    if settings_service.get("provider.omniroute_autostart", "on") != "on":
        return
    with _omniroute_lock:
        if _omniroute_started:
            return
        _omniroute_started = True
    threading.Thread(target=_start_omniroute, name="primnox2-omniroute", daemon=True).start()


def _start_omniroute() -> None:
    try:
        result = model_profiles.ensure_omniroute_running()
    except Exception as exc:                                  # pragma: no cover
        # Never fatal. No gateway means cloud turns fail with their own error;
        # a traceback here would take the whole app down over an optional
        # convenience.
        print(f"[boot] omniroute: autostart failed — {exc}")
        return
    if result.get("started"):
        print(f"[boot] omniroute: started pid={result.get('pid')} — {result.get('reason')}")
    else:
        print(f"[boot] omniroute: {result.get('reason')}")


def _push_to_clients(event: dict) -> None:
    """Bus subscriber. Runs on a worker thread, so it hops to the event loop.

    Delivery is best-effort by design (CRS §7.2): a dropped socket write is
    recoverable because the event is already durable, and the client will pull
    it on reconnect.
    """
    if _loop is None:
        return
    message = json.dumps(event)

    async def _send() -> None:
        for ws in list(_clients):
            try:
                await ws.send_text(message)
            except Exception:
                _clients.discard(ws)

    asyncio.run_coroutine_threadsafe(_send(), _loop)


# ── WebSocket ────────────────────────────────────────────────────────────────
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    # FastAPI's HTTP middleware does not run for websocket upgrades, so the
    # origin check has to be here. Without it any web page could open
    # ws://127.0.0.1:4109/ws and read the whole event stream.
    #
    # A MISSING origin is rejected, not waved through. The check used to read
    # `if origin is not None and origin not in ALLOWED_ORIGINS`, which refused a
    # wrong origin and accepted no origin at all — measured: `Origin:
    # https://evil.example` got 403 while omitting the header entirely got 101
    # and the full live stream. Every legitimate client sends one (a browser
    # always does; Tauri sends tauri://localhost), so the header's absence means
    # the caller is not one of them. Trusting the anonymous case more than the
    # named one is backwards.
    origin = ws.headers.get("origin")
    if origin not in ALLOWED_ORIGINS or not local_key.allows_socket(ws.headers):
        await ws.close(code=1008)
        return

    await ws.accept(subprotocol=local_key.chosen(ws.headers))
    _clients.add(ws)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if msg.get("type") != "hello":
                continue

            # CRS §8.1 — the reconnect handshake.
            last_seen = int(msg.get("last_event_seen", 0))
            conversations = list(msg.get("conversations") or [])
            head = bus.head()

            if last_seen < bus.min_retained():
                # §8.3 — the cursor predates retention; a partial replay would
                # silently omit events, so demand a full resync instead.
                await ws.send_text(json.dumps({
                    "kind": "sync.required", "scope": "system",
                    "payload": {"reason": "retention", "head": head},
                }))
                continue

            replay = bus.replay(last_seen, conversations, limit=REPLAY_LIMIT)
            if len(replay) >= REPLAY_LIMIT:
                # A full page means there may be more. sync.complete would tell
                # the client to adopt `head` and jump over everything past the
                # page — turn.completed included, leaving a reply "running" for
                # ever. A resync re-reads the conversation's state instead.
                await ws.send_text(json.dumps({
                    "kind": "sync.required", "scope": "system",
                    "payload": {"reason": "backlog", "head": head},
                }))
                continue
            for event in replay:
                await ws.send_text(json.dumps(event))

            # §8.1.2 — sent even when zero events were replayed. It is the
            # client's signal that it is live, and carries the cursor it should
            # adopt (§8.2.2).
            await ws.send_text(json.dumps({
                "kind": "sync.complete", "scope": "system",
                "payload": {"head": head, "crs": CRS_VERSION},
            }))
    except WebSocketDisconnect:
        pass
    finally:
        _clients.discard(ws)


# ── Health ───────────────────────────────────────────────────────────────────
# Plain `def`, as are the other routes here that only read and never await:
# FastAPI runs them on a worker thread. As `async def` they ran on the event
# loop, so the first /health (supervisor.available_backend runs icacls over the
# whole interpreter tree), a search through every message or a memory recheck
# held every stream and every other request until it finished.
@app.get("/health")
def health() -> dict:
    from .models import gateway

    # While the warm thread is still inside provisioning, report that rather
    # than calling available_backend() ourselves — see _sandbox_warm_done.
    # First run costs ~80s of icacls, and a UI that cannot tell "preparing"
    # from "broken" will show the wrong one for the whole of it.
    warming = _sandbox_warm_started and not _sandbox_warm_done
    return {
        "ok": True, "crs": CRS_VERSION, "head": bus.head(),
        "model": gateway.describe_active(),
        "sandbox": None if warming else supervisor.available_backend(),
        "sandbox_warming": warming,
        # Python execution is bundled; JavaScript is not. `node` is resolved
        # from PATH at execution time (sandbox/appcontainer.py:_node_executable),
        # so on a machine without it the node runtime fails at the moment it is
        # used. Reporting it here lets the UI say so before then.
        "node": shutil.which("node") is not None,
        "tools": [s.name for s in tool_registry.all_specs()],
    }


@app.get("/sandbox/libraries")
def sandbox_libraries() -> dict:
    """Which of the document, chart, data and video libraries the sandbox's
    Python has, and the install started from Settings (sandbox/pylibs.py).
    A plain def: the first call probes inside the sandbox."""
    from .sandbox import capabilities, pylibs
    state = pylibs.status()
    try:
        state["available"] = capabilities.available_names()
        state["missing"] = capabilities.missing_names()
    except Exception:                                         # noqa: BLE001 - no sandbox here
        state["available"], state["missing"] = [], []
    return state


@app.post("/sandbox/libraries/install")
def install_sandbox_libraries() -> dict:
    """Download the libraries into Primnox's own folder, never the user's
    Python. Runs in the background; GET /sandbox/libraries reports how it went."""
    from .sandbox import pylibs
    return pylibs.install()


# ── Conversations and turns ──────────────────────────────────────────────────
CHAT_LIST_LIMIT = 2000


@app.get("/conversations/waiting")
async def waiting_conversations() -> dict:
    """Chats with a reply parked on the person: a permission to answer or a
    question to reply to. The sidebar marks them, since its live events only
    cover the chat that is open. Declared before /conversations/{id}."""
    from .storage import db as _db
    rows = _db.connect().execute(
        "SELECT DISTINCT conversation_id FROM turns WHERE status = 'awaiting_input'").fetchall()
    return {"waiting": [r["conversation_id"] for r in rows]}


@app.get("/conversations")
def list_conversations(archived: bool = False, include_code: bool = False) -> dict:
    # Code sessions have their own list in the Code tab (/code/sessions).
    # Shown here too, they filled Recents with "fix the failing test" beside
    # the chats, and opening one in the chat view hid its folder.
    # Every chat, not the newest hundred: older ones had no way back but search.
    convs = turns.list_conversations(limit=CHAT_LIST_LIMIT, archived=archived)
    if not include_code:
        hidden = code_sessions.ids()
        convs = [c for c in convs if c["id"] not in hidden]
    return {"conversations": convs, "folders": turns.list_folders()}


@app.get("/usage")
async def usage_summary(since: int | None = Query(None, ge=0, le=db.MAX_INT), session: bool = False,
                        conversation_id: str | None = None) -> dict:
    """Tokens, replies and known cost, by model and by chat (chat/usage.py).
    `session` counts from when this backend started."""
    # Off the event loop: the summary asks Ollama what is installed (see
    # _profiles_view).
    return await run_in_threadpool(
        usage_stats.summary, since=usage_stats.STARTED_AT if session else since,
        conversation_id=conversation_id)


@app.get("/limits")
async def usage_limits() -> dict:
    """Every limit on what can be sent: today's for paid models (models/spend.py)
    and what is left of each connected subscription (settings/cli_connections.py)."""
    def read() -> dict:
        try:
            today = spend.summary()
        except Exception:                                     # noqa: BLE001 - no database yet
            today = None
        return {"spend": today, "quotas": cli_connections.connected_quotas()}
    return await run_in_threadpool(read)


@app.get("/spend")
async def spend_today() -> dict:
    """What paid models cost today, and the most they may (models/spend.py)."""
    return await run_in_threadpool(spend.summary)


@app.put("/spend")
async def change_spend(request: Request) -> dict:
    """{limit}: dollars a day (0: no limit)."""
    body = await _json(request)
    try:
        await run_in_threadpool(lambda: spend.change(limit=body.get("limit")))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return await run_in_threadpool(spend.summary)


@app.post("/spend/allow")
async def allow_more_spend() -> dict:
    """As much again as the limit, for today only."""
    return await run_in_threadpool(spend.allow_more)


@app.get("/search")
def search(q: str = "") -> dict:
    """Chats, documents and files by what they SAY, not only by their titles."""
    return {"conversations": turns.search_conversations(q),
            "documents": workspaces.search(q),
            "files": assets.find(q)}


@app.post("/conversations")
async def create_conversation(request: Request) -> dict:
    body = await _json(request)
    try:
        return turns.create_conversation(
            title=body.get("title", "New Chat"),
            incognito=bool(body.get("incognito", False)),
            memory_off=bool(body.get("memory_off", False)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/conversations/{conversation_id}")
async def update_conversation(conversation_id: str, request: Request) -> dict:
    """Rename, pin, file or archive. One endpoint, because they are all the
    same operation on the same row and separate routes for each would be four
    ways to say `UPDATE conversations`."""
    body = await _json(request)
    result: dict = {"id": conversation_id}
    try:
        if "title" in body:
            result.update(turns.rename_conversation(conversation_id, body["title"]))
        if "pinned" in body:
            result.update(turns.set_pinned(conversation_id, bool(body["pinned"])))
        if "folder_id" in body:
            result.update(turns.move_conversation(conversation_id, body["folder_id"] or None))
        if "archived" in body:
            result.update(turns.archive_conversation(conversation_id, bool(body["archived"])))
            if body["archived"]:
                await run_in_threadpool(_code_session_ended, conversation_id, "archived")
        if "memory_off" in body:
            result.update(turns.set_memory_off(conversation_id, bool(body["memory_off"])))
    except KeyError:
        raise HTTPException(status_code=404, detail="That chat or folder no longer exists. It may have been deleted.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return result


@app.post("/conversations/{conversation_id}/tile")
def design_conversation_tile(conversation_id: str) -> dict:
    """The chat's desk tile, designed by the model now if it has none yet
    (chat/tiles.py): the desk asks for one for a chat from before tiles were
    designed. Plain `def`: it waits on a model call, which belongs off the event
    loop. `tile` is null when there is none to be had (smart titles off, an
    incognito chat, nothing said yet, or the model didn't answer)."""
    from .chat import tiles
    if tiles.get(conversation_id) is None and not tiles.wanted():
        return {"id": conversation_id, "tile": None}
    return {"id": conversation_id, "tile": tiles.design(conversation_id)}


def _code_session_ended(conversation_id: str, why: str) -> None:
    """A Code session is closed: its goal goes, and the project's SessionEnd hooks run."""
    from .coding import goals, hooks, sessions as code_sessions
    try:
        goals.clear(conversation_id)
        hooks.tell("SessionEnd", code_sessions.folder_for(conversation_id), conversation_id, {"reason": why})
    except Exception:
        logging.getLogger(__name__).warning("could not run the end hooks of %s", conversation_id, exc_info=True)


@app.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str) -> dict:
    """Permanent, and only when asked for permanently.

    Archiving is a PATCH — it hides a conversation and keeps it. This removes
    it, along with its turns, messages and events. Assets survive: a report
    should not vanish because the chat that produced it was tidied away.
    """
    await run_in_threadpool(_code_session_ended, conversation_id, "deleted")
    try:
        result = turns.delete_conversation(conversation_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="That chat no longer exists. It may have been deleted.")
    # A Code session's terminals stop with it (they would run on unseen).
    from .coding import background, pty
    await run_in_threadpool(pty.close, conversation_id)
    await run_in_threadpool(background.stop_all, conversation_id)
    return result


# ── Folders ──────────────────────────────────────────────────────────────────
@app.get("/folders")
async def list_folders() -> dict:
    return {"folders": turns.list_folders()}


@app.post("/folders")
async def create_folder(request: Request) -> dict:
    body = await _json(request)
    try:
        return turns.create_folder(_text_field(body, "name"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/folders/{folder_id}")
async def rename_folder(folder_id: str, request: Request) -> dict:
    body = await _json(request)
    try:
        if "memory_off" in body:
            return turns.set_folder_memory_off(folder_id, bool(body["memory_off"]))
        if "instructions" in body:
            return turns.set_folder_instructions(folder_id, _text_field(body, "instructions"))
        return turns.rename_folder(folder_id, _text_field(body, "name"))
    except KeyError:
        raise HTTPException(status_code=404, detail="That folder no longer exists. It may have been deleted.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/folders/{folder_id}")
async def delete_folder(folder_id: str) -> dict:
    """The folder goes; its conversations return to the top level."""
    try:
        return turns.delete_folder(folder_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="That folder no longer exists. It may have been deleted.")


def _conversation_exists(conversation_id: str) -> bool:
    if turns.is_incognito(conversation_id):
        return True
    row = db.connect().execute("SELECT 1 FROM conversations WHERE id = ?",
                               (conversation_id,)).fetchone()
    return row is not None


@app.get("/conversations/{conversation_id}/history")
def history(conversation_id: str) -> dict:
    # CRS §11.2.3 — an incognito conversation that the runtime no longer holds
    # is gone, and that has to be said. Returning an empty transcript would
    # render as a conversation the user simply had not spoken in yet, which is
    # the silent tolerance the section prohibits.
    if not _conversation_exists(conversation_id):
        return {"turns": [], "head": bus.head(), "gone": True}

    # CRS §3.3.3 — a state read, not a replay.
    rows = turns.get_history(conversation_id)
    # A turn parked in `awaiting_input` is blocked on a question the database
    # does not hold. The state read has to carry it, or reloading mid-prompt
    # leaves the turn waiting on something the user can no longer answer.
    for row in rows:
        if row["status"] == "awaiting_input":
            question = broker.pending_for_turn(row["turn_id"])
            if question:
                row["permission"] = question

        # The files a turn produced are durable state, not replay — they are
        # rows in `turn_assets`. Leaving them out meant reopening a
        # conversation lost every generated document: the chips vanished, and
        # with them the only route to the file. Tool rows and executions are
        # still event-derived and still disappear (audit gap 9); the files no
        # longer do, because they are the part with something behind them.
        files = assets.for_turn(row["turn_id"])
        if files:
            row["assets"] = [_file_row(a) for a in files]

        # Documents the turn authored, for exactly the reason the files above
        # are carried: `turn_workspaces` is durable state, and leaving it out
        # of the state read meant a reopened conversation lost every document
        # the model wrote. `workspaces.for_turn()` already existed and nothing
        # called it, so the canvas simply vanished on reload while the rows
        # sat in the database the whole time.
        docs = workspaces.for_turn(row["turn_id"])
        if docs:
            row["workspaces"] = [{"id": w["id"], "title": w["title"],
                                  "kind": w["kind"], "version": w["turn_version"],
                                  "current_version": w["current_version"]}
                                 for w in docs]
        made = artifacts.for_turn(row["turn_id"])
        if made:
            row["artifacts"] = [{"id": a["id"], "title": a["title"], "kind": a["kind"],
                                 "language": a["language"], "version": a["turn_version"],
                                 "current_version": a["current_version"]} for a in made]
    return {"turns": rows, "head": bus.head(),
            "incognito": turns.is_incognito(conversation_id),
            "memory_off": turns.memory_is_off(conversation_id)}


@app.get("/conversations/{conversation_id}/established")
async def established(conversation_id: str) -> dict:
    """What this conversation has settled so far, in words.

    The context panel's graph only draws entities, files and decisions, so a
    conversation that fixed dates, a diet and a budget showed "has not
    established anything yet". The session already holds those as working
    facts; this lets the panel list them.
    """
    ctx = session_context.for_conversation(conversation_id)
    return {"facts": [{"id": f["id"], "text": f["text"]} for f in ctx.working_facts],
            "goal": ctx.goal}


@app.get("/conversations/{conversation_id}/contradictions")
async def contradictions(conversation_id: str) -> dict:
    """The standing form of the Context Priority check — see
    cognition/session.py::SessionContext.contradictions()'s own docstring
    for why this exists as a callable endpoint and not only as a side
    effect `render_for_prompt()` produces when a turn happens to run.
    Answerable at any moment, no turn required — a session with nothing
    noted, or nothing that disagrees with memory, returns an empty list;
    that is the ordinary case, not an error.
    """
    ctx = session_context.for_conversation(conversation_id)
    return {"contradictions": ctx.contradictions(memory.live())}


# Messages already accepted, by the id the app gave them. A send whose answer
# was lost on the way back is sent again with the same id, and must not ask the
# model twice. In memory: such a resend comes within moments, not after a restart.
_accepted_messages: "dict[tuple[str, str], dict]" = {}
ACCEPTED_MESSAGES_KEPT = 500


def _file_row(a: dict) -> dict:
    """A file in a message. `sent` is one the person attached, not one a reply made."""
    return {"id": a["id"], "name": a["original_name"], "kind": a["kind"],
            "sent": a["source"] == "upload"}


@app.post("/conversations/{conversation_id}/writing")
def message_begun(conversation_id: str) -> dict:
    """Somebody has begun a message in this chat. What it will need gets ready meanwhile."""
    from .models import gateway
    gateway.about_to_be_written_to(conversation_id)
    return {"ok": True}


@app.post("/conversations/{conversation_id}/turns")
async def create_turn(conversation_id: str, request: Request) -> dict:
    body = await _json(request)
    client_id = body.get("client_message_id")
    key = (conversation_id, client_id[:100]) if isinstance(client_id, str) and client_id else None
    # No await from here to the return, so two copies cannot both get past this.
    if key and key in _accepted_messages:
        return _accepted_messages[key]
    text = _text_field(body)
    if not text:
        raise HTTPException(status_code=400, detail="Type a message first.")
    if not _conversation_exists(conversation_id):
        # Chiefly an incognito conversation the runtime has forgotten. Without
        # this the insert dies on a foreign key and the user gets a 500 for
        # something with a perfectly good explanation.
        raise HTTPException(
            status_code=404,
            detail="That conversation no longer exists. An incognito chat is "
                   "held in memory only, so restarting Primnox ends it.",
        )

    incognito = turns.is_incognito(conversation_id)
    asset_ids = [a for a in (body.get("asset_ids") or []) if isinstance(a, str)]
    # Checked BEFORE the turn is written. A file removed since it was attached
    # (deleted in the Library, or cleared by a chat switch) failed the link on
    # a foreign key after the turn already existed — a 500, and a turn nothing
    # would ever run, "Thinking…" for ever beside the draft handed back.
    missing = [a for a in asset_ids if assets.get(a) is None]
    if missing:
        raise HTTPException(
            status_code=409,
            detail="One of the attached files is no longer available. Remove it "
                   "and attach it again, then send.",
        )
    if incognito and asset_ids:
        raise HTTPException(
            status_code=400,
            detail="Attachments aren't available in an incognito chat: an "
                   "asset is stored on disk (CRS §11.2.4).",
        )

    # Returns before any model work starts (ARCH §4.1). The turn_id in this
    # response is what makes cancellation and attribution possible at all.
    sent = [a for a in map(assets.get, asset_ids) if a]
    turn = turns.create_turn(conversation_id, text, sent=[_file_row(a) for a in sent])
    for asset_id in asset_ids:
        assets.attach(turn["turn_id"], asset_id)

    # A per-turn model choice, not a settings change (models/routing.py's
    # `chain()` docstring) — carried in the job payload rather than through
    # `turns.create_turn()`, because it belongs to how THIS reply gets
    # generated, not to the turn row itself. Optional and best-effort: an
    # unset or unrecognised profile name degrades to the normal active
    # provider (`routing.head_candidate_for()`), never a 400.
    raw_profile = body.get("model_profile")
    model_profile = (raw_profile.strip() or None) if isinstance(raw_profile, str) else None
    hears.person(conversation_id, turn["turn_id"], text)
    scheduler.enqueue(turn["turn_id"], "chat.reply",
                      {"conversation_id": conversation_id, "text": text, "person": True,
                       "model_profile": model_profile})
    if key:
        _accepted_messages[key] = turn
        while len(_accepted_messages) > ACCEPTED_MESSAGES_KEPT:
            _accepted_messages.pop(next(iter(_accepted_messages)))
    return turn


@app.delete("/turns/{turn_id}")
async def cancel_turn(turn_id: str) -> dict:
    # CRS §9.1 — idempotent; cancelling an already-terminal turn succeeds.
    broker.cancel_for_turn(turn_id)
    result = turns.cancel(turn_id)
    # Stop means stop, on the desktop too. The grant would otherwise run on
    # for five minutes after the user pressed it, with the screen still
    # glowing and the cursor still up — "Primnox is in control" after they
    # asked it to stop. The next request asks for the window again.
    conversation_id = turns.conversation_of(turn_id)
    if tools.COMPUTER_USE and conversation_id:
        from .computer import session as computer_sessions
        computer_sessions.close_all("the user stopped the reply", conversation_id=conversation_id)
    return result


@app.post("/computer/release")
async def release_all_control() -> dict:
    """Let go of every window, for every conversation — the desktop shell
    calls this just before it stops the backend (quitting, or installing an
    update). It stops by force, which skips every clean-up, and the Cua
    Driver's cursor lives in the driver's process: it stayed on screen for up
    to a minute over a Primnox that was gone."""
    if not tools.COMPUTER_USE:
        return {"ok": True, "released": 0}
    from .computer import session as computer_sessions
    return {"ok": True, "released": computer_sessions.close_all("Primnox is closing")}


@app.delete("/conversations/{conversation_id}/computer")
async def take_back_control(conversation_id: str) -> dict:
    """The "Take back control" button on a window's timeline: every window
    this conversation controls is let go at once — the screen stops glowing,
    the cursor goes — and the model is told the user took control back."""
    if not tools.COMPUTER_USE:
        return {"ok": True, "released": 0}
    from .computer import session as computer_sessions
    return {"ok": True, "released": computer_sessions.take_back(conversation_id)}


@app.post("/computer/shell")
async def register_shell(request: Request) -> dict:
    """The desktop shell says which window is Primnox, so an action that had
    to take the foreground can hand it back to Primnox and a borrowed-mouse
    gesture can step around its panel (computer/presence.py). Sent again on
    every reconnect: a restarted backend has forgotten it."""
    if not tools.COMPUTER_USE:
        return {"ok": True, "registered": False}
    body = await _json(request)
    from .computer import presence
    return {"ok": True, "registered": presence.register(body.get("hwnd") or 0)}


@app.post("/turns/{turn_id}/notes")
async def steer_turn(turn_id: str, request: Request) -> dict:
    """A correction typed while a turn is working, delivered into that turn
    with its next tool result (kernel/steering.py). 409 when the turn is not
    running any more: the client sends it as an ordinary message instead."""
    from .kernel import steering
    body = await _json(request)
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Type a message first.")
    note = steering.add(turn_id, text)
    if note is None:
        raise HTTPException(status_code=409, detail="That reply has finished; send this as a new message.")
    bus.emit("turn.note", {"note_id": note["id"], "text": note["text"], "status": "pending"},
             conversation_id=turns.conversation_of(turn_id), turn_id=turn_id)
    hears.person(turns.conversation_of(turn_id), turn_id, text)
    return {"ok": True, "note_id": note["id"]}


def _carry_attachments(old_turn_id: str, new_turn_id: str) -> None:
    """The new try is about the same files; without them it answers blind."""
    for asset in assets.for_turn(old_turn_id):
        assets.attach(new_turn_id, asset["id"])


@app.post("/turns/{turn_id}/branch")
async def branch_turn(turn_id: str, request: Request) -> dict:
    """An edit of an older message: a new chat up to that point, asking the new words."""
    text = _text_field(await _json(request))
    if not text:
        raise HTTPException(status_code=400, detail="Type a message first.")
    try:
        conversation_id = turns.branch_before(turn_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That message no longer exists, so there is nothing to branch from.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    turn = turns.create_turn(conversation_id, text)
    _carry_attachments(turn_id, turn["turn_id"])
    hears.person(conversation_id, turn["turn_id"], text)
    scheduler.enqueue(turn["turn_id"], "chat.reply",
                      {"conversation_id": conversation_id, "text": text, "person": True,
                       "model_profile": turns.model_profile_of_turn(turn_id)})
    return turn


@app.post("/turns/{turn_id}/fork")
async def fork_turn(turn_id: str) -> dict:
    """"Continue in a new chat": everything up to and including this reply, in a
    chat of its own. Nothing is asked; the person writes what comes next."""
    try:
        conversation_id = await run_in_threadpool(turns.branch_before, turn_id, including=True)
    except KeyError:
        raise HTTPException(status_code=404, detail="That reply no longer exists, so there is nothing to continue from.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"conversation_id": conversation_id}


@app.post("/turns/{turn_id}/retry-focused")
async def retry_turn_focused(turn_id: str) -> dict:
    """The same question again, held to what was asked (cognition/drift.py).

    A new turn, like a retry, with a note in the prompt for this one turn: answer
    only what the user just asked. The reply it replaces stays in the history."""
    try:
        turn = turns.retry_turn(turn_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That reply no longer exists, so it can't be asked again.")
    _carry_attachments(turn_id, turn["turn_id"])
    scheduler.enqueue(turn["turn_id"], "chat.reply",
                      {"conversation_id": turn["conversation_id"], "text": turn["text"], "focus": True,
                       "person": True,
                       "model_profile": turns.model_profile_of_turn(turn_id)})
    return turn


@app.post("/turns/{turn_id}/retry")
async def retry_turn(turn_id: str, request: Request = None) -> dict:
    """CRS §5.2.3 — retry makes a new turn, it never reopens the failed one.
    A "text" in the body is the user's edited message."""
    body = await _json(request) if request else {}
    edited = _text_field(body)
    # A per-turn model choice, as on a normal send: "Retry with another model".
    # Best-effort — an unset or unknown name degrades to the active provider.
    raw_profile = body.get("model_profile") if isinstance(body, dict) else None
    # None named: the one that wrote the reply, if it was chosen for it. Asked again, it went to the active model,
    # and a reply taken from a local model for a reason was written again in the cloud.
    model_profile = (raw_profile.strip() or None) if isinstance(raw_profile, str) else turns.model_profile_of_turn(turn_id)
    try:
        turn = turns.retry_turn(turn_id, edited or None)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That reply no longer exists, so it can't be retried.")
    _carry_attachments(turn_id, turn["turn_id"])

    if isinstance(body, dict) and isinstance(body.get("adjust"), str):
        hears.person(turn["conversation_id"], turn["turn_id"], button=body["adjust"])
    if edited:                                      # what is changed is said, like any message: "never mention my dad"
        hears.person(turn["conversation_id"], turn["turn_id"], edited)

    # The new turn already knows both of these. Reading them back out of the
    # table instead meant retrying an incognito turn found no row, raised, and
    # left a turn queued that nothing would ever pick up.
    scheduler.enqueue(turn["turn_id"], "chat.reply",
                      {"conversation_id": turn["conversation_id"], "text": turn["text"], "person": True,
                       "model_profile": model_profile,
                       # "shorter", "longer" or "simpler"; anything else is no change.
                       "adjust": body.get("adjust") if isinstance(body, dict) else None})
    return turn


@app.get("/turns/{turn_id}/executions")
async def turn_executions(turn_id: str) -> dict:
    return {"executions": sandbox.for_turn(turn_id)}


@app.get("/turns/{turn_id}/trace")
async def turn_trace(turn_id: str) -> dict:
    """The Replay Recorder's dump — what actually happened, in order.

    This is the answer to "my response duplicated": replay the turn instead of
    guessing at it.
    """
    trace = recorder.dump(turn_id)
    if trace is None:
        raise HTTPException(status_code=404,
                            detail="There is no trace for that reply. Tracing is off by default; turn it on in Settings to record one.")
    return {**trace, "timeline": recorder.timeline(turn_id)}


@app.post("/turns/{turn_id}/trace")
async def watch_turn(turn_id: str) -> dict:
    recorder.watch(turn_id)
    return {"ok": True, "watching": turn_id}


# ── Assets ───────────────────────────────────────────────────────────────────
MAX_UPLOAD_BYTES = 500 * 1024 * 1024   # Claude's limit for a file in a chat


@app.post("/assets")
async def upload_asset(
    file: UploadFile = File(...),
    conversation_id: str | None = Form(None),
    turn_id: str | None = Form(None),
) -> dict:
    """Hash and register, then return. Extraction is a job (ARCH §2.5).

    V1 parsed the file here, inside the request, on the event loop — which is
    why a large PDF froze the whole app.
    """
    # Refused before reading: an incognito chat writes nothing, so there is no
    # point pulling the whole file into memory first (§11.2.4).
    if turns.is_incognito(conversation_id):
        raise HTTPException(
            status_code=400,
            detail="Attachments aren't available in an incognito chat. An "
                   "uploaded file is stored on disk, and an incognito chat "
                   "writes nothing.",
        )
    too_big = HTTPException(
        status_code=413,
        detail=f"This file is over {MAX_UPLOAD_BYTES // (1024 * 1024)} MB, "
               "the largest Primnox takes.",
    )
    # Checked before reading: the whole file is held in memory, and a disk
    # image dropped by mistake would take the app down with it.
    if (file.size or 0) > MAX_UPLOAD_BYTES:
        raise too_big
    # Some clients send no size; read one byte past the limit so it still holds.
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise too_big
    if not data:
        raise HTTPException(status_code=400, detail="This file is empty, so there is nothing to attach.")
    # Hashing and writing a large file is slow; off the event loop, so the
    # rest of the app keeps answering while it happens.
    return await run_in_threadpool(assets.ingest_bytes, data, file.filename or "upload",
                                   conversation_id=conversation_id, turn_id=turn_id)


@app.get("/assets")
def list_assets() -> dict:
    return {"assets": assets.list_assets()}


@app.post("/assets/reprocess")
async def reprocess_assets() -> dict:
    """One-time catch-up for assets uploaded before Office document
    extraction existed — see assets/service.py::reprocess_unsupported()'s
    own docstring. Safe to call more than once; a row already fixed is a
    no-op on the next call.
    """
    # Re-extracts every old Office file: slow, so off the event loop.
    return await run_in_threadpool(assets.reprocess_unsupported)


@app.get("/assets/{asset_id}")
async def get_asset(asset_id: str) -> dict:
    asset = assets.get(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="That file no longer exists. It may have been deleted.")
    return asset


@app.delete("/assets/{asset_id}")
async def delete_asset(asset_id: str) -> dict:
    """Remove an upload that was attached to a composer and then removed
    before the message was ever sent — see assets.delete()'s docstring for
    why "not referenced by any turn" is the exact, sufficient condition.

    Returns `{"deleted": false}` rather than a 409 when the asset is already
    referenced or already gone: a composer's remove button calling this is
    tidying up, not asserting anything about server state the client can be
    wrong about, and a client that is a moment out of date must not surface
    an error for what is, from the user's seat, a no-op that already happened.
    """
    return {"deleted": assets.delete(asset_id)}


@app.get("/assets/{asset_id}/preview")
async def preview_asset(asset_id: str) -> dict:
    """A read-only description of an asset, shaped for display.

    Read-only in the strong sense: the preview layer has no write path at all,
    and the SQLite branch opens its file with `mode=ro` so that even looking at
    a database cannot leave a journal beside it.
    """
    asset = assets.get(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="That file no longer exists. It may have been deleted.")
    # A large workbook takes seconds to read, and every chat waited for it.
    return await run_in_threadpool(preview.describe, asset)


@app.get("/assets/{asset_id}/slide-image/{ref}")
async def slide_image(asset_id: str, ref: int):
    """One picture out of a deck, by the index its preview handed out.

    Separate from the preview rather than inlined as a data URI: a deck of
    photographs would make the describe call tens of megabytes, and the viewer
    only ever needs the pictures on the slide it is showing. Cached hard — the
    bytes are addressed by the asset's own content hash and the shape index, so
    they cannot change under the same URL.
    """
    from fastapi.responses import Response

    asset = assets.get(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="That file no longer exists. It may have been deleted.")
    path = Path(asset["path"])
    if not path.is_file():
        raise HTTPException(status_code=410, detail="The saved copy of this file is missing from disk. Attach it again.")

    found = await run_in_threadpool(preview.slide_image, path, ref)
    if found is None:
        raise HTTPException(status_code=404, detail="That image isn't in this deck any more.")
    blob, content_type = found
    return Response(content=blob, media_type=content_type,
                    headers={"Cache-Control": "private, max-age=31536000, immutable"})


@app.get("/assets/{asset_id}/download")
async def download_asset(asset_id: str, inline: bool = False, latest: bool = False):
    """Serve the bytes, so a generated file is one click away.

    Content is served from the content-addressed store under the *original*
    filename, so a download arrives as `report.pdf` rather than as its sha256.

    `inline=1` is what the built-in viewer uses. `filename=` sets
    `Content-Disposition: attachment`, and a browser given an attachment
    downloads it rather than rendering it — so an <iframe> pointed at the
    ordinary URL saves a PDF to disk instead of showing it.

    `latest=1` gives the newest version: a file's card in an old message stands for
    the file, not for how it was when that message was sent.
    """
    from fastapi.responses import FileResponse

    if latest:
        from .assets import versions as asset_versions_service
        asset_id = asset_versions_service.head(asset_id)
    asset = assets.get(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="That file no longer exists. It may have been deleted.")
    path = Path(asset["path"])
    if not path.is_file():
        raise HTTPException(status_code=410, detail="The saved copy of this file is missing from disk. Attach it again.")

    media_type = asset.get("mime") or "application/octet-stream"
    # An uploaded page or SVG opened at this URL would otherwise run its scripts
    # as this backend's own origin, where they can read every chat and memory
    # through the API. Served sandboxed (an opaque origin, no scripts) it is
    # still shown; nothing in the app needs those scripts. nosniff for all, so
    # a text file is never guessed into HTML.
    safety = {"X-Content-Type-Options": "nosniff"}
    kind = media_type.split(";", 1)[0].strip().lower()
    if kind in ("text/html", "application/xhtml+xml", "image/svg+xml", "text/xml", "application/xml") \
            or kind.endswith("+xml") or kind == "text/javascript" or kind == "application/javascript":
        safety["Content-Security-Policy"] = "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'"
    if inline:
        # original_name is whatever the uploaded file was called — fully
        # attacker-controlled. Stripping `"` alone isn't enough: a filename
        # with an embedded CR/LF reaches uvicorn's header serializer raw
        # (Starlette's own `filename=` param below takes the non-inline
        # path, which percent-encodes via urllib.parse.quote() and is
        # already safe — this manual header is the one path that wasn't).
        # uvicorn does reject a raw CRLF in a header value outright rather
        # than emit it (confirmed directly: `RuntimeError: Invalid HTTP
        # header value`), so this was never an actual response-splitting
        # exploit — but it was an unhandled crash on that one request for
        # any file uploaded with such a name. Stripping C0 controls and DEL
        # turns that into "renders with a slightly mangled name" instead.
        name = re.sub(r'[\x00-\x1f\x7f]', "", (asset["original_name"] or "file")).replace('"', "")
        return FileResponse(path, media_type=media_type, headers={
            "Content-Disposition": f'inline; filename="{name}"', **safety})
    return FileResponse(path, media_type=media_type,
                        filename=asset["original_name"], headers=safety)


# ── Workspaces ───────────────────────────────────────────────────────────────
@app.get("/workspaces")
async def list_workspaces() -> dict:
    return {"workspaces": workspaces.list_workspaces()}


@app.get("/workspaces/{workspace_id}")
async def get_workspace(workspace_id: str, version: int | None = None) -> dict:
    ws = workspaces.get(workspace_id, version)
    if ws is None:
        raise HTTPException(status_code=404, detail="That workspace no longer exists.")
    return ws


@app.post("/workspaces/{workspace_id}/revert")
async def revert_workspace(workspace_id: str, request: Request) -> dict:
    body = await _json(request)
    # A version that isn't a number was an HTTP 500 here, where the file revert
    # below says what to send.
    try:
        version = int(body.get("version", 1))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Pick a version number to restore.")
    try:
        # It rewrites the workspace's files: off the event loop.
        return await run_in_threadpool(workspaces.revert, workspace_id, version,
                                       conversation_id=body.get("conversation_id"))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That workspace or version no longer exists.")


@app.get("/workspaces/{workspace_id}/diff")
async def diff_workspace(workspace_id: str, a: int, b: int) -> dict:
    return workspaces.diff(workspace_id, a, b)


@app.get("/assets/{asset_id}/versions")
async def asset_versions(asset_id: str) -> dict:
    """Version history for a generated asset.

    Empty for anything never regenerated, which is most files. `retention` is
    reported alongside so the client can say whether an old version is
    restorable rather than offering a Revert that may not work.
    """
    from .assets import versions as asset_versions_service
    if assets.get(asset_id) is None:
        raise HTTPException(status_code=404, detail="That file no longer exists. It may have been deleted.")
    return {"versions": asset_versions_service.versions(asset_id),
            "head": asset_versions_service.head(asset_id),
            "retention": asset_versions_service.retention()}


@app.post("/assets/{asset_id}/edited")
async def save_edited_asset(asset_id: str, file: UploadFile = File(...)) -> dict:
    """Keep a Word, Excel, PowerPoint or CSV file changed in the viewer, as a new version."""
    from .assets import versions as asset_versions_service
    asset = assets.get(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="That file no longer exists. It may have been deleted.")
    suffix = Path(asset["original_name"] or "").suffix.lower()
    if suffix not in asset_versions_service.EDITABLE:
        raise HTTPException(status_code=400, detail="Only Word, Excel, PowerPoint and CSV files can be changed here.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="The changed file is too large to keep.")
    if suffix not in (".csv", ".tsv") and not data.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="The changed file didn't arrive whole, so it wasn't saved. Try again.")
    try:
        return await run_in_threadpool(asset_versions_service.save_edited, asset_id, data)
    except asset_versions_service.Moved:
        raise HTTPException(status_code=409, detail="This file changed while you were editing it. Download your copy, then open the newest version.")


@app.post("/assets/{asset_id}/revert")
async def revert_asset(asset_id: str, request: Request) -> dict:
    """Restore an earlier version by appending it as a new one."""
    from .assets import versions as asset_versions_service
    body = await _json(request)
    try:
        version = int(body.get("version"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Pick a version number to restore.")
    try:
        return asset_versions_service.revert(asset_id, version,
                                             turn_id=body.get("turn_id"))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="That file or version no longer exists.")


# ── Facts ────────────────────────────────────────────────────────────────────
# v2.world_model records every durable belief with where it came from, how it
# was arrived at, how confident it is and what it replaced. The UI has never
# shown any of it, so a fact the assistant states looks the same whether the
# user said it, a file proved it, or a model guessed it. These routes carry the
# provenance out so a claim can be rendered next to its evidence.
#
# include_sensitive stays opt-in, matching current_facts()' own default. A
# privacy-first product must not widen the default just because the caller is
# now HTTP rather than a Python import.


@app.get("/facts")
async def list_facts(project: str | None = None, subject: str | None = None,
                     slot: str | None = None, kind: str | None = None,
                     include_sensitive: bool = False, limit: int = 50) -> dict:
    """Facts believed true right now, strongest first. Superseded ones excluded."""
    from v2 import world_model
    return {"facts": world_model.current_facts(
        project=project, subject=subject, slot=slot, kind=kind,
        include_sensitive=include_sensitive, limit=max(1, min(limit, 200)))}


@app.get("/facts/search")
async def search_facts(q: str, project: str | None = None, kind: str | None = None,
                       include_superseded: bool = False,
                       include_sensitive: bool = False, limit: int = 8) -> dict:
    """Declared before /facts/{fact_id} — FastAPI matches in order, and the
    other way round "search" is read as a fact id."""
    from v2 import world_model
    if not q.strip():
        raise HTTPException(status_code=400, detail="Type something to search for.")
    return {"facts": world_model.search_facts(
        q, project=project, kind=kind, include_superseded=include_superseded,
        include_sensitive=include_sensitive, limit=max(1, min(limit, 100)))}


@app.get("/facts/{fact_id}")
async def get_fact(fact_id: str) -> dict:
    from v2 import world_model
    fact = world_model.get_fact(fact_id)
    if fact is None:
        raise HTTPException(status_code=404, detail="That memory no longer exists. It may have been deleted.")
    return fact


# ── Tasks ────────────────────────────────────────────────────────────────────
# v2.task_state has been built, tested and feeding the model's context through
# v2/context.py since it landed, and no route ever exposed it — so a user could
# not see the work the assistant believed it was in the middle of. These read it
# out. They add no capability the module does not already have: notably there is
# no pause, because `blocked` there means work stopped for a reason outside the
# task rather than because somebody asked it to wait, and `resume()` answers
# "what was I doing" rather than unpausing anything.
#
# Imported inside each handler, matching kernel/scheduler.py and tools/builtins.py:
# v2 is a sibling package rather than a subpackage, and importing it at module
# scope pulls the whole substrate in on app import.


@app.get("/tasks")
async def list_tasks(project: str | None = None, session: str | None = None,
                     limit: int = 20) -> dict:
    """Unfinished tasks, most recently touched first."""
    from v2 import task_state
    return {"tasks": task_state.open_tasks(project=project, session=session,
                                           limit=max(1, min(limit, 100)))}


@app.get("/tasks/resume")
async def resume_task(project: str | None = None, session: str | None = None) -> dict:
    """The one task "continue what I was doing" resolves to, or none.

    Declared before /tasks/{task_id} on purpose — FastAPI matches in order, and
    the other way round "resume" is read as a task id and 404s.
    """
    from v2 import task_state
    return {"task": task_state.resume(project=project, session=session)}


@app.get("/tasks/{task_id}")
async def get_task(task_id: str) -> dict:
    from v2 import task_state
    task = task_state.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="That task no longer exists.")
    return task


@app.post("/tasks/{task_id}/retarget")
async def retarget_task(task_id: str, request: Request) -> dict:
    """Change what the task is for. Findings survive; the pending plan does not."""
    from v2 import task_state
    body = await _json(request)
    goal = body.get("goal")
    if goal is not None and not str(goal).strip():
        raise HTTPException(status_code=400, detail="Give the task a goal.")
    constraints = body.get("constraints")
    if constraints is not None and not isinstance(constraints, list):
        raise HTTPException(status_code=400, detail="Constraints must be a list of short rules.")
    task = task_state.retarget(task_id, goal=goal, constraints=constraints,
                               drop_pending=bool(body.get("drop_pending", True)))
    if task is None:
        raise HTTPException(status_code=404, detail="That task no longer exists.")
    return task


@app.post("/tasks/{task_id}/finish")
async def finish_task(task_id: str, request: Request) -> dict:
    """Close a task. Omit `status` to let it be derived from what actually ran —
    task_state refuses an explicit "completed" while work is still unresolved,
    and that refusal surfaces here as a 400 rather than being swallowed."""
    from v2 import task_state
    from v2.task_state import ValidationError
    body = await _json(request)
    try:
        task = task_state.finish(task_id, body.get("status"),
                                 outcome=body.get("outcome"))
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if task is None:
        raise HTTPException(status_code=404, detail="That task no longer exists.")
    return task


# ── Drafts ───────────────────────────────────────────────────────────────────
@app.get("/drafts")
async def list_drafts() -> dict:
    """Unsent composer text by conversation, kept across restarts (chat/drafts.py)."""
    from .chat import drafts
    return {"drafts": drafts.all_drafts()}


@app.put("/drafts/{conversation_id}")
async def put_draft(conversation_id: str, request: Request) -> dict:
    """Store or clear one draft. `kept` is false for incognito chats, unknown
    conversations and drafts over the size limit: the composer still holds
    them for this run."""
    from .chat import drafts
    body = await _json(request)
    return {"kept": drafts.save(conversation_id, body.get("text") if isinstance(body.get("text"), str) else "")}


@app.put("/turns/{turn_id}/feedback")
async def put_feedback(turn_id: str, request: Request) -> dict:
    """Thumbs up (1), down (-1) or cleared (null) on a finished reply, with an
    optional reason for a thumbs down (chat/feedback.py). Local only."""
    from .chat import feedback
    body = await _json(request)
    rating = body.get("rating")
    try:
        return {"feedback": feedback.set_feedback(turn_id, rating if rating is None else int(rating), body.get("reason"))}
    except (feedback.FeedbackError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc) or "That isn't a rating.") from exc


@app.get("/conversations/{conversation_id}/feedback")
async def get_feedback(conversation_id: str) -> dict:
    from .chat import feedback
    return {"feedback": feedback.for_conversation(conversation_id)}


@app.get("/conversations/{conversation_id}/remembered")
def get_remembered(conversation_id: str) -> dict:
    """What was saved to memory from a chat and is still there, with the reply it came from."""
    rows = db.connect().execute(
        "SELECT id, text, turn_id FROM memories WHERE conversation_id = ? AND turn_id IS NOT NULL"
        " AND deleted_at IS NULL AND superseded_by IS NULL ORDER BY created_at", (conversation_id,))
    return {"remembered": [dict(r) for r in rows]}


# ── Margin notes (chat/margin.py) ────────────────────────────────────────────
NOTE_GONE = "That note no longer exists. It may have been deleted."


@app.get("/conversations/{conversation_id}/margin-notes")
def get_margin_notes(conversation_id: str) -> dict:
    """What the person wrote beside the replies of a chat, in reading order."""
    from .chat import margin
    return {"notes": margin.for_conversation(conversation_id)}


@app.post("/turns/{turn_id}/margin-notes")
async def add_margin_note(turn_id: str, request: Request) -> dict:
    """A note beside some words of a saved reply: {"at", "size", "of", "text"}."""
    from .chat import margin
    try:
        return margin.add(turn_id, await _json(request))
    except KeyError:
        raise HTTPException(status_code=404, detail="Notes can only be written beside a saved reply. An incognito chat keeps nothing.")
    except margin.MarginError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/margin-notes/{note_id}")
async def change_margin_note(note_id: str, request: Request) -> dict:
    """Change what a margin note says: {"text"}."""
    from .chat import margin
    try:
        return margin.change(note_id, await _json(request))
    except KeyError:
        raise HTTPException(status_code=404, detail=NOTE_GONE)
    except margin.MarginError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/margin-notes/{note_id}")
def delete_margin_note(note_id: str) -> dict:
    """Delete a margin note."""
    from .chat import margin
    try:
        margin.remove(note_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=NOTE_GONE)
    return {"id": note_id, "deleted": True}


# ── Permissions ──────────────────────────────────────────────────────────────
@app.post("/permissions/{request_id}")
async def resolve_permission(request_id: str, request: Request) -> dict:
    """The answer to a `permission.request`. The turn is parked in
    `awaiting_input` until this arrives (CRS §5.1)."""
    body = await _json(request)
    choice = body.get("choice", "deny")
    # A question may be answered in words (`choice: "__text__"`, `text`); the
    # broker takes words for questions only, never for a permission.
    text = body.get("text") if isinstance(body.get("text"), str) else None
    return {"ok": broker.resolve(request_id, choice, text=text), "choice": choice}


# ── Computer-use benchmark ───────────────────────────────────────────────────
@app.get("/benchmark")
async def benchmark_status() -> dict:
    from .benchmark import service as benchmark
    return {**benchmark.status(), "runs": benchmark.list_runs()}


@app.post("/benchmark/runs")
async def start_benchmark(request: Request) -> dict:
    """Start a run. "primnox" runs send their tasks back to this server as
    chat turns, so the address is the one this request arrived on."""
    from .benchmark import service as benchmark
    body = await _json(request)
    try:
        return benchmark.start(body.get("agent", "primnox"), body.get("scope", "real"),
                               str(request.base_url).rstrip("/"))
    except benchmark.BenchmarkError as exc:
        raise HTTPException(status_code=409 if "already" in str(exc) else 400, detail=str(exc))


@app.post("/benchmark/stop")
async def stop_benchmark() -> dict:
    from .benchmark import service as benchmark
    return {"current": benchmark.stop()}


@app.get("/benchmark/runs/{run_id}")
async def benchmark_run(run_id: str) -> dict:
    from .benchmark import service as benchmark
    try:
        return benchmark.get_run(run_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="That benchmark run no longer exists.")


@app.get("/benchmark/runs/{run_id}/report")
def benchmark_report(run_id: str):
    from .benchmark import service as benchmark
    try:
        path = benchmark.report_path(run_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="That run has no report yet. Wait for it to finish.")
    # Model output is quoted in the report; sandboxed like the graph viewers.
    return HTMLResponse(path.read_text(encoding="utf-8"), headers=_VIEWER_HEADERS)


@app.post("/benchmark/guard")
async def benchmark_guard(request: Request) -> dict:
    from .benchmark import service as benchmark
    body = await _json(request)
    try:
        benchmark.set_guard(body.get("conversation_id") or "", body.get("guard") or None)
    except benchmark.BenchmarkError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True}


@app.post("/benchmark/release")
async def benchmark_release(request: Request) -> dict:
    from .benchmark import service as benchmark
    body = await _json(request)
    return {"closed": benchmark.release(body.get("conversation_id") or "")}


@app.get("/tools")
def list_tools() -> dict:
    tools_out = []
    for s in tool_registry.all_specs():
        risk, note = tool_registry.shown_risk(s)
        tools_out.append({
            "name": s.name, "description": s.description, "danger": s.danger,
            # What the Tools page shows; `danger` is what decides prompting.
            "risk": risk, "risk_note": note,
            "parameters": s.parameters,
            "manifest": s.manifest.to_dict() if s.manifest else None,
            "group": s.group, "available": s.is_available()})
    return {"tools": tools_out}


# Integrations, the calendar and notes (integrations/routes.py).
from .integrations.routes import router as _integrations_router  # noqa: E402

app.include_router(_integrations_router)

# The Code tab: sessions bound to a project folder (coding/).
from .coding import sessions as code_sessions  # noqa: E402
from .coding.routes import router as _coding_router  # noqa: E402

app.include_router(_coding_router)


# ── Model profiles ───────────────────────────────────────────────────────────
# Everything here that can touch the network runs in a worker thread.
# describe() asks Ollama whether it is running, and on Windows a refused
# loopback connection takes about 2 s to come back; called on the event loop
# it held up every other request for that long (Study's lesson list, 3 ms on
# its own, waited the full 2 s behind it). Discovery and the connection tests
# call providers, which can take far longer.
async def _profiles_view() -> dict:
    return await run_in_threadpool(model_profiles.describe)


@app.get("/models")
async def list_model_profiles() -> dict:
    return await _profiles_view()


@app.post("/models")
async def save_model_profile(request: Request) -> dict:
    body = await _json(request)
    try:
        model_profiles.save(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if body.get("activate"):
        model_profiles.activate(body["name"])
    return await _profiles_view()


@app.post("/models/{name}/model")
async def choose_model(name: str, request: Request) -> dict:
    body = await _json(request)
    model = _text_field(body, "model")
    if not model:
        raise HTTPException(status_code=400, detail="Pick a model first.")
    try:
        model_profiles.use_model(name, model)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"There is no saved model called \"{name}\". It may have been removed.")
    return await _profiles_view()


@app.post("/models/{name}/discover")
async def discover_models(name: str) -> dict:
    """Ask the provider what it offers. Ollama natively, everyone else through
    the OpenAI-compatible /v1/models."""
    try:
        found = await run_in_threadpool(model_profiles.discover, name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"There is no saved model called \"{name}\". It may have been removed.")
    return {"found": found, **(await _profiles_view())}


@app.post("/models/{name}/activate")
async def activate_model_profile(name: str) -> dict:
    try:
        model_profiles.activate(name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"There is no saved model called \"{name}\". It may have been removed.")
    return await _profiles_view()


@app.delete("/models/{name}")
async def delete_model_profile(name: str) -> dict:
    if not model_profiles.delete(name):
        raise HTTPException(status_code=404, detail=f"There is no saved model called \"{name}\". It may have been removed.")
    return await _profiles_view()


# ── Does it actually work? ───────────────────────────────────────────────────
@app.post("/models/{name}/test")
async def test_model_profile(name: str) -> dict:
    """Probe a saved profile with its stored key.

    A pass means reachable and authenticated, not "chat works" — some endpoints
    serve /models to anyone and reject completions without a plan. The wording
    in the UI is held to that distinction.
    """
    from .settings import connections

    try:
        return await run_in_threadpool(connections.test_profile, name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"There is no saved model called \"{name}\". It may have been removed.")


@app.post("/models/test")
async def test_model_candidate(request: Request) -> dict:
    """Try an endpoint and key BEFORE committing them to a profile.

    Records no health: a typo in an add form should not leave a circuit behind
    it for a provider the user never actually adopted.
    """
    from .settings import connections

    body = await _json(request)
    return await run_in_threadpool(
        connections.test_candidate, str(body.get("base_url") or ""), str(body.get("api_key") or ""))


@app.post("/models/test-all")
async def test_all_model_profiles() -> dict:
    from .settings import connections

    return {"results": await run_in_threadpool(connections.test_all)}


@app.post("/models/discover-all")
async def discover_all_models() -> dict:
    """Refresh every saved profile's model list in one pass."""
    found = await run_in_threadpool(model_profiles.discover_all)
    return {"found": found, **(await _profiles_view())}


# ── Portability ──────────────────────────────────────────────────────────────
@app.get("/models/export")
async def export_model_profiles() -> dict:
    """Profiles as portable JSON, deliberately WITHOUT keys — an export is a
    file that gets mailed, committed by accident, or attached to a bug report."""
    return model_profiles.export_profiles()


@app.post("/models/import")
async def import_model_profiles(request: Request) -> dict:
    body = await _json(request)
    try:
        result = model_profiles.import_profiles(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {**result, **(await _profiles_view())}


# ── The user's own annotations ───────────────────────────────────────────────
@app.post("/models/{name}/favourite")
async def favourite_model_profile(name: str, request: Request) -> dict:
    body = await _json(request)
    return {"favourites": model_profiles.set_favourite(name, bool(body.get("pinned", True)))}


@app.post("/models/{name}/note")
async def note_model_profile(name: str, request: Request) -> dict:
    """A line of the user's own — which account it bills to, why it was added.
    The catalogue's `hint` is the vendor's words; this is theirs."""
    body = await _json(request)
    return {"notes": model_profiles.set_note(name, str(body.get("note") or ""))}


@app.get("/models/health")
def model_health() -> dict:
    """What routing currently believes about every endpoint it has called.

    The first thing to look at when a turn went somewhere unexpected: which
    circuits are open, how long until they probe again, and the score each
    candidate would be ranked by right now. `chain` is the order this instant —
    the active provider first, then the fallbacks best-first.
    """
    from .models import health as model_health_state
    from .models import routing as model_routing

    chain = []
    try:
        for candidate in model_routing.chain():
            explanation = model_routing.score(candidate)
            chain.append({**explanation.as_dict(), "origin": candidate.origin,
                          "local": candidate.is_local})
    except Exception as exc:                                  # noqa: BLE001
        # A broken chain must not break the page that exists to diagnose it.
        chain = [{"error": f"{type(exc).__name__}: {exc}"}]

    return {"circuits": model_health_state.snapshot(), "chain": chain,
            "attempts_allowed": tunables.get("models.failover_attempts")}


@app.get("/models/telemetry")
async def model_telemetry() -> dict:
    """The header of Mission Control. Measured values only — see the module
    docstring for what is deliberately absent and why."""
    from .settings import telemetry

    return telemetry.snapshot()


@app.get("/models/capabilities")
def model_capabilities() -> dict:
    """What each configured provider can actually do, side by side.

    Read from the capability registry the gateway already consults when it
    decides whether to send a `tools` array — not from a benchmark, because
    Primnox has never run one. Context window, tool calling and vision are
    facts about a model. "Which is better at coding" is a rating, Primnox has
    no data for it, and a five-star column invented to fill a table is a
    published benchmark whether or not it is labelled as one.
    """
    from .models import gateway
    from .models import health as circuits

    rows = []
    for profile in model_profiles.profiles():
        base = (profile.get("base_url") or "").rstrip("/")
        model = profile.get("model") or ""
        caps = gateway.capabilities_for(base, model)
        circuit = circuits.circuit(f"{base}|{model}")
        local = gateway.on_device_for(profile.get("kind", ""), base)
        rows.append({
            "name": profile["name"],
            "model": model,
            "local": local,
            "tool_calling": caps.tool_calling,
            "vision": caps.vision,
            "json_mode": caps.json_mode,
            "streaming": caps.streaming,
            "context_window": gateway.guessed_window(base, model, local),
            "max_output": caps.max_output,
            "parallel_tool_calls": caps.parallel_tool_calls,
            # Measured, unlike the rest of this row, and null until it has run.
            "latency_ms": circuit.latency_ms,
            "calls": circuit.calls,
        })
    return {"providers": rows}


@app.get("/models/clis")
async def list_subscription_clis() -> dict:
    """Claude Code, Codex and Antigravity: installed, signed in, or neither.

    Its own route, and run on a thread: each check starts a CLI process, and a
    hung CLI must not hold the event loop.
    """
    return {"clis": await run_in_threadpool(cli_connections.detect_all)}


def _cli_call(fn, *args):
    try:
        return fn(*args)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except cli_connections.CliError as exc:
        raise HTTPException(status_code=502, detail={"code": exc.kind, "message": exc.message})


@app.post("/models/clis/{cli_id}/sign-in")
async def sign_in_subscription_cli(cli_id: str) -> dict:
    await run_in_threadpool(_cli_call, cli_connections.open_sign_in, cli_id)
    return {"opened": True}


@app.post("/models/clis/{cli_id}/install")
async def install_subscription_cli(cli_id: str) -> dict:
    await run_in_threadpool(_cli_call, cli_connections.open_install, cli_id)
    return {"opened": True}


@app.post("/models/clis/{cli_id}/use")
async def use_subscription_cli(cli_id: str) -> dict:
    """Bridge up, one test message, then the profile becomes the active model.
    Slow by design (a CLI starts a process per reply), so it runs on a thread."""
    await run_in_threadpool(_cli_call, cli_connections.use, cli_id)
    return {"clis": await run_in_threadpool(cli_connections.detect_all)}


@app.post("/models/clis/{cli_id}/disconnect")
async def disconnect_subscription_cli(cli_id: str) -> dict:
    await run_in_threadpool(_cli_call, cli_connections.disconnect, cli_id)
    return {"clis": await run_in_threadpool(cli_connections.detect_all)}


@app.get("/models/omniroute")
async def omniroute_status() -> dict:
    """Is the gateway up, and what is behind it?

    Its own route rather than a field on /models because the probe is a network
    call, and the settings screen must still render when the answer is "not
    installed" — which on a fresh machine is the normal answer, not an error.
    """
    return model_profiles.omniroute_status()


@app.post("/models/health/reset")
async def reset_model_health(request: Request) -> dict:
    """Forget what routing believes — for someone who has just fixed the thing
    a breaker is waiting out and does not want to wait for the cooldown."""
    body = await _json(request)
    key = _text_field(body, "key") or None
    from .models import health as model_health_state
    cleared = model_health_state.reset(key)
    return {"cleared": cleared, "circuits": model_health_state.snapshot()}


# ── Guides ───────────────────────────────────────────────────────────────────
@app.get("/guides")
async def list_guides() -> dict:
    """Titles and summaries, without the bodies — the index is a menu."""
    from . import guides

    return {"guides": guides.index()}


@app.get("/guides/{slug}")
async def read_guide(slug: str) -> dict:
    from . import guides

    guide = guides.get(slug)
    if guide is None:
        raise HTTPException(status_code=404, detail="That guide isn't available.")
    return guide


# ── Skills ───────────────────────────────────────────────────────────────────
@app.get("/skills")
async def list_skills() -> dict:
    """Primnox's own skills and the ones the user added (skills/finder.py)."""
    from .skills import finder, loader, maker

    def run():
        every = [maker.view(s) for s in loader.all_skills(refresh=True).values()]
        return {"all": every,
                "skills": [{"name": s["name"], "description": s["description"]} for s in every if s["kind"] == "primnox"], "downloaded": finder.downloaded(),
                "collections": [f"{o}/{r}" for o, r, _ in finder.CATALOGS]}
    return await run_in_threadpool(run)


@app.get("/skills/search")
async def search_skills(q: str = "") -> dict:
    from .skills import finder

    found = await run_in_threadpool(finder.search, q, 8)
    return {**found, "results": [{k: v for k, v in e.items() if k != "files"} | {"files": len(e["files"])}
                                 for e in found["results"]]}


@app.post("/skills/preview")
async def preview_skill(request: Request) -> dict:
    """What adding would save: the user reads this before Add."""
    from .skills import finder

    body = await json_object(request)
    try:
        p = await run_in_threadpool(finder.preview, str(body.get("url") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {k: v for k, v in p.items() if k != "where"}


@app.post("/skills/install")
async def install_skill(request: Request) -> dict:
    from .skills import finder

    body = await json_object(request)
    try:
        return await run_in_threadpool(finder.install, str(body.get("url") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/skills/design")
async def design_skill(request: Request) -> dict:
    """The model writes a skill for what the user asked. A draft: nothing is saved."""
    from .skills import maker

    body = await json_object(request)
    current = body.get("current")
    try:
        return await run_in_threadpool(maker.design, str(body.get("ask") or ""),
                                       current if isinstance(current, dict) else None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/skills/mine")
async def save_skill(request: Request) -> dict:
    """Keep a skill the user made, or their changes to it (`name`)."""
    from .skills import maker

    body = await json_object(request)
    try:
        return await run_in_threadpool(maker.save, body, str(body.get("name") or "") or None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/skills/{name}")
async def read_one_skill(name: str) -> dict:
    from .skills import maker

    found = await run_in_threadpool(maker.detail, name)
    if not found:
        raise HTTPException(status_code=404, detail="That skill is no longer here.")
    return found


@app.post("/skills/{name}/switch")
async def switch_skill(name: str, request: Request) -> dict:
    from .skills import maker

    body = await json_object(request)
    if not await run_in_threadpool(maker.detail, name):
        raise HTTPException(status_code=404, detail="That skill is no longer here.")
    await run_in_threadpool(maker.switch, name, bool(body.get("on")))
    return {"ok": True}


@app.delete("/skills/{name}")
async def remove_skill(name: str) -> dict:
    from .skills import finder, maker

    def run() -> bool:
        return maker.remove(name) or finder.remove(name)

    if not await run_in_threadpool(run):
        raise HTTPException(status_code=404, detail="Only skills you made or added can be removed. "
                                                    "You can turn Primnox's own off.")
    return {"ok": True}


# ── Tunables ─────────────────────────────────────────────────────────────────
@app.get("/tunables")
async def read_tunables() -> dict:
    # Each row carries its provenance — environment, saved, or default — because
    # "why is this 40" is the only question anyone asks of a settings screen.
    return {"tunables": tunables.describe()}


@app.patch("/tunables")
async def write_tunables(request: Request) -> dict:
    body = await _json(request)
    result = tunables.set_many(body.get("tunables") or {})
    return {**result, "tunables": tunables.describe()}


@app.post("/tunables/reset")
async def reset_tunables(request: Request) -> dict:
    body = await _json(request)
    return {"reset": tunables.reset(body.get("key")), "tunables": tunables.describe()}


# ── Settings ─────────────────────────────────────────────────────────────────
@app.get("/settings")
async def read_settings() -> dict:
    # Never returns the API key — only whether one is present. A settings screen
    # that displays your own key displays it to whoever is behind you.
    return settings_service.describe()


@app.patch("/settings")
async def write_settings(request: Request) -> dict:
    body = await _json(request)
    if not isinstance(body.get("settings") or {}, dict):
        raise HTTPException(status_code=400, detail="Settings must be sent as name: value pairs.")
    result = settings_service.set_many(body.get("settings") or {})
    if body.get("api_key") is not None:
        settings_service.set_api_key(body["api_key"])
        result["api_key_present"] = settings_service.has_api_key()
    return {**result, **settings_service.describe()}


# ── Vault ────────────────────────────────────────────────────────────────────
# Setup and disable both operate on a snapshot copy (setup_vault/disable_vault
# never touch the live plaintext — see storage/vault.py's module docstring),
# so unlike lock/unlock these are safe to call from a request handler while
# the app is running.
@app.get("/vault")
async def vault_status() -> dict:
    db_path = APPDATA / "primnox.db"
    return {
        "enabled": vault.is_enabled(db_path),
        "locked": vault.is_locked(db_path),
        # "encrypt" | "decrypt" | None — what the next start will do to the
        # database (turning encryption on or off takes effect then).
        "pending": vault.pending(db_path),
    }


@app.post("/vault/phrase")
async def vault_phrase() -> dict:
    """A phrase to show, with nothing switched on yet.

    Backup setup shows the twelve words before encrypting anything, because
    the words are shown exactly once: if setup_vault() ran first and the
    person closed the window at that screen, their data would be keyed to
    twelve words nobody had read, and no part of this app could show them
    again. Nothing here is stored — the phrase becomes real only when it
    comes back to /vault/setup.
    """
    db_path = APPDATA / "primnox.db"
    if vault.is_enabled(db_path):
        raise HTTPException(status_code=409, detail="Encryption is already on.")
    return {"mnemonic": vault.generate_mnemonic()}


@app.post("/vault/setup")
async def vault_setup(request: Request) -> dict:
    db_path = APPDATA / "primnox.db"
    if vault.is_enabled(db_path):
        raise HTTPException(status_code=409, detail="Encryption is already on.")
    body = await _json(request)
    mnemonic = _text_field(body, "mnemonic") or None
    try:
        # Off the event loop: it derives the key with 600,000 rounds of PBKDF2
        # (about a second) and talks to the keychain, and every reply's stream
        # stopped while it did.
        phrase = await run_in_threadpool(vault.setup_vault, db_path, mnemonic,
                                         keep_phrase=account_escrow.enabled(APPDATA))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    # Beta only, and only for someone who switched it on: the words exist as
    # of this moment, and waiting for the next launch to copy them would miss
    # exactly the person who loses them today.
    account_escrow.push_soon(APPDATA)
    # Returned once. The caller MUST show this to the user now — neither the
    # keychain entry nor primnox.db itself can reproduce it afterwards.
    return {"mnemonic": phrase}


@app.post("/vault/disable")
def vault_disable() -> dict:
    db_path = APPDATA / "primnox.db"
    if not vault.is_enabled(db_path):
        raise HTTPException(status_code=409, detail="Encryption is already off.")
    try:
        vault.disable_vault(db_path)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return {"enabled": False, "pending": vault.pending(db_path)}


# ── Memory ───────────────────────────────────────────────────────────────────
@app.get("/memories")
def list_memories(category: str | None = None, q: str | None = None) -> dict:
    # The tab is a view of history, so its search keeps retired memories that
    # `recall_memory` (a question about now) leaves out.
    rows = memory.search(q, include_superseded=True) if q else memory.live(category)
    return {"memories": rows, "stats": memory.stats(),
            "categories": list(memory.CATEGORIES)}


@app.get("/memories/likes")
def how_they_like_it() -> dict:
    """How the person likes to be answered: each choice, what was learned and why. Declared before /memories/{id}."""
    from .memory import likes
    return {"likes": likes.view(), "on": not likes.off()}


@app.put("/memories/likes/{trait}")
async def choose_like(trait: str, request: Request) -> dict:
    """Choose it by hand: a "side" from the list, or null for no wish either way. It stays until they change it."""
    from .memory import likes
    side = (await _json(request)).get("side")
    try:
        likes.choose(trait, side if isinstance(side, str) else None)
    except KeyError:
        raise HTTPException(status_code=404, detail="Primnox doesn't have that choice. Reload the Memory screen and pick one from the list.") from None
    return how_they_like_it()


@app.delete("/memories/likes/{trait}")
def learn_like_again(trait: str) -> dict:
    """Forget what was learned about one of them, and start learning it again."""
    from .memory import likes
    if trait not in likes.TRAITS:
        raise HTTPException(status_code=404, detail="Primnox doesn't have that choice. Reload the Memory screen and pick one from the list.")
    likes.forget(trait)
    return how_they_like_it()


@app.get("/memories/lately")
def going_on_lately() -> dict:
    """What is going on in the person's life lately, as noted from their chats, newest first. Declared before /memories/{id}."""
    from .memory import lately
    return {"lately": [{"id": r["id"], "text": r["text"], "when": r["when_day"], "tender": bool(r["tender"]), "said": r["said_ms"],
                        "until": r["until_ms"], "conversation_id": r["conversation_id"]} for r in lately.rows()], "on": not lately.off()}


@app.delete("/memories/lately/{line_id}")
def forget_lately(line_id: str) -> dict:
    from .memory import lately
    if not lately.forget(line_id):
        raise HTTPException(status_code=404, detail="That line is already gone.")
    return {"id": line_id, "forgotten": True}


@app.get("/memories/quiet")
def never_brought_up() -> dict:
    """What the person asked never to be reminded of ("never mention my dad again"), one line each. Declared before /memories/{id}."""
    from .memory import kept_out
    return {"quiet": kept_out.wishes()}


@app.delete("/memories/quiet/{wish_id}")
def bring_up_again(wish_id: int = PathParam(le=db.MAX_INT)) -> dict:
    """It may be spoken of again, as after "you can talk about my dad again"."""
    from .memory import kept_out
    if not kept_out.take_back(wish_id):
        raise HTTPException(status_code=404, detail="That line is already gone.")
    return {"id": wish_id, "removed": True}


@app.get("/memories/forgotten")
def forgotten_lately() -> dict:
    """What was forgotten in the last month and can still be put back, with the day it is erased."""
    from .memory import erasing
    return {"forgotten": erasing.listed(), "days": erasing.KEEP_DAYS}


@app.delete("/memories/forgotten/{memory_id}")
def erase_forgotten(memory_id: str) -> dict:
    """Erase one of them now. It can't be put back after this."""
    from .memory import erasing
    if not erasing.erase([memory_id]):
        raise HTTPException(status_code=404, detail="That is erased already, or it was put back.")
    return {"id": memory_id, "erased": True}


@app.delete("/memories/forgotten")
def erase_all_forgotten() -> dict:
    """Erase all that was forgotten, now."""
    from .memory import erasing
    return {"erased": erasing.erase()}


@app.get("/memories/organised")
def recently_organised(days: int = 7, limit: int = 50) -> dict:
    """What the memory organiser changed lately, in words, newest first, each
    with whether it can still be undone. Declared before /memories/{id}."""
    from .memory import folders
    since = memory.now_ms() - max(1, min(days, 90)) * 86_400_000
    rows = [a for a in folders.actions() if a["actor"] in ("agent", "rules") and a["ts"] >= since]
    rows = rows[::-1][:max(1, min(limit, 200))]

    def text_of(mid: str | None) -> str:
        found = memory.get(mid) if mid else None
        return (found or {}).get("text", "")

    def folder_name(fid: str | None) -> str:
        found = folders.folder(fid) if fid else None
        return (found or {}).get("name") or (fid or "a folder")

    out = []
    for a in rows:
        d, op = a["detail"], a["op"]
        if op == "replace":
            said = f"Replaced \u201c{d.get('old_text', '')}\u201d with \u201c{text_of(d.get('new_id'))}\u201d"
        elif op == "rename":
            said = f"Changed \u201c{d.get('old_text', '')}\u201d to \u201c{d.get('new_text', '')}\u201d, as they go by another name"
        elif op == "keep" and a["actor"] == "rules":
            said = f"Brought back \u201c{d.get('old_text', '')}\u201d, which \u201c{text_of(d.get('new_id'))}\u201d had replaced by mistake"
        elif op == "keep":
            said = f"Kept \u201c{d.get('old_text', '')}\u201d next to \u201c{text_of(d.get('new_id'))}\u201d"
        elif op == "file":
            said = f"Filed \u201c{text_of(a['memory_id'])}\u201d under {folder_name(a['folder_id'])}"
        elif op == "new_folder":
            said = f"Made a folder for {folder_name(a['folder_id'])}"
        elif op == "update_folder":
            before = (d.get("before") or {}).get("name") or ""
            now = folder_name(a["folder_id"])
            said = (f"Renamed the folder {before} to {now}" if before and before != now
                    else f"Updated the folder {now}")
        else:
            continue
        out.append({"id": a["id"], "op": op, "at": a["ts"], "text": said,
                    "undone": a.get("undone_at") is not None,
                    "can_undo": a.get("undone_at") is None
                    and not (op == "new_folder" and a["folder_id"] == folders.SPEAKER)})
    return {"actions": out}


@app.post("/memories/organised/{action_id}/undo")
def undo_organised(action_id: int = PathParam(le=db.MAX_INT)) -> dict:
    from .memory import folders
    if not folders.undo(action_id):
        raise HTTPException(
            status_code=409,
            detail="That change can't be undone any more. It may already be undone, "
                   "or a later change replaced it.")
    return {"undone": True}


@app.get("/memories/recheck")
def recheck_memories() -> dict:
    """Which standing memories today's conflict rules would retire. Changes
    nothing: the list is for the user to see before anything leaves the prompt."""
    return {"proposals": memory.recheck_conflicts()}


@app.post("/memories/recheck")
def apply_memory_recheck() -> dict:
    return {"applied": memory.recheck_conflicts(apply=True)}


@app.post("/memories")
async def create_memory(request: Request) -> dict:
    body = await _json(request)
    text = _text_field(body)
    if not text:
        raise HTTPException(status_code=400, detail="Type what Primnox should remember.")
    try:
        return memory.remember(
            text,
            category=body.get("category") or memory.DEFAULT_CATEGORY,
            provenance=memory.EXPLICIT,
        )
    except (memory.MemoryTooLong, memory.MemoryRejected) as exc:
        # Both carry a message the caller can act on — one says "shorten
        # this", the other "this is not a fact". A 500 threw that away and
        # the hand-add form showed nothing at all.
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/memories/{memory_id}")
async def edit_memory(memory_id: str, request: Request) -> dict:
    body = await _json(request)
    if body.get("restore"):
        if not memory.restore(memory_id):
            raise HTTPException(status_code=404, detail="That memory no longer exists. It may have been deleted.")
        return {"id": memory_id, "restored": True}
    text = _text_field(body)
    if not text:
        raise HTTPException(status_code=400, detail="Type what Primnox should remember.")
    from .memory import kept_out
    was = (memory.get(memory_id) or {}).get("text", "")
    try:
        updated = memory.update(memory_id, text)
    except (memory.MemoryTooLong, memory.MemoryRejected) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=404, detail="That memory no longer exists. It may have been deleted.")
    kept_out.no_longer_wished(was)
    kept_out.wished(text)
    return {"id": memory_id, "updated": True}


@app.delete("/memories/{memory_id}")
async def delete_memory(memory_id: str) -> dict:
    # Soft delete: `forget` sets deleted_at rather than removing the row, so a
    # later import cannot resurrect something the user chose to forget.
    from .memory import kept_out
    was = (memory.get(memory_id) or {}).get("text", "")
    if not memory.forget(memory_id):
        raise HTTPException(status_code=404, detail="That memory no longer exists. It may have been deleted.")
    kept_out.no_longer_wished(was)
    return {"id": memory_id, "forgotten": True}


@app.delete("/memories")
def delete_all_memories() -> dict:
    return {"forgotten": memory.forget_all()}


# ── Knowledge graph ──────────────────────────────────────────────────────────
@app.get("/knowledge/scopes")
def knowledge_scopes() -> dict:
    """What can be viewed, with the user's own knowledge FIRST.

    Ordering is the product decision here. An indexed repository is a
    developer's view of a codebase, and opening a feature called "what Primnox
    knows" on `_startup()` calling `_warm_sandbox()` describes the application
    rather than the person using it. Corpora are labelled `Indexed:` so a node
    count against one can never read as knowledge about the user.
    """
    facts_stats = facts.stats()
    scopes = [{"scope": facts.SCOPE, "label": "What Primnox knows about you",
               "nodes": facts_stats["nodes"], "kind": "facts",
               "by_kind": facts_stats["by_kind"], "updated_at": None}]

    # Every conversation scope was labelled "This conversation", so a picker
    # holding five of them offered the same words five times and the only way to
    # tell them apart was the node count. That phrase is right when the graph is
    # opened FROM a conversation — there it really is *this* one — and useless in
    # a list of all of them. Named after the conversation instead.
    titles = {c["id"]: c["title"] for c in turns.list_conversations(limit=1000)}

    for row in knowledge_service.indexed_scopes():
        scope = row["scope"]
        if scope.startswith("conv:"):
            title = titles.get(scope[5:])
            label = title or "A conversation"
            kind = "conversation"
        else:
            label = f"Indexed: {scope}"
            kind = "corpus"
        scopes.append({**row, "kind": kind, "label": label})
    return {"scopes": scopes}


@app.post("/knowledge/index")
async def knowledge_index(request: Request) -> dict:
    """Queue an index build over a directory. Returns immediately with a job id.

    A 1M-line repository takes minutes to walk, so this cannot be synchronous —
    the point of the graph is that it is built before the question, not during
    it (CRS §2.2, ambient work).
    """
    body = await _json(request)
    target = _text_field(body, "target")
    if not target:
        raise HTTPException(status_code=400, detail="Pick a folder to index.")
    path = Path(target).expanduser()
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"There is nothing at {path}. Check the path and try again.")
    if not knowledge_importer.available():
        raise HTTPException(status_code=503,
                            detail="The knowledge graph needs the graphify package, which isn't installed. Install it with: pip install graphifyy")

    scope = _text_field(body, "scope") or f"dir:{path.name}"
    job_id = knowledge_service.request_build(path, scope=scope)
    return {"job_id": job_id, "scope": scope, "target": str(path)}


@app.get("/knowledge/graph")
def knowledge_graph(scope: str) -> dict:
    return knowledge_service.graph_json(scope)


# The graph pages run their own scripts (the viewer) over text taken from the
# user's documents and memories. Sandboxed with scripts allowed, they run in an
# opaque origin: drawn as before, but unable to read the API if a label ever
# carried markup the exporter did not escape.
_VIEWER_HEADERS = {"Content-Security-Policy": "sandbox allow-scripts allow-popups allow-downloads",
                   "X-Content-Type-Options": "nosniff"}


@app.post("/knowledge/flowchart", response_class=HTMLResponse)
async def flowchart_view(request: Request) -> HTMLResponse:
    """Render a mermaid flowchart through Graphify's viewer.

    POST rather than GET: a diagram is a body, and putting one in a query
    string would break on the first newline.
    """
    body = await _json(request)
    source = body.get("source") or ""
    html = await run_in_threadpool(flowchart.render_html, source)
    if html is None:
        raise HTTPException(status_code=422,
                            detail="This diagram isn't a flowchart the viewer can draw.")
    return HTMLResponse(html, headers=_VIEWER_HEADERS)


@app.get("/knowledge/view", response_class=HTMLResponse)
async def knowledge_view(scope: str, limit: int | None = None) -> HTMLResponse:
    """Graphify's own viewer, rendered from our tables.

    Served as HTML rather than returned as data because the exporter produces a
    complete self-contained page — reimplementing it in the frontend would mean
    rebuilding community colouring and layout against a graph library we do not
    maintain, to land behind where upstream already is.
    """
    # `limit=0` means "all of it" — an explicit opt-in to the hairball, rather
    # than the default nobody chose.
    # -1 defers to the tunable; an explicit limit=0 means everything.
    node_limit = -1 if limit is None else (limit or None)

    # The user's own knowledge is derived on read rather than stored, so it does
    # not go through the scope table.
    if scope == facts.SCOPE:
        if node_limit == -1:
            node_limit = tunables.get("knowledge.view_node_limit") or None
        # Laying out a large graph takes a while: off the event loop.
        html = await run_in_threadpool(facts.render_html, node_limit)
        if html is None:
            raise HTTPException(
                status_code=404,
                detail="Nothing saved yet. Memories, decisions and documents "
                       "appear here as you use Primnox.")
        return HTMLResponse(html, headers=_VIEWER_HEADERS)

    html = await run_in_threadpool(knowledge_service.render_html, scope, node_limit=node_limit)
    if html is None:
        raise HTTPException(status_code=404, detail="Nothing has been indexed here yet.")
    return HTMLResponse(html, headers=_VIEWER_HEADERS)


async def _json(request: Request) -> dict:
    """The request's JSON object; {} for no body or one that isn't JSON. A
    body that IS JSON but not an object (a list, a string) is refused: every
    route reads it with .get(), so it was an HTTP 500 with no reason given."""
    try:
        body = await request.json()
    except Exception:
        return {}
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Send a JSON object.")
    return body


def _text_field(body: dict, key: str = "text") -> str:
    """body[key], stripped; "" when absent. A number or list there was an
    HTTP 500 from .strip()."""
    value = body.get(key)
    if value is not None and not isinstance(value, str):
        raise HTTPException(status_code=400, detail=f"{key} must be a string")
    return (value or "").strip()
