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
# Letters, with the vowel signs Indian scripts put on them: to Python those are no letters, and "నాన్న" fell to pieces.
_WORD = re.compile(r"[^\W\d_](?:[^\W\d_]|[\u0300-\u036f\u0900-\u0dff\u200c\u200d])+")
# Thai, Lao, Chinese and Japanese have no spaces between words: there a name is looked for inside.
_UNSPACED = re.compile(r"[\u0e00-\u0eff\u3040-\u30ff\u3400-\u9fff]")
# No names, whatever they begin with. Facts begin with "Lives in" and "Birthday is", and "forget where riya lives" had
# "lives" kept out of every other chat (2026-12-24).
_NO_NAME = frozenset("""about and anything are colour color dad dog cat every everything fact facts favourite favorite forget from friend friends has have her his home husband information its job know mom mother
    mum my name names not our please remember said saved she sister brother son daughter some something that the their them they thing things this told user was what when where which who wife with work you your
    am an as at be by do go he hi if in is it me no of ok on or so to up us we all any can did does for got had him how let now off old one out own per put say see too two use via way why yes yet will may just never ever again anymore more
    lives works studies likes loves hates prefers wants uses plays speaks drives goes eats drinks owns runs keeps needs takes plans enjoys wears reads watches sleeps moved left turned turns broke went going being been were used
    born married single engaged divorced vegetarian vegan allergic birthday wedding anniversary meeting project password phone email address city country school college university office company team manager doctor teacher flight trip
    exam interview house flat car bike money rent salary hotel ticket party gift number code account family children kids baby partner parents father neighbour neighbor roommate colleague lately today tomorrow yesterday week weekend month year
    morning evening night new old north south east west upper lower great big little mr mrs ms miss dr prof sir saint san los las monday tuesday wednesday thursday friday saturday sunday january february march april june july august september october november december jan feb mar apr jun jul aug sep sept oct nov dec mon tue tues wed thu thur thurs fri sat sun nothing there these those then than because""".split())


def _words(text: str) -> "set[str]":
    return {w.lower() for w in _WORD.findall(text or "")}


_OF_SOMEBODY = re.compile(r"(?:['’]s\b|,| (?:is|was|has|had|and|the|lives|works|died|loves|likes|hates|moved|left|wants|got|broke|will|went|comes|plays|speaks|studies|turns|quit|called|said|gave|sells|teaches)\b)")


def names_in(texts: "list[str]", anywhere: bool = False) -> "set[str]":
    """Who and what is called by a name in these lines, in small letters: words with a capital that don't owe it to the
    beginning of a sentence. There one counts before "is", "has" or "'s" ("Tejal is", "Riya's brother"), or `anywhere`,
    in something as short as "Kiran". Of a name of two words the first: nobody who is tired of Taylor Swift has
    "Drives a red Swift" taken out."""
    out = set()
    for t in texts:
        last = 0                    # where the last word of a name ended
        for m in _WORD.finditer(t or ""):
            word, before = m.group(0), t[:m.start()].rstrip()
            if not word[0].isupper() or word.lower() in _NO_NAME or word.lower() in _KIN:
                continue
            second = last and t[last:m.start()].strip(" -") == ""
            if second or anywhere or before and before[-1] not in ".!?;:•\n" or _OF_SOMEBODY.match(t[m.end():]) or _GOES_ON.match(t[m.end():]):
                last = m.end()
                if not second:
                    out.add(word.lower())
    return out


_GOES_ON = re.compile(r"[ -][A-Z][^\W\d_]+(?:['’]s\b|,| (?:is|was|has|had|and|lives|works|died|loves|likes|moved|left|called|said)\b)")          # "Kiran Rao is"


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
            out |= {m.lower() for m in re.findall(rf"(?i:\b(?:{says})(?:['’]s name)?(?: is| was|,)?(?: named| called)?) ([A-Z][^\W\d_]+)\b", line)} - _NO_NAME
            out |= {m.lower() for m in re.findall(rf"\b([A-Z][^\W\d_]+)(?:,| is| was) (?i:(?:their|his|her|the|my) (?:{says}))\b", line)} - _NO_NAME
        out |= {w for w, k in _KIN.items() if k == kin and len(w) > 2}
    return out


