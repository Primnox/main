"""Job queue and workers — CRS/1.0 §6, §9.

Replaces V1's single mutex held across the entire pipeline (core.py:332), which
is why Enter-spam there bought ~11 seconds per queued message with no way out.

Here the conversation write lock covers only history mutation; streaming, tools
and assets run unlocked, and a bounded pool stops five queued turns becoming
five concurrent model streams.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
import traceback
from contextlib import nullcontext

from ..chat import ephemeral, titles, told, turns, wordless
from ..coding import auto_later
from ..ids import JOB, new_id
from ..memory import capitals
from ..models import gateway, local_slots
from ..privacy import kept as mirror_kept
from ..privacy.mirror import OwnWords
from ..skills import loader as skills
from ..tools import ahead, native_calls, observations, results as tool_results
from ..tools.registry import READING_TOOLS, SIGHT_TOOLS, get as get_tool
from ..storage import db
from . import steering
from .events import bus

# Shares the routing tree so one logger name turns on the whole story of
# where a turn went: primnox2.routing at DEBUG covers gateway, health and this.
_routing_log = logging.getLogger("primnox2.routing.scheduler")

now_ms = lambda: int(time.time() * 1000)

# Streaming batches tokens the way V1 did — every 100ms or 5 tokens — because
# one event per token would put thousands of rows in the log for one reply.
FLUSH_INTERVAL_S = 0.1
FLUSH_TOKENS = 5

# How long a turn waits for an attached document to finish ingesting before it
# gives up and says so. Long enough for a large PDF, short enough that a stuck
# ingestion does not hold a conversation open indefinitely.
ASSET_WAIT_S = 120

# Replies being written at once, across chats and Code sessions. A reply holds a worker for as long as
# the model takes, so at three the fourth chat's question wasn't sent until one of the others had ended:
# 8 chats with 2-second replies left the last waiting 4.3 s, and real replies take a minute (2026-12-22).
# A model on this computer has a line of its own (models/local_slots.py).
CHATS_AT_ONCE = 8
# Reading files and building indexes is work for this computer's processor, so not more of that than before.
BACKGROUND_AT_ONCE = 3


def _splice_preamble(system_content: str, old_preamble: str, new_preamble: str) -> str:
    """Swap the tool-preamble slice of an already-built system message for a
    freshly recomputed one, leaving the rest of `context.build()`'s system
    text (background facts, personalization, history summaries) untouched.

    A plain `str.replace(old, new, 1)` already no-ops safely when `old` isn't
    present, so this exists to be a named, independently testable unit rather
    than inline string surgery buried in the tool loop — the riskiest part of
    the mid-turn preamble rebuild (see the call site in `_run_chat`), and the
    part a test can check without any of the scheduler's DB/event-bus
    machinery.
    """
    return system_content.replace(old_preamble, new_preamble, 1)


def enqueue(turn_id: str | None, kind: str, payload: dict, *, idempotent: bool = False,
            cancellable: bool = True, priority: int = 0, max_attempts: int = 1) -> str:
    # Self-healing rather than trusting some earlier call to have guaranteed
    # workers are alive. They usually are, but app.py's shutdown hook makes
    # `with TestClient(app):` a REAL stop() of this same process-global
    # scheduler on __exit__ (added for vault locking) — something it never
    # used to do. Any caller enqueueing after an unrelated test file's
    # TestClient closes (an HTTP test, an asset ingest not routed through a
    # chat turn — anything) hits an empty worker pool with nothing left to
    # restart it, and the job just written sits in "queued" for the full
    # wait timeout with no worker ever alive to claim it. Cheap to check, and
    # start() is a no-op-shaped generation swap when workers are already
    # running, so this costs nothing on the common path where nothing
    # upstream touched it.
    #
    # Double-checked under scheduler._lock: enqueue() can be called from any
    # request-handling thread, so two callers can both observe a stopped pool
    # at once. Taking the lock only on the (rare) restart path, then
    # re-checking inside it, means the common case pays no lock at all while
    # still making the actual restart atomic — see Scheduler._lock's comment.
    if not any(t.is_alive() for t in scheduler._threads):
        with scheduler._lock:
            if not any(t.is_alive() for t in scheduler._threads):
                scheduler._start_locked()

    jid = new_id(JOB)

    # A job row stores its payload as a column, and for `chat.reply` that
    # payload *is* the user's message. So an incognito turn cannot use the
    # table even setting the foreign key aside: queueing the work would write
    # the very text incognito exists to keep off the disk (§11.2.1).
    if ephemeral.has_turn(turn_id):
        ephemeral.enqueue_job({
            "id": jid, "turn_id": turn_id, "kind": kind, "status": "queued",
            "idempotent": int(idempotent), "cancellable": int(cancellable),
            "priority": priority, "payload": json.dumps(payload),
            "max_attempts": max_attempts, "attempts": 0,
            "cancel_requested": False, "created_at": now_ms(),
        })
        _wake.set()
        return jid

    with db.tx() as c:
        c.execute(
            "INSERT INTO jobs (id,turn_id,kind,status,idempotent,cancellable,priority,"
            "                  payload,max_attempts,created_at)"
            " VALUES (?,?,?, 'queued', ?,?,?,?,?,?)",
            (jid, turn_id, kind, int(idempotent), int(cancellable), priority,
             json.dumps(payload), max_attempts, now_ms()),
        )
    _wake.set()
    return jid


class Scheduler:
    def __init__(self, workers: int = CHATS_AT_ONCE) -> None:
        self.workers = workers
        self._threads: list[threading.Thread] = []
        self._stop = threading.Event()
        # Guards the generation swap below. Needed because `enqueue()` now
        # self-heals a stopped pool from whatever thread happens to be
        # enqueueing (any request-handling thread, concurrently) — before
        # that, start() was only ever called from single-threaded contexts
        # (the ASGI lifespan, or the test session fixture once). Two threads
        # racing through the unlocked version below can each create their
        # own generation and reassign `self._stop`/`self._threads` out from
        # under each other — same orphaned-generation failure the comment in
        # start() already documents for sequential double-starts, just not
        # guarded against for concurrent ones.
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            self._start_locked()

    def _start_locked(self) -> None:
        # A FRESH Event every generation, never a clear()d one — this is what
        # makes restart safe rather than merely possible. A cleared-and-reused
        # Event is racy: `stop()` sets it to kill generation N, but a
        # generation-N worker only checks it between jobs (up to a 0.5s poll
        # wait), and if `start()` calls clear() before that worker wakes up
        # and notices, the flag it eventually checks now reads "not stopped"
        # — that worker never exits, and keeps calling _claim() forever as an
        # untracked extra thread. Each thread is handed its OWN generation's
        # Event as an argument, not a live reference to `self._stop` — so a
        # later generation replacing `self._stop` cannot retroactively
        # un-stop it.
        #
        # But that swap has its own failure mode if nothing signals the
        # OUTGOING generation first: whoever called start() without calling
        # stop() on the previous one (conftest.py's session fixture does
        # exactly this — it starts the scheduler directly, once, and a test
        # that separately opens `TestClient(app)` triggers app.py's lifespan
        # hooks calling start() AGAIN on the same singleton) leaves that
        # earlier generation's threads holding a flag object `self._stop` no
        # longer points to. No future stop() can ever reach them — not a
        # race, a guaranteed leak, reproduced directly by starting a
        # scheduler, then cycling TestClient a few times, and dumping every
        # live thread's stack: the original three sit in `_wake.wait()`
        # forever. Signalling the CURRENT `self._stop` here, before it gets
        # replaced, is what stop() would have done for them if anyone had
        # called it — this makes start() implicitly "stop whatever generation
        # is running, then start the next one" rather than "start another
        # generation alongside whatever is already there."
        self._stop.set()
        _wake.set()

        stop_flag = threading.Event()
        self._stop = stop_flag
        self._threads = [t for t in self._threads if t.is_alive()]
        for i in range(self.workers):
            t = threading.Thread(target=self._loop, args=(stop_flag,),
                                 name=f"primnox2-worker-{i}", daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._stop.set()
        _wake.set()

    def join(self, timeout: float | None = None) -> bool:
        """Block until every worker thread has actually exited (not merely
        been told to). `stop()` only sets a flag a worker checks between
        jobs — a worker mid-`_run()` keeps its DB connection open until that
        job finishes, and anything that needs no other thread holding one
        (vault.lock_vault(), a schema migration) needs this, not stop() alone.

        Returns False if `timeout` elapsed with a thread still alive, so a
        caller with a hard deadline (e.g. shutdown) can decide whether to
        proceed anyway rather than hang forever on a stuck job.
        """
        deadline = None if timeout is None else time.time() + timeout
        clean = True
        for t in self._threads:
            remaining = None if deadline is None else max(0.0, deadline - time.time())
            t.join(timeout=remaining)
            if t.is_alive():
                clean = False
        return clean

    def _claim(self) -> dict | None:
        """Atomically take one queued job. Two workers must never claim the same
        row, so the SELECT and the UPDATE are one transaction."""
        # In-memory work first — it is always interactive, and there is never
        # much of it.
        job = ephemeral.claim_job()
        if job is not None:
            return job

        # Most looks find nothing. This one takes no lock; BEGIN IMMEDIATE below takes the only writer's.
        if db.connect().execute("SELECT 1 FROM jobs WHERE status='queued' LIMIT 1").fetchone() is None:
            return None
        with db.tx() as c:
            # One reply at a time per conversation (tracker 2.7). With several
            # workers, a second message sent while the first reply streamed
            # was claimed at once and built its context without the first
            # answer in it. Its job now waits, queued, until the reply ahead
            # of it has ended. "Ended" is read from the turn, not the job, so
            # a job a handler forgot to finish can't hold the conversation
            # forever.
            row = c.execute(
                "SELECT j.* FROM jobs j WHERE j.status='queued'"
                "  AND (j.kind GLOB 'chat.*' OR (SELECT COUNT(*) FROM jobs b WHERE b.status='running'"
                f"        AND b.kind NOT GLOB 'chat.*') < {BACKGROUND_AT_ONCE}) AND NOT ("
                "  j.kind='chat.reply' AND EXISTS ("
                "    SELECT 1 FROM jobs r"
                "      JOIN turns rt ON rt.id = r.turn_id"
                "      JOIN turns jt ON jt.id = j.turn_id"
                "     WHERE r.status='running' AND r.kind='chat.reply'"
                "       AND rt.conversation_id = jt.conversation_id"
                "       AND rt.status NOT IN ('completed','failed','cancelled')))"
                " ORDER BY j.priority DESC, j.created_at LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            c.execute(
                "UPDATE jobs SET status='running', started_at=?, attempts=attempts+1 WHERE id=?",
                (now_ms(), row["id"]),
            )
            return dict(row)

    def _loop(self, stop_flag: threading.Event) -> None:
        try:
            while not stop_flag.is_set():
                try:
                    job = self._claim()
                except Exception:
                    # The database couldn't be read just now (locked for longer than it waits, a disk that is busy, a file that
                    # is being replaced). It ended the thread, for good: after eight of those every message stayed "queued"
                    # until Primnox was started again. With a new connection next time, and not at full speed.
                    if not stop_flag.is_set():
                        logging.getLogger(__name__).warning("a worker couldn't look for work, and tries again", exc_info=True)
                    db.close_connection()
                    stop_flag.wait(0.5)
                    continue
                if job is None:
                    _wake.wait(timeout=0.5)
                    _wake.clear()
                    continue
                # Two jobs that arrive together are one wake-up, and the first worker to see it clears
                # it. Passed on, so the second isn't left for the next look.
                _wake.set()
                try:
                    self._run(job)
                except Exception:
                    traceback.print_exc()
                    why = traceback.format_exc(limit=3)
                    try:
                        self._finish(job["id"], "failed", error=why)
                    except Exception:
                        # Not even that could be written down. The worker is still there for the next message.
                        logging.getLogger(__name__).warning("a job's end couldn't be written down", exc_info=True)
                        db.close_connection()
        finally:
            # _claim() opens a connection on this thread on its very first
            # poll, whether or not a job was ever queued — so by the time
            # `stop()` breaks this loop, every worker holds one open. join()
            # waiting for the thread to exit says nothing about that handle;
            # closing it explicitly here is what makes "every worker has
            # joined" also mean "every worker's DB connection is closed" —
            # which storage.vault.lock_vault()'s file-delete needs to be true
            # on Windows, where a still-open handle blocks the unlink outright
            # rather than just risking a race.
            db.close_connection()

    def _finish(self, job_id: str, status: str, *, error: str | None = None, result: dict | None = None) -> None:
        if ephemeral.has_job(job_id):
            ephemeral.update_job(job_id, status=status, error=error,
                                 result=result, finished_at=now_ms())
            _wake.set()
            return
        with db.tx() as c:
            c.execute(
                "UPDATE jobs SET status=?, error=?, result=?, finished_at=? WHERE id=?",
                (status, error, json.dumps(result) if result else None, now_ms(), job_id),
            )
        # A reply waiting behind this one can go now, not at the next poll.
        _wake.set()
        if status in ("failed", "cancelled"):
            _code_ended_badly(job_id, status, error)

    def _cancelled(self, job_id: str) -> bool:
        if ephemeral.has_job(job_id):
            return ephemeral.job_cancelled(job_id)
        row = db.connect().execute("SELECT cancel_requested FROM jobs WHERE id=?", (job_id,)).fetchone()
        return bool(row and row["cancel_requested"])

    # ── job kinds ────────────────────────────────────────────────────────
    # Registry rather than an if-chain: a service registers its kinds at
    # import time, which is what stops the dispatcher becoming the next
    # place every feature has to be edited into.
    def _run(self, job: dict) -> None:
        handler = HANDLERS.get(job["kind"])
        if handler is None:
            self._finish(job["id"], "failed", error=f"no handler registered for {job['kind']}")
            return
        # A Code session's effort (tracker 9.16) applies to every model call
        # of this turn and to nothing else (models/gateway.py `effort`).
        level = None
        cid = None
        if job["kind"] == "chat.reply":
            try:
                from ..coding import sessions as code_sessions
                payload = json.loads(job["payload"])
                cid = payload.get("conversation_id")
                level = code_sessions.effort_for(cid) if cid else None
            except Exception:
                payload, level = {}, None
            # Not a Code session: the effort picked beside the model.
            level = level or os.getenv("PRIMNOX2_CHAT_EFFORT") or None
            # "think hard", "ultrathink": more effort for this request only, as
            # in Claude Code. Never less than the session's own.
            level = gateway.effort_from_words(str(payload.get("text") or ""), level)
        with gateway.effort(level, _automatic_effort(cid, payload) if cid else None), gateway.conversation(cid):
            handler(self, job)

    def _run_chat(self, job: dict) -> None:
        """The conversation workflow: context → model → tool? → model → done.

        The loop is what makes a Turn own *all* the work its answer required.
        A tool call is not a separate conversation; it is another step inside
        the same turn, which is why cancelling the turn cancels the tool.
        """
        # Imported here, not at module scope: the tool package registers job
        # kinds back into this module at import time, so a top-level import
        # would be circular.
        from ..assets import service as assets
        from ..context import service as context
        from ..tools import runtime as tools
        from ..tools.registry import ToolContext
        from ..cognition import drift

        payload = json.loads(job["payload"])
        turn_id = job["turn_id"]
        conversation_id = payload["conversation_id"]
        cancelled = lambda: self._cancelled(job["id"])
        # A retry "focused" asks the same question again, held to what was asked.
        focus_note = [drift.FOCUS_NOTE] if payload.get("focus") else []
        # "Shorter", "More detail", "Simpler": the same question, answered that way.
        adjust = payload.get("adjust")
        if isinstance(adjust, str) and adjust in drift.ADJUST_NOTES:
            focus_note.append(drift.ADJUST_NOTES[adjust])

        status = turns.status_of(turn_id)
        if status is None or status in turns.TERMINAL:
            self._finish(job["id"], "cancelled")
            return

        # The guard above checks the TURN, but every event this job emits names
        # the CONVERSATION, and `events.conversation_id` is a foreign key. A
        # chat deleted while its reply was in flight therefore passed the turn
        # check and then killed the job on the first emit with an unhandled
        # IntegrityError — a stack trace in the log for something the user did
        # on purpose. Deleting a conversation cancels its work; it is not a
        # fault.
        if not ephemeral.is_incognito(conversation_id):
            alive = db.connect().execute(
                "SELECT 1 FROM conversations WHERE id=?", (conversation_id,)
            ).fetchone()
            if alive is None:
                self._finish(job["id"], "cancelled")
                return

        bus.emit("job.started", {"job_id": job["id"], "kind": "chat.reply", "label": "Generating reply"},
                 conversation_id=conversation_id, turn_id=turn_id)

        turns.set_status(turn_id, "building_context")

        # A turn referencing an asset that is not ready must wait on it or fail
        # explicitly (§2.6). Proceeding with empty content is prohibited — it
        # is what made V1 look like it was ignoring uploaded files.
        if not self._await_assets(job, turn_id, conversation_id, assets):
            return

        # Switched off for everybody by Primnox's team (account/controls.py): said at once, not after a try that can't work.
        if _credits_rest(payload.get("model_profile")):
            from ..account import controls
            turns.fail(turn_id, "credits_rest", controls.CREDITS_REST, retryable=True)
            return

        # A Code session where another agent does the work (coding/engines.py): from here on it is that one's turn.
        from ..coding import engines
        if engines.run(conversation_id, self, job, payload):
            return

        incognito = turns.is_incognito(conversation_id)

        from ..study import chat_offers

        # Skills that this request looks like it needs, inlined now rather than
        # fetched by the model. The model *can* fetch one — `read_skill` is a
        # tool — but a round trip on the local 7B costs ~8s and carries the
        # tool-loop risk, and a turn that says "make me a deck" does not need
        # to be asked whether it meant it.
        if payload.get("person") and not incognito and not getattr(context.provider_for(payload.get("model_profile"))[0], "is_local", True):
            from ..memory import lately
            lately.settle(conversation_id)          # what they told the chat they just left (memory/lately.py)
        window = context.budget_for_model(payload.get("model_profile"))
        # Not what would fill a small model's window: a skill can be 10,000 tokens, which 32k holds and 16k doesn't.
        from ..coding import sessions as code_sessions
        chosen_skills = skills.fitted(skills.chosen(wordless.own_words(payload["text"]), conversation_id, turn_id),
                                      int(window * SKILL_SHARE), context.estimate_tokens,
                                      code=code_sessions.effort_for(conversation_id) is not None)
        for skill in chosen_skills:
            bus.emit("job.progress", {"job_id": job["id"], "skill": skill.name, **({"cards": skill.dealt} if skill.dealt else {})},
                     conversation_id=conversation_id, turn_id=turn_id)

        # Handed to `build` rather than inserted afterwards. These two blocks
        # are the largest fixed cost of a turn, and inserting them post-build
        # meant retrieval and history were sized against a budget that had
        # already been spent — see the note in context.build.
        preamble = "\n\n".join(
            # `request=` is deliberately NOT passed. Narrowing the catalogue
            # by embedding similarity is implemented (tools/retrieval.py) and
            # measured WORSE: 4/10 against 5/10 on qwen2.5:0.5b, despite the
            # retriever's own recall@3 being 10/10. See that module for why —
            # it is a genuine result about retrieval, not a bug.
            #
            # `user_text=` IS passed, unlike `request=` above — it drives a
            # different, deterministic classifier (cognition/tool_domain.py)
            # that only ever narrows OUT the desktop-tool category when nothing
            # signals it's wanted, never the memory-tool cluster. See
            # tools/runtime.py::system_prompt()'s docstring for why these two
            # parameters must not be collapsed into one.
            [tools.system_prompt(incognito=incognito,
                                 conversation_id=conversation_id,
                                 user_text=payload["text"], budget=window)]
            + [s.body for s in chosen_skills]
            + focus_note)
        bundle = context.build(conversation_id, payload["text"],
                               turn_id=turn_id, extra_system=preamble,
                               model_profile=payload.get("model_profile"),
                               read_moment=bool(payload.get("person")), marked=payload.get("marked") or [])
        messages = list(bundle.messages)
        if not incognito:
            mirror_kept.put_back(bundle.earlier)
        try:
            from ..models import gateway as _gw
            _window_source = _gw.context_window_info(*context.provider_for(payload.get("model_profile")))[1]
            bus.emit("context.used", {"tokens": bundle.tokens, "budget": bundle.budget,
                                      "window_source": _window_source,
                                      "dropped_turns": bundle.dropped_turns,
                                      "summarized_turns": bundle.summarized_turns},
                     conversation_id=conversation_id, turn_id=turn_id)
        except Exception:
            pass    # a meter reading never stops a reply
        if bundle.prompt_cut:
            # Said, not just done: the model reads part of the message, and the
            # person should know which part before trusting the answer.
            kept, total = bundle.prompt_cut
            turns.add_notice(turn_id, "prompt_truncated",
                             f"Your message was too long for this model, so only "
                             # Capped at 99: a cut message never reads as "100% sent".
                             f"{min(99, max(1, round(100 * kept / total)))}% of it was sent: the start "
                             f"and the end, with the middle left out.")

        if cancelled():
            turns.finish_cancelled(turn_id, "")
            self._finish(job["id"], "cancelled")
            return

        # The project's UserPromptSubmit hooks (coding/hooks.py): they may refuse the
        # message before the model sees it, or add to what the model reads with it.
        hooked = _prompt_hook(conversation_id, payload["text"])
        if hooked is not None and hooked.blocked:
            turns.fail(turn_id, "blocked_by_hook",
                       f"A hook in this project refused this message: {hooked.reason}", False)
            self._finish(job["id"], "failed", error="refused by a UserPromptSubmit hook")
            return
        if hooked is not None and hooked.context and messages:
            messages[-1] = {**messages[-1], "content": str(messages[-1].get("content") or "")
                            + "\n\n[From this project's hooks]\n" + "\n".join(hooked.context)}

        visible_total: list[str] = []
        # Each model call's own prose. The closing reply is the LAST step's,
        # not the join of all of them: a step that says "Done, X" beside a tool
        # call followed by a final step that says "Done, X" showed it twice.
        step_prose: list[str] = []
        # The same stream BEFORE the tool-block filter ran over it. Kept
        # because "nothing to show" has two causes that need different words:
        # a provider that sent no text at all, and a model that sent only
        # protocol markup. Without this they were reported as the same thing.
        raw_total: list[str] = []
        # Accumulated across every model call in the turn. A tool turn makes
        # several, and reporting only the last one would understate what the
        # turn actually cost by a factor of the number of steps.
        totals = {"input_tokens": 0, "output_tokens": 0,
                  "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
                  "prompt_tokens_total": 0,
                  "model_calls": 0, "tool_calls": 0, "model": None}
        ctx = ToolContext(job_id=job["id"], turn_id=turn_id,
                          conversation_id=conversation_id, should_cancel=cancelled)
        corrections = 0
        # Calls already made this turn, by name and exact arguments, with how
        # each one came out. A weak model repeats itself: measured on
        # qwen3.5:0.8b, the same create_workspace ran seven times (seven
        # identical documents) and the same run_python eight, until the step
        # limit ended a turn that had done its work on the first call.
        seen_calls: dict[str, dict] = {}
        read_next: dict[str, int] = {}
        failing_streak: dict[str, int] = {}
        # Writes that changed nothing, back to back. A rewrite whose arguments
        # differ only in its summary or whitespace slips past the identical-call
        # guard, yet does nothing each time (RV-032, 2026-11-24: seven in a row).
        no_change_streak = 0
        blocked_repeats = 0
        circling_told = False
        quiet_calls, next_think = 0, _THINK_AGAIN_AT
        unseen_pages: set[str] = set()          # .html files changed and not looked at since
        told_to_look = False
        listed = told_what_is_left = False      # it kept a task list this turn; it was shown what is open on it
        # Whether a tool actually acted on a window this turn, and whether an
        # unbacked "it has been done" has already been challenged once.
        acted_on_screen = False
        used_desktop = False
        changed_document = False
        made_sheet = False
        saved_memory = False
        changed_agenda = False
        changed_todos = False
        # What was done, in words for the person (a tool's `said`), for when the model doesn't say it. Only while all that
        # was done has such words: half of it said would pass for the whole.
        done_so_far: list[str] = []
        totals["done_so_far"] = done_so_far
        did_more = False
        any_tool_succeeded = False
        looked_at_agenda = False
        claim_challenged = False
        # Times in a row the model went silent, and was asked to go on. Back to none
        # with every step that runs: counted over the whole turn, two blanks an hour's
        # work apart ended a Code job at its twelfth step (2026-12-17).
        silences = 0
        # Set when a reply arrived blank: from then on the requests offer the tools
        # themselves, for the rest of the turn. Whoever lost one call loses the next.
        offer_next = False
        # Code sessions: files changed since the project's check last ran, and
        # how many times it has run by itself this turn (coding/checks.py).
        edited_since_check = False
        auto_checks = 0
        check_beaten = False            # the last time it ran it failed, and not for the first time
        broken: "tuple[str, str] | None" = None     # the script that failed when it was last run, and its error
        told_to_mend = 0
        stop_hooks = 0
        # Why the loop ended early, when it did. Decides whether the model gets
        # one last call to answer from what it has, and what the turn says
        # about it — apart from the reply, not appended to it.
        ended_early: str | None = None

        # Bound once, not per iteration: a settings change landing mid-turn
        # would otherwise move the ceiling under a loop that is already running.
        in_code = _planning_room(conversation_id) > 0
        max_steps = tools.max_tool_steps(in_code, _model_for(payload.get("model_profile")))
        # What the model writes in this reply, and in no other (privacy/mirror.py).
        own_words = OwnWords()
        hosted_prose: set[str] = set()      # what of step_prose a hosted model wrote (privacy/kept.py)

        # One ledger per turn. It holds counters and the decisions already
        # taken, never the message list — so it cannot edit what has been
        # sent even by accident.
        #
        # WHERE COMPACTION STARTS is decided here, once, from how long the
        # turn looks. `Ledger`'s default keeps the first ~1,200 tokens of tool
        # output verbatim, and the reasoning behind that is sound for a short
        # turn: at one or two steps the preamble dominates, nothing is re-sent
        # enough times to matter, and compacting would trade real detail for a
        # saving too small to measure.
        #
        # It is exactly wrong for a long one. The first result of an
        # eight-step turn is the most expensive thing in it — billed eight
        # times — and the threshold is precisely what exempts it. Measured on
        # `bench_compaction.py`'s eight-step workload, that exemption is the
        # difference between compacting two results and compacting all eight.
        #
        # So the threshold is dropped to zero when the turn is predicted long
        # enough for accumulation to be the problem, which is the decision
        # `strategy()` already encodes and nothing had been asking it for.
        turn_strategy = observations.strategy(observations.steps_for(payload["text"]))
        ledger = observations.Ledger(
            threshold=0 if turn_strategy["compact"] else observations.COMPACT_AFTER_TOKENS,
            turn=turn_id)
        _routing_log.debug("turn %s compaction: %s", turn_id, turn_strategy["why"])
        sandbox_made: list[str] = []

        def say_hidden(spans: list[dict]) -> None:
            bus.emit("privacy.hidden", {"spans": spans},
                     conversation_id=conversation_id, turn_id=turn_id)

        for step in range(max_steps + 1):
            # Each model call in a turn writes its own prose, and joining them
            # with nothing between runs one into the next. Measured live: a
            # turn whose two calls both said "12 * 12 = 144" rendered as
            # "14412 * 12 = 144". Emitted as a token as well as accumulated, so
            # the live stream and the stored message do not disagree.
            if step and visible_total and not visible_total[-1].endswith(("\n", " ")):
                visible_total.append("\n\n")
                bus.emit("token", {"text": "\n\n"},
                         conversation_id=conversation_id, turn_id=turn_id)

            # A step cut short that others followed left nothing out: one long request said twice that
            # its reply "stops partway", above an answer that was whole (2026-12-22).
            totals.pop("cut_off_why", None)
            step_scrub_map: list = []
            step_thinking: list[str] = []
            shown_before = len(visible_total)
            # The first step sends the message itself; later ones send it again.
            hears = gateway.telling_hidden(payload["text"], say_hidden) if step == 0 else nullcontext()
            with (hears, gateway.same_reply(own_words), gateway.offering(tools.schemas_in(preamble, named=in_code), forced=offer_next),
                  gateway.act_now(bool(totals.get("plans_stopped")))):
                reply, stopped = self._stream_once(job, turn_id, conversation_id,
                                                   messages, visible_total, totals,
                                                   scrub_map_out=step_scrub_map,
                                                   model_profile=payload.get("model_profile"),
                                                   thinking_out=step_thinking,
                                                   # Later steps carry tool results that
                                                   # must stay with their calls.
                                                   may_trim=step == 0)
            if stopped:
                return
            raw_total.append(reply)
            step_prose.append("".join(visible_total[shown_before:]))
            if own_words.by_host:
                hosted_prose.add(step_prose[-1])

            # A tool call about to be dispatched can rehydrate against exactly
            # what THIS step scrubbed — never a previous step's or a foreign
            # session's map. Rebuilt every step, and cleared to None when
            # nothing was scrubbed so a handler can tell "nothing to reverse"
            # apart from "reversing did nothing" instead of guessing.
            if step_scrub_map:
                by_placeholder = {e["placeholder"]: e["original"] for e in step_scrub_map}

                def _rehydrate(text: str, _map=by_placeholder) -> str:
                    if not text:
                        return text
                    for ph in sorted(_map, key=len, reverse=True):
                        if ph in text:
                            text = text.replace(ph, _map[ph])
                    return text

                ctx.rehydrate = _rehydrate
                ctx.names = tuple(e["original"] for e in step_scrub_map if e.get("label") in capitals.LABELS)
            else:
                ctx.rehydrate, ctx.names = None, ()

            plan = tools.parse_plan(reply)
            if plan:
                bus.emit("plan.proposed", {"plan": plan},
                         conversation_id=conversation_id, turn_id=turn_id)

            calls = tools.parse_calls(reply)
            # A question and an action in one reply: the action depends on the
            # answer, so only the question runs and the rest is reported back.
            ask = next((c for c in calls
                        if c["name"] == "ask_user" and not c.get("malformed")), None)
            call = ask if ask is not None else (calls[0] if calls else None)
            skipped_for_answer = ([c["name"] for c in calls if c is not ask]
                                  if ask is not None else [])
            # More calls in the same reply. Ones that only read run in this same
            # step, after the first (`_batch`); anything else waits, and the
            # model is told so. They used to be dropped without a word.
            batch, not_run = (_batch(call, calls, edits=len(calls) > 1 and _edits_go_together(conversation_id))
                              if ask is None else ([], []))
            if call is None and step_thinking:
                # gpt-oss on Groq ends its REASONING with the tool block and then
                # replies "Your mom's birthday has been saved." with nothing run.
                # The call it meant is that block; the reply came before it ran.
                found = tools.call_in_reasoning("".join(step_thinking))
                if found is not None:
                    call, reply = found
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    _routing_log.info("turn %s: tool call %s taken from the model's reasoning",
                                      turn_id, call["name"])
            if call is not None:
                # A call with no markup of its own (bare JSON, `name(k=v)`)
                # cannot be held back while it streams, so it comes out of the
                # step's shown text once it is known to be a call.
                shown = "".join(visible_total[shown_before:])
                cleaned = tools.without_empty_fence(native_calls.strip(shown))
                if cleaned != shown:
                    _take_back(visible_total, shown_before, conversation_id, turn_id, keep=cleaned.rstrip())
            if (call is None and not claim_challenged and step < max_steps
                    and (_ORPHAN_PARAMS_RE.fullmatch(reply.strip()) or _broken_call_markup(reply))):
                # Measured 2026-11-24 (EV-005, Haiku via the Claude Code bridge):
                # the whole reply was `<parameter name="path">…</parameter>`, the
                # inside of a call whose wrapper never arrived. No parser can
                # tell which tool it meant, and it reached the user as the
                # answer. Held back, and the model is told once how to send it.
                claim_challenged = True
                _take_back(visible_total, shown_before, conversation_id, turn_id)
                step_prose.pop()
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content":
                                 "[tool error] Your reply was only tags, not a tool call this app can run, "
                                 'so nothing ran. Send the whole call exactly like this: <tool name="TOOL_NAME">'
                                 '{"argument": "value"}</tool>, or answer in plain text.'
                                 + "\n\nThe request is still: " + payload["text"]})
                _routing_log.info("turn %s replied with call-like tags only; asked again", turn_id)
                continue
            # Nothing arrived though the model wrote something: it thought, or was
            # charged for words. Measured 2026-12-17, DeepSeek Flash through
            # OpenRouter: 7 of 20 replies, from suppliers that take the model's
            # own tool markup out and send nothing in its place. Asked once more.
            lost = (not totals["tool_calls"] and not silences and not totals.get("refused")
                    and bool("".join(step_thinking).strip() or totals.get("output_tokens")))
            overthought = totals.pop("overthought", False)
            runaway = totals.pop("runaway", 0)
            if (call is None and (totals["tool_calls"] or lost or overthought or runaway) and silences < _MAX_SILENCES
                    and step < max_steps
                    and not _strip_breadcrumbs("".join(visible_total[shown_before:])).strip()):
                # Measured 2026-12-17 (a Downloads tidy through Jev Router): four
                # tools ran, the model thought "let me read the result", and its
                # reply was two line breaks. The turn failed, and Retry would have
                # started the whole job again. Its thought is given back, because
                # no provider sends one model's reasoning on to the next.
                silences += 1
                offer_next = offer_next or not overthought
                _take_back(visible_total, shown_before, conversation_id, turn_id)
                step_prose.pop()
                thought = "".join(step_thinking).strip()[-(4000 if overthought else 400):]
                messages.append({"role": "assistant", "content": reply.strip() or "(no reply)",
                                 **(gateway.own_thinking("".join(step_thinking)) if overthought else {})})
                if runaway:
                    messages.append({"role": "user", "content":
                                     f"[check] You were stopped: your last tool call had grown to {runaway:,} characters and was "
                                     "not coming to an end, so it did not run and nothing in it was kept. Do it again, short: "
                                     "a few cases, not every one, and a long file in parts."
                                     + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.warning("turn %s: a tool call ran away at %d characters; told to be short", turn_id, runaway)
                    continue
                if overthought:
                    totals["plans_stopped"] = True
                    messages.append({"role": "user", "content":
                                     "[check] You were stopped: you planned for a long time and nothing was saved, "
                                     "because only what a tool writes is kept. Act now. Make the next tool call, for "
                                     "one file or one step, with at most a few lines of thought before it. "
                                     f'The end of your planning: "{thought}"' + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.warning("turn %s planned without acting; told to act (%d)", turn_id, silences)
                    continue
                messages.append({"role": "user", "content":
                                 ("[check] Your last reply was a tool call that broke off before its end, so nothing "
                                  "ran. Send it again, whole. For a long file, write the first part and add the rest "
                                  "with further calls. " if _UNFINISHED_CALL.search(reply) else
                                  "[check] Your last reply was empty, with no tool call, so nothing happened. ")
                                 + (f'You were thinking: "{thought}" ' if thought else "")
                                 + ("The steps above did run: do not repeat them. Go on from there: send the "
                                    "next tool call, or, if the work is finished, tell the user what was done "
                                    "and what was not." if not lost else
                                    'To use a tool, call it, or write it as text in your reply, exactly like this: '
                                    '<tool name="TOOL_NAME">{"argument": "value"}</tool>. Otherwise answer now.')
                                 + "\n\nThe request is still: " + payload["text"]})
                _routing_log.info("turn %s went silent after %d tool call(s); asked to go on (%d)",
                                  turn_id, totals["tool_calls"], silences)
                continue
            if call is None and totals["tool_calls"] and _NOTE_TO_MODEL.search(reply):
                # The app's own note to the model, sent back as the answer. What was done is known, so it is said as it is.
                _routing_log.info("turn %s: the model repeated the tool's note as its reply", turn_id)
                if done_so_far:
                    own = "\n\n".join(done_so_far)
                    _take_back(visible_total, shown_before, conversation_id, turn_id, keep=own)
                    hosted_prose.discard(step_prose[-1])
                    step_prose[-1] = reply = own
                elif not claim_challenged and step < max_steps:
                    claim_challenged = True
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    step_prose.pop()
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content":
                                     "[check] Your reply repeated the app's note to you, which the user must not see, and "
                                     "they did not see it. Answer them in your own words, from what the note says."
                                     + "\n\nThe request is still: " + payload["text"]})
                    continue
            if call is None and broken and told_to_mend < _MEND_TIMES and step < max_steps and _gives_up(broken[0], reply):
                # Measured 2026-12-31 (GPT-5.4 mini): of ten presentations asked for, six ended without a file, on "the script failed because
                # `pptx` was never defined. I'll fix the code and rerun it." It knew what to do, and a reply with no call ends the turn.
                told_to_mend += 1
                _take_back(visible_total, shown_before, conversation_id, turn_id)
                step_prose.pop()
                messages.append({"role": "assistant", "content": reply})
                messages.append({"role": "user", "content":
                                 f"[check] The last thing you ran failed{f' ({broken[1]})' if broken[1] else ''}, so what was asked for isn't there, and a "
                                 "reply with no tool call ends the turn. Put the script right and run it again now. Only if it can't be done here, "
                                 "tell the user plainly that it wasn't, without saying you will. The user did not see your reply above, so do not "
                                 "refer to it." + "\n\nThe request is still: " + payload["text"]})
                _routing_log.info("turn %s was ending on a script that failed; sent back (%d)", turn_id, told_to_mend)
                continue
            if call is None:
                claim = (None if claim_challenged or step >= max_steps
                         else _unbacked_claim(reply, conversation_id,
                                              acted_on_screen=acted_on_screen,
                                              used_desktop=used_desktop,
                                              changed_document=changed_document,
                                              saved_memory=saved_memory,
                                              any_tool_succeeded=any_tool_succeeded,
                                              changed_agenda=changed_agenda,
                                              changed_todos=changed_todos or incognito))
                if claim:
                    # Measured on qwen2.5:7b: "The Harness Player app has been
                    # paused." — nothing called, the player still playing. The
                    # claim is taken back out of the reply (the app shows the
                    # final text, not the stream) and the model is told, once,
                    # to do it or to say plainly that it was not done.
                    claim_challenged = True
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    step_prose.pop()
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content":
                                     f'[check] You said "{claim}", but no tool did that '
                                     "in this turn, so it did not happen. Do it now with a tool "
                                     "call, or tell the user plainly that it was not done. The user did not "
                                     "see your reply above, so do not refer to it."
                                     + _how_on_the_list(claim)
                                     + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.info("turn %s claimed %r with no tool behind it; challenged",
                                      turn_id, claim)
                    continue
                unseen = (None if claim_challenged or step >= max_steps or looked_at_agenda or incognito
                          else _first_match(_NOT_ON_CALENDAR, reply))
                if unseen:
                    claim_challenged = True
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    step_prose.pop()
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content":
                                     f'[check] You said "{unseen}", but you did not look in this turn. Look with '
                                     "calendar_events (a query finds one by its name, in the past month and the coming year), "
                                     "then do what was asked. The user did not see your reply above, so do not refer to it."
                                     + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.info("turn %s said %r without looking; sent to look", turn_id, unseen)
                    continue
                unmet = (None if claim_challenged or step >= max_steps
                         else _unmet_request(wordless.own_words(payload["text"]), reply, incognito=incognito,
                                             saved_memory=saved_memory, changed_agenda=changed_agenda,
                                             changed_document=changed_document, made_file=bool(sandbox_made),
                                             made_sheet=made_sheet, changed_todos=changed_todos, in_code=in_code))
                if unmet:
                    claim_challenged = True
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content": (
                        "[check] The user asked for a file of data, and none was made in this turn. Make it "
                        "now with artifact_create, kind \"sheet\", with the rows themselves in it (not a page "
                        "that generates them): the user edits it beside the chat and downloads it as .xlsx "
                        "or .csv from its menu. Or tell the user plainly that it was not done."
                        if unmet == "artifact_create" else
                        f"[check] This reads like something to keep or do, and `{unmet}` does it, but no "
                        "tool was called in this turn, so nothing has happened. You decide: if they want it, call "
                        "that or whichever tool suits better; if something is missing, ask; if they meant "
                        "nothing of the kind, just answer them.")
                                     + " The user did not see your reply above, so do not refer to it."
                                     + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.info("turn %s asked for %s and got no tool call; challenged", turn_id, unmet)
                    continue
                promise = (None if claim_challenged or step >= max_steps
                           else _promised_next(reply)
                           or (None if changed_agenda or changed_todos or incognito else _promised_to_keep(reply)))
                if promise:
                    # Measured 2026-11-24 (ST-022, ST-033, ST-034, Haiku via the
                    # Claude Code bridge): "Next I'll make the backup folder and
                    # copy the files", then the turn ended and nothing was
                    # copied. A reply with no call ends the turn, so the work it
                    # announces never happens. The model is told so, once.
                    claim_challenged = True
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    step_prose.pop()
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content":
                                     f'[check] Your reply ends by announcing more work ("{promise}"), but a '
                                     "reply with no tool call ends the turn, so that work would never happen. "
                                     "Do it now with a tool call. If it cannot be done, or isn't settled enough to "
                                     "do, which you decide, tell the user plainly what was done and what was not, "
                                     "without saying you will. The user did not see your reply above, "
                                     "so do not refer to it."
                                     + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.info("turn %s ended on a promise %r; challenged", turn_id, promise)
                    continue
                left = _left_on_the_list(conversation_id) if listed and not told_what_is_left and step < max_steps else []
                if left:
                    told_what_is_left = True
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    step_prose.pop()
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content": _code_todo().at_the_end(left)
                                     + " The user did not see your reply above, so do not refer to it."
                                     + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.info("turn %s was ending with %d open on its list", turn_id, len(left))
                    continue
                if unseen_pages and not told_to_look and step < max_steps and _can_look():
                    told_to_look = True
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    step_prose.pop()
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content":
                                     f"[check] You changed {', '.join(sorted(unseen_pages)[:3])} and have not looked at it since. Open it "
                                     "with code_browser (its path is enough), look at the pictures as the person will, and put right "
                                     "what is broken, cramped, empty or dull. Then finish. The user did not see your reply above, so "
                                     "do not refer to it." + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.info("turn %s: a page was changed and not looked at", turn_id)
                    continue
                failed_check = (None if not edited_since_check or step >= max_steps
                                else _project_check(ctx, auto_checks))
                if edited_since_check and auto_checks < _code_checks().MAX_AUTO:
                    check_beaten = failed_check is not None and auto_checks > 0
                edited_since_check = False
                if failed_check is not None:
                    # The project's own check (Aider's lint-and-fix loop, Claude
                    # Code's stop hook): it failed after this turn's changes, so
                    # the turn goes on with the output, twice to fix it and a
                    # third time only to say plainly what still fails.
                    auto_checks += 1
                    gateway.think_harder()
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    step_prose.pop()
                    messages.append({"role": "assistant", "content": reply})
                    last = auto_checks >= _code_checks().MAX_AUTO
                    messages.append({"role": "user", "content":
                                     f"[check] The project's check (`{failed_check['command']}`) fails after "
                                     "your changes:\n\n" + failed_check["output"] + "\n\n"
                                     + ("Do not try again: tell the user plainly what still fails and why. "
                                        if last else
                                        "Fix what your changes broke, then finish. If the failure was there "
                                        "before your changes and is not yours to fix, say so instead. ")
                                     + "The user did not see your reply above, so do not refer to it."
                                     + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.info("turn %s: project check failed (%d)", turn_id, auto_checks)
                    continue
                # Stop hooks (coding/hooks.py): the project's own last word before
                # the model finishes. A blocking one sends the model back, twice
                # at most, so a hook that never passes cannot hold a turn forever.
                stopped = _stop_hook(ctx, stop_hooks > 0, reply) if stop_hooks < 2 and step < max_steps else None
                if stopped:
                    stop_hooks += 1
                    _take_back(visible_total, shown_before, conversation_id, turn_id)
                    step_prose.pop()
                    messages.append({"role": "assistant", "content": reply})
                    messages.append({"role": "user", "content":
                                     "[hook] A stop hook in this project says you are not finished:\n\n"
                                     + stopped + "\n\nDo what it says, then finish. "
                                     "The user did not see your reply above, so do not refer to it."
                                     + "\n\nThe request is still: " + payload["text"]})
                    _routing_log.info("turn %s: stop hook sent the model back (%d)", turn_id, stop_hooks)
                    continue
                break

            if step == max_steps:
                # A model that keeps calling tools is looping, not working.
                ended_early = "step_limit"
                break

            if call.get("malformed"):
                # One structured correction, then it is treated as prose. The
                # comment said that; the code did not — it `continue`d every
                # time, so a model that kept making the same escaping mistake
                # burned all eight steps and produced nothing but the stop
                # message. Measured: three document tasks in a row, ~90s each,
                # zero executions.
                corrections += 1
                if corrections > 1:
                    ended_early = "unreadable_call"
                    break
                messages.append({"role": "assistant", "content": reply})
                # Two things had to change here, and the second matters more.
                #
                # The advice now fits the tool — see `correction_for`. The old
                # text told every tool to drop its JSON, which is the right fix
                # for run_python and impossible for create_workspace.
                #
                # And the correction re-states what was actually asked. This
                # channel carries tool results too, so it is the `user` role by
                # convention, and a model reading "Your tool block was
                # malformed" in that slot answers the PERSON it thinks said it:
                # measured, "I see you're trying to call a tool but the JSON
                # formatting failed… I notice you haven't actually asked me to
                # do anything yet" — the request had scrolled out of the last
                # user position and the model genuinely no longer knew what it
                # was doing. Prefixing "[tool error]" marks it as machinery,
                # and repeating the request puts the goal back where the model
                # looks for it.
                messages.append({"role": "user", "content":
                                 tools.correction_for(call["name"], call["malformed"])
                                 + f'\n\nThe request is still: {payload["text"]}'})
                continue

            if call["name"] == "read_file" and isinstance(call.get("arguments"), dict):
                # Measured 2026-11-24 (ST-018, RG-046): after "NOT READ YET: lines
                # 401-803 … start_line 401", the model sent the first read again,
                # word for word, was told it already ran, and told the user the
                # rest "returned a cached result". A file read already shown means
                # "go on": the next unread part is what it is asking for.
                args = call["arguments"]
                resume = read_next.get(str(args.get("path") or ""))
                try:
                    asked = int(args.get("start_line") or 1)
                except (TypeError, ValueError):
                    asked = 1
                if resume and asked < resume:
                    call = {**call, "arguments": {**args, "start_line": resume}}
            key = _call_key(call)
            earlier = seen_calls.get(key)
            answered: list[tuple[dict, str]] = []           # calls of this reply that need no running
            if in_code and earlier is not None and _repeat_is_pointless(call["name"], earlier):
                # An edit sent again together with the command that checks it: the edit is passed over and
                # the command runs. Measured 2026-12-22: both were refused, twice, and the request ended
                # with the work half done.
                fresh = [c for c in calls if c is not call and not c.get("malformed") and not (
                    _call_key(c) in seen_calls and _repeat_is_pointless(c["name"], seen_calls[_call_key(c)]))]
                if fresh:
                    answered = [(c, _repeat_note(c["name"], seen_calls[_call_key(c)])) for c in calls
                                if not c.get("malformed") and c not in fresh and _call_key(c) in seen_calls]
                    call = fresh[0]
                    batch, not_run = _batch(call, fresh, edits=len(fresh) > 1 and _edits_go_together(conversation_id))
                    key = _call_key(call)
                    earlier = seen_calls.get(key)
            if earlier is not None and _repeat_is_pointless(call["name"], earlier):
                # Not run again: it would fail the same way, or do the same
                # thing twice. The model is told so, with the result it
                # already has, instead of a second identical side effect.
                blocked_repeats += 1
                if blocked_repeats > (3 if in_code else 1):
                    ended_early = "repeating"
                    break
                note = _repeat_note(call["name"], earlier) + f'\n\nThe request is still: {payload["text"]}'
                as_call, as_answer = gateway.step_record([(call, note)])
                messages.append({"role": "assistant", "content": reply, **gateway.own_thinking("".join(step_thinking)), **as_call})
                messages.append({"role": "user", "content": note, **as_answer})
                continue

            turns.set_status(turn_id, "tool_running")
            totals["tool_calls"] += 1
            silences = 0
            # The web lookups after this one set off now too; each is picked up in its turn below.
            ctx.ahead = None if in_code else ahead.start([c for c in batch if _call_key(c) != key], ctx)
            result = tools.execute(call["name"], call["arguments"], ctx)
            if skipped_for_answer:
                result = dict(result)
                result["output"] = ((result.get("output") or "") + "\n\nskipped: "
                                    + ", ".join(skipped_for_answer)
                                    + " - depends on the user's answer, call again after it").strip()
            if isinstance(result.get("usage"), dict) and totals is not None:
                # What helper agents spent inside this tool (coding/agents.py), counted
                # with the turn's own: they were model calls too, and Usage left them out.
                for field in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                              "cache_read_input_tokens", "model_calls"):
                    totals[field] = totals.get(field, 0) + int(result["usage"].get(field) or 0)
                totals["prompt_tokens_total"] = totals.get("prompt_tokens_total", 0) + sum(
                    int(result["usage"].get(f) or 0) for f in ("input_tokens", "cache_creation_input_tokens",
                                                              "cache_read_input_tokens"))
                if result["usage"].get("cost_usd") is not None:
                    totals["cost_usd"] = (totals.get("cost_usd") or 0.0) + float(result["usage"]["cost_usd"])
                totals["helper_calls"] = totals.get("helper_calls", 0) + int(result["usage"].get("model_calls") or 0)
            fingerprint = _result_fingerprint(result, earlier)
            streak = (earlier.get("streak", 1) + 1
                      if earlier is not None and earlier.get("hash") == fingerprint else 1)
            if call["name"] in _DESKTOP_TOOLS:
                used_desktop = True
            if call["name"] in _SCREEN_ACTIONS and result.get("status", "success") == "success":
                acted_on_screen = True
            if call["name"] in _DOCUMENT_ACTIONS and result.get("status", "success") == "success":
                changed_document = True
                args_made = call.get("arguments")
                if (call["name"] == "artifact_create" and isinstance(args_made, dict)
                        and str(args_made.get("kind") or "").lower() == "sheet"):
                    made_sheet = True
            if result.get("status", "success") == "success":
                any_tool_succeeded = True
                if result.get("said") and not did_more:
                    done_so_far.append(result["said"])
                elif not result.get("said") and get_tool(call["name"]) is not None and get_tool(call["name"]).persistent:
                    did_more = True
                    done_so_far.clear()
                if call["name"] in _MEMORY_ACTIONS:
                    saved_memory = True
                if call["name"] in _AGENDA_ACTIONS:
                    changed_agenda = True
                if call["name"].startswith("calendar_"):
                    looked_at_agenda = True
                if call["name"] == "todo" and result.get("todos"):       # looking at the list changes nothing on it
                    changed_todos = True
            seen_calls[key] = {"status": result.get("status", "success"), "code": result.get("code"),
                               "summary": result.get("summary", ""),
                               "hash": fingerprint, "streak": streak}
            if call["name"] == "read_file" and isinstance(call.get("arguments"), dict):
                unread = _NOT_READ_YET.search(result.get("output") or "")
                path_arg = str(call["arguments"].get("path") or "")
                if unread:
                    # The first line not shown yet: a re-read that starts before
                    # it is moved on to it.
                    read_next[path_arg] = int(unread.group(1))
                else:
                    read_next.pop(path_arg, None)
            circling = ""
            if call["name"] in _OBSERVING and streak >= _REPEAT_END_AT:
                # The same read, with the same answer, five times over: the
                # model is circling, not looking.
                if not in_code or circling_told:
                    ended_early = "repeating"
                    break
                # In Code it is told first, once. Measured 2026-12-22: the model listed the
                # project five times with no path, thinking "I need to pass path", and a large
                # task ended after nine seconds.
                circling_told = True
                seen_calls[key]["streak"] = 1
                circling = _circling_note(call["name"], call.get("arguments"), streak)
            # The same tool failing again and again with DIFFERENT arguments
            # slips past the identical-call guard above. Measured 2026-11-21:
            # list_folder refused 19 times in a row ("outside the folders I can
            # read"), each on a new path, until the step limit.
            if result.get("code") == auto_later.CODE:
                pass                                        # it didn't run, so it didn't fail either
            elif result.get("status") == "error":
                failing_streak[call["name"]] = failing_streak.get(call["name"], 0) + 1
            else:
                failing_streak.pop(call["name"], None)
            if failing_streak.get(call["name"], 0) >= _FAIL_END_AT:
                ended_early = "repeating"
                break
            if in_code and earlier is None and result.get("status", "success") == "success":
                corrections = blocked_repeats = 0
            elif earlier is None and result.get("status", "success") == "success":
                # Chat too: a new call that worked is progress, so two repeats an
                # hour apart aren't a loop. Measured 2026-12-21: a 60-second video
                # (skill, fonts, a 30,000-character renderer, a test render, a fix)
                # was ended as "repeating" twice, each time after one stray repeat
                # early on and one late, with the MP4 not yet made.
                blocked_repeats = 0
            if (call["name"] in _WRITE_TOOLS and result.get("status", "success") == "success"
                    and result.get("summary") != "no changes"):
                # The script changed, so running it again is not a repeat: it is the only way
                # the change gets into the file. Measured 2026-12-22 on 10 decks: every one
                # was edited, told "run it again now", and then refused with "it would come
                # out the same". Three were handed over without their last change; the others
                # only got round it, one by saving the script again under a new name.
                for seen in [k for k in seen_calls if k.startswith("run_workspace_script:")]:
                    del seen_calls[seen]
            if call["name"] in _WRITE_TOOLS and result.get("summary") == "no changes":
                no_change_streak += 1
            elif call["name"] in _WRITE_TOOLS:
                no_change_streak = 0
            if no_change_streak >= _NO_CHANGE_END_AT:
                ended_early = "repeating"
                break
            if (call["name"] in ("code_edit", "code_write")
                    and result.get("status", "success") == "success"
                    and result.get("summary") != "no changes"):
                edited_since_check = True
                # A file changed, so the job moved on: what is counted to catch a model
                # going in circles starts again. Six builds that fail with a fix between
                # each, or two slips an hour apart, are work.
                failing_streak.clear()
                for seen in seen_calls.values():
                    seen["streak"] = 0
            elif call["name"] == "code_check":
                edited_since_check = False      # it just ran; the model saw how it went
            if call["name"] in _CODE_TOOLS or call["name"] == "run_workspace_script":
                broken = (call["name"], tools.error_line(str(result.get("output") or ""))) if result.get("status") == "error" else None
            if call["name"] in _CODE_TOOLS:
                sandbox_made += (result.get("changes") or {}).get("created") or []

            if cancelled():
                turns.finish_cancelled(turn_id, "".join(visible_total))
                self._finish(job["id"], "cancelled")
                return

            # `focus="desktop"` (tools/registry.py) only ever helps a turn
            # that OPENS a session on ITS OWN LATER STEPS — `preamble` above
            # was built before the loop started, when no session was live yet,
            # so a single-turn "find the window and act on it" request never
            # benefited from it: measured, 0/2 real-protocol trials completed
            # the task with the full 33-tool catalogue stuck for the whole
            # turn, 2/2 completed it once the catalogue was pre-narrowed
            # (.primnox/construction/open-questions.md, 2026-09-13/14). This
            # closes that gap by rebuilding the tool preamble right after
            # `control_window`/`end_control` change what `_focus()` would
            # return, and splicing it into the system message already in
            # `messages[0]` — a targeted string replace, not a rebuild of
            # `context.build()`'s whole bundle, since only the tool-preamble
            # slice of that system text can change here.
            #
            # Costs the KV/provider prompt cache one prefix invalidation for
            # the rest of this turn (the note above this block explains why
            # that cache is normally protected) — accepted deliberately: a
            # desktop turn is multi-step by nature, so paying one cache miss
            # to shrink every remaining step is the same trade the original
            # `focus="desktop"` narrowing already makes across turns, applied
            # within one.
            if call["name"] in ("control_window", "end_control") and result.get("status") == "success":
                new_preamble = "\n\n".join(
                    [tools.system_prompt(incognito=incognito, conversation_id=conversation_id,
                                         user_text=payload["text"], budget=window)]
                    + [s.body for s in chosen_skills]
                    + focus_note)
                if new_preamble != preamble:
                    messages[0]["content"] = _splice_preamble(messages[0]["content"], preamble, new_preamble)
                    preamble = new_preamble

            # An unchanged read goes back as a stub: the model already holds the
            # full text and refs from the earlier copy, and resending a
            # window's whole tree is what made the loop expensive.
            sent = result
            if call["name"] == "read_window" and streak >= 2:
                sent = dict(result)
                sent["output"] = _UNCHANGED_STUB
            sent_text = tools.format_result(sent, reading=call["name"] in READING_TOOLS,
                                            request=payload["text"])
            if call["name"] in _OBSERVING and streak >= _REPEAT_NOTE_AT:
                sent_text += "\n\n" + _UNCHANGED_NOTE
            if failing_streak.get(call["name"], 0) >= _FAIL_NOTE_AT:
                sent_text += (f"\n\n{call['name']} has now failed {failing_streak[call['name']]} "
                              "times in a row. Trying more variations will not help: answer "
                              "the user with what failed and why, or use a different tool.")
            extra_texts: list[str] = []
            exchange = [(call, "")]
            extra_results: list[dict] = []
            in_this_reply = {key}
            why_not = ("Only calls that just read run together; one that changes something runs alone. "
                       "Send it again on its own.")
            if batch and call["name"] in _EDITS and result.get("status", "success") != "success":
                not_run, batch = [c["name"] for c in batch] + not_run, []
                why_not = "The edit before them failed. Put that right first, then send them again."
            for n, extra in enumerate(batch):
                # Reads asked for together, run in this step: Claude Code reads five
                # files at once, and here each was its own round trip that re-sent
                # the whole conversation (an 84-slide deck took 30 of them).
                if cancelled():
                    break
                # The same read twice in one reply runs once. One made in an earlier
                # step runs again: re-reading a file after editing it is the work.
                extra_key = _call_key(extra)
                if extra_key in in_this_reply:
                    continue
                in_this_reply.add(extra_key)
                totals["tool_calls"] += 1
                extra_result = tools.execute(extra["name"], extra["arguments"], ctx)
                seen_calls[extra_key] = {"status": extra_result.get("status", "success"), "code": extra_result.get("code"),
                                         "summary": extra_result.get("summary", ""),
                                         "hash": _result_fingerprint(extra_result, None), "streak": 1}
                if extra_result.get("status", "success") == "success":
                    any_tool_succeeded = True
                    changed_agenda = changed_agenda or extra["name"] in _AGENDA_ACTIONS
                    changed_todos = changed_todos or (extra["name"] == "todo" and bool(extra_result.get("todos")))
                    if extra_result.get("said") and not did_more:
                        done_so_far.append(extra_result["said"])
                if extra["name"] in _EDITS and extra_result.get("status", "success") == "success":
                    edited_since_check = True
                elif extra["name"] == "code_check":
                    edited_since_check = False
                if extra["name"] == "read_file" and isinstance(extra.get("arguments"), dict):
                    unread = _NOT_READ_YET.search(extra_result.get("output") or "")
                    if unread:
                        read_next[str(extra["arguments"].get("path") or "")] = int(unread.group(1))
                extra_texts.append(ledger.record(
                    tools.format_result(extra_result, reading=extra["name"] in READING_TOOLS,
                                        request=payload["text"]),
                    extra_result, whole=_sent_whole(extra["name"])))
                exchange.append((extra, extra_texts[-1]))
                extra_results.append(extra_result)
                if extra["name"] in _EDITS and extra_result.get("status", "success") != "success" and batch[n + 1:]:
                    not_run = [c["name"] for c in batch[n + 1:]] + not_run
                    why_not = "The edit before them failed. Put that right first, then send them again."
                    break
            if ctx.ahead:
                ctx.ahead.close()
                ctx.ahead = None
            if not_run:
                sent_text += "\n\nNot run: " + ", ".join(not_run) + ". " + why_not
            # What the user typed while this step ran (steering.py). After the
            # result, so the model reads what happened and then the correction.
            notes = steering.take(turn_id)
            for note in notes:
                told.noted(turn_id, note["text"])
                bus.emit("turn.note", {"note_id": note["id"], "text": note["text"],
                                       "status": "delivered"},
                         conversation_id=conversation_id, turn_id=turn_id)
            if in_code:
                for c, r in ((call, result), *zip([c for c, _ in exchange[1:]], extra_results)):
                    if r.get("status", "success") == "success":
                        if c["name"] == "code_plan":
                            listed = True
                        if c["name"] == "code_browser":
                            unseen_pages.clear()
                        elif c["name"] in _EDITS and re.search(r"\.html?$", str((c.get("arguments") or {}).get("path") or ""), re.I):
                            unseen_pages.add(str(c["arguments"]["path"]))
                if any(c["name"] in _EDITS and (seen_calls.get(_call_key(c)) or {}).get("status") == "success"
                       for c, _ in exchange):
                    quiet_calls, next_think = 0, _THINK_AGAIN_AT
                    totals.pop("plans_stopped", None)       # it acted: the next hard part may be thought about
                else:
                    quiet_calls += len(exchange)
                if quiet_calls >= next_think:
                    next_think = quiet_calls + _THINK_AGAIN_AT
                    circling += _THINK_AGAIN.format(n=quiet_calls) + (_ASK_OTHERS if quiet_calls >= 2 * _THINK_AGAIN_AT else "")
            # The ledger decides ONCE, here, whether this result is sent whole
            # or as a compact observation, and the decision is never revisited.
            #
            # That constraint is the design. Both the local KV cache and a
            # provider's cache key on an exact prefix, so going back to shrink
            # an earlier result would invalidate everything after it — paying a
            # cache write every step to collect no reads, which costs more than
            # the compaction saves. Deciding at append time is what lets the
            # two coexist.
            #
            # Measured: a turn costs 350, 848, 2,283 and 7,032 billed tokens at
            # one, two, four and eight steps. The excess over linear is
            # entirely earlier results being re-sent, and this is what stops
            # that growing.
            # A note goes after the ledger's decision, never into it: a result
            # compacted to a stub would have taken the user's words with it.
            first = ledger.record(sent_text, sent, whole=_sent_whole(call["name"]))
            typed = steering.wrap(notes) if notes else ""
            exchange[0] = (call, first)
            ran = [c for c, _ in exchange]
            exchange = answered + exchange + [(c, f"Not run. {why_not}") for c in calls
                                              if not c.get("malformed") and c not in ran and c not in [a for a, _ in answered]]
            as_call, as_answer = gateway.step_record(
                [*exchange[:-1], (exchange[-1][0], exchange[-1][1] + circling)], typed)
            messages.append({"role": "assistant", "content": reply, **gateway.own_thinking("".join(step_thinking)), **as_call})
            seen = [p for r in (result, *extra_results) for p in r.get("pictures") or []]
            pictured = _pictures(seen)
            if pictured:
                # Two looks are kept: with every one, each step would upload megabytes again.
                for old in [m for m in messages if m.get("images") and m.get("pictured")][:-1]:
                    old.pop("images")
            messages.append({
                "role": "user",
                "content": "".join(note + "\n\n" for _, note in answered) + first
                           + "".join("\n\n" + t for t in extra_texts) + circling + typed,
                **as_answer, **pictured,
            })

        if ended_early in ("step_limit", "repeating") and not cancelled():
            # One more call, with tools off the table, so the turn ends with
            # an answer built from what the steps found rather than with no
            # answer at all. Any tool call in it is ignored — the stream filter
            # already keeps its markup off the screen.
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": _WRAP_UP.format(request=payload["text"])})
            if visible_total and not visible_total[-1].endswith(("\n", " ")):
                visible_total.append("\n\n")
                bus.emit("token", {"text": "\n\n"},
                         conversation_id=conversation_id, turn_id=turn_id)
            shown_before_wrap = len(visible_total)
            with gateway.same_reply(own_words):
                reply, stopped = self._stream_once(job, turn_id, conversation_id,
                                                   messages, visible_total, totals,
                                                   model_profile=payload.get("model_profile"))
            if stopped:
                return
            raw_total.append(reply)
            step_prose.append("".join(visible_total[shown_before_wrap:]))
            if own_words.by_host:
                hosted_prose.add(step_prose[-1])

        if ledger.compacted:
            _routing_log.debug("turn %s compacted %s (%d stored but sent whole)",
                               turn_id, ", ".join(ledger.compacted),
                               ledger.stored_but_sent_whole)

        final = _final_reply(step_prose) or "\n\n".join(done_so_far)
        if not final and ended_early:
            message = {
                "step_limit": f"Stopped after {max_steps} tool steps without an answer. "
                              "The model kept calling tools instead of replying — try "
                              "again, or ask for less in one message.",
                "repeating": "Stopped because the model kept repeating the same tool "
                             "call. Nothing more was run — try again, or rephrase.",
                "unreadable_call": "The model's tool call couldn't be read, twice, so "
                                   "nothing was run. Try again, or use a stronger model "
                                   "for this.",
            }[ended_early]
            turns.fail(turn_id, ended_early, message, retryable=True)
            self._finish(job["id"], "failed", error=ended_early)
            return
        if not final:
            # A turn that completes with nothing to show is not a success. A
            # failure with a reason and a Retry beats a blank reply (§10.1) —
            # but the reason has to be one we actually checked.
            #
            # This used to say "unfinished tool call" unconditionally. That is
            # only ONE of the two ways a turn arrives here, and it is not the
            # common one: when every provider is rate-limited or cooling down,
            # the gateway's failover ends on a clean StopIteration (an empty
            # 200, `status=ok empty=True`), no exception reaches `_classify`,
            # and the user was told their model had emitted malformed markup.
            # Measured against a live gateway returning HTTP 429 "all
            # credentials are cooling down" — five turns in a row, every one of
            # them blaming the model for a quota problem. That sends somebody
            # debugging a tool-call bug that does not exist.
            #
            # So the two cases are told apart by whether ANY raw text arrived.
            # The tool-block wording is kept for the case it was written for —
            # markup came through and the filter correctly withheld all of it
            # (measured on qwen2.5:7b, 2 of 8 turns).
            if silences and totals["tool_calls"]:
                ran = totals["tool_calls"]
                message = (f"The model stopped partway, after {ran} {'step' if ran == 1 else 'steps'}, "
                           "and stayed silent when asked to go on. What it did so far is shown above. "
                           "Ask it to continue, or pick a stronger model for this.")
                reason = "silent after tools"
            elif totals.get("looped"):
                message = ("The model got stuck repeating the same thought, so Primnox stopped it. "
                           "Try again, or pick another model.")
                reason = "looped in its thinking"
            elif "".join(raw_total).strip():
                message = ("The model replied with an unfinished tool call and no "
                           "text. Nothing was lost — try again.")
                reason = "markup only, no prose"
            elif _served_locally():
                # A model on this machine has no rate limit to blame. What
                # actually empties a local reply is a prompt longer than the
                # context it was loaded with, or a model too small to answer.
                message = ("The model on this computer sent no text back. The "
                           "conversation may be too long for the context it is "
                           "loaded with, or the model may be too small for this "
                           "request — try again, start a new chat, or pick a larger "
                           "model. Nothing was lost.")
                reason = "local model returned zero tokens"
            elif _via_gateway():
                # A gateway out of providers answers with an EMPTY 200 on a stream
                # (the 503 and its reason only come back without streaming).
                message = ("The gateway accepted the request, but nothing behind it "
                           "answered. What it connects to may be out of quota or "
                           "signed out: check it there, or pick another model. "
                           "Nothing was lost.")
                reason = "gateway returned zero tokens"
            else:
                message = ("The provider accepted the request and sent no text back. "
                           "That is usually a rate limit or a model that is "
                           "temporarily unavailable — check Settings if it repeats. "
                           "Nothing was lost — try again.")
                reason = "provider returned zero tokens"
            # Logged, because it was not. A turn could fail on every attempt
            # with the server log showing nothing but a 200 on POST /turns,
            # which makes the one failure worth investigating invisible.
            _routing_log.warning("turn %s produced no visible text (%s) after "
                                 "%d model call(s) via %s",
                                 turn_id, reason, totals.get("model_calls", 0),
                                 totals.get("model") or "unknown model")
            if "".join(raw_total).strip():
                # Which markup it was is the whole diagnosis, and nothing else
                # records it: the filter withheld every character from the
                # stream. The ends only, kept in this machine's log, so the
                # opener and how it stopped show without the whole reply.
                raw = "".join(raw_total)
                _routing_log.warning("turn %s withheld reply, %d chars: starts %r … ends %r",
                                     turn_id, len(raw), raw[:160], raw[-120:])
            turns.fail(turn_id, "empty_reply", message, retryable=True)
            self._finish(job["id"], "failed", error=reason)
            return

        if ended_early:
            turns.add_notice(turn_id, ended_early, {
                "step_limit": f"Stopped after {max_steps} steps. What it did is saved. Say \"continue\" to go on."
                              if in_code else
                              f"Stopped after {max_steps} tool steps. This answer is "
                              "built from what those steps found, so it may be "
                              "incomplete.",
                "repeating": "Stopped the model repeating the same tool call. This "
                             "answer is built from the results it already had.",
                "unreadable_call": "A tool call in this reply couldn't be read, so "
                                   "it was not run.",
            }[ended_early])
        if check_beaten:
            # Said by the app, with a way on: the window offers the same request on another model
            # (CodeView, `check_failing`). Never done unasked: that model costs more, or is another company's.
            turns.add_notice(turn_id, "check_failing",
                             "The project's check still fails after trying to fix it. "
                             "A stronger model may find what this one missed.")
        if not changed_todos and not incognito and (claim := _todo_claim(final)):
            # Told once and it still only says so: the person is told what is so.
            turns.add_notice(turn_id, "todo_unchanged", "Your to-do list wasn't changed. Ask again, or tick it in To do.")
            _routing_log.info("turn %s still claims %r with the list unchanged", turn_id, claim)
        sandboxed = _sandbox_notice(sandbox_made, final)
        if sandboxed:
            turns.add_notice(turn_id, "sandbox_files", sandboxed)
        # A reply that taught gets "Open as a lesson" under it.
        chat_offers.on_reply(conversation_id, turn_id, payload["text"], final,
                             incognito=incognito, messages=messages)
        totals.pop("plans_stopped", None)
        totals.pop("done_so_far", None)
        if (why := totals.pop("cut_off_why", None)):
            turns.add_notice(turn_id, "reply_cut_off", why)
        turns.complete(turn_id, final, usage=totals)
        if not incognito:
            mirror_kept.keep(bundle.earlier)
            if _final_prose(step_prose) in hosted_prose:
                mirror_kept.by_a_hosted_model(turn_id, final, own_words.hidden)
        # What it brought up by itself, so that it doesn't again today (memory/mentions.py).
        try:
            if not turns.memory_is_off(conversation_id):
                from ..memory import service as memory_service
                memory_service.brought_up(payload["text"], final)
                if payload.get("person"):
                    from ..memory import lately
                    lately.soon(conversation_id, incognito=incognito)
        except Exception:
            logging.getLogger(__name__).warning("could not note what the reply brought up", exc_info=True)
        # The reply is finished; checking it happens in the background and never
        # holds the turn up (cognition/drift.py).
        drift.schedule_chat_turn(conversation_id, turn_id, payload["text"], final,
                                 incognito=incognito)
        # Older turns summarised once the window is nearly full, also after the
        # reply and in the background (context/compaction.py, tracker 9.12).
        try:
            from ..context import compaction
            compaction.schedule(conversation_id, bundle.tokens, bundle.budget, bundle.dropped_turns,
                                incognito=incognito, model_profile=payload.get("model_profile"), room=bundle.room)
        except Exception:
            logging.getLogger(__name__).warning("could not start summarising %s", conversation_id, exc_info=True)
        # Named the same way: after the reply, never before it (chat/titles.py).
        try:
            titles.schedule(conversation_id, incognito=incognito)
        except Exception:
            logging.getLogger(__name__).warning("could not start naming %s", conversation_id, exc_info=True)
        bus.emit("job.completed", {"job_id": job["id"], "status": "completed"},
                 conversation_id=conversation_id, turn_id=turn_id)
        self._finish(job["id"], "completed")
        # A Code session with a goal (coding/goals.py): is it met, and if not, go on.
        try:
            from ..coding import goals
            goals.schedule(conversation_id, turn_id, final)
        except Exception:
            logging.getLogger(__name__).warning("could not check the goal of %s", conversation_id, exc_info=True)

    def _await_assets(self, job: dict, turn_id: str, conversation_id: str, assets) -> bool:
        """Block until referenced assets finish ingesting. False == turn ended.

        A file that failed fails the turn at once, naming it: waiting would
        end in "still being processed", which is false, and retrying can't help."""
        if self._fail_on_broken_assets(job, turn_id, assets):
            return False
        pending = assets.pending_for_turn(turn_id)
        if not pending:
            return True

        turns.set_status(turn_id, "tool_running", detail="Reading attached documents")
        deadline = time.time() + ASSET_WAIT_S
        while time.time() < deadline:
            if self._cancelled(job["id"]):
                turns.finish_cancelled(turn_id, "")
                self._finish(job["id"], "cancelled")
                return False
            if self._fail_on_broken_assets(job, turn_id, assets):
                return False
            left = assets.pending_for_turn(turn_id)
            if not left:
                return True
            if len(left) < len(pending):            # ten scans take longer than one: as long as they get done, wait
                deadline = time.time() + ASSET_WAIT_S
            pending = left
            time.sleep(0.2)

        turns.fail(turn_id, "asset_unavailable",
                   "An attached document is still being processed. Try again in a moment.",
                   retryable=True)
        self._finish(job["id"], "failed", error=f"assets not ready: {pending}")
        return False

    def _fail_on_broken_assets(self, job: dict, turn_id: str, assets) -> bool:
        broken = assets.failed_for_turn(turn_id)
        if not broken:
            return False
        which = "; ".join(f"{b['name']}: {b['reason']}" for b in broken)
        noun = "an attached file" if len(broken) == 1 else "attached files"
        turns.fail(turn_id, "asset_failed",
                   f"Primnox couldn't read {noun} ({which}). Remove it or attach it again.",
                   retryable=False)
        self._finish(job["id"], "failed", error=f"assets failed: {which}")
        return True

    def _stream_once(self, job: dict, turn_id: str, conversation_id: str,
                     messages: list[dict], visible_total: list[str],
                     totals: dict | None = None,
                     scrub_map_out: list | None = None,
                     model_profile: str | None = None,
                     thinking_out: list | None = None,
                     may_trim: bool = False) -> tuple[str, bool]:
        """One model call. Returns (raw reply, turn_ended?).

        Protocol markup is kept out of the token stream: the user reads prose,
        not `<tool name=…>`. The raw text is still returned in full, because
        that is what gets parsed.

        `scrub_map_out`, when given, receives this step's Privacy Mirror
        mapping (same list gateway.stream_completion fills internally) — so
        the caller can rehydrate a tool-call argument the model composed from
        the placeholders scrubbed for THIS step, before anything is persisted
        locally. Left empty when nothing was scrubbed.

        `model_profile` names a saved profile to try first for THIS call —
        the per-turn override read from the job payload in `_run_chat`
        (`app.py`'s `create_turn` is where a caller sets it). Every step of
        a multi-step tool loop uses the same override, not just the first —
        a turn that opens a desktop session with a chosen model should not
        silently switch models mid-loop.
        """
        from ..tools.runtime import StreamFilter

        turns.set_status(turn_id, "thinking")
        streaming = False
        screen = StreamFilter()
        buf: list[str] = []
        raw: list[str] = []
        last_flush = time.time()

        def flush() -> None:
            if not buf:
                return
            text = "".join(buf)
            buf.clear()
            bus.emit("token", {"text": text}, conversation_id=conversation_id, turn_id=turn_id)

        # Batched the same way as the reply text, and for the same reason —
        # one event per SSE chunk would put thousands of rows in the log for
        # a single reasoning-heavy reply. A distinct kind ("thinking", not
        # "token") rather than a marker inside the text: the frontend renders
        # it in its own collapsed block, not inline with the answer, so it
        # has to be separable without parsing.
        thinking_buf: list[str] = []
        thinking_last_flush = time.time()

        thinking_tail, looping = [""], [False]
        thought_chars, room = [0], _planning_room(conversation_id)
        if totals is not None and totals.get("plans_stopped"):
            # It has its plan (own_thinking) and was told to act on it. Given the whole room again, it wrote
            # a page out in its thoughts a second time: 266,000 characters, ten minutes, no file (2026-12-22).
            room //= 3

        def on_thinking(piece: str) -> None:
            nonlocal thinking_last_flush
            thinking_buf.append(piece)
            thinking_tail[0] = (thinking_tail[0] + piece)[-_LOOP_WINDOW:]
            thought_chars[0] += len(piece)
            if room and thought_chars[0] > room and not raw and totals is not None:
                totals["overthought"] = looping[0] = True
            if thinking_out is not None:
                thinking_out.append(piece)
            if time.time() - thinking_last_flush > FLUSH_INTERVAL_S or len(thinking_buf) >= FLUSH_TOKENS:
                flush_thinking()
                thinking_last_flush = time.time()
                looping[0] = looping[0] or _repeats_itself(thinking_tail[0])

        def flush_thinking() -> None:
            if not thinking_buf:
                return
            text = "".join(thinking_buf)
            thinking_buf.clear()
            bus.emit("thinking", {"text": text}, conversation_id=conversation_id, turn_id=turn_id)

        usage: dict = {}
        scrub_map: list = scrub_map_out if scrub_map_out is not None else []
        # One entry per provider this turn touched. Passed in even though the
        # happy path has exactly one, because the case worth debugging is the
        # one where the answer came from somewhere other than the model the
        # user thinks they are talking to.
        route: list = []
        shown_ahead = [0]

        def on_wait(ahead: int) -> bool:
            # A local-model turn waiting for a free Ollama slot says how many
            # replies are ahead of it, instead of "Thinking" with nothing
            # happening; and Stop still works while it waits.
            if ahead != shown_ahead[0]:
                shown_ahead[0] = ahead
                bus.emit("turn.waiting", {"ahead": ahead},
                         conversation_id=conversation_id, turn_id=turn_id)
            return not self._cancelled(job["id"])

        def on_checking(percent: int | None) -> None:
            bus.emit("turn.checking", {"percent": percent}, conversation_id=conversation_id, turn_id=turn_id)

        # Later steps stay on whoever answered step 1. Passed only when set,
        # so the first step keeps the call shape test fakes expect.
        pinned = (totals or {}).get("model_profile")
        pin_kwargs = {"pin_label": pinned} if pinned else {}
        try:
            reply_stream = gateway.stream_completion(messages, usage=usage, scrub_map=scrub_map,
                                                     on_thinking=on_thinking, route=route,
                                                     override_profile=model_profile,
                                                     on_wait=on_wait,
                                                     **pin_kwargs)
            for token in gateway.stoppable(reply_stream,
                                           lambda: looping[0] or self._cancelled(job["id"]),
                                           checking=on_checking):
                # CRS §9.2 — a cancellation checkpoint on every iteration of
                # the token loop. Without one, "stop" cannot take effect until
                # the provider finishes on its own.
                if self._cancelled(job["id"]):
                    flush()
                    flush_thinking()
                    turns.finish_cancelled(turn_id, "".join(visible_total))
                    self._finish(job["id"], "cancelled")
                    return "", True

                if looping[0] and not raw:
                    raise local_slots.Abandoned()        # already being stopped
                raw.append(token)
                shown = screen.feed(token)
                if shown:
                    if not streaming:
                        # First visible token — the turn is no longer waiting,
                        # it is writing.
                        turns.set_status(turn_id, "streaming")
                        streaming = True
                        titles.begun(conversation_id)       # its name may be there before the reply is
                    buf.append(shown)
                    visible_total.append(shown)
                if time.time() - last_flush > FLUSH_INTERVAL_S or len(buf) >= FLUSH_TOKENS:
                    flush()
                    last_flush = time.time()

            tail = screen.flush()
            if tail:
                if not streaming:
                    turns.set_status(turn_id, "streaming")
                buf.append(tail)
                visible_total.append(tail)
            flush()
            flush_thinking()
            if totals is not None:
                totals["model_calls"] += 1
                for field in ("input_tokens", "output_tokens", "prompt_tokens_total",
                              "cache_creation_input_tokens", "cache_read_input_tokens"):
                    totals[field] = totals.get(field, 0) + (usage.get(field) or 0)
                totals["model"] = usage.get("model") or totals.get("model")
                if usage.get("cost_usd") is not None:
                    totals["cost_usd"] = (totals.get("cost_usd") or 0.0) + usage["cost_usd"]
                if route:
                    # Which CANDIDATE served this step — "active", "override",
                    # or a fallback profile's name (routing.py's Candidate.label)
                    # — distinct from `model`, the raw model string, because two
                    # saved profiles can point at the same model name. Persisted
                    # into `messages.usage` by turns.complete() the same way
                    # `model` already is; no schema change needed.
                    totals["model_profile"] = route[-1].get("provider") or totals.get("model_profile")
                    # Whether this step ran on this machine (free) — for the
                    # Usage panel. One cloud step makes the turn not local.
                    if route[-1].get("local") is not None:
                        totals["local"] = bool(route[-1]["local"]) and totals.get("local", True)
            if usage.get("refused"):
                if totals is not None:
                    totals["refused"] = True
                turns.add_notice(turn_id, "model_refused",
                                 "The model declined to answer this. Rewording it, or "
                                 "switching model, may help.")
            if usage.get("runaway") and totals is not None:
                totals["runaway"] = usage["runaway"]
            if usage.get("cut_off"):
                # Said, not left to be noticed: a reply that stops partway
                # otherwise looks like a short, finished one.
                why = ("The connection to the model dropped before this reply finished."
                       if usage["cut_off"] == "dropped" else
                       "This reply hit the model's length limit and stops partway.")
                if totals is None:
                    turns.add_notice(turn_id, "reply_cut_off", why)
                else:
                    totals["cut_off_why"] = why         # said at the end, if this was the last word
            if len(route) > 1:
                notice = gateway.failover_notice(route)
                if notice:
                    turns.add_notice(turn_id, "model_fallback", notice)
                # Only when something actually failed over. Logging the route
                # on every successful turn would bury the turns that did.
                _routing_log.warning(
                    "turn %s was served by %s after %d other candidate(s): %s",
                    turn_id, route[-1].get("provider"), len(route) - 1,
                    " | ".join(f"{r.get('provider')}={r.get('status')}"
                               f"/{r.get('reason') or r.get('ms', '')}" for r in route))
            if scrub_map:
                # The on-device reveal: what left pseudonymized, and what it
                # stood for. Never sent anywhere but this socket.
                bus.emit("privacy.scrub", {"mapping": scrub_map},
                         conversation_id=conversation_id, turn_id=turn_id)
        except local_slots.Abandoned:
            if looping[0] and not self._cancelled(job["id"]):
                # Given back as an empty reply, which is asked for once more.
                flush()
                flush_thinking()
                _routing_log.warning("turn %s stopped in its thoughts after %d characters", turn_id, thought_chars[0])
                if totals is not None:
                    totals["model_calls"] += 1
                    totals["looped"] = not totals.get("overthought")
                return "".join(raw), False
            # Stopped while waiting for a slot: nothing was sent, so this is a
            # cancel, not a failure of the model.
            flush()
            flush_thinking()
            turns.finish_cancelled(turn_id, "".join(visible_total))
            self._finish(job["id"], "cancelled")
            return "", True
        except Exception as exc:
            flush()
            flush_thinking()
            code, message, retryable = _classify(exc)
            # Too long for the model, and nothing said yet: leave out the older
            # half of the chat and ask once more, rather than a dead end.
            if may_trim and code == "context_overflow" and not raw:
                shorter = _without_older_half(messages)
                if shorter is not None:
                    messages[:] = shorter
                    turns.add_notice(turn_id, "context_trimmed",
                                     "This chat is longer than the model can read, so older "
                                     "messages were left out of this reply.")
                    return self._stream_once(job, turn_id, conversation_id, messages,
                                             visible_total, totals, scrub_map_out,
                                             model_profile, thinking_out)
            detail = str(exc)
            done = (totals or {}).pop("done_so_far", None)
            if done and retryable and not self._cancelled(job["id"]):
                # The event is on the calendar and only the sentence about it is missing. An error with a Retry said it had
                # failed, and pressing that added the event again.
                own = "\n\n".join(done)
                _take_back(visible_total, 0, conversation_id, turn_id, keep=own)
                turns.add_notice(turn_id, "stopped_after_action",
                                 "The model stopped answering after this. If you asked for more than that, ask for the rest.")
                totals.pop("plans_stopped", None)
                totals.pop("cut_off_why", None)
                turns.complete(turn_id, own, usage=totals)
                _routing_log.warning("turn %s: %s after what was asked was done; said so without the model", turn_id, code)
                bus.emit("job.completed", {"job_id": job["id"], "status": "completed"},
                         conversation_id=conversation_id, turn_id=turn_id)
                self._finish(job["id"], "completed")
                return "", True
            turns.fail(turn_id, code, message, retryable, partial_text="".join(visible_total))
            request_id = _provider_request_id(exc)
            if request_id:
                # What the provider's support asks for first.
                detail += f" (provider request id {request_id})"
            _routing_log.warning("turn %s failed (%s): %s", turn_id, code, detail)
            self._finish(job["id"], "failed", error=detail)
            return "", True

        return "".join(raw), False


