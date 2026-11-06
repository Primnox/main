"""Marking an answer: by code where the answer is computed, by the local
model against a fixed rubric where it is written.

A choice is marked by comparing it with the engine's answer. A written
answer is marked by the model, point by point, and code checks the marking:
- exactly one verdict per rubric point;
- a point given quotes the words of the learner's answer that earn it, and
  they must be in the answer, copied exactly;
- a statement called wrong is quoted from the answer the same way;
- notes are short and mention no number the question, the model answer or
  the learner's answer doesn't.
The score, and right / partly / wrong, are counted by code from the points.
A marking that fails goes back once with its problems; if it fails again the
learner is shown the model answer to compare with, never an unchecked mark.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable

from ..models import oneshot
from . import ask as asking
from .validate import _norm

MARK_TOKENS = 900
NOTE_WORDS = 30
MISTAKE_WORDS = 8
MAX_WRONG = 3
MIN_QUOTE_CHARS = 3
_EDGE = " .,;:!?\"'“”‘’()"

MARK_SCHEMA = {"type": "object", "properties": {
    "points": {"type": "array", "items": {"type": "object", "properties": {
        "point": {"type": "integer"}, "awarded": {"type": "boolean"},
        "quote": {"type": "string"}, "note": {"type": "string"}},
        "required": ["point", "awarded", "quote", "note"]}},
    "wrong": {"type": "array", "items": {"type": "object", "properties": {
        "quote": {"type": "string"}, "note": {"type": "string"}}, "required": ["quote", "note"]}},
    "mistake": {"type": "string"},
}, "required": ["points", "wrong", "mistake"]}


@dataclass
class Mark:
    score: float
    out_of: int
    verdict: str                      # right | partly | wrong | unmarked
    marks: list[dict] = field(default_factory=list)   # point, text, awarded, quote, note
    wrong: list[dict] = field(default_factory=list)   # quote, note
    mistake: str | None = None
    checked: bool = True
    marked_by: str = "code"           # code | model | none
    reason: str | None = None
    repairs: int = 0


def verdict_for(score: float, out_of: int) -> str:
    if score >= out_of:
        return "right"
    return "partly" if score > 0 else "wrong"


def mark_choice(correct: int | None, choices: list[str], choice: int) -> Mark:
    right = choice == correct
    picked = choices[choice] if 0 <= choice < len(choices) else ""
    return Mark(score=1 if right else 0, out_of=1, verdict="right" if right else "wrong",
                marks=[{"point": 1, "text": choices[correct] if correct is not None else "", "awarded": right,
                        "quote": picked, "note": ""}])


def unanswered(points: list[str]) -> Mark:
    return Mark(score=0, out_of=len(points), verdict="wrong", reason="No answer was written.",
                marks=[{"point": i, "text": t, "awarded": False, "quote": "", "note": ""}
                       for i, t in enumerate(points, 1)])


def messages(prompt: str, reference: str, points: list[str], answer: str,
             earlier: list[str] | None = None) -> list[dict]:
    system = (
        "You mark a student's short answer against a fixed rubric. Be strict and fair. Each rubric "
        "point is worth one mark. Give it only if the student's answer itself states that idea; "
        "something near it, or the right result without the reason the point asks for, does not "
        "earn it. Words the student didn't write never earn a mark.\n\n"
        "For every point, in order: 'point' (its number), 'awarded' (true or false), 'quote' (for a "
        "point given, the student's words that earn it, copied exactly from their answer; otherwise "
        "an empty string) and 'note' (one line to the student, under "
        f"{NOTE_WORDS} words: what earned it, or what was missing).\n"
        f"'wrong': up to {MAX_WRONG} statements in the answer that are wrong, each as 'quote' copied "
        "exactly from the answer and a 'note' saying what is true instead.\n"
        f"'mistake': only when the student's own words show a misunderstanding, say what they "
        f"believe in under {MISTAKE_WORDS} words, as a habit ('thinks X means Y'); otherwise an "
        "empty string. Missing ideas alone are not a misunderstanding.\n"
        "Reply with JSON only: points, wrong, mistake.")
    if earlier:
        system += ("\n\nMisunderstandings this student has shown before. If this answer shows the "
                   "same one, use exactly those words; if it's a different one, name it afresh:\n- "
                   + "\n- ".join(earlier))
    rubric = "\n".join(f"{i}. {t}" for i, t in enumerate(points, 1))
    user = (f"Question: {prompt}\n\nModel answer: {reference}\n\nRubric (one mark each):\n{rubric}\n\n"
            f"Student's answer: {answer}")
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _in(quote: str, answer: str) -> bool:
    q = _norm(quote.strip(_EDGE))
    return len(q) >= MIN_QUOTE_CHARS and q in _norm(answer)


def check(prompt: str, reference: str, points: list[str], answer: str, data: dict) -> list[str]:
    problems: list[str] = []
    given = [p for p in data.get("points") or [] if isinstance(p, dict)]
    numbers = [p.get("point") for p in given]
    want = list(range(1, len(points) + 1))
    if sorted(n for n in numbers if isinstance(n, int)) != want or len(numbers) != len(points):
        problems.append(f"Give exactly one entry per rubric point, numbered {', '.join(map(str, want))}.")
    allowed = {asking._norm(n) for n in asking._NUMBER.findall(" ".join([prompt, reference, *points, answer]))} \
        | {str(n) for n in range(11)}
    awarded_quotes = set()
    for p in given:
        n = p.get("point")
        quote = str(p.get("quote") or "")
        if p.get("awarded"):
            if not _in(quote, answer):
                problems.append(f"Point {n} is given, but its quote “{quote[:80]}” is not copied exactly "
                                f"from the student's answer. Quote their words, or don't give the point.")
            awarded_quotes.add(_norm(quote.strip(_EDGE)))
        elif quote.strip() and not _in(quote, answer):
            problems.append(f"Point {n}'s quote isn't from the student's answer; leave it empty.")
        if len(str(p.get("note") or "").split()) > NOTE_WORDS:
            problems.append(f"Point {n}'s note is over {NOTE_WORDS} words.")
    wrong = [w for w in data.get("wrong") or [] if isinstance(w, dict)]
    if len(wrong) > MAX_WRONG:
        problems.append(f"List at most {MAX_WRONG} wrong statements.")
    for w in wrong:
        quote = str(w.get("quote") or "")
        if not _in(quote, answer):
            problems.append(f"The wrong statement “{quote[:80]}” is not copied exactly from the answer.")
        elif _norm(quote.strip(_EDGE)) in awarded_quotes:
            problems.append(f"“{quote[:80]}” is both given a mark and called wrong; decide which.")
        if len(str(w.get("note") or "").split()) > NOTE_WORDS:
            problems.append("A wrong statement's note is over the word limit.")
    if len(str(data.get("mistake") or "").split()) > MISTAKE_WORDS:
        problems.append(f"Name the mistake in under {MISTAKE_WORDS} words.")
    notes = " ".join([*(str(p.get("note") or "") for p in given), *(str(w.get("note") or "") for w in wrong)])
    invented = sorted({asking._norm(n) for n in asking._NUMBER.findall(notes)} - allowed)
    if invented:
        problems.append(f"The notes mention {', '.join(invented)}, which isn't in the question, the model "
                        f"answer or the student's answer.")
    return problems


def mark_short(prompt: str, reference: str, points: list[str], answer: str, *,
               earlier: list[str] | None = None, call: Callable | None = None,
               repair_rounds: int = 1, timeout_s: float = 180.0) -> Mark:
    answer = " ".join((answer or "").split())
    if len(answer) < MIN_QUOTE_CHARS:
        return unanswered(points)
    call = call or oneshot.complete_json
    msgs = messages(prompt, reference, points, answer, earlier)
    repairs, error = 0, None
    for attempt in range(repair_rounds + 1):
        res = call(msgs, MARK_SCHEMA, max_tokens=MARK_TOKENS, timeout_s=timeout_s)
        if not res.ok:
            error = res.error
            break
        data = res.data or {}
        problems = check(prompt, reference, points, answer, data)
        if not problems:
            by_point = {p["point"]: p for p in data["points"]}
            marks = [{"point": i, "text": t, "awarded": bool(by_point[i]["awarded"]),
                      "quote": str(by_point[i]["quote"] or "").strip(_EDGE) if by_point[i]["awarded"] else "",
                      "note": str(by_point[i]["note"] or "").strip()} for i, t in enumerate(points, 1)]
            score = sum(1 for m in marks if m["awarded"])
            wrong = [{"quote": str(w["quote"]).strip(_EDGE), "note": str(w.get("note") or "").strip()}
                     for w in data.get("wrong") or [] if isinstance(w, dict)]
            # A full answer with nothing wrong in it has no mistake to name.
            mistake = " ".join(str(data.get("mistake") or "").split()) or None
            if score == len(points) and not wrong:
                mistake = None
            return Mark(score=score, out_of=len(points), verdict=verdict_for(score, len(points)), marks=marks,
                        wrong=wrong, mistake=mistake, checked=True, marked_by="model", repairs=repairs)
        if attempt < repair_rounds:
            repairs += 1
            msgs = msgs + [{"role": "assistant", "content": res.raw or json.dumps(data)},
                           {"role": "user", "content": "That marking has problems. Fix them and send the "
                                                       "whole marking again as JSON:\n- " + "\n- ".join(problems)}]
    reason = (f"Your local model couldn't mark this ({error})." if error
              else "The model's marking didn't pass the checks, so compare your answer with the model answer.")
    return Mark(score=0, out_of=len(points), verdict="unmarked", checked=False, marked_by="none",
                reason=reason, repairs=repairs,
                marks=[{"point": i, "text": t, "awarded": False, "quote": "", "note": ""}
                       for i, t in enumerate(points, 1)])
