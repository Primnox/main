"""The thread that keeps this PC and the account's store on the web the same.

One thread, for one account: the person who is signed in and said yes. Each round it takes what changed there, then sends what
changed here. It looks at its own log every two seconds, which costs nothing, and asks the server every twenty while Primnox
is being used, every two minutes otherwise, and at once when a browser says that it has saved something (live.py).

Nothing a person does waits for it, and it raises nothing: what went wrong is kept as a word (`state`), which Settings puts
into a sentence (routes.py).
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from ..account import controls
from ..remote.connector import server_url
from ..storage import db
from . import arrive, choice, keys, live, seal, server, shape, state

log = logging.getLogger("primnox2.sync")

LOOK_S = 2.0                    # how often the log here is looked at
ASK_S, ASK_IDLE_S = 20.0, 120.0
IN_USE_S = 300.0                # used in the last five minutes
LATER_S = (5.0, 15.0, 60.0, 300.0)          # after a failure, longer each time
FULL_S = 3600.0
# So many chats deleted there in one go, and that much of all that is here, are asked about first: it may be a mistake, or
# somebody else in the account, and there is no way back from it.
MANY, MUCH = 10, 0.25
AT_ONCE = 60                    # records made and sealed before the first of them goes


class Waits(Exception):
    """For the person to say something."""


class Worker:
    def __init__(self, home: Path, user_id: str, *, api: "server.Server | None" = None, listen: bool = True):
        from ..account import identity
        self.home, self.user_id = Path(home), user_id
        self.api = api or server.Server(server_url(), lambda: identity.access_token(self.home), lambda refused: identity.renewed_token(refused, self.home))
        self.key: "bytes | None" = None
        # starting, ok, sending, needs_passphrase, signed_out, offline, full, locked, many_gone, resting
        self.state = "starting"
        self.last: "float | None" = None        # when both sides last agreed
        self.left = 0                           # still to be sent
        self._listen = listen
        self._live: "live.Live | None" = None
        self._wake, self._stop = threading.Event(), threading.Event()
        self._thread: "threading.Thread | None" = None
        self._used = time.monotonic()
        self._asked = -1e9                      # when the server was last asked
        self._ask_now = False
        self._failures, self._not_before = 0, 0.0
        self._full_until = 0.0
        self._sent_line = 0
        self.going = 0                          # chats that were deleted there, while it is asked about them
        self._gone: "bool | None" = None        # what the person said to that

    # ── lifecycle ────────────────────────────────────────────────────────────
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="primnox2-sync", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 10.0) -> None:
        self._stop.set()
        self._wake.set()
        if self._live:
            self._live.stop()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout)
        if self._thread is None or not self._thread.is_alive():
            self.api.close()                    # else it is in the middle of a request, and ends after it

    def poke(self) -> None:
        """The person is here: ask the server now, and more often for a while."""
        self._used = time.monotonic()
        self._ask_now = True
        self._not_before = 0.0 if self.state != "full" else self._not_before
        self._wake.set()

    def heard(self) -> None:
        """A browser has saved something."""
        self._ask_now = True
        self._wake.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.round()
            except Exception:                   # noqa: BLE001 - the next round is another try
                log.exception("a round of syncing broke off")
                self._later("offline")
            self._wake.wait(LOOK_S)
            self._wake.clear()
        db.close_connection()                   # Windows can't lock a database that a thread left open

    # ── one round ────────────────────────────────────────────────────────────
    def round(self, *, whole: bool = False) -> bool:
        """What is due now, or everything (`whole`, for the first time and for tests). Whether anything was done."""
        now = time.monotonic()
        if now < self._not_before and not whole:
            return False
        if controls.rests("sync"):              # Primnox's team stopped it for everybody. Nothing is lost: it goes on from here
            self.state = "resting"
            return False
        try:
            db.connect()
        except Exception:                       # noqa: BLE001 - the vault is locked, or no database yet
            self.state = "locked"
            return False
        try:
            if self.key is None:
                if not self._open():
                    return False
                whole = True
            every = ASK_S if now - self._used < IN_USE_S else ASK_IDLE_S
            did = False
            if whole or self._ask_now or now - self._asked >= every:
                self._ask_now = False
                self._asked = now
                self._take()
                did = True
            if self._stop.is_set():
                return did
            did = self._send() or did
            self._failures = 0
            if did or self.state != "full":
                self.last = time.time()
            if self.state != "full":
                self.state = "ok"
            return did
        except server.Refused as no:
            self._refused(no)
            return False
        except Waits:
            self._not_before = time.monotonic() + LATER_S[-1]
            return False

    def _refused(self, no: server.Refused) -> None:
        if no.why == "busy":
            self._not_before = time.monotonic() + no.wait
            return
        self._later("signed_out" if no.why == "signed_out" else "offline")

    def _later(self, word: str) -> None:
        self.state = word
        self._not_before = time.monotonic() + LATER_S[min(self._failures, len(LATER_S) - 1)]
        self._failures += 1

    # ── the key ──────────────────────────────────────────────────────────────
    def _open(self) -> bool:
        """The key to the account's store: kept from the last time, by the built-in passphrase, or from the person."""
        row = self.api.vault()
        if row is None:
            _, made = seal.new_vault()
            self.api.make_vault(made)
            # Read back, not assumed: a browser may have made one in the same moment, and the later of the two is the vault.
            row = self.api.vault()
            if row is None:
                raise server.Refused("server")
        kept = keys.load(self.user_id)
        if kept is not None and seal.fits(row, kept) is not False:
            return self._use(kept)
        try:
            return self._use(seal.open_vault(row))
        except seal.SealError:
            self.state = "needs_passphrase"
            self._not_before = time.monotonic() + LATER_S[-1]
            return False

    def unlock(self, said: str) -> bool:
        """With their own passphrase, or the 24 recovery words. False when it is neither."""
        row = self.api.vault()
        if row is None:
            return True
        for how in ((seal.open_vault_with_words, seal.open_vault) if seal.looks_like_words(said) else (seal.open_vault,)):
            try:
                key = how(row, said)
            except seal.SealError:
                continue
            self._use(key)
            self.state = "starting"
            self._not_before = 0.0
            self.poke()
            return True
        return False

    def _use(self, key: bytes) -> bool:
        keys.save(self.user_id, key)
        state.begin(self.user_id, seal.name_of(key))
        self.key = key
        if self._listen and self._live is None:
            self._live = live.Live(self.home, self.user_id, key, self.heard)
            self._live.start()
        return True

    # ── from there ───────────────────────────────────────────────────────────
    def _take(self) -> None:
        from ..memory import service
        after = state.cursor(self.user_id)
        if state.to_read_again(self.user_id) and not service.is_paused():
            state.passed_over(self.user_id, False)
            after = 0
        rows, reached = self.api.since(after)
        if reached < after and self._started_over():
            self._another_key()
        if not self._ask_about(rows):
            return
        got = arrive.take(self.user_id, self.key, rows)
        if got.unread and not got.opened and (after == 0 and not got.known or self._started_over()):
            # Not one of them opens: this isn't the key any more, whatever the vault said.
            self._another_key()
        if got.missed:                          # asked for again from there. What was taken is known by then, and passed over
            reached = min(got.missed) - 1
        elif after == 0:
            state.wait_no_more(self.user_id)
        elif got.again:                         # its replies are somewhere before it
            reached, self._ask_now = 0, True
        state.reached(self.user_id, reached)
        if got:
            _tell(got)

    def _started_over(self) -> bool:
        """Has the web's store been emptied since this began, and another vault made for it? It was only looked at as Primnox
        opened: until the next time a PC went on from a place in a count that had begun again, and sent what no browser could open."""
        row = self.api.vault()
        return row is None or seal.fits(row, self.key) is False

    def _another_key(self) -> None:
        """The next round looks at the vault again, and with another key everything here is sent (`state.begin`)."""
        keys.forget(self.user_id)
        self.key = None
        if self._live:                          # what it says and hears is sealed with that key too
            self._live.stop()
            self._live = None
        raise server.Refused("server")

    def _ask_about(self, rows: "list[dict]") -> bool:
        """May these be taken? Not while so many of the chats here would go with them that the person has to say so."""
        gone = [r["id"] for r in rows if r.get("deleted") and r["id"].startswith("conv_")]
        here = {r["id"] for r in db.connect().execute("SELECT id FROM conversations")}
        gone = [cid for cid in gone if cid in here]
        self.going = 0
        if len(gone) < MANY or len(gone) < MUCH * len(here):
            return True
        if self._gone is None:
            self.going, self.state = len(gone), "many_gone"
            raise Waits
        if self._gone is False:                 # they stay, and go back there
            told = {r["id"]: int(r["ts"]) for r in rows}
            for cid in gone:
                state.drop_chat(self.user_id, cid)
                state.keep(self.user_id, [(cid, cid, told[cid], "", "sent", 0)])
            rows[:] = [r for r in rows if r["id"] not in set(gone)]
        self._gone = None
        return True

    def about_the_gone(self, here_too: bool) -> None:
        self._gone = here_too
        self.going = 0
        self.poke()

    # ── to there ─────────────────────────────────────────────────────────────
    def _send(self) -> bool:
        line = state.changed()
        full = time.monotonic() < self._full_until
        if not line or full and line == self._sent_line:
            self.left = self.left if line else 0
            return False
        # With the account full only what came since the last look: what is waiting for room would be sealed again every two seconds.
        waiting = state.waiting(self._sent_line if full else 0)
        order = _in_order(list(waiting))
        self.left = len(order)
        sent = False
        for i in range(0, len(order), AT_ONCE):
            if self._stop.is_set():
                break
            some = order[i:i + AT_ONCE]
            with shape.one_look():
                rows, done, held = self._made(some, waiting)
            state.keep(self.user_id, held)
            if rows:
                if self.state != "full":
                    self.state = "sending"
                head, went, full = self._put(rows, full)
                state.keep(self.user_id, [(r["id"], r["conversation_id"], r["ts"], r["says"], "gone" if r["deleted"] else r["how"], r["theirs"]) for r in went])
                state.drop_turns(self.user_id, [r["id"] for r in went if r["deleted"] and r["kind"] == "conv"])
                done += [r["id"] for r in went]
                sent = sent or bool(went)
                if head and self._live:
                    self._live.say({"p": head})
            state.looked_at(done, line)
            self.left -= len(some)
        self._sent_line = line
        if full:
            if self.state != "full":
                self._full_until = time.monotonic() + FULL_S
            self.state, self.left = "full", len(state.waiting())
        elif self.state == "full":
            self.state = "ok"
        self._never(line)
        return sent

    def _made(self, ids: "list[str]", waiting: "dict[str, int]") -> "tuple[list[dict], list[str], list[tuple]]":
        """Of these: the sealed records to send, those there is nothing to do about, and what is to be written down of them."""
        rows, done, held = [], [], []
        for rid in ids:
            had = state.known(self.user_id, rid)
            on_account = had is not None and had["how"] == "sent"
            try:
                said = shape.body(self.user_id, rid)
            except shape.Stays:
                if not on_account:                  # what went before it came to stay here is left where it is
                    held.append((rid, None, had["ts"] if had else 0, "", "stays", 0))
                done.append(rid)
                continue
            except shape.TooLarge:
                held.append((rid, None, had["ts"] if had else 0, had["says"] if had else "", "sent" if on_account else "large", 0))
                done.append(rid)
                continue
            if said is None:                        # gone here
                chat = had["conversation_id"] if had else None
                if not on_account or shape.kind_of(rid) == "turn" and state.known(self.user_id, chat or "") is None:
                    done.append(rid)
                    continue
                if shape.kind_of(rid) == "turn" and not _there(chat):
                    done.append(rid)                # its chat is gone, and that says it all
                    continue
                rows.append(self._row(rid, chat, max(state.now_ms(), had["ts"] + 1), None, "", had["theirs"]))
                continue
            says = shape.says(self.key, said)
            if on_account and had["says"] == says:
                done.append(rid)
                continue
            ts = max(waiting.get(rid) or state.now_ms(), had["ts"] + 1) if had else shape.own_time(rid, said)
            row = self._row(rid, shape.chat_of(rid, said), ts, said, says, had["theirs"] if had else 0)
            if len(row["body"]) > server.MOST_BODY and shape.kind_of(rid) == "turn":
                row = self._row(rid, row["conversation_id"], ts, shape.lighter(said), says, row["theirs"])
            if len(row["body"]) > server.MOST_BODY:
                held.append((rid, None, ts, says, "sent" if on_account else "large", 0))
                done.append(rid)
                continue
            rows.append(row)
        return rows, done, held

    def _row(self, rid: str, chat: "str | None", ts: int, said: "dict | None", says: str, theirs: int) -> dict:
        kind = shape.kind_of(rid)
        return {"id": rid, "kind": kind, "conversation_id": rid if kind == "conv" else chat if kind == "turn" else None, "ts": int(ts), "deleted": said is None,
                "body": None if said is None else seal.seal_record(self.key, kind, rid, said), "says": says, "how": "sent", "theirs": theirs}

    def _put(self, rows: "list[dict]", full: bool) -> "tuple[int, list[dict], bool]":
        """As many requests as it takes. With the account full only what was deleted goes, which makes room for the rest."""
        head, went = 0, []
        gone, rest = [r for r in rows if r["deleted"]], [r for r in rows if not r["deleted"]]
        for batch in _batches(gone):
            head = max(head, self._one(batch, went))
            full = False                            # there may be room now
        for batch in _batches(rest):
            if full:
                break
            try:
                head = max(head, self._one(batch, went))
            except server.Refused as no:
                if no.why != "full":
                    raise
                full = True
        return head, went, full

    def _one(self, batch: "list[dict]", went: "list[dict]") -> int:
        """The server refuses a whole batch for one record that it won't take: split until that one is found, and pass it over."""
        wire = [{k: r[k] for k in ("id", "kind", "conversation_id", "ts", "deleted", "body")} for r in batch]
        try:
            head = self.api.put(wire)
        except server.Refused as no:
            if no.why != "refused":
                raise
            if len(batch) == 1:
                log.warning("the web's server refused a record (%s)", batch[0]["kind"])
                went.append({**batch[0], "how": "refused", "deleted": False})
                return 0
            half = len(batch) // 2
            return max(self._one(batch[:half], went), self._one(batch[half:], went))
        went += batch
        return head

    def _never(self, line: int) -> None:
        """"Don't save this", said here of a chat that can be gone on with there: the web's memory is told as well."""
        marks = state.marks(self.user_id)
        ours = [r["what"] for r in db.connect().execute(
            "SELECT k.what FROM memory_kept_out k JOIN sync_records s ON s.id = k.what AND s.user_id = ? AND s.how = 'sent' WHERE k.kind = 'chat'", (self.user_id,))]
        new = [cid for cid in ours if cid not in marks["never"]]
        if not new or self.state == "full":
            return
        marks["never"] = [*marks["never"], *new]
        had = state.known(self.user_id, "set_memread")
        row = self._row("set_memread", None, max(state.now_ms(), had["ts"] + 1 if had else 0), marks, "", 0)
        went: "list[dict]" = []
        self._one([row], went)
        state.keep_marks(self.user_id, marks)
        state.keep(self.user_id, [("set_memread", None, row["ts"], "", "sent", 0)])


