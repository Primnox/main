"""The validator: every rule a plan must pass before anyone sees it.

Pure: no model, no database. Sources come in through a `page_text(asset_id,
page)` callable so tests can hand it a page and the service can hand it the
asset store.

Each finding's message is written to be sent back to the model unchanged, as
the repair instruction for that beat. So a message says what is wrong, where,
and what would be right ("Beat 3 highlights n99, which is not drawn at that
point. Drawn objects are: n10, n20, n30.").
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable

from . import engines, plan_schema, shapes, sketch
from .engines import EngineError, Step

DEFAULT_MAX_WORDS = 40
# Numbers a maths caption may say without the working showing them: "both
# sides", "one step", a zero written as a digit.
_ANY_NUMBER = {0.0, 1.0, 2.0}
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
MIN_QUOTE_CHARS = 12
_MAX_LISTED = 12

# Terms a beginner lesson must explain before leaning on them. Small on
# purpose: it catches the words that most often lose a newcomer, it is not a
# readability score.
ADVANCED_TERMS = (
    "amortized", "asymptotic", "invariant", "logarithmic", "recurrence", "big-o", "big o",
    "theta", "omega notation", "polynomial time", "np-hard", "monotonic", "idempotent",
    "heuristic", "memoization", "topological",
)


@dataclass(frozen=True)
class Finding:
    rule: str          # schema | engine | steps | shape | reference | citation | narration | level | predict
    message: str
    beat: int | None = None
    severity: str = "error"


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    plan: plan_schema.Plan | None = None
    steps: list[Step] = field(default_factory=list)
    beat_steps: list[list[Step]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)

    def errors_for(self, beat: int) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error" and f.beat == beat]


# A model types straight quotes and hyphens where a printed page has curly
# quotes and dashes; that is the same quote.
_TYPOGRAPHY = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                             "\u2013": "-", "\u2014": "-", "\u00ad": None})


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).translate(_TYPOGRAPHY).lower().split())


def _listed(ids) -> str:
    ids = sorted(ids)
    more = f" and {len(ids) - _MAX_LISTED} more" if len(ids) > _MAX_LISTED else ""
    return ", ".join(ids[:_MAX_LISTED]) + more if ids else "nothing yet"


def matches(expect: dict | None, step: Step) -> bool:
    """A prediction's expected outcome against what the engine did."""
    if not expect or expect.get("kind") != step.kind:
        return False
    return all(step.data.get(k) == v for k, v in expect.items() if k != "kind")


def validate(data, *, page_text: Callable[[str, int], str | None] | None = None,
             max_words: int = DEFAULT_MAX_WORDS,
             min_quote_chars: int = MIN_QUOTE_CHARS) -> Report:
    plan, schema_errors = plan_schema.parse(data)
    if plan is None:
        return Report([Finding("schema", m, _beat_of(m)) for m in schema_errors])
    report = Report(plan=plan)
    add = report.findings.append

    # ── run the engine once, up front ─────────────────────────────────────
    initial_state = None
    if plan.engine is not None:
        engine = engines.get(plan.engine.name)
        if engine is None:
            add(Finding("engine", f"There is no {plan.engine.name!r} engine. "
                                  f"Use one of: {', '.join(engines.NAMES)}, or null."))
            return report
        initial_state = engines.start(plan.engine.name, plan.engine.params)
        if isinstance(initial_state, EngineError):
            add(Finding("engine", f"The engine can't start from those params: "
                                  f"{initial_state.message}"))
            return report
        result = engines.run(plan.engine.name, plan.engine.ops, **plan.engine.params)
        if isinstance(result, EngineError):
            add(Finding("engine", f"An engine op is illegal: {result.message}"))
            return report
        report.steps = result

    _check_steps(plan, report)
    _check_beats(plan, report, initial_state, page_text, max_words, min_quote_chars)
    return report


def _beat_of(message: str) -> int | None:
    m = re.match(r"Beat (\d+)", message)
    return int(m.group(1)) if m else None


def _check_steps(plan: plan_schema.Plan, report: Report) -> None:
    add = report.findings.append
    total = len(report.steps)
    if plan.engine is None:
        for n, beat in enumerate(plan.beats, 1):
            if beat.steps is not None:
                add(Finding("steps", f"Beat {n} shows engine steps, but this lesson has no "
                                     f"engine. Set steps to null.", n))
        report.beat_steps = [[] for _ in plan.beats]
        return
    last = -1
    shown: set[int] = set()
    for n, beat in enumerate(plan.beats, 1):
        if beat.steps is None:
            report.beat_steps.append([])
            continue
        first, final = beat.steps
        if final >= total or first < 0:
            add(Finding("steps", f"Beat {n} shows steps {first}–{final}, but the engine "
                                 f"produced {total} steps (0–{total - 1}).", n))
            report.beat_steps.append([])
            continue
        if first <= last:
            add(Finding("steps", f"Beat {n} starts at step {first}, which an earlier beat "
                                 f"already showed. Start at step {last + 1}.", n))
        report.beat_steps.append(report.steps[first:final + 1])
        shown.update(range(first, final + 1))
        last = max(last, final)
    missing = sorted(set(range(total)) - shown)
    if missing:
        add(Finding("steps", f"Steps {', '.join(map(str, missing))} are never shown. "
                             f"Every computed step should appear in some beat.",
                    severity="warning"))


