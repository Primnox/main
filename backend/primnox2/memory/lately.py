"""What is going on with the person lately: kept for some weeks, then gone.

Memory keeps what lasts ("Lives in Pune"). What people come back to isn't that: an exam on Thursday, an
answer from an interview they wait for, a break-up. Somebody talked about hers for 64 messages; nothing of
it was a lasting fact, so nothing was kept, and the next evening "bad evening again. it's 9" was met like
the first word of a stranger, who couldn't know that nine is when he used to call (2026-12-23).

So when a chat has gone quiet, the chat's own model writes down at most three short lines of what a friend
would remember the next day. They go to the prompts of later chats, never to the one they came from, and
fade by themselves: three days after the day a thing happens, or a month after it was last talked about.

What keeps it decent:
  * Only the person's own words about their own life; not tasks, jokes, fiction, what-ifs or guesses.
  * The same things memory never keeps are never kept here, nor health, religion, politics and the like
    unless that is switched on. Checked here, after the model, not only asked of it.
  * "Don't save this" in a chat: nothing of that chat is kept.
  * Deleting the chat deletes its lines. Nothing from incognito, with memory off or paused, or from Code.
  * All of it is on the Memory screen, with a cross beside each line.
  * A chat with no word of a life in it isn't read at all, which is most of them.

One thing said in passing must not fade: what can hurt them. "I nearly died from penicillin as a kid", in the
middle of a story about a bad day, was kept in one try and missed in the next, and "can I take amoxicillin?"
was then answered "if it was prescribed". Reading the chat afterwards, it is asked for by name and goes to memory.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from datetime import date, datetime, timedelta

from ..ids import new_id
from ..storage import db
from . import kept_out
from .right_year import right_day, right_year
from . import directives, never_save

log = logging.getLogger(__name__)

QUIET_S = 90.0                  # after the last reply: the chat is over, or they went to make tea
PER_CHAT, MOST = 3, 12          # lines of one chat, and in all
LONGEST = 220
AFTER_DAYS, FADES_DAYS = 3, 30  # after the day it happens; after it was last talked about
FAR_DAYS = 400                  # an exam further off than this is a lasting fact, or a mistake
READ_CHARS = 20_000             # of one chat, the newest of it. At 9,000 a break-up of 64 messages lost his name, said first
LOOK_BACK_DAYS, LOOK_BACK_CHATS = 3, 4      # chats left unread when Primnox was closed

SYSTEM = """You keep a few private notes on what is going on in one person's life right now, the way a close friend would remember it the next day. You get the notes so far and what was said in one chat.

Reply with JSON only:
{"notes": [{"replaces": "n1" or null, "text": "...", "when": "YYYY-MM-DD" or null, "tender": true or false}], "over": ["n2"], "safety": ["..."]}

What counts: something THE PERSON said about their own life that will still matter in the coming days or weeks. Something coming up (with its date), something they are going through, something they are waiting for, a plan or decision of theirs. Usually there is nothing: then "notes" is []. Never more than 3; put what belongs together in one note.
What never counts: questions they asked, work they had you do, facts about the world, opinions, small talk, jokes, fiction, what-ifs, quotes and pasted text, somebody else's life unless it touches theirs, and anything the assistant said or guessed.
Never write down: health conditions or treatment, thoughts of harming themselves, religion, politics, sexuality, crimes, immigration status, passwords, or any number of a card, account or document. If they asked for something not to be kept, leave it out.

