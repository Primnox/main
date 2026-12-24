"""What the model is shown of the person's earlier chats when it looks for something in them.

It was one line a chat, and nearly always the opening one. "What table name did we end on yesterday?" found the
right chat of seventy messages and was answered "I can't find one": the message that said it was the sixth, and the
last word on it the sixty-eighth. "What did I ask you about yesterday?" looked for chats with the word "yesterday"
in them (both 2026-12-23).

So: the lines that say most of what was asked for, in the order they were said and with who said them, how the best
chat ended, and the day of each. A day in the question is a day, and by itself it lists what that day was about.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta

from ..storage import db
from . import told, words as W

CHATS = 8
LINES = (6, 3, 3)                   # of the best three chats; one of each of the others
WHOLE = (2400, 900, 900)            # characters: a chat no longer than this is shown as it is
WIDTH = 240
_MOST_WORDS = 6

_FILLER = frozenset("""the and for about what did chat chats our was that this with you say said before earlier tell told me my we us it is are were had have has from again talk talked talking discuss
discussed discussion conversation conversations ask asked find where when which who how they them their did does do on in of to at an some something anything thing things last end ended""".split())
_WORD = re.compile(r"[^\s\"'“”‘’«».,!?;:()\[\]{}…।/\\|<>*`~=+&%#@^-]+")
_NO_SPACES = re.compile(r"[\u0e00-\u0eff\u3040-\u30ff\u3400-\u9fff]")          # Thai, Lao, Japanese, Chinese: no spaces between words
_QUESTION = re.compile(r"\?|^(?:so |and |ok |wait )*(?:what|which|when|where|who|whose|how|why|did|do|does|is|are|was|were|can|could|should|remind)\b", re.I)
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_DAY = re.compile(r"\b(?:last night|tonight|this (?:morning|afternoon|evening)|today|yesterday|the other day|(?:(?:on|last|this) )?(?:%s)|(?:last|this) (?:week|weekend|month|year)|"
                  r"(?:\d+|an?|one|two|three|four|five|six|a few|a couple of) (?:day|week|month)s? ago|(?:back )?in (?:early |mid |late )?(?:january|february|march|april|may|june|july|august|september|october|november|december)|"
                  r"\d{4}-\d\d-\d\d)\b" % "|".join(_WEEKDAYS), re.I)


def _root(word: str) -> str:
    """ "tables" finds "table", "booked" finds "booking". Looked for inside words, so a shorter one finds more."""
    if word.isascii() and word.isalpha():
        for end in ("ing", "ed", "ies", "s"):
            if word.endswith(end) and not word.endswith("ss") and len(word) - len(end) >= 4:
                return word[:-len(end)]
    return word


def wanted(query: str) -> "list[str]":
    out: list[str] = []
    for w in _WORD.findall((query or "").lower()):
        if _NO_SPACES.search(w) and len(w) > 3:
            pieces = [w[i:i + 2] for i in range(0, len(w) - 1, 2)]
        else:
            pieces = [_root(w)] if w not in _FILLER and (len(w) > 2 or not w.isascii() or w.isdigit()) else []
        out += [p for p in pieces if p not in out]
    return out[:_MOST_WORDS]


def day_in(query: str, today: "date | None" = None) -> "tuple[tuple[int, int] | None, str]":
    """((from, to) in milliseconds, the rest of the question). None when it names no day that has been."""
    from ..memory import when
    today = today or date.today()
    m = _DAY.search(query or "")
    if not m or re.search(r"\b(?:next|coming|by|until|till|before|after)\s*$", query[:m.start()], re.I):
        return None, query or ""
    said = " ".join(m.group(0).lower().split())
    rest = (query[:m.start()] + " " + query[m.end():]).strip()
    named = next((n for n, d in enumerate(_WEEKDAYS) if said.endswith(d)), None)
    if said == "last night":
        first = datetime.combine(today - timedelta(days=1), datetime.min.time()).replace(hour=17)
        return (_ms(first), _ms(first + timedelta(hours=12))), rest
    if said == "the other day":
        first, last = today - timedelta(days=7), today - timedelta(days=1)
    elif named is not None:
        back = (today.weekday() - named) % 7
        first = last = today - timedelta(days=back or (7 if said.startswith("last") else 0))
    elif said in ("today", "tonight") or said.startswith("this ") and said.split()[1] in ("morning", "afternoon", "evening"):
        first = last = today
    elif said.endswith("weekend"):
        saturday = today - timedelta(days=(today.weekday() - 5) % 7 + (7 if said.startswith("last") and today.weekday() >= 5 else 0))
        first, last = saturday, saturday + timedelta(days=1)
    else:
        span = when.resolve(said, today, bare=True)
        if span is None or span.start > today:
            return None, query
        first, last = span.start, min(span.end, today)
    start = datetime.combine(first, datetime.min.time())
    return (_ms(start), _ms(datetime.combine(last, datetime.min.time()) + timedelta(days=1))), rest


def _ms(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def day_name(ms: int, today: "date | None" = None) -> str:
    day, today = datetime.fromtimestamp(ms / 1000).date(), today or date.today()
    n = (today - day).days
    return "today" if n <= 0 else "yesterday" if n == 1 else f"{day:%A} {day.day} {day:%B}" + (f" {day.year}" if day.year != today.year else "")


def _chats(look: "list[str]", scope: "str | None", here: "str | None", span: "tuple[int, int] | None") -> "list[dict]":
    """Every chat with any of the words, the one with the most and the rarest of them first, then the newest. How
    often counts a little: else the chat about it came after the one that had only asked where it was."""
    conn = db.connect()
    has = [("MIN", "m.created_at"), ("MAX", "m.created_at"), *(("SUM", W.says("m.text", w)) for w in look)]
    said = {r[0]: r for r in map(tuple, conn.execute(
        told.by_chat(has, "m.created_at >= ? AND m.created_at < ?" if span else ""), [*map(W.like, look), *(span or ())] * 2))}
    out = []
    for r in conn.execute("SELECT id, title, folder_id, updated_at FROM conversations"):
        if r["id"] == here or r["folder_id"] != scope or (span and r["id"] not in said):
            continue
        row, title = said.get(r["id"]), (r["title"] or "").lower()
        hit = {n: 1 + math.log(max(1, row[3 + n] if row else 0)) / 2 for n, w in enumerate(look) if (row and row[3 + n]) or w in title}
        if hit or not look:
            out.append({"id": r["id"], "title": r["title"] or "Untitled", "at": row[2] if row else r["updated_at"], "hit": hit})
    each = [sum(n in c["hit"] for c in out) for n in range(len(look))]
    return sorted(out, key=lambda c: (-sum(math.log(1 + (len(out) + 1) / each[n]) * much for n, much in c["hit"].items()), -c["at"]))


def _lines(chat: dict, look: "list[str]", most: int, span: "tuple[int, int] | None", hidden, whole: int = 0) -> "tuple[list[tuple], list[tuple]]":
    """((number, role, piece) that say most of it, how the chat ended), both in the order said."""
    rows = [(n, r["role"], " ".join((r["text"] or "").split()), r["created_at"], r["turn_id"]) for n, r in enumerate(db.connect().execute(
        told.in_chat(), (chat["id"],) * 2))]
    return _pick([r for r in rows if r[2] and (span is None or span[0] <= r[3] < span[1])], look, most, hidden, whole)


def _pick(rows: "list[tuple]", look: "list[str]", most: int, hidden, whole: int = 0) -> "tuple[list[tuple], list[tuple]]":
    # "Who knows about the job?": the line with the job in it says mom doesn't, and the next one that dad does.
    if sum(min(len(r[2]), 2 * WIDTH) for r in rows) <= whole:
        # Without a line that may not be brought up goes what was replied to it, which can say as much without the name.
        gone = {r[4] for r in rows if hidden(r[2])}
        left = [r for r in rows if r[4] not in gone]
        return ([(n, role, _cut(t, 2 * WIDTH)) for n, role, t, *_ in left] if not look or any(w in r[2].lower() for w in look for r in left) else []), []
    low = [r[2].lower() for r in rows]
    weight = {w: math.log(1 + len(rows) / n) for w in look if (n := sum(w in t for t in low))}
    usual = sum(map(len, low)) / max(1, len(low))
    scored = []
    for i, t in enumerate(low):
        there = [w for w in weight if w in t]
        if there:
            # A page of code has every word in it somewhere; "table is called pay_events" is what was looked for. And
            # what was said later is what holds now, so of two that say as much it is the later one.
            scored.append((sum(weight[w] for w in there) / (0.6 + 0.4 * len(t) / usual) * (1 + 0.3 * i / len(rows)), i, max(there, key=lambda w: weight[w])))
    best: dict[int, tuple] = {}
    for _, i, w in sorted(scored, reverse=True):
        piece = _around(rows[i][2], [x for x in weight if x in low[i]], w)
        if len(best) >= most:
            break
        if hidden(piece) or any(piece == b[2] for b in best.values()):
            continue
        best[i] = (rows[i][0], rows[i][1], piece)
        # "what's the table called now" says nothing without the reply to it, which hasn't the words.
        if rows[i][1] == "user" and _QUESTION.search(rows[i][2]) and i + 1 < len(rows) and rows[i + 1][1] == "assistant" and not hidden(rows[i + 1][2][:WIDTH]):
            best.setdefault(i + 1, (rows[i + 1][0], "assistant", _cut(rows[i + 1][2], WIDTH)))
    if not look:
        mine = [(n, role, _cut(t, WIDTH)) for n, role, t, *_ in rows if role == "user" and not hidden(t[:WIDTH])]
        best = {m[0]: m for m in (mine[round(k * (len(mine) - 1) / max(1, most - 1))] for k in range(most) if mine)}
    end = [(n, role, _cut(t, WIDTH)) for n, role, t, *_ in rows[-2:] if not any(n == b[0] for b in best.values()) and not hidden(t[:WIDTH])]
    return sorted(best.values()), end


def _cut(text: str, width: int) -> str:
    return text if len(text) <= width else text[:width].rsplit(" ", 1)[0] + "…"


def _around(text: str, there: "list[str]", needle: str) -> str:
    """The stretch of `text` with the most of the words in it."""
    low = text.lower()
    starts = [m.start() for w in there for m in re.finditer(re.escape(w), low)][:200] or [max(0, low.find(needle))]
    at = max(starts, key=lambda s: (len({w for w in there if w in low[s:s + WIDTH - 60]}), -s))
    start = max(0, at - 60)
    if start:
        start = max(low.find(" ", start, at) + 1, 0) or start
    piece = text[start:start + WIDTH]
    if start + WIDTH < len(text):
        piece = piece.rsplit(" ", 1)[0] + "…"
    return ("…" if start else "") + piece


def in_this_chat(conversation_id: str, query: str, before: "int | None" = None, today: "date | None" = None, most: int = 8) -> str:
    """The lines about it from this very chat, "" when there are none. `before`: the first turn the model still sees.
    A summary keeps what matters and the words are still here: asked for the booking code the model said that none
    had come up, since only the names and topics of a chat were looked through (2026-12-24)."""
    from ..context.service import _history_rows
    from ..memory import kept_out
    span, rest = day_in(query, today)
    terms = wanted(rest)
    if not terms and span is None:
        return ""
    # In the chat itself nothing is forgotten: a fact taken out of memory still stands above, or in the summary. Only
    # what is never to be mentioned isn't found, unless they name it themselves.
    hushed = kept_out.silenced(query)
    rows = [(n, r["role"], " ".join((r["text"] or "").split()), r.get("at") or 0, r["seq_in_conversation"])
            for n, r in enumerate(reversed(_history_rows(conversation_id, 1_000_000)))]
    # Within a turn they come the reply first, newest first: turned round, the message comes before it.
    rows = [r for r in rows if r[2] and (before is None or r[4] < before) and (span is None or span[0] <= r[3] < span[1])]
    lines, _ = _pick(rows, terms, most, lambda text: kept_out.about(text, hushed), 0)
    days, out, day = {r[0]: day_name(r[3], today) for r in rows}, [], ""
    for n, role, piece in lines:
        out.append(f"- {'The user' if role == 'user' else 'You'}{'' if days[n] == day else f' ({days[n]})'}: {piece}")
        day = days[n]
    return "\n".join(out)


def look(query: str, *, scope: "str | None" = None, here: "str | None" = None, today: "date | None" = None, most: int = CHATS, speaking_of: str = "") -> "tuple[int, str]":
    """(how many chats, the words for the model). (0, "") when there is nothing; (-1, "") when nothing was asked for;
    (-2, "") when there is something, and the person asked for it to be left alone (memory/kept_out.py)."""
    from ..memory import kept_out
    span, rest = day_in(query, today)
    terms = wanted(rest)
    if not terms and span is None:
        return -1, ""
    chats = [(c, span) for c in _chats(terms, scope, here, span)]
    note = "" if chats or not (span and terms) else "Nothing about that on that day. From other days:\n"
    if span and terms:                      # "the trip in march" may be one that is talked about all year
        then = {c["id"] for c, _ in chats}
        chats += [(c, None) for c in _chats(terms, scope, here, None) if c["id"] not in then]
    parts, shown, hides, left_alone = [], 0, kept_out.loaded(speaking_of), False
    for chat, span in chats[:CHATS * 3]:
        if shown >= most:
            break
        hidden = lambda text, cid=chat["id"]: hides(cid, text)          # noqa: E731 - bound to this chat
        if hidden(""):
            left_alone = True
            continue
        lines, end = _lines(chat, terms, (LINES[shown] if terms else 3) if shown < len(LINES) else 1, span, hidden, WHOLE[shown] if shown < len(WHOLE) else 0)
        titled = not hidden(chat["title"])
        if not lines and not (titled and any(t in chat["title"].lower() for t in terms)):
            left_alone = left_alone or bool(chat["hit"])
            continue
        who = {"user": "The user", "assistant": "You"}
        body = [f"   - {who[role]}: {piece}" for _, role, piece in lines] or ["   - (matched on the title)"]
        if end and (shown < 1 or not terms and shown < 3):
            body += ["   It ended with:"] + [f"   - {who[role]}: {piece}" for _, role, piece in end]
        shown += 1
        title = '"%s"' % chat["title"] if titled else "An earlier chat"
        parts.append(f"{shown}. {title} ({day_name(chat['at'], today)})\n" + "\n".join(body))
    if not parts:
        return (-2 if left_alone else 0), ""
    head = ("Earlier chats, the best match first. In each, only the lines that fit, in the order they were said: where they differ, the last one holds. "
            "For another part of a chat, search again with words from it.\n" if terms else
            "The chats of that time, the newest first, each with some of what was asked. For more of one, search with words from it.\n")
    return shown, note + head + "\n".join(parts)
