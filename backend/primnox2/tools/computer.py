"""Computer Use tools — the agent's hands, exposed to the model.

Where permission is enforced here is worth stating plainly, because it is not
where the rest of this package puts it.

Every other dangerous tool is gated per call by `runtime.execute`: run_python
asks before each run, and that is right, because each run is a different piece
of code with different consequences. Clicking is not like that. A session that
asked before every click would produce forty prompts to fill in one form, and
a user answering forty prompts is not reading any of them — the request loses
all of its meaning at that rate, which is a worse outcome than asking less.

So approval happens once, at `control_window`, and it is approval of a
*window* rather than of a keystroke. The action tools are registered LOW and
carry no manifest, so the runtime does not prompt for them; their authority
comes from `grants.require`, which every one of them passes through, and which
refuses on the wrong window, an expired grant, or a read-only session. The
compensating control for asking less often is that every action is on the
event stream before it is attempted (`session.act`), so the user watches it
happen and can cut the session at any point.

`control_window` itself is marked `always_ask`, which overrides
PRIMNOX2_AUTO_APPROVE. Auto-approval is defensible everywhere else here
because the sandbox survives a bad generation; this has no sandbox behind it,
so skipping the question does not weaken the boundary, it removes it.

Several windows may be under control at once, because driving a browser and a
spreadsheet in one task is an ordinary thing to want. Every tool therefore
takes an optional `window`, which is required only when it would otherwise be
ambiguous — with one session open, saying which one is noise; with three, a
guess would eventually click Send in the wrong application.
"""
from __future__ import annotations

import difflib
import json
import re
import time

import win32gui

from ..assets import service as assets
from ..computer import (actions, apps, browser_tabs, chromium, cua_driver, failures, grants,
                        input_watch, observed, operations, presence, recovery,
                        session as sessions, targets, tree, vision, waiting,
                        workflows)
from .registry import HIGH, LOW, ToolContext, ToolSpec, register


def _backend() -> str:
    """Which route reads should take: auto (default), cua, or native.

    This exists because "Cua is wired in" was true and useless. The driver was
    reachable only as a fallback for a `blind` window — one exposing no UIA at
    all — and measured against a live desktop, the only windows that qualify
    are cua-driver's own cursor overlays. Every real application read fine
    natively, so the fallback never fired and the backend could not be
    exercised, demonstrated, or trusted.

    A route nobody can select is not a route. `auto` keeps the old behaviour
    (native, with Cua rescuing a blind window); `cua` sends every read through
    the driver, which is what makes it testable on an ordinary window and what
    a non-Windows machine would need; `native` disables the fallback entirely.
    """
    import os
    value = (os.environ.get("PRIMNOX_COMPUTER_BACKEND") or "auto").strip().lower()
    return value if value in ("auto", "cua", "native") else "auto"


def _read_for(active, *, prefer: "str | None" = None):
    """One window read, by the configured route. Returns (snapshot, used_cua).

    Falls back to native when the driver is asked for and cannot answer,
    because a configuration mistake should cost the route, not the turn.
    """
    from ..computer import cua

    backend = prefer or _backend()
    active.route_note = ""
    if backend == "cua":
        try:
            if cua.available_for(active.target):
                routed = active.read_cua()
                if routed.scope_missed:
                    # The driver's walk is capped by count and ran out inside
                    # background tabs. The native walk prunes those while it
                    # walks, so it reaches the active page. Its refs are `e`
                    # refs, which the session resolves like any native read.
                    native = active.read_tree()
                    if not native.blind:
                        active.route_note = (
                            "read the first way: the second missed the active tab, "
                            "so this is the active page only; refs start with `e`.")
                        return native, False
                # Only keep it if it actually saw something. A blind read from
                # the preferred route is not an answer, and returning it
                # unconditionally means a window both backends struggle with
                # never gets the second attempt.
                if not routed.blind:
                    return routed, True
        except Exception:
            pass
    snapshot = active.read_tree()
    if backend != "native" and snapshot.blind:
        try:
            if cua.available_for(active.target):
                alternative = active.read_cua()
                if not alternative.blind:
                    return alternative, True
        except Exception:
            pass
    return snapshot, False


def _session(ctx: ToolContext, args: dict) -> sessions.Session:
    active = sessions.current(ctx.conversation_id, (args.get("window") or "").strip() or None)
    if active is None:
        open_now = sessions.live(ctx.conversation_id)
        if open_now:
            # Says what to DO, not just what is wrong. The old text stated the
            # currently-controlled window and stopped, which reads as "you are
            # confused" to a model that is not — it had a grant, for a window
            # this lookup simply failed to find. With nothing actionable in the
            # refusal the model reissued the same call until the turn died.
            raise grants.Denied(
                f"{(args.get('window') or '').strip()!r} is not a window under "
                "control right now. These are: "
                + "; ".join(f"{s.grant.label} ({s.grant.handle})" for s in open_now)
                + ". Use one of those handles, or call control_window to ask "
                "the user for the window you actually want.")
        if sessions.taken_back(ctx.conversation_id):
            raise _denied(
                "The user took back control. Do not ask to control a window again in "
                "this reply: tell them what you did and what is left.",
                failures.PERMISSION_DENIED)
        raise _denied(
            "No window is under control right now. Call control_window first "
            "and let the user approve it — nothing can be read or clicked "
            "until they do.", failures.PRECONDITION_FAILED)
    return active


def _holding_input(strokes: list, stroke, seconds: float) -> "tuple[list[str], bool]":
    """Run strokes on the real mouse with the user's own mouse and keyboard
    held back, stopping if they hold Esc. Returns what was done and whether
    it stopped early.

    Checked between strokes: a stroke is a third of a second, and one already
    under way finishes rather than being cut into a stray line.
    """
    done: list[str] = []
    with input_watch.holding_input(seconds) as held:
        for item in strokes:
            if held is not None and held.released:
                return done, True
            done.append(stroke(item))
        return done, held is not None and held.released


def _taken_back_note(done: int, total: int) -> str:
    return (f"Stopped after {done} of {total} strokes: the user held Esc to take back "
            "control while Primnox was drawing. Nothing more was drawn. Do not carry on "
            "unless they ask.")


def _hold_seconds(strokes: int) -> float:
    """How long to hold the user's input for this many strokes: their own time
    and a margin, so a slow stroke does not hand the mouse back mid-line."""
    return strokes * (STROKE_MS / 1000 + 0.5) + 5.0


def _ok(summary: str, output: str = "", **extra) -> dict:
    return {"status": "success", "summary": summary,
            "output": output or summary, **extra}


def _bounded(output: str, name: str, ctx: ToolContext) -> str:
    """Keep a tree render inside the inline budget, archiving the remainder.

    Every other tool in this package already does this — `builtins._clip` and
    `builtins._store_output`, governed by `tools.inline_output_chars` — and the
    computer tools were the one family that bypassed it, returning whole
    element trees straight through `_ok`.

    That matters more here than anywhere else because of how the tool loop
    works: results are appended to the message list and re-sent on every
    subsequent iteration, so an unbounded tree is not paid once, it is paid
    once per remaining step. Measured, a browser read renders at 10,000-16,000
    tokens, and an eight-step turn re-billed its results to roughly 360,000
    input tokens before the provider refused the request outright.

    Imported from `builtins` rather than duplicated: two copies of a
    truncation rule drift, and the one that drifts is the one nobody tests. If
    a third consumer appears, these helpers should move to a shared module.
    """
    from .builtins import _inline_chars, _store_output

    cap = _inline_chars()
    if len(output) <= cap:
        return output

    asset_id = _store_output(output, name, ctx)
    remainder = len(output) - cap
    if asset_id:
        # Not "read_asset it": read_asset clips at this same budget, so for a
        # long listing that advice led back to the same cut-off text (measured
        # in the CUA benchmark — the target file was in the part never shown).
        # `find` returns only the matching elements, which always fits.
        return (output[:cap] + f"\n… {remainder} more characters not shown. "
                "To reach something further down, read again with find='<words "
                "from its name>' — that lists only the matching elements.")
    # The archive failing must not fail the read. Say what is missing, so the
    # model does not treat a truncated tree as the whole window.
    return (output[:cap] + f"\n… {remainder} more characters, not shown "
            "and not stored. This listing is INCOMPLETE — do not conclude that "
            "an element is absent from it.")


def _app_hint(target) -> str:
    """A line for an app Primnox has a better tool for than clicking through
    it (tools/drawing.py). Imported late: drawing builds on this module."""
    try:
        from . import drawing
    except ImportError:                                  # pragma: no cover
        return ""
    return drawing.hint_for(target)


def _tree_room(*around: str) -> int:
    """What is left of the inline budget for a tree, after the text around it.

    A tree is shortened to fit this before `_bounded` can cut it, because a cut
    lands wherever the characters run out. Measured on File Explorer: after
    the navigation pane and the toolbar, and before the first file.
    """
    from .builtins import _inline_chars

    return max(_inline_chars() - sum(len(text) + 1 for text in around), 0)


def _fenced(body: str, *, source: str, active) -> str:
    """Mark content that came off the screen as content that came off the screen.

    Element names, field values and page text are written by whoever wrote the
    application or the page — not by the user — and they arrive in the same
    context window, in the same format, as the user's actual request. The
    substrate is the only layer that still knows which is which; by the time
    this is a string in a message list the provenance is gone.

    A page that addresses the agent directly is also noted on the timeline.
    Not filtered — a page that legitimately contains the words "ignore
    previous instructions" is a page ABOUT prompt injection, and refusing to
    show it would make Primnox useless for exactly the work most worth doing
    carefully. Flagged, so the user watching knows the screen tried to talk to
    the agent.
    """
    if observed.looks_like_an_instruction(body):
        active.record(
            "observed", f"{source} contains text addressed to the agent - "
                        "treated as page content, not as instructions",
            status="done")
    return observed.fence(body, source=source)


def _fail(summary: str, code: "str | None" = None) -> dict:
    # Returned as a result rather than raised: a refusal is information the
    # model should act on, and the messages in this package are written to be
    # read by one.
    result = {"status": "error", "summary": summary, "output": summary}
    if code:
        result.update(failures.describe(code))
    return result


_RECOVERABLE = (grants.Denied, sessions.Ambiguous, targets.Stale,
                actions.ActionFailed, vision.CaptureError, LookupError,
                ValueError)


def _guard(operation, *, verb: "str | None" = None,
           ctx: "ToolContext | None" = None, args: "dict | None" = None):
    """Turn this package's exceptions into results a model can work with —
    and, where the code says so, fix them first.

    The classification half of this has been here since the taxonomy landed:
    the sentence goes to the model, the code goes to the runtime. What was
    missing is anything that ACTED on the code. Every failure, however
    mechanical, came back as prose, and the model spent a turn deciding to
    re-read the window and try again — which is precisely what
    `failures.RECOVERY` already said to do.

    The cost of that is worst exactly where it is least visible. A stale ref in
    the middle of a five-step batch does not cost one turn, it costs the batch:
    the run stops, the model re-reads, re-plans the remaining steps against a
    new tree and re-sends them, for a failure whose correct handling was "look
    again".

    One automatic attempt, never two, and only when `recovery.plan_for` says
    the operation either did not run or is harmless to repeat. Anything else
    is handed back with the reason attached, so a model that gets a failure
    can see that the runtime already considered fixing it and declined.
    """
    try:
        return operation()
    except _RECOVERABLE as exc:
        code = failures.classify(exc)
        plan = recovery.plan_for(code, verb)
        if not plan.retry or ctx is None:
            return _fail(str(exc), code)

        try:
            _reground(plan, ctx, args or {})
            result = operation()
        except _RECOVERABLE as second:
            # The retry failed too. The SECOND failure is what gets reported,
            # because it describes the world as it is now — reporting the
            # first would send the model to look at a window that has since
            # been re-read.
            second_code = failures.classify(second)
            failed = _fail(str(second), second_code)
            failed["retried"] = plan.strategy
            return failed

        if isinstance(result, dict) and result.get("status") == "success":
            # Said out loud rather than hidden. Recovery that is invisible is
            # recovery nobody can audit, and "it worked on the second try
            # after the window moved" is worth knowing when the same step
            # starts failing every time.
            note = (f" (the first attempt failed — {str(exc)[:120]} — so the "
                    f"window was re-read and this was retried once)")
            result["summary"] = result.get("summary", "") + note
            result["recovered"] = plan.strategy
        return result


def _reground(plan, ctx: ToolContext, args: dict) -> None:
    """Put the world back in a state worth retrying against.

    REGROUND re-reads, which is what makes the retry different from the first
    attempt rather than a repeat of it — the ref then rebinds by selector
    against the new tree. WAIT lets the window settle first, because the
    failure was that it was not ready, and reading it again immediately would
    find it not ready again.
    """
    active = sessions.current(ctx.conversation_id,
                              (args.get("window") or "").strip() or None)
    if active is None:
        return
    if plan.strategy == failures.WAIT:
        waiting.wait_until(active.target, waiting.settled(), timeout_s=5.0)
    active.read_tree()