# The start of a call, in Primnox's form or a model's own.
_UNFINISHED_CALL = re.compile(r'<tool\b|<tool_call|DSML|<\|tool|<invoke\b|\[TOOL_CALLS\]')

# How often a model that goes silent halfway through a job is asked to go on.
_MAX_SILENCES = 3

_WRAP_UP = (
    "[tool limit] No more tools can be used in this turn. Do not call any tool. "
    "Answer the request now from what the tool results above show, and say "
    "plainly what you could not finish.\n\nThe request is still: {request}"
)

_CODE_TOOLS = frozenset({"run_python", "run_shell", "run_node"})
_USERS_FOLDERS = re.compile(
    r"\b(desktop|documents|downloads|pictures|music|videos)\b|\b[a-z]:\\users\\", re.IGNORECASE)


def _code_checks():
    from ..coding import checks
    return checks


def _prompt_hook(conversation_id: str, text: str):
    from ..coding import hooks, sessions as code_sessions
    try:
        folder = code_sessions.folder_for(conversation_id)
        return hooks.prompt_gate(folder, conversation_id, text) if folder else None
    except Exception:  # pragma: no cover - a broken hook must not hold the turn
        return None


def _code_ended_badly(job_id: str, status: str, error: "str | None") -> None:
    """A Code reply was stopped or failed: its goal waits, and StopFailure hooks hear of a failure."""
    from ..coding import goals, hooks, sessions as code_sessions
    try:
        row = db.connect().execute("SELECT payload FROM jobs WHERE id=?", (job_id,)).fetchone()
        conversation_id = json.loads(row["payload"] or "{}").get("conversation_id") if row else None
        folder = code_sessions.folder_for(conversation_id) if conversation_id else None
        if folder is None:
            return
        goals.pause(conversation_id, "You stopped the reply." if status == "cancelled"
                    else "The last reply failed.")
        if status == "failed":
            hooks.tell("StopFailure", folder, conversation_id, {"error": str(error or "")[:500]})
    except Exception:  # pragma: no cover - never in the way of the next turn
        pass