def _somebody(word: str) -> bool:
    """Have they written of `word` as of a person? "Me and kiran broke up", and no line that is kept has his name."""
    w = re.escape(word)
    says = re.compile(rf"\b(?:me (?:and|n|&)|with|and|my (?:{'|'.join(_KIN)}|friend|best friend)) {w}\b(?! the\b)|\b{w} (?:and (?:i|me)|n me|broke up|said|told|called|texted|cheated|is my|was my|hates|loves|left me|died|passed away)\b", re.I)
    rows = db.connect().execute("SELECT text FROM messages WHERE role = 'user' AND text LIKE ? ORDER BY created_at DESC LIMIT 50", (f"%{word}%",))
    return any(says.search(r["text"]) for r in rows)


def names_kept_out() -> "set[str]":
    """All of them: what was forgotten and what is never to be mentioned."""
    return {r["what"] for r in db.connect().execute("SELECT what FROM memory_kept_out WHERE kind != 'chat'")}


def silenced(said: str = "") -> "set[str]":
    """The words of what is never to be mentioned, but for those in what the person has just written. Not what was
    forgotten: after "forget the Berlin trip", "Lives in Berlin" is still so."""
    rows = db.connect().execute("SELECT what FROM memory_kept_out WHERE kind = 'hush'").fetchall()
    kin = _with_kin(_words(said)) if rows else set()
    return {r["what"] for r in rows if r["what"] not in kin and not about(said, {r["what"]})}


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
    if not words or not text:
        return False
    return not words.isdisjoint(_words(text)) or any(w in text for w in words if _UNSPACED.search(w))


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
        _keep("hush", sorted(old - new))
    if m := _LEAVE.search(text):
        from . import lately
        said, known = m.group(1) or m.group(2), _known()
        found = set(names(said, known)) | _who(said, known) | {w.lower() for w in _WHO.findall(said)} - _NO_NAME
        _keep("hush", sorted(found))
        lately.forget_about(sorted(found), tender=True)
    elif m := _AGAIN.search(text):
        again(" ".join([m.group(1), *_who(m.group(1), _known())]))


_WISH = re.compile(r"\b(?:does(?:n['’]?t| not)|do(?:n['’]?t| not)|never|no longer|prefers? not|(?:would|['’]d) rather not|wants? no|asked not) (?:\w+[ ,]+){0,8}?(?:mention\w*|brought up|bring\w* up|(?:talk\w*|hear\w*|spoken|speak\w*) (?:about|of)|reminded (?:of|about))\b"
                   r"|\b(?:never|not) (?:to )?(?:be )?(?:mentioned|brought up|talked about|spoken of)\b|\boff[- ]limits\b", re.I)


def wish(fact: str) -> bool:
    """Is this fact such a wish? "Does not want their father mentioned"."""
    return _WISH.search(fact or "") is not None


def wished(fact: str) -> None:
    """The model has put it in a fact, whatever language they said it in: held from then on like one said in English."""
    if wish(fact):
        from . import lately
        kin = " ".join(f"my {w}" for w in sorted(_words(fact) & set(_KIN)))
        found = names_in([fact]) | (_who(kin, _known()) if kin else set())
        _keep("hush", sorted(found))
        lately.forget_about(sorted(found), tender=True)


def no_longer_wished(fact: str) -> None:
    """The person took that fact out."""
    if wish(fact):
        kin = " ".join(f"my {w}" for w in sorted(_words(fact) & set(_KIN)))
        again(" ".join([fact, *_who(kin, _known())]))


def _now() -> int:
    return int(time.time() * 1000)


