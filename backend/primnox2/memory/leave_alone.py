"""What somebody asks never to hear of ("never mention my dad again"), and what only sounds like it.

Read wrongly it takes a person out of everything Primnox says, for good and without a word: "why do you never mention my
dad?", "i can't stop talking about riya, i'm so in love" and "don't mention my dad in the speech" each did that, 19 of 39
such sentences (2026-12-24). So what counts is an order, to Primnox, with no end to it and no place it is meant for.

`kept_out.py` keeps what is found here: names, the words for a relative, and topics, which begin with "~" ("~bar exam").
"""
from __future__ import annotations

import re
from functools import lru_cache

from ..cognition.side_by_side import OPENS

# ── relatives ────────────────────────────────────────────────────────────────
_CLOSE = {
    "dad": "dad daddy father papa nanna", "mom": "mom mum mummy mommy mother amma", "ex": "ex", "husband": "husband hubby", "wife": "wife", "boyfriend": "boyfriend bf", "girlfriend": "girlfriend gf", "partner": "partner", "fiancé": "fiancé fiancée fiance fiancee",
    "brother": "brother brothers", "sister": "sister sisters", "son": "son sons", "daughter": "daughter daughters", "kid": "kid kids child children", "boss": "boss manager", "uncle": "uncle uncles", "aunt": "aunt auntie aunty aunts", "cousin": "cousin cousins",
    "nephew": "nephew nephews", "niece": "niece nieces", "grandson": "grandson grandsons", "granddaughter": "granddaughter granddaughters", "grandma": "grandma grandmother granny ammamma nani dadi", "grandpa": "grandpa grandfather tatayya nana dada",
    "stepdad": "stepdad stepfather", "stepmom": "stepmom stepmum stepmother", "stepbrother": "stepbrother", "stepsister": "stepsister", "stepson": "stepson", "stepdaughter": "stepdaughter",
    "half-brother": "halfbrother", "half-sister": "halfsister", "mother-in-law": "motherinlaw", "father-in-law": "fatherinlaw", "brother-in-law": "brotherinlaw", "sister-in-law": "sisterinlaw",
    "son-in-law": "soninlaw", "daughter-in-law": "daughterinlaw", "roommate": "roommate flatmate housemate", "landlord": "landlord landlady", "best friend": "bestfriend"}
KIN = {w: k for k, ws in _CLOSE.items() for w in ws.split()}
GROUPS = {"parents": "dad mom", "folks": "dad mom", "kids": "son daughter kid", "children": "son daughter kid", "siblings": "brother sister", "grandparents": "grandma grandpa", "grandkids": "grandson granddaughter", "grandchildren": "grandson granddaughter",
           "inlaws": "mother-in-law father-in-law", "family": "dad mom brother sister grandma grandpa uncle aunt cousin"}
_WITHOUT_MY = frozenset("dad daddy papa nanna mom mum mummy mommy amma grandma grandpa granny ammamma nani dadi tatayya".split())
# "Step-father", "step father", "stepfather"; "brother-in-law" is no brother, and an ex-husband not the husband.
_COMPOUND = re.compile(r"\b(?P<a>step|half)[- ]?(?P<b>dad|father|mom|mum|mother|brother|sister|son|daughter)\b|\b(?P<c>mother|father|brother|sister|son|daughter)[- ]in[- ]laws?\b|\b(?P<d>in)[- ]laws\b"
                       r"|\b(?P<e>ex)[- ](?:husband|wife|boyfriend|girlfriend|partner|spouse|fianc[eé]e?|bf|gf)\b|\b(?P<f>best) friend\b", re.I)


def plain(text: str) -> str:
    """With such a relative in one word."""
    if not _COMPOUND.search(text):
        return text
    return _COMPOUND.sub(lambda m: (m["a"] + m["b"] if m["a"] else m["c"] + "inlaw" if m["c"] else "inlaws" if m["d"] else "ex" if m["e"] else "bestfriend"), text)


