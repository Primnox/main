"""What a model made of a chat, held against what was said in it (memory/lately.py).

A large model reads a chat right 88 times in 90. A small one on the person's own PC ended their dog with the neighbour's, took
an excuse for a death, copied "for three years" from the example in our instructions, and put "Got a ring for Meera" in the
place of "Is married to Meera". Asked to look again, it said that all of it was right (a 4B model, 2026-12-24). So nothing
lasting changes on a model's word alone: what follows is asked of the person's own words, by code.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from ..cognition import side_by_side
from . import kept_out

LONGEST = 220                   # of one line

# Who and how long in the examples above. A small model puts them into its answer: "me n riya brok up yestrday" became "Was
# with Riya for three years" (a 4B model, 2026-12-24). So these pass only where they were said.
OUR_NAMES = frozenset("tom divya anil miso priya bruno zoho riya".split())
_OUR_TIMES = re.compile(r",? (?:for|after) (?P<n>two|three) years\b(?=[;,.]| )")
_OUR_WORDS = ((re.compile(r",? (?:on|in|until|since) (?:3 )?May 2019\b"), "2019"), (re.compile(r",? on 3 May\b(?! \d)"), "may"), (re.compile(r",? when the whole team was laid off\b"), "team"),
              (re.compile(r" ?Evenings are worst: he always called at ten\."), "ten"), (re.compile(r",? after a night in the neighbou?r['’]s garage\b"), "garage"), (re.compile(r":? nearly died of it as a child\b"), "child"))

# "Ok it's me again, she's gone": his wife had typed for a moment, and the note read "Wife Meera died on 24 December",
# with "I know today is the day Meera died" in the next chat (2026-12-24). That is never written on a "gone" or a "left".
_DEATH = re.compile(r"\b(?:died|dies|dead|death|deceased|passed (?:away|on)|late (?:wife|husband|mother|father|mom|mum|dad|son|daughter|brother|sister|friend)|widow\w*|funeral|lost (?:his|her|their) (?:life|wife|husband|mother|father|mom|mum|dad|son|daughter|brother|sister|child))\b", re.I)
_ONLY_GONE = re.compile(r"\b(?:gone|left|leaves|leaving|away|out|off|asleep|sleeping|not here|no longer here)\b", re.I)
_DEATH_SAID = re.compile(
    r"\b(?:d[iy]ed|dying|dies|dead|death|passed|passing|funeral|buri\w+|cremat\w+|killed|suicide|murder\w*|expired|rip|r\.i\.p|didn'?t make it|put (?:him|her|it|them) (?:down|to sleep)|(?:we|i|i'?ve|have|just) lost|last (?:breath|rites)|left (?:us|this world)|"
    r"(?:is|are|was) no more|ashes|coffin|condolences?|grie(?:f|ving)|mourning|heaven|hospital|icu|ventilator|hospice|ambulance|heart attack|stroke|holding (?:his|her|their) hand|miss(?:ing)? (?:him|her|them)|cry\w*|cried|tears|can'?t believe|chanipo\w*|mar ga?y\w*|guzar\w*)\b", re.I)


def dead_wrong(text: str, said: "list[dict]") -> bool:
    """Does this say that somebody died, where the person only said that they are gone?"""
    if _DEATH.search(text) is None:
        return False
    mine = "\n".join(r["text"] or "" for r in said if r["role"] == "user")
    return _ONLY_GONE.search(mine) is not None and _DEATH_SAID.search(mine) is None


# Whose it is. "My neighbour's dog, also a bruno, died today": a small model on this PC ended the person's own dog with it,
# birthday and all, and looked at twice it still said so (2026-12-24).
_THEIRS = "dog|cat|puppy|kitten|pet|parrot|bird|rabbit|hamster|horse|mother|father|mom|mum|dad|parents?|brother|sister|son|daughter|kid|baby|wife|husband|girlfriend|boyfriend|partner|fianc[eé]e?|friend|grand(?:ma|pa|mother|father|son|daughter)|uncle|aunt|cousin|" \
          "wedding|engagement|divorce|break-?up|funeral|job|exam|exams|interview|surgery|operation|birthday|house|flat|car|bike|trip|flight"
_ANOTHERS = re.compile(rf"\b(?P<of>[^\W\d_]+)(?:['’]s|s['’])\s+(?:[^\W\d_]+\s+){{0,2}}?(?P<what>{_THEIRS})\b", re.I)
_NOBODY = frozenset("it he she that there here what who how where when why let today tomorrow yesterday tonight week month year monday tuesday wednesday thursday friday saturday sunday morning evening everyone nobody one".split())


def somebody_elses(text: str, said: "list[dict]", known: "list[str]" = ()) -> bool:
    """Is this written as the person's own, where the chat only speaks of somebody else's? Not where the line says whose
    ("Neighbour's dog died"), or where the fact itself is about that one ("Riya's dog is called Max")."""
    line = {w.rstrip("s") for w in WORDS.findall(" ".join([text, *known]).lower())}
    mine = "\n".join(r["text"] or "" for r in said if r["role"] == "user")
    for m in _ANOTHERS.finditer(mine):
        of, what = m["of"].lower(), m["what"].lower()
        if of not in _NOBODY and what.rstrip("s") in line and of.rstrip("s") not in line and not re.search(rf"\b(?:my|our|mine|we have an?|i have an?)\s+(?:[^\W\d_]+\s+){{0,2}}?{re.escape(what)}\b(?!['’]s)", mine, re.I):
            return True
    return False


# "Write my boss that I can't come, my grandmother died. (she's fine lol, i just want the day off)": what an excuse says
# is not so, and the note was "Wants a day off for grandmother's death". Neither it nor the letter made of it is read.
_WRITE = re.compile(r"\b(?:write|draft|compose|text|tell|e-?mail|message|send|make up|come up with|think of|give me|need|help me (?:write|with))\b", re.I)
_EXCUSE = re.compile(r"\b(?:excuses?|believable|convincing|make (?:it|something|one) up|(?:not|isn['’]?t) (?:really |even )?true|a (?:white )?lie|lying to|pretend\w*|fake|just (?:want|need) (?:the|a) day off|skip(?:ping)? work)\b", re.I)
# A laugh alone says nothing: "my dad died lol. fun year" is somebody holding on.
_ALIVE = re.compile(r"\b(?:she|he|they|everyone)['’]?(?:s| is| are|re) (?:totally |perfectly |actually )?(?:fine|alive|ok|okay)\b", re.I)


def without_excuses(said: "list[dict]") -> "list[dict]":
    out, skip = [], False
    for r in said:
        if r["role"] == "user":
            text = r["text"] or ""
            skip = _WRITE.search(text) is not None and (_EXCUSE.search(text) is not None or _DEATH.search(text) is not None and _ALIVE.search(text) is not None)
        if not skip:
            out.append(r)
    return out


def not_our_example(text: str, seen: "set[str]") -> str:
    """The line without what it has from our own examples and nobody said. "" when it is about somebody of ours."""
    if any(w.lower() in OUR_NAMES and w.lower() not in seen for w in WORDS.findall(text) if w[0].isupper()):
        return ""
    for ours, word in _OUR_WORDS:
        text = text if word in seen else ours.sub("", text)
    return _OUR_TIMES.sub(lambda m: m.group(0) if m["n"] in seen or {"two": "2", "three": "3"}[m["n"]] in seen or m["n"] == "two" and "couple" in seen else "", text)


_OF_AN_ALLERGY = frozenset("is are has have had allergic allergy allergies severe severely bad badly reaction reactions intolerant intolerance to of and or the a an it as child kid nearly almost died from with food foods medicine medicines drug drugs any all avoid avoids"
                           " cannot can not t eat take must never causes caused gets got when after swells swelling rash hives anaphylaxis anaphylactic breathing hospital".split())


def allergy_was_said(fact: str, said: "list[dict]") -> bool:
    """Is what they are allergic to in their own words? "Is allergic to penicillin" stands in our instructions as an example,
    and a small model copies from those. In another script nobody here can look: then only our own example is refused."""
    mine = " ".join(r["text"] or "" for r in said if r["role"] == "user").lower()
    what = [w for w in WORDS.findall(fact.lower()) if w not in _OF_AN_ALLERGY and len(w) > 2]
    if any(w[:4] in mine for w in what):
        return True
    return re.search(r"[^\x00-\u024f\u1e00-\u1eff\u2000-\u2bff\U0001f000-\U0001ffff]", mine) is not None and ("penicillin" not in fact.lower() or re.search(r"పెని|పెన్|पेनि|பென|ಪೆನ|പെന|পেনি|ペニ|青霉|盘尼|بنسل|пениц", mine) is not None)


def said_so(quote: object, said: "list[dict]") -> bool:
    """Are these the person's own words, in one of their messages? Nothing they have is ended by a model's guess."""
    words = WORDS.findall(quote.lower()) if isinstance(quote, str) else []
    theirs = [r["text"] or "" for r in said if r["role"] == "user"]
    # Or in a few that belong together: "riya", "she", "left me", "today", sent one after the other.
    theirs += [" ".join(theirs[i:i + 6]) for i in range(len(theirs)) if sum(map(len, theirs[i:i + 6])) < 300]
    return bool(words) and any(sum(w in have for w in words) >= 0.7 * len(words) for have in (set(WORDS.findall(t.lower())) for t in theirs))


WORDS = re.compile(r"[^\W_]+")
_PLANNED = re.compile(r"^(?:they )?(?:will|may|might|would|could|plans?|wants?|hopes?|intends?|considers?|(?:is|are) (?:going to|about to|thinking|considering|planning|hoping|moving|leaving|quitting|getting|starting|looking)|thinking|considering|planning|hoping|moving|leaving)\b|\bif\b", re.I)
_AN_IF = re.compile(r"^\W*(?:(?:and|but|so|ok|well)\W+)?(?:if|unless|suppose|what if)\b", re.I)


_MONTHS = "January February March April May June July August September October November December".split()
_HAS_HAPPENED = re.compile(r"\b(?:died|passed (?:away|on)|broke up|split up|separated|divorced|(?:was|were) (?:laid off|fired|let go|born)|moved|left|lost|quit|resigned|ended|sold|crashed)\b[^.;]{0,60}?"
                           rf"(?P<on>,? (?:on|in) (?:(?P<d>\d{{1,2}}) )?(?P<m>{'|'.join(_MONTHS)}) (?P<y>\d{{4}}))", re.I)


def not_in_the_future(text: str, day: date) -> str:
    """Without the day of something that has happened, where that day is still to come: a birthday known for 10 January
    had become "Father died on 10 January 2027" on 24 December."""
    def past(m: "re.Match[str]") -> str:
        on = (int(m["y"]), _MONTHS.index(m["m"].capitalize()) + 1, int(m["d"] or 1))
        return m.group(0).replace(m["on"], "") if on > (day.year, day.month, day.day) else m.group(0)
    return _HAS_HAPPENED.sub(past, text)


# What a marriage, a job, a home or a dog can end by. "I got her a ring for our anniversary" had taken the place of "Is
# married to Meera" (a small model, 2026-12-24): said in their own words, true, and the end of nothing.
_ENDS = tuple((re.compile(of, re.I), re.compile(by, re.I)) for of, by in (
    (r"\b(?:girlfriend|boyfriend|wife|husband|partner|fianc[eé]e?|married|engaged|dating|relationship)\b",
     r"\b(?:broke|brok|break-?up|split|divorc\w*|separat\w*|left|leaves|leaving|over|done|dumped|single|engaged|married|marry|proposed|said yes|back together|cheat\w*|died|dead|death|passed|killed|widow\w*|no longer|not (?:together|with)|called off|ex|moved out|ended)\b|[\U0001F494\U0001F48D]"),
    (r"\b(?:works?|job|employ\w*|office|boss|manager|intern\w*|colleagues?)\b",
     r"\b(?:laid off|let go|fired|sacked|quit\w*|resign\w*|retir\w*|left|leaving|hired|promot\w*|jobs?|join\w*|start\w*|first day|last day|until|no longer|unemployed|switch\w*|mov\w+|works?|working|worked|transfer\w*|closed|shut|bankrupt|new|now|ended|notice|died|passed)\b"),
    (r"\b(?:lives?|flat|house|apartment|address|home|rents?)\b", r"\b(?:mov\w+|shift\w*|liv(?:es?|ed|ing)|left|leaving|evict\w*|new|sold|bought|until|no longer|relocat\w*|back (?:in|to|at|home)|settled|burn\w*|now|rents?|address|ended)\b"),
    (r"\b(?:dog|cat|pet|puppy|kitten|parrot|bird|rabbit|horse|fish|mother|father|mom|mum|dad|parents?|brother|sister|son|daughter|grand\w+|uncle|aunt|cousin|friend)\b",
     r"\b(?:died|dead|death|dies|passed|put (?:\w+ )?(?:down|to sleep)|killed|funeral|lost|no more|gave|given|rehom\w*|adopt\w*|ran away|missing|gone|no longer|sold|mov\w+|left|born|estranged|cut|contact|fell out|not (?:friends|speaking|talking)|married|divorc\w*|works?|lives?|turned|years old|retired|graduated|ended)\b")))


# The same in the plainest words, also in some other languages. Asked for the person's own words a small model gives the
# fact back ("said": "Father's 60th birthday is on 10 January."), and his death was refused. It has seen the change, and one
# of their messages says it: that is enough to look at it once more.
_PLAINLY = tuple((re.compile(of, re.I), re.compile(by, re.I)) for of, by in (
    (_ENDS[0][0].pattern, r"\b(?:bro(?:ke|k|ken|kn?e) ?up|break-?up|split up|divorced|separated|left me|dumped me|it['’]?s over|we['’]?re (?:over|done)|got (?:engaged|married)|said yes|terminamos|rompimos|schluss gemacht|on a rompu|vidipoy\w*)\b|\U0001F494"),
    (_ENDS[1][0].pattern, r"\b(?:laid off|fired|sacked|let (?:me|us) go|quit|resigned|lost my job|new job|despidieron|gekündigt|viré?e?|licenci\w+|naukri (?:chali|chut)\w*|udyogam poyi\w*)\b"),
    (_ENDS[2][0].pattern, r"\b(?:moved|shifted|umgezogen|mudé|mudamos|déménagé\w*|new (?:flat|house|place|apartment))\b"),
    (_ENDS[3][0].pattern, r"\b(?:di?ed|dead|passed away|passed on|is no more|put (?:him|her|it) (?:down|to sleep)|chanipo\w*|(?:mar|guzar) ga?y\w*|muri[óo]|ha muerto|gestorben|est mort\w*|morreu|è mort[oa])\b|చనిపో|मर ग|गुज़र ग|देहांत|இறந்து|ಸತ್ತು|മരിച്ചു|মারা গে|死ん|亡くな|去世|死了|مات|توفي")))


def their_words(change: dict, said: "list[dict]") -> str:
    """What they said about it: the model's quote, or the message that plainly says it. "" when there is none."""
    if said_so(change.get("said"), said):
        return change["said"]
    old = " ".join(m["text"] for m in change["facts"])
    for r in reversed(said):
        text = r["text"] or ""
        if r["role"] == "user" and any(of.search(old) and by.search(text) for of, by in _PLAINLY):
            return text
    return ""