def _there(conversation_id: "str | None") -> bool:
    return bool(conversation_id) and db.connect().execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone() is not None


def _in_order(ids: "list[str]") -> "list[str]":
    """Projects and facts first, which are small and few; then the chats, the newest first, each with its replies: when the
    account has no more room, or the lid is closed, the ones that matter most are there."""
    c = db.connect()
    at = {r["id"]: r["updated_at"] for r in c.execute("SELECT id, updated_at FROM conversations")}
    chat = {i: i for i in ids if i.startswith("conv_")}
    turns = [i for i in ids if i.startswith("turn_")]
    for k in range(0, len(turns), 500):
        some = turns[k:k + 500]
        chat |= {r["id"]: r["conversation_id"] for r in c.execute(f"SELECT id, conversation_id FROM turns WHERE id IN ({','.join('?' * len(some))})", some)}

    def place(rid: str):
        if rid.startswith("set_art_"):
            return (2, 0, "", 1, rid)
        if rid.startswith("set_"):
            return (0, 0, "", 0, rid)
        cid = chat.get(rid, "")
        return (1, -at.get(cid, 0), cid, rid.startswith("turn_"), rid)
    return sorted(ids, key=place)


def _batches(rows: "list[dict]") -> "list[list[dict]]":
    out: "list[list[dict]]" = []
    size = 0
    for r in rows:
        big = len(r["body"] or "") + 250
        if not out or size + big > server.MOST_BYTES or len(out[-1]) >= server.MOST_RECORDS:
            out.append([])
            size = 0
        out[-1].append(r)
        size += big
    return out


