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
_LEAVE = re.compile(r"\b(?:never|don'?t|dont|do not|stop|no more) (?:\w+ ){0,3}?(?:mention(?:ing)?|bring(?:ing)? up|talk(?:ing)? (?:to me )?about|remind(?:ing)? me (?:of|about)|hear (?:anything |a word )?(?:about|of)) ([^.!?\n]{2,60})"
                    r"|\b(?:not (?:a|one) (?:single )?word (?:about|of)) ([^.!?\n]{2,60})", re.I)
_AGAIN = re.compile(r"\b(?:(?:you|u) (?:can|may)|(?:it'?s|its) (?:ok|okay|fine|alright)(?: (?:now|again))? to|feel free to) (?:\w+ ){0,2}?(?:mention|bring up|talk about) ([^.!?\n]{2,60})", re.I)
_WHO = re.compile(r"\b(?:ex|friend|husband|wife|boyfriend|girlfriend|partner|fianc[eé]e?|dad|father|mom|mum|mother|brother|sister|son|daughter|cousin|uncle|aunt|boss|named|called) ([^\W\d_]{3,})\b", re.I)


# "Never mention my dad again": who that is stands in what is known of them, and in what goes on lately.
_CLOSE = {"dad": "dad|father|papa|nanna", "mom": "mom|mum|mother|amma", "ex": r"ex|ex-\w+|broke up with|break-?up with|(?:was|were) with|was married to|divorced(?: from)?|had a (?:boy|girl)friend named",
          "husband": "husband", "wife": "wife", "boyfriend": "boyfriend", "girlfriend": "girlfriend", "brother": "brother", "sister": "sister", "son": "son", "daughter": "daughter", "boss": "boss|manager",
          "stepdad": "stepdad|stepfather", "stepmom": "stepmom|stepmother", "grandma": "grandma|grandmother|ammamma|nani|dadi", "grandpa": "grandpa|grandfather|tatayya|nana|dada", "uncle": "uncle", "aunt": "aunt|auntie", "cousin": "cousin"}
_KIN = {w: k for k, ws in _CLOSE.items() for w in re.findall(r"[a-z]{3,}", ws) if w not in {"broke", "with", "break", "was", "were", "married", "divorced", "from", "had", "boy", "girl", "friend", "named"}} | {"ex": "ex"}
# "I'm Aria now. Never use my old name."
_OLD_NAME = re.compile(r"\b(?:never|don'?t|dont|do not|stop|no longer|not) (?:\w+ ){0,4}?(?:my |the )?(?:old name|dead ?name|birth name)\b|\b(?:never|don'?t|dont|do not|stop) (?:ever )?call(?:ing)? me ([^\W\d_]{2,})\b|\bnot ([^\W\d_]{2,}) (?:any ?more|any longer)\b"
                       r"|\b(?:i'?m|i am|(?:my )?name(?:'s| is)(?: now)?|call me) [^\W\d_]{2,}(?: now)?,? (?:and )?not ([^\W\d_]{2,})\b", re.I)
_CALLED = re.compile(r"^(?:(?:their |the user'?s |his |her |first |full )*name is(?: now)?|(?:is|are) (?:called|named)|goes by|prefers? (?:to be called|the name|being called)|wants? to be called) ([A-Z][^\W\d_]+)", re.I)


def _known() -> "list[str]":
    from . import lately, service
    return [r["text"] for r in lately.rows()] + [f["text"] for f in service.live(limit=1_000) if not f.get("superseded_by")]


def _who(said: str, known: "list[str]") -> "set[str]":
    """Who is meant by "my dad" in it: his name, where something known says it, and the words for him."""
    out: "set[str]" = set()
    for word in re.findall(r"\bmy (?:\w+ )?([a-z]{2,})\b", said.lower()) + re.findall(r"\bmy ([a-z]{2,})\b", said.lower()):
        if (kin := _KIN.get(word)) is None:
            continue
        says = _CLOSE[kin]
        for line in known:
            out |= {m.lower() for m in re.findall(rf"(?i:\b(?:{says})(?:['’]s name)?(?: is| was|,)?(?: named| called)?) ([A-Z][^\W\d_]{{2,}})\b", line)}
            out |= {m.lower() for m in re.findall(rf"\b([A-Z][^\W\d_]{{2,}})(?:,| is| was) (?i:(?:their|his|her|the|my) (?:{says}))\b", line)}
        out |= {w for w, k in _KIN.items() if k == kin and len(w) > 2}
    return out


