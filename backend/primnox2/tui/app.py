"""The screen itself: the chats, the conversation, the box to write in, and what each key does."""
from __future__ import annotations

import asyncio
import io
import json
import os
import queue
import re
import subprocess
import threading
import time
from pathlib import Path

from rich.console import Console
from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.widgets import Markdown, OptionList, Static, TextArea
from textual.widgets.option_list import Option

from .. import cli as shared
from ..child_env import child_env
from ..cli import COUNTED, FINAL, SPIN, BackendError, Commands, Follower, Unreachable, compact_num
from ..context.cards import Live, in_words
from ..said_safely import clean
from . import look
from .parts import Ask, Reply, Step, Write
from .sheets import Changes, Pick, Say, Words
from .words import ALIASES, COMMANDS, KEYS, MODES, expand, one_line

EARLIER = 30                    # turns put on the screen when a chat is opened
WANTS = "Primnox wants to: "
NARROW = 96                     # columns under which the list of chats makes room


class Paper:
    """Where the line-by-line client's own lists are written, to be read on a sheet instead of printed."""

    tty_in = True
    oneshot = False
    json = False

    def __init__(self, width: int = 78) -> None:
        self.ui = self.out = self.err = Console(file=io.StringIO(), force_terminal=True, color_system="truecolor", width=width, highlight=False)
        self.col0 = True

    def line(self, markup: str = "") -> None:
        self.ui.print(markup)

    def text(self, said: str) -> None:
        self.ui.print(said, markup=False)

    def newline(self) -> None: ...

    def unspin(self) -> None: ...

    def ask_line(self, _prompt: str) -> None:
        return None

    def read(self) -> Content:
        said, self.ui.file = self.ui.file.getvalue(), io.StringIO()
        return Content.from_rich_text(Text.from_ansi(said.rstrip("\n")))


class Turn(Vertical):
    """One message, and all that came of it."""

    def __init__(self, turn_id: str, text: str) -> None:
        super().__init__(classes="turn")
        self.turn_id, self.text = turn_id, clean(text)
        self.reply: "Reply | None" = None
        self.said = ""                  # all of the reply's words that were streamed
        self.cards = Live()
        self.steps: list[Step] = []
        self.asks: dict[str, Ask] = {}
        self.asked: set[str] = set()
        self.assets: list[str] = []
        self.thinking: "Static | None" = None
        self.thought = ""
        self.status = "queued"
        self.since = time.monotonic()

    def compose(self) -> ComposeResult:
        yield Static(Content(self.text), classes="you")

    async def words(self, text: str) -> None:
        text = clean(text)
        if not text or (self.reply is None and not text.strip()):
            return
        self.thinking = None
        if self.reply is None:
            for s in self.steps[-1:]:
                s.add_class("last")
            self.reply = Reply()
            await self.mount(self.reply)
            text = text.lstrip()
        self.said += text
        await self.reply.more(text)

    async def end_words(self) -> None:
        if self.reply is not None:
            await self.reply.done()
            self.reply = None

    async def step(self, name: str, arguments: "dict | None") -> Step:
        await self.end_words()
        s = Step(name, arguments)
        self.steps.append(s)
        await self.mount(s)
        return s

    def running(self, name: "str | None" = None) -> "Step | None":
        return next((s for s in reversed(self.steps) if s.state == "running" and name in (None, s.tool)), None)

    async def note(self, text: "str | Content", kind: str = "note") -> None:
        await self.mount(Static(Content(clean(text)) if isinstance(text, str) else text, classes=kind))


