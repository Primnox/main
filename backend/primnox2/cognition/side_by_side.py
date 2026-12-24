"""Can two memories both be true? "Has a daughter named Asha" and "Has a daughter named Mira" can.

`cognition/conflict.py` takes two sentences that share most of their words for one fact with a new value. It was measured on
what people say of themselves ("I drink coffee"), and memories have long been kept without a subject: "Drinks coffee", "Has a
daughter named Mira", "Friend Anil works at Zoho". There the shared words are the shape and not the fact. A second daughter
retired the first, a second friend at Zoho the first, a red Swift a daughter named Ruby (two programming languages): of 103
everyday pairs 54 lost one that still held (2026-12-24). A model puts them back, where one can be asked. Offline, or with a
provider the memory agent can't use, nobody did, and nobody is told that a daughter has been forgotten.

What stays beside its successor costs a line in the prompt. What goes wrongly is gone. So the word rules may retire a memory
only where it plainly is one place with another value in it, and `both_hold` says where it isn't.
"""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache

# ── how a memory begins ──────────────────────────────────────────────────────
_SUBJECT = re.compile(r"^(?:(?:actually|also|oh|well|so|ok|okay|update|correction)\b[\W_]*)*(?:(?:the )?user\b|they\b|he\b|she\b|we\b|i\b)?(?P<short>['’](?:m|ve|re|s|d|ll))?\s*", re.I)
_ADVERBS = re.compile(r"^(?:(?:really|also|now|still|currently|just|always|often|usually|sometimes|mostly|mainly|recently|already|never|no longer|not|absolutely|especially|particularly|ha(?:s|ve) been|ha(?:s|ve)(?= \w+ed\b))\s+)+(?=[a-z])", re.I)
_NOT = re.compile(r"\b(?:not|never|no|nobody|nothing|cannot|without)\b|n['’]t\b|\bno longer\b", re.I)
# It says that something changed: then the rules in conflict.py decide, as ever.
_CHANGED = re.compile(r"\b(?:now|nowadays|these days|instead|any ?more|any longer|no longer|no more|switched|switching|changed|moved|replaced|swapped|upgraded|went back|used to|stopped|quit|gave up|given up|dropped|ditched|from now on|rather than)\b", re.I)
_MORE = re.compile(r"\b(?:also|as well|another|a second|a third|additionally|besides|in addition|on top of that|both)\b|\btoo\b(?!\s+\w)", re.I)
_LETTER = r"[^\W\d_]"
_IRREGULAR = {"has": "have", "had": "have", "is": "be", "are": "be", "am": "be", "was": "be", "were": "be", "does": "do", "did": "do", "goes": "go", "went": "go", "gave": "give", "got": "get", "met": "meet",
              "lent": "lend", "lost": "lose", "won": "win", "paid": "pay", "bought": "buy", "sold": "sell", "saw": "see", "knew": "know", "spoke": "speak", "wrote": "write", "taught": "teach", "grew": "grow", "kept": "keep",
              "left": "leave", "drank": "drink", "ate": "eat", "drove": "drive", "took": "take", "made": "make", "found": "find", "ran": "run", "swam": "swim", "sang": "sing", "broke": "break", "fell": "fall", "read": "read", "tries": "try",
              "studies": "study", "studied": "study", "worries": "worry", "carries": "carry", "flies": "fly", "watches": "watch", "teaches": "teach", "coaches": "coach", "practises": "practise", "practices": "practise", "misses": "miss",
              "uses": "use", "used": "use", "loves": "love", "loved": "love", "lives": "live", "lived": "live", "writes": "write", "drives": "drive", "bakes": "bake", "makes": "make", "takes": "take", "hopes": "hope", "hates": "hate",
              "owes": "owe", "believes": "believe", "dislikes": "dislike", "likes": "like", "liked": "like", "rides": "ride", "hikes": "hike", "cycles": "cycle", "gives": "give", "moved": "move", "moves": "move", "practising": "practise"}


@lru_cache(maxsize=65_536)
def _parts(text: str) -> "tuple[str, bool, bool, str]":
    """(what is done, is it denied, is it over, the rest): "Doesn't eat pork." is ("eat", True, False, "pork")."""
    t = text.strip()
    m = _SUBJECT.match(t)
    short = (m.group("short") or "").lower().replace("’", "'")
    t = {"'m": "is ", "'re": "is ", "'s": "is ", "'ve": "has ", "'d": "would ", "'ll": "will "}.get(short, "") + t[m.end():]
    denied = _NOT.match(re.sub(rf"^(?:{_LETTER}+\s+)?(?=(?:not|never)\b)", "", t, flags=re.I)) is not None or re.match(r"(?:do(?:es)?|did|is|was|has|have|can|will|would)(?:n['’]?t\b| not\b)|cannot\b", t, re.I) is not None
    t = re.sub(r"^(?:do(?:es)?|did|can|will|would)(?:n['’]?t| not)?\s+(?:really\s+)?(?=[a-z])|^cannot\s+", "", t, flags=re.I)
    t = _ADVERBS.sub("", t) or t
    word = re.match(rf"{_LETTER}+(?:['’]t)?", t)
    if not word:
        return "", denied, False, t
    first = word.group(0).lower()
    rest = t[word.end():].strip(" .!")
    verb = _IRREGULAR.get(first) or (first[:-3] + "y" if first.endswith("ies") and len(first) > 4 else first[:-2] if first.endswith(("ches", "shes", "sses", "xes")) else first[:-1] if first.endswith("s") and not first.endswith("ss") and len(first) > 3 else first)
    if verb.endswith("ed") and len(verb) > 4 and verb not in {"need", "speed"}:
        verb = next((v for v in (verb[:-1], verb[:-2], verb[:-3]) if v in _STATES), verb)
    past = verb in _STATES and first not in _PRESENT and first != verb and not first.endswith("s")
    if verb == "be" and (going := re.match(rf"({_LETTER}+)ing\b\s*", rest)) and going.group(1).lower() not in {"th", "k", "br", "str", "spr", "s", "w", "even", "morn", "everyth", "noth", "someth", "anyth"}:
        return "be " + going.group(0).strip().lower(), denied, past, rest[going.end():]
    if verb == "be":
        rest = re.sub(r"^not\s+", "", rest)
    return verb, denied, past, rest