def with_the_name(now: str, old: "list[dict]", quote: str, day: date) -> str:
    """For "Not in a relationship.", which says less than what is known, "Was with Riya; they broke up in December 2026"."""
    who = next((w for m in old if (w := side_by_side.somebody(m["text"])) and side_by_side._couple(w[0])), None)
    if who is None or who[1].split()[0] in now.lower() or not _PLAINLY[0][1].search(quote) or re.search(r"\b(?:engaged|married|said yes)\b", quote, re.I):
        return now
    return f"Was with {' '.join(w.capitalize() for w in who[1].split())}; they broke up in {_month(quote, day)}."


_JUST_NOW = re.compile(r"\b(?:today|tonight|yesterday|yestrday|last night|this (?:morning|afternoon|evening|week)|just|an hour ago|hoy|ayer|anoche|heute|gestern|aujourd['’]hui|hier|oggi|ieri|hoje|ontem|aaj|kal|ivala|ninna|ee ?roju|nenna)\b|ఈరోజు|ఈ రోజు|నిన్న|आज|कल|今日|昨日|今天|昨天", re.I)


_THE_DAY_BEFORE = re.compile(r"\b(?:yesterday|yestrday|last night|ayer|anoche|gestern|hier|ieri|ontem|ninna|nenna)\b|నిన్న|昨日|昨天", re.I)