def _stop_hook(ctx: ToolContext, again: bool = False, reply: str = "") -> "str | None":
    from ..coding import hooks, sessions as code_sessions
    try:
        return hooks.stop_gate(code_sessions.folder_for(ctx.conversation_id), ctx.conversation_id,
                                again=again, turn_id=ctx.turn_id, reply=reply)
    except Exception:  # pragma: no cover - a broken hook must not hold the turn
        return None


def _automatic_effort(cid: str, payload: dict) -> "str | None":
    """What auto comes to for this request (models/auto_effort.py)."""
    try:
        from ..coding import sessions as code_sessions
        from ..models import auto_effort
        from ..settings import tunables
        if not tunables.get("models.auto_effort"):
            return None
        code = code_sessions.effort_for(cid) is not None
        return auto_effort.choose(str(payload.get("text") or ""), code=code,
                                  mode=code_sessions.mode_for(cid) if code else None)
    except Exception:                                      # pragma: no cover - a guess never holds up a reply
        return None


def _project_check(ctx: ToolContext, already: int) -> "dict | None":
    """Run the Code session's check, as a step the person sees; the failure, or None."""
    from ..coding import sessions as code_sessions
    from ..tools import runtime as tools
    checks = _code_checks()
    if already >= checks.MAX_AUTO:
        return None
    folder = code_sessions.folder_for(ctx.conversation_id)
    if folder is None or not checks.get(folder):
        return None
    result = tools.execute("code_check", {}, ctx)
    info = result.get("check") or {}
    if info.get("passed") or result.get("status") == "cancelled":
        return None
    out = (result.get("output") or result.get("summary") or "")[-6000:]
    return {"command": info.get("command") or checks.get(folder), "output": out}