# In the past these say what isn't so any longer. "Moved to Goa" and "Joined Zoho" say what is.
_STATES = frozenset("be have live work study own love like play speak know drive date smoke drink rent want belong teach attend use stay eat enjoy hate prefer serve".split())
_PRESENT = frozenset(k for k in _IRREGULAR if k.endswith("s") and k != "was") | {"are", "am"}

# One more of these is one more, not the other one gone.
_ADDS = frozenset("""like love enjoy adore hate dislike fear dread miss admire appreciate play collect own have read watch listen cook bake brew grow know speak learn teach practise want hope wish plan intend need visit follow support cheer
    volunteer help donate lend owe give get borrow buy sell pay lose meet find win run swim hike dance sing paint draw write attend train ride see remember believe eat drink buy try tell promise invite recommend mention call email see host
    study coach cycle go""".split()) | {f"be {w}" for w in """learning reading watching playing planning saving building writing working looking trying learning teaching training preparing thinking hoping waiting helping making collecting knitting
    painting organising organizing researching applying""".split()}
_ADDS_IS = re.compile(r"^(?:very |really |quite |so |also )?(?:afraid|scared|terrified|fond|proud|tired|sick|allergic|good|great|bad|terrible|interested|worried|into|a (?:big |huge |lifelong )?(?:fan|member|supporter|friend|cousin)|in (?:a|the) \w+ (?:club|group|band|choir|team)|related|close|friends) ?(?:of|to|at|in|about|with)?\b", re.I)
_A_THING = re.compile(r"^(?:an?|the|one)\s+(?P<what>.*?)(?:\s+(?:at|for|in|on|with|of|who|that|from|since)\b.*)?$", re.I)

# ── somebody ─────────────────────────────────────────────────────────────────
_MANY = "daughter|son|child|kid|baby|brother|sister|sibling|twin|friend|cousin|uncle|aunt|nephew|niece|grandson|granddaughter|grandchild|grandmother|grandfather|grandma|grandpa|colleague|coworker|co-worker|teammate|classmate|roommate|flatmate|neighbou?r|" \
        "student|client|patient|mentor|teacher|doctor|therapist|dentist|tutor|coach|dog|cat|puppy|kitten|pet|parrot|bird|rabbit|hamster|horse|fish|turtle|tortoise|snake|goat|cow|cofounder|co-founder"
_ONE = "wife|husband|girlfriend|boyfriend|partner|spouse|fianc[eé]e?|boss|manager|supervisor|landlord|landlady|mother|father|mom|mum|dad|best friend|principal"
_SAME = {"kid": "child", "baby": "child", "mom": "mother", "mum": "mother", "dad": "father", "grandma": "grandmother", "grandpa": "grandfather", "puppy": "dog", "kitten": "cat", "neighbor": "neighbour", "manager": "boss", "supervisor": "boss", "co-worker": "colleague", "coworker": "colleague"}
_NAME = rf"(?:[A-Z]['’])?[A-Z]{_LETTER}+(?:[ -](?:[A-Z]['’])?[A-Z]{_LETTER}+)*"        # O'Brien, Jean-Luc, Kiran Rao
_SOMEBODY = re.compile(rf"\b(?P<ex>(?i:ex|former|late|previous|step|half|old)[- ])?(?P<who>(?i:{_ONE}|{_MANY}))s?(?:['’]s name)?,?\s+(?i:(?:is|are|was)\s+)?(?i:(?:named|called)\s+)?(?P<name>{_NAME})(?!['’]s (?:{_ONE}|{_MANY}))")
_GIVEN = re.compile(rf"\b(?i:named|called|nicknamed)\s+(?P<name>{_NAME})")


@lru_cache(maxsize=65_536)
def somebody(text: str) -> "tuple[str, str] | None":
    """("daughter", "asha"): who a memory is about or says there is, first of all."""
    m = _SOMEBODY.search(text)
    if not m or len(text[:m.start()].split()) > 6:
        return None
    who = m.group("who").lower()
    return ("ex-" if m.group("ex") else "") + _SAME.get(who, who), m.group("name").lower()


