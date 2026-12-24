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

from ..cognition import topics
from ..storage import db
from . import leave_alone

SAME_BREATH_MS = 10 * 60_000        # "forget Kiran" itself has the name in it, and so has the reply
# Letters, with the vowel signs Indian scripts put on them: to Python those are no letters, and "నాన్న" fell to pieces.
_WORD = re.compile(r"[^\W\d_](?:[^\W\d_]|[\u0300-\u036f\u0591-\u05c7\u0610-\u061a\u064b-\u065f\u0670\u0900-\u0dff\u200c\u200d])+")
# Thai, Lao, Chinese and Japanese have no spaces between words: there a name is looked for inside.
_UNSPACED = re.compile(r"[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff]")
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
    return {w.lower() for w in _WORD.findall(leave_alone.plain(text or ""))}


_KIN = leave_alone.KIN
# Names that are words too. "Never mention rose again" had hidden "Likes rose tea", and "never mention will again" was over
# with "i will go tomorrow", as every one of 104 such wishes was with an everyday sentence (2026-12-24). Of these only the
# name counts: by its capital, and written small where somebody is spoken of.
_WORDS_TOO = frozenset("""rose hope grace will mark joy sunny angel dawn faith summer autumn lily daisy violet iris ivy olive pearl ruby jade amber crystal melody harmony chance chase grant bill jack art sky rain storm robin jay
    dean duke earl king prince queen baron wade pat sue frank ginger pepper honey sugar candy cookie coco mocha latte shadow lucky happy blue bear tiger buddy champ rocky sandy misty rusty copper snow star may april june august
    charity patience destiny reed glen heath cliff miles rich simba biscuit penny holly heather hazel basil victor sunday monday dev ram max min river ocean forest baby prem sagar kiran_ page sage kit pip ash scout ranger hunter carter
    cooper mason taylor baker cook drew rob nick josh trace trip skip gene ray guy van ken don dot dash bug pixel echo nova luna mercury phoenix raven wolf lion fox bandit oreo peanut toffee fudge muffin waffle cocoa cinnamon spice
    asha shanti khushi jyoti pinky sweety princess major captain doctor justice liberty honor merit true love heaven eden sunshine moon winter spring clay stone rock flint slate wood brook lane ford dale field marsh banks""".replace("kiran_ ", "").split())
_ALSO_MONTHS, _ALSO_TOOLS = frozenset("april may june august".split()), frozenset("ruby swift dart julia crystal pascal ada".split())
_A_MONTH = (re.compile(r"(?:\b(?:in|by|since|until|till|from|of|last|next|this|every|each|early|late|mid|during|before|after|around|to|through|for|start of|end of|beginning of)[ -]|\d(?:st|nd|rd|th)? )$", re.I), re.compile(r"^,? ?\d|^ (?:to|until|through|and|or) (?:january|february|march|april|may|june|july|august|september|october|november|december)\b", re.I))
_DOES_SO = r"(?:is (?:my|coming|sick|ill|mad|angry|sad|upset|here|back|home|pregnant|late|gone|fine|ok|okay|dead|in (?:hospital|town)|not|so|too|married|engaged|getting|leaving|moving)|was (?:my|here|there|so|not|sick|mad|angry|crying|late|with)|has (?:a|an|been|left|not|never|her|his|two)|had (?:a|an|her|his)|" \
           r"will (?:come|be|call|not|never|love|hate|like|kill)|and (?:i|me|my)|n me|(?:said|says|told|tells|called|calls|texted|texts|asked|asks|left|died|passed away|broke up|cheated|loves|hates|came|went|moved|got|wants|wanted|likes|liked|thinks|knows|needs|gave|cried|yelled|kissed|hugged|married|proposed|doesn['’]?t|didn['’]?t|isn['’]?t|won['’]?t|can['’]?t) (?!in\b|on\b|at\b|up\b|down\b|off\b|out of\b))"