text: one or two plain sentences, 200 characters at most, in English, without a subject ("Broke up with Tom on 3 May after two years. Evenings are worst: he always called at ten."), never "the person" or "the user": they read these notes themselves. Use names with who they are to the person ("sister Divya", "boss Anil"), never "him" or "her". Keep the days, and what they want from others ("doesn't want her father to know yet", "wants to be listened to, not advised"). When they took something back or changed it, write only how it is now.
when: the day it happens, for something with a day. Work it out from the date of the chat. Otherwise null.
tender: true when it hurts.
replaces: the note this one is the newer version of. over: notes that this chat shows to be finished or no longer true.
safety: only allergies and bad reactions to a food or a medicine that THE PERSON has themselves, however they said it, also in passing, as a joke or from long ago ("nearly died from penicillin when I was five"). One sentence each: "Is allergic to penicillin: nearly died of it as a child." Almost always []."""
SCHEMA = {"type": "object", "properties": {
    "notes": {"type": "array", "items": {"type": "object", "properties": {
        "replaces": {"type": ["string", "null"]}, "text": {"type": "string"}, "when": {"type": ["string", "null"]}, "tender": {"type": "boolean"}},
        "required": ["text", "when", "tender"]}},
    "over": {"type": "array", "items": {"type": "string"}}, "safety": {"type": "array", "items": {"type": "string"}}}, "required": ["notes"]}

# A word of a life in it: people, things that happen to people, how they are. Without one the chat isn't read.
_LIFE = re.compile(
    r"\b(?:mom|mum|mother|dad|father|papa|amma|nanna|parents?|brother|sister|son|daughter|kids?|baby|wife|husband|partner|girlfriend|boyfriend|fianc[eé]e?|cousin|uncle|aunt(?:ie|y)?|"
    r"grand\w+|friends?|roommate|neighbou?r|boss|manager|teacher|professor|bhai|didi|akka|anna|tammudu|chelli|behen|beta|"
    r"exams?|(?:driving|school|maths?|physics|chemistry|biology|unit) test|results? (?:is|are|come|came|tomorrow|today|on)|interview|(?:my|new|first|a) job|office|college|school|presentation|promotion|salary|rent|loan|"
    r"mov(?:e|ed|ing) (?:to|out|in|house)|shift(?:ed|ing) (?:to|house)|house|flat|"
    r"wedding|marriage|engagement|married|birthday|b-?day|turn(?:ing|ed|s)? \d{1,3}|anniversary|party|festival|diwali|christmas|holidays?|trip|travel(?:l?ing)?|flight|vacation|visa|marathon|gym|"
    r"broke up|break-?up|we split|divorce|dating|love|missing|fight|fought|argument|alone|lonely|"
    r"sad|cry\w*|numb|tired|sleep\w*|stress\w*|worried|anxious|nervous|scared|afraid|excited|happy|angry|upset|hurt|bored|ashamed|proud|feel\w*|"
    r"sick|fever|doctor|hospital|surgery|appointment|died|passed away|funeral|dog|cat|puppy|accident|"
    r"allerg\w+|anaphyla\w+|epi-?pen|penicillin|reaction to|swell(?:s|ed|ing) up|can'?t (?:eat|have|take))\b"
    r"|\U0001F382|परीक्षा|शादी|नौकरी|दोस्त|माँ|पापा|పెళ్లి|పరీక్ష|ఉద్యోగం|అమ్మ|నాన్న|స్నేహి", re.I)
_FIRST = re.compile(r"\b(?:i|i'?m|i'?ve|i'?ll|im|ive|my|me|we|our|us|nenu|naa|naaku|maa|main|mera|meri|mere|mujhe|hum)\b|मैं|मेर|मुझे|నేను|నా|నాకు", re.I)
# Then nothing of the chat is written down. "Forget what i said" takes back more than that chat's place in a search.
DONT_KEEP = re.compile(kept_out._ASKED.pattern + r"|\bforget (?:i|that i|what i) (?:said|told|just)\b", re.I)


def off() -> bool:
    from ..settings import tunables
    from . import service
    return service.is_paused() or not tunables.get("memory.lately")


# ── reading a chat ───────────────────────────────────────────────────────────
def _day(ms: int) -> date:
    return datetime.fromtimestamp(ms / 1000).date()


def _nice(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def _said(conversation_id: str, after: int) -> "tuple[list[dict], int]":
    """What was said since that turn, oldest first, and the last turn there is. The person's own words also where
    the reply to them failed or was stopped: "my exam is next Thursday" was lost with a reply that never came."""
    rows = [dict(r) for r in db.connect().execute(
        "SELECT t.seq_in_conversation AS seq, m.role, m.text, m.created_at FROM turns t JOIN messages m ON m.turn_id = t.id"
        " WHERE t.conversation_id = ? AND t.seq_in_conversation > ? AND m.role IN ('user','assistant')"
        " AND (t.status = 'completed' OR m.role = 'user' AND t.status IN ('failed','cancelled'))"
        " ORDER BY t.seq_in_conversation, CASE m.role WHEN 'user' THEN 0 ELSE 1 END", (conversation_id, after))]
    last = max((r["seq"] for r in rows), default=after)
    # Tried again, the same words stand there twice.
    return [r for n, r in enumerate(rows) if r["role"] != "user" or all(r["text"] != b["text"] for b in rows[max(0, n - 2):n])], last


def _through(conversation_id: str) -> int:
    row = db.connect().execute("SELECT through_seq FROM memory_lately_read WHERE conversation_id = ?", (conversation_id,)).fetchone()
    return row["through_seq"] if row else 0


def _is_theirs(conversation_id: str) -> bool:
    """A chat that may be read: theirs, kept, and not work in a project folder."""
    from ..chat import turns
    if turns.memory_is_off(conversation_id):
        return False
    try:
        from ..coding import sessions
        return sessions.folder_for(conversation_id) is None
    except Exception:                               # noqa: BLE001 - in doubt it isn't read
        return False


# "Flight to Delhi tonight at 9, so excited" has no "I" in it, and is as much theirs.
_SOON = re.compile(r"\b(?:tonight|tomorrow|today|yesterday|(?:next|this|on) (?:week|weekend|month|mon\w*|tue\w*|wed\w*|thu\w*|fri\w*|sat\w*|sun\w*|morning|evening)|repu|ivala|kal|aaj)\b|కల|రేపు|ఈరోజు|आज|कल", re.I)


def _worth_it(rows: "list[dict]") -> bool:
    mine = [r["text"] or "" for r in rows if r["role"] == "user"]
    return any(len(t) <= 4_000 and _LIFE.search(t) and (_FIRST.search(t) or _SOON.search(t) and "?" not in t) for t in mine)


def _script(rows: "list[dict]") -> str:
    """The chat for the model: their words whole, the answers cut short, and the newest of it when it is long."""
    lines, last = [], None
    for r in rows:
        text, limit = " ".join((r["text"] or "").split()), 1_200 if r["role"] == "user" else 160
        if (day := _day(r["created_at"])) != last:
            lines.append(f"--- {_nice(day)} {day.year} ---")
            last = day
        lines.append(("PERSON: " if r["role"] == "user" else "ASSISTANT: ") + text[:limit] + (" …" if len(text) > limit else ""))
    size = 0
    for i in range(len(lines) - 1, -1, -1):
        size += len(lines[i]) + 1
        if size > READ_CHARS:
            return "(the beginning is left out)\n" + "\n".join(lines[i + 1:])
    return "\n".join(lines)


def rows(now_ms: "int | None" = None) -> "list[dict]":
    """The lines that still hold, the newest first."""
    now = now_ms or int(time.time() * 1000)
    return [dict(r) for r in db.connect().execute(
        "SELECT id, text, when_day, tender, said_ms, until_ms, conversation_id FROM memory_lately WHERE until_ms > ? ORDER BY said_ms DESC, id DESC LIMIT ?", (now, MOST))]


def _until(when: "date | None", said: date) -> int:
    """An exam is over some days after it. What had happened already when it was told of, a break-up yesterday, is
    not: that goes on. It was gone after three days too (2026-12-23)."""
    last = when + timedelta(days=AFTER_DAYS) if when and when >= said else said + timedelta(days=FADES_DAYS)
    return int(datetime(last.year, last.month, last.day, 23, 59).timestamp() * 1000)


def _vetted(note: object, said: date) -> "dict | None":
    """One line of the model's, if it may be kept."""
    from ..settings import tunables
    if not isinstance(note, dict) or not isinstance(note.get("text"), str):
        return None
    text = " ".join(note["text"].split())
    if not 8 <= len(text) <= LONGEST or never_save.reason(text) or directives.is_directive(text):
        return None
    if not tunables.get("memory.sensitive") and (never_save.sensitive_topic(text) or _HEALTH.search(text)):
        return None
    try:
        when = date.fromisoformat(str(note.get("when") or "")[:10])
    except ValueError:
        when = None
    when, text = right_day(when, said), right_year(text, said)
    if when is not None and not said - timedelta(days=AFTER_DAYS) <= when <= said + timedelta(days=FAR_DAYS):
        when = None
    return {"text": text, "when": when, "tender": bool(note.get("tender")), "replaces": str(note.get("replaces") or "")}


