"""Anti-drift checks: does a reply stay on the question, the focus and the facts.

Local models lose the thread. They answer a nearby question, contradict what
was established, or cite a source that does not say that. This module holds
the checks that catch those, and the record of what each one found.

Two kinds of check, in the order they run:

  Rules first. Whatever code can decide, it decides: the answer must be about
  the object the learner selected, must not reverse a convention the board
  states ("left height minus right height" reversed), and every cited quote
  must be on the page it names. A rule failure is cheap to fix and cheap to
  verify, so it is repaired before anything else is asked.

  A judge second, and only once the rules pass. A short local-model call per
  question: does the reply answer what was asked, and is it consistent with the
  facts. A judge that cannot answer (the local model is busy, or it returned
  nothing usable) does not fail the reply: its result is recorded as "not
  judged", so the record says what was and was not checked.

Nothing here reaches a cloud model. The judge is passed in by the caller and
defaults to the local one (models/oneshot), the same as every other call that
carries the learner's material.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Callable, Iterable

from ..ids import new_id
from ..models.oneshot import JsonResult
from ..storage import db

# The checks that can be recorded. `format`, `grounded` are the hygiene checks
# the tutor's answers always had; the others are the harness's.
RULE_CHECKS = ("format", "grounded", "focus", "convention", "citation")
JUDGE_CHECKS = ("answers", "contradiction")
CHECKS = RULE_CHECKS + JUDGE_CHECKS

JUDGE_TOKENS = 160
ANSWER_TOKENS = 240
JUDGE_SCHEMA = {"type": "object", "properties": {
    "verdict": {"type": "string", "enum": ["pass", "fail"]},
    "why": {"type": "string"},
}, "required": ["verdict", "why"]}

# Spelling that the source and the reply may differ in without meaning otherwise.
_FOLD = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "}


@dataclass
class Result:
    """One check's outcome. `passed` is None when the check could not run."""
    check: str
    passed: bool | None
    detail: str = ""

    @property
    def failed(self) -> bool:
        return self.passed is False


def fold(text: str) -> str:
    """Case, spacing and curly quotes ignored: how a quote is matched to a page."""
    out = "".join(_FOLD.get(ch, ch) for ch in (text or ""))
    return re.sub(r"\s+", " ", out).strip().lower()


# ── rules ────────────────────────────────────────────────────────────────────
_PAIR = re.compile(r"^\s*([a-z][a-z ]*?)\s+minus\s+([a-z][a-z ]*?)\s*$", re.I)


def convention_pairs(facts: Iterable[str]) -> list[tuple[str, str]]:
    """The "A minus B" conventions the board states, as (A, B) pairs.

    "balance 0 (left height minus right height)" states that A is left height and
    B is right height. Only the phrase in parentheses counts: a fact that says
    "minus" in passing is not a convention."""
    pairs: list[tuple[str, str]] = []
    for fact in facts:
        for m in re.finditer(r"\(([^()]*)\)", fact or ""):
            inner = _PAIR.search(m.group(1))
            if inner:
                pair = (inner.group(1).strip(), inner.group(2).strip())
                if pair not in pairs:
                    pairs.append(pair)
    return pairs


def convention_check(answer: str, facts: Iterable[str]) -> Result:
    text = fold(answer)
    for a, b in convention_pairs(facts):
        reversed_phrase = f"{b} minus {a}"
        if re.search(r"\b" + re.escape(fold(reversed_phrase)) + r"\b", text):
            return Result("convention", False,
                          f"The board defines it as “{a} minus {b}”; the answer reverses it "
                          f"(“{reversed_phrase}”). Use the board's convention.")
    return Result("convention", True)


def focus_check(answer_ids: Iterable[str], selected: Iterable[str]) -> Result:
    selected = list(selected)
    if not selected:
        return Result("focus", True, "nothing selected")
    if set(selected) & set(answer_ids):
        return Result("focus", True)
    return Result("focus", False,
                  f"The learner selected {', '.join(selected)}; the answer must be about "
                  f"{'it' if len(selected) == 1 else 'them'}, and list "
                  f"{'its id' if len(selected) == 1 else 'their ids'} in refers_to.")