def names_given(text: str) -> "set[str]":
    """The words that are somebody's or something's name here, and mean nothing else: Ginger the cat isn't ginger."""
    return {w.lower() for r in (_GIVEN, _SOMEBODY) for m in r.finditer(text) for w in re.findall(rf"{_LETTER}+", m.group("name"))}


# ── long ago ─────────────────────────────────────────────────────────────────
_THAT_YEAR = re.compile(r"(?<!since )(?<!since early )(?<!since late )\b(?:in|on|until|till|during|of|around|by|before)\s+(?:(?:early|late|mid|the|\d{1,2}(?:st|nd|rd|th)?|january|february|march|april|may|june|july|august|september|october|november|december|spring|summer|autumn|winter)[ -]+)*(?P<y>(?:19|20)\d\d)\b", re.I)
_AS_A_CHILD = re.compile(r"\b(?:as an? (?:child|kid|teenager|student|baby)|when (?:they|he|she|i) (?:was|were) (?:a |an |\d|young|small|little)|in (?:their|his|her) (?:childhood|teens|twenties)|years ago|back in (?:school|college)|in primary school)\b", re.I)
_TOLD_AS_NOW = re.compile(r"^(?:(?:the )?user |they )?(?:now |currently |still )?(?:is|are|am|has|have|(?!was\b|gives? birth)\w+[^s\W]s)\b", re.I)


def _today() -> date:
    return date.today()


def long_ago(text: str) -> bool:
    """ "Visited Japan in 2015", "Learned the piano as a child": it happened, and says nothing about what is so now. Not "Lives in
    Delhi since 2010"."""
    if _TOLD_AS_NOW.match(text):
        return False
    years = [int(m["y"]) for m in _THAT_YEAR.finditer(text)]
    return bool(years) and max(years) < _today().year - 1 or _AS_A_CHILD.search(text) is not None


# ── the same one, under another name ─────────────────────────────────────────
_PAIRS = "son daughter|brother sister|boyfriend girlfriend|husband wife|uncle aunt|nephew niece|grandson granddaughter|father mother|grandfather grandmother"
OTHER_WORD = {a: b for pair in _PAIRS.split("|") for x, y in [pair.split()] for a, b in ((x, y), (y, x))}
_FAMILIES = tuple(frozenset(g.split()) for g in ("son daughter child", "brother sister sibling twin", "girlfriend boyfriend partner fiance fiancé fiancee fiancée wife husband spouse", "uncle aunt", "nephew niece", "grandson granddaughter grandchild", "father mother", "grandfather grandmother"))
_BEFORE = re.compile(rf"\b(?i:formerly|previously|originally|once|earlier)(?P<named>(?i: known as| called| named))? (?P<a>{_NAME})(?!['’]s)|\b(?i:used to be|was|been)(?P<named2>(?i: known as| called| named)) (?P<b>{_NAME})(?!['’]s)|\b(?i:who|she|he|they) (?i:used to be|was) (?P<c>{_NAME})(?!['’]s)"
                     rf"|\b(?i:old|previous|former|dead|birth)[ -]?(?i:name) (?i:(?:is|was) )?(?P<d>{_NAME})(?!['’]s)|\b(?i:named|called|spell?ed|spelt|written|name is|goes by) {_NAME}[,;(\s–—-]*(?i:and )?(?i:not) (?P<e>{_NAME})(?!['’]s)")


@lru_cache(maxsize=65_536)
def renamed(text: str) -> "tuple[str, str, str] | None":
    """(who, the name now, the name before): ("daughter", "Riya", "Rohan") for "Has a daughter named Riya, formerly Rohan", and
    ("daughter", "Ayesha", "Aisha") for "Daughter's name is Ayesha, not Aisha". "Boss is Li, previously Anil" is about two."""
    who, now = somebody(text), _SOMEBODY.search(text)
    m = _BEFORE.search(text) if who else None
    if m is None or not (m["named"] or m["named2"] or m["d"] or m["e"]) and _is_one(who[0]) and who[0] not in {"mother", "father"}:
        return None
    before = next(g for g in (m["a"], m["b"], m["c"], m["d"], m["e"]) if g)
    return None if before.lower() == who[1] else (who[0], now["name"], before)


_SEVERAL = re.compile(rf"(?:\band|,|&) {_NAME}")               # "Has two sons, Rohan and Kiran"


def kindred(a: str, b: str) -> bool:
    """May these two words be for one person: "son" and "daughter", "wife" and "partner"? Not "friend" and "brother"."""
    return a == b or any(a in f and b in f for f in _FAMILIES)


def same_one(new: str, old: str) -> bool:
    """ "Has a daughter named Riya, formerly Rohan" and "Has a son named Rohan"; "Has a girlfriend named Sam" and "Has a boyfriend
    named Sam". Kept apart as two people, somebody's daughter was still their son (2026-12-24)."""
    one, two = somebody(new), somebody(old)
    if one is None or two is None:
        return False
    if (change := renamed(new)) and change[2].lower().split()[0] == two[1].split()[0] and kindred(one[0], two[0]):
        return True
    return one[1] == two[1] and OTHER_WORD.get(one[0]) == two[0]