_ONE_OF_THEM = r"\b(?:with|me n|me and|(?:my|our) (?!own\b|new\b|old\b|last\b|first\b|next\b|favou?rite\b|best\b(?! friend))(?:best )?\w+|met|meet|told|tell|called|call|texted|(?<!the )(?<!this )(?<!my )(?<!a )text|saw|ask(?:ed)?|dear|give|gave|invite[d]?|visit(?:ed|ing)?|kiss(?:ed)?|hug(?:ged)?|marry|dating|date|forgive|trust|hurt|named|and) %s\b(?! (?:of|the|a|an|server|tea|oil|powder|milk|juice|water|sauce|syrup|cake|number|code|words?|time|day|today|tomorrow)\b)" \
               r"|\bhow(?:['’]?s| is| was| are) %s(?= (?:doing|feeling|holding up|these days|now|today|getting on|coping)\b|\W*$)|\b(?:where|who)(?:['’]?s| is| was) %s\b(?=\W*$| (?:now|today|going|living|working|from)\b)|\b%s(?:['’]s (?:birthday|name|wedding|number|house|flat|mom|mum|dad|mother|father|party|exam|present|gift|boyfriend|girlfriend|husband|wife|kids?|baby|phone|job|address)\b|s (?:birthday|wedding)\b| " + _DOES_SO + ")"


# "With grace", "gave hope": of these only what is said of somebody.
_WITH_IT = frozenset("hope grace joy faith patience love charity justice honor honour merit melody harmony destiny chance will art spice true liberty".split())


def _somebody_there(word: str, text: str) -> bool:
    around = _ONE_OF_THEM.replace("%s", re.escape(word))
    if word in _WITH_IT:
        around = around.replace("(?:with|me n|", "(?:me n|", 1).replace("|give|gave|", "|", 1).replace("|trust|hurt|named|and)", "|named)", 1) + r"|\bwhat\b.*\b(?:give|get|buy|tell|ask) %s\W*$" % re.escape(word)
    return re.search(around, text) is not None


def _as_a_name(word: str, text: str) -> bool:
    """Is it the name there, and not the word: "with April", and not "in April"?"""
    w = re.escape(word)
    if text.islower() or text == text.lower():
        return _somebody_there(word, text)
    for m in re.finditer(rf"\b{w}\b", text, re.I):
        said, before, after = m.group(0), text[:m.start()], text[m.end():]
        if said.islower():
            if _somebody_there(word, text.lower()):
                return True
            continue
        if said.isupper() and not text.isupper():
            continue                                    # RAM, the ASHA programme
        if word in _ALSO_MONTHS and (_A_MONTH[0].search(before) or _A_MONTH[1].match(after)):
            continue
        if word in _ALSO_TOOLS and topics.topic_of(text) == "language":
            continue
        begins = not before.strip() or before.rstrip()[-1] in ".!?;:•\n"
        last = re.search(r"([^\W\d_]+)[ -]$", before)
        if last and last.group(1)[0].isupper() and not re.match(r"\W*$|.*[.!?;:]\s*$", before[:last.start()]) and last.group(1).lower() not in _KIN and last.group(1).lower() not in _TITLES:
            continue                                    # Stephen King, the Little Prince
        if begins and not (_OF_SOMEBODY.match(after) or _GOES_ON.match(after)):
            continue
        return True
    return False


_TITLES = frozenset("mr mrs ms miss dr prof friend colleague neighbour neighbor teacher boss roommate dog cat uncle aunt".split())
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
            begins = not before or before[-1] in ".!?;:•\n"
            if not word[0].isupper() or word.lower() in _KIN or word.lower() in _NO_NAME and (word.lower() not in _WORDS_TOO or begins and not anywhere):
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
_AGAIN = re.compile(r"\b(?:(?:you|u) (?:can|may)|(?:it'?s|its) (?:ok|okay|fine|alright)(?: (?:now|again))? to|feel free to) (?:\w+ ){0,2}?(?:mention|bring up|talk about) ([^.!?\n]{2,60})", re.I)
_WHO = re.compile(r"\b(?:ex|friend|husband|wife|boyfriend|girlfriend|partner|fianc[eé]e?|dad|father|mom|mum|mother|brother|sister|son|daughter|cousin|uncle|aunt|boss|named|called) ([^\W\d_]{3,})\b", re.I)


