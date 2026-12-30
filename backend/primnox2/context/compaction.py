"""Automatic compaction near the context limit (tracker 9.12).

Until this, once a conversation outgrew the model's window its oldest turns
were simply left out (context/service.py says how many). Now, after a reply
that came close to the limit, the older turns are summarised on a background
thread, and from then on the summary goes to the model in their place.

- After the reply, never before it: the reply never waits for a summary.
- Rolling: the next summary is the last one plus the turns after it, so no
  call ever has to read the whole conversation, however long it gets.
- One summary per conversation, in the encrypted database, gone with it.
  Never for an incognito chat (it would have to be written down).
- If a turn it covers is rewound, edited or deleted, the summary no longer
  matches what it summarised (its fingerprint) and is thrown away rather
  than shown to the model as something that was said.
- Off with `context.compact_at` = 0; then older turns are left out as before,
  and "Summarise and continue" (Code) is still there by hand.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from typing import Callable

from ..chat import ephemeral, told, wordless
from ..storage import db
from . import days

log = logging.getLogger(__name__)

# A summary's length, in tokens: a share of what the model holds, between these. It was 900 for
# every model. On one that holds a million, 390,000 tokens of chat became a page, and a
# cloud model, which isn't held to a number, wrote on and lost its end: what was still open.
SUMMARY_LEAST = 900
SUMMARY_MOST = 4000
SUMMARY_SHARE = 0.06            # 0.02 gave a 32k model 900 tokens, and forty facts of a wedding are 1,500
# Turns this recent stay whole: the summary is for what has stopped fitting.
KEEP_SHARE = 0.5
# Most of the window a single summarising call may read.
READ_SHARE = 0.6
MIN_KEEP_TURNS = 2
CATCH_UP = 5
# Less room than this for the talk, and a summary would take the place of the last thing said.
ROOM_LEAST = 600

SYSTEM = (
    "You keep a running summary of a long conversation between a person and an assistant, so it "
    "can go on after the older messages no longer fit. Fold the new part into the summary so far. "
    "Keep: what the person wants and why, every rule they gave that still holds (how to be answered, how the work is to "
    "be done, what not to touch, what to ask about first), decisions made, facts, "
    "names and who each is to them, what they are going through, what they can't have or do, numbers, file paths, code "
    "identifiers and commands that matter, what was tried and failed, and what is still open. "
    "Where something changed, write only how it is now. When each part was sent stands before it: write every day as its "
    "date (\"tomorrow\", sent on Thu 24 December 2026, is Fri 25 December), since this is read on later days. Drop greetings, repetition and anything later superseded. "
    # The end is what is cut when it comes out too long, and cooking tips stood before a changed flight number.
    "Begin with those rules and what the talk began with, then what matters most to them, and end with "
    "the rest. What the assistant explained from general knowledge needs only its topic, a few words: it can explain it "
    "again. Questions that were answered and are done, and have nothing to do with the rest, are one short phrase all "
    "together (\"and many general questions\"), never a list. Write plain prose or short lists, "
    "in the conversation's language, as a record (\"The person asked…\", \"It was decided…\"). "
    "Never add anything that was not said."
)
SCHEMA = {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}

_running: set[str] = set()
# A model that can't write a summary (a small one that won't answer in JSON) was asked for one after
# every reply, for as long as the chat went on: every message cost two calls. Each failure in a row
# now lets twice as many replies go by before the next try.
_failed: dict[str, int] = {}
_rest: dict[str, int] = {}
MOST_REST = 16
_lock = threading.Lock()


def _tune_at() -> float:
    from ..settings import tunables
    return float(tunables.get("context.compact_at"))


def _turn_rows(conversation_id: str, through: int | None = None) -> list[dict]:
    """Finished turns with a reply, oldest first: {seq, user, assistant, at}. As the model has them (context/service.py):
    without those a Retry or an edit has replaced, or the summary goes on saying what the person took back."""
    from .service import _replaced
    gone = _replaced([(r["id"], r["retry_of_turn_id"], r["status"]) for r in db.connect().execute(
        "SELECT id, retry_of_turn_id, status FROM turns WHERE conversation_id = ?", (conversation_id,))])
    sql = (f"SELECT t.id AS turn_id, t.seq_in_conversation AS seq, t.created_at, m.role, {told.TEXT} AS text FROM messages m JOIN turns t ON t.id = m.turn_id"
           " WHERE t.conversation_id = ? AND t.status IN ('completed','cancelled')"
           "   AND EXISTS (SELECT 1 FROM messages a WHERE a.turn_id = t.id AND a.role = 'assistant')")
    args: list = [conversation_id]
    if through is not None:
        sql += " AND t.seq_in_conversation <= ?"
        args.append(through)
    sql += " ORDER BY t.seq_in_conversation, CASE m.role WHEN 'user' THEN 0 ELSE 1 END"
    turns: dict[int, dict] = {}
    for r in db.connect().execute(sql, args).fetchall():
        if r["turn_id"] in gone:
            continue
        t = turns.setdefault(r["seq"], {"seq": r["seq"], "user": "", "assistant": "", "at": r["created_at"] or 0})
        t[r["role"]] = wordless.read_back(r["text"], r["turn_id"]) if r["role"] == "user" else r["text"] or ""
    return list(turns.values())


def _fingerprint(rows: list[dict]) -> str:
    h = hashlib.sha256()
    for t in rows:
        h.update(f"{t['seq']}\0{t['user']}\0{t['assistant']}\0".encode("utf-8", "replace"))
    return h.hexdigest()[:32]


def stored(conversation_id: str) -> dict | None:
    row = db.connect().execute(
        "SELECT first_seq, through_seq, text, fingerprint, turns, created_at FROM conversation_summaries"
        " WHERE conversation_id = ?", (conversation_id,)).fetchone()
    return dict(row) if row else None


def forget(conversation_id: str) -> None:
    conn = db.connect()
    conn.execute("DELETE FROM conversation_summaries WHERE conversation_id = ?", (conversation_id,))
    conn.commit()


def usable(conversation_id: str) -> dict | None:
    """The summary, if it still matches the turns it covers; else None (and
    a stale one is removed)."""
    if ephemeral.is_incognito(conversation_id):
        return None
    s = stored(conversation_id)
    if s is None:
        return None
    covered = _turn_rows(conversation_id, s["through_seq"])
    if _fingerprint(covered) != s["fingerprint"]:
        log.info("summary of %s no longer matches its turns; dropped", conversation_id)
        forget(conversation_id)
        return None
    return {**s, "written": days.span(covered[0]["at"], covered[-1]["at"])} if covered else s


def due(tokens: int, budget: int, dropped: int, room: int | None = None) -> bool:
    """`room`: what the instructions, tools and notes left of the window for the talk itself."""
    at = _tune_at()
    if at <= 0 or budget <= 0:
        return False
    if room is not None:
        return room >= ROOM_LEAST and (dropped > 0 or tokens - (budget - room) >= at * room)
    return dropped > 0 or tokens >= at * budget


def _render(t: dict, when: str = "") -> str:
    return f"{when and when + chr(10)}[Turn {t['seq']}]\nPerson: {t['user'].strip()}\nAssistant: {t['assistant'].strip()}"


def _shorter(t: dict) -> dict:
    user, reply = t["user"], t["assistant"]
    return {**t, "user": user if len(user) <= 1_500 else user[:900] + "\n[…]\n" + user[-500:], "assistant": reply if len(reply) <= 400 else reply[:300] + " […]"}


def left_out(missing: "list[int]", summarised: bool, looks: bool) -> str:
    """What the model is told of the turns it isn't sent. `missing`: those no summary has either."""
    if not missing and not looks:
        return ""
    where = "look for it with recall_conversation" if looks else "say that you can't see that part any more"
    if not missing:
        return "(When the exact words, a number or a name from then matter and aren't above, " + where + ".)"
    which = f"Message {missing[0]} of this conversation" if len(missing) == 1 else f"Messages {missing[0]} to {missing[-1]} of this conversation"
    return (f"({which} no longer fit{'s' if len(missing) == 1 else ''} and {'is' if len(missing) == 1 else 'are'} not shown"
            + (", nor in the summary: what it says may have changed since. " if summarised else ". ")
            + f"Don't guess what was said there, and never say that something wasn't said: {where}.)")