def somebody_else(new: str, old: str) -> bool:
    """Is `old` about a person or an animal, and `new` about another one or nobody? Who there is in a life isn't ended by
    the next one, whoever judges it: not even a model may put the second daughter in the first one's place."""
    if same_one(new, old):
        return False
    one, two = somebody(new), somebody(old)
    if two and one is None and _is_said_of(two[1], new) or one and two is None and _is_said_of(one[1], old):
        return False                                # "My sister Priya lives in Pune", "Priya lives in Delhi"
    if two and not _is_one(two[0]) and _introduces(old):
        return one is None or one[0] != two[0] or one[1] != two[1]
    if one and two and one[1] != two[1]:
        return not (_is_one(one[0]) and _is_one(two[0]) and (one[0] == two[0] or _couple(one[0]) and _couple(two[0])))
    # "Friend Asha lives in Pune", and what they do themselves. Not "Father Ramesh lives in Pune" and "Father's birthday is on ...".
    if one and two is None and _begins_with(old, one[0]) or two and one is None and _begins_with(new, two[0]):
        return False
    return (one is None) != (two is None) and (_leads(new) or _leads(old)) and not (_introduces(new) or _introduces(old))


def _begins_with(text: str, who: str) -> bool:
    first = re.match(r"(?:(?:my|our|their|his|her|the)\s+)?([a-z]+)", text.strip(), re.I)
    return first is not None and _SAME.get(first.group(1).lower(), first.group(1).lower()) == who


def _is_said_of(name: str, text: str) -> bool:
    """Is it the name there, and not the word? "Doesn't like ginger" is not about Ginger."""
    return name.split()[0] in {w.lower() for w in re.findall(rf"{_LETTER}+", text) if w[0].isupper()}


def _without_who(new: str, old: str) -> "tuple[str, str]":
    """Both about the same one: "Wife Meera is a doctor", "Wife Meera is a runner" are compared as what she is."""
    if _leads(new) and _leads(old) and somebody(new) == somebody(old):
        return tuple(re.sub(rf"^(?i:(?:my|our|their|his|her)\s+)?(?i:{_ONE}|{_MANY})\s+{_NAME}\s+", "", t) for t in (new, old))
    return new, old


def _is_one(who: str) -> bool:
    return re.fullmatch(_ONE, who) is not None


# ── what for, and when ───────────────────────────────────────────────────────
_DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?|weekends?|weekdays?|weeknights?|holidays"
_WHEN = re.compile(rf"\b(?:on|at|over|every|during|most)\s+(?:the\s+)?(?P<day>(?:{_DAY})(?:(?:,| and| or)+ (?:{_DAY}))*)\b|\b(?:in|during) (?:the )?(?P<part>mornings?|afternoons?|evenings?|summers?|winters?|springs?|autumns?|monsoons?)\b"
                   r"|\b(?:at|every) (?P<night>nights?|noon|lunch|dinner|breakfast|bedtime)\b|\b(?P<rel>(?:after|before|with) (?:lunch|dinner|breakfast|work|school|bed|bedtime|meals|training|the gym))\b|\bevery (?P<each>morning|afternoon|evening|night)\b", re.I)
_FOR = re.compile(r"\b(?:for|at|in)\s+(?P<what>(?:(?:the|their|his|her|my|a|an|some|most|side|small|big|quick|own)\s+)*(?:[a-z][\w-]*\s+){0,2}?(?:work|school|home|projects?|apps?|scripts?|sites?|websites?|games?|data work|analysis|notes|edits?|recipes|journal\w*|teaching|"
                  r"research|college|uni|university|clients?|freelanc\w*|fun|backend|frontend|automation|reports?|photos?|music|travel|meetings?|calls?|class(?:es)?))\b", re.I)


def _when(text: str) -> "frozenset[str]":
    out = set()
    for m in _WHEN.finditer(text):
        for v in m.groupdict().values():
            out |= {re.sub(r"s$", "", w) for w in re.findall(r"[a-z]+", (v or "").lower()) if w not in {"and", "or", "the"}}
    return frozenset(out)


def _what_for(text: str) -> "frozenset[str]":
    return frozenset(re.sub(r"s$", "", w) for m in _FOR.finditer(text) for w in re.findall(r"[a-z]+", m.group("what").lower())
                     if w not in {"the", "their", "his", "her", "my", "a", "an", "some", "most", "own", "big", "small", "quick", "project"})


_PROPERTY = re.compile(r"\b(?:owns?|rents? out|lets? out|inherited|has (?:an? )?(?:second|holiday|summer|weekend|family|ancestral|parents['’]) )\b.*\b(?:house|home|flat|apartment|condo|villa|cottage|cabin|plot|land|farm)\b|\bhas an? (?:house|flat|apartment|villa|cottage|cabin|plot|farm)\b", re.I)
_SPEAKS_ENGLISH = re.compile(r"\b(?:the|is|are|has|have|with|named|of|and|at|for|on|to|lives?|works?|their|was|my|i|it|not|does|doesn|don|by|from|likes?|loves?|prefers?|uses?|wants?|plays?|owns?|drinks?|eats?|drives?|goes|takes?|wakes?|sleeps?|weighs?|reads?|speaks?|studies|decided|recommended|switched|moved)\b", re.I)
_NUMBERS = re.compile(r"\d|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b", re.I)


