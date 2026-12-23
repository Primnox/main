"""Questions to stop and think at, for lessons nothing here can compute.

A lesson on sorting asks what happens next because its engine knows. A lesson
drawn freehand (biology, chemistry, history: most of what people study) asked
nothing at all, start to end: it was watched, not learned. So when its steps
are written the model is asked for a few questions, each put just before the
step that answers it.

A wrong "right answer" is worse than no question, so each one is checked twice
before anybody sees it:

1. In code. The answer is quoted from the step it leads up to, no earlier step
   gave it away, and that step doesn't say any of the other choices too.
2. Blind. The model is shown the lesson and the question again, without being
   told which answer was meant, and says of each choice whether it is right. If
   that isn't so of the one meant, the question goes; another choice that is, or
   might be, goes from the question. Asked only which choices were right, Gemma 4
   named one and stopped: a question on taking a node out of a tree kept a
   "wrong" way to do it that the next line of the book says works.
"""
from __future__ import annotations

import random
import re

from ..models import oneshot
from . import recall

CHOICES_MAX_WORDS = 12
TOKENS = 1400
SOLVE_TOKENS = 700
LETTERS = "ABCDE"
WRONG_MIN, WRONG_MAX = 2, 3     # wrong choices shown; one more is asked for, since some are dropped
# "What two things must enter the leaf?" was answered "Water enters the leaf from
# the roots" by Gemma 4, which then marked that as the one right choice too.
_SEVERAL = re.compile(r"\b(what|which|name|list|give)( are| were| do)?( the)? (two|three|four)\b|"
                      r"\b(two|three|four) (things|ways|reasons|parts|kinds|types|causes|factors|products)\b|"
                      r"\band (what|why|how|where|when|which|who)\b", re.IGNORECASE)

SCHEMA = {"type": "object", "properties": {"questions": {"type": "array", "items": {
    "type": "object", "properties": {
        "step": {"type": "integer"}, "question": {"type": "string"}, "answer": {"type": "string"},
        "quote": {"type": "string"}, "wrong": {"type": "array", "items": {"type": "string"}}},
    "required": ["step", "question", "answer", "quote", "wrong"]}}}, "required": ["questions"]}

SOLVE_SCHEMA = {"type": "object", "properties": {"questions": {"type": "array", "items": {
    "type": "object", "properties": {
        "question": {"type": "integer"},
        **{letter: {"type": "string", "enum": ["right", "wrong", "maybe"]} for letter in LETTERS}},
    "required": ["question", "A", "B", "C"]}}}, "required": ["questions"]}


def write(title: str, lesson: dict, *, limit: int, timeout_s: float, call=None) -> dict[int, dict] | None:
    """Checked questions as `step they are asked at -> predict`, the shape a
    computed prediction has. Empty when none passed, None when the model
    didn't answer, which is worth asking again another day."""
    steps = recall.captions(lesson)
    if limit <= 0 or len(steps) < 3:
        return {}
    call = call or oneshot.complete_json_any
    said = "\n".join(f"Step {i}: {text}" for i, text in sorted(steps.items()))
    out = call([
        {"role": "system", "content": (
            "You write questions that make a student think before a lesson shows them the next step. "
            "Each is asked just before the step that answers it, so a student who followed the steps "
            "before it can reason or guess what comes: what happens next, why, or what would be needed. "
            "Each asks for one thing only. Never ask what an earlier step already said, and never mention "
            f"steps, the lesson or the drawing. `step` is the step that answers it. `answer` is 1 to {CHOICES_MAX_WORDS} words "
            "taken from that step, and `quote` is the part of the step that proves it, copied exactly. "
            "`wrong` is three answers a student might believe, about as long as the right one, that are "
            "clearly false. Write maths as plain text, never LaTeX or $ signs. Write in the language of "
            "the lesson.")},
        {"role": "user", "content": f"Lesson: {title}\n\n{said}\n\nWrite {limit + 2} questions, each for a "
                                    f"different step, spread over the lesson."}],
        SCHEMA, max_tokens=TOKENS, timeout_s=timeout_s)
    if not out.ok:
        return None
    found: dict[int, dict] = {}
    for raw in (out.data or {}).get("questions") or []:
        checked = _checked(raw, steps)
        if checked and checked[0] not in found:
            found[checked[0]] = checked[1]
    found = _blind(title, steps, found, timeout_s, call)
    return None if found is None else dict(sorted(_spread(found, limit).items()))


def _checked(raw, steps: dict[int, str]) -> tuple[int, dict] | None:
    item = recall._checked(raw, steps)
    if item is None:
        return None
    before = [i for i in steps if i < item.step]
    if not before:
        return None                     # nothing to reason from yet
    meant = _content(item.answer)
    if any(meant <= _content(steps[i]) for i in before):
        return None                     # already said: that is remembering, not predicting
    ask = with_choices(item, raw, steps[item.step])
    return ask and (max(before), {**ask, "choices": [{"text": c, "expect": None} for c in ask["choices"]]})