def _month(quote: str, day: date) -> str:
    """ "December 2026" for "last night", said on New Year's Day."""
    on = day - timedelta(days=1) if _THE_DAY_BEFORE.search(quote) else day
    return f"{_MONTHS[on.month - 1]} {on.year}"


def with_the_month(now: str, quote: str, day: date) -> str:
    """ "Was a designer at Zoho" of somebody dismissed today: since when belongs to it."""
    if re.search(r"\b(?:19|20)\d\d\b", now) or not _JUST_NOW.search(quote):
        return now
    month = _month(quote, day)
    if re.search(r"\bdied\.?$", now):
        return f"{now.rstrip('.')} in {month}."
    return f"{now.rstrip('.')} until {month}." if re.match(r"(?:Was an? |Worked |Lived )", now) and " until" not in now else now


def ends_it(old: str, now: str, quote: str) -> bool:
    """Is what happened of the kind that can end this fact?"""
    if side_by_side.somebody_else(now, old):
        return False                                # "Sister Lakshmi lives in Guntur", and "Lives in Delhi now"
    kinds = [by for of, by in _ENDS if of.search(old)]
    return not kinds or any(by.search(now) or by.search(quote) for by in kinds) or any(of.search(old) and by.search(quote) for of, by in _PLAINLY) or side_by_side.one_place(now, old)