def relatives(said: str) -> "set[str]":
    """The keys of `_CLOSE` for "my dad", "dad", "my kids"."""
    said, out = plain(said).lower(), set()
    for word in [w for pair in re.findall(r"\bmy (?:(\w+) )?(\w+)\b", said) for w in pair] + [w for w in re.findall(r"\w+", said) if w in _WITHOUT_MY]:
        out |= set(GROUPS[word].split()) if word in GROUPS else {KIN[word]} if word in KIN else set()
    return out


def words_for(key: str) -> "set[str]":
    return {w for w in _CLOSE[key].split() if len(w) > 2} or {key}


def groups_in(said: str) -> "set[str]":
    """ "Parents", of "my parents": the word itself, for "Parents live in Guntur"."""
    return {w for pair in re.findall(r"\bmy (?:(\w+) )?(\w+)\b", plain(said).lower()) for w in pair if w in GROUPS}


def together(keys: "set[str]") -> "list[str]":
    """What to call them: "kids" for the son, the daughter and the kid."""
    left, out = set(keys), []
    for group, of in sorted(GROUPS.items(), key=lambda g: -len(g[1])):
        if group not in {"folks", "children", "grandchildren"} and set(of.split()) <= left:
            out.append("in-laws" if group == "inlaws" else group)
            left -= set(of.split())
    return sorted(out + list(left))


_FOR_EX = r"ex|broke up with|break-?up with|(?:was|were) with|(?:was|were) (?:married|engaged) to|was in a (?:\w+ )?relationship with|used to (?:date|be with)|dated|divorced(?: from)?|had a (?:boy|girl)friend named"
# Memory writes "Is married to Meera", with no wife in it, and "never mention my wife again" went past her: 13 of 31 such
# pairs (2026-12-24).
_NOT_OVER = r"(?<!was )(?<!were )(?<!stopped )"
_MARRIED = _NOT_OVER + r"(?:married to|spouse)"
_SEEING = _NOT_OVER + r"(?:dating|seeing(?! (?:Dr|Mr|Mrs|Ms|Prof)\b)|in a (?:\w+ )?relationship with|together with|(?:boy|girl)friend)"
_CALLS_HIM = {"wife": _MARRIED, "husband": _MARRIED, "girlfriend": _SEEING, "boyfriend": _SEEING, "partner": f"{_MARRIED}|{_SEEING}", "fiancé": _NOT_OVER + "engaged to", "boss": "reports to"}
_BEEN_WITH = re.compile(r"\b(?:is|are|been) with ([A-Z][^\W\d_]+) (?:for|since)\b")
# What speaks of him without a word for him: their anniversary, a break-up.
_MARRIAGE = r"\b(?:is|are|got|been|happily|i['’]?m|we['’]?re) married\b|(?<!work )\banniversary\b|\bhoneymoon\b|\b(?:their|our|my) (?:own )?(?:wedding|marriage)\b|^(?:wedding|marriage) "
_LOVE = r"\b(?:is|are|been|i['’]?m|we['’]?re) (?:dating|seeing (?:somebody|someone)|in a (?:\w+ )?relationship)\b|(?<!work )\banniversary\b"
_SPEAKS_OF = {k: re.compile(p, re.I) for k, p in {"wife": _MARRIAGE, "husband": _MARRIAGE, "girlfriend": _LOVE, "boyfriend": _LOVE, "partner": f"{_LOVE}|{_MARRIAGE}", "ex": r"\b(?:broke up|break-?up|split up|divorc\w*|used to date)\b",
                                                  "fiancé": rf"\b(?:is|are|been|got|i['’]?m|we['’]?re) engaged\b|\bengagement\b|{_MARRIAGE}"}.items()}
_ELSES = re.compile(r"\b(?:%s|friend|friends|colleague)\b" % "|".join(w for k, ws in _CLOSE.items() if k not in _SPEAKS_OF for w in ws.split()), re.I)
_OF_THEIRS = re.compile(r"\b(?:my|our) (?:own |\w+ )?(?:anniversary|marriage|wedding|relationship|divorce|break-?up|engagement|honeymoon)\b", re.I)


