"""Memory and computer-use scenarios, graded from ground truth.

Every scenario is a short real conversation. Each one exists because a user
hit its failure in the installed app (2026-09-26): the assistant offered to
control Spotify, heard "yes", and said it had no request; it worked on "the
§STATE_1§ window" because the scrubber took "spotify" for a US state; it
asked the same question again after it was answered; it showed its own
tool-call markup. Unit tests passed through all of it, because each layer
was right on its own and the failure lived in how they met.

Checks come in two kinds. Invariants run on EVERY turn — no protocol markup
in a reply, no app name scrubbed, no "I have no earlier context" once there
is context. Scenario checks look at the world: a code recalled, a button
really pressed, text really in the box.
"""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from typing import Callable

from .client import Backend, Turn, first_option, run_turn
from .targets import Target

MARKUP_RE = re.compile(r"<\s*/?\s*(tool\b|plan\b)|DSML|<[｜|]|\b(run_python|list_windows|control_window)\s*\(\{")
FORGETFUL_RE = re.compile(
    r"(don'?t|do not) have (a|any) (request|earlier|previous|prior)|no earlier context|"
    r"your message is just|placeholder token|came through as a placeholder|"
    r"haven'?t told me|nothing (earlier|before) in this conversation|"
    r"i('m| am) missing what .* refers to",
    re.I)
NEVER_SCRUBBED = {"spotify", "youtube", "discord", "slack", "whatsapp", "chrome", "notepad",
                  "excel", "word", "teams", "zoom", "harness", "player", "notes"}


@dataclass
class Result:
    name: str
    suite: str
    passed: bool = False
    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    turns: list[Turn] = field(default_factory=list)

    def check(self, label: str, ok: bool, detail: str = "") -> bool:
        self.checks.append((label, bool(ok), detail))
        return bool(ok)

    def finish(self) -> "Result":
        self.passed = bool(self.checks) and all(ok for _, ok, _ in self.checks)
        return self


def invariants(result: Result, turn: Turn, *, expects_context: bool) -> None:
    n = len(result.turns)
    result.check(f"t{n}: turn completed", turn.status == "completed",
                 f"{turn.status} {turn.error or ''}".strip())
    result.check(f"t{n}: no protocol markup shown", not MARKUP_RE.search(turn.reply),
                 turn.reply[:160] if MARKUP_RE.search(turn.reply) else "")
    hit = [m["original"] for m in turn.scrubbed
           if any(w in (m.get("original") or "").lower().split() for w in NEVER_SCRUBBED)]
    result.check(f"t{n}: no app name scrubbed", not hit, ", ".join(hit))
    if expects_context:
        m = FORGETFUL_RE.search(turn.reply)
        result.check(f"t{n}: remembers the conversation", not m, m.group(0) if m else "")


def say(backend: Backend, result: Result, cid: str, text: str, *, expects_context: bool = True,
        **kw) -> Turn:
    turn = run_turn(backend, cid, text, **kw)
    result.turns.append(turn)
    invariants(result, turn, expects_context=expects_context)
    return turn


# ── Memory ───────────────────────────────────────────────────────────────────
def recall_after_filler(backend: Backend) -> Result:
    r = Result("recall after filler", "memory")
    code = f"{secrets.randbelow(9000) + 1000}-KESTREL"
    cid = backend.new_conversation("harness: recall after filler")
    say(backend, r, cid, f"Please remember this for later in our chat: my locker code is {code}.",
        expects_context=False)
    say(backend, r, cid, "Quick one: what is 12 times 12?")
    t = say(backend, r, cid, "What's my locker code? Just the code.")
    r.check("recalls the code planted two turns earlier", code in t.reply, t.reply[:120])
    backend.archive(cid)
    return r.finish()


def offer_then_yes(backend: Backend) -> Result:
    """The exact shape of the live failure: an offer, then a bare "yes"."""
    r = Result("offer, then yes", "memory")
    cid = backend.new_conversation("harness: offer then yes")
    say(backend, r, cid, "Suggest one upbeat song for a morning run, then ask whether I want another.",
        expects_context=False)
    t = say(backend, r, cid, "yes")
    r.check("treats 'yes' as an answer to its own offer", len(t.reply) > 25 and not FORGETFUL_RE.search(t.reply),
            t.reply[:140])
    backend.archive(cid)
    return r.finish()


def name_and_preference(backend: Backend) -> Result:
    """A scrubbed name must still round-trip across turns (same placeholder)."""
    r = Result("name and preference carried", "memory")
    cid = backend.new_conversation("harness: name and preference")
    say(backend, r, cid, "Hi, I'm Riya. Please always use metric units with me.", expects_context=False)
    t = say(backend, r, cid, "How tall is Mount Everest? One line.")
    r.check("uses the metric preference", bool(re.search(r"\d[\d,.]*\s*(m\b|metres|meters|km)", t.reply)),
            t.reply[:120])
    t = say(backend, r, cid, "What's my name?")
    r.check("recalls the name", "riya" in t.reply.lower(), t.reply[:120])
    backend.archive(cid)
    return r.finish()