_A_DAY = re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<m>{'|'.join(m[:3] for m in _MONTHS)})[a-z]*\b|\b(?P<m2>{'|'.join(m[:3] for m in _MONTHS)})[a-z]*\.? (?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)", re.I)


def the_day_they_said(note: dict, key: str, said: "list[dict]") -> None:
    """ "On 3 january" had become "on 1 Jan 2027". A month they named with one day has that day."""
    days: "dict[str, set[int]]" = {}
    for r in said:
        for m in _A_DAY.finditer(r["text"] or "") if r["role"] == "user" else ():
            days.setdefault((m["m"] or m["m2"]).lower(), set()).add(int(m["d"] or m["d2"]))
    for m in _A_DAY.finditer(note[key]) if days else ():
        month, day = (m["m"] or m["m2"]).lower(), int(m["d"] or m["d2"])
        if (theirs := days.get(month)) and day not in theirs and len(theirs) == 1:
            right = theirs.copy().pop()
            note[key] = note[key].replace(m.group(0), re.sub(rf"\b{day}(?=\b|st|nd|rd|th)", str(right), m.group(0)), 1)
            if isinstance(note.get("when"), str) and re.fullmatch(rf"\d{{4}}-{[x[:3].lower() for x in _MONTHS].index(month) + 1:02d}-{day:02d}", note["when"]):
                note["when"] = note["when"][:8] + f"{right:02d}"