# "I'm Aria now. Never use my old name."
_OLD_NAME = re.compile(r"\b(?:never|don'?t|dont|do not|stop|no longer|not) (?:\w+ ){0,4}?(?:my |the )?(?:old name|dead ?name|birth name)\b|\b(?:never|don'?t|dont|do not|stop) (?:ever )?call(?:ing)? me ([^\W\d_]{2,})\b|\bnot ([^\W\d_]{2,}) (?:any ?more|any longer)\b"
                       r"|\b(?:i'?m|i am|(?:my )?name(?:'s| is)(?: now)?|call me) [^\W\d_]{2,}(?: now)?,? (?:and )?not ([^\W\d_]{2,})\b", re.I)
_CALLED = re.compile(r"^(?:(?:their |the user'?s |his |her |first |full )*name is(?: now)?|(?:is|are) (?:called|named)|goes by|prefers? (?:to be called|the name|being called)|wants? to be called) ([A-Z][^\W\d_]+)", re.I)


def is_their_name(fact: str) -> bool:
    return _CALLED.match(fact) is not None


# "Never call her Rohan again", "don't use her old name": somebody else's.
_NEVER_CALL = re.compile(r"\b(?:never|don['’]?t|dont|do not|stop|no longer)(?: ever)? (?:call(?:ing)? (?:him|her|them|my \w+) (?P<n>[^\W\d_]{2,})|(?:us(?:e|ing)|say(?:ing)?|writ(?:e|ing)) (?:(?:the|that|this) name (?P<n2>[^\W\d_]{2,})|(?:his|her|their|my \w+['’]?s) (?:old|dead|birth|former) ?name))\b", re.I)


def _not_that_name(name: str) -> None:
    """A name somebody close no longer goes by. Not one that is theirs now: "don't call her Priya, she hates it" would have
    taken Priya out of everything."""
    from ..cognition import side_by_side
    from . import service
    rows = [m for m in service.live(limit=5_000) if not m.get("superseded_by")]
    theirs = {w[1].split()[0] for m in rows if (w := side_by_side.somebody(m["text"]))}
    before = {c[2].lower().split()[0] for m in rows if (c := side_by_side.renamed(m["text"]))} | {r["detail"].get("before") for r in _renames()}
    old = ({name} if name else before if len(before) == 1 else set()) - theirs - _NO_NAME - {None}
    if not old or name and name not in before and not _somebody(name):
        return
    _keep("hush", sorted(old))
    for m in rows:
        if about(m["text"], old) and (text := without_old_names(m["text"])) != m["text"]:
            service.update(m["id"], text)


def _renames() -> "list[dict]":
    from . import folders
    return [a for a in folders.actions() if a["op"] == "rename" and a["undone_at"] is None]


def _known() -> "list[str]":
    from . import lately, service
    return [r["text"] for r in lately.rows()] + [f["text"] for f in service.live(limit=1_000) if not f.get("superseded_by")]


def _who(said: str, known: "list[str]") -> "set[str]":
    """Who is meant by "my dad" in it: his name, where something known says it, and the words for him."""
    keys = leave_alone.relatives(said)
    return {n for k in keys for n in leave_alone.names_of(k, known)} - _NO_NAME | {w for k in keys for w in leave_alone.words_for(k)} | leave_alone.groups_in(said)


def _meant(said: str, known: "list[str]", things: bool = True) -> "set[str]":
    """What is kept for "my dad", "riya" or "the bar exam": the names of somebody and the words for them, or a topic."""
    whose = re.search(r"['’]s\s+(?:(?:new|old|other|whole|stupid)\s+)*([^\W\d_]+)", said)
    if whose and whose.group(1).lower() not in _KIN and whose.group(1).lower() not in {"name", "family", "friends", "stuff", "things"} and things and (about_them := leave_alone.topic(said)):
        return {about_them}                 # "my dad's drinking": the rest of him may be spoken of
    found = set(names(said, known)) | _who(said, known) | {w.lower() for w in _WHO.findall(said)} - _NO_NAME
    return found or {t for t in [leave_alone.topic(said)] if t and things}