def _somebody(word: str) -> bool:
    """Have they written of `word` as of a person? "Me and kiran broke up", and no line that is kept has his name."""
    w = re.escape(word)
    says = re.compile(rf"\b(?:me (?:and|n|&)|with|and|my (?:{'|'.join(_KIN)}|friend|best friend)) {w}\b(?! the\b)|\b{w} (?:and (?:i|me)|n me|broke up|said|told|called|texted|cheated|is my|was my|hates|loves|left me|died|passed away)\b", re.I)
    rows = db.connect().execute("SELECT text FROM messages WHERE role = 'user' AND text LIKE ? ORDER BY created_at DESC LIMIT 50", (f"%{word}%",))
    return any(says.search(r["text"]) for r in rows)


def silenced(said: str = "") -> "set[str]":
    """The words of what isn't to be brought up, but for those in what the person has just written."""
    rows = db.connect().execute("SELECT what FROM memory_kept_out WHERE kind = 'word'").fetchall()
    return {r["what"] for r in rows} - _with_kin({w.lower() for w in _WORD.findall(said or "")}) if rows else set()


def _with_kin(words: "set[str]") -> "set[str]":
    """ "Dad" is "father" too."""
    kin = {_KIN[w] for w in words if w in _KIN}
    return words | {w for w, k in _KIN.items() if k in kin}


# "Goes by Aria, not Arjun": then the old name stands beside the new one, and is said again.
_NOT_THE_OLD = r"\s*(?:[,;(]|\band\b|-|–|—)*\s*(?:and )?\b(?:not|formerly|previously|once|no longer|instead of|rather than|was|used to be|earlier|before that)\b (?:called |named |known as |by )?(?:the old name )?%s\b(?: any ?more| any longer)?\)?"


def without_old_names(text: str) -> str:
    """A fact as it may be kept: without a name that isn't to be said, where it only says that it is over."""
    for word in silenced():
        if _CALLED.match(text) or re.search(r"\b(?:name|goes by|called)\b", text, re.I):
            text = re.sub(_NOT_THE_OLD % re.escape(word), "", text, flags=re.I)
    return text


def rule(words: "set[str]") -> str:
    """For the model, where hiding what is known is not enough: with all lines on him gone, "gifts for my family" still
    had one for dad (2026-12-24). A name needs none: what isn't shown can't be said."""
    kin = sorted({_KIN[w] for w in words if w in _KIN})
    return f"Doesn't want to hear about their {' or their '.join(kin)}, not even in passing, as in a list for the whole family." if kin else ""


def about(text: str, words: "set[str]") -> bool:
    return bool(words) and not words.isdisjoint(w.lower() for w in _WORD.findall(text))


def wants_gone(text: str) -> bool:
    """Did the person ask for something to be forgotten, or not to be brought up?"""
    return _GONE.search(text or "") is not None


def heard(text: str) -> None:
    """ "Never bring up Kiran again", and "you can talk about Kiran again", as they say it, whatever the model makes of it."""
    if not text or len(text) > 1_000:
        return
    if m := _OLD_NAME.search(text):
        # Only their own name, and only one that is known: "don't call me bro" is for the model.
        mine = {n.group(1).lower() for f in _known() if (n := _CALLED.match(f))}
        said = next((g.lower() for g in m.groups() if g), None)
        old = mine if said is None else mine & {said}
        new = {w.lower() for w in re.findall(r"\b(?:i'?m|i am|(?:my )?name(?:'s| is)(?: now)?|call me) ([^\W\d_]{2,})", text if said is None else text.replace(m.group(0), " ", 1), re.I)}
        _keep("word", sorted(old - new))
    if m := _LEAVE.search(text):
        from . import lately
        said, known = m.group(1) or m.group(2), _known()
        found = set(names(said, [*known, said])) | _who(said, known) | {w for w in {w.lower() for w in _WORD.findall(said)} - _NO_NAME if _somebody(w)} | {w.lower() for w in _WHO.findall(said)} - _NO_NAME - {"again", "ever", "anymore", "please"}
        _keep("word", sorted(found))
        lately.forget_about(sorted(found), tender=True)
    elif m := _AGAIN.search(text):
        again(" ".join([m.group(1), *_who(m.group(1), _known())]))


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
    words = _with_kin({w.lower() for w in _WORD.findall(text)})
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