def with_choices(item: recall.Item, raw: dict, said: str, whole: str = "") -> dict | None:
    """The question with its choices in an order of their own, when it has
    enough wrong ones that nothing in `said` makes right. One that is a
    sentence of `whole`, all that the model was given, is no wrong answer
    either: what the page says is true of something."""
    if _SEVERAL.search(item.question) and not re.search(r",|&|\band\b", item.answer, re.IGNORECASE):
        return None                     # asks for more than its answer gives
    meant, here = _content(item.answer), _content(said)
    sentences = [_content(s) for s in re.split(r"(?<=[.!?;:])\s+", " ".join(whole.split()))]
    wrong: list[str] = []
    for text in raw.get("wrong") if isinstance(raw.get("wrong"), list) else []:
        text = recall.plain(text).rstrip(".")
        words = _content(text)
        if (words and len(text.split()) <= CHOICES_MAX_WORDS and not words <= here
                and not words <= meant and not meant <= words
                and not (len(words) >= 3 and any(len(words & s) >= 0.8 * len(words) for s in sentences))
                and all(recall._key(text) != recall._key(w) for w in wrong)):
            wrong.append(text)
    if len(wrong) < WRONG_MIN:
        return None
    choices = [item.answer, *wrong[:WRONG_MAX + 1]]
    order = list(range(len(choices)))
    random.Random(item.question).shuffle(order)     # the same each time it is shown
    return {"question": item.question, "answer": order.index(0), "choices": [_start(choices[i]) for i in order]}


def _content(text: str) -> set[str]:
    return {recall._stem(w) for w in recall._words(text) if w not in recall._GLUE}


def _start(text: str) -> str:
    return text[:1].upper() + text[1:]


def _blind(title: str, steps: dict[int, str], found: dict[int, dict], timeout_s: float,
           call) -> dict[int, dict] | None:
    held = settled(title, "\n".join(text for _, text in sorted(steps.items())),
                   [{**ask, "choices": [c["text"] for c in ask["choices"]]} for ask in found.values()], timeout_s, call)
    return None if held is None else {
        step: {**ask, "choices": [{"text": c, "expect": None} for c in ask["choices"]]}
        for step, ask in zip(found, held) if ask}


def settled(title: str, said: str, asked: list[dict], timeout_s: float, call) -> list[dict | None] | None:
    """Each question with the choices the model is sure are wrong and the one
    it agrees is right, without having been told which; None for one that is
    left with too few, or that it answers another way. None when it didn't answer."""
    if not asked:
        return []
    questions = "\n\n".join(
        f"Question {n}: {ask['question']}\n" + "\n".join(
            f"{LETTERS[i]}. {c}" for i, c in enumerate(ask["choices"]))
        for n, ask in enumerate(asked, 1))
    out = call([
        {"role": "system", "content": (
            "You check a quiz before students see it. Judge every choice of every question by itself: `right` "
            "when a teacher would have to accept it as an answer to that question, by what the text says or by "
            "what is true in general, `wrong` when it is false or doesn't answer the question, `maybe` when it "
            "could be argued. Several choices of a question can be right, or none.")},
        {"role": "user", "content": f"{title}\n\n{said}\n\n{questions}"}],
        SOLVE_SCHEMA, max_tokens=SOLVE_TOKENS, timeout_s=timeout_s)
    if not out.ok:
        return None
    said_of = {r["question"]: r for r in (out.data or {}).get("questions") or []
               if isinstance(r, dict) and isinstance(r.get("question"), int)}
    return [_left(ask, said_of.get(n) or {}) for n, ask in enumerate(asked, 1)]


def _left(ask: dict, verdicts: dict) -> dict | None:
    right = ask["choices"][ask["answer"]]
    if verdicts.get(LETTERS[ask["answer"]]) != "right":
        return None
    wrong = [c for i, c in enumerate(ask["choices"])
             if i != ask["answer"] and verdicts.get(LETTERS[i]) == "wrong"][:WRONG_MAX]
    # The longest choice is the one people pick.
    if len(wrong) < WRONG_MIN or len(right) > 2.5 * max(map(len, wrong)):
        return None
    choices = [c for c in ask["choices"] if c == right or c in wrong]
    return {**ask, "choices": choices, "answer": choices.index(right)}


def _spread(found: dict[int, dict], limit: int) -> dict[int, dict]:
    """At most `limit`, evenly over the steps there are questions for."""
    steps = sorted(found)
    if len(steps) <= limit:
        return found
    if limit == 1:
        return {steps[len(steps) // 2]: found[steps[len(steps) // 2]]}
    keep = {steps[round(i * (len(steps) - 1) / (limit - 1))] for i in range(limit)}
    return {s: found[s] for s in keep}


# ── in a lesson ──────────────────────────────────────────────────────────────
def is_ours(predict: dict | None) -> bool:
    """Whether a question came from here: a computed one says what the engine
    will do, and this can't."""
    return bool(predict) and all(c.get("expect") is None for c in predict["choices"])


def kept(lesson: dict | None) -> dict[int, dict]:
    return {b["index"]: b["beat"]["predict"] for b in (lesson or {}).get("beats") or []
            if is_ours(b["beat"].get("predict"))}


def without(beat: dict) -> dict:
    """The beat as its plan has it, which knows only computed predictions."""
    return {**beat, "predict": None} if is_ours(beat.get("predict")) else beat


def put(lesson: dict, questions: dict[int, dict]) -> dict:
    """The lesson with its questions in place; one whose step was reworded
    since, and no longer gives its answer, is left out."""
    steps = recall.captions(lesson)
    out = []
    for b in lesson["beats"]:
        ask = questions.get(b["index"])
        after = min((i for i in steps if i > b["index"]), default=None)
        if ask and after is not None and not b["beat"].get("predict"):
            if _content(ask["choices"][ask["answer"]]["text"]) & _content(steps[after]):
                b = {**b, "beat": {**b["beat"], "predict": ask}}
        out.append(b)
    return {**lesson, "beats": out}