# "My boss yelled at me" has nobody called Yelled in it.
_DOES = re.compile(r"\w+(?:ed|ing|n['’]?t|ly)$|(?:says?|said|tells?|told|calls?|leaves?|left|comes?|came|goes|go|went|dies|got|gets|get|gives?|gave|takes?|took|makes?|made|keeps?|kept|knows?|knew|thinks?|thought|feels?|felt|forgets?|forgot|sees?|saw|hates?|loves?|likes?|"
                   r"wants?|needs?|hits?|hurts?|cries|drinks?|drank|drunk|eats?|ate|sleeps?|slept|works?|lives?|plays?|runs?|ran|writes?|wrote|reads?|sends?|sent|buys?|bought|pays?|paid|sells?|sold|brings?|brought|breaks?|broke|loses?|lost|finds?|found|does|did|seems?|looks?|might|may|must|"
                   r"back|there|then|too|both|together|alone|home|out|up|down|over|by|like|always|never|still|also|really|even|only|some|one|two|three|being|very|more|less|sick|mad|angry|sad|happy|fine|dead|gone|here|else)$", re.I)


def _somebody(word: str) -> bool:
    """Have they written of `word` as of a person? "Me and kiran broke up", and no line that is kept has his name."""
    if _DOES.match(word):
        return False
    w = re.escape(word)
    says = re.compile(rf"\b(?:me (?:and|n|&)|with|and|my (?:{'|'.join(_KIN)}|friend|best friend)) {w}\b(?! the\b)|\b{w} (?:and (?:i|me)|n me|broke up|said|told|called|texted|cheated|is my|was my|hates|loves|left me|died|passed away)\b", re.I)
    rows = db.connect().execute("SELECT text FROM messages WHERE role = 'user' AND text LIKE ? ORDER BY created_at DESC LIMIT 50", (f"%{word}%",))
    return any(says.search(r["text"]) for r in rows)


OLD_NAME = "~old name"              # beside the name itself, which is written nowhere they would have to read it


def wishes() -> "list[dict]":
    """What is never to be brought up, for the Memory screen, the newest first: one line for what was said at once."""
    groups: "dict[int, list[str]]" = {}
    for r in db.connect().execute("SELECT what, at_ms FROM memory_kept_out WHERE kind = 'hush' ORDER BY at_ms DESC, what"):
        groups.setdefault(r["at_ms"], []).append(r["what"])
    out = []
    for at, words in groups.items():
        kin = leave_alone.together({_KIN[w] for w in words if w in _KIN})
        names_ = [w[0].upper() + w[1:] for w in words if w not in _KIN and w not in leave_alone.GROUPS and w[0] != "~"]
        things = [leave_alone.in_words(w).replace("their ", "your ") for w in words if w[0] == "~"]
        text = "your old name" if OLD_NAME in words else " and ".join(f"your {k}" for k in kin) + (f" ({', '.join(names_)})" if kin and names_ else "") if kin else ", ".join(names_ + things)
        out.append({"id": at, "text": text[:1].upper() + text[1:], "at": at})
    return out


def take_back(wish_id: int) -> bool:
    """It may be brought up again. A fact that says the wish goes with it: the model would go on keeping to it."""
    from . import service
    words = {r["what"] for r in db.connect().execute("SELECT what FROM memory_kept_out WHERE kind = 'hush' AND at_ms = ?", (wish_id,))}
    if not words:
        return False
    for f in service.live(limit=5_000):
        if not f.get("superseded_by") and wish(f["text"]) and about(f["text"], words):
            service.forget(f["id"])
    with db.tx() as c:
        c.executemany("DELETE FROM memory_kept_out WHERE what = ? AND kind = 'hush'", [(w,) for w in words])
    return True


def names_kept_out() -> "set[str]":
    """All of them: what was forgotten and what is never to be mentioned."""
    return {r["what"] for r in db.connect().execute("SELECT what FROM memory_kept_out WHERE kind != 'chat'")}


