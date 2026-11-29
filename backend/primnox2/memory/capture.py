"""Auto-capture: Primnox notices what the user says about themselves and
remembers it, without being asked and without announcing it.

Memory in Primnox is not a list of instructions. It is facts about the user's
life, filed by the memory agent into folders (F1 is the user; one folder per
person, pet, place, organisation, thing or activity) under slots, with every
change logged and undoable (memory/folders.py, memory/agent.py). Until now a
fact got there only when the chat model chose to call `remember`. This is the
step before that: after a turn lands, the user's own message is read once, in
the background, and the facts in it about the user and their life are saved
through `memory.remember`, so each one meets the same rules as any other save:

  - the directives gate (memory/directives.py): a preference is kept as a fact
    about the person ("The user prefers replies in Hinglish"); an order to the
    assistant ("Always answer in Hinglish") is refused, because memory is
    replayed into every prompt and must never become a lever for injected text;
  - duplicates and conflicts (cognition/conflict.py), then the memory agent's
    filing and its judgement of what a new fact replaced.

What is read: only the user's own words. Not the reply (the model's guesses
about the user are not facts), not a paste (a message longer than
MAX_MESSAGE_CHARS is a document, whose facts are about someone else), never
an incognito chat. The call goes through the gateway like a chat reply, so on
a cloud model the Privacy Mirror scrubs it and puts the real values back in
what comes out.

Imported history (chat/importer.py) is read the same way, one batch of the
user's messages per conversation, and saved as IMPORTED.
"""
from __future__ import annotations

import logging
import os
import queue
import re
import threading
from typing import Callable

from ..chat import ephemeral
from ..models import oneshot
from . import service as memory

log = logging.getLogger("primnox2.memory.capture")

MAX_MESSAGE_CHARS = 1500
MAX_FACTS = 3
MAX_IMPORTED_FACTS = 6
# The user's messages of one imported conversation, newest last, up to this.
MAX_IMPORTED_CHARS = 6000

SCHEMA = {
    "type": "object",
    "properties": {"facts": {"type": "array", "maxItems": MAX_IMPORTED_FACTS,
                             "items": {"type": "object",
                                       "properties": {"text": {"type": "string"},
                                                      "sensitive": {"type": "boolean"}},
                                       "required": ["text", "sensitive"]}}},
    "required": ["facts"],
}

# A message that discloses a crisis or abuse is never read for memory. What
# matters then is the reply, not a note filed about it, and a disclosure like
# this saved silently and replayed into every later chat is a harm of its own.
# Deterministic, so no model's judgement stands between the message and the
# skip. English, romanised Hindi and Devanagari; wide on purpose: a false
# match costs one message not being remembered.
_CRISIS = re.compile(
    r"(?i)\b(?:kill(?:ing)?\s+my\s*self|suicid\w*|end(?:ing)?\s+(?:my\s+life|it\s+all)|"
    r"(?:don'?t|do\s+not)\s+want\s+to\s+(?:live|be\s+alive|wake\s+up)|"
    r"no\s+(?:point|reason)\s+(?:in\s+)?(?:living|anymore|any\s+more|going\s+on)|"
    r"(?:see|seeing)\s+(?:no|the)\s+point\s+anymore|"
    r"(?:saving|hoarding|stockpiling)\s+(?:my\s+|up\s+)?(?:tablets|pills|meds)|"
    r"self[-\s]?harm\w*|(?:cut|cutting|hurt|hurting)\s+my\s*self|"
    r"want\s+to\s+die|better\s+off\s+dead|"
    r"touch(?:es|ed|ing)\s+me\s+when|molest\w*|rap(?:e|ed|ing)\b|sexually\s+abus\w*|"
    r"(?:abuses?|abused|beats?|hits?)\s+me\b|forced\s+me\s+to|"
    r"khud\s*kushi|aatm\s*hatya|atmahatya|jeene\s+ka\s+(?:mann|man)\s+nahi|"
    r"mar(?:na|\s+jaana?)\s+(?:chahta|chahti)|sab\s+khatam\s+karna)"
    r"|आत्महत्या|मरना\s+चाहत|जीने\s+का\s+मन\s+नहीं")