def _sandbox_notice(made: list[str], answer: str) -> "str | None":
    """The app's own word on where sandboxed code put its files, when the
    answer talks about the user's folders.

    Measured through the app, three times on one task: the code ran in the
    sandbox, the tool result said "created in the sandbox's own folder, not
    on the user's computer", and the reply still told the user the folder
    had been moved to their Desktop. The model cannot be relied on to relay
    that, so the app says it. Worded to stay true when a desktop tool changed
    something real in the same reply: it speaks only of the code's files.
    """
    if not made or not _USERS_FOLDERS.search(answer or ""):
        return None
    return ("The code in this reply ran in Primnox's sandbox. The files it made "
            f"({', '.join(made[:4])}{', …' if len(made) > 4 else ''}) are attached "
            "here, not in your Desktop, Documents or Downloads.")


def _sent_whole(name: str) -> bool:
    """Whether a result must reach the model intact rather than as a stub: a
    reading tool's output is the answer, and a desktop read's is the refs the
    next action needs (registry.SIGHT_TOOLS)."""
    # A Code session's tools too: a file read or a test run IS what the model
    # asked for, and compacting it into a stub cost a read_result round trip
    # per file, measured on the first real-repo session. An MCP server's or REA's the
    # same: its answer is data, whose first line says nothing about the rest, and
    # DeepSeek read every one of them back, a step each (2026-12-30).
    return name.startswith("mcp__") or name in READING_TOOLS or name in SIGHT_TOOLS or name in _CODE_WHOLE or name in _FILE_WHOLE or name in _KEPT_WHOLE