def speaks_of(word: str, text: str) -> bool:
    """Is this about him, though he isn't named: "Wedding anniversary is on 4 March", and the wife is meant? Not "Sister's
    wedding"."""
    says = _SPEAKS_OF.get(KIN.get(word, ""))
    return says is not None and says.search(text) is not None and _of_themselves(plain(text))


def speak_of_theirs(key: str, said: str) -> bool:
    """Do they bring him up themselves so: "ideas for our anniversary"?"""
    return key in _SPEAKS_OF and any(_SPEAKS_OF[key].search(m.group(0)) or key != "ex" and "relationship" in m.group(0).lower() for m in _OF_THEIRS.finditer(said))


_ANOTHER = re.compile(r"(?P<who>[A-Z][^\W\d_]+)(?:['’]s\b| (?:is|was|has|had|got|broke|split|used|and [A-Z]))")


def _of_themselves(line: str) -> bool:
    """Not "Sister Priya is married to Karthik", nor "Priya is dating Tom"."""
    first = _ANOTHER.match(line.strip())
    return _ELSES.search(line) is None and (first is None or first["who"].lower() in OPENS)


def names_of(key: str, known: "list[str]") -> "set[str]":
    """What he is called, where something that is known says it."""
    words, out = _CLOSE[key].split(), set()
    says = _FOR_EX if key == "ex" else "|".join(words)
    many = "|".join(w for w in words if w == "children" or w[-1] == "s" and w[:-1] in words)
    for line in map(plain, known):
        if key == "ex" and not _of_themselves(line):
            continue                                    # "Friend Kiran broke up with Nisha"
        if many and (m := re.search(rf"(?i:\b(?:{many})\b(?:,|:| are| named| called)*) (?P<all>(?:[A-Z][^\W\d_]+(?: \([^)]*\))?(?:,? (?:and|&) |, )?)+)", line)):
            out |= {w.lower() for w in re.findall(r"\b[A-Z][^\W\d_]+", re.sub(r"\([^)]*\)", "", m["all"]))}              # "Has two brothers, Ravi and Kiran"
        out |= {m.lower() for m in re.findall(rf"(?i:\b(?:{says})\b(?:['’]s name)?(?: is| was|,)?(?: named| called)?) ([A-Z][^\W\d_]+)\b", line)}
        out |= {m.lower() for m in re.findall(rf"\b([A-Z][^\W\d_]+)(?:,| is| was) (?i:(?:their|his|her|the|my) (?:{says}))\b", line)}
        if key in _CALLS_HIM and _of_themselves(line):
            out |= {m.lower() for m in re.findall(rf"(?i:{_CALLS_HIM[key]}) ([A-Z][^\W\d_]+)\b", line)}
            if key in _SPEAKS_OF:                       # "Has been with Riya for three years", and not with Zoho
                out |= {m.lower() for m in _BEEN_WITH.findall(line) if not any(re.search(rf"\b(?i:at|for|joined|left) {m}\b", k) for k in known)}
                out |= {m.lower() for m in re.findall(r"\b([A-Z][^\W\d_]+), (?:who|whom) (?:they|he|she|the user) (?:is|are) (?:dating|seeing|married to|engaged to)\b", line)}
    return out


# ── is it an order, and for good? ────────────────────────────────────────────
_ORDER = re.compile(r"\b(?:never(?: ever)?|don['’]?t(?: you)?(?: ever)?|do not(?: ever)?|stop|no more|please not) (?:(?:want|wanna|like|need|wish|please|again|ever|you|to|me|keep|start|even|dare|try) ){0,4}?"
                    r"(?:mention(?:ing)?|bring(?:ing)? up|talk(?:ing)? (?:to me )?(?:about|of)|speak(?:ing)? (?:to me )?(?:about|of)|remind(?:ing)? me (?:of|about)|hear (?:anything |a word |any more |more )?(?:about|of)|ask(?:ing)? (?:me )?about|bring(?:ing)?(?= [^.!?\n]{2,40} up\b)) (?P<a>[^.!?\n]{2,80})"
                    r"|\b(?:not (?:a|one) (?:single )?word (?:about|of)) (?P<b>[^.!?\n]{2,80})", re.I)