def _keep(kind: str, what: "list[str]") -> None:
    if what:
        with db.tx() as c:
            c.executemany("INSERT INTO memory_kept_out (what, kind, at_ms) VALUES (?,?,?) ON CONFLICT(what) DO UPDATE SET at_ms = excluded.at_ms,"
                          " kind = CASE WHEN kind = 'hush' THEN kind ELSE excluded.kind END",
                          [(w, kind, _now()) for w in what])


def chat(conversation_id: str) -> None:
    """Nothing of this chat, before or after."""
    _keep("chat", [conversation_id])


def copied(conversation_id: str, as_new: str) -> None:
    """The chat goes on as another one: what was meant for it holds there too."""
    if db.connect().execute("SELECT 1 FROM memory_kept_out WHERE kind = 'chat' AND what = ?", (conversation_id,)).fetchone():
        chat(as_new)


def names(query: str, facts: "list[str]") -> "list[str]":
    """The names in what somebody asked for: written with a capital there or in a fact, or written of before as of a
    person. A script without capitals can't say so: there a word that a fact has too is one."""
    asked = _words(query) - _NO_NAME - set(_KIN)
    named = names_in(facts) | names_in([query], anywhere=True)
    plain = {w for w in asked if w.upper() == w.lower() and any(w in f for f in facts)}
    return sorted(asked & named | plain | {w for w in asked - named - plain if _somebody(w)})


def forgotten(query: str, facts: "list[str]" = ()) -> "list[str]":
    """They asked to forget `query`, and these facts went for it. Returns the names that aren't brought up any more."""
    from . import lately
    found = names(query, [*facts, *(r["text"] for r in lately.rows())])
    _keep("word", found)
    lately.forget_about(found)
    return found


def again(text: str) -> None:
    """A forgotten fact was put back."""
    words = _with_kin(_words(text))
    with db.tx() as c:
        for r in c.execute("SELECT what FROM memory_kept_out WHERE kind != 'chat'").fetchall():
            if r["what"] in words or about(text, {r["what"]}):
                c.execute("DELETE FROM memory_kept_out WHERE what = ?", (r["what"],))


def hides(conversation_id: str, text: str) -> bool:
    """May this, from an earlier chat, not be brought up?"""
    return loaded()(conversation_id, text)


def loaded() -> "Callable[[str, str], bool]":
    """hides(), for many lines at once: what was forgotten is looked up here, once."""
    from . import service
    conn = db.connect()
    rows = conn.execute("SELECT what, kind, at_ms FROM memory_kept_out").fetchall()
    # And a chat held with memory switched off: "nothing of this" was meant, however it was said.
    off = {r[0] for r in conn.execute("SELECT conversation_id FROM conversation_memory_off")}
    chats, names = {r["what"] for r in rows if r["kind"] == "chat"} | off, {r["what"]: r["at_ms"] for r in rows if r["kind"] != "chat"}
    # A fact taken out on the Memory screen, or one without a name in it: what says the same.
    facts = [f for m in conn.execute("SELECT text FROM memories WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC LIMIT 300")
             if len(f := service._stems(m["text"], drop_stop=True) - _FORM) >= 2]

    @cache
    def talked_again(conversation_id: str, name: str) -> bool:
        # As a word: "li" is also in "like".
        return any(about(r["text"], {name}) for r in conn.execute(
            "SELECT m.text FROM messages m JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ? AND lower(m.text) LIKE ? AND m.created_at > ? LIMIT 40",
            (conversation_id, f"%{name}%", names[name] + SAME_BREATH_MS)))

    def hidden(conversation_id: str, text: str) -> bool:
        if conversation_id in chats:
            return True
        if any(about(text, {n}) and not talked_again(conversation_id, n) for n in names):
            return True
        said = service._row_stems(text) if facts else ()
        return any(len(f & said) >= max(2, 0.75 * len(f)) for f in facts)
    return hidden


_FORM = frozenset("their they has have live lives name call".split())