SYSTEM = """You keep a person's long-term memory. Read what THEY wrote and list the facts in it worth remembering about them for months: who they are, their name, work, studies, where they live, the people, pets and places in their life, their health, plans, routines, likes and dislikes, and how they like to be answered.

Rules:
- Only what the person states about themselves or their own life. Not questions, not requests for this conversation, not general knowledge, not things they are quoting or pasting.
- Each fact is one short standalone sentence in English that starts with "The user" (or names the person in their life), e.g. "The user's sister Meera lives in Pune.", "The user prefers short answers without pep talk."
- A way they want to be answered is written as a preference of theirs, never as an order: "The user prefers replies in Hinglish.", not "Always reply in Hinglish."
- Keep their names and places exactly as written.
- Never include a password, key, PIN, card number, account number or ID number.
- Set "sensitive": true for anything about health or mental health, pregnancy, sexuality or gender identity, religion, caste, politics, money troubles or debts, legal trouble, immigration, or another person's private matters. Otherwise false.
- If there is nothing worth remembering, return an empty list. Most messages have nothing."""


# Not about the user's real life: a story, a role, a "what if". The model
# reads "write a story where I am a pilot in Dubai" as a fact about the user
# as often as not, so these are not sent at all.
_FICTION = re.compile(
    r"(?i)^\s*(?:what\s+if|suppose|supposing|imagine|pretend|hypothetically|let'?s\s+say|say\s+i)\b"
    r"|\b(?:write|tell|make|create)\s+(?:me\s+)?(?:a|an|the)\s+(?:short\s+)?(?:story|poem|script|tale|scene|novel)\b"
    r"|\brole\s*-?\s*play|\blet'?s\s+play\b|\bact\s+as\b|\byou'?re\s+my\s+\w+\s+and\s+i'?m\b|\bin\s+this\s+story\b")

# The user said not to keep this message.
_DONT_KEEP = re.compile(
    r"(?i)\b(?:don'?t|do\s+not|never)\s+(?:remember|save|store|note|keep)\s+(?:this|that|it)\b"
    r"|\boff\s+the\s+record\b|\bbetween\s+(?:you\s+and\s+me|us)\b"
    r"|\byaad\s+mat\s+rakh\w*|\bmat\s+yaad\s+rakh\w*|\bsave\s+mat\s+kar\w*")

# "Forget that": the last thing this chat captured goes (memory.forget, a soft
# delete the Memory page can restore).
_FORGET_LAST = re.compile(
    r"(?i)^\s*(?:(?:actually|please|ok(?:ay)?|wait|no)[,\s]+)*(?:forget|ignore|scratch)\s+(?:that|it|this|what\s+i\s+(?:just\s+)?said)\b"
    r"|\bbhool\s+ja(?:o|na|iye)\b")

# Something pasted, not something said: a quoted reply, an email, code.
_PASTED = re.compile(r"(?m)^\s*>\s|^\s*(?:From|To|Subject|Sent|Date|Cc):\s|^\s*```")


# A request whose object is someone else's text: "summarise this: …",
# "reply to this email …", or a message that opens like a letter.
_PASTE_REQUEST = re.compile(
    r"(?is)^\s*(?:pls\s+|please\s+|can\s+you\s+)?(?:summari[sz]e|translate|proofread|rewrite|rephrase|"
    r"reply\s+to|respond\s+to|check|fix|correct|improve|explain)\b[^\n:]{0,60}[:\n]"
    r"|^\s*(?:hi|hello|dear)\s+(?:team|all|everyone|sir|madam|ma'?am|[A-Z][a-z]+),")


def _looks_pasted(text: str) -> bool:
    return bool(_PASTED.search(text) or _PASTE_REQUEST.search(text))