MAX_SKETCHES_PER_BEAT = sketch.MAX_PER_BEAT
MAX_SKETCHES = sketch.MAX_ON_BOARD


def _check_sketch(item, n: int, add) -> None:
    """What a sketch needs after sketch.clean has dropped what it could not
    use: something to show. Dropped parts are only a warning, since the rest
    is drawn."""
    drawing = item.sketch
    if drawing.empty:
        add(Finding("shape", f"Beat {n}: the sketch {item.id!r} has no usable strokes or words. "
                             f"'strokes' is a list of path strings such as \"M 20 80 L 50 20 L 80 80\" "
                             f"(commands M L Q C Z, numbers 0 to 100); 'words' are "
                             f"{{\"text\", \"x\", \"y\"}}.", n))
    elif drawing.dropped:
        add(Finding("shape", f"Beat {n}: {drawing.dropped} part(s) of the sketch {item.id!r} were "
                             f"not valid and are left out.", n, severity="warning"))


def _check_beats(plan, report, initial_state, page_text, max_words, min_quote_chars) -> None:
    add = report.findings.append
    engine_name = plan.engine.name if plan.engine else None
    state = initial_state
    # What is still on the board. Notes leave with their beat, so a wiped
    # note's id is free again; the model reuses names like "callout_1".
    on_board: set[str] = set()
    defined: set[str] = set()
    worked = set(_ANY_NUMBER)
    earlier_gists: list[set[str]] = []
    sketches_so_far = 0
    target = next((s.data.get("target") for group in report.beat_steps for s in group
                   if s.data.get("target") is not None), None)
    for n, beat in enumerate(plan.beats, 1):
        beat_steps = report.beat_steps[n - 1] if n - 1 < len(report.beat_steps) else []
        if beat_steps:
            state = beat_steps[-1].state

        # shapes and ids
        labels: set[str] = set()
        for st in [s.state for s in beat_steps] or [state]:
            labels |= shapes.engine_labels(engine_name, st)
        seen: set[str] = set()
        for item in beat.draw:
            if item.shape == "source_card":
                add(Finding("shape", f"Beat {n} draws a source_card. Source cards are made from "
                                     f"checked citations, never drawn: quote the page in 'sources' "
                                     f"instead.", n))
            elif item.shape not in shapes.DRAWABLE:
                add(Finding("shape", f"Beat {n} draws a {item.shape!r}, which isn't a shape "
                                     f"this app has. Use one of: {', '.join(shapes.DRAWABLE)}.", n))
            elif item.shape in ("box", "label") and item.text.strip() in labels:
                add(Finding("shape", f"Beat {n} draws {item.text.strip()!r} as a {item.shape}, but "
                                     f"the engine already draws it. Don't draw the engine's objects "
                                     f"again: highlight or connect to their ids instead.", n))
            elif shapes.SHAPES[item.shape].needs_text and not item.text:
                add(Finding("shape", f"Beat {n}: the {item.shape} {item.id!r} needs text.", n))
            elif len(item.text) > shapes.SHAPES[item.shape].max_chars:
                add(Finding("shape", f"Beat {n}: the {item.shape} {item.id!r} has "
                                     f"{len(item.text)} characters; the limit is "
                                     f"{shapes.SHAPES[item.shape].max_chars}.", n))
            if shapes.ENGINE_ID.match(item.id) or not shapes.LIBRARY_ID.match(item.id):
                add(Finding("shape", f"Beat {n}: {item.id!r} can't be used as an id. Use short "
                                     f"lower-case names like 'note' or 'step_hint'; ids like "
                                     f"n30, i3 and v:a belong to the engine.", n))
            elif item.id in on_board or item.id in seen:
                add(Finding("shape", f"Beat {n} draws {item.id!r} again; it already exists. "
                                     f"Give the new item its own id.", n))
            if item.shape == "sketch" and item.sketch is not None:
                _check_sketch(item, n, add)
            seen.add(item.id)
        if sum(1 for i in beat.draw if i.shape == "sketch") > MAX_SKETCHES_PER_BEAT:
            add(Finding("shape", f"Beat {n} draws more than {MAX_SKETCHES_PER_BEAT} sketches. "
                                 f"Draw one or two pictures per beat and build on them in later beats.", n))
        sketches_so_far += sum(1 for i in beat.draw if i.shape == "sketch")
        if sketches_so_far > MAX_SKETCHES:
            add(Finding("shape", f"Beat {n} brings the lesson to {sketches_so_far} sketches; the "
                                 f"board holds at most {MAX_SKETCHES}.", n))

        # references
        this_beat = {item.id for item in beat.draw}
        available = shapes.engine_object_ids(engine_name, state) | on_board | this_beat
        refs = [("highlights", h) for h in beat.highlight]
        refs += [("connects", c.src) for c in beat.connect] + [("connects", c.dst) for c in beat.connect]
        refs += [("places something near", d.near) for d in beat.draw if d.near]
        for verb, ref in refs:
            if ref not in available:
                add(Finding("reference", f"Beat {n} {verb} {ref}, which is not drawn at that "
                                         f"point. Drawn objects are: {_listed(available)}.", n))

        on_board |= {item.id for item in beat.draw if item.shape not in shapes.TRANSIENT}

        # citations
        for src in beat.sources:
            if page_text is None:
                add(Finding("citation", f"Beat {n} cites p.{src.page}, but this lesson has no "
                                        f"source material. Remove the citation; the claim will "
                                        f"be shown as general knowledge.", n))
                continue
            page = page_text(src.asset_id, src.page)
            if page is None:
                add(Finding("citation", f"Beat {n} cites p.{src.page} of a document that isn't "
                                        f"in this lesson's material. Cite only the pages given.", n))
                continue
            quote = _norm(src.quote)
            if len(quote) < min_quote_chars:
                add(Finding("citation", f"Beat {n}'s quote from p.{src.page} is too short to "
                                        f"prove anything. Quote at least a full phrase.", n))
            elif quote not in _norm(page):
                add(Finding("citation", f"Beat {n}'s quote is not on p.{src.page}. Copy the "
                                        f"words exactly from that page, or drop the citation.", n))

        # narration and level
        words = len(beat.say.split())
        if words > max_words:
            add(Finding("narration", f"Beat {n}'s caption is {words} words; keep it to "
                                     f"{max_words} or fewer.", n))
        if engine_name == "search":
            for problem in _search_claims(beat, beat_steps, target):
                add(Finding("narration", f"Beat {n} {problem}", n))
        if engine_name in engines.GENERAL or engine_name is None:
            gist = _gist(beat.say)
            # A caption that says its own beat's computed steps ("Client sends
            # ACK to Server") is the engine talking, not padding.
            own = _gist(" ".join(s.event for s in beat_steps))
            restates_own = bool(beat_steps) and _repeats(gist, own)
            again = None if restates_own else next(
                (m for m, earlier in enumerate(earlier_gists, 1) if _repeats(gist, earlier)), None)
            if again is not None:
                add(Finding("narration", f"Beat {n}'s caption repeats beat {again}. Say what this "
                                         f"beat adds instead.", n))
            earlier_gists.append(gist)
        # The prompt lists drawn ids to highlight, and a model will sometimes
        # write one into the sentence ("each term of f:0").
        leaked = sorted(i for i in shapes.engine_object_ids(engine_name, state) if ":" in i
                        and re.search(rf"(?<![\w:]){re.escape(i)}(?![\w:])", beat.say))
        if leaked:
            add(Finding("narration", f"Beat {n}'s caption names {', '.join(leaked)}, which is an id for "
                                     f"highlighting, not words. Say what it is instead, like \"the "
                                     f"first line\" or \"the cache\".", n))
        if engine_name == "maths":
            # The working is computed; a number the caption says that the
            # board hasn't shown is maths the model did itself, and could be wrong.
            for step in beat_steps:
                worked |= _numbers(step.event)
            stray = sorted(_numbers(beat.say) - worked)
            if stray:
                said = ", ".join(_num_text(v) for v in stray)
                add(Finding("narration", f"Beat {n}'s caption says {said}, which the working on the board "
                                         f"doesn't show at this point. Use only numbers the board shows; "
                                         f"the app works out every result, and the next one is the "
                                         f"learner's to predict.", n))
        defined.update(beat.defines)
        if plan.level == "beginner":
            said = beat.say.lower()
            for term in ADVANCED_TERMS:
                if re.search(rf"\b{re.escape(term)}\b", said) and term not in defined:
                    add(Finding("level", f"Beat {n} uses {term!r} in a beginner lesson without "
                                         f"explaining it. Explain it and add it to 'defines', "
                                         f"or use plainer words.", n))

        # predictions
        if beat.predict is not None:
            _check_predict(n, beat, plan, report)


