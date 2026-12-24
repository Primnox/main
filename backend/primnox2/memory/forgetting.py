"""What "forget X" is about.

It took the five nearest facts that share the words asked for. So "forget everything about Kiran" left four of nine, "forget
april" took the exam in April along with the sister, "forget my boss rahul" the brother of that name, and "forget my weight",
"forget my ex" and "forget where I work" found nothing at all: 13 of 18 such wishes went wrong (2026-12-24).

Somebody is all that is known of them. Something of somebody ("my wife's birthday") is that alone. Something of their own
("my weight") is found by what it is about. Anything else by its words, as before.
"""
from __future__ import annotations

import re

from ..cognition import over, side_by_side as side
from . import kept_out, leave_alone

_ASIDE = frozenset("""the a an and or of to in on at for with about what that this those these my me i you your our we us their them they his her him she he it its is are was were be been do does did have has had not no
    said told say tell told forget forgot remove delete drop erase clear wipe fact facts memory memories saved stored remember thing things anything everything all every ever stuff info information details detail please pls just now again
    know knows known named called name person people part bit where when who how""".split())
# "Where I live", "my address": what such words are about, where the fact has none of them.
_IS_ABOUT = tuple((re.compile(asks, re.I), re.compile(of, re.I)) for asks, of in (
    (r"\bmy (?:\w+ )?name\b|^(?:their |user'?s )?name$", r"^(?:(?:\w+ )?name is|(?:is|are) (?:called|named)|goes by|prefers? (?:to be called|being called))\b"),
    (r"\baddress\b|\bwhere (?:i|we) live\b|\bmy (?:home|city|town|flat|house|apartment)\b", r"^(?:lives?|living|resides?|moved to|home is|address|is based|based in|(?:rents?|owns?|has) an? (?:[\w-]+ )?(?:flat|house|apartment|room|home))\b|\baddress is\b"),
    (r"\bwhere (?:i|we) work\b|\bmy (?:job|work|employer|company|workplace)\b|\bwhat i do\b", r"^(?:works?|working|is (?:an? )?[\w -]{2,40} at\b|employed|employer|job|company|started (?:work|a job)|joined)\b|\bworks (?:at|for)\b"),
    (r"\bage\b|\bhow old\b", r"\byears? old\b|^turned \d+|^age\b|^(?:was )?born\b|^birthday\b|^date of birth\b"), (r"\bbirth ?day\b|\bdate of birth\b|\bdob\b", r"\bbirth ?day\b|\bborn\b|\bdate of birth\b|\bdob\b"),
    (r"\bweight\b|\bhow much i weigh\b", r"\bweigh\w*\b|\b\d+ ?(?:kg|kilos|lbs|pounds)\b"), (r"\bheight\b|\bhow tall\b", r"\btall\b|\bheight\b"), (r"\bsalary\b|\bhow much i (?:earn|make)\b|\bincome\b|\bpay\b", r"\b(?:earns?|makes|salary|income|paid)\b"),
    (r"\bdiet\b|\bwhat i eat\b|\bfood\b", r"\b(?:vegetarian|vegan|diet|eats?|food|meat|halal|kosher|jain)\b"), (r"\b(?:phone|mobile|cell) ?number\b|\bmy number\b", r"\b(?:phone|mobile|cell|whatsapp)?\s*number is\b|\b(?:phone|mobile|cell)\b.*\d{4}"), (r"\bcar\b", r"^(?:drives?|owns?|has|bought)\b.*\b(?:car|suv|swift|creta|tesla|honda|toyota|hyundai|maruti|bmw|audi)\b|^drives\b"),
    (r"\ballerg\w+\b", r"\ballerg\w+\b"), (r"\bhobb(?:y|ies)\b", r"^(?:likes|loves|enjoys|plays|collects)\b"), (r"\breligion\b|\bfaith\b", r"\b(?:hindu|muslim|christian|sikh|buddhist|jewish|jain|religio\w+|atheist|prays?)\b")))
_EVERYBODY = frozenset({"everyone", "everybody", "anyone", "anybody", "nobody"})


# "Forget kiran", "forget everything about my friend kiran", "forget him": all of him. Xyz stands for whoever it is.
_HIMSELF = re.compile(r"\b(?:forget|delete|remove|erase|clear|wipe|drop|scrub|bhool\w*|hata\w*|marchipo\w*)\b(?: (?:about|everything|anything|all|every fact|whatever|what(?:ever)? (?:i|you)(?: have|['’]ve)? (?:said|told|know)(?: you)?|of|on|you know|that you know|concerning|regarding))* (?:my |the |our )?(?:(?!that |how |when |where |why |if |what |whether |all )\w+ )?Xyz\b(?!['’]s| and (?:the|his|her|their|that|how|what))", re.I)
_SMALL = frozenset("ok okay he she they him her was were is terrible awful good bad anymore anyway never always really very because cause cuz since bro man dude thanks thank want need can could would will you me us so too also".split())


def _without_kin(said: str, people: "set[str]") -> str:
    return re.sub(rf"\b(?:{'|'.join(sorted(map(re.escape, people), key=len, reverse=True))})\b", "Xyz", leave_alone.plain(said), flags=re.I) if people else said


def _content(text: str) -> "set[str]":
    return {re.sub(r"['’]s?$", "", w) for w in re.findall(r"[^\W_][\w'’-]*", leave_alone.plain(text).lower())} - _ASIDE


def _found(word: str, have: "set[str]") -> bool:
    """A word also counts in a longer form: "colour" and "colours"."""
    stem = word[:5] if len(word) >= 5 else word
    return word in have or len(word) >= 5 and any(h.startswith(stem) for h in have) or len(word) == 4 and word + "s" in have or word.endswith("s") and word[:-1] in have