# The user's own files, read in place. Measured 2026-11-24 (RG-045, ST-018):
# the first read_file of an 803-line report went whole, the turn was then past
# the compaction threshold, and the read of lines 401-800 reached the model as
# "Observation R2 … read_result it": it told the user "the second read returned
# only a cached reference" and never found the commissioning year on line 513.
_FILE_WHOLE = frozenset({"read_file", "search_files"})


SKILL_SHARE = 0.45                  # of the window, that the instructions of a turn's skills may take together


# Tools that only read: several of them in one reply run in the same step.
_BATCHABLE = frozenset({
    "read_file", "search_files", "list_folder", "search_assets", "read_asset", "read_result",
    "read_workspace", "read_skill", "artifact_read", "recall_memory", "recall_conversation",
    "search_past_chats", "graph_query", "fetch_url", "look_at_page", "web_search", "system_info",
    "code_read", "code_list", "code_search", "code_map",
})


def _calls_per_reply() -> int:
    from ..settings import tunables
    try:
        return int(tunables.get("tools.calls_per_reply"))
    except Exception:                                        # noqa: BLE001
        return 8


_EDITS = frozenset({"code_edit", "code_write"})


def _edits_go_together(conversation_id: str | None) -> bool:
    """Whether this is a Code session whose edits apply without asking."""
    try:
        from ..coding import sessions as code_sessions
        return (code_sessions.folder_for(conversation_id) is not None
                and code_sessions.mode_for(conversation_id) in ("edits", "auto"))
    except Exception:                                      # pragma: no cover - then one at a time, as ever
        return False