def silenced(said: str = "") -> "set[str]":
    """The words of what is never to be mentioned, but for those in what the person has just written. Not what was
    forgotten: after "forget the Berlin trip", "Lives in Berlin" is still so."""
    hushed = {r["what"] for r in db.connect().execute("SELECT what FROM memory_kept_out WHERE kind = 'hush'")}
    keys = {_KIN[w] for w in hushed if w in _KIN}
    if not hushed or not said and not keys:
        return hushed
    known = _known()
    called = {k: leave_alone.names_of(k, known) - _NO_NAME for k in keys}
    hushed |= {n for names_ in called.values() for n in names_}             # also a name that came up since
    if not said:
        return hushed
    # "Dad", "father" and "Ramesh" are one: named by any of them, he is spoken of. And by "my parents", where it was them
    # who weren't to be mentioned.
    named = set()
    asked_for = {k for g in leave_alone.groups_in(said) & hushed for k in leave_alone.GROUPS[g].split()}
    for key in keys:
        all_of_him = leave_alone.words_for(key) | called[key]
        if about(said, all_of_him - {"family"}) and not leave_alone.speaks_of(key, said) or key in asked_for or leave_alone.speak_of_theirs(key, said):                   # not by "gifts for my family"
            named |= all_of_him
    return {w for w in hushed - named if not about(said, {w})}


def speaking_of(conversation_id: "str | None", turn_id: "str | None", text: str) -> str:
    """This message with the few before it in this chat: after "how is my dad doing?", "and what does he like?" is about
    him too, and he was unknown again. Only what came after they asked never to hear of him."""
    from ..chat import ephemeral
    silence = lambda t: leave_alone.wanted(t) is not None or wants_gone(t)          # noqa: E731
    if silence(text) or not conversation_id or ephemeral.is_incognito(conversation_id):
        return "" if silence(text) else text
    said = [text]
    for r in db.connect().execute("SELECT m.text FROM messages m JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ? AND m.role = 'user' AND t.id IS NOT ?"
                                  " ORDER BY t.seq_in_conversation DESC LIMIT 4", (conversation_id, turn_id)):
        if silence(r["text"] or ""):
            break
        said.append(r["text"] or "")
    return "\n".join(said)


def _with_kin(words: "set[str]") -> "set[str]":
    """ "Dad" is "father" too."""
    kin = {_KIN[w] for w in words if w in _KIN}
    return words | {w for w, k in _KIN.items() if k in kin}


# "Goes by Aria, not Arjun": then the old name stands beside the new one, and is said again.
_NOT_THE_OLD = r"\s*(?:[,;(]|\band\b|-|–|—)*\s*(?:and |who |she |he |they )?\b(?:not|formerly|previously|once|no longer|instead of|rather than|was|used to be|earlier|before that)\b (?:called |named |known as |by )?(?:the old name )?%s\b(?: any ?more| any longer| before| earlier| until (?:\w+ )?\d{4})?\)?"


def without_old_names(text: str) -> str:
    """A fact as it may be kept: without a name that isn't to be said, where it only says that it is over."""
    for word in silenced():
        if _CALLED.match(text) or re.search(r"\b(?:named?|goes by|called|formerly)\b", text, re.I):
            text = re.sub(_NOT_THE_OLD % re.escape(word), "", text, flags=re.I)
    return text


def rule(words: "set[str]") -> str:
    """For the model, where hiding what is known is not enough: with all lines on him gone, "gifts for my family" still
    had one for dad (2026-12-24). A name needs none: what isn't shown can't be said."""
    kin = leave_alone.together({_KIN[w] for w in words if w in _KIN})
    lines = [f"Doesn't want to hear about their {' or their '.join(kin)}, not even in passing, as in a list for the whole family."] if kin else []
    if things := sorted(leave_alone.in_words(w) for w in words if w[0] == "~"):
        lines.append(f"Doesn't want {' or '.join(things)} brought up.")
    return " ".join(lines)


def about(text: str, words: "set[str]") -> bool:
    if not words or not text:
        return False
    if any(w not in _WORDS_TOO or _as_a_name(w, text) for w in words & _words(text)) or any(leave_alone.speaks_of(w, text) for w in words if w in _KIN):
        return True
    return any(leave_alone.touches(w, text) if w[0] == "~" else _UNSPACED.search(w) is not None and w in text for w in words)


def wants_gone(text: str) -> bool:
    """Did the person ask for something to be forgotten, or not to be brought up?"""
    return _GONE.search(text or "") is not None