def _words(text: str) -> "list[str]":
    return re.findall(r"[^\W_]+(?:['’][^\W\d_]+)?", text.lower())


def _only_a_number(new: str, old: str) -> bool:
    """The same words around another number: "Has two kids", "Has three kids"."""
    a, b = _words(new), _words(old)
    return len(a) == len(b) and a != b and all(x == y or _NUMBERS.fullmatch(x[:1]) or _NUMBERS.fullmatch(x) and _NUMBERS.search(y) for x, y in zip(a, b))


def both_hold(new: str, old: str, new_topic: "str | None" = None, old_topic: "str | None" = None) -> bool:
    """May the word rules of conflict.py not retire `old` for `new`, because both can be so?"""
    one, two = somebody(new), somebody(old)
    if long_ago(new) and not long_ago(old):
        return True                                 # "Moved to Delhi in 2010", and living in Pune
    if FOR_A_WHILE.search(new) and not FOR_A_WHILE.search(old) and not re.search(r"\b(?:was|were|worked|lived|studied|used to|had)\b", new, re.I):
        return True                                 # "Gave up coffee for Lent"
    if somebody_else(new, old) or _MORE.search(new) or two and two != one and not _is_one(two[0]) and _introduces(old):
        return True
    new, old = _without_who(new, old)
    if len(_words(new)) > 1 and not (_SPEAKS_ENGLISH.search(new) and _SPEAKS_ENGLISH.search(old)):
        return True                                 # in another language nobody here can tell a shape from a fact
    did, denied, over, rest = _parts(new)
    had, was_denied, was_over, was = _parts(old)
    changed = _CHANGED.search(new) is not None
    if was_over and not over and not changed:
        return True                                 # "Lived in Berlin" stays so whatever is now
    if over and was_over:
        return True
    if was_denied and not denied and new_topic and new_topic == old_topic:
        return False                                # "No longer works at Zoho", and then where they do
    if denied != was_denied and not changed:
        # "Doesn't like Goa" and "Lives in Goa", "Doesn't drink coffee after six" and "Drinks coffee every morning":
        # the opposite is said only by denying the same, and nothing more than was said.
        return not (_alike(did, had) and set(_words(rest)) - _EMPTY <= set(_words(was)))
    if changed:
        return False
    if _only_a_number(new, old):
        return False
    if new_topic == old_topic == "residence" and (_PROPERTY.search(new) or _PROPERTY.search(old)):
        return True                                 # a house in Goa, and living in Pune
    if had == did and did in _ADDS or did in _ADDS and had in _ADDS:
        # "Drinks tea in the morning", "Drinks coffee in the morning": one place in the day.
        return not (new_topic and new_topic == old_topic and new_topic not in _TASTES or did == had and did in {"drink", "eat", "have"} and _when(new) and _when(new) == _when(old))
    if did == had == "be":
        if _ADDS_IS.match(rest) and _ADDS_IS.match(was):
            return True
        a, b = _A_THING.match(rest), _A_THING.match(was)
        if a and b and not new_topic:
            return a.group("what").lower().split()[-1:] != b.group("what").lower().split()[-1:]
    mine, theirs = _when(new), _when(old)
    if did != "be" and mine != theirs and (mine and theirs or new_topic in _SOMETIMES):
        return True                                 # "Works at a bakery on Saturdays"
    mine, theirs = _what_for(new), _what_for(old)
    if did != "be" and mine != theirs and not mine & theirs and (mine and theirs or new_topic in _SOMETIMES):
        return True                                 # "Uses Swift for iPhone apps"
    return False


# ── one place, another value ─────────────────────────────────────────────────
# What shares too few words for the word rules, and is as plain as anything can be: a number that is measured again, a day
# that was moved, a single who isn't one any longer.
_N = r"(?:\d[\d,.:]*(?: ?(?:am|pm|a\.m\.|p\.m\.))?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_MONEY = r"(?:₹|rs\.?|inr|\$|usd|€|eur|£|gbp)"
_MEASURE = re.compile(rf"^(?:is|am) {_N}(?: (?:and a half )?years? old| (?:cm|centimetres|centimeters|metres|meters|m|feet|foot|ft|kg|kilos|pounds|lbs)\b.*)?$|^(?:weighs?|earns?|makes?|measures?|charges?|costs?|owes?) (?:about |around )?{_MONEY}? ?{_N}\b.*$|^pays (?:about |around )?{_MONEY}? ?{_N}\b.* (?:rent|for|to)\b.*$"
                      rf"|^(?:has|have) {_N} (?:kids|children|sons|daughters|brothers|sisters|siblings|cats|dogs|pets|grandchildren|cars|bikes|employees|students|roommates|tenants)$|^(?:wakes? up|gets? up|goes to bed|go to bed|sleeps?|starts work|finishes work|starts|finishes) (?:at |by |around |about )+{_N}\b.*$"
                      rf"|^(?:(?:the|their|my|monthly|yearly|annual|current|house|shoe|ring) )*(?:rent|salary|weight|height|age|budget|size|pay|fee|fees|loan|emi|pension|allowance|income|resting pulse|pulse|blood pressure|pin|code|score|rank|limit|goal|target|floor|room|desk|seat|level)(?: (?:is|are|was raised to|went up to|went down to|rose to))?(?: (?:now|about|around))? {_MONEY}? ?{_N}\b.*$", re.I)