# A diagram or sequence caption is all the model's words, so one that says
# what an earlier one said is padding: live, photosynthesis steps 3, 4 and 5
# each said carbon dioxide is "the third/last ingredient". Compared on the
# words that carry meaning; a caption this much the same is a repeat.
REPEAT_OVERLAP = 0.7
_GIST_MIN_WORDS = 4
_FILLER = frozenset({
    "the", "and", "that", "this", "with", "from", "when", "then", "than", "into", "also", "just",
    "have", "has", "are", "was", "were", "will", "they", "them", "their", "there", "which", "what",
    "each", "every", "for", "its", "not", "but", "you", "your", "can", "one", "all", "any", "more",
    "most", "how", "why", "who", "here", "now", "is", "it", "so", "as", "of", "to", "in", "on",
})


# Words split at spaces and punctuation, not at \w: \w breaks Devanagari at
# every vowel sign ("कार्बन" came out as "क", "र", "बन").
_WORD_BREAK = re.compile(r"[\s.,;:!?\u0964\u0965\"'\u201c\u201d\u2018\u2019()\[\]{}\u2026\u2014\u2013/-]+")


def _gist(text: str) -> set[str]:
    return {w for w in _WORD_BREAK.split(text.lower()) if len(w) >= 3 and w not in _FILLER}


