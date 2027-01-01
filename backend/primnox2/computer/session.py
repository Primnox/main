"""Control sessions — the live record of what the agent did to the desktop.

A session is a grant plus the log of everything done under it. The log is not
a debugging aid; it is the reason the feature is defensible. Actions taken in
somebody else's application cannot be rolled back in general — Primnox can
undo an edit to its own workspace, and cannot unsend a message — so the
compensating control is that every action is visible as it happens, in order,
with its result, and the session can be cut off mid-run.

Which is why an action is announced BEFORE it is attempted and its outcome
after. Emitting once on completion would mean the action that hangs, or the
one that crashes the target application, is the single action that never
appears in the timeline — the exact case where the user most needs to know
what was just done.

Three things live here that look like they belong elsewhere, and do not:

  The element ref table, because a ref is only meaningful against the tree it
  came from. Acting on `e12` from a read taken before a dialog opened would
  operate whatever now occupies that position, so a read replaces the table
  wholesale rather than merging into it.

  The undo journal, because reversibility is a property of a session's
  history rather than of an action type. `set_value` is undoable only if
  something captured what the value was first, and the only place that can
  happen is at the moment of the call.

  The recording, because a replayable step needs a selector that outlives the
  read it came from (`tree.selector_for`), and the session is what holds both
  the read and the action.

And one thing that looks like decoration and is not: the on-screen pointer
(`pointer.py`) is driven from `act`, because the timeline and the pointer are
the same guarantee told twice. The log says WHAT happened and is the record;
the pointer says WHERE, while it is happening, and is the part a user actually
notices from across a desk. Driving it from the call sites instead would mean
every new tool has to remember to — and the one that forgets is invisible,
which is precisely the failure the log exists to prevent.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, replace

from ..ids import new_id
from ..kernel.events import bus
from . import actions, cursor, glow, grants, input_watch, operations, pointer, presence, targets, tree, vision

# Sessions per conversation. Several are allowed — driving a browser and a
# spreadsheet in one task is a real thing to want — but not many. The user has
# to be able to follow a timeline that interleaves several applications, and
# past a handful nobody can.
MAX_SESSIONS = 4

# How many past reads keep their selectors, so a ref from an older read can be
# rebound rather than refused. Four is a judgement about what "the model is a
# little behind" looks like: a plan written against one read, executed across
# two or three more as dialogs open and close. Beyond that the model is not
# behind, it is talking about a different window, and rebinding a ref from
# fifteen reads ago would be honouring a claim nobody should still trust.
#
# 4 -> 32 on 2026-11-21. Reads are not only the model's: every verified click
# re-reads the window, so one 8-click Calculator batch ("7 7 9 + 5 4 6 =")
# moved the generation past 4 by its fifth click, and step 5 was refused as
# stale against a read the model had made seconds earlier. A rebind still
# requires the same role, name and ordinal in the current read and refuses
# otherwise, so depth does not license a guess.
REBIND_HISTORY = 32

# How many distinct reads a session remembers for "same as read N". A task
# reads a window a few dozen times at most; this only bounds a runaway.
READS_REMEMBERED = 64

_sessions: dict[str, dict[str, "Session"]] = {}
_lock = threading.RLock()


class Ambiguous(LookupError):
    """Several windows are under control and the call did not say which."""


# What a ref looks like: e12, c6, p3 — with or without its @read stamp,
# which parse_ref has already split off.
REF_SHAPE = re.compile(r"^[ecp]\d+$")
# Controls named in a "which one did you mean" answer.
NAMED_CHOICES = 12


def _named(elements, generation: int) -> str:
    return ", ".join(f"{e.qualified(generation)} {(e.name or e.role)!r}" for e in elements[:NAMED_CHOICES])


def _backend_of(ref: str) -> str:
    """Which read a ref came from. The prefix says so, which is what lets refs
    from all three reads be held at once without the model or this module
    having to remember which read produced which."""
    return "page" if ref.startswith("p") else "cua" if ref.startswith("c") else "window"


def _detached(snapshot: "tree.Snapshot | None") -> "tree.Snapshot | None":
    """The same read with its live COM controls dropped.

    A Snapshot holds one COM object per element so that patterns can be
    operated without re-finding anything. That is right for the CURRENT read
    and wrong for a kept one: an element in a previous read cannot be operated
    — the whole reason it is previous is that the window moved on — so holding
    its control keeps a handle open on something nobody will ever call.
    """
    if snapshot is None:
        return None
    return tree.Snapshot(
        handle=snapshot.handle, title=snapshot.title,
        truncated=snapshot.truncated, generation=snapshot.generation,
        elements=[replace(e, control=None) for e in snapshot.elements])


@dataclass
class Verification:
    """What a verifier established about an action's EFFECT.

    Three outcomes, and the middle one is the point:

      confirmed    the expected state was observed
      unconfirmed  nothing could be observed — no verifier, or the read failed
      contradicted the state WAS read, and it is not what the action claimed

    Collapsing `unconfirmed` into `confirmed` is the bug this exists to end:
    `type_into` reported "set Text editor to 'PRIMNOX WAS HERE'" while typing
    into a different window of the same name, because the operation returning
    without raising was taken as proof it worked. It is not. A tool that says
    "done" when it cannot tell is worse than one that says "I could not check".

    `confidence` describes the quality of the EVIDENCE, not a model's belief:
    an exact value readback is 0.99 because the control was asked and answered,
    and no amount of the model feeling sure moves it.
    """
    effect: str
    confidence: float
    evidence: list
    detail: str = ""

    @staticmethod
    def unavailable(why: str) -> "Verification":
        return Verification("unconfirmed", 0.0, [], why)

    def as_payload(self) -> dict:
        return {"effect": self.effect, "confidence": round(self.confidence, 3),
                "evidence": self.evidence, "detail": self.detail}


class Reversal:
    """One undoable step: what it was, and how to put it back.

    Only some actions can produce one. A click cannot: pressing Send has no
    inverse, and pretending otherwise is worse than admitting it, because a
    model told "undo is available" will take risks on that basis.
    """
    __slots__ = ("description", "restore")

    def __init__(self, description: str, restore) -> None:
        self.description = description
        self.restore = restore


class Session:
    """One approved window and everything done to it."""

    def __init__(self, grant: grants.Grant, target: targets.Target, *,
                 conversation_id: str, turn_id: "str | None") -> None:
        self.id = new_id("cua")
        self.grant = grant
        self.target = target
        self.conversation_id = conversation_id
        self.turn_id = turn_id
        self.snapshot: "tree.Snapshot | None" = None
        # The read before this one, so a re-read can report the delta instead
        # of the whole tree. Held detached; see `_detached`.
        self.previous: "tree.Snapshot | None" = None
        # The same pair for the page inside a browser window, read over CDP.
        # Kept alongside the window rather than replacing it: the page has the
        # content, the window has the tabs and the address bar.
        self.page: "tree.Snapshot | None" = None
        self.previous_page: "tree.Snapshot | None" = None
        # And again for the Cua Driver's view of the same window. A third pair
        # rather than a replacement for the first, on the same reasoning: the
        # native walk and the driver's walk are both real and they do not always
        # agree — the driver reaches surfaces UIA hands us nothing for, and this
        # package's own read carries per-element capability the driver does not
        # report. Holding both lets a turn use whichever answered.
        self.cua: "tree.Snapshot | None" = None
        self.previous_cua: "tree.Snapshot | None" = None
        # Which read the current snapshot is. Counted per session and never
        # reset, so a ref from generation 3 is distinguishable from the ref
        # with the same number in generation 4 for the life of the window.
        self.generation = 0
        # Selectors for the last few reads, so a stale ref can be REBOUND
        # instead of merely refused: {generation: {ref: selector}}. Selectors
        # only, never snapshots — a snapshot holds live COM controls, and
        # keeping four of those alive per session is a handle leak with a
        # timer on it.
        self._selectors: dict[int, dict[str, dict]] = {}
        # What each read showed, so a read that shows exactly what an earlier
        # one did can say so: {fingerprint: generation}. See `seen_before`.
        self._reads_seen: dict[int, int] = {}
        # Reads the model has made since its last action here, for the
        # "reading without acting" note (tools/computer.py READS_BEFORE_NUDGE).
        self.reads_since_action = 0
        self.route_note = ""
        self.log: list[dict] = []
        self.reversals: list[Reversal] = []
        self.recording: "list[dict] | None" = None
        # How the most recent ref was resolved, for provenance. Set by
        # `element`, consumed by `act` — an action that operated a REBOUND
        # element is a materially different claim from one that operated
        # exactly what the model named, and the log has to be able to say so.
        self.last_resolution: "dict | None" = None
        self.closed = False
        self._lock = threading.RLock()

    # ── The timeline ────────────────────────────────────────────────────────

    def _emit(self, kind: str, payload: dict) -> None:
        try:
            bus.emit(kind, {"session_id": self.id, **payload},
                     conversation_id=self.conversation_id, turn_id=self.turn_id)
        except Exception:
            # A session must not die because its narration failed. The action
            # log below is the durable record; the event stream is the live
            # view of it.
            pass

    def record(self, kind: str, description: str, *, status: str,
               detail: str = "", provenance: "dict | None" = None) -> dict:
        entry = {
            "id": new_id("act"), "kind": kind, "description": description,
            "status": status, "detail": detail, "at": time.time(),
        }
        if provenance:
            entry["provenance"] = provenance
        with self._lock:
            self.log.append(entry)
        self._emit("computer.action", entry)
        return entry

    def provenance(self, route: "str | None") -> dict:
        """Where this action came from and how it was delivered.

        A log that says "clicked Save" answers what happened and nothing about
        whether to believe it. Three facts change how the same sentence should
        be read, and none of them are recoverable afterwards:

          the ROUTE — a pattern invocation that fails means the control
          changed; a coordinate click that fails usually means only that
          something moved. Same sentence, opposite diagnosis.

          the RESOLUTION — whether the element operated is the one the model
          named, or one the runtime rebound to after the ref went stale.
          Rebinding is correct and quiet, and it is still a substitution; a
          replay that goes wrong three steps later starts here.

          the GENERATION — which read the window was on. Two actions against
          "the same" ref in different generations are two different actions.
        """
        with self._lock:
            resolution, self.last_resolution = self.last_resolution, None
            generation = self.generation
        record = {
            "generation": generation,
            # The session, not the grant — a Grant is authority over a window
            # and several sessions can hold one over time, so the session id is
            # what makes an entry attributable to a single approved run.
            "session_id": self.id,
            "scope": self.grant.scope,
            "target": {"handle": self.target.handle, "pid": self.target.pid,
                       "title": self.target.title},
        }
        if route:
            record["route"] = route
            record["rung"] = actions.RUNGS.get(route, "?")
        if resolution:
            record["resolution"] = resolution
        return record

    def act(self, kind: str, description: str, operation, *,
            reversal: "Reversal | None" = None, step: "dict | None" = None,
            at: "tuple[int, int] | None" = None,
            route: "str | None" = None,
            verify=None):
        """Announce, run, then report — in that order, always.

        `operation` returns a human sentence describing what happened, which
        becomes the settled description. The provisional one is what the user
        sees while it runs, so it is phrased as an intention.

        `at` is where on screen this is happening, if anywhere: the pointer
        goes there first, so it is already sitting on the control at the
        moment the control is operated. Actions with no place — a keystroke
        goes to a window, not to a point — pass nothing and leave the pointer
        where it was, which is honest: moving it somewhere arbitrary would
        show the user a location that means nothing.
        """
        self.reads_since_action = 0
        grants.require(self.grant, grants.ACT, self.target)
        presence.into_view(self.target.hwnd)            # the work moved here from another window
        # Captured BEFORE the operation runs, because `element()` set it and
        # the operation may resolve another ref before this one finishes.
        origin = self.provenance(route)
        # The side-effect class, narrowed by what this call actually
        # established. `operations` declares a click IRREVERSIBLE because the
        # application decides what a click means; a click on a toggle whose
        # prior state was captured really is reversible, and the caller
        # passing a reversal is the evidence for that. Recorded rather than
        # inferred later, because the reversal exists only at this moment.
        try:
            origin["side_effect"] = operations.Operation(kind).side_effect(
                reversal_captured=reversal is not None)
        except operations.UnknownVerb:
            pass
        if at is not None:
            self.point_at(at)
            origin["at"] = list(at)
        started = self.record(kind, description, status="running",
                              provenance=origin)
        try:
            result = operation()
        except Exception as exc:
            self._resolve(started, "failed", description, str(exc))
            raise
        self.grant.actions_used += 1
        # Only after the action succeeded. A reversal for something that never
        # happened would put the window back to a state it never left.
        if reversal is not None:
            with self._lock:
                self.reversals.append(reversal)
        if step is not None and self.recording is not None:
            with self._lock:
                self.recording.append(step)

        # Ask what actually happened, rather than inferring it from the fact
        # that nothing threw. A verifier that itself fails leaves the action
        # UNCONFIRMED, never confirmed and never failed: losing the check is
        # not evidence either way, and pretending otherwise in either direction
        # is how a caller ends up trusting a claim nobody tested.
        outcome = Verification.unavailable("no verifier for this action")
        if verify is not None:
            try:
                outcome = verify() or outcome
            except Exception as exc:                    # pragma: no cover
                outcome = Verification.unavailable(
                    f"the check itself failed ({exc})")

        settled = result or description
        if outcome.effect == "contradicted":
            # It ran and did not take. Reporting "done" here is precisely the
            # failure this whole path exists to prevent.
            self._resolve(started, "failed", settled, outcome.detail,
                          verification=outcome)
            raise actions.ActionFailed(
                f"{settled} — but the change did not take: {outcome.detail}")

        self._resolve(started, "done", settled, verification=outcome)

        # The model reads the returned sentence, not the event payload, so the
        # caveat has to travel in the sentence. A confirmed write and one that
        # could not be checked must not read identically — that identity IS
        # the false-success bug, restated at the point the model consumes it.
        if outcome.effect == "confirmed":
            return settled
        return f"{settled} — NOT VERIFIED ({outcome.detail})"

    def point_at(self, at: "tuple[int, int]") -> None:
        """Put the on-screen pointer on the thing about to be acted on.

        Never raises, and never delays the action by more than the time it
        takes to hand off a coordinate: the glide runs on the overlay's own
        thread. A machine that will not give us the overlay — a session with
        no desktop, a locked workstation — loses the picture and keeps the
        feature, which is the right way round. Losing the click because the
        decoration failed would not be.
        """
        try:
            cursor.show(at[0], at[1])
        except Exception:                                # pragma: no cover
            pass

    def settle(self, entry: dict, status: str, description: str, detail: str = "") -> None:
        """Settle a record announced as running that `act` does not settle —
        a batch, which is several actions rather than one."""
        self._resolve(entry, status, description, detail)

    def _resolve(self, entry: dict, status: str, description: str,
                 detail: str = "", verification: "Verification | None" = None) -> None:
        with self._lock:
            entry.update(status=status, description=description, detail=detail,
                         resolved_at=time.time())
            if verification is not None:
                entry.update(verification.as_payload())
        self._emit("computer.action", entry)

    # ── Reading ─────────────────────────────────────────────────────────────

    def _stamp(self, snapshot: tree.Snapshot) -> tree.Snapshot:
        """Give a read its generation and file its selectors.

        Shared by both backends deliberately. A window read and a page read
        advance the SAME counter, because "how far behind is this ref" is one
        question about one session — two counters would make `e4@7` and `p2@7`
        two different sevens, and a model holding both would have no way to
        know which of its refs had gone stale.
        """
        with self._lock:
            self.generation += 1
            snapshot.generation = self.generation
            self._selectors.setdefault(self.generation, {}).update(
                {e.ref: tree.selector_for(snapshot, e)
                 for e in snapshot.elements})
            for old_generation in sorted(self._selectors)[:-REBIND_HISTORY]:
                self._selectors.pop(old_generation, None)
        return snapshot

    def seen_before(self, fingerprint: tuple, generation: int) -> "int | None":
        """The read that showed exactly this before, if one did; this read is
        remembered as the latest to show it.

        Measured on 2026-09-25: 14 of 87 tool calls in the recorded app runs
        were exact repeats, most of them reads of a window nothing had
        touched — a small model re-reads to reassure itself, and every read
        looks new because its refs carry a new generation. Saying "same as
        read N" is the fact it was looking for.
        """
        key = hash(fingerprint)
        with self._lock:
            earlier = self._reads_seen.pop(key, None)
            self._reads_seen[key] = generation
            while len(self._reads_seen) > READS_REMEMBERED:
                self._reads_seen.pop(next(iter(self._reads_seen)))
        return earlier

    def read_page(self) -> tree.Snapshot:
        """The web page inside a browser window, read over its own protocol.

        A separate read from `read_tree` rather than a replacement for it,
        because the two see different things and both are real: the page has
        the content, the window has the address bar, the tabs and the back
        button. A model asked to open a new tab needs the second one.

        Refs are `p1`, `p2` and so on — the prefix is what makes the two
        readable together. `e3@7` and `p3@7` are unambiguous, so the model can
        hold refs from both and act on either without either the model or the
        runtime having to remember which read produced which.
        """
        grants.require(self.grant, grants.READ, self.target)
        self.target = targets.resolve(self.grant.handle)
        from . import chromium

        snapshot = chromium.read(self.target)
        for index, element in enumerate(snapshot.elements, 1):
            element.ref = f"p{index}"
        with self._lock:
            self.previous_page = _detached(self.page)
            self.page = self._stamp(snapshot)
        self.record("read", f"read {len(snapshot.elements)} page elements from "
                            f"{self.target.title}", status="done")
        return snapshot

    def read_cua(self) -> tree.Snapshot:
        """The same window, walked by the Cua Driver instead of in-process.

        Refs are `c1`, `c2`, on the same reasoning that makes page refs `p1`:
        the prefix is what lets a model hold refs from more than one backend at
        once without either it or this class having to remember which read
        produced which. `e3@7`, `p3@7` and `c3@7` are three different elements
        and they go stale together, because all three are stamped by the one
        generation counter below.

        Worth having even though `read_tree` reads the same window, because the
        two do not fail in the same places. A window whose snapshot comes back
        `blind` — a game, a custom-drawn app, anything shipping no UIA provider
        — is not blind to the driver's pixel path, and a machine that is not
        Windows has no `read_tree` at all.
        """
        grants.require(self.grant, grants.READ, self.target)
        self.target = targets.resolve(self.grant.handle)
        from . import cua

        snapshot = cua.read(self.target)
        for index, element in enumerate(snapshot.elements, 1):
            element.ref = f"c{index}"
        with self._lock:
            self.previous_cua = _detached(self.cua)
            self.cua = self._stamp(snapshot)
        self.record("read", f"read {len(snapshot.elements)} elements from "
                            f"{self.target.title} via the Cua Driver",
                    status="done")
        return snapshot

    def read_tree(self) -> tree.Snapshot:
        grants.require(self.grant, grants.READ, self.target)
        self.target = targets.resolve(self.grant.handle)   # confirm still ours
        snapshot = tree.read(self.target)
        with self._lock:
            # Kept for the diff, stripped of live controls. A Snapshot holds a
            # COM object per element; hanging on to a whole previous one per
            # session is a handle leak, and the diff needs none of it — only
            # what each element WAS.
            self.previous = _detached(self.snapshot)
            self.snapshot = self._stamp(snapshot)
        self.record("read", f"read {len(snapshot.elements)} elements from "
                            f"{self.target.title}", status="done")
        return snapshot

    def capture(self, whole: bool = False):
        grants.require(self.grant, grants.READ, self.target)
        self.target = targets.resolve(self.grant.handle)
        image = vision.capture(self.target, whole=True) if whole else vision.capture(self.target)
        self.record("capture", f"captured {self.target.title} "
                               f"({image.width}×{image.height})", status="done")
        return image

    def _read_named(self, backend: str) -> "tree.Snapshot | None":
        return {"page": self.page, "cua": self.cua}.get(backend, self.snapshot)

    def snapshot_for(self, ref: str) -> "tree.Snapshot | None":
        """The read a ref belongs to, by its prefix.

        Anything that turns an element back into a selector has to count its
        ordinal within the read the element came from. Measured on 2026-09-18:
        `type_into` and `click_element` built their selector from the native
        read unconditionally, which is `None` whenever Primnox is configured to
        read through the Cua Driver, so both crashed on every call.
        """
        parsed, _ = tree.parse_ref(ref)
        with self._lock:
            return self._read_named(_backend_of(parsed))

    def _by_name(self, name: str) -> tree.Element:
        """A control named where its ref should be: `click_element(ref="Music")`.

        Small models do this (measured: a 9B in Spotify, 2026-09-26) and were
        told only "there is no element 'Music'" with a list of bare refs —
        nothing to connect the name to, so the next step was another read.
        One actionable control with exactly that name is what was meant; more
        than one is a question, answered with names beside the refs.
        """
        wanted = name.strip().casefold()
        with self._lock:
            reads = [self._read_named(b) for b in ("cua", "window", "page")]
            generation = self.generation
        for snapshot in reads:
            if snapshot is None:
                continue
            found = [e for e in snapshot.actionable() if (e.name or "").strip().casefold() == wanted]
            if len(found) == 1:
                self.last_resolution = {"ref": found[0].ref, "resolved": "by name",
                                        "generation": generation}
                return found[0]
            if found:
                raise LookupError(
                    f"{len(found)} controls here are called {name!r}: {_named(found, generation)}. "
                    "Use the ref of the one you mean.")
        known = next((s for s in reads if s is not None), None)
        choices = _named(known.actionable(), generation) if known is not None else ""
        raise LookupError(
            f"{name!r} is not a ref, and nothing in this window's last read is called that. "
            "Refs look like e12@4. "
            + (f"Controls here include: {choices}." if choices else "Read the window first."))

    def element(self, ref: str) -> tree.Element:
        """Resolve a ref against the CURRENT read, rebinding it if it is stale.

        The old contract was "refs are only valid against the read that
        produced them", which is true and was enforced by nothing: `e12` from
        two reads ago resolves perfectly well against this read, to whatever
        happens to be twelfth now. The window moving on did not make the ref
        fail, it made it point somewhere else — a silent misclick that then
        verifies clean, because the wrong control really did get set.

        Stamping the read closes that. A ref carries the generation it came
        from, so an older one is *detectable*, and the runtime does the obvious
        thing with it: look up what that ref meant at the time (role, name,
        ordinal) and find that same thing in the current read. Save is still
        Save after a dialog opens, even though it is no longer twelfth.

        Rebinding is deliberately quiet. The model does not get a turn spent
        on "your ref expired, here is the tree again" for something the
        runtime can settle from what it already knows; it gets the element.
        What it does NOT get is a guess — if the selector finds nothing, this
        raises, because "I could not find what you meant" and "here is
        something else" are not close together.
        """
        parsed, stamp = tree.parse_ref(ref)
        if not REF_SHAPE.match(parsed):
            return self._by_name(parsed)
        backend = _backend_of(parsed)
        with self._lock:
            snapshot = self._read_named(backend)
            generation = self.generation
            history = dict(self._selectors)

        if snapshot is None:
            raise LookupError({
                "page": "This page has not been read yet, so 'p' refs mean "
                        "nothing. Call read_page first.",
                "cua": "This window has not been read through the Cua Driver "
                       "yet, so 'c' refs mean nothing. Read it again — the "
                       "refs you were given belong to whichever read produced "
                       "them.",
                "window": "This window has not been read yet, so element refs "
                          "mean nothing. Call read_window first, then act on a "
                          "ref it returned.",
            }[backend])

        if stamp is not None and stamp > generation:
            # There has never been a read that high. Either the model invented
            # the ref or it belongs to a different window; both are worth
            # refusing rather than rounding down to the current read.
            raise targets.Stale(
                f"{ref!r} names read {stamp} of this window, but there have "
                f"only been {generation}. Read the window and use a ref from "
                "that read.")

        if stamp is None or stamp == generation:
            element = snapshot.by_ref(parsed)
            if element is not None:
                self.last_resolution = {"ref": parsed, "resolved": "direct",
                                        "generation": generation}
                return element
            available = _named(snapshot.actionable(), generation)
            raise LookupError(
                f"There is no element {parsed!r} in the last read of this "
                f"window. Actionable ones were: {available or 'none'}. Read "
                "the window again if it has changed.")

        # Stale, and recent enough to still know what it meant.
        selector = history.get(stamp, {}).get(parsed)
        if selector is None:
            raise targets.Stale(
                f"{ref!r} is from read {stamp}; this window is now at read "
                f"{generation} and read {stamp} is no longer remembered. Read "
                "the window again.")
        element = tree.resolve_selector(snapshot, selector)
        if element is None:
            name = selector.get("name") or "(unlabelled)"
            raise targets.Stale(
                f"{ref!r} was {selector.get('role')} {name!r} at read {stamp}, "
                f"and there is nothing matching it in the current read "
                f"(read {generation}). The window has changed. Read it again "
                "and act on what is there now.")
        self.last_resolution = {
            "ref": parsed, "resolved": "rebound", "generation": generation,
            "from_generation": stamp, "now": element.ref,
            "selector": {k: v for k, v in selector.items()
                         if k in ("role", "name", "ordinal")},
        }
        return element

    # ── Undo ────────────────────────────────────────────────────────────────

    def undo(self) -> str:
        """Reverse the most recent reversible action, or say why not.

        Deliberately narrow. Only actions that captured their prior state get
        a reversal, so this never guesses — the alternative, sending Ctrl+Z
        and hoping, belongs to the application's own undo stack and is offered
        as that rather than dressed up as this.
        """
        grants.require(self.grant, grants.ACT, self.target)
        with self._lock:
            reversal = self.reversals.pop() if self.reversals else None
        if reversal is None:
            raise LookupError(
                "Nothing done in this window can be undone by Primnox. Only "
                "changes that captured their previous state are reversible — "
                "setting a field's text, flipping a toggle. Clicking a button "
                "is not: the application has already done whatever it does, "
                "and there is no inverse to send it. If the application has "
                "its own undo, press_keys with ctrl+z asks IT to undo, which "
                "is a different thing and worth saying plainly to the user.")

        started = self.record("undo", f"undo {reversal.description}",
                              status="running")
        try:
            result = reversal.restore()
        except Exception as exc:
            self._resolve(started, "failed", f"undo {reversal.description}",
                          str(exc))
            raise
        self._resolve(started, "done", result or f"undid {reversal.description}")
        return result or f"undid {reversal.description}"

    # ── Recording ───────────────────────────────────────────────────────────

    def start_recording(self) -> None:
        with self._lock:
            self.recording = []

    def stop_recording(self) -> list[dict]:
        with self._lock:
            steps, self.recording = self.recording or [], None
        return steps

    def close(self, reason: str = "finished") -> dict:
        with self._lock:
            if self.closed:
                return self.summary()
            self.closed = True
        # Off screen the moment the authority ends. A pointer still sitting
        # over someone's spreadsheet after the grant expired would be claiming
        # a presence that no longer exists.
        try:
            pointer.release()
            if not live_elsewhere(self):
                cursor.hide()
                input_watch.unwatch()
                glow.release()
                presence.out_of_view()
        except Exception:                                # pragma: no cover
            pass
        self._emit("computer.session.ended", {
            "handle": self.grant.handle, "label": self.grant.label,
            "reason": reason, "actions": self.grant.actions_used,
        })
        return self.summary()

    def summary(self) -> dict:
        with self._lock:
            entries = list(self.log)
        return {
            "session_id": self.id, "handle": self.grant.handle,
            "window": self.grant.label, "scope": self.grant.scope,
            "closed": self.closed, "actions": self.grant.actions_used,
            "remaining_s": self.grant.remaining_s(),
            "undoable": len(self.reversals),
            "log": entries,
        }


# ── Lifecycle ───────────────────────────────────────────────────────────────

def open_session(target: targets.Target, scope: str, *, conversation_id: str,
                 turn_id: "str | None", ttl_s: int = grants.DEFAULT_TTL_S) -> Session:
    """Start a session on a window, or replace that window's existing one."""
    grant = grants.Grant(handle=target.handle, label=target.label(),
                         scope=scope, ttl_s=ttl_s)
    session = Session(grant, target, conversation_id=conversation_id,
                      turn_id=turn_id)

    with _lock:
        held = _sessions.setdefault(conversation_id, {})
        # Expired sessions are swept here rather than by a timer: this is the
        # only moment the count matters, and a background reaper would be a
        # thread whose entire job is to notice something that can be checked
        # for free at the one point of contention.
        for handle, existing in list(held.items()):
            if existing.closed or existing.grant.expired():
                if not existing.closed:
                    existing.close("expired")
                held.pop(handle, None)

        previous = held.get(target.handle)
        if previous is None and len(held) >= MAX_SESSIONS:
            oldest = min(held.values(), key=lambda s: s.grant.granted_at)
            oldest.close("superseded")
            held.pop(oldest.grant.handle, None)
        held[target.handle] = session

    if previous is not None and not previous.closed:
        # Re-approving the SAME window replaces its grant rather than stacking
        # a second one, so the timeline keeps one story per window.
        previous.close("reopened")

    # Held Esc takes control back while any window is under control; a new
    # approval is the user handing it over again.
    _taken_back.pop(conversation_id, None)
    _listen()
    input_watch.watch(on_escape=take_back_control)
    glow.hold(still_in_control=anything_under_control)
    # Before the page hears of it: the panel takes the corner that hides least of the window, and a minimised one is nowhere.
    presence.into_view(target.hwnd, again=True)

    session._emit("computer.session.started", {
        "handle": target.handle, "label": grant.label, "scope": scope,
        "process": target.process, "ttl_s": ttl_s,
        "bounds": list(target.bounds),
    })
    return session