def citation_check(claims: Iterable[dict], pages: Iterable[dict]) -> Result:
    """Each claim is `general` (common knowledge, labelled as such) or cites a
    page of the lesson's material, with a quote that must be on that page."""
    claims = [c for c in (claims or []) if isinstance(c, dict)]
    if not claims:
        return Result("citation", True, "no claims")
    index = {(p.get("asset_id"), p.get("page")): p for p in pages}
    bad: list[str] = []
    for c in claims:
        if c.get("source", "general") == "general":
            continue
        page = index.get((c.get("asset_id"), c.get("page")))
        if page is None:
            bad.append(f"“{str(c.get('text', ''))[:60]}” cites a page that is not in this lesson's material")
        elif fold(c.get("quote", "")) not in fold(page.get("text", "")):
            bad.append(f"the quote for “{str(c.get('text', ''))[:60]}” is not on that page")
    if bad:
        return Result("citation", False, "; ".join(bad) + ". Quote the page exactly, or mark the claim general.")
    return Result("citation", True)


def format_check(answer: str, max_words: int) -> Result:
    if not (answer or "").strip():
        return Result("format", False, "The answer is empty. Answer the question in a sentence or two.")
    words = len(answer.split())
    if words > max_words:
        return Result("format", False, f"The answer has {words} words; keep it under {max_words}.")
    return Result("format", True)


# ── the judge ────────────────────────────────────────────────────────────────
def judge(call: Callable, name: str, system: str, user: str, *, timeout_s: float) -> Result:
    """Ask the local model one yes-or-no question about a reply. Never raises."""
    try:
        res: JsonResult = call([{"role": "system", "content": system}, {"role": "user", "content": user}],
                               JUDGE_SCHEMA, max_tokens=JUDGE_TOKENS, timeout_s=timeout_s)
    except Exception as exc:  # a judge that cannot run is a check not run, never a failed reply
        return Result(name, None, f"not judged: {exc}")
    if not res.ok:
        return Result(name, None, f"not judged: {res.error}")
    verdict = (res.data or {}).get("verdict")
    if verdict not in ("pass", "fail"):
        return Result(name, None, "not judged: the judge gave no verdict")
    why = str((res.data or {}).get("why") or "").strip()[:200]
    return Result(name, verdict == "pass", why)


ANSWERS_SYSTEM = (
    "You check whether a tutor's reply answers the learner's question. pass: the reply addresses "
    "the question that was asked. fail: it answers a different question, dodges it, or only repeats "
    "the question. Reply with JSON only: verdict (pass or fail) and why (one short sentence).")

CONTRADICTION_SYSTEM = (
    "You check a tutor's reply against the established facts, which are the only truth here. "
    "pass: the reply does not contradict any fact. fail: it says something a fact contradicts. "
    "Reply with JSON only: verdict (pass or fail) and why (one short sentence).")


def _said(result: Result, prefix: str) -> Result:
    if result.failed:
        result.detail = prefix + (f" {result.detail}" if result.detail else "")
    return result


# ── the judge of a lesson's answers ──────────────────────────────────────────
# It had the two prompts above and only what is on the board now. Asked "Why does
# 20 become the root?", Gemma 4 e4b answered rightly, twice, that 30 had been out
# of balance; the judge saw a board that is balanced and called both a
# contradiction, and the learner was told there was no checked answer. So it is
# told what happened before as well, and a mistake counts only when it can copy
# out the words that are wrong and the fact they go against. Both questions go in
# one call: on a computer that is slow to read a prompt, two took twice as long.
ANSWER_SCHEMA = {"type": "object", "properties": {
    "answers": {"type": "string", "enum": ["yes", "no"]},
    "fact": {"type": "string"},
    "mistake": {"type": "string"},
    "why": {"type": "string"},
    "verdict": {"type": "string", "enum": ["right", "wrong"]},
}, "required": ["answers", "fact", "mistake", "why", "verdict"]}

ANSWER_SYSTEM = (
    "You check a tutor's reply before a student reads it. The facts are about a drawing: what happened "
    "to it step by step, then how it stands now.\n"
    "answers: `no` only if the reply answers something else, dodges the question or just repeats it.\n"
    "Then look for a mistake: something the reply says that can't be so if the facts are. These are no "
    "mistakes: an explanation or a general rule that is right, something the facts leave out, or "
    "something that was so at an earlier step and has changed since. If there is a mistake, copy the "
    "fact it goes against into `fact` and the reply's own words into `mistake`; otherwise leave both "
    "empty. `why` is one short sentence. `verdict` is `wrong` only for a mistake you copied out.\n"
    "Reply with JSON only.")

_WORD = re.compile(r"[^\W_]+")


def _copied(words: str, text: str) -> bool:
    """Whether `words` are, near enough, words of `text`."""
    wanted = _WORD.findall(fold(words))
    there = set(_WORD.findall(fold(text)))
    return bool(wanted) and sum(w in there for w in wanted) >= 0.7 * len(wanted)


