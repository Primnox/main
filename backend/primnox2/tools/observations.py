"""Tool results as an append-only ledger, so a turn stops paying for its past.

Measured against a real provider, the cost of a turn is superlinear in steps:
350, 848, 2,283 and 7,032 billed token-equivalents at one, two, four and eight
steps. Eight steps costs 20x one step, not 8x. The extra is not output size —
it is that every tool result is re-sent, and re-billed, on every step that
follows it. Result one is paid eight times.

Caching recovers some of that (7,032 down to 4,376 at eight steps) and cannot
fix it, because caching makes re-sending cheaper rather than making it stop.
This makes it stop.

THE RULE THAT SHAPES EVERYTHING HERE: nothing already sent may be rewritten.

That is not tidiness, it is the whole reason caching keeps working. Both the
local KV cache and a provider cache key on an exact prefix, so editing an
earlier message invalidates everything after it — a reducer that rewrote
history each step would pay a cache write every step and never collect a
read, losing more than compaction saves. The two optimisations look additive
and are actually in opposition unless the compacted form is immutable.

Which rules out the obvious design. "Keep the newest result in full, compact
the older ones" requires going back and editing a message that has already
been sent. So the decision is made ONCE, at the moment a result is appended,
and never revisited:

    under the threshold   append the result in full
    over the threshold    append a compact observation, forever

Early results in a turn are cheap and stay verbatim. Once a turn has
accumulated enough tool output to be worth worrying about, everything after
that point is compact. No message is ever touched twice.

NOTHING IS LOST. Every compact observation has a handle, and `read_result`
fetches the whole text for as long as the turn runs (tools/results.py). The
model trades having everything in front of it for having to ask — which is the
same trade a person makes with a filing cabinet.
"""
from __future__ import annotations

import re

from . import results

# When a turn's accumulated tool output crosses this, later results are
# appended compact. Deliberately not zero: at one and two steps the measured
# cost is 350 and 848 tokens, the preamble dominates, and compacting there
# would trade real information for a saving too small to measure. The
# superlinear part only bites from about four steps on.
COMPACT_AFTER_TOKENS = 1200

# What a compact observation may cost. Enough for a status line, a count and a
# handful of names — the things a model needs to decide what to do next —
# without the body it can retrieve if it turns out to need it.
OBSERVATION_TOKENS = 120