TAKE_BACK_REASON = "the user held Esc to take back control"
_taken_back: dict[str, float] = {}


def take_back_control() -> None:
    """Let go of every window at once: the user held Esc.

    Microsoft Teams' "Take back control", for an agent. Every session in every
    conversation closes, and the conversations remember it, so the model's
    next desktop call is told why rather than being invited to ask again.
    """
    with _lock:
        held = [(cid, s) for cid, sessions in _sessions.items() for s in sessions.values()
                if not s.closed]
    for conversation_id, session in held:
        _taken_back[conversation_id] = time.time()
        session.close(TAKE_BACK_REASON)


# Control is lent for one reply. The user, on 2026-09-25: "the glow won't go
# after task completion" — the grant ran on for its five idle minutes after
# the answer, so the screen said Primnox was in control when it had finished.
# A follow-up message asks for the window again, as after Stop.
TURN_ENDS = frozenset({"turn.completed", "turn.failed", "turn.cancelled"})
_listening = False


def _on_event(event: dict) -> None:
    if event.get("kind") in TURN_ENDS and event.get("conversation_id"):
        close_all("the reply finished", conversation_id=event["conversation_id"])


def _listen() -> None:
    global _listening
    with _lock:
        if _listening:
            return
        _listening = True
    from ..kernel.events import bus
    bus.subscribe(_on_event)