def _length(budget: int, room: int | None = None) -> int:
    least = SUMMARY_LEAST if room is None else min(SUMMARY_LEAST, max(150, room // 3))
    return max(least, min(int(budget * SUMMARY_SHARE), SUMMARY_MOST))


def _cut(text: str, chars: int) -> str:
    """No longer than `chars`, ending where a line or a sentence does."""
    if len(text) <= chars:
        return text
    text = text[:chars]
    end = max(text.rfind("\n"), text.rfind(". ") + 1)
    return text[:end].rstrip() if end > chars // 2 else text


# What a model gives back in place of a summary. "I'm sorry, but I can't help with that", of a chat on somebody's worst
# night, would have stood for all that was said in it.
_REFUSES = re.compile(r"\W*(?:i(?:['’]m| am) (?:so |very |really )?(?:sorry|unable|not able)|(?:i['’]m )?sorry\b|unfortunately,? i|as an? (?:ai|language model)|i (?:can(?:['’]t|not)|won['’]t|must decline))", re.I)


def _is_none(text: str) -> bool:
    """A refusal, or the chat itself handed back."""
    return len(text) < 500 and _REFUSES.match(text) is not None or text.count("[Turn ") > 2


def _once(text: str) -> str:
    """Without what is said a second time: a small model can go round in circles until it is stopped."""
    pieces = re.split(r"(?<=[.!?])(\s+)|(\n+)", text)
    pieces = [p for p in pieces if p is not None]
    seen, out, again = set(), [], 0
    for p in pieces:
        key = " ".join(p.lower().split())
        if len(key) > 25 and key in seen:
            again += 1
            continue
        seen.add(key)
        out.append(p)
    return re.sub(r"[ \t]{2,}", " ", "".join(out)).strip() if again > 2 else text


def _marks(text: str) -> "set[str]":
    """The names and numbers in it."""
    return set(re.findall(r"(?<![.!?:] )(?<!^)\b[A-Z][^\W\d_]{2,}|\d[\d.,:/-]*\d", text))


def _with_the_rest(text: str, before: str, most: int) -> str:
    """Asked to fold the new part into the summary, a small model may write the new part only, and with it all that was
    said before would be gone. Then it goes below what there was, whose end, the least important, makes room for it."""
    had = _marks(before)
    if not (len(had) >= 6 and len(had - _marks(text)) > 0.6 * len(had) or len(before) > 700 and len(text) < 0.35 * len(before)):
        return text
    return f"{_cut(before, max(most // 3, most - len(text) - 1)).rstrip()}\n{text}"


def _most(room: int | None) -> int:
    """The tokens a summary may take of the room the talk has: half, so the last things said fit beside it."""
    return SUMMARY_MOST if room is None else room // 2


def fitting(summary: dict, room: int, last: int = 0) -> str:
    """The summary as it is sent, "" when there is no room worth it. Cut, not left out, when the room is less than
    when it was written: one of 1,369 tokens was written after every reply for a room of 2,150, and none ever
    sent (2026-12-23). What matters least is at its end. `last`: the tokens the last exchange needs, which comes first."""
    from .service import estimate_tokens
    # Not "turns 1 to 24": that reads as somebody turning 24, and the Privacy Mirror hid the days beside it as birth dates.
    head = (f"Earlier in this conversation (messages {summary['first_seq']} to {summary['through_seq']}, "
            + (f"{summary['written']}, " if summary.get("written") else "")
            + "summarised because they no longer fit; the person's own words are not shown):\n")
    most, text = _most(room), summary["text"]
    most = min(most, room - last)
    if most < 200:
        return ""
    while text and (cost := estimate_tokens(head + text)) > most:
        text = _cut(text, min(len(text) - 1, len(text) * most // cost))
    return head + text if text else ""


def _give_it_a_rest(conversation_id: str) -> None:
    with _lock:
        n = _failed[conversation_id] = _failed.get(conversation_id, 0) + 1
        _rest[conversation_id] = min(2 ** n, MOST_REST)


def compact(conversation_id: str, budget: int, *, call: Callable | None = None,
            model_profile: str | None = None, room: int | None = None) -> dict | None:
    """Fold the turns that have stopped fitting into the summary. Returns
    what was stored, or None when there was nothing to do or the model failed
    (then nothing changes).

    `room`: what of `budget` the talk itself has. Half the window stays whole, it was, and on 16k tokens the
    instructions and tools take more than the other half: 29 turns of 73 were left out of the prompt, and none was
    in a summary, since all of them were thought to fit (2026-12-23)."""
    from .service import estimate_tokens

    if ephemeral.is_incognito(conversation_id) or budget <= 0:
        return None
    rows = _turn_rows(conversation_id)
    # The newest turns that fit in KEEP_SHARE of the window stay whole.
    length = _length(budget, room)
    whole = KEEP_SHARE * (budget if room is None else max(0, min(room, budget) - length))
    keep, spent = 0, 0
    for t in reversed(rows):
        cost = estimate_tokens(t["user"]) + estimate_tokens(t["assistant"])
        if keep >= MIN_KEEP_TURNS and spent + cost > whole:
            break
        keep += 1
        spent += cost
    older = rows[:len(rows) - keep]
    if not older:
        return None
    prev = usable(conversation_id)
    if prev:
        older = [t for t in older if t["seq"] > prev["through_seq"]]
        if not older:
            return None
    prev_text = prev["text"] if prev else ""
    # Read as many of them as fit; the rest are taken next time.
    allowance = int(READ_SHARE * budget) - estimate_tokens(SYSTEM) - estimate_tokens(prev_text)
    # Far behind (a chat moved to a small model, a supplier that hung): the person's words, and of each reply the
    # beginning. Five calls had read 48 of 300 turns, and the date in the summary was the one from before it changed.
    behind = sum(estimate_tokens(t["user"]) + estimate_tokens(t["assistant"]) for t in older) > 2 * allowance
    chunk: list[str] = []
    through = None
    begins = {older[i]["seq"] for i in days.sittings([t.get("at") or 0 for t in older]) if older[i].get("at")}
    for t in older:
        piece = _render(_shorter(t) if behind else t, days.mark(t["at"]) if t["seq"] in begins else "")
        cost = estimate_tokens(piece)
        if chunk and cost > allowance:
            break
        if not chunk and cost > allowance:
            # One turn bigger than a call can read: its start and end.
            half = max(200, int(allowance * 3.5 / 2))
            piece = piece[:half] + "\n[…]\n" + piece[-half:]
            cost = estimate_tokens(piece)
        chunk.append(piece)
        allowance -= cost
        through = t["seq"]
    if through is None:
        return None
    asked = ((f"The summary so far:\n{prev_text}\n\n" if prev_text else "")
             + "The part of the conversation to fold in:\n\n" + "\n\n".join(chunk)
             + f"\n\nThe whole summary, the earlier part included, in at most {min(length, _most(room)) * 6 // 10} words.")
    if call is None:
        # The chat's own model, by its own route, and `budget` is that model's
        # window. The active model wrote every summary before: a local chat's
        # turns went to the cloud when a cloud model was active, and a chat on
        # a large window could overflow a small active model, leaving no summary.
        from functools import partial

        from ..models import oneshot
        call = partial(oneshot.complete_json_for, model_profile)
    from ..models import gateway
    try:
        with gateway.without_thinking():
            result = call([{"role": "system", "content": SYSTEM}, {"role": "user", "content": asked}],
                          SCHEMA, max_tokens=length, timeout_s=120.0, background=True)
    except Exception:
        log.warning("summarising %s did not finish", conversation_id, exc_info=True)
        _give_it_a_rest(conversation_id)
        return None
    if getattr(result, "unanswered", None) == "later":
        return None                                 # it gave way to a reply, after which this is asked again
    data = getattr(result, "data", None)
    text = _once(str(data.get("summary") or "").strip()) if isinstance(data, dict) else ""
    if not text or _is_none(text):
        log.info("summarising %s gave nothing: %s", conversation_id, getattr(result, "error", None))
        _give_it_a_rest(conversation_id)
        return None
    _failed.pop(conversation_id, None)
    text = _cut(_with_the_rest(text, prev_text, length * 20 // 3), length * 20 // 3)
    # The fingerprint of the turns as they were read. Rewound, edited or
    # deleted while the model was writing: what it read is gone, so nothing
    # is stored (the next reply tries again).
    covered = [t for t in rows if t["seq"] <= through]
    if _fingerprint(_turn_rows(conversation_id, through)) != _fingerprint(covered):
        log.info("turns of %s changed while summarising; not stored", conversation_id)
        return None
    if prev and stored(conversation_id) != {k: v for k, v in prev.items() if k != "written"}:
        return None
    first = covered[0]["seq"] if covered else through
    row = {"first_seq": first, "through_seq": through, "text": text,
           "fingerprint": _fingerprint(covered), "turns": len(covered), "created_at": int(time.time() * 1000)}
    conn = db.connect()
    try:
        conn.execute(
            "INSERT INTO conversation_summaries (conversation_id, first_seq, through_seq, text, fingerprint, turns, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(conversation_id) DO UPDATE SET first_seq = excluded.first_seq,"
            " through_seq = excluded.through_seq, text = excluded.text, fingerprint = excluded.fingerprint,"
            " turns = excluded.turns, created_at = excluded.created_at",
            (conversation_id, first, through, text, row["fingerprint"], row["turns"], row["created_at"]))
        conn.commit()
    except Exception:  # the conversation was deleted meanwhile (foreign key)
        log.info("summary of %s not stored: the conversation is gone", conversation_id)
        return None
    try:
        from ..kernel.events import bus
        bus.emit("context.compacted", {"through_seq": through, "turns": len(covered)}, conversation_id=conversation_id)
    except Exception:
        pass
    return row


def schedule(conversation_id: str, tokens: int, budget: int, dropped: int, *, incognito: bool,
             call: Callable | None = None, wait: bool = False, model_profile: str | None = None,
             room: int | None = None) -> bool:
    """After a reply: start a summary on a background thread when one is due.
    At most one at a time per conversation. Returns whether it started."""
    if incognito or ephemeral.is_incognito(conversation_id) or not due(tokens, budget, dropped, room):
        return False
    with _lock:
        if conversation_id in _running:
            return False
        if _rest.get(conversation_id, 0) > 0:
            _rest[conversation_id] -= 1
            return False
        _running.add(conversation_id)

    def run() -> None:
        try:
            # One call reads what fits in it. Behind by more (a small window, a failed call), it goes on until
            # it has caught up, or what was left out of the prompt is in no summary either.
            for _ in range(CATCH_UP):
                if compact(conversation_id, budget, call=call, model_profile=model_profile, room=room) is None:
                    break
        finally:
            with _lock:
                _running.discard(conversation_id)

    th = threading.Thread(target=run, name="primnox2-compact", daemon=True)
    th.start()
    if wait:
        th.join()
    return True
