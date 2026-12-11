"""Deterministic "is this chat turning into teaching?" classifier — whether a
chat turn should open a Study lesson, offer one, or leave Study out of it.

Same discipline as `cognition/tool_domain.py`: rules, not a model call. It runs
on every chat turn, twice (once on the request before the model starts, once
on the finished reply), so it has to cost nothing and never fail.

Two signals, two outcomes (the user's choice, 2026-11-25):

  OPEN   the person plainly asked to be taught: "teach me X", "help me
         understand X", "explain X step by step", "ELI5 X", "walk me through
         how X works". Study opens with the lesson building while the chat
         reply still arrives. Decided from the request alone, before the reply.
  OFFER  the request was a softer ask ("explain X", "how does X work", "why
         does X") and the reply was substantial, or the reply itself reads as
         a step-by-step explanation of a concept (the model is teaching). An
         "Open as a lesson" button goes under the reply. Decided after it.

The asymmetry runs the opposite way to `tool_domain`: a false OPEN takes the
person off their chat to a screen they didn't ask for, so OPEN only fires on
unambiguous wording, and every doubt falls back to OFFER or to nothing. The
edge cases this was written against are listed in
`docs/study-chat-trigger.md`, one test each in `tests/test_study_chat_trigger.py`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

OPEN = "open"
OFFER = "offer"

# After this many offers in a row turned down (or ignored), a chat stops
# offering. An explicit "teach me" still opens: that is the person asking.
DECLINE_LIMIT = 3

TOPIC_MAX = 120

# ── Explicit asks to be taught ──────────────────────────────────────────────
# Each captures the topic. Several languages: a person who writes in Spanish
# asks "enséñame", and the English list matched none of it.
_EXPLICIT = [re.compile(p, re.IGNORECASE) for p in (
    r"\bteach me(?: (?:about|how|what|why))?\s+(?P<t>.+)",
    r"\b(?:can|could|would|will) you teach me(?: (?:about|how|what|why))?\s+(?P<t>.+)",
    r"\bhelp me (?:to )?(?:understand|learn|get my head around|wrap my head around)\s+(?P<t>.+)",
    r"\bi (?:want|would like|wanna|need) to (?:learn|understand)(?: about| how)?\s+(?P<t>.+)",
    r"\b(?:give me|make me|make|create|build|start) (?:a |an )?(?:lesson|tutorial|class)(?: on| about| for)?\s+(?P<t>.+)",
    r"\bwalk me through(?: how| what| why)?\s+(?P<t>.+)",
    r"\bexplain(?: to me)?\s+(?P<t>.+?)\s+step[- ]by[- ]step\b",
    r"\bstep[- ]by[- ]step,? explain\s+(?P<t>.+)",
    r"\bexplain(?: to me)?\s+(?P<t>.+?)\s+(?:like|as if) (?:i'?m|i am) (?:five|5|a (?:five|5)[- ]year[- ]old|a kid|a child|a beginner)\b",
    r"\bexplain (?:like|as if) (?:i'?m|i am) (?:five|5|a kid|a child|a beginner)[,:]?\s+(?P<t>.+)",
    r"\beli5:?\s+(?P<t>.+)",
    r"\b(?P<t>.+?)\s*[,(]?\s*eli5\b",
    # Spanish, Portuguese, French, Italian, German, Hindi (romanised + Devanagari).
    r"\b(?:enséñame|ensename|ensíname|explícame paso a paso|explicame paso a paso)(?: sobre| qué| que| cómo| como)?\s+(?P<t>.+)",
    r"\bquiero (?:aprender|entender)(?: sobre| cómo| como)?\s+(?P<t>.+)",
    r"\b(?:me ensina|ensina-me|me explica passo a passo)(?: sobre| como)?\s+(?P<t>.+)",
    r"\b(?:apprends-moi|enseigne-moi|explique-moi étape par étape)(?: comment| ce que)?\s+(?P<t>.+)",
    r"\b(?:insegnami|spiegami passo passo)(?: come)?\s+(?P<t>.+)",
    r"\b(?:bring mir|erklär(?:e)? mir schritt für schritt)\s+(?P<t>.+?)(?:\s+bei)?$",
    r"\b(?:mujhe|muje)\s+(?P<t>.+?)\s+(?:sikhao|samjhao|samjha do|sikha do)\b",
    r"(?P<t>.+?)\s+(?:सिखाओ|समझाओ|सिखा दो|समझा दो)",
)]

# ── Softer asks: an explanation, maybe a lesson ─────────────────────────────
_SOFT = [re.compile(p, re.IGNORECASE) for p in (
    r"^\s*(?:can you |could you |please |pls )?explain(?: to me)?\s+(?P<t>.+)",
    r"\bhow (?:does|do|did)\s+(?P<t>.+?)\s+(?:work|happen|function)s?\b",
    r"\bhow (?:is|are)\s+(?P<t>.+?)\s+(?:made|formed|built|computed|calculated)\b",
    r"^\s*why (?:does|do|is|are|did)\s+(?P<t>.+)",
    r"\bwhat(?:'s| is) the difference between\s+(?P<t>.+)",
    r"\bbreak (?:it |this )?down(?: for me)?:?\s+(?P<t>.+)",
    r"^\s*(?:explícame|explicame|explique-moi|spiegami|erkläre?|me explica)\s+(?P<t>.+)",
    r"^\s*(?:cómo|como|comment|wie)\s+funciona?\w*\s+(?P<t>.+)",
)]

# ── Never a lesson ──────────────────────────────────────────────────────────
# Debugging: "explain this error", a stack trace, "why does my code crash".
# A lesson on "this error" is useless; the person wants it fixed.
_DEBUG_RE = re.compile(
    r"\b(error|errors|exception|traceback|stack ?trace|bug|bugs|crash(?:es|ed|ing)?|"
    r"segfault|stderr|warning|failing|fails|failed|broken|doesn'?t work|isn'?t working|"
    r"not working|won'?t (?:compile|build|run|start)|compile[sd]?|undefined|null pointer|"
    r"stack overflow|panic|exit code|status code|404|500)\b", re.IGNORECASE)

# Explaining one specific thing in front of them, not a concept: "explain this
# code", "explain the output", "explain your answer", "explain the joke".
_DEICTIC_RE = re.compile(
    r"\b(?:this|that|these|those|the above|above|the following|following|my|your|our|"
    r"here|attached|pasted)\s+(?:\w+\s+){0,2}?"
    r"(code|function|snippet|script|query|regex|line|lines|output|log|logs|diff|commit|file|"
    r"error|message|email|mail|text|sentence|paragraph|joke|meme|result|results|answer|reply|"
    r"response|chart|graph|screenshot|image|picture|table|output|config|command|test|tests|"
    r"contract|clause|bill|invoice|document|doc|letter|post|tweet|comment|decision|choice)\b",
    re.IGNORECASE)
# "Explain the output above", "the part you just wrote": what is on screen.
_ON_SCREEN_RE = re.compile(
    r"\b(?:above|below|earlier|previous|you (?:just )?(?:wrote|said|gave|sent|did))\b",
    re.IGNORECASE)

# About the assistant itself: "explain what you did", "explain yourself".
_META_RE = re.compile(
    r"\bexplain (?:the |this |that )?(?:joke|meme|pun|riddle|punchline|reference|lyrics|ending|plot twist)\b"
    r"|\bexplain (?:yourself|what you (?:did|meant|mean)|why you|how you|your (?:reasoning|answer|choice))\b"
    r"|\bwhy (?:did|do|would) you\b", re.IGNORECASE)

# A one-line definition: "what is a mutex", "define entropy", "meaning of
# ubiquitous". Answered in a sentence; a lesson is overkill.
_DEFINITION_RE = re.compile(
    r"^\s*(?:(?:so|ok|okay|hey|quick question)[,:]?\s+)?"
    r"(?:what(?:'s| is| are| was| were)\s+(?!(?:the )?differences? between)(?:a |an |the )?(?P<t1>[^?.,;]{1,60}?)\s*\??\s*$"
    r"|define\s+(?P<t2>[^?.,;]{1,60})\s*\??\s*$"
    r"|(?:what does|what do)\s+(?P<t3>[^?.,;]{1,60}?)\s+mean\s*\??\s*$"
    r"|(?:the )?(?:meaning|definition) of\s+(?P<t4>[^?.,;]{1,60})\s*\??\s*$"
    r"|(?:who|when|where) (?:is|was|are|were|did)\b.*$)",
    re.IGNORECASE)

# Doing, not learning: "how do I install node", "how to reset my router". The
# reply is numbered steps, and it is still not a lesson.
_PROCEDURE_RE = re.compile(
    r"^\s*(?:(?:so|ok|okay|hey)[,:]?\s+)?(?:how (?:do|can|should|would) (?:i|we|you)|how to|"
    r"steps to|what(?:'s| is) the (?:best |fastest |easiest )?way to)\s+"
    r"(?!understand|learn|think about)", re.IGNORECASE)

# Making something rather than asking about it.
_TASK_RE = re.compile(
    r"^\s*(?:please |pls |can you |could you )?(?:write|draft|compose|generate|translate|"
    r"summari[sz]e|rewrite|paraphrase|proofread|fix|debug|refactor|list|make|create|build|"
    r"plan|book|remind|schedule|send|email|search|find|look up|open|play|code|implement)\b",
    re.IGNORECASE)

_FENCE_RE = re.compile(r"```")
_STEP_RE = re.compile(r"^\s{0,3}(?:\d{1,2}[.)]|step\s+\d+\b|#{1,4}\s*step\s+\d+)", re.IGNORECASE | re.MULTILINE)
_HEADING_RE = re.compile(r"^\s{0,3}(?:#{1,4}\s+\S|\*\*[^*\n]{2,60}\*\*\s*$)", re.MULTILINE)
_TEACH_CUE_RE = re.compile(
    r"\b(?:think of it (?:as|like)|imagine|for example|e\.g\.|in other words|the key idea|"
    r"intuition|analogy|this means|that'?s why|which is why|because|first,|next,|finally,|"
    r"in short|to summari[sz]e|recap|key takeaway|"
    # The same cues in the other languages the explicit asks cover.
    r"por ejemplo|en resumen|es decir|por eso|par exemple|en bref|c'est pourquoi|"
    r"zum beispiel|das heißt|deshalb|per esempio|in breve|cioè|por exemplo|ou seja|"
    r"udaharan|jaise ki|matlab|उदाहरण|यानी)\b", re.IGNORECASE)
# "1. **Slow start.** ..." — a step that names its idea is how lessons are laid out.
_NAMED_STEP_RE = re.compile(r"^\s{0,3}\d{1,2}[.)]\s+\*\*[^*\n]{2,60}\*\*", re.MULTILINE)

# Topic clean-up: what comes off the ends of a captured phrase.
_TOPIC_TRAIL_RE = re.compile(
    r"(?:\s+(?:please|pls|thanks|thank you|for me|to me|in simple terms|simply|in detail|"
    r"in depth|step[- ]by[- ]step|from scratch|from the basics|like i'?m (?:five|5)|"
    r"as if i'?m (?:five|5)|works?|work(?:s)? exactly|is|are))+\s*$", re.IGNORECASE)
_TOPIC_LEAD_RE = re.compile(r"^(?:about|on|how|what|why|the basics of|the concept of|basics of|"
                            r"me|to)\s+", re.IGNORECASE)
_PRONOUN_ONLY = {"this", "that", "it", "these", "those", "them", "something", "stuff",
                 "things", "anything", "everything", "me", "you", "here", "more", "again"}


@dataclass(frozen=True)
class Signal:
    """What the request alone says. `kind` is OPEN, "soft", or None."""
    kind: str | None
    topic: str | None
    reason: str


@dataclass(frozen=True)
class Decision:
    mode: str | None          # OPEN, OFFER or None
    topic: str | None
    reason: str


def clean_topic(raw: str | None) -> str | None:
    """A lesson topic from a captured phrase, or None when nothing teachable
    is left ("teach me this", "explain it")."""
    if not raw:
        return None
    t = " ".join(raw.split())
    t = re.split(r"(?<=[^\s])[?!]|\.\s|\n|;", t, maxsplit=1)[0]
    t = t.strip(" \t\"'“”‘’`.,:;!?()[]")
    for _ in range(3):
        t2 = _TOPIC_TRAIL_RE.sub("", _TOPIC_LEAD_RE.sub("", t)).strip(" ,.:;!?")
        if t2 == t:
            break
        t = t2
    if not t or t.lower() in _PRONOUN_ONLY or not re.search(r"\w", t):
        return None
    if len(t) > TOPIC_MAX:
        t = t[:TOPIC_MAX].rsplit(" ", 1)[0]
    return t[:1].upper() + t[1:] if t[:1].islower() and not re.match(r"[a-z]+[A-Z]", t) else t


def _excluded(text: str) -> str | None:
    if _FENCE_RE.search(text):
        return "pasted code"
    if _META_RE.search(text):
        return "about the assistant's own answer"
    if _DEBUG_RE.search(text):
        return "debugging"
    if _DEICTIC_RE.search(text) or _ON_SCREEN_RE.search(text):
        return "a specific thing, not a concept"
    return None


def read_request(user_text: str | None) -> Signal:
    """What the request alone says about teaching."""
    text = (user_text or "").strip()
    if not text:
        return Signal(None, None, "empty")
    if len(text) > 600:
        # A wall of pasted material with a question at the end is about that
        # material. A short ask is what a teaching request looks like.
        return Signal(None, None, "long paste")
    why = _excluded(text)
    if why:
        return Signal(None, None, why)
    for rx in _EXPLICIT:
        m = rx.search(text)
        if m:
            topic = clean_topic(m.group("t"))
            if topic:
                return Signal(OPEN, topic, "asked to be taught")
            return Signal(None, None, "asked to be taught, but no topic")
    if _DEFINITION_RE.match(text):
        return Signal(None, None, "one-line definition")
    if _PROCEDURE_RE.match(text):
        return Signal(None, None, "how-to, not a concept")
    for rx in _SOFT:
        m = rx.search(text)
        if m:
            topic = clean_topic(m.group("t"))
            if topic:
                return Signal("soft", topic, "asked for an explanation")
    if _TASK_RE.match(text):
        return Signal(None, None, "a task, not a question")
    return Signal(None, clean_topic(text) if len(text) <= TOPIC_MAX else None, "no ask")


def reply_teaches(reply: str | None) -> bool:
    """Whether a finished reply reads as a step-by-step explanation of a
    concept: long enough, laid out in steps or sections, mostly prose, and
    written the way explanations are. Language-independent in its structure
    checks, so a reply in Spanish still counts."""
    r = (reply or "").strip()
    if not r:
        return False
    fenced = re.findall(r"```.*?```", r, re.DOTALL)
    prose = re.sub(r"```.*?```", " ", r, flags=re.DOTALL)
    if fenced and sum(map(len, fenced)) > 0.4 * len(r):
        return False                      # mostly code: a code answer
    words = len(prose.split())
    steps = len(_STEP_RE.findall(prose))
    heads = len(_HEADING_RE.findall(prose))
    cues = len(_TEACH_CUE_RE.findall(prose))
    named = len(_NAMED_STEP_RE.findall(prose))
    if words >= 150 and steps >= 3 and (cues >= 1 or heads >= 1 or named >= 3):
        return True
    if words >= 250 and heads >= 2 and cues >= 2:
        return True
    return False


def decide_request(user_text: str | None, *, incognito: bool = False,
                   code_session: bool = False) -> Decision:
    """Before the reply: OPEN for a plain ask to be taught, else None."""
    if incognito:
        return Decision(None, None, "incognito")
    if code_session:
        return Decision(None, None, "code session")
    s = read_request(user_text)
    if s.kind == OPEN:
        return Decision(OPEN, s.topic, s.reason)
    return Decision(None, None, s.reason)


def decide_reply(user_text: str | None, reply: str | None, *, incognito: bool = False,
                 code_session: bool = False, declines: int = 0,
                 coding_chat: bool = False, opened: bool = False) -> Decision:
    """After the reply: OFFER a lesson when the ask was soft and the answer
    substantial, or when the answer itself teaches. None otherwise."""
    if incognito:
        return Decision(None, None, "incognito")
    if code_session:
        return Decision(None, None, "code session")
    if opened:
        return Decision(None, None, "already opened")
    if declines >= DECLINE_LIMIT:
        return Decision(None, None, "declined too often")
    s = read_request(user_text)
    if s.kind == OPEN:
        # Asked plainly, and the model chose not to open it: the button stays.
        return Decision(OFFER, s.topic, "asked to be taught")
    if s.topic is None and s.kind is None and s.reason != "no ask":
        return Decision(None, None, s.reason)
    words = len((reply or "").split())
    if s.kind == "soft":
        if coding_chat and not reply_teaches(reply):
            return Decision(None, None, "soft ask in a coding chat")
        if words >= 120 or reply_teaches(reply):
            return Decision(OFFER, s.topic, "explanation asked for and given")
        return Decision(None, None, "short answer")
    # No ask at all: only the reply's shape can say it was teaching.
    if s.topic and not coding_chat and reply_teaches(reply):
        return Decision(OFFER, s.topic, "the reply teaches")
    return Decision(None, None, s.reason)


def is_coding_chat(recent_texts: "list[str]") -> bool:
    """Whether the last few messages were about code: fenced code, or the
    words of debugging. Softens what counts as an offer, never an explicit ask."""
    return any(t and (_FENCE_RE.search(t) or _DEBUG_RE.search(t)) for t in recent_texts)