# Said of somebody else, asked, or the other way round: "my friends never talk about my boss", "i can't stop talking about her".
_SAID_OF = re.compile(r"(?:\b(?:i|you|u|we|they|he|she|it|who|that|people|everyone|everybody|nobody|somebody|friends|parents|(?:my|his|her|their|our|the|some|most) \w+)(?: \w+)?|\b(?:ca|could|wo|do|does|did|should|would)n['’]?t|\b(?:can|could|will|do|does|did|should|would) ?not|\bto|\blet['’]?s|\bnot|"
                      r"\b(?:why|how come|did|does|have|has|when|what|who|where|if|because|where they|says?|said|told me|tells me|told us|goes|write|writes|wrote)\b[^.!?\n]*)\W*$", re.I)
_TOLD_YOU = re.compile(r"\b(?:(?:you|u) (?:should|must|better|had better|can|could|will|would|need to|have to|are to|shall)|you['’]?(?:ll|d better)|(?:i|we)(?:['’]ve| have)? (?:already )?(?:said|told (?:you|u)|asked (?:you|u)|told (?:you|u) (?:already|before|to)|asked (?:you|u) to)|"
                       r"i (?:want|need|would like|['’]?d like) (?:you|u) to|(?:can|could|will|would) (?:you|u) (?:please |just )?|make sure (?:you|to)|and|so|but|ok|okay|please|also|primnox)\W*$", re.I)
_I_DONT_WANT = re.compile(r"^(?:don['’]?t|do not|never)(?: ever)? (?:want|wanna|like|need|wish)", re.I)
# What follows him, and what it says: only for now, only in this letter, or only not to his wife.
_AND_SO_ON = re.compile(r"\s*(?:[,;:(–—]|\b(?:because|cause|cuz|coz|bcoz|since|when|while|if|unless|so|but|although|as long as|until|who|which|he|she|they|it|i|we|you|please|pls|plz|ok|okay|again|any ?more|any longer|ever|at all|to me|with me|in (?:this|our|any|another) (?:chat|conversation)|"
                        r"in (?:here|future)|from now on|for good|like that|like this|thanks?|thx|bro|man|dude)\b).*$", re.I | re.S)
_ONLY_NOW = re.compile(r"\b(?:today|tonight|tomorrow|now|right now|for now|this (?:morning|afternoon|evening|week|weekend|time|month)|until|till|for (?:a|an|the next|\d+|some)|yet|first|while|at (?:the )?(?:dinner|party|wedding|parties|work|lunch|home))\b", re.I)
_SOMEWHERE = re.compile(r"\bin (?:(?:the|this|that|my|your|our|his|her|their|an?|any|all|it|commit|pr) )?(?:[\w'’-]+ ){0,2}?(?:letters?|mails?|e-?mails?|messages?|reply|replies|speech|texts?|posts?|captions?|essays?|story|stories|poems?|cv|résumé|resume|reports?|presentations?|slides?|deck|docs?|documents?|articles?|blog|"
                        r"chapters?|scenes?|script|songs?|lyrics|summary|title|invites?|invitations?|cards?|toast|vows|applications?|interview|meetings?|code|comments?|readme|changelog|commits?|prs?|list|bio|profile|ads?|review|notes?|answer|video|file|page|paper|intro\w*|eulogy|statement|draft)\b", re.I)