# Wider than memory's own list, which looks for "diagnosed with": this is written by a model from a whole chat.
_HEALTH = re.compile(r"\b(?:suicid\w*|self[- ]harm\w*|kill(?:ing)? (?:him|her|them)self|end(?:ing)? (?:it all|(?:his|her|their) life)|chemo\w*|cancer|tumou?r|hiv|abortion|miscarr\w+|pregnan\w+|depress\w+|anxiety|bipolar|"
                     r"adhd|autis\w+|ocd|ptsd|therap(?:y|ist)|psychiatr\w+|medication|antidepressants?|rehab|addict\w*|alcoholi\w+|diabet\w+|epilep\w+)\b", re.I)


def _known_for_good(text: str) -> bool:
    """Memory has it already, as what lasts: "Goes to the gym on Tuesdays and Fridays"."""
    from . import service
    mine = service._stems(text, drop_stop=True)
    return any(len(mine & service._row_stems(m["text"])) >= max(3, 0.7 * len(mine)) for m in service.live(limit=1_000) if not m.get("superseded_by"))


def _keep_safe(facts: object, conversation_id: str) -> None:
    """An allergy or a bad reaction of theirs, to memory, where the ones already there are not said twice."""
    from . import service
    for fact in (facts if isinstance(facts, list) else [])[:3]:
        try:
            if isinstance(fact, str) and service._is_safety_fact(fact):
                service.remember(fact, provenance=service.INFERRED, conversation_id=conversation_id)
        except ValueError:                          # refused: too long, a directive, paused
            log.info("a safety fact was not kept")