_SET = re.compile(rf"^(?:(?:the|their|my) )?(?P<what>(?:{_LETTER}[\w'’-]* ){{0,3}}?(?:wedding|flight|train|bus|exams?|test|interview|appointment|meeting|trip|party|surgery|operation|delivery|due date|deadline|concert|move|move-in|class|lesson|stand-?up|match|race|marathon|viva|hearing|graduation|ceremony|"
                  r"funeral|check-?up|scan|visit|call|launch|release|rehearsal|show|holiday|vacation|last day|first day|payday|date))\s+(?:(?:is|are|will be|has been|was|has|got)\s+(?:now\s+)?(?:(?:moved|postponed|pushed|brought forward|rescheduled|set|scheduled|changed|shifted|fixed)\s+)?|(?:now\s+)?(?:moved|postponed|pushed|rescheduled|shifted|changed|starts)\s+)(?:(?:on|at|to|for|from|in)\s+)?(?P<when>.+)$", re.I)
_MONTH = "january|february|march|april|may|june|july|august|september|october|november|december"
_A_TIME = re.compile(rf"\d|\b(?:{_DAY}|{_MONTH}|noon|midnight|tomorrow|tonight|today)\b", re.I)
_OVER = re.compile(rf"^(?:has |have )?(?:recently |just |finally )?(?:stopped|quit|finished|given up|gave up|dropped|completed)\s+(?P<doing>{_LETTER}+ing)\b\s*(?P<what>.*)$", re.I)
_STATUS = re.compile(r"^(?:is |are |am |got |has got |has been |recently |now )*(?P<state>single|dating|seeing somebody|seeing someone|in a (?:\w+ )?relationship|engaged|married|divorced|separated)\b(?P<more>.*)$", re.I)
_AFTER = {"single": 0, "dating": 1, "seeing somebody": 1, "seeing someone": 1, "relationship": 1, "engaged": 2, "married": 3, "separated": 4, "divorced": 5}


_NAMED = re.compile(rf"^(?P<how>(?i:(?:first |full |last )?name is|(?:is|are) (?:called|named)|goes by)) (?P<name>{_NAME})$")
_PRONOUNS = re.compile(r"\b((?:he|she|they|ze|xe|it) ?/ ?(?:him|his|her|hers|them|theirs|they|she|he|hir|zir|xem|its))\b", re.I)
_IN_UNITS = re.compile(r"(?:# ?(?:kgs?|kilos?|lbs?|pounds|stones?|cm|centimetres|centimeters|metres|meters|m|feet|foot|ft|inches|inch|in)\b ?)+#?")         # 80 kg, 165 lbs, 5 ft 11
_WHO_FIRST = re.compile(rf"^(?i:(?:my|our|their|his|her)\s+)?(?P<who>(?i:{_ONE}|{_MANY}))(?:\s+(?P<name>{_NAME}))?\s+(?=[a-z])")
_SAID_AGAIN = re.compile(r"\b(?:now|about|around|was raised to|went up to|went down to|rose to|is|are)\b|\W+", re.I)


@lru_cache(maxsize=65_536)
def _place(text: str) -> "tuple | None":
    """(what kind of place, whose, which one, what is in it), for a memory that plainly is one: asked once of each."""
    one = somebody(text)
    if m := _PRONOUNS.search(text):
        return "pronouns", one, "", m.group(1).lower()
    if one and _introduces(text):
        return ("who", None, _SAME.get(one[0], one[0]), one[1]) if _is_one(one[0]) else None
    t, whose = text.strip(), None
    if m := _WHO_FIRST.match(t):
        whose, t = (_SAME.get(m.group("who").lower(), m.group("who").lower()), (m.group("name") or "").lower()), t[m.end():]
    m = _SUBJECT.match(t)
    t = re.sub(r"[.!\s]+$", "", {"'m": "is ", "'re": "is ", "'s": "is ", "'ve": "has "}.get((m.group("short") or "").lower().replace("’", "'"), "") + t[m.end():])
    t = re.sub(r"(?<=\w) (?:now|by now|these days|nowadays)$", "", t, flags=re.I)
    t = re.sub(rf"^(?:just |recently )?turn(?:ed|s) ({_N})(?: (?:in|on|last|this) .*)?$", r"is \1 years old", t, flags=re.I)
    if _NUMBERS.search(t):
        around = " ".join(_SAID_AGAIN.sub(" ", _IN_UNITS.sub("#unit ", re.sub(rf"\b{_N}\b", "#", t.lower()))).split())
        if _MEASURE.match(t):
            return "measure", whose, around, t.lower()
        if _parts(t)[0] in {"be", "use", "wear", "drive"} and not re.search(rf"\b(?:{_DAY}|{_MONTH})\b", t, re.I) and not re.search(r"\b(?:at|on|for|since|by) \d", t):
            return "number", whose, around, t.lower()          # "Uses an iPhone 12", "Is in class 9"
    # "Exam is on the 5th" was moved. "Has an exam on the 5th" has another one.
    if (m := _SET.match(t)) and m.group("what").split()[0].lower() not in OPENS and _A_TIME.search(m.group("when")):
        return "set", whose, m.group("what").lower(), m.group("when").lower()
    if m := _NAMED.match(t):
        return "name", whose, m.group("how").lower(), m.group("name").lower()
    if m := _STATUS.match(t):
        return "status", whose, "", _AFTER[re.sub(r"^in a .*", "relationship", m.group("state").lower())]
    return None