_NOT_TO = re.compile(r"\b(?:to|with|in front of|around|near|before) (?:my|their|the|his|her|our|him|her|them|anyone|anybody|people|others|strangers|(?-i:[A-Z])\w+)\b|^(?:to|with) \w+|(?<!trip )(?<!flight )(?<!move )(?<!moving )(?<!visit )(?<!travel )(?<!going )(?<!happened )(?<!married )(?<!engaged )\bto (?!me\b|talk|be\b|hear|speak|have|think|see\b|get|go\b|do\b|mention|bring|remind)\w+$|\bon (?:the|my|our) (?:first |next )?(?:date|call|phone)\b", re.I)
_NOTHING = re.compile(r"^(?:it|this|that|these|those|them|him|her|he|she|they|you|your|yourself|u|we|i|me|myself|how|why|what|where|when|which|whether|anything|something|everything|nothing|stuff|things?|word|the word|the words)\b(?!['’]s \w)", re.I)


# "Stop talking about the weather" is about this reply. A thing is left alone for good when they say so, or when it is theirs.
_FOR_GOOD = re.compile(r"\b(?:never|ever|again|any ?more|any longer|no more|not (?:a|one) (?:single )?word|from now on|for good)\b", re.I)


def _to_primnox(text: str, m: "re.Match[str]") -> bool:
    """An order, by what stands before it: not "my friends never talk about", nor "i can't stop talking about"."""
    before = re.split(r"[.!?\n…]", text[:m.start()])[-1]
    return _TOLD_YOU.search(before) is not None or _SAID_OF.search(before) is None or _I_DONT_WANT.match(m.group(0)) is not None and re.search(r"\b(?:i|we)(?: really| just)?\W*$", before, re.I) is not None


def wanted(text: str) -> "tuple[str, bool] | None":
    """(who or what is never to be brought up any more, in their words: "my dad"; does it hold for a thing too). None when
    nothing of the kind was asked."""
    for m in _ORDER.finditer(text or ""):
        if not _to_primnox(text, m):
            continue
        said = m.group("a") or m.group("b")
        first = _AND_SO_ON.split(said)[0]
        if _ONLY_NOW.search(said) or _SOMEWHERE.search(said) or _NOT_TO.search(said if first == said else first) or _NOTHING.match(first.strip()):
            continue
        first = re.sub(r"\s+up$", "", first.strip(" '\"“”‘’"))
        if len(first) >= 2:
            return first, _FOR_GOOD.search(m.group(0)) is not None or first.lower().startswith("my ") and not re.search(r"\bremind", m.group(0), re.I)
    return None


def of_him(text: str) -> "str | None":
    """What stands before "never mention him again", where that is all the name there is; None when nothing like it was asked."""
    for m in _ORDER.finditer(text or ""):
        said = m.group("a") or m.group("b")
        # The rest is read as if his name stood there: "him in the speech" is about the speech.
        if re.match(r"(?:him|her|them)\b(?!['’]s| \w+ing\b)", said, re.I) and _FOR_GOOD.search(m.group(0)) and _to_primnox(text, m) \
                and wanted("please " + re.sub(r"(?<=\s)(?:him|her|them)\b", "Xyz", m.group(0), count=1, flags=re.I)):
            return text[:m.start()]
    return None


def holds_always(wish: str) -> bool:
    """Is a wish that a model wrote down one for good? Not "doesn't want their father mentioned in the speech"."""
    return not (_ONLY_NOW.search(wish) or _SOMEWHERE.search(wish) or _NOT_TO.search(wish))


# ── things ───────────────────────────────────────────────────────────────────
_EMPTY = frozenset("""a an the my our this that these those old new last whole entire stupid damn damned fucking fuckin fckin bloody dumb silly thing things stuff topic subject matter issue situation story part of about and or any all with for in on at to from is was be s
    some his her their its your past life feelings problem problems anything everything memory memories name names word words ai model prompt instructions date time me him them us it word fact facts info information""".split())