def read(conversation_id: str, *, call=None) -> int:
    """Read what is new in a chat and keep what is going on. Returns how many lines it left. Never raises."""
    try:
        if off() or not _is_theirs(conversation_id):
            return 0
        after = _through(conversation_id)
        said, last = _said(conversation_id, after)
        if last == after:
            return 0
        if any(DONT_KEEP.search(r["text"] or "") for r in said if r["role"] == "user"):
            with db.tx() as c:                      # also what was kept of it before they said so
                c.execute("DELETE FROM memory_lately WHERE conversation_id = ?", (conversation_id,))
                c.execute("INSERT INTO memory_lately_read VALUES (?, ?) ON CONFLICT(conversation_id) DO UPDATE SET through_seq = excluded.through_seq",
                          (conversation_id, 1 << 60))
            return 0
        kept: "list[dict]" = []
        have = rows()
        names = {f"n{i + 1}": r for i, r in enumerate(have)}
        over: "set[str]" = set()
        if _worth_it(said):
            if call is None:
                from ..models import oneshot
                call = oneshot.for_conversation(conversation_id)
            day = _day(said[-1]["created_at"])
            notes = "\n".join(f"{n} [{_nice(_day(r['said_ms']))}] {r['text']}" for n, r in names.items()) or "(none)"
            result = call([{"role": "system", "content": SYSTEM},
                           {"role": "user", "content": f"Notes so far:\n{notes}\n\nThe chat, last written in on {_nice(day)} {day.year}:\n{_script(said)}"}],
                          SCHEMA, max_tokens=700, timeout_s=120.0)
            data = getattr(result, "data", None)
            if not isinstance(data, dict):
                return 0                            # tried again when the chat goes on
            kept = [n for n in (_vetted(n, day) for n in (data.get("notes") or [])[:PER_CHAT]) if n and not _known_for_good(n["text"])]
            over = {names[str(n)]["id"] for n in (data.get("over") or []) if str(n) in names}
            over |= {names[n["replaces"]]["id"] for n in kept if n["replaces"] in names}
            _keep_safe(data.get("safety"), conversation_id)
        at = said[-1]["created_at"]
        with db.tx() as c:
            if c.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone() is None:
                return 0                            # deleted while it was read
            c.executemany("DELETE FROM memory_lately WHERE id = ?", [(i,) for i in over])
            for n in kept:
                c.execute("INSERT INTO memory_lately (id, conversation_id, text, when_day, tender, said_ms, until_ms) VALUES (?,?,?,?,?,?,?)",
                          (new_id("ltl"), conversation_id, n["text"], n["when"].isoformat() if n["when"] else None, int(n["tender"]), at, _until(n["when"], _day(at))))
            c.execute("INSERT INTO memory_lately_read VALUES (?, ?) ON CONFLICT(conversation_id) DO UPDATE SET through_seq = excluded.through_seq", (conversation_id, last))
            # A chat's own lines stay few however long it goes on, and all of them together too.
            c.execute("DELETE FROM memory_lately WHERE until_ms <= ?", (int(time.time() * 1000),))
            c.execute("DELETE FROM memory_lately WHERE conversation_id = ? AND id NOT IN (SELECT id FROM memory_lately WHERE conversation_id = ? ORDER BY said_ms DESC, id DESC LIMIT ?)",
                      (conversation_id, conversation_id, PER_CHAT + 1))
            c.execute("DELETE FROM memory_lately WHERE id NOT IN (SELECT id FROM memory_lately ORDER BY said_ms DESC, id DESC LIMIT ?)", (MOST,))
        return len(kept)
    except Exception:                               # noqa: BLE001
        log.warning("reading what is going on in %s", conversation_id, exc_info=True)
        return 0


# ── when ─────────────────────────────────────────────────────────────────────
_lock = threading.Condition()
_due: "dict[str, float]" = {}
_worker: "threading.Thread | None" = None


