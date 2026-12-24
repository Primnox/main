"""What the person asked to be forgotten, or not to be kept, stays out of their other chats too.

Memory let go of it, and the chats it was said in did not. "Forget everything about Kiran", and in the next
chat "who is Kiran?" was answered with all of it, and with "it only came back because I searched past chats".
"Don't save this anywhere, but I'm quitting in January" came back the same way (both 2026-12-23).

The chats themselves stay in the list: they are the person's, to read, search and delete. This decides only
what Primnox brings up from them by itself. Talked about again later, a thing can be found again from then on.
"""
from __future__ import annotations

import re
import time
from functools import cache
from typing import Callable

from ..storage import db

SAME_BREATH_MS = 10 * 60_000        # "forget Kiran" itself has the name in it, and so has the reply
_WORD = re.compile(r"[^\W\d_]{3,}")
_NO_NAME = frozenset("""about and anything are colour color dad dog cat every everything fact facts favourite favorite forget from friend friends has have her his home husband information its job know mom mother
    mum my name names not our please remember said saved she sister brother son daughter some something that the their them they thing things this told user was what when where which who wife with work you your""".split())


# "Don't save this", and meant about the talk. Narrower than what leaves a chat without notes (lately.DONT_KEEP):
# after "don't write it like that" or "forget what i said, start over" Primnox would never have found the chat again
# for them. Their own search box finds it either way.
_ASKED = re.compile(
    r"(?<!\bi )(?<!\bwe )\b(?:don'?t|dont|do not|never) (?:\w+ ){0,3}?(?:save|remember|store|record) (?:this|that|it|any(?:thing)?(?: of (?:this|that|it))?|what (?:i|we)\b)"
    r"(?! (?:as|to|like|with|for|yet|until|before|file|doc\w*|version|draft|page|image|picture|code|change|one|again|word|in (?:a|the|my) (?!memory|chat)))"
    r"|\b(?:don'?t|dont|do not|never) (?:write|note) (?:this|that|it|any(?:thing)?(?: of (?:this|that|it))?) down\b"
    r"|\b(?:don'?t|dont|do not|never) keep (?:this|that|it|any(?:thing)?(?: of (?:this|that|it))?)(?=\s*(?:[.,;:!?)]|$|but\b|please\b|pls\b|ok\b))"
    r"|\b(?:don'?t|dont|do not) (?:\w+ )?tell (?:anyone|anybody|any one|a soul)\b|\b(?:keep|leave) (?:this|it|that) (?:off the record|between us|out of (?:your |the )?memory)\b|\boff the record\b|"
    r"\b(?:save (?:cheyaku|mat)|yaad mat|gurthu pettuko(?:ku|vaddu))\b|याद मत रख|सेव मत|గుర్తు పెట్టుకోకు", re.I)


def asked(text: str) -> bool:
    """Did they say that this chat is not to be used anywhere else?"""
    return len(text or "") <= 4_000 and _ASKED.search(text or "") is not None


# In their own words. A model tidies up by itself too: told of a divorce it cleared the anniversary, and that hid the
# husband's name everywhere, so "who is Vikram?" was answered with "no earlier chat mentions the name" (2026-12-24).
_GONE = re.compile(
    r"\b(?:forget|forgot|delete|remove|erase|clear|wipe|drop|scrub|get rid of|un-?learn|bhool (?:ja|jao)|hata (?:do|de)|marchipo\w*|theesey\w*|(?:never|don'?t|dont|do not|stop|not|no more) (?:\w+ ){0,3}?"
    r"(?:mention\w*|bring(?:ing)? (?:\w+ )?up|talk\w* (?:to me )?about|remind\w* me|remember|keep|save|know))\b|भूल जा|हटा द|मिटा|మర్చిపో|తీసేయ్|తీసెయ్", re.I)
_LEAVE = re.compile(r"\b(?:never|don'?t|dont|do not|stop|no more) (?:\w+ ){0,2}?(?:mention(?:ing)?|bring(?:ing)? up|talk(?:ing)? (?:to me )?about|remind(?:ing)? me (?:of|about)) ([^.!?\n]{2,60})", re.I)
_AGAIN = re.compile(r"\b(?:(?:you|u) (?:can|may)|(?:it'?s|its) (?:ok|okay|fine|alright)(?: (?:now|again))? to|feel free to) (?:\w+ ){0,2}?(?:mention|bring up|talk about) ([^.!?\n]{2,60})", re.I)
_WHO = re.compile(r"\b(?:ex|friend|husband|wife|boyfriend|girlfriend|partner|fianc[eé]e?|dad|father|mom|mum|mother|brother|sister|son|daughter|cousin|uncle|aunt|boss|named|called) ([^\W\d_]{3,})\b", re.I)


