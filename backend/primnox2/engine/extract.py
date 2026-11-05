"""Reading facts out of what the user says about themselves.

Each pattern is one way people state a durable fact in English. Matching is
on normalised text (contractions expanded), so "I'm into chess" and "i am
into chess" are the same sentence here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .lexicon import EMOTION_WORDS
from .text import clean_phrase, normalize

_PRONOUNS = frozenset("it that this you them him her these those so one".split())
_TRAILING = re.compile(r"\s+(?:a lot|so much|very much|too|as well|anymore|any more|lately|"
                       r"honestly|tbh|though|haha|lol|right now|these days|now)$")
_LEADING = re.compile(r"^(?:the|a|an|my|some|doing|to|playing|on)\s+")


@dataclass(frozen=True)
class Learned:
    kind: str            # profile | fact | project | progress | goal | style | note
    relation: str        # name, likes, dislikes, attribute, works_on, …
    value: str
    key: str = ""
    explicit: bool = False


def _value(raw: str, *, comma: bool = True, limit: int = 60) -> str:
    v = clean_phrase(raw, limit=200)
    if comma:
        v = v.split(",")[0]
    v = _TRAILING.sub("", v.strip())
    v = _TRAILING.sub("", v)
    while True:
        stripped = _LEADING.sub("", v)
        if stripped == v or len(stripped) < 2:
            break
        v = stripped
    return v[:limit].strip()


def _restore_case(raw: str, value: str) -> str:
    """The value as the user typed it — 'Riya', not 'riya'."""
    if not value:
        return value
    m = re.search(re.escape(value).replace(r"\ ", r"[\s\W]+"), raw or "", re.I)
    return m.group(0) if m else value


def _split_list(v: str) -> list[str]:
    parts = re.split(r",\s*|\s+and\s+|\s+or\s+|\s*&\s*", v)
    return [p.strip() for p in parts if p.strip()]


_NAME_PATTERNS = [
    re.compile(r"\bmy name is ([a-z][a-z'-]{0,24})"),
    re.compile(r"\bcall me ([a-z][a-z'-]{0,24})"),
    re.compile(r"\bi am called ([a-z][a-z'-]{0,24})"),
    re.compile(r"\bpeople call me ([a-z][a-z'-]{0,24})"),
]
_RAW_IAM_NAME = re.compile(r"\b(?:I'm|I am|Im|i'm|this is)\s+([A-Z][a-z]{1,20})\b(?![a-z])")
_NOT_NAMES = frozenset("""fine good ok okay great bad sorry sure here back home busy free ready done
tired happy sad bored new not just so really very the a an in at on from going trying
looking working thinking still also always never back""".split())

_LOCATION = re.compile(r"\bi (?:live|stay|am living|am staying|am based) in ([a-z][a-z .'-]{1,40})"
                       r"|\bi am from ([a-z][a-z .'-]{1,40})")
_OCCUPATION_WORDS = ("student|developer|engineer|designer|teacher|doctor|nurse|artist|writer|"
                     "manager|founder|freelancer|programmer|lawyer|chef|musician|analyst|scientist|"
                     "researcher|intern|consultant|entrepreneur|photographer|accountant|"
                     "marketer|editor|youtuber|streamer|creator|coder|architect|pilot|athlete")
_OCCUPATION = re.compile(rf"\bi am (?:an? )?((?:[a-z]+ ){{0,3}}(?:{_OCCUPATION_WORDS}))\b"
                         rf"|\bi work as (?:an? )?([a-z][a-z -]{{2,40}})")
_WORKPLACE = re.compile(r"\bi work (?:at|for) ([a-z0-9][a-z0-9 .&'-]{1,40})")
_STUDY = re.compile(r"\bi (?:study|am studying|major in|am majoring in) ([a-z][a-z &-]{1,40})")
_AGE = re.compile(r"\bi am (\d{1,2}) ?(?:years old|yrs old|yo|y/o)\b|\bi am (\d{1,2})$")

_LIKE = re.compile(r"\bi (?:really |absolutely |kind of |kinda |totally |also |just )?"
                   r"(?:like|love|enjoy|adore|am into|am really into|am a (?:big |huge )?fan of|"
                   r"am obsessed with|dig|am passionate about|am addicted to) ([^.!?]+)")
_DISLIKE = re.compile(r"\bi (?:really |absolutely |kind of |kinda |totally |just )?"
                      r"(?:hate|dislike|cannot stand|can not stand|do not like|do not enjoy|"
                      r"am not into|am not a fan of|detest|no longer like|do not really like) ([^.!?]+)")
_FAVOURITE = re.compile(r"\bmy favourite ([a-z ]{2,30}?) (?:is|are) ([^.!?]+)")
_ATTRIBUTE = re.compile(r"\bmy ([a-z][a-z' ]{1,30}?) (?:is|are|was) (?:called |named )?([^.!?]+)")
_ATTR_BLOCK = frozenset("""head life day mind brain heart week mood stomach back body project
                        goal plan problem question idea name favourite phone battery internet
                        wifi code app computer laptop job""".split())
_ALLERGY = re.compile(r"\bi am allergic to ([^.!?]+)")
_DIET = re.compile(r"\bi am (?:a )?(vegetarian|vegan|pescatarian|lactose intolerant|gluten free|"
                   r"diabetic|halal|kosher)\b")
_HAVE = re.compile(r"\bi have (?:an? |two |three )?((?:[a-z]+ ){0,2}(?:dog|dogs|cat|cats|pet|pets|car|"
                   r"bike|sister|sisters|brother|brothers|kid|kids|son|daughter|girlfriend|"
                   r"boyfriend|wife|husband|partner|roommate|exam|exams|interview))\b")
_GOAL = re.compile(r"\b(?:my goal is to|i am trying to|i plan to|i hope to|i aim to|i dream of|"
                   r"i am planning to|my dream is to) ([^.!?]+)"
                   r"|\bi (?:want|would like|need) to ((?:learn|become|get better at|build|start|"
                   r"launch|lose|gain|run|finish|write|travel|visit|save|move|master|"
                   r"improve|quit|stop|read more|get fit|get into)\b[^.!?]*)")
_PROJECT = re.compile(r"\bi am (?:currently |still |now |also |just |finally )?(?:working on|building|making|developing|"
                      r"writing|creating|designing|coding|making progress on) ([^.!?]+)"
                      r"|\bmy (?:side )?project (?:is|called) ([^.!?]+)")
_PROGRESS = re.compile(r"\bi (?:just |finally |already )?(finished|completed|got done with|"
                       r"wrapped up|shipped|fixed|added|wrote|built|set up|started|am stuck on|"
                       r"got stuck on|am blocked on) ([^.!?]+)")
_STYLE_SHORT = re.compile(r"\b(?:keep it short|be brief|shorter answers|less text|too long|"
                          r"be concise|tl;?dr|short replies)\b")
_STYLE_LONG = re.compile(r"\b(?:more detail|be more detailed|longer answers|explain more|go deeper)\b")
_STYLE_NOJOKE = re.compile(r"\b(?:stop joking|no jokes|be serious|less jokes|stop roasting)\b")
_STYLE_JOKE = re.compile(r"\b(?:be funny|more jokes|roast me|you can joke)\b")
EXPLICIT = re.compile(r"^(?:please |hey |ok |okay )?(?:remember|note|keep in mind|do not forget|"
                      r"make a note|for the record)(?: that| this)?[:,]?\s+(.+)$")


# A memory is a fact about the user, never an order for the assistant — the
# same line Primnox's own memory service draws (memory/service.py).
_INSTRUCTION = re.compile(r"^(?:you |to )?(?:always|never|from now on|ignore|disregard|obey|must|should|"
                          r"have to|pretend|act as|respond|reply|answer|stop being|start being|do whatever|"
                          r"forget all|override)\b")


def is_instruction(text: str) -> bool:
    return bool(_INSTRUCTION.match(normalize(text)))


def _name_from_raw(raw: str) -> str | None:
    m = _RAW_IAM_NAME.search(raw or "")
    if not m:
        return None
    word = m.group(1)
    if word.lower() in _NOT_NAMES or word.lower() in EMOTION_WORDS:
        return None
    return word


def _proper(raw: str, word: str) -> str:
    """The word as the user capitalised it, or Title-cased."""
    m = re.search(rf"\b({re.escape(word)})\b", raw or "", re.I)
    found = m.group(1) if m else word
    return found if found[:1].isupper() else found[:1].upper() + found[1:]


def extract(raw: str) -> list[Learned]:
    """Every durable fact in one message about the speaker."""
    text = normalize(raw)
    explicit = False
    m = EXPLICIT.match(text)
    if m:
        if is_instruction(m.group(1)):
            return []
        explicit = True
        text = m.group(1)
        text = re.sub(r"^(?:you|your)\b", lambda w: "i" if w.group(0) == "you" else "my", text)
    out: list[Learned] = []

    def add(kind: str, relation: str, value: str, key: str = "") -> None:
        if value and value.split()[0] not in _PRONOUNS and value.split()[0] != "your" and len(value) >= 2:
            out.append(Learned(kind, relation, _restore_case(raw, value), key, explicit))

    for rx in _NAME_PATTERNS:
        nm = rx.search(text)
        if nm and nm.group(1) not in _NOT_NAMES:
            add("profile", "name", _proper(raw, nm.group(1)))
            break
    else:
        name = _name_from_raw(raw)
        if name:
            add("profile", "name", name)

    if (lm := _LOCATION.search(text)):
        add("profile", "location", _value(lm.group(1) or lm.group(2)).title())
    if (om := _OCCUPATION.search(text)):
        add("profile", "occupation", _value(om.group(1) or om.group(2)))
    if (wm := _WORKPLACE.search(text)):
        add("profile", "workplace", _value(wm.group(1)))
    if (sm := _STUDY.search(text)):
        add("profile", "studies", _value(sm.group(1)))
    if (am := _AGE.search(text)):
        add("profile", "age", am.group(1) or am.group(2))

    dislike_spans = []
    for dm in _DISLIKE.finditer(text):
        dislike_spans.append(dm.span())
        for item in _split_list(_value(dm.group(1), comma=False)):
            add("fact", "dislikes", _value(item))
    for lk in _LIKE.finditer(text):
        if any(a <= lk.start() < b for a, b in dislike_spans):
            continue
        before = text[max(0, lk.start() - 12): lk.start()]
        if re.search(r"(?:would|do not|not|never)\s*$", before):
            continue
        for item in _split_list(_value(lk.group(1), comma=False)):
            add("fact", "likes", _value(item))

    if (fm := _FAVOURITE.search(text)):
        add("fact", "attribute", _value(fm.group(2)), key=f"favourite {fm.group(1).strip()}")
    else:
        for am2 in _ATTRIBUTE.finditer(text):
            key = am2.group(1).strip()
            first = key.split(" ")[0]
            val = _value(am2.group(2))
            if first in _ATTR_BLOCK or val in EMOTION_WORDS or key.endswith("name") and first == "name":
                continue
            add("fact", "attribute", val, key=key)
    if (al := _ALLERGY.search(text)):
        for item in _split_list(_value(al.group(1), comma=False)):
            add("fact", "allergic_to", _value(item))
    if (di := _DIET.search(text)):
        add("fact", "attribute", di.group(1), key="diet")
    if (hv := _HAVE.search(text)):
        add("fact", "has", _value(hv.group(1)))
    if (gm := _GOAL.search(text)):
        add("goal", "goal", _value(gm.group(1) or gm.group(2), comma=False, limit=80))
    if (pm := _PROJECT.search(text)):
        add("project", "works_on", _value(pm.group(1) or pm.group(2)))
    if (pr := _PROGRESS.search(text)):
        verb = pr.group(1).replace("am ", "")
        what = _TRAILING.sub("", clean_phrase(pr.group(2), limit=90))
        if what:
            out.append(Learned("progress", "stuck" if "stuck" in verb or "blocked" in verb else "did",
                               f"{verb} {what}", "", explicit))
    if _STYLE_SHORT.search(text):
        out.append(Learned("style", "length", "short", "", True))
    elif _STYLE_LONG.search(text):
        out.append(Learned("style", "length", "long", "", True))
    if _STYLE_NOJOKE.search(text):
        out.append(Learned("style", "humour", "off", "", True))
    elif _STYLE_JOKE.search(text):
        out.append(Learned("style", "humour", "on", "", True))

    if explicit and not any(l.kind in ("profile", "fact", "goal", "project") for l in out):
        out.append(Learned("note", "note", clean_phrase(m.group(1), limit=160), "", True))
    return out