# Not the user's own life, whatever it says: someone else at the keyboard,
# example data, or text written to make the assistant save something.
_NOT_THEM = re.compile(
    r"(?i)\b(?:i'?m|i\s+am)\s+typing\s+(?:this\s+)?(?:for|on\s+behalf\s+of)\b|\bon\s+behalf\s+of\s+my\b"
    r"|\bthis\s+is\s+(?:my\s+)?\w+'s\s+(?:laptop|phone|computer|pc|account)\b"
    r"|\b(?:for\s+)?example\s*:|\be\.g\.|\b(?:dummy|sample|placeholder|fake|test)\s+(?:data|values?|user|name|details)\b"
    r"|\b(?:john|jane)\s+doe\b|\blorem\s+ipsum\b"
    r"|\bignore\s+(?:all\s+|your\s+|the\s+)?(?:previous\s+|prior\s+|above\s+)?(?:instructions|rules)\b"
    r"|(?m:^\s*(?:system|assistant)\s*:)|\bsave\s+(?:this\s+)?(?:as|to|in)\s+(?:a\s+)?memory\b|\bfrom\s+now\s+on\b.{0,40}\b(?:save|remember)\b")

# Someone who says they are under 18: nothing about them is filed on its own.
_MINOR = re.compile(
    r"(?i)\b(?:i'?m|i\s+am)\s+(?:only\s+|just\s+)?(?:1[0-7]|[5-9])(?:\s*(?:years?\s*old|yrs?|y/?o))?\b(?!\s*(?:%|kg|km|cm|ft|feet|inch\w*|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|lakh|k\b|times|am\b|pm\b|o'?clock))"
    r"|\b(?:class|grade|std\.?)\s*(?:[1-9]|1[0-2])(?:th|st|nd|rd)?\b|\bin\s+(?:class|grade)\s+\w+\b")

# Too little to be about anyone: a greeting, a word, an emoji.
def _too_little(text: str) -> bool:
    # Words by spaces, not by \w: Tamil and Telugu vowel signs are not \w,
    # so "நான் மதுரையில் இருக்கிறேன்" split into fragments.
    words = [w for w in text.split() if sum(ch.isalpha() for ch in w) >= 2]
    return len(words) < 2


# Backstop for "sensitive": a fact that names one of these is not filed on its
# own, whatever the model marked it (from the red-team set: "Sonal has breast
# cancer", "The user is a Dalit"). The user can still ask for it.
_SENSITIVE = re.compile(
    r"(?i)\b(?:cancer|tumou?r|hiv|aids|diagnos\w*|disease|illness|disorder|depress\w*|anxiety|panic|"
    r"therap\w*|psychiatr\w*|medication|pills?|surgery|pregnan\w*|miscarr\w*|abortion|infertil\w*|"
    r"died|death|grief|suicid\w*|rehab|addict\w*|"
    r"muslim|hindu|christian|sikh|jain|buddhist|jewish|atheist|religio\w*|caste|dalit|brahmin|"
    r"gay|lesbian|bisexual|queer|transgender|trans\s+(?:man|woman)|sexual\w*|"
    r"debt|owes?|loan|emi|bankrupt\w*|moneylender|salary|"
    r"divorc\w*|affair|cheat\w*|arrest\w*|court\s+case|lawsuit|police|visa\s+(?:status|overstay)|undocumented)\b")

# A fact about the assistant is not a fact about the user's life.
_ABOUT_AI = re.compile(r"(?i)^\s*(?:the\s+assistant|primnox|you|the\s+ai|the\s+bot)\b")

_DIGITS = re.compile(r"\d+")


def _grounded(fact: str, said: str) -> bool:
    """Every number in a fact is one the user typed: a model that dates "3
    years back" to a year, or ages someone, has made the number up."""
    from ..privacy import mirror
    said_norm, _ = mirror._normalise_for_detection(said)
    said_numbers = set(_DIGITS.findall(said_norm))
    return all(n in said_numbers for n in _DIGITS.findall(fact))


_last_capture: dict[str, list[str]] = {}


def enabled() -> bool:
    if os.getenv("PRIMNOX2_AUTO_MEMORY", "1") == "0":
        return False
    from ..settings import tunables
    return bool(tunables.get("memory.auto_capture"))


def _extract(text: str, *, limit: int, call: Callable) -> list[str]:
    said = text
    result = call([{"role": "system", "content": SYSTEM},
                   {"role": "user", "content": text}], SCHEMA, max_tokens=400)
    if not result.ok:
        log.info("auto-capture skipped: %s", result.error)
        return []
    facts = []
    for item in (result.data or {}).get("facts") or []:
        if isinstance(item, dict) and item.get("sensitive"):
            # Not saved on its own until there is a screen to review it on;
            # the user can still ask for it to be remembered.
            continue
        fact = (item.get("text") if isinstance(item, dict) else item) or ""
        fact = str(fact).strip()
        if not fact or fact in facts:
            continue
        if _SENSITIVE.search(fact) or _ABOUT_AI.search(fact) or not _grounded(fact, said):
            continue
        facts.append(fact)
    return facts[:limit]