def judged_checks(call: Callable, question: str, answer: str, facts: list[str], *,
                  before: Iterable[str] = (), timeout_s: float) -> list[Result]:
    """The two judged checks on an answer in a lesson. Never raises."""
    before = list(before)
    shown = "\n".join(f"- {f}" for f in facts) or "- (none)"
    known = ("What happened, step by step:\n" + "\n".join(f"{i}. {b}" for i, b in enumerate(before, 1)) + "\n\n"
             if before else "") + f"How it stands now:\n{shown}"
    try:
        res: JsonResult = call([{"role": "system", "content": ANSWER_SYSTEM},
                                {"role": "user", "content": f"{known}\n\nQuestion: {question}\n\nReply: {answer}"}],
                               ANSWER_SCHEMA, max_tokens=ANSWER_TOKENS, timeout_s=timeout_s)
        said, trouble = (res.data or {}), res.error
    except Exception as exc:  # a judge that cannot run is a check not run, never a failed reply
        said, trouble = {}, str(exc)
    if said.get("answers") not in ("yes", "no") or said.get("verdict") not in ("right", "wrong"):
        why = f"not judged: {trouble or 'the judge gave no verdict'}"
        return [Result("answers", None, why), Result("contradiction", None, why)]
    why = str(said.get("why") or "").strip()[:200]
    answers = _said(Result("answers", said["answers"] == "yes", why), "The answer does not address the question.")
    if said["verdict"] == "right":
        return [answers, Result("contradiction", True, why)]
    mistake, fact = str(said.get("mistake") or "").strip(), str(said.get("fact") or "").strip()
    if not _copied(mistake, answer) or not any(_copied(fact, f) for f in [*before, *facts]):
        return [answers, Result("contradiction", None, f"not judged: it can't say what is wrong. {why}")]
    return [answers, Result("contradiction", False,
                            f"The answer contradicts a fact on the board. It says “{mistake[:160]}”, but: {fact[:200]}")]


# ── the record ───────────────────────────────────────────────────────────────
def record(scope_kind: str, scope_id: str, turn_id: str | None, attempt: int,
           results: Iterable[Result], *, now_ms: int) -> int:
    """Keep each check's outcome, for the diagnostics view. Returns rows written."""
    rows = [r for r in results if r.check in CHECKS]
    if not rows:
        return 0
    with db.tx() as c:
        for r in rows:
            c.execute(
                "INSERT INTO drift_checks (id, scope_kind, scope_id, turn_id, attempt, check_name,"
                " passed, detail, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (new_id("dc"), scope_kind, scope_id, turn_id, attempt, r.check,
                 None if r.passed is None else int(r.passed), (r.detail or "")[:400], now_ms, now_ms))
    return len(rows)


def summary(days: int, *, now_ms: int) -> dict:
    """How each check has come out over the last `days`: passed, failed, not judged."""
    since = now_ms - days * 86_400_000
    counts: dict[str, dict[str, int]] = {c: {"passed": 0, "failed": 0, "not_judged": 0} for c in CHECKS}
    rows = db.connect().execute(
        "SELECT check_name, passed, COUNT(*) AS n FROM drift_checks"
        " WHERE created_at >= ? AND deleted_at IS NULL GROUP BY check_name, passed", (since,)).fetchall()
    for r in rows:
        bucket = counts.setdefault(r["check_name"], {"passed": 0, "failed": 0, "not_judged": 0})
        key = "not_judged" if r["passed"] is None else ("passed" if r["passed"] else "failed")
        bucket[key] += r["n"]
    return {"days": days, "checks": counts}


def prune(days: int, *, now_ms: int) -> int:
    """Forget records older than `days`. Soft delete, like everything else here."""
    cutoff = now_ms - days * 86_400_000
    with db.tx() as c:
        return c.execute("UPDATE drift_checks SET deleted_at = ? WHERE created_at < ? AND deleted_at IS NULL",
                         (now_ms, cutoff)).rowcount


log = logging.getLogger("primnox2.drift")


# ── main chat ────────────────────────────────────────────────────────────────
# Chat has no rules of its own (no selected objects, no drawing): its checks are
# the judges, run once the turn has finished, on a background thread so the
# reply is never held up. A failure adds a notice under the turn, and the learner
# can retry it focused. `drift.chat_checks` switches it, and it is off by default:
# the real-model run (scripts/drift_chat_l3) met the spec's false-positive target
# with a 26B judge but not with E2B, which the setup script installs. It costs a
# model call or two after every turn.
FOCUS_NOTE = ("Answer only what the user just asked, in the terms they used. Do not add a tangent, "
              "a correction of something they did not ask about, or a change of topic.")