class PrimnoxTerminal(App):
    TITLE = "Primnox"
    CSS = look.CSS
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        Binding("escape", "stop", "Stop", show=False), Binding("ctrl+k", "find", "Find", priority=True), Binding("ctrl+n", "new", "New chat", priority=True), Binding("ctrl+o", "chats", "Chats", priority=True),
        Binding("ctrl+l", "model", "Model", priority=True), Binding("ctrl+b", "side", "List", priority=True), Binding("ctrl+g", "changes", "Changes", priority=True),
        Binding("ctrl+y", "copy_reply", "Copy", priority=True), Binding("shift+tab", "mode_or_back", "Mode", priority=True), Binding("ctrl+q", "quit", "Leave", priority=True),
        Binding("ctrl+c", "break", show=False), Binding("f1", "keys", "Help"),
        Binding("pageup", "page(-1)", show=False, priority=True), Binding("pagedown", "page(1)", show=False, priority=True),
    ]

    def __init__(self, cli, *, code: "dict | None" = None, first: str = "") -> None:
        super().__init__()
        self.cli = cli
        cli.term = Paper()
        self.backend = cli.backend
        self.code, self.first = code, first
        self.turns: dict[str, Turn] = {}
        self.now: "Turn | None" = None          # the one being answered
        self.doing = "Thinking"
        self.waiting: list[str] = []
        self.chats: list[dict] = []
        self.projects: list[dict] = []
        self.models: list[dict] = []
        self.own_commands: list[dict] = []
        self.git: dict = {}
        self.full = 0                           # how much of the model's window is taken, percent
        self.offline = False
        self.away = False
        self.beat = 0
        self.leaving = 0.0
        self.shell_ok = False
        self.side_wish: "bool | None" = None
        self.offers: list[tuple[str, str, str]] = []
        self._over = threading.Event()
        self._opening = 0

    # ── the screen ───────────────────────────────────────────────────────────
    def compose(self) -> ComposeResult:
        with Horizontal(id="all"):
            yield OptionList(id="side")
            with Vertical(id="main"):
                yield VerticalScroll(id="talk")
                with Vertical(id="below"):
                    yield Static(id="waiting")
                    yield OptionList(id="suggest")
                    yield Write()
                    yield Static(id="bar")

    def on_mount(self) -> None:
        for t in look.themes():
            self.register_theme(t)
        kept = _kept()
        self.theme = kept.get("theme") if kept.get("theme") in look.NAMES else look.DEFAULT
        self.side_wish = kept.get("side") if isinstance(kept.get("side"), bool) else None
        self.query_one("#talk").can_focus = False
        self.query_one("#talk", VerticalScroll).anchor()
        self.query_one("#suggest").can_focus = False
        self.box.focus()
        self._fit()
        self.set_interval(0.12, self._tick)
        self.set_interval(300, self.hear_team)
        self._listen()
        self.refresh_lists()
        self.hear_team()
        if self.cli.cid:
            self.open_chat({"id": self.cli.cid, "title": self.cli.title, "incognito": self.cli.incognito}, code=self.code, first=self.first)
        else:
            self._home()
            if self.first:
                self.send(self.first)

    @property
    def box(self) -> Write:
        return self.query_one(Write)

    @property
    def talk(self) -> VerticalScroll:
        return self.query_one("#talk", VerticalScroll)

    def on_resize(self) -> None:
        self._fit()

    def _fit(self) -> None:
        wide = self.size.width >= NARROW
        self.query_one("#side").display = wide if self.side_wish is None else self.side_wish and self.size.width >= 60

    def _home(self) -> None:
        hints = [("/", "commands"), ("@", "a file"), ("Ctrl+K", "find anything"), ("F1", "all keys")]
        said: list = [Content.styled("\n".join(look.MARK), "$primary bold"), "\n\n"]
        if self.code:
            said += ["Working in ", Content.styled(clean(self.code.get("folder")), "bold"), "\n", Content.styled(MODES.get(str(self.code.get("mode")), MODES["ask"])[1], "$foreground 60%"), "\n\n"]
        elif self.cli.args.incognito:
            said += ["This chat is never saved.\n", Content.styled(_no_markup(COUNTED), "$foreground 50%"), "\n\n"]
        for key, about in hints:
            said += [Content.styled(f"{key:<8}", "$accent"), Content.styled(f"{about}\n", "$foreground 60%")]
        self.talk.mount(Static(Content.assemble(*said), id="home"))
        self._draw_bar()

    def _draw_bar(self) -> None:
        bits: list = []
        if self.offline:
            bits.append(Content.styled("Primnox has closed. Waiting for it…", "$warning"))
        bits.append(Content.styled(clean(self.cli.model_override or self.cli.model_label), "$accent"))
        if self.code:
            bits.append(MODES.get(str(self.code.get("mode")), MODES["ask"])[0])
            if self.git.get("repo"):
                n = len(self.git.get("files") or [])
                bits.append(clean(self.git.get("branch") or "no branch") + (f", {n} changed" if n else ""))
        elif self.cli.incognito or (self.cli.args.incognito and not self.cli.cid):
            bits.append(Content.styled("Not saved", "$warning"))
        if self.full:
            bits.append(Content.styled(f"{self.full}% full", "$warning") if self.full >= 80 else f"{self.full}% full")
        u = self.cli.session_usage
        if u["cost"]:
            bits.append(f"${u['cost']:.3f}")
        self.query_one("#bar", Static).update(Content("  ·  ").join([b if isinstance(b, Content) else Content(b) for b in bits]))

    def _tick(self) -> None:
        self.beat += 1
        if not (rows := self.query(".busy")):
            return
        t = self.now
        if t is None:
            rows.remove()
            return
        said = "Waiting for your answer" if t.asks else self.doing
        rows.last(Static).update(Content.assemble(f"{SPIN[self.beat % len(SPIN)]} {said}", Content.styled(f"  {int(time.monotonic() - t.since)} s, Esc stops it", "$foreground 40%")))

    async def _busy(self) -> None:
        """The line that says it is at work stays the last one."""
        await self.query(".busy").remove()
        if self.now is not None:
            await self.talk.mount(Static("", classes="busy"))

    def _title(self) -> None:
        if not self.is_headless and self._driver is not None:
            mark = "? " if self.now and self.now.asks else "… " if self.now else ""
            self._driver.write(f"\x1b]0;{mark}{one_line(self.cli.title or 'Primnox', 60)}\x07")

    def on_app_focus(self) -> None:
        self.away = False

    def on_app_blur(self) -> None:
        self.away = True

    def _call_back(self) -> None:
        """It is done, or needs them, and they are in another window."""
        if self.away:
            self.bell()

    def _wrong(self, exc: Exception) -> None:
        self.notify(clean(getattr(exc, "detail", None) or ("Primnox isn’t running." if isinstance(exc, Unreachable) else exc)), severity="error", timeout=8, markup=False)

    def _back(self, fn, *a) -> None:
        """From a thread, unless the screen is going."""
        if not self._over.is_set():
            try:
                self.call_from_thread(fn, *a)
            except RuntimeError:
                pass

    # ── what comes from the engine ───────────────────────────────────────────
    @work(thread=True, group="listen")
    def _listen(self) -> None:
        q = self.cli.stream.q
        while not self._over.is_set():
            try:
                batch = [q.get(timeout=0.25)]
            except queue.Empty:
                continue
            while len(batch) < 300:
                try:
                    batch.append(q.get_nowait())
                except queue.Empty:
                    break
            self._back(self._take, _joined(batch))

    async def _take(self, batch: list[dict]) -> None:
        for e in batch:
            kind = e.get("kind")
            if kind == "_fatal":
                self.notify(clean(self.cli.stream.fatal or "Primnox refused the connection."), severity="error", timeout=20, markup=False)
            elif kind in ("_disconnected", "_connected"):
                self.offline = kind == "_disconnected"
                self._draw_bar()
            elif kind == "sync.required":
                self._catch_up()
            elif e.get("conversation_id") == self.cli.cid and e.get("turn_id"):
                await self._event(str(kind), e["turn_id"], e.get("payload") or {})

    async def _turn(self, turn_id: str, text: str = "") -> Turn:
        t = self.turns.get(turn_id)
        if t is None:
            # Known before anything is waited for: the answer to the request and the engine's own event can come at once.
            t = self.turns[turn_id] = Turn(turn_id, text)
            await self.query("#home").remove()
            await self.talk.mount(t)
        elif not t.is_mounted:
            await self._until_there(t)
        return t

    async def _until_there(self, t: Turn) -> None:
        for _ in range(200):
            if t.is_mounted or self._over.is_set():
                return
            await asyncio.sleep(0.01)

    async def _event(self, kind: str, turn_id: str, p: dict) -> None:
        if kind == "turn.created":
            t = await self._turn(turn_id, (p.get("user_message") or {}).get("text") or "")
            await self._started(t)
            return
        t = self.turns.get(turn_id)
        if t is None or t.status in FINAL:
            return
        if kind == "token":
            await t.words(t.cards.feed(p.get("text") or ""))
            self.doing = "Making a card" if t.cards.making else "Writing"
        elif kind == "thinking":
            self.doing = "Thinking"
            if self.cli.show_thinking:
                t.thought += clean(p.get("text") or "")
                if t.thinking is None:
                    await t.end_words()
                    t.thinking = Static("", classes="thinking")
                    await t.mount(t.thinking)
                t.thinking.update(Content(t.thought.strip()))
        elif kind == "turn.status":
            self.doing = {"queued": "In line", "awaiting_input": "Waiting for you", "streaming": "Writing", "tool_running": "Working", "building_context": "Getting ready"}.get(str(p.get("status")), "Thinking")
        elif kind == "turn.waiting":
            self.doing = f"Waiting for the model, {p.get('ahead', 0)} ahead"
        elif kind == "turn.checking":
            self.doing = "Checking for private details" + ("" if p.get("percent") is None else f", {p['percent']}%")
        elif kind == "context.used":
            if p.get("budget"):
                self.full = min(100, round(100 * (p.get("tokens") or 0) / p["budget"]))
                self._draw_bar()
        elif kind == "plan.proposed" and p.get("plan"):
            await t.end_words()
            await t.mount(Reply(clean(p["plan"])))
        elif kind == "tool.call":
            t.thinking = None
            t.thought = ""
            if p.get("name") == "ask_user":             # the question itself is there to be seen
                return
            await t.step(str(p.get("name") or "tool"), p.get("arguments"))
            self.doing = "Working"
        elif kind == "tool.result":
            step = t.running(str(p.get("name") or "")) or (t.running() if p.get("name") != "ask_user" else None)
            if step:
                step.finish(str(p.get("status") or "done"), p.get("summary") or "", p.get("diff") or "", p.get("code") or "")
            self.doing = "Thinking"
        elif kind in ("sandbox.stdout", "sandbox.stderr", "code.output"):
            if step := t.running() or (t.steps[-1] if t.steps else None):
                step.output(str(p.get("line") or p.get("text") or ""))
        elif kind in ("permission.request", "question.asked"):
            await self._asks(t, kind == "question.asked", p)
        elif kind in ("permission.resolved", "question.resolved"):
            await self._settled(t, str(p.get("job_id")), None)
        elif kind == "sandbox.snapshot":
            t.assets += [a["asset_id"] for a in p.get("artifacts") or [] if a.get("asset_id") and a["asset_id"] not in t.assets]
        elif kind == "asset.ready":
            if p.get("asset_id") and p["asset_id"] not in t.assets:
                t.assets.append(p["asset_id"])
        elif kind in ("turn.notice", "drift.notice"):
            if p.get("message"):
                await t.end_words()
                await t.note(p["message"], "warn")
        elif kind == "turn.completed":
            await self._ended(t, "completed", p)
        elif kind == "turn.failed":
            await self._ended(t, "failed", p)
        elif kind == "turn.cancelled":
            await self._ended(t, "cancelled", p)

    async def _started(self, t: Turn) -> None:
        if t.status in FINAL or self.now is t:
            return
        self.now = t
        self.doing = "Thinking"
        await self._busy()
        self._title()

    async def _asks(self, t: Turn, question: bool, p: dict) -> None:
        job = p.get("job_id")
        if not job or job in t.asked or p.get("auto"):
            return
        t.asked.add(job)
        await t.end_words()
        given = [o for o in p.get("options") or [] if isinstance(o, dict) and o.get("id")]
        if question:
            a = Ask(job, p.get("question") or "Primnox has a question", [(o["id"], str(o.get("label") or o["id"]), str(o.get("description") or "")) for o in given], question=True)
        else:
            action, detail = clean(p.get("action") or "do something"), clean(p.get("detail") or "").strip()
            if re.fullmatch(r"[a-z0-9_]+", action):                # a tool's name says nothing to a person
                action, detail = (detail.split("\n")[0], "\n".join(detail.split("\n")[1:])) if detail else (action.replace("_", " "), "")
            words = {"allow_once": "Allow once", "allow_turn": "Allow for this reply", "allow_site": "Always on this site", "deny": "Don’t allow"}
            offered = [o for o in given if o["id"] in words] or [{"id": "allow_once"}, {"id": "deny"}]
            a = Ask(job, WANTS + action[:1].lower() + action[1:], [(o["id"], words[o["id"]], "") for o in offered], detail=detail, code=p.get("code") or "")
        t.asks[job] = a
        await t.mount(a)
        await self._busy()
        if not self.box.text.strip() and len(self.screen_stack) == 1:       # never in the middle of what they are writing
            a.query_one(OptionList).focus()
        self._title()
        self._call_back()

    async def _settled(self, t: Turn, job: str, said: "str | None") -> None:
        """Answered: here, on the phone or in the window."""
        a = t.asks.pop(job, None)
        if a is None:
            return
        had = a.has_focus_within
        about = a.heading.removeprefix(WANTS)
        said = {"Allow once": "Allowed once", "Allow for this reply": "Allowed for this reply", "Don’t allow": "Not allowed"}.get(said or "", said)
        note = Content.assemble(Content.styled(said or "Answered elsewhere", "$accent"), Content.styled(f"  {about}", "$foreground 50%"))
        await t.mount(Static(note, classes="note" if a.question else "settled"), before=a)
        await a.remove()
        if had:                             # another may have come while this one went
            following = next(iter(t.asks.values()), None)
            (following.query_one(OptionList) if following else self.box).focus()
        self._title()

    @on(Ask.Answered)
    async def _answered(self, e: Ask.Answered) -> None:
        t = next((t for t in self.turns.values() if e.ask.job in t.asks), None)
        if t:
            await self._settled(t, e.ask.job, e.label)
            self._send_answer(e.ask.job, e.choice)

    @work(thread=True)
    def _send_answer(self, job: str, choice: str) -> None:
        try:
            self.backend.post(f"/permissions/{job}", {"choice": choice})
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)

    async def _ended(self, t: Turn, status: str, p: dict) -> None:
        final = clean(in_words(((p.get("assistant_message") or {}).get("text")) or p.get("partial_text") or ""))
        if rest := t.cards.end():
            await t.words(rest)
        # What the engine kept is the record. The stream can have missed the end of it, or all of it.
        if final and " ".join(final.split()) not in " ".join(t.said.split()):
            if t.reply is None:
                await t.words(final)
            else:
                await t.reply.done(final)
                t.said += final
        await t.end_words()
        for job in list(t.asks):
            await self._settled(t, job, "Not answered")
        for s in t.steps:
            if s.state == "running":
                s.finish("done" if status == "completed" else "failed")
        t.status = status
        used = p.get("usage") or {}
        for k, key in (("input", "input_tokens"), ("output", "output_tokens"), ("cost", "cost_usd")):
            self.cli.session_usage[k] += float(used.get(key) or 0) if k == "cost" else int(used.get(key) or 0)
        if status == "failed":
            await t.note(clean(p.get("message") or "That didn’t work.") + ("  /retry asks again." if p.get("retryable") else ""), "wrong")
        elif status == "cancelled":
            await t.note("Stopped.")
        else:
            bits = [f"{time.monotonic() - t.since:.0f} s"]
            if used.get("input_tokens") or used.get("output_tokens"):
                bits.append(f"{compact_num(used.get('input_tokens'))} in, {compact_num(used.get('output_tokens'))} out")
            if used.get("cost_usd"):
                bits.append(f"${float(used['cost_usd']):.4f}")
            await t.note("  ·  ".join(bits), "foot")
        if self.now is t:
            self.now = None
            await self._busy()
            self._call_back()
        self._title()
        self._draw_bar()
        self._after(t)
        if self.waiting and self.now is None:
            following = self.waiting.pop(0)
            self._draw_waiting()
            if status == "completed":
                self.send(following)
            else:                                           # stopped: what was to come next is theirs to decide
                self.box.put("\n".join([following, *self.waiting, self.box.text]).strip())
                self.waiting.clear()
                self._draw_waiting()

    @work(thread=True, group="after")
    def _after(self, t: Turn) -> None:
        """Files it made are put in the Downloads folder, and the lists are read again: the chat may have a name now."""
        cid = self.cli.cid
        if cid and t.status == "completed":
            f = Follower(self.cli, cid, t.turn_id)
            f.t = Paper()
            f.r.status, f.r.asset_ids = t.status, list(t.assets)
            try:
                f._finish_files()
                for path in f.r.files:
                    self._back(t.note, Content.assemble(Content.styled("Saved ", "$success"), clean(path)))
                for d in f.r.documents:
                    self._back(t.note, f"“{d['title']}” is open in Primnox.")
            except (BackendError, Unreachable, OSError) as exc:
                self._back(self._wrong, exc)
        self._read_git()
        self._read_lists()
        if not self._over.wait(3.5):
            self._read_lists()

    def _catch_up(self) -> None:
        if self.cli.cid:
            self.open_chat({"id": self.cli.cid, "title": self.cli.title, "incognito": self.cli.incognito}, code=self.code)

    # ── chats ────────────────────────────────────────────────────────────────
    @work(thread=True, exclusive=True, group="lists")
    def refresh_lists(self) -> None:
        self._read_lists()
        self._read_git()

    def _read_lists(self) -> None:
        try:
            chats = self.backend.get("/conversations").get("conversations") or []
            projects = self.backend.get("/code/sessions").get("sessions") or []
            models = self.backend.get("/models")
        except (BackendError, Unreachable):
            return
        self._back(self._show_lists, chats, projects, models)

    def _show_lists(self, chats: list[dict], projects: list[dict], models: dict) -> None:
        self.chats, self.projects, self.models = chats, projects, models.get("profiles") or []
        here = next((c for c in [*chats, *projects] if c["id"] == self.cli.cid), None)
        if here and not self.cli.incognito:
            self.cli.title = here.get("title") or self.cli.title
            self._title()
        side = self.query_one("#side", OptionList)
        was = side.get_option_at_index(side.highlighted).id if side.highlighted is not None else None
        rows: list = [Option(Content.styled("+ New chat", "$primary bold"), id="new")]
        for name, some, kind in (("Chats", chats[:40], "chat"), ("Code", projects[:20], "code")):
            if some:
                rows += [Option(" ", disabled=True), Option(name, disabled=True)]
                for c in some:
                    label = Content(one_line(_name(c), 27))
                    rows.append(Option(Content.assemble(Content.styled("▌", "$primary"), label.stylize("bold")) if c["id"] == self.cli.cid else Content(" ").append(label), id=f"{kind}:{c['id']}"))
        side.clear_options()
        side.add_options(rows)
        ids = [r.id for r in rows]
        side.highlighted = ids.index(was) if was in ids else 0

    @on(OptionList.OptionSelected, "#side")
    def _side(self, e: OptionList.OptionSelected) -> None:
        self.go(str(e.option.id))

    def go(self, where: str) -> None:
        kind, _, cid = where.partition(":")
        if kind == "new":
            self.action_new()
            return
        some = self.projects if kind == "code" else self.chats
        conv = next((c for c in some if c["id"] == cid), None)
        if conv:
            self.open_chat(conv, code=conv if kind == "code" else None)
            self.box.focus()

    @work(thread=True, exclusive=True, group="open")
    def open_chat(self, conv: dict, *, code: "dict | None" = None, first: str = "") -> None:
        self._opening += 1
        mine = self._opening
        try:
            if conv["id"] != self.cli.cid or conv["id"] not in (self.cli.stream.conversations or []):
                self.cli.open(conv)
            rows = self.backend.get(f"/conversations/{conv['id']}/history").get("turns") or []
            own = self.backend.get(f"/code/sessions/{conv['id']}/commands").get("commands") or [] if code else []
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)
            return
        if mine == self._opening:
            self._back(self._show_chat, rows, code, own, first)

    async def _show_chat(self, rows: list[dict], code: "dict | None", own: list[dict], first: str) -> None:
        self.code, self.own_commands = code, own
        self.now, self.full, self.git = None, 0, {}
        self.turns.clear()
        self.cli.session_usage = {"input": 0, "output": 0, "cost": 0.0}
        await self.talk.query("*").remove()
        if not rows:
            self._home()
        elif len(rows) > EARLIER:
            await self.talk.mount(Static(Content(f"{len(rows) - EARLIER} earlier messages are in the app, and in /export."), classes="note"))
        for row in rows[-EARLIER:]:
            await self._show_turn(row)
        self.box.before = [((r.get("user_message") or {}).get("text")) or "" for r in rows]
        await self._busy()
        self.talk.anchor()
        self.talk.scroll_end(animate=False)
        self._draw_bar()
        self._title()
        self.refresh_lists()
        if first:
            self.send(first)

    async def _show_turn(self, row: dict) -> None:
        t = await self._turn(row["turn_id"], ((row.get("user_message") or {}).get("text")) or "")
        reply = row.get("assistant_message") or {}
        for b in reply.get("blocks") or []:
            if b.get("type") == "tool_call":
                s = await t.step(str(b.get("name") or "tool"), b.get("arguments"))
                s.finish(str(b.get("status") or "done"), b.get("summary") or "", b.get("diff") or "", b.get("code") or "")
            elif b.get("type") == "notice" and b.get("message"):
                await t.note(b["message"], "warn")
        for s in t.steps[-1:]:
            s.add_class("last")
        if reply.get("text"):
            t.said = clean(in_words(reply["text"]))
            await t.mount(Reply(t.said))
        status = row.get("status")
        if status not in FINAL:
            self.now = t
            if (p := row.get("permission")) and p.get("id"):
                ids = {o.get("id") for o in p.get("options") or []}
                question = not ids <= {"allow_once", "allow_turn", "allow_always", "allow_site", "deny"}
                await self._asks(t, question, {**p, "job_id": p["id"], "question": p.get("action")})
            return
        t.status = status
        if status == "failed":
            await t.note((row.get("error") or {}).get("message") or "That didn’t work.", "wrong")
        elif status == "cancelled":
            await t.note("Stopped.")

    # ── writing ──────────────────────────────────────────────────────────────
    @on(Write.Sent)
    def _sent(self, e: Write.Sent) -> None:
        text = e.text.strip("\n")
        self.box.sent(text)
        said = text.strip()
        if "\n" not in said and re.match(r"/[A-Za-z?][\w:.-]*(\s|$)|/\?$", said):
            self.command(said[1:])
        elif said.startswith("!") and len(said) > 1 and "\n" not in said:
            self._shell_line(said[1:].strip())
        elif self.now is not None:
            self.waiting.append(text)
            self._draw_waiting()
        else:
            self.send(text)

    def _draw_waiting(self) -> None:
        w = self.query_one("#waiting", Static)
        w.set_class(bool(self.waiting), "on")
        w.update(Content("\n").join([Content.assemble(Content.styled("Next: ", "$accent"), one_line(t, 100)) for t in self.waiting]))

    @work(thread=True, group="send")
    def send(self, text: str) -> None:
        cid = self.cli.cid
        try:
            if cid is None:
                self.cli.new(self.cli.args.incognito)
                cid = self.cli.cid
            body: dict = {"text": text}
            sent, assets = self._attached(text)
            if sent is None:
                self._back(self.box.put, text)
                return
            body["text"] = sent
            if assets:
                body["asset_ids"] = assets
            if self.cli.model_override:
                body["model_profile"] = self.cli.model_override
            self.cli.stream.wait_synced(3.0)
            turn = self.backend.post(f"/conversations/{cid}/turns", body)
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)
            self._back(self.box.put, text)              # nothing they wrote is lost
            return
        self._back(self._posted, cid, turn["turn_id"], sent)

    async def _posted(self, cid: str, turn_id: str, text: str) -> None:
        if cid == self.cli.cid:
            self.talk.anchor()
            await self._started(await self._turn(turn_id, text))

    def _attached(self, text: str) -> tuple["str | None", list[str]]:
        """Files named with "@" go along. In a project the ones in it stay as they are written: the model reads those itself."""
        root = Path(self.code["folder"]).resolve() if self.code and self.code.get("folder") else None
        keep: list[str] = []

        def stays(m: "re.Match[str]") -> str:
            path = Path((m.group(1) or m.group(2)).rstrip(".,;:!?)")).expanduser()
            at = (root / path if root and not path.is_absolute() else path)
            if root and at.exists() and at.resolve().is_relative_to(root):
                keep.append(m.group(0))
                return f"\x00{len(keep) - 1}\x00"
            return m.group(0)
        masked = re.sub(r'(?<!\S)@(?:"([^"]+)"|(\S+))', stays, text.replace("\x00", ""))
        said, assets = self.cli._attachments(masked)
        if said is None:
            self._back(self.notify, self.cli.term.read().plain or "That file couldn’t be attached.", )
            return None, []
        return re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], said), assets

    # ── "/" and "@" ──────────────────────────────────────────────────────────
    @on(TextArea.Changed, "#write")
    def _typing(self) -> None:
        row, col = self.box.cursor_location
        before = self.box.document.get_line(row)[:col]
        if row == 0 and (m := re.fullmatch(r"/([\w:.-]*)", before)):
            q = m.group(1).lower()
            mine = [(f"/{n} ", f"/{n}", d) for n, _a, d in COMMANDS] + [(f"/{c['name']} ", f"/{c['name']}", c.get("description") or "From this project") for c in self.own_commands]
            self._offer([c for c in mine if c[1][1:].lower().startswith(q)] or [c for c in mine if q in c[1].lower()])
        elif m := re.search(r'(?:^|\s)@"?([^\s"]*)$', before):
            self._find_files(m.group(1))
        else:
            self._offer([])

    @work(thread=True, exclusive=True, group="files")
    def _find_files(self, q: str) -> None:
        try:
            if self.code and self.cli.cid:
                got = self.backend.get(f"/code/sessions/{self.cli.cid}/files", q=q, limit=8).get("files") or []
                names = [str(f.get("path") if isinstance(f, dict) else f) for f in got]
            else:
                at = Path(q).expanduser() if q else Path(".")
                folder, start = (at, "") if q.endswith(("/", "\\")) or not q else (at.parent, at.name.lower())
                lead = q[: len(q) - len(at.name)] if start else q
                with os.scandir(folder) as there:
                    found = sorted((d for d in there if d.name.lower().startswith(start) and (start.startswith(".") or not d.name.startswith("."))), key=lambda d: (not d.is_dir(), d.name.lower()))
                names = [lead + d.name + ("/" if d.is_dir() else "") for d in found[:8]]
        except (BackendError, Unreachable, OSError, ValueError):
            names = []
        self._back(self._offer, [(f'@"{n}" ' if " " in n else f"@{n}" + ("" if n.endswith("/") else " "), clean(n), "") for n in names])

    def _offer(self, some: list[tuple[str, str, str]]) -> None:
        self.offers = some
        lst = self.query_one("#suggest", OptionList)
        lst.clear_options()
        lst.add_options([Option(Content.assemble(Content.styled(name, "$accent"), Content.styled(f"  {one_line(about, 90)}", "$foreground 50%") if about else "")) for _w, name, about in some])
        lst.set_class(bool(some), "on")
        self.box.suggesting = bool(some)
        if some:
            lst.highlighted = 0

    @on(Write.Key)
    def _offer_key(self, e: Write.Key) -> None:
        lst = self.query_one("#suggest", OptionList)
        if e.key == "escape":
            self._offer([])
        elif e.key in ("up", "down") and self.offers:
            lst.highlighted = ((lst.highlighted or 0) + (1 if e.key == "down" else -1)) % len(self.offers)
        elif self.offers:
            word = self.offers[lst.highlighted or 0][0]
            typed = self.box.text.strip()
            if e.key == "enter" and typed.startswith("/") and "\n" not in typed and (typed == word.strip() or not self._wants_more(word)):
                self.box.put("")
                self._offer([])
                self.command(word.strip()[1:])
                return
            self._complete(word)

    def _wants_more(self, word: str) -> bool:
        """A command that is nothing without what comes after it."""
        name = word.strip()[1:]
        return name == "search" or any(c["name"] == name and c.get("argument_hint") for c in self.own_commands)

    def _complete(self, word: str) -> None:
        row, col = self.box.cursor_location
        before = self.box.document.get_line(row)[:col]
        m = re.search(r"/[\w:.-]*$" if word.startswith("/") else r'@"?[^\s"]*$', before)
        if m:
            self.box.replace(word, (row, m.start()), (row, col))
            self.box.move_cursor((row, m.start() + len(word)))

    @on(OptionList.OptionSelected, "#suggest")
    def _offer_clicked(self, e: OptionList.OptionSelected) -> None:
        self._complete(self.offers[e.option_index][0])
        self.box.focus()

    # ── commands ─────────────────────────────────────────────────────────────
    def command(self, line: str) -> None:
        name, _, rest = line.partition(" ")
        name, rest = name.lower(), rest.strip()
        own = next((c for c in self.own_commands if c["name"].lower() == name), None)
        do = getattr(self, "c_" + ALIASES.get(name, name).replace("-", "_"), None)
        if own is not None:
            text = expand(own.get("body") or "", rest)
            if self.now is not None:
                self.waiting.append(text)
                self._draw_waiting()
            else:
                self.send(text)
        elif do is not None:
            do(rest)
        else:
            self.notify(f"There is no /{clean(name)}. / shows what there is.", markup=False)

    def c_new(self, _rest: str = "") -> None:
        self.cli.args.incognito = False
        self._fresh()

    def c_incognito(self, _rest: str = "") -> None:
        self.cli.args.incognito = True
        self._fresh()

    @work(exclusive=True, group="open")
    async def _fresh(self) -> None:
        self._opening += 1
        if self.cli.incognito and self.cli.cid:
            self._forget(self.cli.cid)
        self.cli.cid, self.cli.title, self.cli.incognito, self.code = None, "", False, None
        self.now, self.full, self.own_commands, self.git = None, 0, [], {}
        self.waiting.clear()
        self._draw_waiting()
        self.turns.clear()
        self.cli.session_usage = {"input": 0, "output": 0, "cost": 0.0}
        await self.talk.query("*").remove()
        self._home()
        self._title()
        self.refresh_lists()
        self.box.focus()

    @work(thread=True)
    def _forget(self, cid: str) -> None:
        try:
            self.backend.delete(f"/conversations/{cid}")
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)

    @work
    async def c_chats(self, rest: str = "") -> None:
        rows = [(f"chat:{c['id']}", _name(c), shared.ago(c.get("updated_at"))) for c in self.chats] + \
               [(f"code:{c['id']}", _name(c), f"{Path(str(c.get('folder') or '')).name}, {shared.ago(c.get('updated_at'))}") for c in self.projects]
        got = await self.push_screen_wait(Pick("Go to a chat", rows, now=f"{'code' if self.code else 'chat'}:{self.cli.cid}", typed=rest))
        if got:
            self.go(got)

    @work(thread=True, group="open")
    def c_code(self, rest: str = "") -> None:
        folder = Path(rest.strip("\"'") or ".").expanduser().resolve()
        if not folder.is_dir():
            self._back(self.notify, f"There is no folder {folder}.")
            return
        try:
            conv = self.backend.post("/code/sessions", {"folder": str(folder), "mode": "ask"})
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)
            return
        self._back(lambda: self.open_chat(conv, code=conv) and None)

    @work
    async def c_model(self, rest: str = "") -> None:
        rows = [("", "What the app uses", "")] + [(m["name"], m["name"], str(m.get("model") or "") + ("" if m.get("has_key") or m.get("kind") != "cloud" else ", no key yet")) for m in self.models]
        exact = next((m["name"] for m in self.models if m["name"].lower() == rest.lower()), None)
        got = exact if exact else await self.push_screen_wait(Pick("Which model answers here?", rows, now=self.cli.model_override or "", typed=rest))
        if got is not None:
            self.cli.model_override = got or None
            self._draw_bar()

    @work
    async def c_mode(self, rest: str = "") -> None:
        if not self.code:
            self.notify("That is for a Code session. /code opens one in a folder.")
            return
        got = rest.lower() if rest.lower() in MODES else await self.push_screen_wait(Pick("How much may it do without asking?", [(k, a, b) for k, (a, b) in MODES.items()], now=self.code.get("mode")))
        if got:
            self._set_mode(got)

    @work(thread=True, exclusive=True, group="mode")
    def _set_mode(self, mode: str) -> None:
        code = self.code
        if code is None:
            return
        try:
            code["mode"] = self.backend.patch(f"/code/sessions/{code['id']}", {"mode": mode}).get("mode") or mode
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)
        self._back(self._draw_bar)

    def _read_git(self) -> None:
        code = self.code
        if code is None:
            return
        try:
            got = self.backend.get(f"/code/sessions/{code['id']}/git")
        except (BackendError, Unreachable):
            return
        if self.code is code:
            self.git = got
            self._back(self._draw_bar)

    @work(thread=True)
    def c_changes(self, _rest: str = "") -> None:
        if not self.code:
            self._back(self.notify, "That is for a Code session. /code opens one in a folder.")
            return
        self._read_git()
        if self.git.get("files"):
            self._back(lambda: self.push_screen(Changes(self.backend, self.code["id"], self.git)) and None)
        else:
            self._back(self.notify, "Nothing has changed since the last commit." if self.git.get("repo") else "This folder isn’t a git repository, so there is nothing to compare with.")

    @work(thread=True)
    def c_retry(self, _rest: str = "") -> None:
        last = list(self.turns.values())[-1:]
        if not last or self.now is not None:
            self._back(self.notify, "It is still answering." if self.now else "There is nothing to ask again.")
            return
        try:
            turn = self.backend.post(f"/turns/{last[0].turn_id}/retry")
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)
            return
        self._back(self._posted, self.cli.cid, turn["turn_id"], last[0].text)

    def c_copy(self, rest: str = "") -> None:
        said = next((t.said for t in reversed(self.turns.values()) if t.said.strip()), "")
        if rest.lower().startswith("code"):
            pieces = re.findall(r"^ *(`{3,}|~{3,})[^\n]*\n(.*?)^ *\1", said + "\n", re.M | re.S)
            said = pieces[-1][1].rstrip("\n") if pieces else ""
        if not said.strip():
            self.notify("There is nothing to copy yet.")
            return
        self.copy_to_clipboard(said.strip("\n"))
        self.notify("Copied.")

    def copy_to_clipboard(self, text: str) -> None:
        super().copy_to_clipboard(text)
        if os.name == "nt" and not self.is_headless:            # the old console window doesn't know the code for it
            try:
                subprocess.run(["clip"], input=text.encode("utf-16-le"), timeout=5, creationflags=0x08000000, check=False)
            except (OSError, subprocess.SubprocessError):
                pass

    @work
    async def c_rename(self, rest: str = "") -> None:
        if not self.cli.cid or self.cli.incognito:
            self.notify("Write something first; then it can have a name.")
            return
        name = rest or await self.push_screen_wait(Say("What should this chat be called?", value=self.cli.title))
        if name:
            self._rename(self.cli.cid, name)

    @work(thread=True)
    def _rename(self, cid: str, name: str) -> None:
        try:
            self.backend.patch(f"/conversations/{cid}", {"title": name})
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)
        self._read_lists()

    @work(thread=True)
    def c_export(self, rest: str = "") -> None:
        if not self.cli.cid:
            self._back(self.notify, "There is nothing to save yet.")
            return
        try:
            path = shared.export_conversation(self.backend, self.cli.cid, self.cli.title, "json" if rest.lower().endswith(".json") else "md", Path(rest.strip("\"'")) if rest else None)
            self._back(self.notify, f"Saved {path}")
        except (BackendError, Unreachable, OSError) as exc:
            self._back(self._wrong, exc)

    def _read(self, title: str, fn) -> None:
        """One of the line-by-line client's lists, on a sheet."""
        @work(thread=True)
        def go(app: "PrimnoxTerminal") -> None:
            paper = Paper(min(78, max(40, app.size.width - 12)))
            old, app.cli.term = app.cli.term, paper
            try:
                fn(Commands(app.cli), paper)
                said = paper.read()
            except (BackendError, Unreachable, LookupError) as exc:
                app._back(app._wrong, exc)
                return
            finally:
                app.cli.term = old
            app._back(lambda: app.push_screen(Words(title, said)) and None)
        go(self)

    def c_files(self, _rest: str = "") -> None:
        self._read("Files this chat has made", lambda c, _p: c.c_files(""))

    def c_search(self, rest: str = "") -> None:
        if not rest:
            self.action_chats()
            return
        self._search(rest)

    @work(thread=True)
    def _search(self, q: str) -> None:
        try:
            got = self.backend.get("/search", q=q).get("conversations") or []
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)
            return
        rows = [(c["id"], c.get("title") or "New chat", one_line(c.get("snippet"), 60)) for c in got]
        if not rows:
            self._back(self.notify, f"No chat says “{clean(q)}”.")
            return
        self._back(self._found, q, rows)

    @work
    async def _found(self, q: str, rows: list) -> None:
        cid = await self.push_screen_wait(Pick(f"Chats that say “{clean(q)}”", rows))
        if cid:
            code = next((c for c in self.projects if c["id"] == cid), None)
            self.open_chat(code or next((c for c in self.chats if c["id"] == cid), {"id": cid, "title": next(r[1] for r in rows if r[0] == cid)}), code=code)

    def c_memory(self, rest: str = "") -> None:
        self._read("What Primnox remembers", lambda c, _p: c.c_memory(rest))

    def c_usage(self, _rest: str = "") -> None:
        self._read("Tokens and cost", lambda _c, p: shared.print_usage(p.ui, self.backend, conversation_id=self.cli.cid))

    def c_status(self, _rest: str = "") -> None:
        self._read("Primnox now", lambda _c, p: shared.print_status(p.ui, self.backend, conversation_id=self.cli.cid, override=self.cli.model_override))

    def c_doctor(self, _rest: str = "") -> None:
        self._read("Does everything work?", lambda _c, p: shared.run_doctor(p.ui, self.backend))

    @work
    async def c_permission(self, rest: str = "") -> None:
        about = {"all": ("Nothing asks", "Everything runs; it is still written down"), "safe": ("Safe work runs", "What stays in the sandbox and offline runs, the rest asks"), "off": ("Everything asks", "")}
        got = rest.lower() if rest.lower() in about else await self.push_screen_wait(Pick("What may run without asking, in chats?", [(k, a, b) for k, (a, b) in about.items()], hint="For all of Primnox, in the app too. Esc closes"))
        if got:
            self._read("What runs without asking", lambda c, _p: c.c_permission(got))

    @work
    async def c_theme(self, rest: str = "") -> None:
        got = rest.lower() if rest.lower() in look.NAMES else await self.push_screen_wait(Pick("Colours", [(k, v, "") for k, v in look.NAMES.items()], now=self.theme))
        if got:
            self.theme = got
            _keep(theme=got)

    def c_think(self, _rest: str = "") -> None:
        self.cli.show_thinking = not self.cli.show_thinking
        self.notify("Its thinking is shown from the next message on." if self.cli.show_thinking else "Its thinking is hidden.")

    def c_sidebar(self, _rest: str = "") -> None:
        self.action_side()

    def c_help(self, _rest: str = "") -> None:
        self.action_keys()

    def c_exit(self, _rest: str = "") -> None:
        self.exit(0)

    # ── a line for the shell ─────────────────────────────────────────────────
    @work
    async def _shell_line(self, line: str) -> None:
        if not self.shell_ok:
            if await self.push_screen_wait(Say("Run your own commands from here?", f"“{line}” runs in {os.getcwd()}, as if you had typed it there. Asked once.")) is None:
                return
            self.shell_ok = True
        s = Step("shell", {"command": line})
        await self.query("#home").remove()
        await self.talk.mount(s)
        self._shell_run(s, line)

    @work(thread=True)
    def _shell_run(self, s: Step, line: str) -> None:
        s.opened = True
        try:
            p = subprocess.Popen(shared.shell_argv(line), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                                 env=child_env(PRIMNOX_SHELL="cli-local"),
                                 creationflags=0x08000000 if os.name == "nt" else 0)        # it may not draw over this screen
        except OSError as exc:
            self._back(s.finish, "failed", str(exc))
            return
        for ln in p.stdout:
            self._back(s.output, ln)
        code = p.wait()
        self._back(s.finish, "failed" if code else "done", f"ended with {code}" if code else "")

    # ── keys ─────────────────────────────────────────────────────────────────
    def action_stop(self) -> None:
        if self.focused is not self.box:
            self.box.focus()
            return
        if self.now is not None:
            self._stop(self.now.turn_id)

    @work(thread=True)
    def _stop(self, turn_id: str) -> None:
        try:
            self.backend.delete(f"/turns/{turn_id}")
        except (BackendError, Unreachable) as exc:
            self._back(self._wrong, exc)

    def action_break(self) -> None:
        if self.box.text:
            self.box.put("")
        elif self.now is not None:
            self._stop(self.now.turn_id)
        elif time.monotonic() - self.leaving < 2:
            self.exit(0)
        else:
            self.leaving = time.monotonic()
            self.notify("Once more to leave.", timeout=2)

    def action_new(self) -> None:
        self.c_new()

    def action_chats(self) -> None:
        self.c_chats()

    def action_model(self) -> None:
        self.c_model()

    def action_changes(self) -> None:
        self.c_changes()

    def action_copy_reply(self) -> None:
        self.c_copy()

    def action_side(self) -> None:
        side = self.query_one("#side")
        self.side_wish = not side.display
        _keep(side=self.side_wish)
        self._fit()

    def action_mode_or_back(self) -> None:
        if self.code and self.focused is self.box:
            modes = list(MODES)
            now = str(self.code.get("mode"))
            self._set_mode(modes[(modes.index(now) + 1) % len(modes)] if now in modes else "ask")
        else:
            self.action_focus_previous()

    def action_page(self, way: int) -> None:
        if len(self.screen_stack) > 1:
            return
        (self.talk.scroll_page_down if way > 0 else self.talk.scroll_page_up)(animate=False)

    def action_keys(self) -> None:
        rows = [Content.assemble(Content.styled(f"{k:<11}", "$accent"), v) for k, v in KEYS]
        some = [Content.assemble(Content.styled(f"/{n}{' ' + a if a else ''}"[:29].ljust(30), "$accent"), d) for n, a, d in COMMANDS]
        some += [Content.assemble(Content.styled("!command".ljust(30), "$accent"), "Run a command of your own"), Content.assemble(Content.styled("@file".ljust(30), "$accent"), "Send a file along")]
        self.push_screen(Words("Keys and commands", Content("\n").join([*rows, Content(""), *some])))

    @work
    async def action_find(self) -> None:
        if len(self.screen_stack) > 1:
            return
        some = self.anything()
        got = await self.push_screen_wait(Pick("Find anything", [(str(i), name, about) for i, (name, about, _do) in enumerate(some)]))
        if got is not None:
            some[int(got)][2]()

    def anything(self) -> list[tuple[str, str, object]]:
        out: list = [(d, f"/{n}", (lambda n=n: self.command(n))) for n, _a, d in COMMANDS if n not in ("help", "exit")]
        out += [(clean(_name(c)), "Chat", (lambda c=c: self.go(f"chat:{c['id']}"))) for c in self.chats[:200]]
        out += [(clean(_name(c)), f"Code, {clean(Path(str(c.get('folder') or '')).name)}", (lambda c=c: self.go(f"code:{c['id']}"))) for c in self.projects[:100]]
        out += [(f"Answer with {clean(m['name'])}", clean(m.get("model") or "Model"), (lambda m=m: self.command(f"model {m['name']}"))) for m in self.models]
        return out + [(f"Colours: {v}", "Theme", (lambda k=k: self.command(f"theme {k}"))) for k, v in look.NAMES.items()]

    # ── the rest ─────────────────────────────────────────────────────────────
    @on(Markdown.LinkClicked)
    def _link(self, e: Markdown.LinkClicked) -> None:
        # A reply's link can be anything: only a web page is opened, never a file or a program.
        e.stop()
        if re.match(r"https?://", e.href, re.I):
            self.open_url(e.href)
        else:
            self.notify("Only links to web pages open from here.")

    @work(thread=True, exclusive=True, group="team")
    def hear_team(self) -> None:
        try:
            said = self.backend.get("/web/controls").get("notice")
        except (BackendError, Unreachable):
            return
        if isinstance(said, dict) and said.get("text") and said.get("id") != _kept().get("seen"):
            _keep(seen=said.get("id"))
            self._back(self._team, clean(said["text"]))

    def _team(self, text: str) -> None:
        self.notify(text, title="From Primnox", severity="warning", timeout=30, markup=False)

    def on_unmount(self) -> None:
        self._over.set()


def _joined(batch: list[dict]) -> list[dict]:
    """Pieces of one reply that came together are drawn together."""
    out: list[dict] = []
    for e in batch:
        last = out[-1] if out else None
        if last and e.get("kind") == last.get("kind") and e["kind"] in ("token", "thinking") and e.get("turn_id") == last.get("turn_id"):
            last["payload"] = {**(last.get("payload") or {}), "text": ((last.get("payload") or {}).get("text") or "") + ((e.get("payload") or {}).get("text") or "")}
        else:
            out.append({**e} if e.get("kind") in ("token", "thinking") else e)
    return out


def _name(c: dict) -> str:
    """A project's session nobody has written in yet goes by its folder."""
    title = c.get("title") or ""
    return title if title and title != "New Chat" else Path(str(c["folder"])).name if c.get("folder") else "New chat"


def _no_markup(said: str) -> str:
    return Text.from_markup(said).plain


def _file() -> Path:
    return shared.home() / "terminal.json"


def _kept() -> dict:
    try:
        got = json.loads(_file().read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(**some) -> None:
    try:
        _file().write_text(json.dumps({**_kept(), **some}), encoding="utf-8")
    except OSError:
        pass