def _who_was_meant(said: "list[str]") -> "set[str]":
    """Him, of "never mention him again": the one person in the newest of these messages that speaks of anybody."""
    known = _known()
    there = names_in(known)
    for text in said:
        people = [{n for n in leave_alone.names_of(k, known)} - _NO_NAME | leave_alone.words_for(k) for k in leave_alone.relatives(text)]
        named = {w for w in names_in([text]) | {w for w in _words(text) - _NO_NAME - set(_KIN) if w in there or _somebody(w)} if not any(w in p for p in people)}
        people += [{n} for n in named]
        if people:
            return people[0] if len(people) == 1 else set()
    return set()


def heard(text: str, before: "list[str]" = ()) -> None:
    """ "Never bring up Kiran again", and "you can talk about Kiran again", as they say it, whatever the model makes of it.
    `before`: what they wrote just before in this chat, the newest first."""
    if not text or len(text) > 1_000:
        return
    if m := _OLD_NAME.search(text):
        # Only their own name, and only one that is known: "don't call me bro" is for the model.
        mine = {n.group(1).lower() for f in _known() if (n := _CALLED.match(f))}
        said = next((g.lower() for g in m.groups() if g), None)
        old = mine if said is None else mine & {said}
        new = {w.lower() for w in re.findall(r"\b(?:i'?m|i am|(?:my )?name(?:'s| is)(?: now)?|call me) ([^\W\d_]{2,})", text if said is None else text.replace(m.group(0), " ", 1), re.I)}
        _keep("hush", [*sorted(old - new), OLD_NAME] if old - new else [])
    if m := _NEVER_CALL.search(text):
        _not_that_name((m["n"] or m["n2"] or "").lower())
    if wish_ := leave_alone.wanted(text):
        from . import lately
        found = sorted(_meant(wish_[0], _known(), things=wish_[1]))
        _keep("hush", found)
        lately.forget_about(found, tender=True)
    elif (up_to := leave_alone.of_him(text)) is not None:
        from . import lately
        found = sorted(_who_was_meant([up_to, *before]))
        _keep("hush", found)
        lately.forget_about(found, tender=True)
    elif m := _AGAIN.search(text):
        again(" ".join([m.group(1), *_who(m.group(1), _known())]))


_WISH = re.compile(r"\b(?:does(?:n['’]?t| not)|do(?:n['’]?t| not)|never|no longer|prefers? not|(?:would|['’]d) rather not|wants? no|asked not) (?:\w+[ ,]+){0,8}?(?:mention\w*|brought up|bring\w* up|(?:talk\w*|hear\w*|spoken|speak\w*) (?:about|of)|reminded (?:of|about))\b"
                   r"|\b(?:never|not) (?:to )?(?:be )?(?:mentioned|brought up|talked about|spoken of)\b|\boff[- ]limits\b", re.I)


def wish(fact: str) -> bool:
    """Is this fact such a wish? "Does not want their father mentioned"."""
    return _WISH.search(fact or "") is not None and leave_alone.holds_always(fact)


def wished(fact: str) -> None:
    """The model has put it in a fact, whatever language they said it in: held from then on like one said in English."""
    if wish(fact):
        from . import lately
        found = sorted(_meant(_wished_of(fact), _known()))
        _keep("hush", found)
        lately.forget_about(found, tender=True)


def no_longer_wished(fact: str) -> None:
    """The person took that fact out."""
    if wish(fact):
        again(" ".join([fact, *_meant(_wished_of(fact), _known())]))


_OF_WHAT = (re.compile(r"\b(?:mention(?:ed|s|ing)?|bring(?:ing)? up|(?:talk|hear|speak)(?:ing)? (?:anything )?(?:about|of)|spoken of|be(?:ing)? reminded (?:of|about)|mention of) (?P<a>[^.;,]{2,60})", re.I),
            re.compile(r"\b(?:wants?|likes?) (?P<a>[^.;,]{2,50}?) (?:to be |being )?(?:never |not |ever )?(?:mentioned|brought up|talked about|discussed|spoken of)\b", re.I),
            re.compile(r"^(?P<a>[^.;,]{2,50}?) (?:is|are) (?:off[- ]limits|never to be|not to be)\b", re.I))