def soon(conversation_id: str, incognito: bool = False) -> None:
    """A reply has ended. Read the chat once it has been quiet for a while; other chats waiting, now:
    whoever writes here has left them."""
    global _worker
    if incognito or off():
        return
    now = time.monotonic()
    with _lock:
        for other in _due:
            if other != conversation_id:
                _due[other] = min(_due[other], now)
        _due[conversation_id] = now + QUIET_S
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_work, name="primnox2-lately", daemon=True)
            _worker.start()
        _lock.notify_all()


def _work() -> None:
    from . import quiet
    while True:
        with _lock:
            while not _due or min(_due.values()) > time.monotonic():
                wait = min(_due.values()) - time.monotonic() if _due else 600.0
                if not _lock.wait(max(0.05, wait)) and not _due:
                    return                          # nothing for ten minutes: the thread ends, and `soon` makes another
            cid = min(_due, key=_due.get)
            del _due[cid]
        quiet.wait(time.monotonic())
        read(cid)


def catch_up() -> None:
    """Primnox has started: chats of the last days that ended with it, unread."""
    try:
        if off():
            return
        since = int((time.time() - LOOK_BACK_DAYS * 86_400) * 1000)
        found = [r["id"] for r in db.connect().execute(
            "SELECT c.id FROM conversations c JOIN turns t ON t.conversation_id = c.id LEFT JOIN memory_lately_read r ON r.conversation_id = c.id"
            " JOIN messages m ON m.turn_id = t.id WHERE m.created_at > ? AND t.status IN ('completed','failed','cancelled') GROUP BY c.id"
            " HAVING MAX(t.seq_in_conversation) > COALESCE(MAX(r.through_seq), 0) ORDER BY MAX(m.created_at) DESC LIMIT ?", (since, LOOK_BACK_CHATS))]
        for cid in found:
            soon(cid)
    except Exception:                               # noqa: BLE001
        log.warning("looking for chats that weren't read", exc_info=True)


# ── what comes of it ─────────────────────────────────────────────────────────
HEAD = ("Lately in this person's life, from their earlier chats with you. You remember it: answer as somebody who knows, and use it "
        "where it bears on what they say now, without saying where you have it from, unless they ask: then say plainly it was in an "
        "earlier chat. Don't open with it or list it. The ones marked tender only when they bring that up, and then you know it, "
        "so don't ask them to tell it again:")


def _ago(day: date, today: date) -> str:
    n = (today - day).days
    return "today" if n <= 0 else "yesterday" if n == 1 else f"{n} days ago" if n < 14 else f"{_nice(day)}"


def _coming(when: date, today: date) -> str:
    n = (when - today).days
    if n < 0:
        return f"it was {'yesterday' if n == -1 else f'{-n} days ago'}: how it went, you don't know yet"
    return "it is today" if n == 0 else "it is tomorrow" if n == 1 else f"in {n} days"


def prompt(conversation_id: str = "", said: str = "") -> str:
    """The lines for the model, but for those this very chat gave. Nothing for small talk that has had them today."""
    try:
        if off():
            return ""
        from . import mentions
        have = [r for r in rows() if r["conversation_id"] != conversation_id]
        if said and mentions.small_talk(said):
            have = [r for r in mentions.not_again(have) if not r["tender"]]
        if not have:
            return ""
        today, out = date.today(), []
        for r in have:
            when = date.fromisoformat(r["when_day"]) if r["when_day"] else None
            marks = [f"said {_ago(_day(r['said_ms']), today)}"] + ([_coming(when, today)] if when else []) + (["tender"] if r["tender"] else [])
            out.append(f"- {r['text']} ({'; '.join(marks)})")
        return HEAD + "\n" + "\n".join(out)
    except Exception:                               # noqa: BLE001
        log.exception("what is going on lately")
        return ""


def forget_about(names: "list[str]") -> None:
    """Somebody asked to forget these names (memory/kept_out.py)."""
    gone = [r["id"] for r in db.connect().execute("SELECT id, text FROM memory_lately") if any(re.search(rf"\b{re.escape(n)}\b", r["text"], re.I) for n in names)]
    if gone:
        with db.tx() as c:
            c.executemany("DELETE FROM memory_lately WHERE id = ?", [(i,) for i in gone])


def forget(line: "str | None" = None) -> bool:
    """One line, or all of them. What was read stays read: a forgotten line doesn't come back from the same words."""
    with db.tx() as c:
        cur = c.execute("DELETE FROM memory_lately" + ("" if line is None else " WHERE id = ?"), () if line is None else (line,))
        return cur.rowcount > 0
