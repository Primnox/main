"""What a conversation is made of on the screen: a reply, a step, a question, and the box to write in."""
from __future__ import annotations

import time
from pathlib import Path

from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.content import Content
from textual.message import Message
from textual.widgets import Markdown, OptionList, Static, TextArea
from textual.widgets.option_list import Option

from ..said_safely import clean
from .words import did, one_line

SHOWN = 14              # lines of a change shown without asking for the rest
MOST = 400              # and with
JUST_CAME_S = 0.6       # a key pressed as a question appears was meant for something else


def diff_words(diff: str, lines: "int | None" = None) -> Content:
    """A unified diff, coloured. The two lines naming the file go: the step says which."""
    rows = [ln for ln in clean(diff).splitlines() if not ln.startswith(("--- ", "+++ ", "diff --git", "index "))]
    parts: list = []
    for ln in rows[: lines or MOST]:
        style = "$success on $success 10%" if ln.startswith("+") else "$error on $error 10%" if ln.startswith("-") else "$accent 70%" if ln.startswith("@@") else "$foreground 60%"
        parts += [Content.styled(ln or " ", style), "\n"]
    if (more := len(rows) - (lines or MOST)) > 0:
        parts.append(Content.styled(f"… {more} more lines", "$foreground 45%"))
    elif parts:
        parts.pop()
    return Content.assemble(*parts)


class Reply(Markdown):
    """What the model wrote. It comes in pieces and is drawn as they come."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text or None, open_links=False)
        self.said = text
        self._flow = None

    async def more(self, text: str) -> None:
        self.said += text
        if self._flow is None:
            self._flow = Markdown.get_stream(self)
        await self._flow.write(text)

    async def done(self, final: "str | None" = None) -> None:
        if self._flow is not None:
            await self._flow.stop()
            self._flow = None
        if final is not None and final.strip() != self.said.strip():
            self.said = final
            await self.update(final)


class Step(Static, can_focus=True):
    """Something Primnox did: a line, and what was in it when it is opened."""

    BINDINGS = [Binding("enter,space", "open", "Open")]

    def __init__(self, name: str, arguments: "dict | None" = None) -> None:
        super().__init__("")
        self.tool, self.arguments = name, arguments or {}
        self.state, self.summary, self.diff, self.opened = "running", "", "", False
        self.lines: list[str] = []
        self.since = time.monotonic()

    def on_mount(self) -> None:
        self.draw()

    def finish(self, status: str, summary: str = "", diff: str = "", code: str = "") -> None:
        self.state = "asked" if code == "ask_first" else "wrong" if status in ("error", "failed", "denied", "blocked") else "done"
        self.summary, self.diff = clean(summary), clean(diff)
        self.draw()

    def output(self, line: str) -> None:
        self.lines.append(clean(line).rstrip("\n"))
        del self.lines[:-MOST]
        self.draw()

    def action_open(self) -> None:
        self.opened = not self.opened
        self.draw()

    def on_click(self) -> None:
        if not self.app.screen.get_selected_text():         # a click opens it; the end of selecting its words doesn't
            self.action_open()

    def draw(self) -> None:
        mark, style = {"running": ("◌", "$primary"), "done": ("✓", "$success"), "wrong": ("✗", "$error"), "asked": ("–", "$foreground 50%")}[self.state]
        said = did(self.tool, self.arguments, self.state != "running")
        parts: list = [Content.styled(mark, style), " ", said]
        short = one_line(self.summary, 110)
        if short and short.lower() != said.lower() and not (self.diff and short.startswith(said)):
            parts.append(Content.styled(f"  {short}", "$foreground 45%"))
        elif self.diff and short.startswith(said):
            parts[2] = short
        inside: list = []
        if self.diff:
            inside.append(diff_words(self.diff, None if self.opened else SHOWN))
        if self.opened:
            if not self.diff:
                for key, value in list(self.arguments.items())[:12]:
                    text = clean(value) if isinstance(value, str) else str(value)
                    inside.append(Content.styled(f"{key}: ", "$accent").append(text[:4000]))
                if len(self.summary) > len(short):
                    inside.append(Content(self.summary[:6000]))
            if self.lines:
                inside.append(Content.styled("\n".join(self.lines), "$foreground 60%"))
        elif self.lines and self.state != "done":
            inside.append(Content.styled("\n".join(self.lines[-6:]), "$foreground 45%"))
        for block in inside:
            parts.append("\n")
            parts.append(Content("\n").join([Content("    ").append(ln) for ln in block.split("\n", allow_blank=True)]))
        self.update(Content.assemble(*parts))


class Ask(Vertical):
    """Primnox wants to do something, or to know something. The person's keys answer it, and only when they are on it."""

    class Answered(Message):
        def __init__(self, ask: "Ask", choice: str, label: str) -> None:
            super().__init__()
            self.ask, self.choice, self.label = ask, choice, label

    def __init__(self, job: str, title: str, options: list[tuple[str, str, str]], *, detail: str = "", code: str = "", question: bool = False) -> None:
        super().__init__()
        self.job, self.heading, self.options = job, clean(title), options
        self.detail, self.code, self.question = clean(detail), clean(code), question
        self.came = time.monotonic()
        self.over = False
        keys = {"allow_once": "y", "allow_turn": "a", "allow_site": "a", "allow_always": "s", "deny": "n"}
        self.keys = {(str(i + 1) if question else keys.get(o[0], str(i + 1))): i for i, o in enumerate(options)}

    def compose(self) -> ComposeResult:
        yield Static(Content.assemble(Content.styled("? ", "$warning bold"), Content.styled(self.heading, "bold"),
                                      *( ["\n", Content.styled(self.detail, "$foreground 65%")] if self.detail else [])))
        if self.code:
            yield Static(diff_words(self.code) if self.code.startswith("--- ") or "\n@@ " in self.code else Content.styled(self.code, "$foreground 85%"), classes="code")
        by = {i: k for k, i in self.keys.items()}
        yield OptionList(*[Option(Content.assemble(Content.styled(f" {by[i]} ", "$background on $primary bold"), f" {clean(label)}",
                                                   *([Content.styled(f"  {clean(about)}", "$foreground 50%")] if about else []))) for i, (_id, label, about) in enumerate(self.options)])
        yield Static("Esc skips it" if self.question else "Tab comes here from the message box", classes="hint")

    def _answer(self, at: int) -> None:
        if self.over or time.monotonic() - self.came < JUST_CAME_S:
            return
        self.over = True
        self.post_message(self.Answered(self, self.options[at][0], self.options[at][1]))

    @on(OptionList.OptionSelected)
    def _picked(self, e: OptionList.OptionSelected) -> None:
        e.stop()
        self._answer(e.option_index)

    def on_key(self, e: events.Key) -> None:
        if e.character and e.character.lower() in self.keys:
            e.stop()
            e.prevent_default()
            self._answer(self.keys[e.character.lower()])
        elif e.key == "escape" and self.question and not self.over and time.monotonic() - self.came >= JUST_CAME_S:
            e.stop()
            self.over = True
            self.post_message(self.Answered(self, "none", "Skipped"))


