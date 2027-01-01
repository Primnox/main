"""What comes over the conversation and goes again: a list to choose from, words to read, the project's changes, a yes or no."""
from __future__ import annotations

from textual import events, on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from ..said_safely import clean
from .parts import diff_words


def _row(label: str, about: str, now: bool) -> Content:
    return Content.assemble(Content.styled("● " if now else "  ", "$primary"), clean(label), *([Content.styled(f"  {clean(about)}", "$foreground 45%")] if about else []))


class Pick(ModalScreen):
    """Choose one: (id, label, about). Typing narrows it down."""

    BINDINGS = [Binding("escape", "dismiss(None)", "Close"), Binding("down", "move(1)", show=False, priority=True), Binding("up", "move(-1)", show=False, priority=True)]

    def __init__(self, title: str, rows: list[tuple[str, str, str]], now: "str | None" = None, hint: str = "Enter chooses, Esc closes", typed: str = "") -> None:
        super().__init__()
        self.heading, self.rows, self.now, self.hint, self.typed = title, rows, now, hint, typed
        self.shown = rows

    def compose(self) -> ComposeResult:
        with Vertical(classes="sheet"):
            yield Static(Content(self.heading), classes="title")
            yield Input(value=self.typed, placeholder="Type to find", select_on_focus=False)
            yield OptionList()
            yield Static(Content(self.hint), classes="hint")

    def on_mount(self) -> None:
        self._fill(self.typed)
        self.query_one(Input).focus()

    @on(Input.Changed)
    def _typed(self, e: Input.Changed) -> None:
        self._fill(e.value)

    def _fill(self, q: str) -> None:
        words = q.lower().split()
        self.shown = [r for r in self.rows if all(w in f"{r[1]} {r[2]}".lower() for w in words)]
        # What starts with it first: "/model gr" is Groq before "Llama on Groq".
        if words:
            self.shown.sort(key=lambda r: not r[1].lower().startswith(q.strip().lower()))
        lst = self.query_one(OptionList)
        lst.clear_options()
        lst.add_options([Option(_row(label, about, i == self.now)) for i, label, about in self.shown] or [Option(Content("Nothing like that"), disabled=True)])
        if self.shown:
            lst.highlighted = next((n for n, r in enumerate(self.shown) if r[0] == self.now), 0) if not words else 0

    def action_move(self, by: int) -> None:
        lst = self.query_one(OptionList)
        if self.shown:
            lst.highlighted = ((lst.highlighted or 0) + by) % len(self.shown)

    def _choose(self) -> None:
        at = self.query_one(OptionList).highlighted
        if self.shown and at is not None:
            self.dismiss(self.shown[at][0])

    @on(Input.Submitted)
    def _entered(self) -> None:
        self._choose()

    @on(OptionList.OptionSelected)
    def _clicked(self, e: OptionList.OptionSelected) -> None:
        self.dismiss(self.shown[e.option_index][0])


class Words(ModalScreen):
    """Something to read."""

    BINDINGS = [Binding("escape,q,enter", "dismiss(None)", "Close")]

    def __init__(self, title: str, body: "Content | str") -> None:
        super().__init__()
        self.heading, self.body = title, Content(body) if isinstance(body, str) else body

    def compose(self) -> ComposeResult:
        with Vertical(classes="sheet"):
            yield Static(Content(self.heading), classes="title")
            with VerticalScroll(classes="words"):
                yield Static(self.body)
            yield Static("Esc closes", classes="hint")

    def on_mount(self) -> None:
        self.query_one(VerticalScroll).focus()


class Say(ModalScreen):
    """A line to write, or a yes to give. Answers with the line, "" for yes, None for no."""

    BINDINGS = [Binding("escape", "dismiss(None)", "Close")]

    def __init__(self, title: str, about: str = "", value: "str | None" = None, yes: str = "Yes") -> None:
        super().__init__()
        self.heading, self.about, self.value, self.yes = title, about, value, yes

    def compose(self) -> ComposeResult:
        with Vertical(classes="sheet"):
            yield Static(Content(clean(self.heading)), classes="title")
            if self.about:
                yield Static(Content(clean(self.about)))
            if self.value is not None:
                yield Input(value=clean(self.value))
                yield Static("Enter keeps it, Esc leaves it as it was", classes="hint")
            else:
                yield Static(Content.assemble(Content.styled(" y ", "$background on $primary bold"), f" {self.yes}    ", Content.styled(" n ", "$background on $primary bold"), " No"), classes="hint")

    def on_key(self, e: events.Key) -> None:
        if self.value is None and e.character and e.character.lower() in "yn":
            e.stop()
            self.dismiss("" if e.character.lower() == "y" else None)

    @on(Input.Submitted)
    def _entered(self, e: Input.Submitted) -> None:
        self.dismiss(e.value.strip() or None)


class Changes(ModalScreen):
    """What isn't committed yet in the project, file by file."""

    BINDINGS = [Binding("escape,q", "dismiss(None)", "Close"), Binding("tab", "app.focus_next", show=False)]
    KINDS = {"modified": "M", "added": "+", "untracked": "+", "deleted": "−", "renamed": "→"}

    def __init__(self, backend, session: str, git: dict) -> None:
        super().__init__()
        self.backend, self.session, self.git = backend, session, git

    def compose(self) -> ComposeResult:
        files = self.git.get("files") or []
        with Vertical(classes="sheet", id="changes"):
            yield Static(Content.assemble(f"{len(files)} changed file{'' if len(files) == 1 else 's'}", Content.styled(f"  on {clean(self.git.get('branch') or 'no branch')}", "$foreground 50%")), classes="title")
            with Horizontal():
                yield OptionList(*[Option(Content.assemble(Content.styled(f"{self.KINDS.get(str(f.get('status')), '·')} ", "$warning"), clean(f.get("path")))) for f in files])
                with VerticalScroll():
                    yield Static(id="diff")
            yield Static("Up and Down choose a file, Tab goes to its changes, Esc closes", classes="hint")

    def on_mount(self) -> None:
        self.query_one(OptionList).focus()

    @on(OptionList.OptionHighlighted)
    def _at(self, e: OptionList.OptionHighlighted) -> None:
        self._load(self.git["files"][e.option_index]["path"])

    @work(thread=True, exclusive=True)
    def _load(self, path: str) -> None:
        from ..cli import BackendError, Unreachable
        try:
            got = self.backend.call("GET", f"/code/sessions/{self.session}/git/diff", params={"path": path})
            said = diff_words(got["diff"], 2000) if got.get("diff") else Content.styled(clean(got.get("note") or "Nothing to show for this file."), "$foreground 60%")
        except (BackendError, Unreachable) as exc:
            said = Content.styled(clean(exc), "$error")
        self.app.call_from_thread(self._show, said)

    def _show(self, said: Content) -> None:
        self.query_one("#diff", Static).update(said)
        self.query_one(VerticalScroll).scroll_home(animate=False)