def _repeats(a: set[str], b: set[str]) -> bool:
    if len(a) < _GIST_MIN_WORDS or len(b) < _GIST_MIN_WORDS:
        return False
    return len(a & b) / len(a | b) >= REPEAT_OVERLAP


# Binary search: what the middle is, compared with the target, is the answer
# a prediction asks for and the one fact the board computes. Live, a step that
# asked "Position 6 holds 38. What happens next?" said "it is bigger than the
# target": the answer given away, and wrong (38 < 40).
_MORE = r"(?:bigger|larger|greater|higher|more)"
_LESS = r"(?:smaller|less|lower)"


def _compares(text: str, word: str, target) -> bool:
    than = r"than (?:the )?target"
    if target is not None:
        than += rf"|than {re.escape(str(target))}\b"
    return re.search(rf"\b{word}\s+(?:{than})", text) is not None


def _search_claims(beat, beat_steps, target) -> list[str]:
    text = beat.say.lower()
    kinds = [s.kind for s in beat_steps]
    more, less = _compares(text, _MORE, target), _compares(text, _LESS, target)
    out = []
    if kinds and kinds[-1] == "mid" and beat.predict and (more or less):
        out.append("gives away the answer to its question: it compares the middle with the target "
                   "before the board does. Say what the middle holds, and leave the comparison to "
                   "the learner.")
    if "move_lo" in kinds and more:
        out.append("says the middle is bigger than the target, but it is smaller: that is why the "
                   "left half is dropped.")
    if "move_hi" in kinds and less:
        out.append("says the middle is smaller than the target, but it is bigger: that is why the "
                   "right half is dropped.")
    return out


def _numbers(text: str) -> set[float]:
    return {float(m) for m in _NUMBER.findall(text.translate(_DIGITS))}


def _num_text(v: float) -> str:
    return str(int(v)) if v == int(v) else str(v)


def _check_predict(n: int, beat, plan, report: Report) -> None:
    add = report.findings.append
    p = beat.predict
    nxt = report.beat_steps[n] if n < len(report.beat_steps) else []
    if plan.engine is None or not nxt:
        add(Finding("predict", f"Beat {n} asks a prediction, but no engine step follows to "
                               f"reveal the answer. Put predictions just before a computed step.", n))
        return
    if len(p.choices) < 2:
        add(Finding("predict", f"Beat {n}'s prediction needs at least two choices.", n))
        return
    if any(c.expect is None or "kind" not in c.expect for c in p.choices):
        add(Finding("predict", f"Beat {n}'s prediction choices each need an 'expect' the engine "
                               f"can check, such as {{\"kind\": \"rotate_right\", \"at\": 30}}.", n))
        return
    if not 0 <= p.answer < len(p.choices):
        add(Finding("predict", f"Beat {n}'s answer index {p.answer} is outside its "
                               f"{len(p.choices)} choices.", n))
        return
    reveal = nxt[0]
    right = p.choices[p.answer]
    if not matches(right.expect, reveal):
        detail = ", ".join(f"{k} {v}" for k, v in reveal.data.items()
                           if isinstance(v, (int, str)))
        add(Finding("predict", f"Beat {n} marks {right.text!r} as right, but what the engine "
                               f"does next is {reveal.kind}"
                               f"{' (' + detail + ')' if detail else ''}.", n))
        return
    for i, choice in enumerate(p.choices):
        if i != p.answer and matches(choice.expect, reveal):
            add(Finding("predict", f"Beat {n}'s prediction has two right answers: {right.text!r} "
                                   f"and {choice.text!r}. Make every other choice wrong.", n))