def take_back(conversation_id: str) -> int:
    """The "Take back control" button on a window's timeline in the chat: let
    go of every window this conversation controls, and remember it, as
    holding Esc does. Returns how many windows were let go."""
    _taken_back[conversation_id] = time.time()
    return close_all("the user took back control", conversation_id=conversation_id)


def taken_back(conversation_id: "str | None") -> bool:
    """Whether the user took control back in this conversation and has not
    handed a window over again since."""
    return bool(conversation_id) and conversation_id in _taken_back


def live_elsewhere(closing: "Session") -> bool:
    """Whether any other window is still under control, in any conversation.
    There is one cursor on screen, and it stays while any of them is."""
    with _lock:
        others = [s for held in _sessions.values() for s in held.values() if s is not closing]
    return any(not s.closed and not s.grant.expired() for s in others)


def anything_under_control() -> bool:
    """Whether any window is still under control, in any conversation.

    A grant runs out after five minutes without an action, and nothing closes
    it at that moment, so the cursor, the Esc watch and the glow would carry
    on for a window Primnox no longer holds. Asked by the glow every half
    second, so here is where a run-out grant is closed.
    """
    with _lock:
        held = [s for sessions in _sessions.values() for s in sessions.values() if not s.closed]
    for session in held:
        if session.grant.expired():
            session.close("expired")
    return any(not s.closed for s in held)