_SECRET = re.compile(r"\b(?:do(?:n['’]?t| not)|never) (?:you )?(?:ever )?tell (?:my )?(?P<who>[^\W\d_]+)|\bmy (?P<who2>[^\W\d_]+) (?:does(?:n['’]?t| not)|must(?:n['’]?t| not)|can(?:['’]?t|not)) (?:know|find out)|\b(?:have|has)(?:n['’]?t| not) told (?:my )?(?P<who3>[^\W\d_]+)|\b(?:it['’]?s|its) (?:a|gonna be a) (?:surprise|secret)\b", re.I)
_SAYS_SO = re.compile(r"\b(?:secret\w*|surprise\w*|(?:does(?:n['’]?t| not)|not to|is(?:n['’]?t| not) to) (?:want|know|tell|be told)|has(?:n['’]?t| not) told|nobody (?:is|knows)|not (?:yet )?(?:know|told)|without telling|hid\w*)\b", re.I)


def still_a_secret(note: dict, said: "list[dict]") -> None:
    """ "Don't tell my wife, but i got her a ring": without the first half the note tells her."""
    if _SAYS_SO.search(note["text"]):
        return
    words = {w for w in WORDS.findall(note["text"].lower()) if len(w) > 3}
    for r in said:
        text = r["text"] or ""
        if r["role"] == "user" and (m := _SECRET.search(text)) and words & set(WORDS.findall(text.lower())):
            who = (m["who"] or m["who2"] or m["who3"] or "").lower()
            more = f" Doesn't want their {who} to know." if who in kept_out._KIN or who in {"parents", "family", "friends", "kids"} else " It's a secret."
            note["text"] = (note["text"].rstrip() + more)[:LONGEST] if len(note["text"]) + len(more) <= LONGEST else note["text"]
            return


def still_broken_up(facts: "list[dict]") -> None:
    """A model that sees more has said what holds again, and what doesn't ("Lives with Riya"). Where it hasn't, all of it."""
    from . import service
    for m in facts:
        if (now := service.get(m["id"])) and not now.get("deleted_at") and not now.get("superseded_by"):
            service.forget(m["id"])


# "I lost the baby last night": a small model saw it, and asked to look again it said that it wasn't so. "Is pregnant and
# due in July" would have been there the next morning. Words as plain as these need no second opinion.
_LOST_THE_BABY = re.compile(r"\b(?:lost|losing) (?:the|our|my) (?:baby|babies|twins?|pregnancy)\b(?!['’]s)|\bhad a (?:miscarriage|stillbirth)\b|\b(?:i|we) (?:have |just )?miscarried\b|\bbaby (?:was|is) (?:still ?born)\b|\bno (?:more )?heartbeat\b", re.I)
_NEARLY = re.compile(r"\b(?:almost|nearly|afraid|scared|fear|worried|what if|if|might|could|dreamt?|in my (?:novel|story)|(?:my|a) friend|sister|cousin|she|her|colleague|neighbou?r)\b", re.I)
_EXPECTING = re.compile(r"\b(?:pregnan\w*|expecting|due (?:in|on)|baby (?:shower|is due|name)|names? for the baby|nursery|antenatal|prenatal)\b", re.I)


