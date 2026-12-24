"""What has come to its end, or come true: "Finished Dune" ends "Is reading Dune", "Joined Google as a designer" ends "Works at
Zoho", "Visited Japan" ends "Plans to visit Japan".

Such pairs share few words, and most of the new ones are events, which end nothing by themselves (cognition/conflict.py). So
"Is looking for a flat in Pune" stood for ever: of 44 everyday things that were over 41 were still told, and of 23 ways to
change a job 21 left the old one standing (2026-12-24). A model that files memories sees these. Offline, or with one that
can't, nobody did. The other way round, "Wants to work at Google" ended "Works at Zoho".

What goes wrongly is gone, what stays costs a line. So a thing ends here only by name: the same book, the same exam, by the
same person, and not for a while.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import side_by_side as side

_N = r"(?:[A-Z][\w.&'’-]*)(?: (?:[A-Z][\w.&'’-]*|of|and|&))*"          # Google, Tata Motors, University of Pune
_DATE = re.compile(r"(?:,? (?:in|on|by|since|from|until|till|around|at the (?:end|beginning|start) of|last|this|next|early in|late in)(?: early| late| mid)? (?:the )?(?:(?:january|february|march|april|may|june|july|august|september|october|november|december|monday|tuesday|wednesday|thursday|"
                   r"friday|saturday|sunday|week|weekend|month|year|summer|winter|spring|autumn|morning|evening|\d{1,4}(?:st|nd|rd|th)?)\b[ ,]*)+|,? (?:yesterday|today|tonight|finally|recently|already|at last|again))+$", re.I)
_FILLER = frozenset("the a an their his her my our own new another first finally just whole entire old that this it to of for and with about exam exams test tests book film movie show results result renovation renovations repair repairs work".split())


_WHOSE = re.compile(rf"^(?i:(?:my|our|their|his|her)\s+)?(?P<who>(?i:{side._ONE}|{side._MANY}))(?:\s+(?P<name>{side._NAME}))?['’]s?\s+(?=[a-z])")


@lru_cache(maxsize=65_536)
def _read(text: str) -> "tuple[str, str]":
    """(whose life it is about, what it says): ("asha", "is preparing for her board exams"). "" for the person themselves."""
    t = re.sub(r"[.!\s]+$", "", text.strip())
    if m := side._WHO_FIRST.match(t) or _WHOSE.match(t):
        return (m["name"] or m["who"]).lower().split()[0], t[m.end():]
    if (m := re.match(r"([A-Z][^\W\d_]+)(?:['’]s)? (?=[a-z])", t)) and m.group(1).lower() not in side.OPENS and not m.group(1).lower().endswith(("ed", "ing")) and m.group(1).lower() not in _SAYS:
        return m.group(1).lower(), t[m.end():]
    m = side._SUBJECT.match(t)
    return "", ({"'m": "is ", "'re": "is ", "'s": "is ", "'ve": "has "}.get((m["short"] or "").lower().replace("’", "'"), "") + t[m.end():])


# Words a memory begins with that are no name, beside side_by_side.OPENS.
_SAYS = frozenset("""read ran took sat wrote found won spent sent built drew fell felt flew forgot heard held hid hit hurt knew laid led lit meant paid put rang rode rose said sang saw shook shot slept spoke stood stole swam taught thought threw told
    understood woke began bit blew chose cut dug drank drove ate did kept let set shut spread swept wore wound became came went broke caught sought fought brought
    name phone birthday address age weight height rent salary favourite favorite lucky blood shoe hostel locker flight train bus meeting interview appointment wifi password email home work office bike laptop computer gym school college class course
    project team deadline goal plan diet medicine allergy hobby hobbies best first last only both most some no never always recently currently usually sometimes every each one two three due date money savings body skin hair eyes health dream company business
    kitchen loan visa baby broken wedding exam trip flat house car job surgery operation birthday mother father the they user has was runs studies reads rents owns adopts applies attends subscribes""".split())


def _things(said: str) -> "frozenset[str]":
    return frozenset(re.sub(r"['’]s$", "", w) for w in re.findall(r"[^\W_]+(?:['’][^\W\d_]+)?", _DATE.sub("", said).lower())) - _FILLER


# ── a wish ───────────────────────────────────────────────────────────────────
_WISH = re.compile(r"^(?:(?:really|also|still|secretly|one day) )*(?:wants?|(?:hopes?|plans?|dreams?|intends?|wishes|aims?)(?= (?:to|on|for|of|about|that|someday|one day)\b)|would (?:like|love|rather)|(?:is|are) (?:hoping|planning|thinking|considering|dreaming|trying|going|about|aiming)|might|may|could|considers?|thinks? (?:about|of))\b"
                   r"(?: (?:about|of|on|to|someday|one day))* ?(?P<verb>\w+)?(?P<what>.*)$", re.I)


def only_a_wish(text: str) -> bool:
    """ "Wants to work at Google" says nothing about where they work."""
    return _WISH.match(_read(text)[1]) is not None


# ── what is under way, and how that ends ─────────────────────────────────────
_DID = r"^(?:has |have |is |was )?(?:just |recently |finally |also )?"
_FINISH = re.compile(_DID + r"(?:finished|completed|done with|through with|gave up on|abandoned)(?: (?:reading|watching|writing|building|making|playing|renovating|designing|learning|listening to|working on|organi[sz]ing|planning))?\b(?! (?:the |their )?(?:first|second|third|final|last|next)? ?(?:year|season|chapter|part|volume|half|semester|term|week|month|draft|module|level|episode)\b) (?P<what>.+)$", re.I)
_IS_DONE = re.compile(r"^(?:the |their )?(?P<what>.+?) (?:is|are|was|were|has been|have been|got) (?:now |finally )?(?:done|finished|complete|completed|over|ready|approved|granted|rejected|denied|cancelled|published|released|launched)\b", re.I)
_LAUNCH = re.compile(_DID + r"(?:launched|published|released|shipped|submitted|delivered|handed in) (?P<what>.+)$", re.I)
_TRIED = re.compile(_DID + r"(?:passed|failed|cleared|aced|took|sat|wrote|ran|did|finished|completed|won|lost|gave|flunked) (?P<what>.+)$", re.I)
_GOT = re.compile(_DID + r"(?:got|received|found|bought|purchased|won|landed|has got|gotten|signed(?: the (?:lease|contract) for)?|moved into|rented|adopted|picked up|settled on|granted|approved for|accepted (?:for|into|at)|paid for) (?P<what>.+)$", re.I)
_WENT = re.compile(_DID + r"(?:visited|went (?:on a trip )?to|(?:came |got |is )?back from|came back from|returned from|travelled to|traveled to|toured|spent (?:\w+ ){1,3}in) (?P<what>.+)$", re.I)
_MOVED = re.compile(_DID + r"(?:moved|relocated|shifted) (?:back )?to (?P<what>.+)$|^(?:now )?(?:lives?|living) in (?P<what2>.+)$", re.I)
_INTERVIEW = re.compile(rf"^(?:has|have|got) (?:an? |the |their )(?:[\w-]+ ){{0,3}}?interview (?:at|with|for) (?P<where>{_N})", re.I)
_ANSWERED = re.compile(rf"\b(?:got|landed|(?:was|were) (?:offered|rejected|refused|turned down)|did(?:n['’]?t| not) get|accepted|has|received)\b.*\b(?:job|offer|role|position|rejected|refused|turned down)\b.*?\b(?:at|by|from|with) (?P<where>{_N})", re.I)
_EMPLOYED = re.compile(r"^(?:now |currently )?(?:works?|working|is working|is employed) (?:full[- ]time |remotely |now )?(?:as an? .+? )?(?:at|for|with) (?P<where>.+)$|^is an? [\w -]{2,40}? (?:at|for|with) (?P<where2>(?-i:[A-Z]).+)$", re.I)

_UNDER_WAY = tuple((re.compile(r"^(?:is |are |has been )?(?:currently |still |busy )?" + of, re.I), by) for of, by in (
    (r"(?:reading|watching|listening to|playing|re-?reading|going through|working through|doing) (?P<what>.+)$", (_FINISH, _IS_DONE)),
    (r"(?:writing|building|making|developing|designing|renovating|working on|organi[sz]ing|creating|composing|painting|knitting|restoring|translating|editing|recording) (?P<what>.+)$", (_FINISH, _LAUNCH, _IS_DONE)),
    (r"(?:preparing|studying|training|practi[sc]ing|cramming|revising|getting ready) (?:for|to (?:run|take|sit|write)) (?P<what>.+)$", (_TRIED, _IS_DONE)),
    (r"(?:has|have|got) (?:an? |the |their )(?P<what>(?:[\w-]+ ){0,3}?(?:exams?|tests?|interview|viva|race|marathon|match))\b.*$", (_TRIED, _IS_DONE)),
    (r"(?:waiting (?:for|on|to (?:get|hear about|receive))|expecting|hoping for|awaiting) (?!a (?:baby|child)|their (?:first |second )?(?:baby|child))(?P<what>.+)$", (_GOT, _TRIED, _IS_DONE)),
    (r"(?:looking for|searching for|hunting for|house[- ]hunting|flat[- ]hunting|trying to (?:find|get|buy)|saving(?: up)? (?:for|to buy)|shopping for|in the market for) (?P<what>.+)$", (_GOT,)),
    (r"(?:applying|applied) (?:for|to) (?P<what>.+)$", (_GOT, _IS_DONE)),
    (r"(?:planning|preparing|packing for|going on|looking forward to) (?:(?:an?|the|their) )?(?:\w+ )?(?:trip|holiday|vacation|visit|journey|honeymoon|weekend) (?:to|in) (?P<what>.+)$", (_WENT,)),
    (r"(?:moving|relocating|shifting) (?:back )?to (?P<what>.+)$", (_MOVED,)),
    (r"recovering from (?P<what>.+)$", (re.compile(_DID + r"(?:fully )?recovered from (?P<what>.+)$", re.I),)),
    (r"(?:has|have) an? (?P<what>(?:broken|sprained|fractured|torn|dislocated) .+)$", (re.compile(r"^(?:the |their )?(?P<what>(?:broken|sprained|fractured|torn|dislocated) .+?) (?:has )?(?:healed|is (?:healed|fine|ok|better)|is out of the cast)\b", re.I),)),
    (r"(?:is |are )?(?:a )?(?:member of|subscribed to|on) (?P<what>.+)$|^(?:pays for|subscribes to|has a (?:subscription|membership) (?:to|at|for)|uses) (?P<what2>.+)$", (re.compile(_DID + r"(?:cancell?ed|ended|stopped|quit|let go of) (?P<what>.+?)(?:['’]s)?(?: (?:membership|subscription|plan|account))?$", re.I),))))


def _what(m: "re.Match[str]") -> str:
    return next((g for k, g in m.groupdict().items() if k.startswith("wh") and g), "")


def _same(mine: "frozenset[str]", theirs: "frozenset[str]", was: str) -> bool:
    """The same thing, by name. "Found a flat" is one, where a flat in Pune was looked for."""
    if not mine or not theirs:
        return False
    return mine == theirs or mine < theirs and theirs - mine <= _things(re.search(r"\b(?:in|at|near|around|with|by) .*$", was).group(0) if re.search(r"\b(?:in|at|near|around|with|by) ", was) else "")


# ── wishes that came true ────────────────────────────────────────────────────
_VISIT, _BUY = frozenset("visit go travel see tour".split()), frozenset("buy get own have purchase adopt find rent".split())


def _came_true(now: str, was: str) -> bool:
    m = _WISH.match(was)
    if m is None or not m["verb"]:
        return False
    verb, what = m["verb"].lower(), _things(m["what"])
    if not what:
        return False
    if verb in {"a", "an", "another", "some", "the", "new"}:            # "Wants a dog"
        got = _GOT.match(now) or re.match(r"(?:has|have) (?P<what>.+?)(?: (?:named|called) .*)?$", now, re.I)
        return got is not None and _same(_things(_what(got)), what, m["what"])
    if verb in _VISIT and (n := _WENT.match(now)) or verb in _BUY and (n := _GOT.match(now)) or verb in {"move", "live", "relocate", "settle"} and (n := _MOVED.match(now)) or verb in {"run", "take", "pass", "finish", "complete"} and (n := _TRIED.match(now)):
        return _same(_things(_what(n)) - {"in"}, what - {"in"}, m["what"])
    did, denied, _, rest = side._parts(now)
    return not denied and side._stem(did.removeprefix("be ")) in {side._stem(side._parts(verb)[0]), side._stem(verb)} and _WISH.match(now) is None and what <= _things(rest)


# ── work and study ───────────────────────────────────────────────────────────
_A_ROLE = r"(?: as (?:an? |their |the )?[\w -]{2,40})"
_NEW_JOB = re.compile(rf"^(?:has |have )?(?:just |recently |finally |now )?(?:(?:started|joined|began)(?: (?:work|working|a (?:new )?(?:job|position|role)|their (?:new )?(?:job|position|role)))?(?: (?:at|with|for))? (?P<a>{_N}){_A_ROLE}"
                      rf"|(?:started|began) (?:work|working|(?:a|the|their) (?:new )?(?:job|position|role)) (?:at|with|for) (?P<b>{_N})|(?:got|has|took|landed|found|started|accepted) (?:a|the|their) new (?:job|position|role)\b.*|(?:got|was|been|is) hired (?:by|at) (?P<c>{_N})"
                      rf"|(?:moved|switched|went) from (?P<from>{_N}) to (?P<d>{_N})|(?:switched|changed) jobs?\b.*|(?:now works?|works? now) (?:at|for) (?P<e>{_N}))\b", re.I)
_SIDE_JOB = re.compile(r"\b(?:part[- ]time|weekends?|side|second|extra|evening|night|freelance\w*|volunteer\w*|also|on (?:mon|tues|wednes|thurs|fri|satur|sun)days?|summer|intern\w*|gym|club|course|class|school|college|university|band|team|choir|group)\b", re.I)
_LEFT = re.compile(rf"^(?:has |have |was |got |is )?(?:just |recently |finally )?(?:left|quit|resigned from|laid off (?:from|by|at)|fired (?:from|by)|let go (?:from|by)|retired from|dismissed (?:from|by)|no longer (?:works? )?(?:at|for)|stopped working (?:at|for)|done (?:at|with)) (?:their job (?:at|with) )?(?P<where>{_N})(?!\s+(?:office|campus|building|early|late|every|at \d))|\b(?:after|since) (?:leaving|quitting|losing (?:the|their) job at|being laid off (?:from|by)|resigning from) (?P<where2>{_N})", re.I)
_NO_JOB = re.compile(r"^(?:is |are |has been |was |got |has |have )?(?:just |recently |currently |now )?(?:unemployed|jobless|out of work|between jobs|retired|laid off|fired|lost (?:their|the|his|her) job|quit (?:their|the|his|her) job|resigned|without a job)\b(?! (?:from|by|at|up|to|for) )", re.I)
_SEEKING = re.compile(r"^(?:is |are )?(?:currently |still )?(?:(?:looking|searching|hunting) for|applying for|in search of|in need of) (?:an? |the )?(?:new |better |first )?(?:jobs?|work|position)\b|^(?:is |are )?(?:currently |still )?(?:unemployed|jobless|out of work|between jobs|job[- ]hunting)\b", re.I)
_STUDIES = re.compile(r"^(?:studies|studying|is studying|is an? (?:[\w-]+ ){0,3}?student|is in (?:(?:the|their) )?(?:\w+ )?(?:year|semester|class|grade)\b|is doing (?:an?|their) (?:\w+ )?(?:degree|masters|phd|mba|bachelor\w*)|attends|goes to (?:college|school|university))(?P<rest>.*)$", re.I)
_GRADUATED = re.compile(r"^(?:has |have |is )?(?:just |recently |finally )?(?:graduated|a graduate|(?:finished|completed|done with) (?:their )?(?:college|school|university|studies|degree|masters?|phd|mba|bachelor\w*|course at)|dropped out|got (?:their|the|a) degree)\b(?P<rest>.*)$", re.I)
_EXPECTING = re.compile(r"^(?:is )?(?:\w+ (?:months|weeks) )?(?:pregnant|expecting)\b|\bbaby is due\b|^(?:due date|baby shower)\b", re.I)
_BORN = re.compile(r"^(?:gave birth|became an? (?:mother|father|parent|mom|mum|dad)|had (?:a|their|the) (?:first |second |third )?(?:baby|son|daughter|child|twins)\b(?! (?:shower|bump|name|monitor))|(?:has|have) a newborn\b|(?:baby|son|daughter|twins?)\b.*\b(?:was|were) born)\b|\bnewborn\b", re.I)
_AWAY = re.compile(r"^(?:is |are )?(?:currently |still )?(?:on|taking) (?:an? |their )?(?:(?:parental|maternity|paternity|medical|sick|unpaid|long) )?(?:leave|sabbatical|break|holiday|vacation)\b", re.I)
_BACK = re.compile(r"^(?:is |are |has )?(?:just |recently )?(?:back (?:at|to|in) (?:work|the office|school|college)|returned to work|started working again|back from (?:leave|vacation|holiday|sabbatical|(?:parental|maternity|paternity|sick) leave))\b", re.I)
_DRIVE = re.compile(r"^(?:is )?learning (?:how )?to drive\b|^(?:is )?taking driving lessons\b|^wants to (?:learn to drive|get (?:a|their) driv\w+ licen[cs]e)\b", re.I)
_CAN_DRIVE = re.compile(r"\b(?:got|has|received|passed)\b.*\bdriv\w+ (?:licen[cs]e|test|exam)\b", re.I)


_LEVELS = tuple(re.compile(p, re.I) for p in (r"\bschool\b|\b(?:10|12)th\b|\b(?:class|grade|standard) \d|\bboards?\b", r"\bbachelor\w*|\bundergrad\w*|\bb\.? ?(?:a|sc|tech|com|e)\b", r"\bmasters?\b|\bm\.? ?(?:a|sc|tech|com)\b|\bmba\b", r"\bph\.?d\b|\bdoctorate\b"))


def _names(m: "re.Match[str] | None", *groups: str) -> "frozenset[str]":
    return _things(" ".join(g for k in groups if m and (g := m.groupdict().get(k)))) if m else frozenset()


def _work(now: str, was: str) -> bool:
    works = _EMPLOYED.match(was)
    if works and not _SIDE_JOB.search(was) and not side._when(was):
        at = _things(re.split(r" as an? | on | since | from ", works["where"] or works["where2"])[0])
        if left := _LEFT.search(now):
            mine = _things(re.split(r" (?:in|on|after|when|because) ", left["where"] or left["where2"])[0])
            return bool(mine) and (mine <= at or at <= mine)
        if _NO_JOB.match(now):
            return True
        if (new := _NEW_JOB.match(now)) and not _SIDE_JOB.search(now):
            named = _names(new, "a", "b", "c", "d", "e")
            return not named or not (named <= at or at <= named)
    if (there := _INTERVIEW.match(was)) and (at := _things(there["where"])):
        return any(m is not None and _things(re.split(r" as an? | on | since | from ", _what(m))[0]) & at for m in (_ANSWERED.search(now), _EMPLOYED.match(now)))
    if _SEEKING.match(was):
        return bool(_EMPLOYED.match(now) or (_NEW_JOB.match(now) or re.match(r"(?:has |have )?(?:just |finally )?(?:got|found|landed|started|has) (?:a|the|their) (?:new |first )?job\b", now, re.I)) and not re.search(r"\b(?:part[- ]time|side|weekend|second)\b", now, re.I)) and not _SIDE_JOB.search(now)
    return False


def _study(now: str, was: str) -> bool:
    studies, done = _STUDIES.match(was), _GRADUATED.match(now)
    if not (studies and done):
        return False
    if any(level.search(done.string) and not level.search(studies.string) for level in _LEVELS):
        return False                                    # school is over, and college isn't
    here, there = ({w.lower() for w in re.findall(r"\b[A-Z][\w.&-]*", _DATE.sub("", m["rest"]))} for m in (studies, done))
    return not here or not there or here <= there or there <= here


_CLAUSE = re.compile(r"(?:,|;| and| but)\s+(?=(?:sold|left|quit|gave|finished|stopped|moved|cancell?ed|got|bought|joined|started|now|lives|works|is|was)\b)", re.I)
_ENDERS = tuple(dict.fromkeys(how for _, by in _UNDER_WAY for how in by)) + (_WENT, _GOT, _TRIED, _MOVED, _GRADUATED, _BORN, _BACK, _EMPLOYED, _NEW_JOB, _NO_JOB, _LEFT, _ANSWERED, _CAN_DRIVE)


@lru_cache(maxsize=4_096)
def _news(new: str) -> "tuple[str, tuple[str, ...], bool]":
    """(whose, what it says in parts, can any of it end something that is under way). ("", (), False) for a wish, for what is
    only so for a while, and for what didn't happen."""
    whose, now = _read(new)
    if side._MORE.search(new) or side.long_ago(now[:1].upper() + now[1:]) or _WISH.match(now) and not re.match(r"(?:is|are) trying\b", now, re.I):
        return whose, (), False
    parts = tuple(p for p in _CLAUSE.split(now) if not side.FOR_A_WHILE.search(_DATE.sub("", p)) and (not side._NOT.search(p) or re.match(r"no longer\b", p, re.I) or _ANSWERED.search(p)))
    return whose, parts, any(how.search(p) for how in _ENDERS for p in parts)