class Ledger:
    """One turn's tool output, and the decision of what to send for each.

    Holds only counters and the decisions already made. It does not hold the
    message list and cannot edit it — the caller appends what this returns,
    which is what makes "never rewrite" structural rather than a convention
    somebody has to remember.
    """

    def __init__(self, *, threshold: int = COMPACT_AFTER_TOKENS,
                 turn: str | None = None) -> None:
        self.threshold = threshold
        self.turn = turn
        self.accumulated = 0
        self.count = 0
        # What was compacted, so a turn can say so and a benchmark can check
        # it actually happened rather than trusting that it did.
        self.compacted: list[str] = []
        # Results the store took but the threshold kept verbatim. Worth
        # counting separately from `compacted`: it is the population a lower
        # threshold would have caught, so the two numbers together say whether
        # the threshold is set anywhere near right.
        self.stored_but_sent_whole = 0

    def record(self, formatted: str, result: dict, *, whole: bool = False) -> str:
        """The text to append for this result — full, or compact.

        Called once per tool result, in order. The answer for a given result
        never changes after this returns.

        `whole` is for a tool whose output IS what the model asked for — a
        page, a file, a transcript. Compacting one of those does not defer
        detail, it withholds the answer: measured with the local 9B, a turn
        predicted long compacted from the first result (threshold 0), so
        "summarise this video" got a stub in place of the transcript, reasoned
        "I didn't actually read the asset yet", and ended on a broken tool
        call. read_result, the way back to a compacted result, was itself
        subject to compaction, so the stub could not be redeemed either.
        """
        self.count += 1
        cost = results.estimate_tokens(formatted)

        # Store first, threshold second. The store is what gives a result
        # somewhere to point, and asking it AFTER deciding not to compact
        # would mean the early results of a turn are unrecoverable — which is
        # exactly the state that made most tools ineligible before.
        ref = self._store(result)

        if whole:
            self.accumulated += cost
            return formatted

        if self.accumulated < self.threshold:
            # Still cheap. Send it whole, and count it against the budget so
            # the NEXT one knows.
            self.accumulated += cost
            if ref:
                self.stored_but_sent_whole += 1
            return formatted

        # Already small, or with nowhere to point. Both mean compaction is the
        # wrong move, for different reasons.
        #
        # A result that fits in roughly an observation saves nothing by
        # becoming one. And a result nothing holds a copy of cannot be
        # summarised without losing it: replacing it would not defer the
        # detail, it would destroy it. Compaction that loses information is
        # not compaction.
        if cost <= OBSERVATION_TOKENS * 2 or not (ref or result.get("result_ref")):
            self.accumulated += cost
            return formatted

        observation = self.observe(result)
        self.accumulated += results.estimate_tokens(observation)
        self.compacted.append(f"R{self.count}")
        return observation

    def _store(self, result: dict) -> str | None:
        """Keep the full output for this turn and return its handle.

        The asset path this used to depend on answers a different question.
        `_store_output` promotes output above the inline cap so a 200k-line
        log does not enter the window, and it is allowed to fail silently —
        losing an archive copy must not fail a tool that already ran. Both
        properties are right for an archive and wrong for the only route back
        to a result the model can no longer see, which is what a handle in a
        compacted transcript is.

        So every result is kept, at any size.
        """
        output = result.get("output")
        if not isinstance(output, str) or not output.strip():
            return None
        result["result_id"], result["result_observation"] = results.keep(
            self.turn, result.get("tool", "tool"), output, budget_tokens=OBSERVATION_TOKENS)
        return result["result_id"]

    def observe(self, result: dict) -> str:
        """A result reduced to what the next decision needs.

        Status, the summary the tool already wrote, and a pointer. Deliberately
        built from fields the tool produced rather than by summarising its
        output: a parser can compress machine-generated text, and spending
        model tokens to compress information that was structured to begin with
        is the cost this module exists to avoid.
        """
        name = result.get("tool", "tool")
        status = result.get("status", "success")
        summary = (result.get("summary") or "").strip()

        # ORDER IS LOAD-BEARING, because the tail is what gets cut. An earlier
        # version appended the excerpt before the pointer and capped the whole
        # string, so on any result with a substantial excerpt — which is every
        # result worth compacting — the truncation ate the `res_…` id and the
        # instruction to fetch it. The observation still looked reasonable and
        # was no longer redeemable, which is the one failure this whole
        # mechanism is built to avoid.
        #
        # So everything the model needs in order to ACT goes first and is
        # never trimmed: what ran, what the tool said, and how to get the
        # rest. The excerpt is last and absorbs the entire cap.
        lines = [f"Observation R{self.count}: {name} "
                 f"{'completed' if status == 'success' else 'failed'}."]
        if summary:
            lines.append(f"Summary: {summary[:400]}")

        # The pointer is what makes this lossless. Without an id the model has
        # no way back to the detail and compaction becomes deletion.
        result_id = result.get("result_id")
        ref = result.get("result_ref")
        if result_id:
            lines.append(f'Full output is {result_id} — read_result it if you '
                         f'need the detail, with `find` to pull only the lines '
                         f'you want.')
        elif ref:
            lines.append(f'Full output is asset {ref} — read_asset it if you '
                         f'need the detail.')
        else:
            lines.append("The full output was not stored; this summary is all "
                         "that remains of it.")

        if status != "success":
            lines.append("Fix the cause before retrying.")

        head = "\n".join(lines)

        # The store's own summary, built from the SHAPE of the output — a head
        # and tail for lines, keys and counts for JSON, the LAST lines rather
        # than the first for a traceback. The tool's `summary` field says what
        # the tool did; this says what it found, and a model deciding whether
        # it needs the body needs the second one.
        shaped = (result.get("result_observation") or "").strip()
        if not shaped or shaped == summary:
            return head

        room = OBSERVATION_TOKENS * 4 - len(head) - 1
        if room < 80:
            # No space for an excerpt that would tell anyone anything. The
            # pointer already survived, so this is a smaller observation and
            # not a lossy one.
            return head
        if len(shaped) > room:
            shaped = shaped[:room] + "…"
        return f"{head}\n{shaped}"


_SIMPLE = re.compile(
    r"^\s*(what|who|where|when|which)\s+(is|are|was|does|do)\b|^\s*(define|explain)\b", re.I
)
_MULTI_STEP = re.compile(
    r"\brefactor\b|\bmigrate\b|\brewrite\b|\bacross the (codebase|repo|project)\b"
    r"|\bevery (file|module|test)\b|\ball the (files|modules|tests)\b|\bend[- ]to[- ]end\b"
    r"|\bthen\b.*\band\b",
    re.I,
)
_ACTION = re.compile(
    r"\b(run|deploy|install|delete|create|write|send|commit|push|fix|rename|update|implement)\b",
    re.I,
)


def steps_for(question: str) -> int:
    """How many tool steps a question looks like it needs: 1, 2, 4 or 8. Low when in doubt: too low costs one result's tokens, too high costs
    the difference between one step and eight on every request."""
    text = (question or "").strip()
    if not text:
        return 1
    if _MULTI_STEP.search(text):
        return 8
    if _ACTION.search(text):
        return 4     # planned, done and checked
    return 1 if _SIMPLE.match(text) else 2


def strategy(predicted_steps: int) -> dict:
    """How a turn of this predicted length should be sent.

    One decision point, taken from one signal, because the two knobs answer to
    the same fact. Caching a conversation costs a cache WRITE every step and
    only repays it if the prefix is read back enough times — measured, it is a
    1% LOSS at one step, breaks even at two, and reaches 38% at eight. So the
    same estimate that says "this needs one call" also says "do not cache",
    and there is no reason for those to be separate settings anybody can set
    inconsistently.
    """
    if predicted_steps < 2:
        return {"cache_conversation": False, "compact": False,
                "why": "one step — nothing recurs, so a cache write never pays"}
    if predicted_steps < 4:
        return {"cache_conversation": True, "compact": False,
                "why": "short — caching breaks even, accumulation is not yet "
                       "the problem"}
    return {"cache_conversation": True, "compact": True,
            "why": "long — accumulated results dominate, and they grow "
                   "superlinearly"}