@lru_cache(maxsize=65_536)
def _ended(text: str) -> "tuple[str, frozenset] | None":
    """What it says is over: ("learn", {"piano"}) for "Has stopped learning the piano", ("work", {"zoho"}) for "Worked at
    Zoho until June 2026"."""
    said = re.sub(r"[.!\s]+$", "", _SUBJECT.sub("", text.strip(), count=1))
    if FOR_A_WHILE.search(said) and (_OVER.match(said) or _LET_GO.match(said)):
        return None
    if m := _OVER.match(said):
        return _stem(_parts("is " + m.group("doing"))[0].removeprefix("be ")), frozenset(_words(m.group("what"))) - _EMPTY
    if m := _LET_GO.match(said):
        what = frozenset(_words(m.group("what"))) - _EMPTY
        return ("own" if m.group("sold") else "do", what) if what else None
    verb, denied, past, rest = _parts(text)
    if past and not denied and (m := _UNTIL.search(rest)):
        return _stem(verb), frozenset(_words(rest[:m.start()])) - _EMPTY
    return None


_UNTIL = re.compile(r"[,;]? *(?:\b(?:who|which|that|and|but) )?\b(?:until|till|died|passed away|passed on|was put to sleep|ended|before (?:they|he|she|it|moving|leaving|quitting))\b", re.I)


# Then it is not over.
FOR_A_WHILE = re.compile(r"\bfor (?:(?:a|an|one|two|three|\d+|some|the|the next|a few|a couple of|another) )?(?:while|bit|now|time(?: being)?|moment|days?|weeks?|months?|weekend|summer|winter|lent|ramadan|navratri)\b|\b(?:until|till|temporarily|almost|nearly)\b", re.I)
# "Gave up French", "Dropped the pottery class", "Sold the car": what is over without a word for what one did with it.
_LET_GO = re.compile(r"^(?:has |have )?(?:recently |just |finally )?(?:(?P<sold>sold|gave away|given away|got rid of|returned|donated)|gave up|given up|quit|dropped|stopped|no longer does)(?: on)? (?:(?:the|their|his|her|my|a|an) )?(?P<what>(?!\w+ing\b)(?:[\w'’-]+ ?){1,3}?)(?: (?:in|on|last|this|because|after|since|for|to|when|again|as|from) .*)?$", re.I)
_DONE_WITH = {"own": frozenset("have own drive ride use keep get buy".split()), "do": frozenset("learn study play do practise take attend go train join teach drink eat".split())}
# What one goes back to: "Smokes again" after "Quit smoking in May".
_AGAIN = re.compile(rf"^(?:(?:is |has )?(?:started|begun|began|back to) )?(?P<doing>{_LETTER}+)\b(?P<what>.*?)\bagain\b", re.I)
_MEATLESS = re.compile(r"^(?:is |has been |became )?(?:a |an )?(?:strict |lifelong |mostly )?(?:vegetarian|vegan)\b|^does(?:n['’]t| not) eat (?:any )?meat\b", re.I)
_MEAT = re.compile(r"^(?:started |began |is )?eat(?:s|ing)? (?:meat|chicken|beef|mutton|pork|everything)\b(?=.*\b(?:again|now|these days)\b)", re.I)
_PARTED = re.compile(r"\b(?:broke up|split up|separated|divorced|break-?up)\b", re.I)
_REUNITED = re.compile(rf"\bback together(?: with (?P<name>{_NAME}))?|\b(?:reconciled|made up|remarried)(?: with)? (?P<name2>{_NAME})", re.I)


def _taken_up_again(new: str, old: str) -> bool:
    """Is what `old` says was over there again: a habit, meat, or the two of them?"""
    new, old = (re.sub(r"[.!\s]+$", "", _SUBJECT.sub("", t.strip(), count=1)) for t in (new, old))
    if _MEAT.match(new):
        return _MEATLESS.match(old) is not None
    if (m := _REUNITED.search(new)) and _PARTED.search(old):
        name = (m["name"] or m["name2"] or "").lower()
        return not name or name.split()[0] in _words(old) or somebody(old) is None and not re.search(rf"\b(?:from|with) {_NAME}", old)
    m = _AGAIN.match(new)
    if m is None or not (ended := _OVER.match(old)):
        return False
    return _stem(_parts("is " + ended.group("doing"))[0].removeprefix("be ")) == _stem(_parts(m.group("doing"))[0].removeprefix("be ")) and frozenset(_words(m.group("what"))) - _EMPTY <= frozenset(_words(ended.group("what")))


def _stem(verb: str) -> str:
    return re.sub(r"(?:ing|e)$", "", verb)                     # "smoking", "smoke"


