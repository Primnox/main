"""Somebody else is typing: "hi, this is priya, his sister, using his laptop".

Whatever is typed was always taken for the owner's words. So what a sister wrote was learned as his ("Exam on Monday"), a
wish of hers held in all his chats, and his break-up stood in the prompt that answered her (2026-12-24). From the message in which they say so until the owner is back ("it's me again"), an hour has gone by, or another chat is
opened: nothing is learned from what is typed, and nothing that is remembered about the owner is in the prompt or to be
looked up.

Read narrowly. Taken for a guest by mistake, the owner is met like a stranger, until they say that it's them.
"""
from __future__ import annotations

import re

from ..storage import db

_REL = r"(?:wife|husband|hubby|girlfriend|gf|boyfriend|bf|partner|fianc[eé]e?|sister|sis|brother|bro|mom|mum|mother|dad|father|son|daughter|cousin|friend|best friend|bestie|roommate|flatmate|colleague|coworker|boss|uncle|aunt|aunty|nephew|niece|grandma|grandpa|grandson|granddaughter|kid|neighbou?r|teacher|student|assistant)"
_HELLO = r"(?:(?:hi+|hey+|hello|yo|namaste|hola|ok|okay|oh|um+|sorry|so)\b[\s,.!:-]*)*(?:there|primnox|again)?[\s,.!:-]*"
_WHOSE = r"(?:his|her|their|(?!it['’]s|that['’]s|what['’]s|let['’]s|here['’]s|there['’]s)[^\W\d_]+['’]s)"
_DEVICE = r"(?:laptop|phone|computer|pc|mac|macbook|account|ipad|tablet|keyboard)"
# "Using his laptop", "he's in the shower", "not arjun".
_CUE = re.compile(rf"\b(?:using|on|borrow(?:ed|ing)?|have|got|stole|took|typing (?:on|from)|with) (?:{_WHOSE}|my {_REL}['’]?s?) {_DEVICE}\b|\b(?:he|she|they)(?:['’]?s| is| are|['’]re) (?:in the (?:shower|bathroom|kitchen|other room)|asleep|sleeping|out|away|driving|busy|at work|cooking|not here|on the phone|next to me|sitting (?:here|next))\b|\bhere\b", re.I)
_NOT_THEM = re.compile(rf"^{_HELLO}(?:(?:this|it)(?:['’]?s| is)(?: not|n['’]?t)|not) (?:actually )?(?P<owner>[^\W\d_]{{2,}})\b(?=[^?]*\b(?:{_REL}|{_DEVICE})\b)", re.I)
_ASLEEP = r"(?:[^\W\d_]+(?:['’]s| is) (?:asleep|sleeping|out|away|driving|busy|not here|at work|cooking|in the (?:shower|bathroom|kitchen|other room))[\s,.!:-]+(?:so |and |but )?)?"
_THIS_IS = re.compile(rf"^{_HELLO}{_ASLEEP}(?:it['’]?s me[,.]? )?(?:(?:this|it)(?:['’]?s| is) )(?:(?:actually|just|not him,?|not her,?) )?(?:(?P<name>[^\W\d_]{{2,}}),? (?:- )?)?(?P<of>{_WHOSE}) (?:\w+ )?(?P<rel>{_REL})\b(?!['’]s)(?!,? (?:who|that|which)\b)(?P<rest>.*)$", re.I | re.S)
_I_AM = re.compile(rf"^{_HELLO}i['’]?(?:m| am) (?:(?P<name>[^\W\d_]{{2,}}),? )?(?P<of>{_WHOSE}) (?:\w+ )?(?P<rel>{_REL})\b(?P<rest>.*)$", re.I | re.S)
_HERE = re.compile(rf"^{_HELLO}(?:(?P<name>[^\W\d_]{{2,}}),? )?(?:{_WHOSE} )?(?:\w+ )?(?P<rel>{_REL}) here\b", re.I)
_ON_THEIRS = re.compile(rf"^{_HELLO}(?:i['’]?(?:m| am) )?(?:using|on|borrowing|typing (?:on|from)) my (?P<rel>{_REL})['’]?s? {_DEVICE}\b", re.I)
_ELSEWHERE = re.compile(r"^\W*(?:hola\W+|hallo\W+|hi\W+|bonjour\W+|salut\W+|namaste\W+)?(?:soy su (?:esposa|mujer|hermana|hermano|novia|novio|madre|padre|amig[ao]|hij[ao])|(?:hier ist|ich bin) sein[e]? (?:frau|schwester|bruder|freundin|freund|mutter|tochter)|(?:hier ist|ich bin) ihr[e]? (?:mann|bruder|schwester|freund|mutter|sohn)|"
                        r"(?:c['’]est|je suis) (?:sa|son) (?:femme|s(?:œ|oe)ur|copine|m[èe]re|mari|fr[èe]re|copain|fils|fille)|(?:main|mai|mein) (?:uski|unki|iski|uska|unka|uske) (?:biwi|patni|behen|behan|bhai|maa|dost|pati|beti|beta)|nenu (?:vaadi|vadi|aayana|ayana|aame|ame|vaalla|valla) (?:bharya|chelli|akka|amma|thammudu|tammudu|anna|friend|bhartha))\b", re.I)