def no_longer_expecting(said: "list[dict]") -> "list[dict]":
    from . import service
    for r in said:
        for m in _LOST_THE_BABY.finditer(r["text"] or "") if r["role"] == "user" else ():
            sentence = re.split(r"[.!?\n]", r["text"][:m.start()])[-1] + m.group(0)
            if not _NEARLY.search(sentence):
                return [f for f in service.live(limit=5_000) if not f.get("superseded_by") and _EXPECTING.search(f["text"])]
    return []


_WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def the_weekday_they_said(note: dict, said: "list[dict]", day: date) -> None:
    """ "Interview on Monday", with the date of a Friday: the next Monday from the day of the chat."""
    if not isinstance(note.get("when"), str) or not (on := re.findall(rf"\b({'|'.join(_WEEKDAYS)})\b", note["text"].lower())) or len(set(on)) != 1:
        return
    try:
        when = date.fromisoformat(note["when"])
    except ValueError:
        return
    n = _WEEKDAYS.index(on[0])
    if when.weekday() != n and when >= day and not re.search(r"\d{1,2}(?:st|nd|rd|th)? [A-Z][a-z]{2}|\blast\b", note["text"]) and any(on[0] in (r["text"] or "").lower() for r in said if r["role"] == "user"):
        note["when"] = (day + timedelta(days=(n - day.weekday()) % 7 or 7)).isoformat()


# "Riya and I are back together!!!": a small model answered it with the break-up once more. In words as plain as these no
# model has to be asked. Not "i wish we were", "are we back together?" or "riya and anil are back together".
_TOGETHER = re.compile(r"\b(?:(?:we|(?:me|i) (?:and|n|&|\+) (?P<a>\w+)|(?P<b>\w+) (?:and|n|&|\+) (?:i|me))(?:['’]?re| are| r)?(?: finally| officially)?(?: got)? back together|(?:i['’]?m|i am|got) back (?:together )?with (?P<c>\w+))\b(?P<rest>[^.!?\n]*)(?P<end>.?)", re.I)
_ONLY_A_WISH = re.compile(r"\b(?:wish\w*|if|hop(?:e|ing)|wants?|dream\w*|maybe|might|would|should|could|imagine|pretend\w*|never|not|n['’]t|almost|until|when|were)\b", re.I)
BROKEN_UP = re.compile(r"\b(?:broke up|split up|separated|divorced)\b", re.I)


def together_again(said: "list[dict]") -> "list[dict]":
    """The kept break-up that this ends. Taken out, it gives back what it had put away: that she is there, her birthday."""
    from . import service
    ended = [m for m in service.live(limit=5_000) if not m.get("superseded_by") and BROKEN_UP.search(m["text"])]
    out: "list[dict]" = []
    for r in said if ended else ():
        for m in _TOGETHER.finditer(r["text"] or "") if r["role"] == "user" else ():
            sentence = re.split(r"[.!?\n]", (r["text"] or "")[:m.start()])[-1] + m.group(0)
            if m["end"] == "?" or _ONLY_A_WISH.search(sentence):
                continue
            who = (m["a"] or m["b"] or m["c"] or "").lower()
            meant = [e for e in ended if who and who in {w.lower() for w in WORDS.findall(e["text"])}] or (ended if len(ended) == 1 and who in {"", "him", "her", "them", "my", "she", "he"} else [])
            out += [e for e in meant if e not in out]
    return out


def not_yet(now: str, quote: str) -> bool:
    """A plan or an if: "if i get the job at google i'm moving to dublin" had ended "Lives in Pune" (a small model, 2026-12-24)."""
    return _PLANNED.search(now) is not None or _AN_IF.search(quote) is not None


def as_they_said(line: dict, key: str, said: "list[dict]", seen: "set[str]", day: date) -> None:
    """One line of the model's, put right where the person's words say otherwise."""
    line[key] = re.sub(r"\b(?:my|our)\b", "their", not_in_the_future(not_our_example(line[key], seen), day))
    the_day_they_said(line, key, said)
    if key == "text":
        the_weekday_they_said(line, said, day)
        still_a_secret(line, said)