def wants_gone(text: str) -> bool:
    """Did the person ask for something to be forgotten, or not to be brought up?"""
    return _GONE.search(text or "") is not None


def heard(text: str) -> None:
    """ "Never bring up Kiran again", and "you can talk about Kiran again", as they say it, whatever the model makes of it."""
    if not text or len(text) > 1_000:
        return
    if m := _LEAVE.search(text):
        from . import lately, service
        said = m.group(1)
        known = [r["text"] for r in lately.rows()] + [f["text"] for f in service.live(limit=1_000)]
        found = set(names(said, [*known, said])) | {w.lower() for w in _WHO.findall(said)} - _NO_NAME - {"again", "ever", "anymore", "please"}
        _keep("word", sorted(found))
        lately.forget_about(sorted(found))
    elif m := _AGAIN.search(text):
        again(m.group(1))


def _now() -> int:
    return int(time.time() * 1000)


def _keep(kind: str, what: "list[str]") -> None:
    if what:
        with db.tx() as c:
            c.executemany("INSERT INTO memory_kept_out (what, kind, at_ms) VALUES (?,?,?) ON CONFLICT(what) DO UPDATE SET at_ms = excluded.at_ms",
                          [(w, kind, _now()) for w in what])


def chat(conversation_id: str) -> None:
    """Nothing of this chat, before or after."""
    _keep("chat", [conversation_id])


def names(query: str, facts: "list[str]") -> "list[str]":
    """The names somebody asked to forget: words of theirs that the forgotten facts write with a capital."""
    asked = {w.lower() for w in _WORD.findall(query)} - _NO_NAME
    named = {w.lower().removesuffix("'s") for f in facts for w in _WORD.findall(f) if w[0].isupper()}
    return sorted(asked & named)


def forgotten(query: str, facts: "list[str]" = ()) -> "list[str]":
    """They asked to forget `query`, and these facts went for it. Returns the names that aren't brought up any more."""
    from . import lately
    found = names(query, [query, *facts, *(r["text"] for r in lately.rows())])
    _keep("word", found)
    lately.forget_about(found)
    return found


def again(text: str) -> None:
    """A forgotten fact was put back."""
    words = {w.lower() for w in _WORD.findall(text)}
    with db.tx() as c:
        for r in c.execute("SELECT what FROM memory_kept_out WHERE kind = 'word'").fetchall():
            if r["what"] in words:
                c.execute("DELETE FROM memory_kept_out WHERE what = ?", (r["what"],))


def hides(conversation_id: str, text: str) -> bool:
    """May this, from an earlier chat, not be brought up?"""
    return loaded()(conversation_id, text)


def loaded(here: str = "") -> "Callable[[str, str], bool]":
    """hides(), for many lines at once: what was forgotten is looked up here, once. `here`: a chat that is looked
    into from itself, where "don't save this" keeps nothing from it."""
    from . import service
    conn = db.connect()
    rows = conn.execute("SELECT what, kind, at_ms FROM memory_kept_out").fetchall()
    chats, names = {r["what"] for r in rows if r["kind"] == "chat"} - {here}, {r["what"]: r["at_ms"] for r in rows if r["kind"] == "word"}
    # A fact taken out on the Memory screen, or one without a name in it: what says the same.
    facts = [f for m in conn.execute("SELECT text FROM memories WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC LIMIT 300")
             if len(f := service._stems(m["text"], drop_stop=True) - _FORM) >= 2]

    @cache
    def talked_again(conversation_id: str, name: str) -> bool:
        last = conn.execute("SELECT MAX(m.created_at) FROM messages m JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ?"
                            " AND lower(m.text) LIKE ?", (conversation_id, f"%{name}%")).fetchone()[0]
        return last is not None and last > names[name] + SAME_BREATH_MS

    def hidden(conversation_id: str, text: str) -> bool:
        if conversation_id in chats:
            return True
        words = {w.lower() for w in _WORD.findall(text)}
        if any(not talked_again(conversation_id, n) for n in names.keys() & words):
            return True
        said = service._row_stems(text) if facts else ()
        return any(len(f & said) >= max(2, 0.75 * len(f)) for f in facts)
    return hidden


_FORM = frozenset("their they has have live lives name call".split())