# What is on the calendar and the list, which the next call goes by. "Push everything tomorrow back an hour" was taken for
# long work, so the listing came as a stub, "10:00–10:3…[truncated]", and nothing was moved (2026-12-25).
_KEPT_WHOLE = frozenset({"calendar_events", "calendar_add", "calendar_update", "calendar_delete", "todo"})

# Changes that stand alone, are taken back with one more, and ask nobody: "the van on Monday, class every Tuesday, and
# mom's birthday" is three of them, and was four requests.
_KEEPS = frozenset({"calendar_add", "calendar_update", "calendar_events", "todo"})


def _batch(call: "dict | None", calls: list[dict], edits: bool = False) -> "tuple[list[dict], list[str]]":
    """The calls after `call` that run in the same step, and the names of those that don't.

    Together only when every call in the reply just reads: a write or a command
    may depend on what an earlier call returns, and an approval is asked one at a
    time. Malformed ones are left to the first call's correction.

    With `edits`, a Code session's edits too, and one command after them. They run in the order they
    were sent and stop at the first that fails, so nothing goes on from an edit that didn't happen.
    Measured 2026-12-22 against Claude Code on the same model: renaming a function in five files was
    seven one-line edits and seven model calls here, each re-sending the conversation; there, one or two."""
    if call is None or len(calls) < 2:
        return [], []
    rest = [c for c in calls if c is not call and not c.get("malformed")]
    may = _BATCHABLE | _KEEPS | (_EDITS if edits else frozenset())
    body, last = ([call, *rest][:-1], rest[-1:]) if rest else ([call], [])
    reads = (not call.get("malformed") and all(c["name"] in may for c in body)
             and all(c["name"] in may or (edits and c["name"] in ("code_run", "code_check")) for c in last))
    if not reads:
        return [], [c["name"] for c in rest]
    room = max(0, _calls_per_reply() - 1)
    return rest[:room], [c["name"] for c in rest[room:]]


# Tools that watch something change. Calling one twice with the same arguments
# is how a turn waits for a window or re-reads a document after editing it.
_OBSERVING = frozenset({
    "list_windows", "read_window", "read_page", "wait_for", "read_workspace", "artifact_read",
    "read_result", "read_asset", "recall_memory", "recall_conversation", "search_past_chats",
    "search_assets", "graph_query",
    # Code sessions: re-reading a file after editing it, and running the same
    # tests again after a fix, are the work, not a loop.
    "code_read", "code_list", "code_search", "code_run",
    # And looking at a page again, or asking a check or a server again. Refused as repeats, a model
    # added "?v=2" to the address to see its own fix (2026-12-22).
    "code_browser", "code_page", "code_check", "code_output",
})

# The map as well: sent as a reference, it was fetched with read_result in the very next call, every time.
_CODE_WHOLE = frozenset({"code_read", "code_list", "code_search", "code_run", "code_map",
                         "code_edit", "code_write",
                         # What is wrong with a page: as a reference it was fetched in the next call, every time.
                         "code_browser", "code_page"})


def _call_key(call: dict) -> str:
    try:
        args = json.dumps(call.get("arguments") or {}, sort_keys=True, default=str)
    except (TypeError, ValueError):
        args = repr(call.get("arguments"))
    return f'{call.get("name")}:{args}'


def _model_for(profile: "str | None") -> str:
    """The model a turn is about to use, or "" when that can't be told."""
    try:
        if profile:
            from ..settings import models as saved
            return next((str(p.get("model") or "") for p in saved.profiles() if p.get("name") == profile), "")
        return str(gateway.active_provider()[1] or "")
    except Exception:                                         # noqa: BLE001
        return ""


def _repeat_is_pointless(name: str, earlier: dict) -> bool:
    """An identical call is refused when it cannot come out differently.

    It failed last time (it will fail the same way), or it changes something
    (running it again does the same thing twice). A read that succeeded may be
    repeated — the thing it reads can have changed in between. And a command Auto left
    for later is asked about when it is sent again: that is what it was told to do.
    """
    if earlier.get("code") == auto_later.CODE:
        return False
    return earlier["status"] == "error" or name not in _OBSERVING


# Identical call, arguments AND result, counted in a row. Hermes's guard,
# which keys on the result so re-reading a window that changed is not a repeat.
_REPEAT_NOTE_AT = 3
_REPEAT_END_AT = 5
# Same tool, any arguments, failing back to back.
_FAIL_NOTE_AT = 3
_FAIL_END_AT = 6
_ORPHAN_PARAMS_RE = re.compile(
    r'(?:\s*<(?:\w+:)?parameter\s+name="[^"]+"\s*>.*?</(?:\w+:)?parameter\s*>\s*)+', re.S)
# Workspace writes that changed nothing, back to back. The second already gets
# update_workspace's own "writing it again changes nothing"; the third ends it.
_WRITE_TOOLS = frozenset({"update_workspace"})
_NO_CHANGE_END_AT = 3
_UNCHANGED_NOTE = ("[tool note] the screen is unchanged since your last read; "
                   "act or answer. Reading it again will show the same thing.")
_UNCHANGED_STUB = ("[unchanged: identical to your previous read_window result for "
                   "these arguments; the refs above are still current]")
_SAME_AS_READ = re.compile(r"\b(?:the )?same as read \d+[^.\n]*[.\n]?", re.I)
_READS_IN_A_ROW = re.compile(r"\u2014 that is \d+ reads in a row[^\n]*")


def _result_fingerprint(result: dict, earlier: "dict | None") -> str:
    """A hash of what a call returned, blind to the counters a repeat adds.

    `read_window` says "the same as read 3" itself when nothing changed, and
    that sentence (and the running count of reads) differs every time, so it
    is cut out before hashing; when it is present the result is by definition
    the previous one."""
    summary = result.get("summary") or ""
    if earlier is not None and _SAME_AS_READ.search(summary):
        return earlier.get("hash") or ""
    text = _READS_IN_A_ROW.sub("", summary) + "\n" + (result.get("output") or "")
    text = _SAME_AS_READ.sub("", text)
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def _take_back(visible_total: list[str], since: int, conversation_id: str, turn_id: str, keep: str = "") -> None:
    """Takes what a step said out of the reply, but for `keep`, and tells the screens that already show it.

    A chat puts the finished reply in the stream's place, so it was right in the end. A Code session keeps what
    was streamed, between its steps: a "Done, the tests pass." that was taken back and sent to be done for real
    stayed there, with the true answer stuck to its last word (2026-12-23)."""
    said = "".join(visible_total[since:])
    visible_total[since:] = [keep] if keep.strip() else []
    if said.strip():
        bus.emit("reply.withdrawn", {"text": said, "keep": keep}, conversation_id=conversation_id, turn_id=turn_id)


def _final_prose(step_prose: list[str]) -> str:
    """The step the closing reply is made from, as it was written."""
    return next((prose for prose in reversed(step_prose) if _strip_breadcrumbs(prose).strip()), "")


def _final_reply(step_prose: list[str]) -> str:
    """The closing reply: the last step that wrote anything.

    Earlier steps' prose came out beside tool calls and is interim narration;
    joining it onto the last step repeated whatever the last step restated."""
    from ..tools.runtime import scrub_orphan_tags  # circular at import time
    for prose in reversed(step_prose):
        text = _strip_breadcrumbs(prose).strip()
        if text:
            return scrub_orphan_tags(text).strip()
    return ""


def _pictures(shown: list) -> dict:
    """What a tool saw ([what it shows, its file, or the picture itself]: coding/look.py, read_asset), ready to go beside a message."""
    if not shown:
        return {}
    from pathlib import Path

    from ..context import images
    ready = [{**encoded, "name": says} for says, path in shown[:images.MAX_IMAGES] if (encoded := path if isinstance(path, dict) else images._encode(Path(path)))]
    return {"images": ready, "pictured": "; ".join(p["name"] for p in ready)} if ready else {}


def _code_todo():
    from ..coding import todo
    return todo


def _left_on_the_list(conversation_id: str) -> list[str]:
    """What the model's own task list still has open. Not in plan mode, where the list is what it proposes."""
    from ..coding import sessions as code_sessions
    return [] if code_sessions.mode_for(conversation_id) == "plan" else _code_todo().still_open(conversation_id)


def _can_look() -> bool:
    from ..coding import look
    from ..settings import tunables
    return bool(tunables.get("code.look")) and look.browser() is not None


# Calls in a Code request, since a file last changed, before the model is asked to look at the request
# again. Measured 2026-12-22: a one-line bug took 16 calls in one run and 185 in another, which had read
# "swapped for new ones" as a clause of SQL and went looking for that clause for ten minutes.
_THINK_AGAIN_AT = 30
_THINK_AGAIN = (
    "\n\n[check] That is {n} tool calls since a file last changed. Stop and read the request again, word for word: it "
    "may mean something plainer than what you have been looking for. Say in one or two lines what you have shown to be "
    "true and what you only assumed. If this project is a library, the person calls it from code of their own: name the "
    "public functions that do what the request says in plain words, and try those first, a few lines each. If you know "
    "enough, make the change or answer now.")
# The second time, other eyes: a helper starts from the request, without the path this one is on.
_ASK_OTHERS = (" You are still on it, so ask others: send code_agent three questions, each the request in the person's own "
               "words with a different reading of it to check, and none of what you have tried.")


def _circling_note(name: str, arguments: object, times: int) -> str:
    from ..tools.registry import get
    spec = get(name)
    takes = ", ".join(spec.parameters) if spec is not None and spec.parameters else ""
    return (f"\n\n[tool note] That is {times} times {name} with exactly {json.dumps(arguments or {})}, and the same answer. "
            + (f"It takes: {takes}. " if takes else "")
            + "Send different arguments, use another tool, or start on the work. Once more the same way ends this request.")


def _repeat_note(name: str, earlier: dict) -> str:
    outcome = "failed" if earlier["status"] == "error" else "already ran"
    return (f"[tool note] You already called {name} with exactly these arguments "
            f"in this turn, and it {outcome}: {earlier['summary'] or 'no summary'}. "
            "It was not run again, because it would come out the same. Use that "
            "result and answer the user, or do something different.")


# `context/service.py` appends "[workspace ws_… — call read_workspace …]" to
# past replies so a later turn can find its documents. A model reading its own
# replies with that on the end learns to write it — measured: a revised
# document's reply ended with the internal id, and was stored with it.
_BREADCRUMB = re.compile(r"(?<!\n)\n*\[workspace ws_[0-9a-f]+[^\]\n]*\]")


def _strip_breadcrumbs(text: str) -> str:
    return _BREADCRUMB.sub("", text)


# Tools that change something in a window, and every desktop tool. A reply
# claiming a screen action is only believed when one of the first ran.
_SCREEN_ACTIONS = frozenset({
    "click_element", "type_into", "press_keys", "run_steps", "replay_workflow",
    "drag_element", "scroll_window", "click_at", "undo_last",
})
_DESKTOP_TOOLS = _SCREEN_ACTIONS | {"list_windows", "control_window", "read_window",
                                    "end_control", "wait_for", "read_page"}
_SCREEN_CLAIM = re.compile(
    r"\b(?:has|have) been (?:pressed|paused|played|clicked|typed|entered|toggled|turned (?:on|off))\b|"
    r"\bi(?:'ve| have) (?:pressed|paused|clicked|typed|entered|toggled|turned (?:on|off))\b",
    re.IGNORECASE)


# Tools that change a note (workspace). A reply claiming a note was
# updated is only believed when one of these ran — measured on qwen2.5:7b:
# "The note has been updated to include coffee", nothing called, still v1.
_DOCUMENT_ACTIONS = frozenset({"create_workspace", "update_workspace",
                               "artifact_create", "artifact_update"})
_DOCUMENT_CLAIM = re.compile(
    r"\b(?:has|have) been (?:updated|edited|changed|saved|appended|added to)\b|"
    r"\bi(?:'ve| have) (?:updated|edited|changed|saved|appended|added)\b",
    re.IGNORECASE)


# A memory save claimed with no `remember` behind it. Gemma 4 E2B in the v0
# app (research/e2b, now on shelved/repo-comb-2026-12-05) answered "got it, saved!" to "remember that ..." and
# called nothing; the fact was gone with the chat. Two strengths:
#   - memory words ("I'll remember", "saved to memory", "won't forget") are a
#     claim whenever `remember` did not run;
#   - a bare "got it, saved" / "I've saved" is a claim only when no tool ran
#     at all, since after a real file or calendar change it is true.
_MEMORY_ACTIONS = frozenset({"remember"})
_MEMORY_CLAIM = re.compile(
    # "these/them/those/all of that" too: relay run, "I'll keep these in mind"
    # over a flight, a birthday and an allergy, nothing called, a new chat blank.
    r"\bi(?:'ll| will) (?:remember|keep (?:that|it|this|these|them|those|all (?:of )?(?:that|this|these|them)) in mind|not forget)\b|"
    r"\bi won'?t forget\b|"
    r"\b(?:saved|stored|noted|filed|added|committed)\b[^.!?\n]{0,30}\b(?:to|in|into) (?:my|your|long-term) memor(?:y|ies)\b|"
    r"\bi(?:'ve| have) (?:remembered|memori[sz]ed|made a note of)\b",
    re.IGNORECASE)
_SAVE_CLAIM = re.compile(
    r"\b(?:got it|okay|ok|done|sure)\W{0,3}(?:it'?s |that'?s )?(?:saved|stored|noted)\b|"
    r"\bi(?:'ve| have) (?:saved|stored|noted)\b",
    re.IGNORECASE)
# In the same sentence, these make it a denial or an earlier turn's save.
_NOT_A_NEW_SAVE = re.compile(
    r"\b(?:already|earlier|before|last time|previously|yesterday|not|never|no longer)\b|n't\b|"
    # "Tell me and I'll remember it" is an offer. Taken for a claim, the answer to "do I like dogs?" came
    # back talking about an offer the person had never seen (2026-12-23).
    r"\b(?:if you|once you|when(?:ever)? you|tell me|let me know|give me|just say|say (?:so|yes|the word)|want me to|and i'?ll|, i'?ll)\b",
    re.IGNORECASE)