def _wished_of(fact: str) -> str:
    """ "their father" of "Does not want their father mentioned or brought up", as "my father"."""
    found = [m.group("a") for r in _OF_WHAT if (m := r.search(fact)) and not re.match(r"(?:or|and|again|any ?more|to|by|in|at)\b", m.group("a"), re.I)]
    said = re.split(r"\s+(?:or|and|at all|again|any ?more|ever|unless|because|when|in)\b", found[-1] if found else fact)[0]
    return re.sub(r"\b(?:their|his|her|the user['’]s)\b", "my", said, flags=re.I)


def _now() -> int:
    return int(time.time() * 1000)


def _keep(kind: str, what: "list[str]") -> None:
    if what:
        now = _now()                        # one wish, one time: that is how the Memory screen puts it together again
        with db.tx() as c:
            c.executemany("INSERT INTO memory_kept_out (what, kind, at_ms) VALUES (?,?,?) ON CONFLICT(what) DO UPDATE SET at_ms = excluded.at_ms,"
                          " kind = CASE WHEN kind = 'hush' THEN kind ELSE excluded.kind END",
                          [(w, kind, now) for w in what])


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
    first = names_in([query], anywhere=True)            # of "Taylor Swift" the first
    asked = _words(query) - {w.lower() for w in _WORD.findall(query) if w[0].isupper()} - (_NO_NAME - _WORDS_TOO) - set(_KIN) | first
    named = names_in(facts) | first
    plain = {w for w in asked if w.upper() == w.lower() and any(w in f for f in facts)}
    return sorted(asked & named | plain | {w for w in asked - named - plain if _somebody(w)})


def forgotten(query: str, facts: "list[str]" = (), people: "set[str]" = frozenset()) -> "list[str]":
    """They asked to forget `query`, and these facts went for it; `people`: who that is ("my ex"). Returns the names that
    aren't brought up any more."""
    from . import lately
    found = sorted({*names(query, [*facts, *(r["text"] for r in lately.rows())]), *people} - set(_KIN))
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


def loaded(said: str = "") -> "Callable[[str, str], bool]":
    """hides(), for many lines at once: what was forgotten is looked up here, once. `said`: what the person is speaking
    of. Somebody never to be mentioned is spoken of when they name him; what was forgotten stays so."""
    from . import service
    conn = db.connect()
    rows = conn.execute("SELECT what, kind, at_ms FROM memory_kept_out").fetchall()
    # And a chat held with memory switched off: "nothing of this" was meant, however it was said.
    off = {r[0] for r in conn.execute("SELECT conversation_id FROM conversation_memory_off")}
    chats, names = {r["what"] for r in rows if r["kind"] == "chat"} | off, {r["what"]: r["at_ms"] for r in rows if r["kind"] != "chat"}
    if said:
        quiet = silenced(said)
        names = {n: at for n, at in names.items() if n in quiet or not any(r["what"] == n and r["kind"] == "hush" for r in rows)}
    # A fact taken out on the Memory screen, or one without a name in it: what says the same.
    facts = [f for m in conn.execute("SELECT text FROM memories WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC LIMIT 300")
             if len(f := service._stems(m["text"], drop_stop=True) - _FORM) >= 2]
    from . import erasing
    erased = erasing.marks()                # and what is erased by now, by its marks

    @cache
    def talked_again(conversation_id: str, name: str) -> bool:
        # As a word: "li" is also in "like".
        return any(about(r["text"], {name}) for r in conn.execute(
            "SELECT m.text FROM messages m JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ? AND lower(m.text) LIKE ? AND m.created_at > ? LIMIT 200",
            (conversation_id, "%" if name[0] == "~" else f"%{name[:5]}%", names[name] + SAME_BREATH_MS)))

    def hidden(conversation_id: str, text: str) -> bool:
        if conversation_id in chats:
            return True
        if any(about(text, {n}) and not talked_again(conversation_id, n) for n in names):
            return True
        said = service._row_stems(text) if facts or erased else frozenset()
        if any(len(f & said) >= max(2, 0.75 * len(f)) for f in facts):
            return True
        marked = erasing.marks_of(said) if erased else frozenset()
        return any(len(f & marked) >= max(2, 0.75 * len(f)) for f in erased)
    return hidden


_FORM = frozenset("their they has have live lives name call".split())