# "Shorter", "More detail" and "Simpler" under a reply: the same question again,
# with one line about how to answer it. Only these three; the words are ours, never
# taken from the request.
ADJUST_NOTES = {
    "shorter": "The user wants a shorter reply to this message: well under half the length you would "
               "normally give, keeping only what they need.",
    "longer": "The user wants more detail in the reply to this message: go deeper, with the reasons, "
              "the steps and an example where one helps.",
    "simpler": "The user wants a simpler reply to this message: everyday words, short sentences, no "
               "jargon, as you would explain it to someone new to the subject.",
}
NOTICE_MESSAGE = "This may have drifted from your question."


def _gated(call: Callable) -> Callable:
    """A judge call that waits its turn for the local model, like a chat reply does."""
    def inner(messages, schema, **kw):
        from ..models import local_slots as slots  # imported late: models import settings
        slots.GATE.acquire(reentrant=True)
        try:
            return call(messages, schema, **kw)
        finally:
            slots.GATE.release()
    return inner


def chat_judges(call: Callable, question: str, reply: str, facts: list[str], *,
                timeout_s: float) -> list[Result]:
    # The answers judge sees the facts too. Without them, a reply that used one ("each
    # sprint is 2 weeks") read as an assumption the question never gave, and was failed:
    # every clean reply flagged in the real-model run (scripts/drift_chat_l3) was this.
    shown = "\n".join(f"- {f}" for f in facts)
    asked = f"Question: {question}\n\nReply: {reply}"
    if facts:
        asked = f"Known from earlier in this conversation (the reply may use these):\n{shown}\n\n{asked}"
    answers = _said(judge(call, "answers", ANSWERS_SYSTEM, asked, timeout_s=timeout_s),
                    "The reply does not address the question.")
    if not facts:
        return [answers, Result("contradiction", None, "not judged: no facts are established in this conversation")]
    contradiction = _said(judge(call, "contradiction", CONTRADICTION_SYSTEM,
                                f"Facts:\n{shown}\n\nReply: {reply}", timeout_s=timeout_s),
                          "The reply contradicts a fact established in this conversation.")
    return [answers, contradiction]


def check_chat_turn(conversation_id: str, turn_id: str, question: str, reply: str, *,
                    call: Callable | None = None, now_ms: int, timeout_s: float = 60.0) -> list[Result]:
    """Judge a finished chat reply, record it, and say so if it drifted. Never raises."""
    from ..models import oneshot
    from ..kernel.events import bus
    from ..settings import tunables
    try:
        facts = _session_facts(conversation_id)
        judge_call = _gated(call or oneshot.complete_json)
        results = chat_judges(judge_call, question, reply, facts, timeout_s=timeout_s)
        record("conversation", conversation_id, turn_id, 0, results, now_ms=now_ms)
        failed = [r for r in results if r.failed]
        if failed:
            bus.emit("drift.notice", {"message": NOTICE_MESSAGE,
                                      "checks": [r.check for r in failed],
                                      "reasons": [r.detail for r in failed]},
                     conversation_id=conversation_id, turn_id=turn_id)
        prune(int(tunables.get("drift.log_days")), now_ms=now_ms)
        return results
    except Exception:  # the reply is already finished; a failed check must not touch it
        log.warning("drift check for turn %s did not finish", turn_id, exc_info=True)
        return []


def _session_facts(conversation_id: str) -> list[str]:
    from . import session as session_context
    ctx = session_context.for_conversation(conversation_id)
    return [f["text"] for f in ctx.working_facts][-12:]


def chat_checks_on() -> bool:
    from ..settings import tunables
    return int(tunables.get("drift.chat_checks")) == 1


def schedule_chat_turn(conversation_id: str, turn_id: str, question: str, reply: str, *,
                       incognito: bool, call: Callable | None = None) -> bool:
    """Start the chat judges for a finished turn on a background thread.
    Returns whether anything was started. Incognito chats are never checked:
    their checks would be a record of what they were."""
    if incognito or not chat_checks_on() or not (reply or "").strip():
        return False
    import threading
    import time as _time
    threading.Thread(target=check_chat_turn, name="primnox2-drift", daemon=True,
                     kwargs=dict(conversation_id=conversation_id, turn_id=turn_id, question=question,
                                 reply=reply, call=call, now_ms=int(_time.time() * 1000))).start()
    return True