def _tell(got: arrive.Arrived) -> None:
    """The open window reads its list again, and the chat it shows if that is one of these."""
    from ..kernel.events import bus
    bus.emit("chats.synced", {"chats": sorted(got.chats)[:500], "gone": sorted(got.gone)[:500], "list": got.list_changed, "memory": got.memory}, scope="ambient")


# ── the one worker this process runs ─────────────────────────────────────────
_current: "Worker | None" = None
_guard = threading.RLock()


def current() -> "Worker | None":
    return _current


def signed_in(home: Path) -> "str | None":
    from ..account import state as account
    try:
        return (account.load(home).get("account") or {}).get("user_id")
    except account.StateError:
        return None


def apply(home: Path) -> None:
    """Run for whoever is signed in and said yes, and for nobody else."""
    global _current
    with _guard:
        user = signed_in(home)
        if _current is not None and user is None:
            keys.forget(_current.user_id)       # signed out: the next one at this PC doesn't find it
        want = user if choice.of(home, user) else None
        if _current is not None and _current.user_id != want:
            _current.stop(3.0)
            _current = None
            try:
                state.end()
            except Exception:                   # noqa: BLE001 - locked: the next one to start writes it down
                log.info("syncing ended with the database closed")
        if want and _current is None:
            _current = Worker(home, want)
            _current.start()


def shutdown() -> None:
    """Primnox closes. What changes until it opens again is written down all the same."""
    global _current
    with _guard:
        if _current is not None:
            _current.stop(3.0)
            _current = None