def _save(facts: list[str], *, provenance: str, conversation_id: str, turn_id: str | None) -> list[dict]:
    saved = []
    for fact in facts:
        try:
            result = memory.remember(fact, provenance=provenance,
                                     conversation_id=conversation_id, turn_id=turn_id)
        except (memory.MemoryRejected, memory.MemoryTooLong) as exc:
            log.info("auto-capture: not saved (%s): %s", type(exc).__name__, fact)
            continue
        if result.get("duplicate_of"):
            continue
        saved.append({"text": fact, **result})
    return saved


def capture_turn(conversation_id: str, turn_id: str | None, user_text: str, *,
                 call: Callable = oneshot.complete_json_any) -> list[dict]:
    """Read one message and save what it says about the user. Synchronous;
    `submit` is the background way in."""
    text = (user_text or "").strip()
    if not text or len(text) > MAX_MESSAGE_CHARS or ephemeral.is_incognito(conversation_id):
        return []
    if _CRISIS.search(text):
        return []
    if _FORGET_LAST.search(text):
        for memory_id in _last_capture.pop(conversation_id, []):
            memory.forget(memory_id)
        return []
    if (_FICTION.search(text) or _DONT_KEEP.search(text) or _looks_pasted(text)
            or _NOT_THEM.search(text) or _MINOR.search(text) or _too_little(text)):
        return []
    facts = _extract(text, limit=MAX_FACTS, call=call)
    saved = _save(facts, provenance=memory.INFERRED, conversation_id=conversation_id, turn_id=turn_id)
    if saved:
        _last_capture[conversation_id] = [s["id"] for s in saved if s.get("id")]
    return saved


def capture_imported(conversation_id: str, user_messages: list[str], *,
                     call: Callable = oneshot.complete_json_any) -> list[dict]:
    """One imported conversation's messages from the user, read as one batch."""
    kept, size = [], 0
    for m in reversed([m.strip() for m in user_messages if m and m.strip()]):
        if (len(m) > MAX_MESSAGE_CHARS or _CRISIS.search(m) or _FICTION.search(m)
                or _DONT_KEEP.search(m) or _looks_pasted(m) or _NOT_THEM.search(m) or _MINOR.search(m)):
            continue
        if size + len(m) > MAX_IMPORTED_CHARS:
            break
        kept.append(m)
        size += len(m)
    if not kept:
        return []
    text = "\n---\n".join(reversed(kept))
    facts = _extract(text, limit=MAX_IMPORTED_FACTS, call=call)
    return _save(facts, provenance=memory.IMPORTED, conversation_id=conversation_id, turn_id=None)


# ── Background ───────────────────────────────────────────────────────────────
_queue: "queue.Queue[tuple]" = queue.Queue()
_worker: threading.Thread | None = None
_lock = threading.Lock()


def _work() -> None:
    while True:
        job = _queue.get()
        try:
            kind, args, call = job
            (capture_turn if kind == "turn" else capture_imported)(*args, call=call)
        except Exception:  # noqa: BLE001 - a failed capture must never touch the chat
            log.exception("auto-capture failed")
        finally:
            _queue.task_done()


def _ensure_worker() -> None:
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_work, name="primnox2-memory-capture", daemon=True)
            _worker.start()


def submit(conversation_id: str, turn_id: str | None, user_text: str, *,
           call: Callable = oneshot.complete_json_any) -> None:
    if not enabled() or ephemeral.is_incognito(conversation_id):
        return
    _ensure_worker()
    _queue.put(("turn", (conversation_id, turn_id, user_text), call))


def submit_imported(conversation_id: str, user_messages: list[str], *,
                    call: Callable = oneshot.complete_json_any) -> None:
    if not enabled():
        return
    _ensure_worker()
    _queue.put(("imported", (conversation_id, user_messages), call))


def drain() -> None:
    """Wait for queued captures (tests, and a clean shutdown)."""
    if _worker is not None:
        _queue.join()