def live(conversation_id: str) -> list[Session]:
    """Every session still holding authority, oldest first."""
    with _lock:
        held = list(_sessions.get(conversation_id, {}).values())
    alive = []
    for session in held:
        if session.closed:
            continue
        if session.grant.expired():
            session.close("expired")
            continue
        alive.append(session)
    return sorted(alive, key=lambda s: s.grant.granted_at)


def current(conversation_id: str, handle: "str | None" = None) -> "Session | None":
    """The session a call meant.

    With one window under control the handle is optional, because requiring
    it would make the common case wordier for no benefit. With several it is
    required, and the failure is `Ambiguous` rather than a guess — picking
    the most recent would eventually click Send in the wrong application.
    """
    alive = live(conversation_id)
    if handle:
        exact = next((s for s in alive if s.grant.handle == handle), None)
        if exact is not None:
            return exact
        # A TITLE, because `control_window` accepts one and the model has no
        # reason to think the other tools do not.
        #
        # Measured in the running app, and it is the worst shape a refusal can
        # take. The model opened Arc by handle, then called
        # `read_window{"window": "Arc"}` — reusing the name it had just been
        # shown working — and was told "That window is not under control.
        # Currently controlled: Claude", naming a DIFFERENT session that
        # happened to still be open from earlier. The message was true, useless,
        # and pointed away from the fix, so the model reissued the identical
        # call four times before the step budget ended the turn.
        #
        # `_resolve_window` already settled this for `control_window`; the
        # session lookup never got it. Matching here rather than there because
        # the question is "which of MY sessions did you mean", and the answer
        # has to come from the grants actually held — resolving against every
        # window on the desktop would happily name one nobody approved.
        if not handle.startswith("win_"):
            needle = handle.casefold()
            named = [s for s in alive
                     if needle in (s.target.title or "").casefold()
                     or needle in (s.grant.label or "").casefold()]
            if len(named) == 1:
                return named[0]
            if len(named) > 1:
                raise Ambiguous(
                    f"{handle!r} matches more than one window under control: "
                    + "; ".join(f"{s.grant.label} ({s.grant.handle})" for s in named)
                    + ". Pass the handle to say which one you mean.")
        return None
    if len(alive) == 1:
        return alive[0]
    if len(alive) > 1:
        raise Ambiguous(
            "More than one window is under control right now: "
            + "; ".join(f"{s.grant.label} ({s.grant.handle})" for s in alive)
            + ". Pass the window handle to say which one you mean.")
    return None


def close_session(conversation_id: str, handle: "str | None" = None,
                  reason: str = "finished") -> "dict | None":
    session = current(conversation_id, handle)
    if session is None:
        return None
    summary = session.close(reason)
    with _lock:
        _sessions.get(conversation_id, {}).pop(session.grant.handle, None)
    return summary


def close_all(reason: str = "shutdown",
              conversation_id: "str | None" = None) -> int:
    """Drop grants. Called on shutdown, and available as a panic stop.

    Authority over the user's desktop must not survive the process that was
    exercising it — a grant is a live thing, not a stored preference.
    """
    with _lock:
        if conversation_id is None:
            groups = list(_sessions.values())
            _sessions.clear()
        else:
            groups = [_sessions.pop(conversation_id, {})]
    closed = 0
    for group in groups:
        for session in group.values():
            if not session.closed:
                session.close(reason)
                closed += 1
    return closed