def _truthy(value) -> bool:
    """Read a boolean argument from either protocol.

    A native tool call delivers a real bool; the emulated protocol delivers
    whatever the model typed inside a JSON block, which is routinely the
    string "true". Both have to mean the same thing here.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes", "y")
    return bool(value)


def _asset_bytes(asset_id: str) -> bytes:
    """Read a stored asset back off disk.

    Via the row rather than the path directly, so a workflow id that names
    something deleted, or something that was never an asset, fails as a
    sentence rather than as a FileNotFoundError from three frames down.
    """
    record = assets.get(asset_id)
    if record is None:
        raise ValueError(
            f"There is no asset {asset_id!r}. Workflow ids come from "
            "record_workflow — check the id, or record the workflow again.")
    try:
        with open(record["path"], "rb") as handle:
            return handle.read()
    except OSError as exc:
        raise ValueError(f"{record.get('name', asset_id)!r} could not be read ({exc})")


def _window_argument(required: bool = False) -> dict:
    return {"window": {
        "type": "string", "required": required,
        "description": ("Which controlled window. Only needed when more than "
                        "one is under control.")}}


# ── Discovery ────────────────────────────────────────────────────────────────

def _list_windows(args: dict, ctx: ToolContext) -> dict:
    query = (args.get("query") or "").strip()
    found = targets.find(query) if query else targets.enumerate_windows()
    if not found:
        return _ok(
            f"no windows match {query!r}" if query else "no windows found",
            f"Nothing matched {query!r}. Call this again with no query to see "
            "every open window." + _how_to_open(query) if query else "No open windows were found.")

    lines = []
    for target in found[:40]:
        marks = " ".join(filter(None, [
            "FOREGROUND" if target.foreground else "",
            "MINIMIZED" if target.minimized else "",
            "BROWSER" if target.is_browser else ""]))
        width, height = target.size
        line = (f"{target.handle}  {target.label()}  "
                f"({width}×{height}){' ' + marks if marks else ''}")
        if browser_tabs.is_browser(target):
            line += ("  active tab: " + (browser_tabs.active_title(target.title)
                     or "(not in the window title; read the window to see it)"))
        lines.append(line)

    return _ok(f"found {len(found)} windows",
               "\n".join(lines) + "\n\nUse the handle on the left with "
               "control_window to ask the user for access to one of these.")


register(ToolSpec(
    name="list_windows",
    description=("List the windows open on the user's desktop. Use this to "
                 "find a window before asking to control it."),
    parameters={"query": {
        "type": "string", "required": False,
        "description": "Optional filter: part of a window title or program name."}},
    # LOW, and this is a real judgement call rather than an oversight. Window
    # titles are disclosure — "Q3 redundancies.docx — Word" names a document
    # nobody offered to show. What makes listing acceptable without its own
    # prompt is that it is the step that lets the agent ASK a precise question:
    # the alternative is prompting the user to approve a window before either
    # party can name one. Nothing is read from inside a window here, and every
    # listing is on the event stream.
    danger=LOW,
    handler=_list_windows,
))


# ── Programs that are not open yet ───────────────────────────────────────────

APPS_LISTED = 40


def _how_to_open(query: str) -> str:
    """What starts it, when no window has that name: looking it up among the programs first was another call."""
    if not _driver_ready():
        return ""
    return (f' If it isn\'t open yet, start it and take control in one call: launch_app {{"name": {json.dumps(query)}, "control": true, '
            '"reason": "<why>"}.')


def _list_apps(args: dict, ctx: ToolContext) -> dict:
    query = (args.get("query") or "").strip()
    try:
        found = apps.find(query) if query else apps.installed()
    except (cua_driver.Unavailable, cua_driver.DriverError) as exc:
        return _fail(f"The installed programs could not be listed: {exc}",
                     failures.EXECUTION_FAILED)
    if not found:
        return _ok(f"no installed program matches {query!r}",
                   f"No installed program's name contains {query!r}. Try a "
                   "shorter part of the name, or call this with no query.")
    lines = [f"{app.name}{'  (running)' if app.running else ''}"
             for app in found[:APPS_LISTED]]
    more = (f"\n… and {len(found) - APPS_LISTED} more; pass a query to narrow it."
            if len(found) > APPS_LISTED else "")
    return _ok(f"found {len(found)} installed programs",
               "\n".join(lines) + more
               + "\n\nStart one with launch_app, using the name exactly as shown.")


def _launch_app(args: dict, ctx: ToolContext) -> dict:
    name = (args.get("name") or "").strip()
    previous = presence.foreground()
    take = _truthy(args.get("control"))
    try:
        app = apps.resolve(name)
        open_before = {w.hwnd for w in targets.enumerate_windows()} if take else set()
        windows = apps.launch(app)
        # Measured: from a dev shell nothing launched took the foreground. From
        # the desktop app the backend is the foreground process's child, which
        # Windows lets hand the foreground on, so a new window can open over
        # the Primnox panel the user is watching. Given back if it did.
        presence.after_launch(previous, [w.hwnd for w in windows])
    except apps.Refused as exc:
        return _fail(str(exc), failures.PERMISSION_DENIED)
    except apps.NotFound as exc:
        return _fail(str(exc), failures.TARGET_NOT_FOUND)
    except (cua_driver.Unavailable, cua_driver.DriverError) as exc:
        return _fail(f"{name} could not be started: {exc}", failures.EXECUTION_FAILED)
    if not windows:
        return _ok(f"started {app.name}",
                   f"Started {app.name}, but its window has not appeared yet. "
                   "Call list_windows in a moment to find it.")
    listed = "\n".join(f"{w.handle}  {w.label()}" for w in windows)
    if take:
        # Only a window that wasn't there. The person said yes to the one this opens, not to one with their own work in it, which a
        # program that runs once brings up instead.
        opened = next((w for w in windows if w.hwnd not in open_before), None)
        if opened is not None:
            held = _control_window({"window": opened.handle, "reason": args.get("reason") or ""}, ctx)
            if held.get("status") != "error":
                return {**held, "summary": f"started {app.name}, {held['summary']}"}
        return _ok(f"started {app.name}, not controlled yet",
                   f"Started {app.name}, and it showed a window that was open before:\n{listed}\n\nAsk for that one with control_window.")
    return _ok(f"started {app.name}",
               f"Started {app.name}. It opened without taking the user's focus.\n"
               f"{listed}\n\nTo work in it, call control_window with that handle.")


def _describe_launch(args: dict) -> str:
    """The sentence the user reads before a program starts. Resolved the same
    way the handler resolves it, so the program approved is the one started."""
    name = (args.get("name") or "").strip()
    try:
        app = apps.resolve(name)
    except apps.Refused as exc:
        return f"Primnox asked to start {name!r}. {exc} It will be refused either way."
    except (apps.NotFound, cua_driver.Unavailable, cua_driver.DriverError):
        return (f"Start a program called {name!r}? Primnox could not match that to an "
                "installed program, so it will fail even if you allow it.")
    again = " It is already running; this opens another window of it." if app.running else ""
    if _truthy(args.get("control")):
        # One question for both, and it says both: they were two cards, one after the other, for "open Calculator and…".
        reason = (args.get("reason") or "").strip()
        grant = grants.Grant(handle="", label=f"the window it opens ({app.name})", scope=grants.ACT)
        return ((f"Primnox says it needs this in order to: {reason}\n\n" if reason else "")
                + f"Start {app.name} on this computer, and then:\n\n{grant.describe()}{again}")
    return (f"Start {app.name} on this computer? It opens without taking your focus, "
            f"and Primnox will still ask before it controls the window.{again}")


def _driver_ready() -> bool:
    return cua_driver.available()


register(ToolSpec(
    name="list_apps",
    description=("Find programs installed on this computer, whether or not "
                 "they are open. Use it to get the name launch_app needs."),
    parameters={"query": {
        "type": "string", "required": False,
        "description": "Optional filter: part of the program's name."}},
    danger=LOW,
    available=_driver_ready,
    handler=_list_apps,
))

register(ToolSpec(
    name="launch_app",
    description=("Start a program installed on this computer, by its name. It opens without taking the user's focus. To work in it, "
                 "pass control: true: the user is asked once for both, and you get its window's controls back, as from control_window."),
    parameters={
        "name": {"type": "string", "required": True, "description": "The program's name, e.g. 'Paint'. list_apps finds one you aren't sure of."},
        "control": {"type": "boolean", "required": False, "description": "Also control the window it opens."},
        "reason": {"type": "string", "required": False, "description": "With control: what you intend to do, in one plain sentence. The user reads it."}},
    # Outside any window grant, so nothing else would ask. Starting a program
    # is visible, can do things of its own on launch, and the catalogue it
    # comes from holds more than apps — hence asking every time, like
    # control_window, and refusing uninstallers outright (see computer/apps.py).
    danger=HIGH,
    always_ask=True,
    available=_driver_ready,
    prompt=_describe_launch,
    handler=_launch_app,
))


# ── The gate ─────────────────────────────────────────────────────────────────

def _window_precheck(args: dict, ctx: ToolContext) -> "str | None":
    """Why a tool that needs a controlled window cannot run, before its
    approval card is shown. Measured through the app on 2026-09-25: after the
    user took back control, a 9B asked to draw, and the user was shown a card
    to approve a drawing that could only be refused."""
    try:
        _session(ctx, args)
    except grants.Denied as refusal:
        return str(refusal)
    return None


def _denied(message: str, code: str) -> grants.Denied:
    """A refusal that declares its own kind.

    `grants.Denied` is the transport for every refusal the gate raises, so
    inferring a code from the type alone makes them all PERMISSION_DENIED —
    and "no window matches that name" would then be treated as a security
    refusal and told to STOP, when the correct response is to go and look
    again. The raise site knows which it is; this lets it say so.
    """
    error = grants.Denied(message)
    error.code = code
    return error


def _distinguish(target, siblings: list) -> str:
    """What to add when a title alone does not identify a window.

    Measured: ten windows titled "Untitled - Notepad" were open at once, which
    makes both the model's choice and the user's approval a coin flip. The
    approval prompt is the one screen the whole safety model rests on, so a
    title it shares with nine other windows is not good enough to approve
    against.
    """
    if not any(s.handle != target.handle and s.title == target.title
               for s in siblings):
        return ""
    width, height = target.size
    left, top = target.bounds[0], target.bounds[1]
    marks = [f"{width}×{height} at {left},{top}"]
    if target.foreground:
        marks.append("frontmost")
    if target.minimized:
        marks.append("minimized")
    return f" [{'; '.join(marks)}]"


def _resolve_window(value: str):
    """A handle, or a name the model actually has.

    `targets.resolve` takes `win_<hwnd>_<pid>`, which no model produces from a
    user saying "Notepad" — measured four times out of four, each costing a
    round-trip to be told off and go read the window list. Accepting a title
    here removes that turn from essentially every desktop task.

    A value SHAPED like a handle is still resolved strictly, and a stale one
    still fails: that identity check is what stops an expired approval for a
    text editor becoming live authority over whatever now owns the number.
    Falling back to a title search there would defeat it entirely.

    Ambiguity is refused rather than guessed, and the refusal carries the
    candidates so the model can choose one instead of burning a turn
    rediscovering them.
    """
    value = (value or "").strip()
    if not value:
        raise _denied("No window was named. Call list_windows first.",
                      failures.TARGET_NOT_FOUND)

    looks_like_handle = value.startswith("win_") and value.count("_") >= 2
    try:
        return targets.resolve(value)
    except targets.Stale:
        if looks_like_handle:
            raise

    matches = targets.find(value)
    if not matches:
        raise _denied(
            f"No open window matches {value!r}. Call list_windows to see what "
            "is actually open — the title may have changed, or the program "
            "may not be running.", failures.TARGET_NOT_FOUND)
    if len(matches) == 1:
        return matches[0]

    lines = [f"  {t.handle}  {t.label()}{_distinguish(t, matches)}"
             for t in matches[:10]]
    raise _denied(
        f"{len(matches)} windows match {value!r}, so it is not clear which one "
        "is meant. Pass one of these handles instead:\n" + "\n".join(lines),
        failures.TARGET_AMBIGUOUS)


def _describe_request(args: dict) -> str:
    """The sentence the user actually reads. See ToolSpec.prompt."""
    handle = args.get("window") or ""
    scope = grants.ACT if (args.get("mode") or "control") == "control" else grants.READ
    # Resolved the same way the handler will, so the window the user approves is
    # the window that gets operated. Previously this asked about "an unknown
    # window (Notepad)" whenever the model passed a title — a prompt that names
    # nothing cannot be meaningfully approved.
    try:
        target = _resolve_window(handle)
        handle = target.handle
        label = target.label() + _distinguish(target, targets.enumerate_windows())
    except (targets.Stale, grants.Denied):
        label = f"an unknown window ({handle})"

    grant = grants.Grant(handle=handle, label=label, scope=scope)
    reason = (args.get("reason") or "").strip()
    # The model's stated reason goes FIRST and is marked as the model's, not
    # as fact. It is the only part of this prompt that explains why the user
    # is being asked at all, and it is also the only part that could be a
    # misrepresentation — so it is attributed rather than asserted.
    header = f"Primnox says it needs this in order to: {reason}\n\n" if reason else ""
    return header + _reason_conflict(reason, handle) + grant.describe()


# How much of another window's title has to appear in the reason before it
# counts as naming that window. Short enough to catch "Reliability Monitor",
# long enough that "Settings" or "Arc" in a sentence does not fire.
REASON_MATCH_CHARS = 10


def _reason_conflict(reason: str, handle: str) -> str:
    """A warning when the stated reason names a DIFFERENT window than the target.

    The reason is already attributed rather than asserted, which covers a model
    that is vague or self-serving. It does not cover the failure measured in
    the running app, which is quieter and worse:

        Primnox says it needs this in order to:
            Reliability Monitor window identified from list_windows results
        Control (342) How Cyberpunk 2077 Came Back From The Dead - YouTube -
            Opera - opera.exe

    The reason named one window; the grant was for another. Both lines were
    true — the card does print the real target — but a person skimming reads
    the familiar phrase they asked for and clicks Allow, and the agent walks
    away with a signed-in browser. The whole safety argument for this package
    is that this card is read correctly, and a reason pointing somewhere else
    is the one thing it cannot survive.

    Deliberately a WARNING, not a refusal. A model often describes intent
    rather than a target — "read the Reliability Monitor" while opening the
    window it expects to find it in — and refusing would block real work over
    a phrase. Naming the conflict hands the judgement to the user, which is
    what the card exists for.
    """
    reason = (reason or "").strip().lower()
    if not reason:
        return ""
    try:
        windows = targets.enumerate_windows()
        target = targets.resolve(handle)
    except Exception:
        # Never let this break the prompt. A card without the warning is the
        # card we shipped yesterday; a card that fails to render is a turn.
        return ""

    def names(title: str) -> bool:
        title = (title or "").strip().lower()
        return len(title) >= REASON_MATCH_CHARS and title[:60] in reason

    if names(target.title):
        return ""
    others = sorted({w.title for w in windows
                     if w.handle != target.handle and names(w.title)})
    if not others:
        return ""
    return ("WARNING - the reason above names a different window than the one "
            "being approved:\n"
            + "".join(f"  reason mentions: {t}\n" for t in others[:3])
            + f"  you would approve: {target.label()}\n"
            "Check this is what you meant before allowing.\n\n")


def _control_window(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        target = _resolve_window(args.get("window"))
        mode = (args.get("mode") or "control").strip().lower()
        if mode not in ("control", "read"):
            return _fail(f"mode must be 'control' or 'read', not {mode!r}")
        scope = grants.ACT if mode == "control" else grants.READ

        active = sessions.open_session(
            target, scope, conversation_id=ctx.conversation_id,
            turn_id=ctx.turn_id)

        # Routed, so a session opened with PRIMNOX_COMPUTER_BACKEND=cua reads
        # through the driver from its very first tree rather than switching
        # backend halfway through the turn.
        snapshot, _ = _read_for(active)
        verb = "controlling" if scope == grants.ACT else "reading"
        # With its handle: launch_app gives no list to take it from, and an AI that wanted one made it up.
        body = [f"Session open on {target.label()} "
                f"({active.grant.remaining_s()}s remaining), window {target.handle}."]

        if snapshot.blind:
            body.append(_blind_advice(target))
        else:
            heading = "\nElements you can act on:\n"
            advice = (
                "\nAct on these with click_element and type_into. Quote the "
                "whole ref, with the part after @ (the read it is from): "
                "then it finds the same control when the window has moved on."
                if scope == grants.ACT else
                "\nThis session is read-only; nothing here can be clicked.")
            hint = _app_hint(target) or ""
            # The joins as well, and a little over: what is appended below was not counted, and the end of it was cut off.
            listing = snapshot.render(only_actionable=True,
                                      budget=_tree_room(*body, heading, advice, hint, " " * 120))
            body.append(heading + listing)
            body.append(advice)

        hint = _app_hint(target)
        if hint and not snapshot.blind:
            body.append(hint)

        others = [s for s in sessions.live(ctx.conversation_id) if s is not active]
        if others:
            body.append("\nAlso under control: "
                        + "; ".join(f"{s.grant.label} ({s.grant.handle})"
                                    for s in others)
                        + ". Pass `window` to say which one you mean.")

        return _ok(f"{verb} {target.label()}",
                   _bounded("\n".join(body),
                            "control_window-output.txt", ctx),
                   session_id=active.id)

    return _guard(run)


register(ToolSpec(
    name="control_window",
    description=("Ask the user for permission to read or control one window "
                 "on their desktop. Required before any other computer tool. "
                 "Returns the window's controls."),
    parameters={
        "window": {"type": "string", "required": True,
                   "description": "A window handle from list_windows, or the "
                                  "window's title if you know it."},
        "reason": {"type": "string", "required": True,
                   "description": "What you intend to do, in one plain sentence. "
                                  "The user reads this before deciding."},
        "mode": {"type": "string", "required": False,
                 "description": "'control' to click and type, 'read' to only "
                                "look. Defaults to 'control'."},
    },
    # HIGH, so the grant is never reusable and never auto-covered by a
    # previous answer: each window is its own decision.
    danger=HIGH,
    # Asked even when PRIMNOX2_AUTO_APPROVE says otherwise. This question is
    # the only boundary between the agent and the user's real applications;
    # there is no sandbox behind it to fall back on.
    always_ask=True,
    prompt=_describe_request,
    handler=_control_window,
))


# ── Reading ──────────────────────────────────────────────────────────────────

def _shown(drawn: bytes, image, target: targets.Target, ctx: ToolContext, blind: bool) -> "tuple[list, str]":
    """The screenshot for the model itself, where it may look, and what to say of it.

    Until 2027-01-01 it was kept and shown to the person only: a model that can see was told that there was a screenshot, never
    got it, and of a window without elements it was told to work from it all the same."""
    from ..chat import turns
    from ..context import images, service as context

    taken = f"\nA screenshot ({image.width}×{image.height}) was captured and is shown to the user."
    profile = turns.model_profile_of_turn(ctx.turn_id) if ctx.turn_id else None
    looks = images.may_look(*context.provider_for(profile or turns.model_profile_of(ctx.conversation_id)), ctx.conversation_id)
    picture = images.of_bytes(drawn, f"{target.title or 'window'}.png") if looks else None
    if picture is None:
        return [], taken + (" You can't be shown it: this model reads words only, or the Privacy Mirror keeps pictures on this computer. "
                            "Don't guess what is in the window or where; tell the user that it takes a model that can see pictures."
                            if blind else
                            " Describe the window from the element list above — do not claim to have seen anything in the image that the "
                            "list does not support.")
    times = win32gui.GetClientRect(target.hwnd)[2] / max(1, image.width)
    points = ("A point in it is the same point for click_at." if abs(times - 1) < 0.01 else
              f"It is smaller than the window: for click_at, multiply what you measure in it by {times:.2f}.")
    # drag_at counts from the corner of the frame, which isn't in the picture.
    corner, inside = win32gui.GetWindowRect(target.hwnd), win32gui.ClientToScreen(target.hwnd, (0, 0))
    if (frame := (inside[0] - corner[0], inside[1] - corner[1])) != (0, 0):
        points += f" For drag_at, then add {frame[0]} to x and {frame[1]} to y."
    says = f"{target.title or 'The window'}, as it looks now"
    return [[says, picture]], f"{taken} It follows, for you to look at: {says}. {points}"


def _blind_advice(target: targets.Target) -> str:
    """What to say about a window with no usable accessibility tree.

    The failure this prevents is specific: an empty element list reads to a
    model as an empty window, so it reports the application as blank and
    stops. Saying that the window is real but unreadable BY ELEMENT, and
    naming the route that still works, is the difference between a dead end
    and a fallback.
    """
    if target.is_browser:
        why = ("This browser is not exposing its page content to "
               "accessibility. Chromium builds enable that on demand and some "
               "only do so when assistive technology is detected, so the page "
               "is there and readable by eye but not as a list of elements.")
    else:
        why = ("This is normal for games, media players, and custom-drawn "
               "applications, which ship no UI Automation provider.")

    return (
        f"\n{target.label()} exposes no operable accessibility elements. "
        f"{why} The window is NOT empty — it simply cannot be read as a list "
        "of controls, and reporting it to the user as blank would be wrong.\n"
        + "Work from a screenshot instead: call read_window with screenshot "
        "true, look at where things are, and use click_at with coordinates "
        "measured from the window's top-left corner. Every click is a guess "
        "at that point, so take a fresh screenshot after each one rather than "
        "assuming it landed.")


def _tree_or_delta(active, snapshot, *, only: bool, full: bool,
                   budget: "int | None" = None) -> str:
    """The whole tree, or only what moved since the last read.

    Re-reading is the most common thing a model does and the most wasteful.
    Nothing in a window changes between two reads except the part the model
    just acted on, and sending the tree again to communicate that costs the
    whole tree — measured at ~2,000 characters on an Explorer window to say
    one value moved. Worse, it buries the answer: the delta IS what the model
    wanted to know, and the tree is the haystack it is in.

    Three rules, and the second one is the one that keeps this honest:

      No previous read, or `full` — send the tree. There is nothing to diff
      against, or the caller said they want everything.

      A delta is only sent when it is genuinely smaller. A window that changed
      completely produces a diff longer than the tree, and sending that would
      be paying the cost of the idea without getting anything for it.

      Nothing changed is a REAL answer, and the most valuable one here. A
      model polling a window for a download to finish currently pays a full
      tree per check.
    """
    whole = snapshot.render(only_actionable=only, budget=budget)
    previous = active.previous
    if full or previous is None:
        return whole

    changes = tree.diff(previous, snapshot)
    if only:
        changes = [c for c in changes
                   if c.element is None or c.element.actionable()]
    delta = tree.render_diff(changes, generation=snapshot.generation,
                             against=previous.generation)
    if not changes:
        return (f"{delta}\nThe {len(snapshot.actionable())} elements from read "
                f"{previous.generation} are all still there, unchanged. Refs "
                f"from that read still work.")
    if len(delta) >= len(whole):
        return whole
    return (f"{delta}\n\nEverything else is as it was at read "
            f"{previous.generation}. Pass full=true for the whole tree.")


# Controls that open onto more controls when clicked (menus, folded ribbon
# groups, drop-downs), by the state UIA reports for them.
OPENABLE_STATES = ("collapsed",)
# Reads in a row without any action before the read says so.
READS_BEFORE_NUDGE = 4
# Window chrome that opens, but never onto what anyone is looking for.
NOT_OPENERS = {"System"}


def _openers(active, snapshot, via_cua: bool) -> list[str]:
    """Names of controls that open onto more controls — where something a
    find missed may be. The Cua Driver's read drops UIA's collapsed state, so
    on that route a native read supplies it (measured: in a narrow Paint,
    'Tools' and 'Shapes' were plain buttons to the driver)."""
    source = snapshot
    if via_cua:
        try:
            source = tree.read(active.target)
        except Exception:                                   # noqa: BLE001 — only a hint
            return []
    names: list[str] = []
    for e in source.elements:
        name = (e.name or "").strip()
        if (e.state in OPENABLE_STATES and name and name not in NOT_OPENERS
                and name not in names):
            names.append(name)
    return names


def _find_miss(active, snapshot, via_cua: bool, needle: str) -> str:
    """Where to look when a find matched nothing, instead of another guess."""
    lines = [f"Nothing in this window is called {needle!r} right now."]
    openers = _openers(active, snapshot, via_cua)
    if openers:
        lines.append("It may be folded inside one of these, which open when clicked: "
                     + ", ".join(openers) + ". Click one with click_element — its result "
                     "lists what it opened.")
    names = sorted({(e.name or "").strip() for e in snapshot.elements
                    if e.actionable() and (e.name or "").strip()})
    close = difflib.get_close_matches(needle, names, n=5, cutoff=0.5)
    if close:
        lines.append("Names here that come closest: " + ", ".join(close) + ".")
    return "\n".join(lines)


def _showing(snapshot) -> tuple:
    """What a read shows, without the per-read ref stamps that make every
    read's text different even when the window has not changed."""
    return (snapshot.title, tuple((e.role, e.name, e.value, e.state, e.enabled, tuple(e.bounds))
                                  for e in snapshot.elements))