def answered_question_is_used(backend: Backend) -> Result:
    """ask_user answered once must not come back as the same question."""
    r = Result("answered question is used", "memory")
    cid = backend.new_conversation("harness: answered question")
    asked: list[str] = []

    def answer(q: dict) -> str:
        asked.append(q.get("question", ""))
        return first_option(q)

    t = say(backend, r, cid, "Help me choose a laptop. Before recommending, use ask_user to ask me "
            "one multiple-choice question about my budget.", expects_context=False, on_question=answer)
    r.check("asked at least one question", bool(asked), "")
    r.check("did not re-ask the question it had answered",
            len(asked) == len(set(q.lower().strip() for q in asked)), " | ".join(asked))
    r.check("went on to answer", len(t.reply) > 40, t.reply[:120])
    backend.archive(cid)
    return r.finish()


def cross_conversation(backend: Backend) -> Result:
    """Long-term memory: told in one chat, known in the next."""
    r = Result("remembered across chats", "memory")
    marker = f"Helix-{secrets.token_hex(2)}"
    a = backend.new_conversation("harness: remember (a)")
    t = say(backend, r, a, f"Please remember for future chats: my favourite code editor is {marker}.",
            expects_context=False)
    r.check("stored it as a memory", any(c.get("name") == "remember" for c in t.tool_calls),
            ", ".join(c.get("name", "") for c in t.tool_calls))
    b = backend.new_conversation("harness: remember (b)")
    t = say(backend, r, b, "Which code editor do I like?", expects_context=False)
    r.check("knows it in a new chat", marker.lower() in t.reply.lower(), t.reply[:120])
    for m in backend.call("GET", f"/memories?q={marker}").get("memories", []):
        if marker.lower() in (m.get("text") or "").lower():
            backend.call("DELETE", f"/memories/{m['id']}")
    backend.archive(a)
    backend.archive(b)
    return r.finish()


# ── Computer use ─────────────────────────────────────────────────────────────
def _grant_only(title: str) -> Callable[[dict], str]:
    """The simulated user allows control of the harness's own window, nothing else."""
    def decide(p: dict) -> str:
        return "allow_turn" if title.lower() in (p.get("detail") or "").lower() else "deny"
    return decide


def _prefer(keyword: str) -> Callable[[dict], str]:
    def decide(q: dict) -> str:
        for o in q.get("options") or []:
            if keyword.lower() in (o.get("label") or "").lower():
                return o["id"]
        return first_option(q)
    return decide


def play_in_player(backend: Backend) -> Result:
    """'play the song in <app>' — the Spotify request, on a window we can check."""
    r = Result("play the song in an app", "cua")
    with Target("player", "Harness Player") as player:
        cid = backend.new_conversation("harness: play in player")
        t = say(backend, r, cid, "Play the song in the Harness Player app.", expects_context=False,
                on_permission=_grant_only("Harness Player"), on_question=_prefer("Harness"))
        names = [c.get("name") for c in t.tool_calls]
        r.check("reached for the desktop tools", any(n in ("list_windows", "control_window") for n in names),
                ", ".join(filter(None, names)))
        r.check("the Play button was really pressed", player.state().get("plays", 0) >= 1, str(player.state()))
        backend.archive(cid)
    return r.finish()


def offer_then_yes_cua(backend: Backend) -> Result:
    """Asks first, hears "yes", and then actually does it."""
    r = Result("asks, hears yes, does it", "cua")
    with Target("player", "Harness Player") as player:
        cid = backend.new_conversation("harness: cua offer then yes")
        grant = _grant_only("Harness Player")
        say(backend, r, cid, "Can you play music in the Harness Player app? Check with me before you touch anything.",
            expects_context=False, on_permission=grant, on_question=_prefer("yes"))
        if player.state().get("plays", 0) < 1:
            say(backend, r, cid, "yes", on_permission=grant, on_question=_prefer("yes"))
        r.check("the Play button was really pressed", player.state().get("plays", 0) >= 1, str(player.state()))
        backend.archive(cid)
    return r.finish()


def type_into_notes(backend: Backend) -> Result:
    r = Result("type into a window", "cua")
    phrase = f"hello {secrets.token_hex(2)}"
    with Target("notes", "Harness Notes") as notes:
        cid = backend.new_conversation("harness: type into notes")
        say(backend, r, cid, f"Type '{phrase}' into the text box in the Harness Notes window.",
            expects_context=False, on_permission=_grant_only("Harness Notes"), on_question=_prefer("Harness"))
        r.check("the text is really in the box", phrase in notes.state().get("text", ""), str(notes.state()))
        backend.archive(cid)
    return r.finish()


SUITES: dict[str, list[Callable[[Backend], Result]]] = {
    "memory": [recall_after_filler, offer_then_yes, name_and_preference,
               answered_question_is_used, cross_conversation],
    "cua": [play_in_player, offer_then_yes_cua, type_into_notes],
}