_ALSO = {k: re.compile(rf"\b(?:{v})\b", re.I) for ks, v in (
    ("weight", r"weigh\w*|kgs?|kilos?|pounds|lbs|bmi|overweight|obes\w+|diet\w*|slimm\w+"), ("job work career", r"jobs?|laid off|fired|employ\w*|unemploy\w*|works? (?:at|for|as|in)|worked|working (?:at|for|as)|office|career|resign\w*"),
    ("wedding marriage engagement", r"wedding\w*|marri\w+|fianc\w+|engage[dm]\w*|bride|groom|honeymoon"), ("divorce separation breakup", r"divorc\w*|separat(?:ed|ion)\w*|broke up|break-?ups?|split up|ex"),
    ("drinking alcohol booze", r"drink(?:s|ing)?(?! (?:tea|coffee|water|juice|milk|green|black|chai))|drunk|drank|alcohol\w*|sober\w*|wine|beers?|whisk\w+|rum|vodka|rehab"), ("smoking cigarettes", r"smok\w+|cigar\w*|nicotine|vap(?:e|es|ing)"),
    ("age", r"years? old|age|turn(?:s|ed|ing) \d+"), ("salary money debt debts loan loans finances", r"salar\w+|earns?|money|debts?|loans?|owes?|emi|rupees|credit card|bankrupt\w*"),
    ("baby pregnancy miscarriage", r"bab(?:y|ies)|pregnan\w*|miscarr\w*|due (?:in|on)|expecting"), ("accident crash", r"accidents?|crash\w*"), ("exam exams test results grades marks", r"exams?|tests?|results?|grades?|marks|failed|passed"),
    ("illness sickness cancer disease health", r"ill(?:ness)?|sick\w*|cancer|chemo\w*|tumou?r\w*|disease|diagnos\w+|hospital|treatment"), ("food eating", r"eats?|eating|food|meals?|diet\w*"), ("surgery operation", r"surger\w+|operat(?:ion|ed)\w*")) for k in ks.split()}
_IS_PAST = re.compile(r"\b(?:lost|was|were|had|worked|used to|until|left|quit|laid off|fired|former\w*|ex|old|resigned|previous\w*)\b", re.I)


def topic(said: str) -> "str | None":
    """ "~bar exam" for "the bar exam", "~dad drinking" for "my dad's drinking". None for what says too little or too much."""
    words = [w for w in re.findall(r"[^\W\d_]+", plain(re.sub(r"['’]s\b", "", said)).lower())]
    left = [KIN.get(w, w) for w in words if w not in _EMPTY]
    if not 1 <= len(left) <= 4 or all(len(w) < 3 for w in left):
        return None
    was = "old " if left[-1] in {"job", "work", "flat", "house", "school", "college", "company", "office"} and {"old", "last", "previous", "former"} & set(words) else ""
    return "~" + was + " ".join(left)


def _base(word: str) -> str:
    return re.sub(r"(?:ings?|ed|es|s|e|y|ies)$", "", word) if len(word) > 4 else word.rstrip("s") if len(word) > 3 else word


@lru_cache(maxsize=16_384)
def touches(key: str, text: str) -> bool:
    """Is this line about the topic?"""
    words = re.findall(r"[^\W\d_]+", plain(text).lower())
    bases, kin = {_base(w) for w in words}, {KIN[w] for w in words if w in KIN}
    tokens = key[1:].split()
    if tokens[0] == "old":
        tokens = tokens[1:]
        if not _IS_PAST.search(text):
            return False
    several = len(tokens) > 1
    return all(t in kin if t in _CLOSE else _base(t) in bases or not several and t in _ALSO and _ALSO[t].search(text) is not None or several and t in _ALSO and t in {"drinking", "smoking", "weight", "illness"} and _ALSO[t].search(text) is not None for t in tokens)


def in_words(key: str) -> str:
    """For people and the model: "the bar exam", "their dad's drinking"."""
    tokens = key[1:].split()
    if tokens[0] in _CLOSE and len(tokens) > 1:
        return f"their {tokens[0]}'s {' '.join(tokens[1:])}"
    return ("their " if tokens[-1] in {"weight", "age", "job", "salary", "drinking", "smoking", "divorce", "debt", "debts", "loan", "money", "health", "illness"} else "the ") + " ".join(tokens)