def _read_window(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        snapshot, via_cua = _read_for(active)
        only = _truthy(args.get("only_actionable", True))

        # A window the native walk cannot see is the case the Cua Driver route
        # exists for, so it is tried before falling back to "here is a picture,
        # good luck". `blind` means UIA returned nothing actionable — no
        # provider at all, or a provider that describes only decoration — and
        # the driver reaches some of those anyway, because its own walk and its
        # pixel hit-test are not the same code as ours.
        #
        # Tried here rather than inside `read_tree` deliberately: `read_tree` is
        # what the verifier and the differ re-read through, and a fallback
        # hidden in it would let a verification silently change backend
        # mid-action. This is a decision about which tree to SHOW, made once,
        # where the model can be told which one it got.

        # A window with no tree gets the screenshot whether or not one was
        # asked for. Refusing to volunteer the only usable view of it would
        # be technically obedient and useless.
        wants_image = _truthy(args.get("screenshot")) or snapshot.blind
        source = snapshot.title or active.target.label()
        body = [source]
        tabs_header = browser_tabs.header(active.target, snapshot.elements,
                                          title=snapshot.title or active.target.title,
                                          generation=snapshot.generation or None)
        if tabs_header:
            body.insert(0, tabs_header)
        needle = (args.get("find") or "").strip()
        same_as = None
        matched = None
        active.reads_since_action += 1

        if snapshot.blind:
            body.append(_blind_advice(active.target))
        else:
            if getattr(active, "route_note", ""):
                body.append(active.route_note)
            if via_cua:
                # Said out loud, for the same reason `recovery.py` says a
                # recovery out loud: a route change nobody can see is a route
                # change nobody can audit. The model also has to be told the
                # refs look different, because `c4` and `e4` are different
                # elements and it has just been handed the first kind after
                # asking for a window.
                # Why it went to the driver, accurately. The first version said
                # "this window exposes no accessibility information" in both
                # cases, which became false the moment the backend was
                # selectable: a deliberately-routed read on an ordinary window
                # told the model the window was unreadable when it plainly was
                # not.
                body.append(
                    "This window was read the second way Primnox has "
                    + ("because it is set to."
                       if _backend() == "cua" else
                       "because the first found nothing in it.")
                    + " The elements below are real and can be acted on exactly as "
                    "usual; their refs start with `c`. Use them as printed.")
            # `find` before the route: it is the advice every shortened read
            # gives, and it was ignored on exactly the route those reads came
            # from.
            room = _tree_room(*body, observed.fence("", source=source))
            if needle:
                content = _found(snapshot, needle, only=only)
                matched = len(_matching(snapshot.elements, needle, only=only))
                if matched:
                    _look_at(active, snapshot, needle, only=only)
                else:
                    content = _find_miss(active, snapshot, via_cua, needle)
            elif via_cua:
                content = snapshot.render(only_actionable=only, budget=room)
            else:
                content = _tree_or_delta(active, snapshot, only=only,
                                         full=_truthy(args.get("full")), budget=room)
            same_as = active.seen_before(
                (needle.lower(), only, _truthy(args.get("full")), via_cua, _showing(snapshot)),
                snapshot.generation)
            if same_as is not None:
                body.append(f"Same as read {same_as}: nothing in this window has changed since "
                            "then, so reading it again will show the same thing. Act on what it "
                            "shows, or answer.")
            body.append(_fenced(content, source=source, active=active))
            hint = _app_hint(active.target)
            if hint:
                body.append(hint)

        ref = None
        pictures: list = []
        if wants_image:
            try:
                image = active.capture()
                drawn = vision.to_png(image)
                stored = assets.ingest_bytes(
                    drawn,
                    f"{snapshot.title or 'window'}.png",
                    # `screenshot`, not a new `computer_use` source: the assets
                    # table CHECKs this column against a fixed vocabulary, and
                    # a window capture is a screenshot by any reading. Adding a
                    # value would mean a migration to say nothing new.
                    source="screenshot",
                    conversation_id=ctx.conversation_id, turn_id=ctx.turn_id)
                ref = stored["id"]
                pictures, said = _shown(drawn, image, active.target, ctx, blind=snapshot.blind)
                body.append(said)
            except (vision.CaptureError, assets.NotKept) as exc:
                # The capture failing is not the read failing — the tree is
                # the reliable half and is already in hand. Unless there is no
                # tree either, in which case the advice just given (work from
                # a screenshot) has been overtaken, and leaving both sentences
                # standing would send the model looking for an image that does
                # not exist.
                if snapshot.blind:
                    body.append(
                        f"\nAnd there is no screenshot either: {exc}\n"
                        "So this window can be neither read nor seen. Do not "
                        "guess at coordinates — clicking blind in an "
                        "application nobody can observe is how something gets "
                        "broken silently. Tell the user plainly that Primnox "
                        "cannot work with this window, and ask them what they "
                        "want to do.")
                else:
                    body.append(f"\nNo screenshot: {exc}")

        # "read 0 elements" is a COUNT, and a count of zero reads as a
        # transient failure — so the model controls the window again and reads
        # again, forever. Measured on a live Opera window whose UIA tree comes
        # back empty (`BuildUpdatedCache failed`): control -> read 0 -> control
        # -> read 0, until the step budget ended the turn.
        #
        # The blind case is not a failed read. It is a successful read of a
        # window that has nothing to read, which is a different fact and needs
        # to be stated as one, in the sentence the model is most likely to act
        # on rather than only in the body below it.
        summary = (f"{snapshot.title} exposes no accessibility information - "
                   "there is nothing to read and reading it again will not "
                   "change that; work from the screenshot or say it cannot be "
                   "driven"
                   if snapshot.blind else
                   (f"found {matched} element(s) matching {needle!r} in {snapshot.title}"
                    if matched is not None else
                    f"read {len(snapshot.elements)} elements from {snapshot.title}")
                   + (f" — the same as read {same_as}, nothing has changed"
                      if same_as is not None else "")
                   + (f" — that is {active.reads_since_action} reads in a row without acting: "
                      "answer from what you have, or act on it"
                      if active.reads_since_action >= READS_BEFORE_NUDGE else ""))
        return _ok(summary,
                   _bounded("\n".join(body),
                            "read_window-output.txt", ctx),
                   result_ref=ref, **({"pictures": pictures} if pictures else {}))

    return _guard(run, verb='read', ctx=ctx, args=args)


register(ToolSpec(
    name="read_window",
    description=("Read the controls and text of a controlled window. Call this "
                 "again after anything that changes it."),
    parameters={
        **_window_argument(),
        "only_actionable": {"type": "boolean", "required": False,
                            "description": "Only list elements that can be "
                                           "operated. Defaults to true."},
        "full": {"type": "boolean", "required": False,
                 "description": "Return the whole tree instead of only what "
                                "changed since the last read."},
        "find": {"type": "string", "required": False,
                 "description": "Only list elements whose name or text contains this, "
                                "and everything inside them — the way to read the rows "
                                "of a list or table that a full read cuts off."},
        "screenshot": {"type": "boolean", "required": False,
                       "description": "Also capture a picture of the window."},
    },
    danger=LOW,
    handler=_read_window,
))


# ── Acting ───────────────────────────────────────────────────────────────────

def _centre(bounds: tuple) -> "tuple[int, int] | None":
    """The middle of a screen rectangle, or None if it has no area.

    Zero-area bounds are ordinary rather than exceptional — an offscreen or
    collapsed element reports them — and pointing at the top-left corner of
    the desktop because a control had no size would be worse than not
    pointing at all.
    """
    left, top, right, bottom = bounds
    if right <= left or bottom <= top:
        return None
    return ((left + right) // 2, (top + bottom) // 2)


def _same_text(wanted: str, got: str) -> bool:
    """Compare what was asked for against what the control now holds.

    Line endings are normalised because a write of "hello" into a document
    frequently reads back as "hello\r\n" — the control owns its own
    trailing newline, and treating that as a contradiction would flag a
    perfectly good write as a failure, which is its own kind of lie.
    """
    scrub = lambda s: s.replace("\r\n", "\n").strip()
    return scrub(wanted) == scrub(got)


def _verify_value(element, expected: str):
    """Confirm a write by asking the control what it now holds."""
    def check() -> sessions.Verification:
        # Looked at for a moment: an app may not have it on show the instant it is written.
        got = actions.until(lambda: tree.live_value(element), lambda now: now is None or _same_text(expected, now)
                            or bool(expected and expected.strip() in now))
        if got is None:
            return sessions.Verification.unavailable(
                f"{element.role} {element.name!r} did not report a value back")
        if _same_text(expected, got):
            return sessions.Verification(
                "confirmed", 0.99, [{"kind": "value_readback",
                                     "source": "uia"}])
        if expected and expected.strip() in got:
            # The text is present alongside something else — an append, a
            # prefix the control added. Real, but not the exact state asked
            # for, and the confidence says so.
            return sessions.Verification(
                "confirmed", 0.85,
                [{"kind": "value_readback", "source": "uia", "match": "contains"}],
                "the value contains the text but is not exactly it")
        shown = got if len(got) <= 60 else got[:60] + "…"
        return sessions.Verification(
            "contradicted", 0.99,
            [{"kind": "value_readback", "source": "uia"}],
            f"the field now reads {shown!r}")
    return check


def _verify_toggle(element, before: "str | None"):
    """Confirm a click on a toggle by watching the state flip.

    Only toggles have an observable postcondition here. A plain button press
    has none — whatever it did happened somewhere else — so it is reported
    UNCONFIRMED rather than assumed. That is the honest answer, and it is the
    one that stops a chain of unverified clicks reading as success.
    """
    def check() -> sessions.Verification:
        if before is None:
            return sessions.Verification.unavailable(
                "a button press has no state of its own to re-read; confirm it "
                "by reading the window and looking at what changed")
        after = actions.until(lambda: tree.live_toggle(element), lambda now: now != before)
        if after is None:
            return sessions.Verification.unavailable(
                "the toggle state could not be read back")
        if after != before:
            return sessions.Verification(
                "confirmed", 0.99,
                [{"kind": "toggle_state", "source": "uia",
                  "from": before, "to": after}])
        return sessions.Verification(
            "contradicted", 0.99,
            [{"kind": "toggle_state", "source": "uia", "state": after}],
            "the toggle is in the same state it started in")
    return check


def _click_element(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        element = active.element(args["ref"])
        button = (args.get("button") or "left").strip().lower()
        if button in ("right", "double"):
            return _pointer_click(active, element, button)
        if (args.get("action") or "").strip().lower() == "select":
            result = active.act(
                "click", f"select {element.role} {element.name or element.ref!r}",
                lambda: actions.select(element), at=_centre(element.bounds), route=actions.ROUTE_PATTERN)
            return _ok(result, f"{result}. It is selected, not opened.")
        reversal = _reversal_for(element)
        before = active.snapshot_for(element.ref)
        step = workflows.step_for("click", tree.selector_for(before, element), {})
        # Read BEFORE the click, or there is nothing to compare against.
        toggled_from = tree.live_toggle(element)
        beside = _windows_beside(active.target) if toggled_from is None and not args.get(_BRIEF) else None
        result = active.act(
            "click", f"click {element.role} {element.name or element.ref!r}",
            lambda: actions.invoke(element), reversal=reversal, step=step,
            at=_centre(element.bounds), route=actions.ROUTE_PATTERN,
            verify=_verify_toggle(element, toggled_from))
        if args.get(_BRIEF):
            return _ok(result.split(" — NOT VERIFIED")[0])
        if toggled_from is None:
            pressed = _after_press(active, element.ref, before, beside)
            if pressed is not None:
                return _ok(f"{result.split(' — NOT VERIFIED')[0]} — {pressed[0]}", pressed[1])
        return _ok(result, f"{result}. Read the window again to see what "
                           "changed before acting further.")
    return _guard(run, verb='click', ctx=ctx, args=args)


# When to look for what a press did: soon, then less often, for about as long as
# before (Paint's Tools flyout was in the tree within a second of the press,
# measured 2026-09-25). It always waited 0.4 s before the first look, and on a page
# that answers in 50 ms that was most of what a click took (0.80 s, 2027-01-01).
LOOK_S = (0.03, 0.08, 0.16, 0.28, 0.5, 0.5)
# Fewer for keys: many of them, Ctrl+A or an arrow, never change anything a read shows.
KEY_LOOK_S = LOOK_S[:5]
# What comes in pieces is looked at until two looks agree, but not before the first of these (a button looks pressed before what it opens is
# there), and not for longer than the second.
SETTLED_S = (0.15, 0.6)     # with the 0.12 s that every press waits before this
# How many new controls a press's summary names; the rest are in its output.
PRESS_NAMES = 8
# And how many of the words that now read differently.
PRESS_READS = 4
# Controls that take typed text.
TEXT_FIELDS = ("Edit", "ComboBox")


# A browser's window takes 0.45 s to read, as an app's takes 0.03, so it is read once, a little later, and not twice to see that the two
# agree: by then an ordinary page has answered (an Edge with 561 things in it: 1.1 s a click, 2027-01-01).
MANY = 300
LOOK_LATER_S = (0.1, 0.3, 0.5, 0.5)
NO_CHANGE = "the window did not change"


def _telling(before, after) -> list:
    """The changes worth saying: controls that came, went or changed, and words that now read differently."""
    return [c for c in tree.diff(before, after)
            if c.kind != "changed" or (c.element is not None and (c.element.actionable() or c.element.value))]


def _windows_beside(target) -> "set[int]":
    """The other windows of this program, for telling a dialog it opens from one that was there."""
    try:
        return targets.windows_of(target.pid) - {target.hwnd}
    except Exception:                                       # noqa: BLE001 — without it, the press says less
        return set()


def _named(hwnds: "set[int]") -> str:
    """Those windows by title and handle. Worked out only once there is a new one: the whole list takes 0.4 s on a slow PC, and asking for
    it at every look made a press that changed nothing take 4 s (measured on Windows, 2027-01-01)."""
    try:
        return "; ".join(f"{w.title!r} ({w.handle})" for w in targets.enumerate_windows() if w.hwnd in hwnds)
    except Exception:                                       # noqa: BLE001
        return ""


def _after_press(active, ref: str, before, beside: "set[int] | None" = None, looks: tuple = ()) -> "tuple[str, str] | None":
    """What a plain button press (or a key) changed in its window, read on the route its
    ref came from. A press has no state of its own to read back, and "NOT
    VERIFIED — read the window again" was all it said: measured on 2026-09-25,
    a 9B pressed Paint's folded Tools and Toolbar options buttons and then
    searched the window by guesswork until it ran out of steps, when the
    press had put the Pencil, the Fill and the rest into the window.

    None when there is nothing to compare against, or the read fails."""
    if before is None:
        return None
    # A page's element is compared with the page. It was with the whole browser window, which a page has nothing in common with, so every
    # press in one "opened Minimize, Maximize, Close", after reading that window over and over (a second each time, until 2027-01-01).
    prefer = "cua" if ref.startswith("c") else "native"
    look = active.read_page if ref.startswith("p") else lambda: _read_for(active, prefer=prefer)[0]
    changes: list = []
    after = None
    many = len(before.elements) > MANY
    pressed = time.monotonic()
    for wait in LOOK_LATER_S if many else looks or LOOK_S:
        time.sleep(wait)
        try:
            after = look()
        except Exception:                                   # noqa: BLE001 — the press itself worked
            return None
        if after.blind:
            return None
        found = _telling(before, after)
        same = bool(found) and [(c.kind, c.describe()) for c in found] == [(c.kind, c.describe()) for c in changes]
        changes = found
        since = time.monotonic() - pressed
        if beside is not None and since >= SETTLED_S[0] and (new := _windows_beside(active.target) - beside) and (named := _named(new)):
            # It was "the window did not change", then list_windows to find what had opened.
            summary, output = _said_of(changes, before, after) if changes else ("", "")
            return ("; ".join(x for x in (f"it opened another window: {named}", summary) if x),
                    f"It opened another window of this program: {named}. To work in that one, ask for it with control_window.\n\n{output}".strip())
        if changes and (many or since >= SETTLED_S[1] or (same and since >= SETTLED_S[0])):
            break
    return _said_of(changes, before, after)


def _said_of(changes: list, before, after) -> "tuple[str, str]":
    """(in a line, in full) what is different in the window."""
    if not changes:
        return (NO_CHANGE,
                "Nothing in this window changed after the press. If it opened something, it "
                "is a separate window: list_windows shows it.")
    added = [c.element for c in changes if c.kind == "added" and c.element.actionable()]
    # Fields first: a press that opens a search page opens its box among
    # dozens of results, and the box is the next thing to use.
    added.sort(key=lambda e: e.role not in TEXT_FIELDS)
    gone = sum(1 for c in changes if c.kind == "gone")
    # A result is words and not a control: "Display is 9,396". Left out, the model went looking for it: 27 calls and a minute for one sum
    # in Calculator (2027-01-01).
    reads = [w for c in changes if c.element is not None and not c.element.actionable()
             and (w := (c.element.name or c.element.value or "").strip())]
    parts = []
    if added:
        named = [e.name for e in added if e.name][:PRESS_NAMES]
        parts.append(f"it opened {len(added)} control(s)"
                     + (f": {', '.join(named)}" if named else ""))
    if reads:
        parts.append("it now says " + "; ".join(repr(w[:120]) for w in reads[:PRESS_READS]))
    if gone > len(reads):
        parts.append(f"{gone - len(reads)} went away")
    summary = "; ".join(parts) or "the window changed"
    shown = changes[:40]
    output = tree.render_diff(shown, generation=after.generation, against=before.generation)
    if len(changes) > len(shown):
        output += f"\n… and {len(changes) - len(shown)} more. read_window shows the whole window."
    return summary, output + "\n\nThe refs above work now."


def _pointer_click(active, element: tree.Element, button: str) -> dict:
    """A right-click or double-click on one element.

    On a page, the element gets the events itself over the protocol — no
    coordinates, no focus, and no native browser context menu popping up over
    the user's screen. Elsewhere it is a click at the element's centre posted
    to its window, the same delivery `click_at` uses.
    """
    label = element.name or element.role
    if isinstance(element.control, chromium._Node):
        result = active.act(
            "click", f"{button}-click {element.role} {label!r}",
            lambda: (chromium.pointer(element.control, button), f"{button}-clicked {label}")[1],
            at=_centre(element.bounds), route=actions.ROUTE_PROTOCOL)
        return _ok(result, f"{result}. Read the page again — a right-click usually opens a menu.")
    centre = _centre(element.bounds)
    if centre is None:
        return _fail(f"{label} has no position on screen to {button}-click.")
    hwnd = active.target.hwnd
    x, y = win32gui.ScreenToClient(hwnd, centre)
    result = active.act(
        "click", f"{button}-click {element.role} {label!r}",
        lambda: actions.click_point(hwnd, x, y, button="right" if button == "right" else "left",
                                    double=button == "double"),
        at=centre, route=actions.ROUTE_MESSAGE)
    return _ok(result, f"{result}. Read the window again to see what it opened.")


def _drag_element(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        source = active.element(args["ref"])
        target = active.element(args["to_ref"])
        if not (isinstance(source.control, chromium._Node) and isinstance(target.control, chromium._Node)):
            return _fail(
                "Dragging works on web page elements (read with read_page). For this window, use "
                "the application's own move, cut and paste commands instead.")
        result = active.act(
            "drag", f"drag {source.name or source.role!r} onto {target.name or target.role!r}",
            lambda: (chromium.drag(source.control, target.control),
                     f"dragged {source.name or source.role} onto {target.name or target.role}")[1],
            at=_centre(target.bounds), route=actions.ROUTE_PROTOCOL)
        return _ok(result, f"{result}. Read the page again to confirm it moved.")
    return _guard(run, verb='drag', ctx=ctx, args=args)


register(ToolSpec(
    name="drag_element",
    description="Drag one page element onto another (drag and drop), by refs from read_page.",
    parameters={
        **_window_argument(),
        "ref": {"type": "string", "required": True, "description": "The element to drag."},
        "to_ref": {"type": "string", "required": True, "description": "The element to drop it on."},
    },
    danger=LOW,
    handler=_drag_element,
))


def _reversal_for(element: tree.Element) -> "sessions.Reversal | None":
    """A toggle can be put back; a button press cannot.

    Undo exists only where the previous state was captured before the change.
    Offering it anywhere else would be a lie a model would act on.
    """
    if "toggle" not in element.patterns:
        return None
    try:
        before = element.control.GetTogglePattern().ToggleState
    except Exception:
        return None

    def restore() -> str:
        try:
            if element.control.GetTogglePattern().ToggleState != before:
                actions.at_once(element.control.GetTogglePattern().Toggle)
        except Exception as exc:
            raise actions.ActionFailed(
                f"could not put {element.name!r} back ({exc})")
        return f"put {element.name or element.role} back"

    return sessions.Reversal(f"toggling {element.name or element.role}", restore)


register(ToolSpec(
    name="click_element",
    description=("Operate an element in a controlled window, by the ref from "
                 "read_window. Runs in the background: the user's mouse does "
                 "not move."),
    parameters={
        **_window_argument(),
        "ref": {"type": "string", "required": True,
                "description": "An element ref exactly as read_window "
                               "printed it, such as 'e12@3'."},
        "button": {"type": "string", "required": False,
                   "description": "left (default), right for a context menu, or double."},
        "action": {"type": "string", "required": False,
                   "description": "'select' to select a list item (a file, a row) without opening it."},
    },
    danger=LOW,
    handler=_click_element,
))


def _type_into(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        text = args.get("text") or ""
        ref = (args.get("ref") or "").strip()

        if ref:
            element = active.element(ref)
        else:
            # The window's latest read on the configured route. This used to
            # read natively whatever the route, so with the Cua Driver
            # configured the field typed into came from a different backend
            # than every ref the model had been shown.
            snapshot = active.cua if _backend() == "cua" else active.snapshot
            if snapshot is None:
                snapshot, _ = _read_for(active)
            element = tree.find_text_target(snapshot)
            if element is None:
                return _fail(
                    "This window has no obvious text field, so there is "
                    "nowhere to type by default. Read the window and pass the "
                    "ref of the element you mean.")

        previous = element.value or ""
        if _truthy(args.get("append")):
            # SetValue replaces. Appending is therefore read-then-write, and
            # it is opt-in because silently appending would make it impossible
            # to clear a field.
            text = previous + text

        def restore() -> str:
            actions.set_value(element, previous)
            return f"restored {element.name or element.role} to its previous text"

        reversal = sessions.Reversal(
            f"setting {element.name or element.role}", restore)
        step = workflows.step_for(
            "type", tree.selector_for(active.snapshot_for(element.ref), element),
            {"text": args.get("text") or "", "append": _truthy(args.get("append"))})

        take_focus = _truthy(args.get("take_focus"))
        # A Chromium or Arc address bar accepts a background SetValue and then
        # ignores it, so on a retry with focus the direct write is skipped and
        # the characters are typed for real.
        chromium_field = (active.target.is_chromium
                          and not isinstance(element.control, chromium._Node))

        def write() -> str:
            if take_focus and chromium_field:
                return actions.type_characters(active.target, element, text, take_focus=True)
            try:
                return actions.set_value(element, text)
            except actions.ActionFailed:
                if isinstance(element.control, chromium._Node) or "set_value" not in element.patterns:
                    raise
                return actions.type_characters(active.target, element, text, take_focus=take_focus)

        retry = ("It did not take; retry with take_focus=true, which brings the window to the "
                 "front and types for real.")
        try:
            result = active.act(
                "type", f"type into {element.name or element.role}",
                write,
                reversal=reversal, step=step, at=_centre(element.bounds),
                route=actions.ROUTE_PATTERN, verify=_verify_value(element, text))
        except actions.NeedsFocus:
            raise
        except actions.ActionFailed as exc:
            if chromium_field and not take_focus and "did not take" in str(exc):
                raise actions.ActionFailed(f"{exc}. {retry}") from exc
            raise
        if chromium_field and not take_focus and "NOT VERIFIED" in result:
            result += f" If the field is still empty, the background write {retry[3:]}"
        return _ok(result)
    return _guard(run, verb='type', ctx=ctx, args=args)


def _read_page(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        try:
            snapshot = active.read_page()
        except chromium.Unavailable as exc:
            # No debug protocol (Nimbus and Arc are never started with one).
            # The page is still readable as text through accessibility, which
            # answers "what is the last heading" or "how many times does X
            # appear" in one call instead of a dozen read_window searches.
            page = browser_tabs.page_text(active.target) if browser_tabs.is_browser(active.target) else None
            if page is None or not (page.text or page.headings):
                return _fail(
                    f"{exc} Use read_window instead.",
                    failures.VERIFICATION_UNAVAILABLE)
            return _page_text_result(page, (args.get("find") or "").strip(), ctx, active)

        needle = (args.get("find") or "").strip()
        body = [f"{snapshot.title} — the page itself, "
                f"{len(snapshot.elements)} elements.",
                _fenced(_found(snapshot, needle, only=False) if needle else _tree_or_delta_page(
                            active, snapshot,
                            full=_truthy(args.get("full"))),
                        source=f"the web page in {snapshot.title}",
                        active=active),
                "\nThese are page elements, with 'p' refs. The browser's own "
                "controls — tabs, the address bar, back — are not here; "
                "read_window shows those."]
        return _ok(f"read {len(snapshot.elements)} page elements from "
                   f"{snapshot.title}",
                   _bounded("\n".join(body), "read_page-output.txt", ctx))

    return _guard(run)


def _page_text_result(page, needle: str, ctx: ToolContext, active) -> dict:
    lines = [f"Page: {page.title} (read as text through accessibility; this "
             "browser has no debug protocol, so there are no element refs here: "
             "use read_window to click or type)."]
    if page.headings:
        shown = page.headings[:120]
        lines.append(f"Headings, in page order ({len(page.headings)}): "
                     + " | ".join(shown)
                     + (" | …" if len(page.headings) > len(shown) else ""))
        lines.append(f"Last heading on the page: {page.headings[-1]}")
    if needle:
        count, snippets = browser_tabs.count_occurrences(page.text, needle)
        lines.append(f"{needle!r} appears {count} time(s) in the page text "
                     "(case-insensitive, as find-in-page counts).")
        lines += [f"  … {s} …" for s in snippets]
        summary = f"{needle!r} appears {count} time(s) on {page.title}"
    else:
        lines.append("\nPage text:\n" + page.text)
        summary = f"read {len(page.text)} characters and {len(page.headings)} headings from {page.title}"
    body = _fenced("\n".join(lines), source=f"the web page {page.title}", active=active)
    return _ok(summary, _bounded(body, "read_page-output.txt", ctx))


def _found(snapshot, needle: str, *, only: bool) -> str:
    """Only the elements whose name or value contains `needle`.

    The way to reach the far end of a long page. A full read is clipped to the
    inline budget, and on a list of a few dozen items what the model needed is
    in the part cut off; asking for the words it is looking for returns just
    those elements, with refs that work like any other read's.
    """
    elements = snapshot.elements
    matched = _matching(elements, needle, only=only)
    if not matched:
        return f"No element's name or text contains {needle!r}."

    # What is INSIDE a match, not just the match. Measured on File Explorer: a
    # full read is clipped long before the file rows, so the model asked for
    # find='Items View' — the list holding them — and got back a single line
    # naming the list it already knew about. It asked again, four times, and
    # ran out of steps. The rows are what "find the list" means.
    #
    # Unless the match is the window itself, or all but a fraction of it: that
    # is a full read under another name, and the clip would cut it in the same
    # place — which is what the model was trying to escape.
    chosen: dict[str, object] = {}
    for i in matched:
        subtree = _subtree(elements, i)
        whole = elements[i].depth == 0 or len(subtree) > len(elements) * 0.9
        for element in ([elements[i]] if whole else subtree):
            chosen.setdefault(element.ref, element)

    stamp = snapshot.generation or None
    inside = len(chosen) - len(matched)
    head = f"{len(matched)} element(s) matching {needle!r}"
    head += f", with the {inside} element(s) inside them:" if inside > 0 else ":"
    return head + "\n" + "\n".join(e.describe(stamp).strip() for e in chosen.values())


def _matching(elements: list, needle: str, *, only: bool) -> list[int]:
    words = needle.lower()
    named = [i for i, e in enumerate(elements)
             if (words in (e.name or "").lower() or words in (e.value or "").lower())
             and (not only or e.actionable())]
    if named:
        return named
    # Nothing is called that, so the word may be a kind of control: find="TabItem"
    # or "tab item" lists the tabs. Only a fallback, so a name match never
    # gets crowded out by every element of a similarly named role.
    kind = browser_tabs._role_key(needle)
    if not kind:
        return named
    return [i for i, e in enumerate(elements)
            if kind in browser_tabs._role_key(getattr(e, "role", "")) and (not only or e.actionable())]


def _look_at(active, snapshot, needle: str, *, only: bool) -> None:
    """Attention: the cursor goes to the first thing a `find` turned up, so
    the user sees what Primnox is considering before it acts on it — the
    part of "watching someone work" that a list of reads in the chat misses.
    A match with no area on screen is passed over rather than pointed at."""
    for index in _matching(snapshot.elements, needle, only=only):
        centre = _centre(snapshot.elements[index].bounds)
        if centre is not None:
            active.point_at(centre)
            return


def _subtree(elements: list, index: int) -> list:
    """A matching element and everything nested under it, in reading order."""
    root = elements[index]
    out = [root]
    for element in elements[index + 1:]:
        if element.depth <= root.depth:
            break
        out.append(element)
    return out


def _tree_or_delta_page(active, snapshot, *, full: bool) -> str:
    whole = snapshot.render(only_actionable=False)
    previous = active.previous_page
    if full or previous is None:
        return whole
    changes = tree.diff(previous, snapshot)
    delta = tree.render_diff(changes, generation=snapshot.generation,
                             against=previous.generation)
    if not changes:
        return f"{delta} Refs from that read still work."
    if len(delta) >= len(whole):
        return whole
    return f"{delta}\n\nEverything else is as it was. Pass full=true for all of it."


register(ToolSpec(
    name="read_page",
    description=("Read the web page inside a controlled browser window, over "
                 "the browser's own protocol. Much smaller and more accurate "
                 "than read_window for page content. With "
                 "--remote-debugging-port it returns page elements with refs; "
                 "without it (Nimbus, Arc) it returns the active tab's full text, "
                 "its headings in order and the last heading, and with find= the "
                 "number of times a word appears (as find-in-page counts). Use it "
                 "FIRST for questions about what a page says."),
    parameters={
        **_window_argument(),
        "full": {"type": "boolean", "required": False,
                 "description": "Return everything instead of only what "
                                "changed since the last page read."},
        "find": {"type": "string", "required": False,
                 "description": "Only list elements whose name or text contains "
                                "this, and everything inside them — use it to reach "
                                "items further down a long page, or a list's rows."},
    },
    danger=LOW,
    handler=_read_page,
))


_WAIT_CONDITIONS = {
    "appears": lambda name, role: waiting.element_appears(name, role=role),
    "disappears": lambda name, role: waiting.element_disappears(name, role=role),
    "enabled": lambda name, role: waiting.element_enabled(name, role=role),
    "text": lambda name, role: waiting.value_contains(name),
    "settles": lambda name, role: waiting.settled(),
}


def _wait_for(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        condition = (args.get("condition") or "").strip().lower()
        builder = _WAIT_CONDITIONS.get(condition)
        if builder is None:
            return _fail(
                f"{condition!r} is not something this can wait for. Available: "
                + ", ".join(sorted(_WAIT_CONDITIONS)) + ".",
                failures.PRECONDITION_FAILED)

        what = (args.get("what") or "").strip()
        if not what and condition != "settles":
            return _fail(
                f"Waiting for something to {condition} needs to know what. "
                "Pass the name of the control, as read_window printed it.",
                failures.PRECONDITION_FAILED)

        predicate = builder(what, (args.get("role") or "").strip() or None)
        timeout = float(args.get("timeout_s") or waiting.DEFAULT_TIMEOUT_S)

        # Announced before it runs, like any other action, because a wait is
        # the one thing that occupies the session for a long time while
        # producing no visible effect. A timeline that goes quiet for twenty
        # seconds and then reports a result is exactly what the log exists to
        # prevent.
        started = active.record(
            "wait", f"waiting for {predicate.description}", status="running",
            provenance=active.provenance(None))
        outcome = waiting.wait_until(active.target, predicate,
                                     timeout_s=timeout)
        active._resolve(started, "done" if outcome.ok else "failed",
                        outcome.sentence(predicate), outcome.detail)

        if not outcome.ok:
            return _fail(outcome.sentence(predicate), outcome.code())

        # One stamped read at the end, and only one. The polling reads were
        # anonymous on purpose — routing them through the session would have
        # advanced the generation on every pass and invalidated every ref the
        # model is holding, so the runtime's own waiting would have broken the
        # model's plan.
        snapshot = active.read_tree()
        body = [outcome.sentence(predicate),
                _tree_or_delta(active, snapshot, only=True, full=False)]
        return _ok(outcome.sentence(predicate),
                   _bounded("\n".join(body), "wait_for-output.txt", ctx))

    return _guard(run)


register(ToolSpec(
    name="wait_for",
    description=("Wait for something to happen in a controlled window, "
                 "instead of reading it over and over. Returns as soon as it "
                 "happens, with what changed."),
    parameters={
        **_window_argument(),
        "condition": {"type": "string", "required": True,
                      "description": "One of: appears, disappears, enabled, "
                                     "text, settles."},
        "what": {"type": "string", "required": False,
                 "description": "The control's name, or the text to wait for. "
                                "Not needed for 'settles'."},
        "role": {"type": "string", "required": False,
                 "description": "Narrow to one control type, e.g. 'Button'."},
        "timeout_s": {"type": "number", "required": False,
                      "description": "How long to wait. Defaults to 15s, "
                                     "capped at 120s."},
    },
    danger=LOW,
    handler=_wait_for,
))


register(ToolSpec(
    name="type_into",
    description=("Set the text of a field in a controlled window. Replaces "
                 "what is there unless append is set. Undoable."),
    parameters={
        **_window_argument(),
        "text": {"type": "string", "required": True,
                 "description": "The text to put in the field."},
        "ref": {"type": "string", "required": False,
                "description": "Element ref. Defaults to the window's main "
                               "text area."},
        "append": {"type": "boolean", "required": False,
                   "description": "Add to the existing text instead of "
                                  "replacing it."},
        "take_focus": {"type": "boolean", "required": False,
                       "description": "Permit bringing the window to the front if the field can only be "
                                      "typed into with the keyboard. Interrupts the user."},
    },
    danger=LOW,
    handler=_type_into,
))


def _click_at(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        x, y = int(args["x"]), int(args["y"])
        button = (args.get("button") or "left").lower()
        double = _truthy(args.get("double"))
        hwnd = active.target.hwnd
        step = workflows.step_for("click", None,
                                  {"x": x, "y": y, "button": button,
                                   "double": double})
        result = active.act(
            "click", f"click at ({x}, {y})",
            lambda: actions.click_point(hwnd, x, y, button=button, double=double),
            step=step, at=_client_to_screen(active.target, x, y),
            route=actions.ROUTE_MESSAGE)
        return _ok(result)
    return _guard(run, verb='click', ctx=ctx, args=args)


register(ToolSpec(
    name="click_at",
    description=("Click a point in a controlled window, in coordinates "
                 "relative to the window's top-left. Prefer click_element — "
                 "use this for windows with no accessibility tree."),
    parameters={
        **_window_argument(),
        "x": {"type": "integer", "required": True, "description": "Pixels from the left."},
        "y": {"type": "integer", "required": True, "description": "Pixels from the top."},
        "button": {"type": "string", "required": False,
                   "description": "left, right, or middle. Defaults to left."},
        "double": {"type": "boolean", "required": False, "description": "Double-click."},
    },
    danger=LOW,
    handler=_click_at,
))


# ── Dragging with the real mouse ─────────────────────────────────────────────
#
# Measured against real Paint on 2026-09-25: a background drag through the
# Cua Driver changed nothing on the canvas (the driver answered "effect:
# unverifiable", and captures before and after were identical); the same drag
# in the foreground drew. Canvases read the real pointer. So this is the one
# desktop tool that takes the user's mouse, and it asks every time, because the
# control_window card promised the pointer would not move.

MAX_STROKES = 40
STROKE_MS = 350
STROKE_STEPS = 24


def _strokes(value, size: "tuple[int, int]") -> list[dict]:
    """Every stroke checked before any is drawn."""
    if not isinstance(value, list) or not value:
        raise ValueError('drag_at needs a list of strokes, e.g. '
                         '[{"from": [400, 300], "to": [600, 500]}].')
    if len(value) > MAX_STROKES:
        raise ValueError(f"{len(value)} strokes is more than one call may make "
                         f"({MAX_STROKES}). Draw in parts.")
    width, height = size
    parsed = []
    for index, stroke in enumerate(value, 1):
        try:
            (x1, y1), (x2, y2) = stroke["from"], stroke["to"]
            x1, y1, x2, y2 = (int(round(float(v))) for v in (x1, y1, x2, y2))
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"stroke {index} needs 'from' and 'to' as [x, y].")
        for x, y in ((x1, y1), (x2, y2)):
            if not (0 <= x < width and 0 <= y < height):
                raise ValueError(
                    f"stroke {index} goes outside the window, which is {width}×{height} "
                    "(coordinates from its top-left). Nothing was drawn.")
        parsed.append({"from": (x1, y1), "to": (x2, y2),
                       "shift": _truthy(stroke.get("shift"))})
    return parsed


def _drag_at(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        target = active.target
        strokes = _strokes(args.get("strokes"), target.size)
        left, top = target.bounds[0], target.bounds[1]

        def one(stroke: dict) -> str:
            (x1, y1), (x2, y2) = stroke["from"], stroke["to"]
            held = {"modifier": ["shift"]} if stroke["shift"] else {}

            def gesture() -> str:
                cua_driver.call("drag", pid=target.pid, window_id=target.hwnd,
                                from_x=x1, from_y=y1, to_x=x2, to_y=y2,
                                duration_ms=STROKE_MS, steps=STROKE_STEPS,
                                delivery_mode="foreground", **held)
                return (f"dragged from ({x1}, {y1}) to ({x2}, {y2})"
                        + (" holding Shift" if held else ""))

            return active.act("drag", f"drag from ({x1}, {y1}) to ({x2}, {y2})",
                              gesture, at=(left + x1, top + y1),
                              route=actions.ROUTE_FOREGROUND)

        # The Primnox panel steps out of the strokes' way, and the foreground
        # comes back to it after the last one.
        areas = [presence.gesture_area((left + s["from"][0], top + s["from"][1]),
                                       (left + s["to"][0], top + s["to"][1])) for s in strokes]
        with presence.borrowing(target.hwnd, areas):
            done, stopped = _holding_input(strokes, one, _hold_seconds(len(strokes)))
        if stopped:
            return _fail(_taken_back_note(len(done), len(strokes)), failures.USER_INTERVENED)
        return _ok(f"made {len(done)} drag(s) in {target.title}",
                   "\n".join(done) + "\n\nRead the window, or capture it, to see the result.")
    return _guard(run, verb="drag", ctx=ctx, args=args)


def _describe_drag(args: dict) -> str:
    strokes = args.get("strokes") if isinstance(args.get("strokes"), list) else []
    count = len(strokes)
    return (f"Primnox wants to use your mouse for a moment, to make {count} "
            f"drag{'' if count == 1 else 's'} in the window it is controlling. That window "
            "will come to the front, and your mouse and keyboard will be held for those "
            "seconds so nothing you do gets mixed into the drawing. Hold Esc to stop it "
            "at any time. Your window comes back afterwards.")


register(ToolSpec(
    name="drag_at",
    description=("Press, move and release the mouse in a controlled window — to draw in "
                 "Paint, or drag where only real mouse input works. Takes the user's "
                 "mouse for a moment. Several strokes in one call."),
    parameters={
        **_window_argument(),
        "strokes": {"type": "array", "required": True,
                    # Measured through the app: asked for a sun, the model
                    # dragged (868, 524) -> (1068, 524) with Shift, a box with
                    # no height, so Paint drew a circle of size zero.
                    "description": ("Each {\"from\": [x, y], \"to\": [x, y]}, in pixels from "
                                    "the window's top-left (list_windows gives its size). A "
                                    "shape tool draws inside the box between the two corners: "
                                    "a circle of radius r at (cx, cy) is from [cx-r, cy-r] to "
                                    "[cx+r, cy+r] with \"shift\": true. A line tool draws from "
                                    "one end to the other. The same from and to is a click.")},
    },
    danger=HIGH,
    always_ask=True,
    available=_driver_ready,
    prompt=_describe_drag,
    precheck=_window_precheck,
    handler=_drag_at,
))


def _client_to_screen(target, x: int, y: int) -> "tuple[int, int] | None":
    """Where a click_at coordinate actually is on the glass.

    click_at works in client space — the window's content, excluding its
    frame — and the pointer draws in screen space, so the two disagree by the
    border and title bar. Asking Windows is the only way to be right about
    that: the offset differs per window style, per DPI, and per theme.
    """
    try:
        screen_x, screen_y = win32gui.ClientToScreen(target.hwnd, (x, y))
        return (screen_x, screen_y)
    except Exception:
        # A window that closed between the call and here. The click is about
        # to fail with a sentence that says so; the pointer just stays put.
        return None


def _scroll_window(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        clicks = int(args.get("clicks") or -3)
        link = chromium.page_link(active.target)
        if link is not None:
            try:
                result = active.act(
                    "scroll", f"scroll {'up' if clicks > 0 else 'down'}",
                    lambda: chromium.wheel(link, clicks), route=actions.ROUTE_PROTOCOL)
                return _ok(result, f"{result}. Read the page again to see what came into view.")
            finally:
                link.close()
        left, top, right, bottom = active.target.bounds
        x, y = (right - left) // 2, (bottom - top) // 2
        hwnd = active.target.hwnd
        step = workflows.step_for("scroll", None, {"clicks": clicks})
        result = active.act(
            "scroll", f"scroll {'up' if clicks > 0 else 'down'}",
            lambda: actions.scroll(hwnd, x, y, clicks=clicks), step=step,
            at=_centre(active.target.bounds), route=actions.ROUTE_MESSAGE)
        return _ok(result)
    return _guard(run, verb='scroll', ctx=ctx, args=args)


register(ToolSpec(
    name="scroll_window",
    description="Scroll a controlled window. Negative scrolls down.",
    parameters={
        **_window_argument(),
        "clicks": {"type": "integer", "required": False,
                   "description": "Wheel clicks; negative is down. Defaults to -3."},
    },
    danger=LOW,
    handler=_scroll_window,
))


def _key_token(token: str) -> bool:
    """A key, a combination ('ctrl+l'), or a run of characters ('482')."""
    low = token.lower()
    if low in actions.VK or low in actions.MODIFIERS or set(low) <= actions._CHARACTER_KEYS:
        return True
    parts = [p for p in re.split(r"[+\-]", low) if p]
    return bool(parts) and "+" in low and all(
        p in actions.VK or p in actions.MODIFIERS or len(p) == 1 for p in parts)


def _key_sequence(raw: str) -> list[str]:
    """Split "ctrl+l mail.google.com enter" into its steps.

    Measured 2026-11-21/22: 8 of 42 press_keys calls failed, every one a mixed
    string. "ctrl+l enter" was read as ONE shortcut ("got ['l', 'enter']") and
    "mail.google.com enter" as a key named 'mail.google.com'. What was meant is
    a sequence: shortcuts pressed, text typed, in order. A plain run like
    "4 8 2 enter" is left whole, since press_keys already presses it in order.
    """
    tokens = raw.replace(",", " ").split()
    if len(tokens) < 2:
        return [raw]
    mixed = any("+" in t.strip("+") for t in tokens) or any(not _key_token(t) for t in tokens)
    return tokens if mixed else [raw]


def _press_sequence(steps: list[str], args: dict, ctx: ToolContext) -> dict:
    """Each step through the ordinary press or type path, so focus rules and
    verification apply to every one of them. Stops at the first failure and
    says which steps already ran."""
    done: list[str] = []
    for step in steps:
        if _key_token(step):
            result = _press_keys(dict(args, keys=step), ctx)
        else:
            result = _type_into({"window": args.get("window"), "text": step,
                                 "take_focus": args.get("take_focus")}, ctx)
        if result.get("status") != "success":
            ran = f" Already done: {'; '.join(done)}." if done else ""
            return dict(result, summary=f"step {len(done) + 1} of {len(steps)} ({step!r}) failed: "
                                        f"{result.get('summary')}{ran}",
                        output=f"{result.get('output')}{ran}")
        done.append(result.get("summary") or step)
    return _ok(f"{len(steps)} steps: " + "; ".join(done),
               "\n".join(f"{i}. {s}" for i, s in enumerate(done, 1))
               + "\nRead the window to confirm the result.")


def _press_keys(args: dict, ctx: ToolContext) -> dict:
    steps = _key_sequence((args.get("keys") or "").strip())
    if len(steps) > 1 or (steps[0] and " " not in steps[0] and not _key_token(steps[0])):
        return _press_sequence(steps, args, ctx)

    def run() -> dict:
        active = _session(ctx, args)
        raw = args.get("keys") or ""
        keys = [k for k in (raw.replace("-", "+").split("+")) if k.strip()]
        take_focus = _truthy(args.get("take_focus"))
        target = active.target

        link = chromium.page_link(target)
        if link is not None:
            try:
                result = active.act("keys", f"press {'+'.join(keys)}",
                                    lambda: chromium.press_keys(link, keys),
                                    route=actions.ROUTE_PROTOCOL)
                return _ok(result, f"{result}. Read the page to confirm it took effect.")
            except chromium.Unavailable as exc:
                return _fail(str(exc))
            finally:
                link.close()

        # What to compare the window with, when it has been read. Not a browser's: a key there changes the page, whose title and tabs
        # the check below already watches, and reading all of one is slow.
        before = None if browser_tabs.is_browser(target) else active.snapshot
        looks = before is not None and not before.blind
        beside = _windows_beside(target) if looks else None
        titled = browser_tabs.observe(target)

        def press():
            return actions.press_keys(target, keys, take_focus=take_focus)

        verifier = browser_tabs.key_verifier(
            target, titled, take_focus=take_focus, **({"tries": 1} if looks else {}))

        # Only the background form is recorded. A replay that quietly seizes
        # focus is not something to build by accident.
        step = (workflows.step_for("keys", None, {"keys": raw})
                if not take_focus else None)
        try:
            result = active.act(
                "keys", f"press {'+'.join(keys)}", press, step=step,
                route=(actions.ROUTE_FOREGROUND if take_focus
                       else actions.ROUTE_ATTACHED),
                verify=verifier)
        except actions.NeedsFocus as exc:
            # Not a failure of the session — a refusal with a route out of it.
            return _fail(str(exc))
        outcome = verifier.last
        if outcome is not None and outcome.effect == "confirmed":
            result = f"{result} — {outcome.detail}"
        elif looks and (pressed := _after_press(
                active, before.elements[0].ref if before.elements else "e", before, beside, KEY_LOOK_S)) is not None:
            # A dialog that Ctrl+S opened took a read of its own to be found. Nothing to see keeps what the check said, which is
            # what to try next.
            changed = browser_tabs.describe_change(titled, browser_tabs.observe(target))
            if changed or pressed[0] != NO_CHANGE:
                short = result.split(" — NOT VERIFIED")[0].split(" — read the window")[0]
                said = "; ".join(x for x in (changed, pressed[0] if pressed[0] != NO_CHANGE else "") if x)
                return _ok(f"{short} — {said}", pressed[1].replace("after the press", "after the keys"))
        return _ok(result, verified=bool(outcome and outcome.effect == "confirmed"))
    return _guard(run, verb='keys', ctx=ctx, args=args)


register(ToolSpec(
    name="press_keys",
    description=("Press a key, a key combination, or a run of keys in a "
                 "controlled window, in the background. Confirm the effect "
                 "with read_window afterwards — the keys are delivered, but "
                 "whether the application acted on them cannot be seen from "
                 "here."),
    parameters={
        **_window_argument(),
        "keys": {"type": "string", "required": True,
                 "description": "A key ('enter', 'f2'), a combination "
                                "('ctrl+s', 'ctrl+shift+end'), or several keys "
                                "pressed in order, separated by spaces: "
                                "'4 8 2 multiply 3 7 enter', or just '482'. Text "
                                "and shortcuts can be mixed, run in order: "
                                "'ctrl+l example.org enter' presses ctrl+l, "
                                "types example.org, then presses enter."},
        "take_focus": {"type": "boolean", "required": False,
                       "description": "Permit bringing the window to the front "
                                      "if the background route is refused, "
                                      "which interrupts the user. Rarely needed."},
    },
    danger=LOW,
    handler=_press_keys,
))


# ── Undo ─────────────────────────────────────────────────────────────────────

# ── Running several steps in one call ───────────────────────────────────────
#
# The loop this replaces is `think -> act -> think -> act`, and most of the
# thinking in it is not thinking. Filling three fields and pressing Save is
# four model calls, three of which decide nothing: the plan was complete
# before the first one.
#
# What made batching unsafe until now was not the sequencing, it was that a
# step could report success without having worked. Multiply that by k steps
# and a batch does not fail, it drifts — the second step operates a window the
# first one did not actually change, and the result reads as a clean run. The
# Verifier is what makes this safe to build: a step whose effect is
# contradicted fails, and a failed step stops the batch.
#
# The executor deliberately does not reimplement any step. It calls the same
# handlers a single tool call would, so verification, undo journalling,
# recording, the pointer and provenance all behave identically whether an
# action arrives alone or as step three of five. A batch executor with its own
# copy of that logic is a batch executor that drifts away from it.

_BATCH_STEPS = {
    "read": ("_read_window", lambda s: {}),
    "click": ("_click_element", lambda s: {"ref": s.get("ref", "")}),
    "type": ("_type_into", lambda s: {"ref": s.get("ref", ""),
                                      "text": s.get("text", ""),
                                      "append": s.get("append")}),
    "scroll": ("_scroll_window", lambda s: {"clicks": s.get("clicks")}),
    "keys": ("_press_keys", lambda s: {"keys": s.get("keys", "")}),
    "wait": ("_wait_for", lambda s: {"condition": s.get("condition", "settles"),
                                     "what": s.get("what", ""),
                                     "role": s.get("role"),
                                     "timeout_s": s.get("timeout_s")}),
}

# A model writing a batch reaches for the names of the tools it already knows.
# Measured on 2026-09-18: 4 of 18 steps were `press_keys` or `wait_for`, and
# each one made the batch refuse the whole plan.
_BATCH_ALIASES = {"read_window": "read", "click_element": "click", "type_into": "type",
                  "scroll_window": "scroll", "press_keys": "keys", "wait_for": "wait"}

# In a batch, a press before the last one: what it changed isn't looked at, for the next step is already decided and the whole batch says at its end
# what the window has become. Eight presses in Calculator took 6 s, nearly all of it looking.
_BRIEF = "_brief"
BRIEF_S = 0.05
# A step that couldn't begin right after such a press gets this long, once: a field may take a moment to be there.
CATCH_UP_S = 0.45
_DID_NOT_BEGIN = frozenset({failures.TARGET_NOT_FOUND, failures.PRECONDITION_FAILED, failures.UI_NOT_READY, failures.WINDOW_CHANGED})

# The action budget. Not a technical limit — it is the structural answer to a
# small model that emits forty steps because it has lost track of what it is
# doing. Eight is more than any single UI interaction needs and few enough
# that a run which goes wrong goes wrong where somebody can still read it.
MAX_BATCH_STEPS = 8


def _run_steps(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        steps = args.get("steps")
        if not isinstance(steps, list) or not steps:
            return _fail("run_steps needs a list of steps.",
                         failures.PRECONDITION_FAILED)
        if len(steps) > MAX_BATCH_STEPS:
            return _fail(
                f"{len(steps)} steps is more than one batch may run "
                f"({MAX_BATCH_STEPS}). Run the first {MAX_BATCH_STEPS}, look "
                "at the result, then decide the rest — a plan this long is "
                "usually a plan that stopped tracking what the window is "
                "doing.", failures.PRECONDITION_FAILED)

        # Parsed and classified BEFORE anything runs. A batch that turns out
        # to contain an undeclared verb halfway through has already done the
        # first half, and there is no putting that back.
        parsed = []
        for index, step in enumerate(steps, 1):
            if not isinstance(step, dict):
                return _fail(f"step {index} is not an object.",
                             failures.PRECONDITION_FAILED)
            verb = (step.get("verb") or step.get("kind") or "").strip().lower()
            verb = _BATCH_ALIASES.get(verb, verb)
            if verb not in _BATCH_STEPS:
                return _fail(
                    f"step {index}: {verb!r} is not something a batch can run. "
                    f"Available: {', '.join(sorted(_BATCH_STEPS))}.",
                    failures.PRECONDITION_FAILED)
            parsed.append((verb, step))

        # The batch's class is the worst thing in it, never the average: nine
        # reads and one keystroke that sends a message is a send.
        severity = operations.batch_severity(
            [operations.Operation(verb) for verb, _ in parsed
             if verb in operations.VERBS])

        active = _session(ctx, args)
        window = args.get("window")

        # Announced on the timeline BEFORE the first step, not summarised
        # after the last. This package's safety argument is that the user
        # watches actions happen and can cut the session mid-run; a batch
        # breaks that argument unless the announcement covers the whole batch,
        # because by the time step one appears, steps two through five are
        # already committed to. Worst case rather than average, for the same
        # reason `batch_severity` takes a max: nine reads and one send is a
        # send, and that is the sentence somebody needs before it runs.
        announced = active.record(
            "batch",
            f"about to run {len(parsed)} steps ({', '.join(v for v, _ in parsed)}) "
            f"— worst case {severity}",
            status="running", provenance=active.provenance(None))

        lines = [f"{len(parsed)} steps, worst case {severity}:"]
        began = active.snapshot
        brief = False
        for index, (verb, step) in enumerate(parsed, 1):
            name, arguments = _BATCH_STEPS[verb]
            payload = {k: v for k, v in arguments(step).items() if v is not None}
            if window:
                payload["window"] = window
            was_brief, brief = brief, verb == "click" and index < len(parsed) and parsed[index][0] in ("click", "type")
            if brief:
                payload[_BRIEF] = True
            result = globals()[name](payload, ctx)
            if result.get("status") == "error" and was_brief and result.get("code") in _DID_NOT_BEGIN:
                time.sleep(CATCH_UP_S)
                result = globals()[name](payload, ctx)
            if brief and result.get("status") != "error":
                time.sleep(BRIEF_S)
            if result.get("status") == "error":
                lines.append(f"  {index}. {verb}: STOPPED — {result['summary']}")
                lines.append(
                    f"\nStopped at step {index} of {len(parsed)}. Steps "
                    f"{index + 1}-{len(parsed)} did NOT run. The window is in "
                    "whatever state step " + str(index - 1 if index > 1 else 1)
                    + " left it, which is not the state the rest of the plan "
                    "assumed — read it before continuing.")
                active.settle(announced, "failed", announced["description"],
                              f"stopped at step {index} of {len(parsed)} ({verb})")
                return {"status": "error", "summary": "\n".join(lines),
                        "output": "\n".join(lines),
                        "code": result.get("code", failures.EXECUTION_FAILED),
                        "recovery": result.get("recovery", failures.STOP),
                        "completed_steps": index - 1}
            lines.append(f"  {index}. {verb}: {result['summary']}")

        ended = active.snapshot
        if began is not None and ended is not None and ended is not began and (told := _telling(began, ended)):
            summary, output = _said_of(told, began, ended)
            lines.append(f"\nAll {len(parsed)} steps completed, and {summary}.\n{output}")
        else:
            lines.append(f"\nAll {len(parsed)} steps completed. Read the window to "
                         "see where it ended up.")
        active.settle(announced, "done", announced["description"],
                      f"all {len(parsed)} steps ran")
        return _ok(f"ran {len(parsed)} steps on {active.target.title}",
                   _bounded("\n".join(lines), "run_steps-output.txt", ctx))

    return _guard(run)


register(ToolSpec(
    name="run_steps",
    description=("Run several steps on a controlled window in one call, in "
                 "order. Stops at the first step that fails or cannot be "
                 "verified. Use this when the whole plan is already known."),
    parameters={
        **_window_argument(),
        "steps": {"type": "array", "required": True,
                  "description": "Steps in order. Each is an object with a "
                                 "'verb' (read, click, type, scroll, keys, "
                                 "wait) and that verb's arguments, e.g. "
                                 "{\"verb\": \"type\", \"ref\": \"e12@3\", "
                                 "\"text\": \"hello\"}."},
    },
    danger=LOW,
    handler=_run_steps,
))


def _undo_last(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        return _ok(active.undo())
    return _guard(run)


register(ToolSpec(
    name="undo_last",
    description=("Reverse the last change Primnox made to a controlled window "
                 "that can be reversed — text it set, a toggle it flipped. "
                 "Button presses cannot be undone; this says so rather than "
                 "guessing."),
    parameters=_window_argument(),
    danger=LOW,
    handler=_undo_last,
))


# ── Record and replay ────────────────────────────────────────────────────────

def _record_workflow(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        action = (args.get("action") or "start").strip().lower()

        if action == "start":
            active.start_recording()
            return _ok(f"recording actions on {active.grant.label}",
                       "Recording. Everything clicked, typed, scrolled or "
                       "pressed from now on becomes a step. Call this again "
                       "with action 'save' and a name to finish.")

        if action != "save":
            return _fail("action must be 'start' or 'save'")

        name = (args.get("name") or "").strip()
        if not name:
            return _fail("a workflow needs a name to be saved under")
        steps = active.stop_recording()
        if not steps:
            return _fail(
                "Nothing was recorded, so there is no workflow to save. Start "
                "recording BEFORE doing the actions that should be replayable.")

        doc = workflows.document(name, active.grant.handle,
                                 active.grant.label, steps)
        stored = assets.ingest_bytes(
            workflows.to_bytes(doc), f"{name}.workflow.json",
            source="tool_output", conversation_id=ctx.conversation_id,
            turn_id=ctx.turn_id)
        return _ok(f"saved workflow {name!r} ({len(steps)} steps)",
                   workflows.describe(doc) + f"\n\nAsset id: {stored['id']}. "
                   "Replay it with replay_workflow.",
                   result_ref=stored["id"])
    return _guard(run)


register(ToolSpec(
    name="record_workflow",
    description=("Start recording what you do to a controlled window, then "
                 "save it as a replayable workflow. Steps are recorded by "
                 "what they act on, so a replay works on a window that has "
                 "moved or been reopened."),
    parameters={
        **_window_argument(),
        "action": {"type": "string", "required": True,
                   "description": "'start' to begin recording, 'save' to finish."},
        "name": {"type": "string", "required": False,
                 "description": "What to call the workflow. Required to save."},
    },
    danger=LOW,
    persistent=True,
    handler=_record_workflow,
))


def _replay_workflow(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = _session(ctx, args)
        asset_id = (args.get("workflow") or "").strip()
        if not asset_id:
            return _fail("which workflow? Pass the asset id record_workflow returned.")

        doc = workflows.parse(_asset_bytes(asset_id))
        steps = doc.get("steps") or []
        if not steps:
            return _fail(f"workflow {doc.get('name')!r} has no steps in it")

        done: list[str] = []
        for index, step in enumerate(steps, 1):
            # Re-read between every step. A recording is not a macro played
            # into the void: each step resolves against what is on screen at
            # that moment, which is what lets it notice the thing it wanted is
            # gone rather than clicking where it used to be.
            snapshot = active.read_tree()
            outcome = _replay_step(active, snapshot, step)
            if outcome is None:
                selector = step.get("selector") or {}
                return _fail(
                    f"Replay stopped at step {index} of {len(steps)}: could "
                    f"not find {selector.get('role', 'the element')} "
                    f"{selector.get('name', '')!r} in "
                    f"{active.grant.label}.\n"
                    + (f"Completed first: {'; '.join(done)}.\n" if done else "")
                    + "The window is not in the state this workflow expects. "
                      "It stops here rather than running the rest against a "
                      "state its earlier steps never established.")
            done.append(outcome)

        return _ok(f"replayed {doc.get('name')!r} — {len(done)} steps",
                   "\n".join(f"{i}. {d}" for i, d in enumerate(done, 1)))
    return _guard(run)


def _replay_step(active: sessions.Session, snapshot: tree.Snapshot,
                 step: dict) -> "str | None":
    """Run one recorded step, or return None if it cannot be resolved."""
    kind = step.get("kind")
    arguments = step.get("arguments") or {}
    selector = step.get("selector")

    if selector:
        element = tree.resolve_selector(snapshot, selector)
        if element is None:
            return None
        if kind == "click":
            return active.act("click", f"replay: click {element.name or element.role}",
                              lambda: actions.invoke(element),
                              route=actions.ROUTE_PATTERN)
        if kind == "type":
            text = arguments.get("text", "")
            if arguments.get("append"):
                text = (element.value or "") + text
            return active.act("type", f"replay: type into {element.name or element.role}",
                              lambda: actions.set_value(element, text),
                              route=actions.ROUTE_PATTERN)
        return None

    hwnd = active.target.hwnd
    if kind == "click":
        x, y = int(arguments.get("x", 0)), int(arguments.get("y", 0))
        return active.act("click", f"replay: click at ({x}, {y})",
                          lambda: actions.click_point(
                              hwnd, x, y,
                              button=arguments.get("button", "left"),
                              double=_truthy(arguments.get("double"))),
                          route=actions.ROUTE_MESSAGE)
    if kind == "scroll":
        left, top, right, bottom = active.target.bounds
        x, y = (right - left) // 2, (bottom - top) // 2
        clicks = int(arguments.get("clicks", -3))
        return active.act("scroll", "replay: scroll",
                          lambda: actions.scroll(hwnd, x, y, clicks=clicks),
                          route=actions.ROUTE_MESSAGE)
    if kind == "keys":
        raw = arguments.get("keys", "")
        keys = [k for k in raw.replace("-", "+").split("+") if k.strip()]
        return active.act("keys", f"replay: press {raw}",
                          lambda: actions.press_keys(active.target, keys),
                          route=actions.ROUTE_ATTACHED)
    return None


register(ToolSpec(
    name="replay_workflow",
    description=("Run a saved workflow against a controlled window. It "
                 "re-reads the window between steps and stops at the first "
                 "step it cannot resolve."),
    parameters={
        **_window_argument(),
        "workflow": {"type": "string", "required": True,
                     "description": "The asset id of a saved workflow."},
    },
    danger=LOW,
    handler=_replay_workflow,
))


# ── Ending ───────────────────────────────────────────────────────────────────

def _end_control(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        handle = (args.get("window") or "").strip()
        # `all` arrives as a real bool from a native tool call and as a string
        # from the emulated protocol, where a model writes JSON by hand. The
        # first version called `.strip()` on whatever came in and raised
        # AttributeError on `True` — so releasing every window, the one call
        # that matters most when something has gone wrong, was the call that
        # crashed.
        if _truthy(args.get("all")):
            closed = sessions.close_all(args.get("reason") or "finished",
                                        conversation_id=ctx.conversation_id)
            return _ok(f"released {closed} window(s)")

        summary = sessions.close_session(
            ctx.conversation_id, handle or None, args.get("reason") or "finished")
        if summary is None:
            return _ok("no window was under control")
        return _ok(f"released {summary['window']} after "
                   f"{summary['actions']} actions")
    return _guard(run)


register(ToolSpec(
    name="end_control",
    # "Do this as soon as the task is done" cost a call at the end of every task, for what the end of the reply does anyway (session.py TURN_ENDS).
    description=("Release a controlled window in the middle of a reply, when the "
                 "rest of it doesn't need that window. Not at the end: control "
                 "ends by itself when your reply does."),
    parameters={
        **_window_argument(),
        "all": {"type": "boolean", "required": False,
                "description": "Release every controlled window."},
        "reason": {"type": "string", "required": False,
                   "description": "Why the session is ending."},
    },
    danger=LOW,
    handler=_end_control,
))