# A calendar change claimed with no calendar tool behind it: "I've added it
# to your calendar", "it's on your calendar", "reminder set". The v0 app's
# check covered reminders; 2.0's covered screens, notes and (above) memory,
# but not the calendar, so a fake add went through and the event was never
# there. Believed only when a calendar tool succeeded this turn.
_AGENDA_ACTIONS = frozenset({"calendar_add", "calendar_update", "calendar_delete", "schedule_task"})
_AGENDA_CLAIM = re.compile(
    r"\b(?:added|put|scheduled|booked|moved|deleted|removed|cancell?ed)\b[^.!?\n]{0,40}"
    r"\b(?:to|on|in|into|from) (?:your|the) calendar\b|"
    r"\b(?:it|that|this)(?:'s| is) (?:now )?(?:on|in) (?:your|the) calendar\b|"
    r"\b(?:event|meeting|appointment|reminder)\b[^.!?\n]{0,20}\b(?:has been|is now|'s been) "
    r"(?:added|scheduled|booked|created|set|moved|updated|deleted|cancell?ed)\b|"
    r"\breminder(?:'s| is| has been)? set\b|\bset (?:a|the|your) reminder\b|\bi(?:'ll| will) remind you\b",
    re.IGNORECASE)


# Something the person plainly asked for, by the tool that does it. The claim
# checks above key on the reply's wording, which a lazy reply escapes: on the
# relay, "remember my moms bday is march 3" got "Noted: your mom's birthday is
# March 3." and "remind me to call the dentist tmrw at 10" got "I can't set
# that reminder", both with the tool offered and never called, so a new chat
# knew nothing. These key on the request instead.
_LEAD = (r"^\W*(?:(?:pls|please|plz|hey|ok|okay|also|and|so|yo|oh)\W+)*"
         r"(?:(?:can|could|would|will) (?:you|u)\W+(?:pls\W+|please\W+)?)?")
# "give me a spreadsheet formula", "turn off excel autosave": about the app, not a file.
_NOT_ABOUT_THE_APP = (r"(?!\s+(?:formulas?|functions?|shortcuts?|settings?|macros?|tips?|tricks?"
                      r"|templates? (?:site|website)))")
_ASKED_FOR = (
    # The message's own first words only: a pasted email's "Remember the
    # meeting moved to 3pm" is the email talking, not a request to save it.
    ("remember", re.compile(
        _LEAD + r"(?:remember|memori[sz]e|note down)\b(?!\s+(?:when|how|what|where|who|why|if|whether)\b)"
        r"|\bdon'?t forget (?:that|my|this)\b|\bkeep (?:this|that|it) in mind\b|\bfor future chats\b",
        re.IGNORECASE)),
    # "remind me what the capital of Australia is" asks to be told, not reminded.
    ("calendar_add", re.compile(
        r"\bremind me\b(?!\s+(?:again\s+)?(?:what|how|who|why|which|whether|if|of|where|when)\b)"
        r"|\b(?:set|add|make|create|schedule) (?:a |an |my )?(?:reminder|appointment|event|meeting)\b"
        r"|\b(?:put|add) (?:it |this |that )?(?:on|in|to) (?:my |the )?calendar\b",
        re.IGNORECASE)),
    # "Every morning at 8, tell me the news" was answered with this morning's news, once.
    ("schedule_task", re.compile(
        _LEAD + r"(?:every|each) (?:single )?(?:day|morning|evening|night|afternoon|week|month|weekday|"
        r"(?:mon|tues|wednes|thurs|fri|satur|sun)day)(?: (?:morning|evening|night|afternoon))?"
        r"(?:,? (?:at|around|by) [\w:.]+(?: ?[ap]\.?m\.?)?)?[,:]? (?:please |can you |could you )?"
        r"(?:tell|give|send|show|check|look|find|write|summari[sz]e|make|ask|quiz|message|brief|search)\b", re.IGNORECASE)),
    ("todo", re.compile(
        r"\b(?:add|put)\b[^.!?\n]{0,80}\b(?:to|on|in|onto) (?:my |the |our )?to[- ]?dos?\b"
        r"|\b(?:make|write|give|create|start|build) (?:me |us )?(?:a |an |my )(?:[\w-]+ ){0,2}to[- ]?do\b(?!(?: list)? (?:app|site|website|page|template|component|widget)\b)",
        re.IGNORECASE)),
    # Adding to a list the person keeps. "make me a list of movie ideas" wants
    # the list in the reply, so making a list is not on its own a request to store one.
    ("create_workspace", re.compile(
        r"\b(?:add|put)\b[^.!?\n]{0,60}\b(?:to|on|in|onto) (?:my|the) (?:[\w-]+ )?(?:list|notes?)\b"
        r"|\b(?:make|start|create) (?:me )?(?:a|my) (?:[\w-]+ )?note\b",
        re.IGNORECASE)),
    # "make me a csv of …" answered with the rows typed into the chat: nothing
    # to download. The file has to be the thing asked for, not a formula or a
    # setting in the app. A table of data is a sheet artifact: it downloads as
    # .xlsx or .csv and is edited where it is. Counting only a file Python made
    # pushed "generate an excel csv for a house pricing dataset" into an HTML
    # page that generated the rows, editable only after a second request
    # (2026-12-20).
    ("artifact_create", re.compile(
        _LEAD + r"(?:make|create|give|generate|export|save|turn|put|convert)\b[^.!?\n]{0,50}"
        r"\b(?:a|an|as|into|to|in|the) (?:(?:excel |xlsx )?csv|xlsx|excel(?: (?:file|sheet|spreadsheet))?|spreadsheet)\b"
        + _NOT_ABOUT_THE_APP, re.IGNORECASE)),
    ("run_python", re.compile(
        _LEAD + r"(?:make|create|give|generate|export|save|turn|put|convert)\b[^.!?\n]{0,50}"
        r"\b(?:a|an|as|into|to|in|the) (?:pdf|docx|word (?:doc|document|file)|pptx|powerpoint)\b"
        + _NOT_ABOUT_THE_APP, re.IGNORECASE)),
)
# A question about these things is not a request to do them.
_QUESTION_LEAD = re.compile(
    r"^\W*(?:what|what'?s|whats|how|why|which|who|where|when|should|shall|is|are|do|does|did)\b", re.IGNORECASE)


def _unmet_request(user_text: str, reply: str, *, incognito: bool, saved_memory: bool,
                   changed_agenda: bool, changed_document: bool, made_file: bool = False,
                   made_sheet: bool = False, changed_todos: bool = False, in_code: bool = False) -> "str | None":
    """The tool for something the person plainly asked for, when no tool of that kind
    succeeded this turn. None in incognito (those tools are not offered) and when the
    reply ends by asking the person something, which is a fair answer to any of them."""
    if incognito or (reply or "").rstrip().endswith("?") or _QUESTION_LEAD.match(user_text or ""):
        return None
    # Whether it is an event, a thing to do or a note is the model's to decide, not these patterns'. "Remind me to call the
    # bank at 5" was put on the to-do list with its time; sent back for an event too, the model kept both, and the person
    # was told twice (2026-12-24).
    kept = changed_agenda or changed_todos
    done = {"remember": saved_memory, "calendar_add": kept, "schedule_task": changed_agenda, "create_workspace": changed_document or kept, "todo": kept,
            "run_python": made_file,
            # A .csv or .xlsx made with Python is a fair answer too.
            "artifact_create": made_sheet or made_file}
    # What the calendar sent by itself is the doing, not a request to schedule it (agenda/doing.py).
    from ..agenda import doing
    by_itself = doing.SENT in (user_text or "")
    for tool, asked in _ASKED_FOR:
        if by_itself and tool in ("calendar_add", "schedule_task"):
            continue
        # A Code session has no sandbox, and a file it made with a command of its own isn't counted here.
        if in_code and tool == "run_python":
            continue
        if not done[tool] and asked.search(user_text or "") and get_tool(tool) is not None:
            return tool
    return None


_NOT_READ_YET = re.compile(r"NOT READ YET: lines (\d+)-\d+")
_ANY_TAG = re.compile(r"</?[A-Za-z_][\w:.-]*(?:\s[^<>]*)?/?>")
_JSON_BLOB = re.compile(r"\{.*\}", re.S)
_PROSE_RUN = re.compile(r"[A-Za-z']{2,}(?:[ ,]+[A-Za-z']{2,}){4,}")


# JSON that was meant as a call and came out broken, so no parser took it. Recorded
# 2026-12-17 from Inkling 2 Mini: '{"name"""recall_memory","args":…' and
# '{"name":"recall_memory">{"query":…}}' were shown to the person as the answer.
_GARBLED_CALL = re.compile(r'\{\s*"(?:name|tool|tool_name|function)"')


# A model that thinks the same sentence over and over never gets to an answer, and
# every round of it is paid for. Recorded 2026-12-17: 53,000 characters of "I should
# search for current specs. Let me do a web search." and nothing else.
_LOOP_WINDOW, _LOOP_PROBE, _LOOP_TIMES = 6000, 120, 5

# In a Code session, how many characters a step may think before it does anything.
# Recorded 2026-12-17, DeepSeek Flash told to go on building an app: 138,000
# characters of it written out in its thoughts, not one file saved, and the reply cut
# off. It was 30,000 until 2026-12-22, when the same model was stopped 12 times in one
# large task (a new SQL dialect), its plan thrown away each time, with nothing written in
# 15 minutes; another agent, letting it think, finished in 7. About 25,000 tokens, and
# what it thought goes back to it (gateway.own_thinking).
_PLANNING_ROOM = 90_000
_PLANNING_ROOM_HIGH = 150_000


def _planning_room(conversation_id: "str | None") -> int:
    """0 outside a Code session: a hard question may be thought about for long."""
    from ..coding import sessions as code_sessions
    try:
        if code_sessions.folder_for(conversation_id) is None:
            return 0
        return _PLANNING_ROOM_HIGH if code_sessions.effort_for(conversation_id) == "high" else _PLANNING_ROOM
    except Exception:                                         # noqa: BLE001
        return 0


def _repeats_itself(thinking: str) -> bool:
    tail = thinking[-_LOOP_WINDOW:]
    return len(tail) == _LOOP_WINDOW and tail.count(tail[-_LOOP_PROBE:]) >= _LOOP_TIMES


def _broken_call_markup(reply: str) -> bool:
    """A reply that is nothing but tags (with at most JSON, paths or a tool name
    between them), which no call parser took. Measured 2026-11-24 on Haiku via
    the Claude Code bridge: '<read_file>\\n</read_file>' (the turn then failed as
    "markup only"), '<parse> read_file </parse> <parse> {"path": …} </parse>' and
    '<parameter> {"question": …} </parameter>' reached the user as the answer."""
    text = (reply or "").strip()
    if _GARBLED_CALL.match(text) and len(text) < 600 and any(name in text for name in native_calls.tool_names()):
        return True
    if not (text.startswith("<") and text.endswith(">")) or not _ANY_TAG.search(text):
        return False
    rest = _JSON_BLOB.sub(" ", _ANY_TAG.sub(" ", text))
    return _PROSE_RUN.search(rest) is None


# Work the reply says is still to come. Only the reply's last few sentences
# count: "First I'll read it, then …" earlier in a finished answer is narration.
_PROMISE = re.compile(
    r"\b(?:next|now|then)\W{0,2}\s*(?:i'?ll|i will|i'?m going to|i am going to|i need to|let me)\s+"
    r"(?!know\b|be\b|keep\b|remember\b|remind\b)\w+"
    r"|\b(?:i'?ll|i will|let me)\s+(?:now|next|then|go ahead and|start by|begin by)\s+\w+"
    r"|\b(?:i'?ll|i will)\s+(?!be\b|keep\b|remember\b|remind\b)\w+(?:\s+[\w'-]+){0,4}\s+(?:next|now)\b"  # "I'll read it next"
    # Measured 2026-12-20 (DeepSeek Flash in Code): the whole reply was "I'll map
    # the project first, then dig into what it actually does." with no call, and
    # the turn ended. "First", "start by" and "begin with" announce the same thing.
    r"|\b(?:i'?ll|i will|let me|i'?m going to)\s+(?!be\b|keep\b|remember\b|remind\b|need\b)\w+(?:\s+[\w'-]+){0,4}"
    r"\s+first\b(?!\s+(?:time|thing|step|of)\b)"
    r"|\bfirst,?\s+(?:i'?ll|i will|let me|i'?m going to)\s+\w+"
    r"|\b(?:i'?ll|i will|let me)\s+(?:start|begin)\s+(?:with|by)\s+\w+"
    r"|(?:^|[.!?\n]\s*)let me (?!know\b)\w+"
    r"|\bi haven'?t (?:read|opened|checked|looked at|run|copied|moved|made|created|written|searched)\b"
    r"[^!?\n]{0,60}?\byet\b"  # file names have dots: "I haven't read part3.txt yet"
    r"|\b(?:i'?m|i am) not going to [^.!?\n]{0,40}\byet\b",
    re.IGNORECASE)
_PROMISE_TAIL = 320


def _promised_next(reply: str) -> "str | None":
    """The phrase in the end of `reply` that announces work not done yet, or None.
    A reply that ends by asking the person something is a fair place to stop."""
    text = (reply or "").strip()
    if not text or text.endswith("?"):
        return None
    m = _PROMISE.search(text[-_PROMISE_TAIL:])
    return m.group(0).strip(" .!\n") if m else None


_MEND_TIMES = 2
_TROUBLE = re.compile(r"\b(?:fail(?:ed|s|ing|ure)?|errors?|undefined|isn'?t defined|not defined|missing|broke|broken|blocked|crash(?:ed|es)?|fix(?:ing)?|"
                      r"re-?run(?:ning)?|try again|couldn'?t|could not|wasn'?t able|unable|didn'?t work)\b", re.I)


def _gives_up(tool: str, reply: str) -> bool:
    """A reply that leaves a failed script as it is. A document's script always makes what was asked for; another run may have been
    a try, with the answer found without it. One that ends by asking the person something is a fair place to stop."""
    text = (reply or "").replace("’", "'").strip()
    return not text.endswith("?") and (tool == "run_workspace_script" or bool(_TROUBLE.search(text)))


# "I'll add it to your calendar as a tentative event.", and nothing was: a real model, twice in fourteen (2026-12-25).
_KEEP_PROMISE = re.compile(
    r"\b(?:i'?ll|i will|let me|i'?m going to)\s+(?:also\s+|just\s+|go ahead and\s+)?"
    r"(?:(?:add|put|schedule|set|create|move|update|change|delete|remove|cancel|mark|tick|drop)\b[^.!?\n]{0,60}"
    r"\b(?:calendar|to[- ]?do|list|reminder|events?)\b|(?:add|schedule|move|cancel|delete)\s+(?:it|that|this|them)\b|remind you\b)", re.I)
_ONLY_IF = re.compile(r"\b(?:if|once|when|whenever|unless|until|want|tell me|let me know|say so|shall|should|after)\b|\?", re.I)


def _promised_to_keep(reply: str) -> "str | None":
    """What a reply says it will put, move or take off, with nothing done. "Tell me when and I'll add it" is an offer."""
    reply = (reply or "").replace("’", "'")
    if reply.rstrip().endswith("?"):
        return None
    for line in re.split(r"(?<=[.!?])\s+|\n+", reply):
        m = _KEEP_PROMISE.search(line)
        if m and not _ONLY_IF.search(line):
            return m.group(0)
    return None


def _first_claim(reply: str, *patterns) -> "str | None":
    """The first match of any pattern whose sentence is not a denial or about an earlier turn."""
    for pattern in patterns:
        if pattern is None:
            continue
        for m in pattern.finditer(reply):
            start = max(reply.rfind(c, 0, m.start()) for c in ".!?\n") + 1
            ends = [i for i in (reply.find(c, m.end()) for c in ".!?\n") if i != -1]
            sentence = reply[start:m.start()] + reply[m.end():min(ends, default=len(reply))]
            if not _NOT_A_NEW_SAVE.search(sentence):
                return m.group(0)
    return None


def _memory_claim(reply: str, *, saved_memory: bool, any_tool_succeeded: bool) -> "str | None":
    if saved_memory:
        return None
    return _first_claim(reply, _MEMORY_CLAIM, None if any_tool_succeeded else _SAVE_CLAIM)


# "#1 Buy boxes — done. The list now shows 2 open tasks.": a real model on 2026-12-24, to "done with the boxes". It had only
# looked at the list. The next message, "not returning the keys anymore", got "#3 Return the keys — dropped" and no call at
# all. What is on the list is known here, so a thing said to be off it that is still on it is a claim, however it is worded.
# Words only the model is told (tools/runtime.format_result, agenda/tools.py), and an event's id as a listing prints it.
_NOTE_TO_MODEL = re.compile(
    r"\bTool \w+ (?:completed successfully|failed)\.|If the task needs another step, send the next|Do not write a result you were not given"
    r"|only the Summary above actually happened|\[cal_\w{8,}(?:@[\d-]+)?\]|say so only if they will be away from the computer")
_TODO_OFF = re.compile(r"\b(?:done|dropped|removed|ticked|checked|crossed|completed?|finished|deleted|cleared|struck|gone|taken|off)\b|[✓✔✅☑]|~~|\[x\]", re.I)
_TODO_STILL_ON = re.compile(
    r"\b(?:not|never|still|left|remain\w*|open|pending|until|once|when|if|after|before|already|earlier|next|to be|needs?|should|want|shall|would|could|can)\b|n't\b|\?", re.I)