class Write(TextArea):
    """The box to write in. Enter sends; the arrows go through what was written before when there is no line to go to."""

    class Sent(Message):
        def __init__(self, text: str) -> None:
            super().__init__()
            self.text = text

    class Key(Message):
        """A key the list above the box would like first."""
        def __init__(self, key: str) -> None:
            super().__init__()
            self.key = key

    def __init__(self) -> None:
        super().__init__(id="write", placeholder="Ask anything, / for commands, @ for a file", highlight_cursor_line=False)
        self.before: list[str] = []
        self._at: "int | None" = None
        self._kept = ""
        self.suggesting = False

    async def _on_key(self, e: events.Key) -> None:
        if self.suggesting and e.key in ("up", "down", "tab", "enter", "escape"):
            e.stop()
            e.prevent_default()
            self.post_message(self.Key(e.key))
            return
        if e.key == "enter":
            e.stop()
            e.prevent_default()
            if self.text.endswith("\\"):            # for a terminal that keeps Ctrl+J to itself
                self.action_delete_left()
                self.insert("\n")
            elif self.text.strip():
                self.post_message(self.Sent(self.text))
            return
        if e.key in ("ctrl+j", "shift+enter", "alt+enter"):
            e.stop()
            e.prevent_default()
            self.insert("\n")
            return
        row = self.cursor_location[0]
        if e.key == "up" and row == 0 and self.before and not self.get_cursor_up_location()[0] < row and self._first_shown_line():
            e.stop()
            e.prevent_default()
            self._recall(-1)
            return
        if e.key == "down" and self._at is not None and row == self.document.line_count - 1:
            e.stop()
            e.prevent_default()
            self._recall(1)
        # Anything else is the box's own: Textual asks each class in turn, so nothing is passed on by hand.

    def _first_shown_line(self) -> bool:
        """The arrow has nowhere to go: the cursor is on the first line as it is drawn, a long one being several."""
        return self.wrapped_document.location_to_offset(self.cursor_location).y == 0

    def _recall(self, step: int) -> None:
        if self._at is None:
            self._kept, self._at = self.text, len(self.before)
        at = self._at + step
        if at < 0:
            return
        if at >= len(self.before):
            self._at = None
            self.put(self._kept)
            return
        self._at = at
        self.put(self.before[at])

    def put(self, text: str) -> None:
        self.load_text(text)
        self.move_cursor(self.document.end)

    def sent(self, text: str) -> None:
        if not self.before or self.before[-1] != text:
            self.before.append(text)
        self._at = None
        self.load_text("")

    async def _on_paste(self, e: events.Paste) -> None:
        # A file dropped on a terminal arrives as its path. It is meant to go along, not to be read out.
        said = e.text.strip().strip("\"'")
        if said and "\n" not in said and len(said) < 1000 and ("/" in said or "\\" in said):
            try:
                there = Path(said).is_file()
            except (OSError, ValueError):
                there = False
            if there:
                e.stop()
                e.prevent_default()
                self.insert((f'@"{said}"' if " " in said else f"@{said}") + " ")