def one_place(new: str, old: str) -> bool:
    """Is it plainly one thing with another value: "Is 29 years old", "Is 30 years old"?"""
    if long_ago(new) and not long_ago(old):
        return False
    if same_one(new, old) and not _SEVERAL.search(old) and (_introduces(new) and _introduces(old) or _leads(new) and _leads(old) and [_WHO_FIRST.sub("", t).lower() for t in (new,)] == [_WHO_FIRST.sub("", t).lower() for t in (old,)]):
        return True
    if _taken_up_again(new, old):
        return True
    mine, ended = _place(new), _ended(new)
    if mine is None and ended is None:
        return False
    if _MORE.search(new) or somebody_else(new, old):
        return False
    if ended:
        verb, denied, past, rest = _parts(old)
        theirs = frozenset(_words(rest)) - _EMPTY
        if denied or past:
            return False
        if ended[0] in _DONE_WITH and (verb := _stem(verb.removeprefix("be "))) in {_stem(v) for v in _DONE_WITH[ended[0]]}:
            return bool(ended[1]) and ended[1] <= theirs
        return ended[0] == _stem(verb.removeprefix("be ")) and (ended[1] <= theirs or theirs <= ended[1])
    theirs = _place(old)
    if theirs is None:
        return False
    if mine[0] == theirs[0] == "who":
        # Another boss; or the girlfriend of that name is the wife now.
        return mine[2] == theirs[2] and mine[3] != theirs[3] or mine[3] == theirs[3] and _COUPLE.get(mine[2], 0) > _COUPLE.get(theirs[2], 0) > 0
    if mine[0] == "who" and theirs[0] == "status":
        # Somebody after "Is single", and not the other way round: the word alone says too little to end a marriage.
        return theirs[1] is None and theirs[3] == 0 and _couple(mine[2])
    return mine[:3] == theirs[:3] and mine[3] != theirs[3]


_EMPTY = frozenset("the a an to at in on with for of as every each day week some any".split())
# Words a memory begins with that are nobody's name: "Has stopped learning the piano" was read as something about a person called Has.
OPENS = frozenset("""has is was are were does did doesn't isn't wasn't hasn't didn't can can't cannot won't would wants wanted likes loves hates enjoys prefers uses works lives plays studies speaks knows owns drives rides drinks eats cooks bakes reads
    writes watches listens collects keeps runs swims walks goes takes gets makes sells buys teaches learns needs hopes plans thinks believes feels finds sleeps wakes wears carries calls talks tells asks says sees visits travels flies moves stays rents
    pays earns saves spends owes lends gives helps volunteers supports follows trains practises practices sings dances draws paints grows raises looks struggles worries fears avoids refuses celebrates prays meditates smokes vapes quit stopped started
    moved left lost got bought sold met married broke split passed failed finished graduated retired joined became turned grew born weighs lent gave went came took made had used lived worked studied played adores dislikes""".split())


def two_of_a_kind(new: str, old: str, new_topic: "str | None" = None, old_topic: "str | None" = None) -> bool:
    """`both_hold` for the judge that goes by meaning, which is there for a change said in quite other words ("Got a Pixel
    9", "Phone is an iPhone 13"): only about somebody else, where the same is done with something else, or where something is
    only denied: "Doesn't eat pork" says nothing against "Is vegetarian"."""
    did, denied, *_ = _parts(new)
    return somebody_else(new, old) or (did == _parts(old)[0] or denied) and both_hold(new, old, new_topic, old_topic)


_TASTES = frozenset({"coffee", "soda"})
_SOMETIMES = frozenset({"employer", "coffee", "soda", "commute", "language", "editor", "database", "notes"})
_ALIKE = tuple(frozenset(g.split()) for g in ("have own keep drive ride get", "like love enjoy adore prefer want drink eat play read watch use", "drink take have like start need", "eat have like cook", "use write code prefer work program learn know",
                                              "live stay rent be", "work be", "go train attend run do practise play", "smoke have", "speak know learn", "see date be"))


def _alike(a: str, b: str) -> bool:
    a, b = (re.sub(r"^be (\w+?)ing$", r"\1", v) for v in (a, b))
    return a == b or any(a in g and b in g for g in _ALIKE)


_COUPLE = {"girlfriend": 1, "boyfriend": 1, "partner": 1, "fiance": 2, "fiancé": 2, "fiancee": 2, "fiancée": 2, "wife": 3, "husband": 3, "spouse": 3}


def _couple(who: str) -> bool:
    return who in _COUPLE


def _introduces(text: str) -> bool:
    """Does it say that there is somebody ("Has a daughter named Asha", "Boss is named Li")?"""
    return re.search(rf"^(?i:(?:the )?user |they |i )?(?i:has|have|['’]ve got|got)\b.*\b(?i:{_ONE}|{_MANY})s?\b|\b(?i:{_ONE}|{_MANY})s?(?:['’]s name)? (?:is|are|was) (?:named |called |spelled |spelt )?{_NAME}(?:[,(\s]+(?:not|formerly|previously) .*)?\W*$", text) is not None


def _leads(text: str) -> bool:
    """Is it about somebody else from the first word ("Friend Asha lives in Pune")?"""
    return re.match(rf"(?i:(?:my|our|their|his|her)\s+)?(?i:{_ONE}|{_MANY})\s+{_NAME}\s+[a-z]", text) is not None