_TODO_ADDED = re.compile(
    r"\b(?:added|put)\b[^.!?\n]{0,60}\b(?:to|on) (?:your|the) (?:to[- ]?do )?list\b"
    r"|\b(?:marked|ticked|crossed|checked|taken|took|removed|dropped)\b[^.!?\n]{0,60}\b(?:done|off|from (?:your|the) (?:to[- ]?do )?list)\b"
    r"|\b(?:on|off) your to[- ]?do list(?: now)?\s*[.!]", re.I)


# "Added drinks with Ravi on Friday 26 Dec at 8:00.", with no tool called at all: no word of a calendar in it, but something
# was put somewhere, at a time (2026-12-25).
_DID_CLAIM = re.compile(
    r"(?:^|(?<=[.!?\n] )|(?<=\n))\W*(?:(?:done|ok|okay|sure|all set|got it)\W+)?(?:i(?:'ve| have)\s+)?(?:just\s+)?"
    r"(?:added|scheduled|booked|moved|cancell?ed|deleted|removed|rescheduled)\b[^.!?\n]{0,90}?"
    r"(?:\bcalendar\b|\breminder\b|\bto[- ]?do\b|\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\btomorrow\b|\btonight\b|\b\d{1,2}(?::\d\d| ?[ap]m\b))", re.I)


# "I don't have a dinner event on your calendar", to "cancel dinner", with the dinner on it and no look taken.
_NOT_ON_CALENDAR = re.compile(
    r"\b(?:i|you|we) (?:don'?t|do not|can'?t|cannot|couldn'?t|could not|didn'?t|did not) (?:currently )?(?:have|see|find)\b[^.!?\n]{0,70}"
    r"\b(?:calendar|events?|appointments?|meetings?)\b"
    r"|\b(?:there(?:'s| is| are)|i see|you have|you've got) (?:no|nothing)\b[^.!?\n]{0,50}\b(?:on|in) (?:your|the) calendar\b"
    r"|\bthere (?:isn'?t|aren'?t) (?:an?|any)\b[^.!?\n]{0,50}\b(?:on|in) (?:your|the) calendar\b", re.I)


def _first_match(pattern: re.Pattern, reply: str) -> "str | None":
    m = pattern.search((reply or "").replace("’", "'"))
    return m.group(0) if m else None


def _todo_claim(reply: str) -> "str | None":
    """What the reply says it did to the to-do list, which was not touched in this turn."""
    from ..todos import service as todos
    try:
        left = todos.open_()
    except Exception:                                         # noqa: BLE001
        return None
    for line in re.split(r"(?<=[.!?])\s+|\n+", reply or ""):
        for t in left:
            named = re.search(rf"#{t['id']}\b|{re.escape(t['text'])}", line, re.I)
            if named:
                about = line[:named.start()] + line[named.end():]
                if _TODO_OFF.search(about) and not _TODO_STILL_ON.search(about):
                    return line.strip()[:160]
    return _first_claim(reply or "", _TODO_ADDED) if left or "list" in (reply or "") else None


def _how_on_the_list(claim: str) -> str:
    """How to do what was claimed of the to-do list, for a model that only said it. Not which: that was here for a day,
    written out from the claim, and "did everything except the landlord" had the landlord ticked with the rest, by a model
    that was told to (2026-12-25)."""
    from ..todos import service as todos
    left = todos.open_()
    named = any(re.search(rf"#{t['id']}\b|{re.escape(t['text'])}", claim, re.I) for t in left)
    if not named and not _TODO_ADDED.search(claim):
        return ""
    return (" On the user's to-do list, `todo` does it: done, drop (no longer needed, with why) or add, by number. Which of "
            "them it is, you decide, from what they said. Open now:\n" + (todos.lines(left) or "nothing"))


def _unbacked_claim(reply: str, conversation_id: str, *, acted_on_screen: bool,
                    used_desktop: bool, changed_document: bool,
                    saved_memory: bool = True, any_tool_succeeded: bool = True,
                    changed_agenda: bool = True, changed_todos: bool = True) -> "str | None":
    """The phrase in `reply` claiming something was done that no tool did this
    turn — a screen action while the desktop is in play, a note change
    while this conversation has a note, a calendar change, a change to the to-do list, or a memory save.
    Anything else is left alone."""
    reply = reply or ""
    m = None if acted_on_screen else _SCREEN_CLAIM.search(reply)
    if m and (used_desktop or _desktop_live(conversation_id)):
        return m.group(0)
    m = None if changed_document else _DOCUMENT_CLAIM.search(reply)
    if m and _has_workspace(conversation_id):
        return m.group(0)
    claim = None if changed_agenda else _first_claim(reply, _AGENDA_CLAIM, None if any_tool_succeeded or changed_todos else _DID_CLAIM)
    claim = claim or (None if changed_todos else _todo_claim(reply))
    if claim:
        return claim
    return _memory_claim(reply, saved_memory=saved_memory, any_tool_succeeded=any_tool_succeeded)


def _desktop_live(conversation_id: str) -> bool:
    try:
        from ..computer import session as sessions
        return bool(sessions.live(conversation_id))
    except Exception:
        return False


def _has_workspace(conversation_id: str) -> bool:
    try:
        return db.connect().execute(
            "SELECT 1 FROM turn_workspaces tw JOIN turns t ON t.id = tw.turn_id"
            " WHERE t.conversation_id = ? LIMIT 1", (conversation_id,)).fetchone() is not None
    except Exception:
        return False


def _via_gateway() -> bool:
    try:
        provider, _ = gateway.active_provider()
    except Exception:
        return False
    return getattr(provider, "kind", None) == "gateway"


def _on_ai_credits() -> bool:
    from ..account import admin_proxy
    from ..settings import models
    try:
        return models.active_name() == admin_proxy.CREDIT_PROFILE
    except Exception:                                         # noqa: BLE001 - no database yet
        return False


def _credits_rest(asked_of: "str | None") -> bool:
    from ..account import admin_proxy, controls
    return controls.rests("credits") and (asked_of == admin_proxy.CREDIT_PROFILE or not asked_of and _on_ai_credits())


def _served_locally() -> bool:
    try:
        provider, _ = gateway.active_provider()
    except Exception:
        return False
    if getattr(provider, "is_ollama", False):
        return True
    # The provider's own answer knows its catalogue kind. A gateway listens on
    # 127.0.0.1 and forwards to a cloud model, so the URL alone called every
    # empty cloud reply "the model on this computer" and sent people off to
    # shorten chats or load a bigger local model that was never involved.
    is_local = getattr(provider, "is_local", None)
    if isinstance(is_local, bool):
        return is_local
    base = str(getattr(provider, "base_url", "") or "")
    return any(h in base for h in ("127.0.0.1", "localhost", "[::1]"))


_TRY_AGAIN_IN = re.compile(r"try again in\s+(?:(\d+)h)?\s*(?:(\d+)m(?!s))?\s*(?:([\d.]+)s)?", re.IGNORECASE)


def _rate_limit_message(exc: Exception) -> str:
    """How long the provider said to wait, and whether it is a daily cap. Measured
    on Groq's free tier: "Give it a moment" was shown for a 23-minute wait on a
    used-up daily token limit, and for every turn after it."""
    failure = getattr(exc, "primnox_failure", None) or getattr(exc.__cause__, "primnox_failure", None)
    said = (getattr(failure, "message", "") or str(exc)).lower()
    wait = getattr(failure, "retry_after_s", None)
    if wait is None and (m := _TRY_AGAIN_IN.search(said)) and any(m.groups()):
        h, mins, secs = m.groups()
        wait = int(h or 0) * 3600 + int(mins or 0) * 60 + float(secs or 0)
    daily = any(k in said for k in ("per day", "(tpd)", "(rpd)", "daily"))
    lead = ("This model's daily limit with the provider is used up" if daily
            else "The provider is rate-limiting this key")
    if not wait:
        return f"{lead}. Give it a moment." if not daily else f"{lead}. Pick another model in Settings to keep going."
    rest = " Pick another model in Settings to keep going now." if daily or wait >= 120 else ""
    return f"{lead}. It says to try again in about {gateway.human_wait(wait)}.{rest}"


_OOM = re.compile(
    r"requires more system memory|out of memory|insufficient memory|unable to allocate"
    r"|failed to allocate|cudamalloc failed|not enough memory|\boom\b", re.I)
_SIZES = re.compile(r"memory \(([\d.]+ ?[KMGT]i?B)\) than is available \(([\d.]+ ?[KMGT]i?B)\)", re.I)
_NOT_PULLED = re.compile(r"""model ["'\\]*([^"'\\\s]+)["'\\]* not found, try pulling it""", re.I)
_LOADING = re.compile(r"loading model|model is loading|server busy|maximum pending requests", re.I)


def _local_model_problem(raw: str) -> tuple[str, str, bool] | None:
    """The errors local servers (Ollama, llama.cpp, LM Studio) give for a model
    that doesn't fit, isn't downloaded, or is still loading, said plainly."""
    if _OOM.search(raw):
        sizes = _SIZES.search(raw)
        need = (f" It needs {sizes.group(1)}; {sizes.group(2)} is free." if sizes else "")
        return ("model_unavailable",
                "This model doesn't fit in this computer's memory." + need +
                " Pick a smaller model, or close other apps and send it again.", False)
    if m := _NOT_PULLED.search(raw):
        name = m.group(1)
        return ("model_unavailable",
                f"The model {name} isn't downloaded on this computer. Run \"ollama pull {name}\" "
                "in a terminal, "
                "or pick another model in Settings.", False)
    if _LOADING.search(raw):
        return ("provider_unreachable",
                "The model is still loading or busy with another request. "
                "Try again in a moment.", True)
    return None


def _provider_request_id(exc: Exception) -> str:
    """The id the provider gave the failed request, from its response headers."""
    headers = getattr(exc, "headers", None)
    if not headers:
        return ""
    for name in ("request-id", "x-request-id", "x-openrouter-request-id", "cf-ray"):
        value = headers.get(name)
        if value:
            return str(value)[:100]
    return ""


def _without_older_half(messages: list[dict]) -> list[dict] | None:
    """The same request with the older half of its history gone, or None when
    there is no history to drop. System messages and the new prompt stay."""
    history = [i for i, m in enumerate(messages[:-1]) if m.get("role") != "system"]
    if not history:
        return None
    drop = set(history[:(len(history) + 1) // 2])
    # Never start the history on a reply whose question was dropped.
    for i in history[len(drop):]:
        if messages[i].get("role") == "user":
            break
        drop.add(i)
    return [m for i, m in enumerate(messages) if i not in drop]


def _classify(exc: Exception) -> tuple[str, str, bool]:
    """CRS §10.2 — map a provider failure to an actionable, honest error.

    `retryable` has to be truthful: a missing key and a rate limit are both
    failures, but only one of them is worth showing a retry button for.
    """
    # First: a benched route's message names the route, the last error and
    # the retry, and it may quote a 401 that is not Primnox's key to fix.
    if isinstance(exc, gateway.ProviderBenched):
        return "provider_unreachable", str(exc), True
    if isinstance(exc, gateway.PlanNotAllowed):
        return "model_unavailable", str(exc), False
    if isinstance(exc, (gateway.MirrorNotReady, gateway.MirrorHidesPictures)):
        return "privacy_not_ready", str(exc), True
    text = str(exc).lower()
    code = lambda c: re.search(rf"(?<!\d){c}(?!\d)", text) is not None
    # A break switches the credits' key off, which the provider tells like a wrong key: nothing in Settings puts that right.
    if (code("401") or code("402") or code("403")) and _on_ai_credits():
        from ..account import admin_proxy
        return "usage_limit", admin_proxy.credit_break(), False
    if "no api key is configured" in text:
        return "provider_auth", str(exc), False
    # Before any status-code check: an overflow message quotes token counts
    # ("you requested 8429 tokens") that would otherwise read as a 429 or 402.
    if "context" in text and ("length" in text or "window" in text) or "prompt is too long" in text:
        try:
            # The refusal usually names the real limit: keep it for the next turn.
            from ..models import context_probe, gateway as _gw
            context_probe.learn_from_error(*_gw.active_provider(), str(exc))
        except Exception:
            pass
        return "context_overflow", "This chat is too long for the model to read in one go. Shorten your message or remove files, or start a new chat.", False
    if code("401") or "unauthor" in text or "invalid_api_key" in text:
        return "provider_auth", "That API key was rejected. Check it in Settings.", False
    # 403 is a refusal, not a hiccup. Classifying it as retryable would show a
    # Retry button that can never succeed, which is exactly the dishonesty
    # §10.1.2 exists to prevent.
    if code("403") or "forbidden" in text:
        return ("provider_auth",
                "The provider refused this request (403). The key is reaching it but "
                "isn't allowed to use this model — check the key's permissions, or the "
                "base URL if you're going through a proxy.", False)
    # A model on this computer (tracker 7.3), before the hosted checks: "out
    # of memory" arrives as a 500 and "insufficient memory" matched quota.
    if local := _local_model_problem(str(exc)):
        return local
    if code("429") or "rate limit" in text:
        return "provider_rate_limited", _rate_limit_message(exc), True
    if code("402") or "quota" in text or "billing" in text or "insufficient" in text:
        return "provider_quota", "The provider says this account is out of credit or quota. Top it up with the provider, or pick another model in Settings.", False
    if code("404") or "model_not_found" in text:
        return "model_unavailable", "That model isn't available on this account. Pick another model in Settings.", False
    if any(code(c) for c in ("500", "502", "503", "504")) or any(w in text for w in ("bad gateway", "service unavailable", "gateway time")):
        return "provider_unreachable", "The provider is having trouble right now. Try again in a minute.", True
    # A proxy answering 200 with a non-JSON body lands here. V1 surfaced the raw
    # JSONDecodeError as a chat message from "Primnox"; naming it plainly is the
    # difference between an actionable failure and a baffling one.
    if "expecting value" in text or "jsondecode" in text:
        return ("provider_unreachable",
                "The provider returned a response that wasn't valid JSON — usually a "
                "proxy or gateway error page rather than the model.", True)
    # A timeout is not "unreachable": the provider was reached and did not
    # answer in time. On this machine that means the model is slow for it.
    if "no complete reply within" in text:
        # It answered, and was still going (usually thinking) at the deadline. This
        # read as "check your internet connection" (a free model, 2026-12-17).
        return ("provider_unreachable",
                "The model was still working on this when Primnox stopped waiting for it. "
                "Try again, or pick a quicker model.", True)
    if "timed out" in text or "timeout" in text:
        if _served_locally():
            return ("provider_unreachable",
                    "The model on this computer took too long to start answering — it may be "
                    "too large for this machine, or the conversation too long. Try a smaller "
                    "model or a new chat. Nothing was lost.", True)
        return "provider_unreachable", "The provider took too long to answer. Try again.", True
    if "urlopen" in text or "connection" in text:
        return "provider_unreachable", "Couldn't reach the model provider. Check your internet connection and try again.", True
    return "internal", "Something went wrong while writing this reply. Try again.", True


# Replies being written right now, and when the last one ended. The memory
# agent files queued memories with the same model, so it waits for quiet.
_replies_lock = threading.Lock()
_replies_running = 0
_last_reply_end = 0.0


def replies_in_progress() -> int:
    with _replies_lock:
        return _replies_running


def seconds_since_last_reply() -> float:
    with _replies_lock:
        return float("inf") if _last_reply_end == 0 else time.monotonic() - _last_reply_end


def _run_chat_taking_notes(self: Scheduler, job: dict) -> None:
    """A chat turn that accepts the user's notes while it runs (steering.py).

    Whatever it never read is announced as missed when it ends, and the
    client sends each as a follow-up message instead."""
    global _replies_running, _last_reply_end
    turn_id = job["turn_id"]
    steering.open_turn(turn_id)
    with _replies_lock:
        _replies_running += 1
    try:
        Scheduler._run_chat(self, job)
    except Exception as exc:
        # The model call fails its own turn (_stream_once). Anything else that
        # breaks would reach the worker loop, which fails only the JOB and
        # leaves the turn mid-flight: a spinner until the next restart.
        _routing_log.exception("turn %s crashed", turn_id)
        if turns.status_of(turn_id) not in (None, *turns.TERMINAL):
            code, message, retryable = _classify(exc)
            turns.fail(turn_id, code, message, retryable)
        self._finish(job["id"], "failed", error=f"{type(exc).__name__}: {exc}")
    finally:
        with _replies_lock:
            _replies_running = max(0, _replies_running - 1)
            _last_reply_end = time.monotonic()
        # "Allow for this turn" ends with the turn; the grants were kept for
        # the life of the process before.
        try:
            from ..tools.permissions import broker
            broker.forget_turn(turn_id)
        except Exception:                               # noqa: BLE001 — cleanup only
            pass
        tool_results.forget(turn_id)                    # what the tools read is needed no longer
        missed = steering.close(turn_id)
        if missed:
            try:
                conversation_id = json.loads(job["payload"]).get("conversation_id")
                for note in missed:
                    bus.emit("turn.note", {"note_id": note["id"], "text": note["text"],
                                           "status": "missed"},
                             conversation_id=conversation_id, turn_id=turn_id)
            except Exception:                           # noqa: BLE001 — a deleted chat has nowhere to say it
                _routing_log.debug("turn %s: missed notes not announced", turn_id, exc_info=True)


HANDLERS: dict[str, object] = {
    "chat.reply": _run_chat_taking_notes,
}


def register(kind: str, handler) -> None:
    """Services register their job kinds here (CRS §12.1).

    `asset.ocr`, `tool.python`, `context.build` and the rest arrive this way —
    the kernel coordinates, it does not grow a branch per capability.
    """
    if not any(kind.startswith(p) for p in
               ("chat.", "tool.", "asset.", "context.", "workspace.", "memory.", "maintenance.")):
        raise ValueError(f"job kind must be namespaced by service: {kind!r}")
    HANDLERS[kind] = handler


_wake = threading.Event()
scheduler = Scheduler()