def _who_it_is_of(text: str) -> "tuple[str, str] | None":
    return side.somebody(leave_alone.plain(text)) or side.somebody(text)


def meant(query: str, said: str, rows: "list[dict]") -> "tuple[list[dict], set[str]]":
    """(the facts that go, the names of whoever is meant). `said`: what the person wrote, which says more than the few words
    a model makes of it: "my boss Rahul". `rows`: every fact, those that were replaced too."""
    texts = [r["text"] for r in rows]
    keys = leave_alone.relatives(query if re.search(r"\bmy\b", query, re.I) else "my " + query) or (leave_alone.relatives(said) if len(said) < 200 else set())
    asked = _content(query)
    named = set(kept_out.names(query, texts)) - _EVERYBODY
    kin_asked = {w for w in asked if w in leave_alone.KIN or w in leave_alone.GROUPS}
    of_kin = {n for k in keys for n in leave_alone.names_of(k, texts)} - kept_out._NO_NAME
    # "My boss Rahul": a name with a word for him. Then the brother of that name stays.
    if not named and kin_asked:
        named = of_kin
    if not named and not kin_asked:                     # "my dog", "my roommate": if there is one of them
        those = {w[1].split()[0] for t in texts if (w := side.somebody(t)) and w[0] in {side._SAME.get(a, a) for a in asked}}
        kinds = {a for a in asked if re.fullmatch(side._MANY, a) or side._is_one(a)}
        if len(those) == 1:
            named, asked = those, asked - kinds
        elif those and kinds == asked:
            return [], set()                            # which of the two?
    people = named | ({w for k in keys for w in leave_alone.words_for(k)} if kin_asked or named & of_kin and keys else set())
    rest = {w for w in asked if w not in leave_alone.KIN and w not in leave_alone.GROUPS and w not in named and w not in {"friend", "friends", "colleague", "neighbour", "neighbor"}}
    if people and not rest and not _HIMSELF.search(_without_kin(said, people)):
        # "Forget that kiran owes me money", of which a model made "Kiran": what they said themselves says how much.
        rest = {w for w in _content(said) if w not in leave_alone.KIN and w not in leave_alone.GROUPS and w not in people and w not in _SMALL and not re.fullmatch(rf"(?:{side._MANY}|{side._ONE})s?", w)} | ({"lives"} if re.search(r"\bwhere\b.*\bliv", said, re.I) else set())
        speaks = lambda r: any(_found(w, _content(r["text"])) or leave_alone.touches("~" + w, r["text"]) for w in rest)          # noqa: E731
        if going := [r for r in rows if kept_out.about(r["text"], people) and not _anothers(r["text"], named, keys) and speaks(r)]:
            return going, set()
        rest = set()
    if people:
        going = [r for r in rows if kept_out.about(r["text"], people) and not _anothers(r["text"], named, keys)]
        if rest:
            about = [of for asks, of in _IS_ABOUT if asks.search(" ".join(sorted(rest)))]
            going = [r for r in going if any(of.search(r["text"]) for of in about) or sum(_found(w, _content(r["text"])) for w in rest) * 3 >= 2 * len(rest)]
        return going, named if not rest else set()
    mine = f"{query}\n{said if len(said) < 200 else ''}"
    for asks, of in _IS_ABOUT:
        if (m := asks.search(query)) or asks.search(mine) and len(asked) <= 1:
            also = asked - _content(m.group(0)) if m else set()             # "the penicillin allergy", and not the other one
            if going := [r for r in rows if over._read(r["text"])[0] == "" and side.somebody(r["text"]) is None and of.search(r["text"]) and sum(_found(w, _content(r["text"])) for w in also) * 3 >= 2 * len(also)]:
                return going, set()
    return [r for r in rows if asked and sum(_found(w, _content(r["text"])) for w in asked) * 3 >= 2 * len(asked)], set()


def _anothers(text: str, named: "set[str]", keys: "set[str]") -> bool:
    """Is this about another one of that name: the brother Rahul, where the boss is meant?"""
    who = _who_it_is_of(text)
    if not keys or who is None or who[1].split()[0] not in named:
        return False
    mine = {side._SAME.get(w, w) for k in keys for w in leave_alone.words_for(k)}
    return not any(side.kindred(who[0], w) for w in mine) and who[0].removeprefix("ex-") not in mine


# ── somebody in a list ───────────────────────────────────────────────────────
_LIST = re.compile(rf"^(?P<has>(?:Has|Have)) (?P<n>two|three|four|five) (?P<kin>\w+?)(?P<s>s|ren)(?P<sep>,| named| called|:) (?P<all>{side._NAME}(?:,? (?:and|&) {side._NAME}|, {side._NAME})+)(?P<end>\W*)$")
_FEWER = {"three": "two", "four": "three", "five": "four"}


def without(text: str, names: "set[str]") -> "str | None":
    """ "Has two brothers, Ravi and Kiran" when Kiran is forgotten: "Has a brother named Ravi". None where it is about him alone."""
    m = _LIST.match(text)
    if m is None:
        return None
    all_ = re.split(r",? (?:and|&) |, ", m["all"])
    left = [n for n in all_ if n.split()[0].lower() not in names]
    if not left or len(left) == len(all_):
        return None
    kin = {"child": "child"}.get(m["kin"], m["kin"])
    if len(left) == 1:
        return f"Has a{'n' if kin[0] in 'aeiou' else ''} {kin} named {left[0]}{m['end']}"
    return f"Has {_FEWER.get(m['n'], m['n'])} {m['kin']}{m['s']}{m['sep']} {', '.join(left[:-1])} and {left[-1]}{m['end']}"
