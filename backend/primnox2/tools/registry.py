"""Universal tool protocol — ARCH §5.2.

One schema, Primnox's own. Not OpenAI's, not Anthropic's. Provider adapters
translate to whatever a wire format demands; adding a provider never touches
this package.

That inversion is what makes model hot-swap possible: because the contract
belongs to the runtime, a conversation can move from Qwen to GPT-5 to DeepSeek
without its structure changing. Models become interchangeable compute.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..sandbox import permissions

# Danger drives how the permission prompt is phrased and whether an approval
# may be reused. It is not a substitute for the manifest — the manifest says
# what is actually granted.
LOW, MEDIUM, HIGH = "low", "medium", "high"

# The one function through which a hosted model calls a tool it knows by name only (runtime._the_tool_itself).
USE_TOOL = "use_tool"
THROUGH = f"If it isn't among your functions, call it through {USE_TOOL}."


@dataclass
class ToolContext:
    """Everything a tool needs to behave like a conformant subsystem (§12)."""
    job_id: str | None = None
    turn_id: str | None = None
    conversation_id: str | None = None
    should_cancel: Callable[[], bool] = lambda: False
    ask_permission: Callable[..., str] | None = None
    # Reverses Privacy Mirror placeholders (§FIRSTNAME_1§ -> the real value)
    # using the CURRENT step's scrub map. Set by the scheduler right before
    # dispatch, from whatever the model's own outbound call actually scrubbed
    # — never a stale or foreign session's map.
    #
    # Exists because a tool argument can carry a placeholder the model only
    # ever saw as opaque text (it never had the plaintext to reason about, by
    # design), but a LOCAL write — `remember`, most importantly — never
    # leaves the device. There is no privacy reason for the on-device fact
    # store to hold a permanently unresolvable token when the real value was
    # sitting right here, in this same process, the whole time. A tool that
    # persists free text should call this on it before writing.
    #
    # None when nothing was scrubbed this step (privacy mirror off, a local
    # provider, or scrub failed) — callers must treat that as "nothing to
    # reverse", not an error.
    rehydrate: Callable[[str], str] | None = None
    # The people and places among what was hidden, as the person typed them ("riya").
    names: tuple[str, ...] = ()
    # This step's web lookups that are already on their way (tools/ahead.py).
    ahead: "Ahead | None" = None
    # What tools have read in this turn, for telling the person's own words from a page's (memory/whose_words.py).
    outside: "list[str]" = field(default_factory=list)


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, dict]
    handler: Callable[[dict, ToolContext], dict]
    danger: str = LOW
    cancellable: bool = True
    manifest: permissions.Manifest | None = None
    # Whether running this leaves something behind on disk — an execution
    # session and its logs, a workspace and its versions. Declared per tool
    # rather than inferred, because "does this persist" is not the same
    # question as "is this dangerous": creating a workspace is completely safe
    # and entirely durable. An incognito turn (§11.2.4) may not use these.
    persistent: bool = False
    # How this call is described in its permission prompt, when the generic
    # "description + manifest + arguments" rendering is not good enough.
    #
    # It exists for Computer Use. Everything else being gated is code Primnox
    # is about to run, and the arguments ARE the thing to read — a user
    # approving `run_python` wants to see the Python. A user approving control
    # of a window needs to read about that window, and `{"window": "win_262332_2504"}`
    # tells them nothing. The hook stays inside the runtime's gate rather than
    # letting the tool prompt for itself, so the invariant that a tool cannot
    # forget to ask is preserved.
    prompt: "Callable[[dict], str] | None" = None
    # Whether `PRIMNOX2_AUTO_APPROVE` may cover this tool. It may not cover
    # Computer Use, and the reason is structural rather than a matter of taste.
    #
    # Auto-approval is defensible for everything else here because the sandbox
    # boundary survives a bad generation: model-written Python runs in an
    # AppContainer with no network capability and no path out of its own
    # directory, so the prompt is a second line of defence behind a measured
    # first one. Computer Use has no first line. It operates the user's real
    # applications, which cannot be sandboxed even in principle, and the grant
    # IS the boundary. Auto-approving it does not weaken the defence, it
    # removes it — so these tools ask even when the setting says not to.
    always_ask: bool = False
    # How risky the tool looks on the Tools page, when that differs from
    # `danger`. `danger` also decides whether a call asks first, so it is not
    # the right field for a desktop tool: typing into a window is plainly not
    # "low risk", but it is gated once, by the control_window grant, and a
    # prompt per keystroke would make the grant meaningless.
    shown_risk: str | None = None
    risk_note: str | None = None
    # Whether this tool is worth advertising right now. For a connected
    # service's tools: is that service connected. Every catalogue line is
    # charged to every turn and competes for a small model's attention, so a
    # GitHub tool on a machine with no GitHub connection is pure cost. Like
    # every narrowing here it only affects what is ADVERTISED — the tool still
    # runs if named, and explains that the service isn't connected.
    available: "Callable[[], bool] | None" = None
    # Where this tool comes from, for Settings: "builtin", or an integration id.
    group: str = "builtin"
    # Checked after the arguments and BEFORE the user is asked: a sentence
    # saying why this call cannot run, or None. A plan that would be refused
    # must not first be shown to someone as a thing to approve. Given the
    # arguments and the ToolContext.
    precheck: "Callable[[dict, ToolContext], str | None] | None" = None
    # For a tool that has to ask about some of its calls: (what to ask, the site it is about), or None for a
    # call that needs no asking. What it asks is asked whatever the settings, the mode or a rule say, and the
    # person may say yes to that site for the rest of the session; `granted` is told (session, site, for good).
    asks: "Callable[[dict, ToolContext], tuple[str, str] | None] | None" = None
    granted: "Callable[[str, str, bool], None] | None" = None
    # For a tool the prompt gives by name alone, one of a server's hundreds (mcp/manager.py): what it is and takes, in
    # full, or None while the catalogue describes it. `execute` answers a first call with nothing with it.
    on_asking: "Callable[[], str | None] | None" = None

    def is_available(self) -> bool:
        if self.available is None:
            return True
        try:
            return bool(self.available())
        except Exception:
            return False

    def required(self) -> list[str]:
        return [k for k, v in self.parameters.items() if v.get("required")]

    def validate(self, arguments: dict) -> list[str]:
        errors = []
        for key in self.required():
            if key not in arguments or arguments[key] in (None, ""):
                errors.append(f"missing required argument {key!r}")
        for key in arguments:
            if key not in self.parameters:
                errors.append(f"unknown argument {key!r}")
        return errors

    def to_grammar_line(self) -> str:
        """How this tool is described to a model using the emulated protocol.

        Required parameters carry their description; optional ones do not.

        That split is the whole point rather than a saving. Every line here is
        charged to every turn forever, so the question for each one is what a
        wrong guess costs. Getting an optional argument wrong means a slightly
        worse call; getting a required one wrong means the call fails and the
        turn is spent recovering. `control_window` is the case that proved it:
        the shape alone says `"window": <string>`, and a model handed a window
        titled "Notepad" will pass "Notepad" — measured, four times out of
        four, on a model easily strong enough to know better. The text that
        would have prevented it ("A window handle from list_windows") was
        sitting in the parameter spec and never reached the model.
        """
        args = ", ".join(
            f'"{n}": <{m.get("type", "string")}>{"" if m.get("required") else "?"}'
            for n, m in self.parameters.items()
        )
        line = f'<tool name="{self.name}">{{{args}}}</tool>  — {self.description}'

        required = [(n, (m.get("description") or "").strip())
                    for n, m in self.parameters.items()
                    if m.get("required") and (m.get("description") or "").strip()]
        for name, description in required:
            line += f'\n    {name}: {description}'
        return line


_REGISTRY: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    _REGISTRY[spec.name] = spec
    return spec


def get(name: str) -> ToolSpec | None:
    return _REGISTRY.get(name)


def all_specs() -> list[ToolSpec]:
    return sorted(_REGISTRY.values(), key=lambda s: s.name)


def tool_names() -> list[str]:
    return [s.name for s in all_specs()]


# Tools that exist to drive another application's window. Named here rather
# than derived from the module they live in, because the grouping is about
# what a request is ABOUT, not about how the code is filed.
DESKTOP_TOOLS = frozenset({
    "list_windows", "control_window", "read_window", "read_page",
    "click_element", "type_into", "click_at", "scroll_window", "press_keys",
    "wait_for", "run_steps", "undo_last", "record_workflow",
    "replay_workflow", "end_control", "drag_element", "list_apps", "launch_app",
    "list_folder", "change_files", "drag_at", "draw", "open_item",
})

# The desktop tools that change something in the user's real applications.
# Each is `danger=LOW` so that the one control_window grant covers a whole
# task, but the Tools page must not call typing into a window "low risk".
ACTING_DESKTOP_TOOLS = frozenset({
    "click_element", "type_into", "click_at", "scroll_window", "press_keys",
    "run_steps", "undo_last", "replay_workflow", "drag_at", "draw",
})


def shown_risk(spec: "ToolSpec") -> tuple[str, str | None]:
    """The risk the Tools page shows, and a sentence on how it is gated."""
    if spec.shown_risk:
        return spec.shown_risk, spec.risk_note
    if spec.name in ACTING_DESKTOP_TOOLS:
        return HIGH, ("Types, clicks or scrolls in your real apps — only inside a "
                      "window you have let Primnox control, which always asks.")
    return spec.danger, spec.risk_note


# Desktop reads whose output is what the next action is taken FROM: the refs,
# the handles. Sent whole like READING_TOOLS, but framed as ordinary tool
# output. Measured through the app on 2026-09-25: once a turn passed the
# ledger's threshold, read_window came back as "Observation R9: read_window
# completed…", the model had no refs to act on, read again, and spent 7 of its
# 16 steps re-reading one Notepad window. Each output is already capped at
# tools.inline_output_chars, so whole is bounded.
SIGHT_TOOLS = frozenset({
    "list_windows", "control_window", "read_window", "read_page", "wait_for",
    "list_apps", "launch_app", "list_folder", "open_item",
    # These say what they changed, with the refs to go on from. As a reference, the dialog Ctrl+S had opened was fetched with read_result
    # in the very next call, every time (2027-01-01).
    "click_element", "click_at", "press_keys", "run_steps",
})

# Tools whose output is the thing the model asked to read — a page, a file, a
# transcript, a thread. Their results are always sent whole (see
# observations.Ledger.record): compacting them withholds the answer itself.
READING_TOOLS = frozenset({
    "fetch_url", "look_at_page", "read_asset", "read_result", "read_workspace", "read_skill", "artifact_read",
    "recall_conversation", "search_past_chats", "github_repo", "github_issue", "gmail_read",
    "drive_read", "notion_read", "slack_read",
})

# Tools that survive every narrowing, because hiding them contradicts the
# prompt rather than merely trimming it.
#
# `focus` was written to stop `run_python` competing for click-and-type work,
# and it does that well. But it was implemented as an ALLOWLIST, so it also
# removed everything orthogonal — and three of those are tools the system
# prompt explicitly instructs the model to call:
#
#   "Call `ask_user` with the real alternatives instead of picking one."
#   "When the user tells you to remember something ... call `remember`."
#
# A prompt that mandates a tool and then does not list it is not a narrower
# prompt, it is an incoherent one. The runtime's own "Do not invent tool
# names" rule then guarantees a well-behaved model will not reach for it.
#
# Measured consequence, reported from the running app: with a control session
# open, every retrieval tool disappeared and the model repeated the same two
# calls until the step budget ran out. It had no way to ask what it had
# already done, no way to ask the user which window was meant, and no way to
# record anything — so it guessed again, identically. The grant lives 300s,
# so this outlasted the desktop work that caused it.
#
# The line is competition, not category: these do not compete for "click the
# Save button". `run_python` does, and stays narrowed away.
ALWAYS_ADVERTISED = frozenset({
    "ask_user",             # the prompt's answer to ambiguity
    "remember",             # the prompt's standing instruction
    "forget_memory",        # its counterpart — "forget what I said about X"
    "recall_memory",        # what the user already told us
    "recall_conversation",  # what this turn already did — the loop-breaker
    # "search youtube for X" does not read as desktop work, and the answer to
    # it — show the page — must not be narrowed away with the desktop tools.
    "open_item",
    # "how many screenshots did i take this month?" is about the user's files
    # without sounding like it: with these narrowed away, a 9B tried the
    # sandbox and told the user their files were out of reach.
    "list_folder",
    "change_files",
    # Current facts. The prompt tells every model to look up weather, news and
    # prices rather than answer from memory, but while a window was under
    # control these were narrowed away, so the rule named tools the model
    # could not see (found 2026-11-23). Not near-synonyms of any desktop tool,
    # so they add no confusion; and only listed while web access is on.
    "web_search",
    "fetch_url",
    "look_at_page",
})


# Tools that come in families a request either is about or isn't. When nothing in
# a chat has been about one, its tools are named and not described: 43 tools in
# full were 6,200 of the 8,300 tokens sent to answer "hi" (2026-12-17), on every
# step of every reply. Nothing is taken away: the list says how to see what one
# takes, and calling it works as ever (runtime.execute answers a call with
# missing arguments with the tool's own description).
#
# Only families that are cleanly about something else belong here. Memory,
# ask_user, the web, files and running code stay in full: isolating the memory
# tools was measured to make recall worse (cognition/tool_domain.py).
FAMILIES: dict[str, tuple[str, frozenset[str]]] = {
    "making": ("documents, pages, small apps, sheets, slides, diagrams and code projects", frozenset({
        "artifact_create", "artifact_update", "artifact_read", "create_workspace", "read_workspace",
        "update_workspace", "run_workspace_script", "render_slide_json"})),
    "calendar": ("the calendar, reminders, and doing something later or every day", frozenset({
        "calendar_add", "calendar_events", "calendar_update", "calendar_delete", "schedule_task"})),
    # In full as well while anything is on the list (runtime._left_out): it has to be called then without being named.
    "todo": ("the user's own to-do list", frozenset({"todo"})),
    "own_tools": ("skills and tools of the user's own", frozenset({
        "save_tool", "list_my_tools", "delete_my_tool", "make_skill", "install_skill", "remove_skill"})),
}


def named_only(families: "set[str] | frozenset[str]", *, exclude_persistent: bool = False,
               exclude: "frozenset[str] | None" = None,
               others: "dict[str, frozenset[str]] | None" = None) -> str:
    """The families not described this turn, one line each; `others` the same, by what they are about."""
    lines = []
    for about, names in [*(FAMILIES[f] for f in FAMILIES if f in families), *(others or {}).items()]:
        here = [s.name for s in all_specs() if s.name in names and s.is_available()
                and not (exclude_persistent and s.persistent) and not (exclude and s.name in exclude)]
        if here:
            lines.append(f"- {about}: {', '.join(here)}")
    if not lines:
        return ""
    return ("\nMore tools, by name only. When one fits, call it with {} first: the answer says what it takes.\n"
            + "\n".join(lines))


def describe_for_prompt(*, exclude_persistent: bool = False,
                        focus: "str | None" = None,
                        only: "list[str] | None" = None,
                        exclude: "frozenset[str] | None" = None) -> str:
    """The tool catalogue, optionally narrowed to what this turn is about.

    Narrowing is not a capability change, and that is what makes it safe: the
    registry executes anything registered, and this string only ADVERTISES. A
    tool left out is still callable by name; it has simply stopped competing
    for attention.

    The competing is the measured problem. On qwen2.5:0.5b across ten desktop
    tasks, with all 29 tools described it picked the right tool 4 times and
    reached for `run_python` to type, click and press keys. With only the
    desktop tools described: 8. Nothing about the descriptions changed — a
    general-purpose tool is simply where a small model goes when it is
    unsure, and the way to stop that is to not offer it for work it cannot
    do.

    A prompt line saying as much in words was tried first and moved 4 to 5.
    The model was not reading that far.
    """
    specs = [s for s in all_specs()
             if not (exclude_persistent and s.persistent) and s.is_available() and not (s.on_asking and s.on_asking())
             and not (exclude and s.name in exclude)]
    if focus == "desktop":
        chosen = [s for s in specs
                  if s.name in DESKTOP_TOOLS or s.name in ALWAYS_ADVERTISED]
        # Only narrow when there is something to narrow to. A build without
        # the desktop tools must not end up advertising nothing at all.
        #
        # Tested on the DESKTOP set rather than on `chosen`: with
        # ALWAYS_ADVERTISED folded in, `chosen` is never empty, so the guard
        # would stop guarding and a build with Computer Use absent would
        # advertise four tools instead of all of them.
        if any(s.name in DESKTOP_TOOLS for s in chosen):
            specs = chosen
    elif focus == "no_desktop":
        # The mirror case: no control session is live AND the turn's own
        # words give no signal it wants one (cognition/tool_domain.py). Drop
        # DESKTOP_TOOLS and nothing else — this is deliberately NOT the same
        # move as `focus="desktop"`'s narrowing. DESKTOP_TOOLS is a cleanly
        # separable category (removing it was already proven safe, in the
        # opposite direction, by the desktop-session narrowing above); the
        # memory-tool cluster in ALWAYS_ADVERTISED is not touched here or by
        # any other focus value, because isolating IT was measured to make
        # recall worse, not better — see the module docstring in
        # cognition/tool_domain.py.
        # ALWAYS_ADVERTISED survives this too: the file tools and open_item
        # answer requests that do not sound like desktop work.
        specs = [s for s in specs if s.name not in DESKTOP_TOOLS or s.name in ALWAYS_ADVERTISED]
    if only:
        # A shortlist from `retrieval.candidates`, which ranks tools against
        # the request. Registry ORDER is preserved rather than ranking order:
        # a list sorted by confidence tells the model which one the retriever
        # liked, and the retriever is right 8 times in 10 — good enough to bias
        # a weak model into agreeing with it, and not good enough to be worth
        # that. The shortlist narrows the field; the model still chooses.
        shortlist = [s for s in specs if s.name in set(only)]
        if shortlist:
            specs = shortlist
    return "\n".join(s.to_grammar_line() for s in specs)