@lru_cache(maxsize=65_536)
def _under_way(old: str) -> "tuple[str, str, bool, tuple]":
    """(whose, what it says, is it a wish, what of `_UNDER_WAY` it is)."""
    whose, was = _read(old)
    return whose, was, _WISH.match(was) is not None, tuple((by, _things(_what(m)), _what(m)) for of, by in _UNDER_WAY if (m := of.match(was)))


def ends(new: str, old: str) -> bool:
    """Does `new` say that what `old` tells is over, or has come true?"""
    whose, parts, can = _news(new)
    if not parts:
        return False
    theirs, was, wish, open_ = _under_way(old)
    if not can and not wish:
        return False
    if whose != theirs:
        # "Wife Meera gave birth to a son", where it says that they are expecting one.
        return _EXPECTING.search(was) is not None and "" in {whose, theirs} and any(_BORN.search(p) for p in parts) and side._couple(_kin_of(new) or _kin_of(old))
    for now in parts:
        if now.lower() == was.lower():
            continue
        if wish and _came_true(now, was) or can and (_work(now, was) or _study(now, was) or _EXPECTING.search(was) and _BORN.search(now) or _AWAY.match(was) and _BACK.match(now) or _DRIVE.match(was) and _CAN_DRIVE.search(now)):
            return True
        if any((done := how.match(now)) and _same(_things(_what(done)), theirs_, what) for by, theirs_, what in open_ for how in by):
            return True
        if len(parts) > 1 and side.one_place(now[0].upper() + now[1:], old):
            return True                                 # "Bought a Tesla and sold the Swift"
    return False


def under_way(text: str) -> bool:
    """Is it something that will have come to its end one day: "Is looking for a job", "Wants to visit Japan"?"""
    _, was, wish, open_ = _under_way(text)
    return wish or any(by != _UNDER_WAY[-1][1] for by, _, _ in open_) or any(r.match(was) for r in (_SEEKING, _AWAY, _DRIVE, _INTERVIEW)) or _EXPECTING.search(was) is not None


def _kin_of(text: str) -> str:
    m = side._WHO_FIRST.match(text.strip())
    return m["who"].lower() if m else ""