_BACK = re.compile(rf"\b(?:it['’]?s|its|this is) me (?:again|now)\b|^\W*(?:(?:ok|okay|hey|hi|so|sorry|lol)\W+)*(?:(?:it['’]?s|its) me(?!\W+(?:{_WHOSE}|[^\W\d_]+['’]s)\b)|i['’]?m back|me again|back(?: again| now)?(?=\W*$|[.,!])|am back)\b|\b(?:that|it) was (?:just )?my {_REL}\b|\bmy (?:\w+ )?{_REL} (?:just )?(?:was typing|typed|took|grabbed|stole|wrote|used)\b|\bi['’]?m back (?:now|again)\b", re.I)
_THIS_IS_NAME = re.compile(rf"^{_HELLO}(?:(?:this|it)(?:['’]?s| is) (?P<a>[^\W\d_]{{2,}})(?: here)?|(?P<b>[^\W\d_]{{2,}}) here)(?=\W*$|\s*[,.!:;-])(?!\W+my\b)", re.I)
AWAY_MS, LOOK_BACK = 60 * 60_000, 400            # messages
_ANY = re.compile(r"\b(?:this is|this isn|it['’]?s|its|i['’]?m|i am|here|not)\b|\bsoy su\b|\b(?:hier ist|ich bin)\b|\b(?:c['’]est|je suis)\b|\bmain?\b|\bmein\b|\bnenu\b|\b(?:using|on|borrowing|typing) my\b", re.I)


def _owner() -> "tuple[set[str], set[str]]":
    """(what the owner is called, who else is known by name), in small letters."""
    from ..cognition import side_by_side
    from ..memory import kept_out, service
    mine, others = set(), set()
    for m in service.live(limit=5_000):
        if m.get("superseded_by"):
            continue
        if called := kept_out._CALLED.match(m["text"]):
            mine |= {w.lower() for w in re.findall(r"[^\W\d_]+", called.group(1))}
        elif who := side_by_side.somebody(m["text"]):
            others.add(who[1].split()[0])
    return mine, others - mine


def says_so(text: str, first: bool = False) -> bool:
    """Is this somebody who says that they aren't the owner? `first`: it opens the chat, where "this is his wife" can't be about
    a picture or a story that is being talked of."""
    text = (text or "").strip()
    if not text or len(text) > 1_500 or _ANY.search(text) is None or "```" in text:
        return False
    if _NOT_THEM.match(text) or _HERE.match(text) or _ON_THEIRS.match(text) or _ELSEWHERE.match(text):
        return True
    greeted = re.match(rf"{_HELLO}", text, re.I).group(0).strip(" ,.!:-") != ""
    if m := _THIS_IS.match(text):
        rest = m["rest"].strip()
        return bool(greeted or first or not rest or _CUE.search(text) or re.sub(r"['’]s$", "", m["of"].lower()) in _owner()[0]) and not re.match(r"(?:in|on|at|from) (?:the|this|a) (?:picture|photo|image|pic|story|film|movie|book)", rest, re.I)
    if m := _I_AM.match(text):
        return greeted and not re.match(r"\W*and (?:she|he|they)\b", m["rest"], re.I) or _CUE.search(text) is not None
    if m := _THIS_IS_NAME.match(text):
        name = (m["a"] or m["b"]).lower()
        mine, others = _owner()
        return name in others and name not in mine
    return False


def is_back(text: str) -> bool:
    text = text or ""
    if _BACK.search(text) and not says_so(text):
        return True
    m = _THIS_IS_NAME.match(text.strip())
    return m is not None and (m["a"] or m["b"]).lower() in _owner()[0]


def _walk(rows: "list[tuple[int, str, int]]") -> "set[int]":
    """The turns that a guest typed, of (number, text, when), the oldest first."""
    out, there, last = set(), False, 0
    for n, (seq, text, at) in enumerate(rows):
        if there and (is_back(text) or at - last > AWAY_MS):
            there = False
        if not there and says_so(text, first=n == 0 and seq <= 1):
            there = True
        if there:
            out.add(seq)
        last = at
    return out


def turns(conversation_id: str) -> "set[int]":
    """The numbers of the turns in this chat that somebody else typed."""
    rows = [(r["seq"], r["text"] or "", r["created_at"]) for r in db.connect().execute(
        "SELECT t.seq_in_conversation AS seq, substr(m.text, 1, 2000) AS text, m.created_at FROM turns t JOIN messages m ON m.turn_id = t.id WHERE t.conversation_id = ? AND m.role = 'user' ORDER BY t.seq_in_conversation DESC LIMIT ?", (conversation_id, LOOK_BACK))][::-1]
    if not any(_ANY.search(text[:1_500]) for _, text, _ in rows):
        return set()
    return _walk(rows)


def typing(conversation_id: "str | None", turn_id: "str | None" = None) -> bool:
    """Is it a guest who types right now, or typed this turn?"""
    from . import ephemeral
    if not conversation_id or ephemeral.is_incognito(conversation_id):
        return False
    there = turns(conversation_id)
    if not there:
        return False
    row = db.connect().execute("SELECT MAX(seq_in_conversation) FROM turns WHERE conversation_id = ?" + (" AND id = ?" if turn_id else ""), (conversation_id, *([turn_id] if turn_id else []))).fetchone()
    return row[0] in there


OWNERS_TOOLS = frozenset({"remember", "recall_memory", "forget_memory", "search_past_chats",
                          # Their day is theirs as well: what they have to do, and where they are when.
                          "todo", "calendar_events", "calendar_add", "calendar_update", "calendar_delete", "schedule_task"})
NOTE = ("Somebody else is typing right now: they said so themselves. Help them like anybody. What you remember about the owner of this "
        "computer is not shown, and it isn't theirs to know: when they ask what the owner told you, thinks, plans or feels, say kindly that "
        "they should ask the owner, and don't guess or repeat what the owner wrote further up. What they say about themselves is about them, not about the owner.")
REFUSED = ("Somebody else is typing right now (they said so), so what is remembered about the owner, their calendar and their to-do list stay out of it, and nothing is saved from what they write. "
           "Say that they should ask the owner, or that the owner can tell you when they are back.")
