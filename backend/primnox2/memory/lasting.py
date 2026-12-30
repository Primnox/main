"""What somebody says about themselves in passing, kept without being asked.

"Suggest a dinner, I'm vegetarian" was kept only where the model that answered happened to call `remember`, and a small or
a busy one hardly ever does: "it only saves when I ask it to" (the owner, 2026-12-30). Reading the chat afterwards
(memory/lately.py) wrote down what is going on and fades, and allergies, and left out what lasts.

So the same reading asks one thing more: what of this will still be true of them in a year? What a model answers counts
only as far as their own words carry it:
  * It has to quote them, and the quote has to be there, in what they wrote themselves and not in what they pasted, and
    speak of them ("I", "my").
  * Every name and number in it was said, and most of its other words.
  * Not a plan, an if, a joke, a play, an excuse, a text they had written, or somebody else's.
  * Looked at a second time, by itself, it has to be called right. Without an answer nothing is kept.
  * What memory never keeps isn't kept here (service._vet), nor what is sensitive unless that is switched on.
It is said under the reply it came from ("Remembered: Is vegetarian"), with Forget beside it, and is on the Memory screen.
Off with `memory.notice`. A chat that says nothing of whoever writes it isn't read at all.
"""
from __future__ import annotations

import logging
import re

from ..storage import db
from . import directives, grounded, never_save, whose_words
from .capitals import with_capitals
from .right_year import right_year

log = logging.getLogger(__name__)
MOST, SENTENCES = 4, 12         # of one reading, and those it is pointed to
LONGEST = 140

SYSTEM = """You keep the few lasting facts that a close friend knows about a person. You get what is known already, what was said in one chat, and the sentences in which PERSON speaks of themselves. Go through those sentences one by one: what does each tell about PERSON that will still be true in a year?

Reply with JSON only:
{"facts": [{"text": "...", "said": "..."}]}

What counts: their name or what they want to be called, where they live or come from, their job, studies or business, family, friends and pets with their names, birthdays, the languages they speak or learn, what they love or can't stand, what they eat and don't eat, hobbies, what they own or use every day, a habit, a big project of theirs, how they like things done. It counts in passing too, inside a question or a task. One sentence may hold two facts:
"suggest a dinner, i'm vegetarian and my wife hates mushrooms" -> "Is vegetarian." and "Wife hates mushrooms."
"my cat Olive scratches the sofa, what helps?" -> "Has a cat named Olive."
"my son Leo turns 9 on 2 june, any gift ideas?" -> "Has a son named Leo, whose birthday is on 2 June."
"i take the train to work, which app is good" -> "Takes the train to work."
"hi, i'm Nadia" -> "Name is Nadia."
"just call me Ash" -> "Prefers to be called Ash."

What doesn't: what happens today or in the coming weeks, a mood, a plan, a wish, a maybe, what they asked or had you do, one evening's choice, what a text, a character or somebody they write for says, facts about the world, your own guesses. A sentence that holds nothing lasting is passed over, and when none does it is {"facts": []}.
{never}

text: one fact in one short sentence, in English, without a subject, as above. Never "the person", "the user", "I" or "my". Names as they wrote them. Say no more than they did.
said: the words of PERSON it comes from, copied exactly.
At most four, the most useful first. Nothing that is known already."""
_NEVER = ("Never write down: health conditions or treatment, religion, politics, sexuality, crimes, immigration status, passwords, or any number of a card, account or document. "
          "If they asked for something not to be kept, leave it out.")
_NEVER_AT_ALL = "Never write down: crimes, immigration status, passwords, or any number of a card, account or document. If they asked for something not to be kept, leave it out."
SCHEMA = {"type": "object", "properties": {"facts": {"type": "array", "items": {
    "type": "object", "properties": {"text": {"type": "string"}, "said": {"type": "string"}}, "required": ["text", "said"]}}}, "required": ["facts"]}

CHECK = """Somebody read a chat and wrote down what is lastingly true of PERSON, who wrote it. Find the lines that are wrong.

For every line, first say in a few words what PERSON's own sentence is really about, then whether the line got it right. Reply with JSON only:
{"lines": [{"line": "a", "really": "has a dog", "right": true}, {"line": "b", "really": "asks for a friend", "right": false}]}

Wrong is a line that is true of somebody else than it says; that PERSON only asked about, planned, wished, joked, quoted or made up; that comes from a text or a message PERSON wants written, translated or corrected; that is so only today or for some days; or that says more than PERSON did.
Everything else is right, also when it is worded differently or was only said in passing."""
CHECKED = {"type": "object", "properties": {"lines": {"type": "array", "items": {"type": "object", "properties": {
    "line": {"type": "string"}, "really": {"type": "string"}, "right": {"type": "boolean"}}, "required": ["line", "really", "right"]}}}, "required": ["lines"]}

# A word about themselves. Without one the chat isn't read: most are about a file, a bug or a recipe.
_KIN = (r"wife|husband|partner|girlfriend|boyfriend|fianc[eé]e?|mom|mum|mother|dad|father|parents?|brother|sister|son|daughter|kids?|children|twins|baby|uncle|aunt|cousin|nephew|niece|grand\w+|friend|bestie|roommate|flatmate|boss|manager|"
        r"dogs?|cats?|pets?|puppy|kitten|parrot|rabbit|hamster|horse")
_I = r"\b(?:i['’]?m|i am|im|i['’]?ve|ive|i|we['’]?re|we are|we['’]?ve|we)\b"
_BY_THE_WAY = r"(?:\s+(?:also|really|actually|usually|always|never|still|only|just|mostly|mainly|currently|don['’]?t|do not|can['’]?t|cannot|absolutely|totally|personally|have been|been|kind of|sort of|both))*"
_ABOUT_ME = re.compile(
    rf"{_I}{_BY_THE_WAY}\s+(?:an?|the|from|called|named|based|vegetarian|vegan|married|single|left[- ]handed|colou?r[- ]?blind|allergic|into|\d{{1,2}}|live|living|work|working|study|studying|teach|play|speak|love|like|hate|prefer|use|own|drive|"
    r"ride|run|swim|cook|paint|sing|write|read|eat|drink|collect|grew|was born|come|have|got|go|do|stand|wear|support|follow|build|building|make|manage|lead|sell|moved|studied|worked|learn|learning|training|dance|draw|garden|travel|wake|sleep|pay|rent)\b"
    rf"|\b(?:my|our)\s+(?:[\w'’-]+\s+){{0,2}}?(?:name|{_KIN}|birthday|job|work|company|team|start-?up|shop|business|school|college|university|city|town|village|hometown|favou?rite|hobby|car|bike|scooter|laptop|phone|pc|computer|native|mother tongue|"
    r"language|project|garden|house|flat|apartment)\b|\bcall me\b|\bas an? [\w -]{3,30}(?: myself)?,? i\b", re.I)
# "Hey, i'm Meera." Small letters could be anything: "i'm late".
_I_AM_SOMEBODY = re.compile(r"\b[Ii](?:['’]?m| am) (?!I\b)[A-Z][a-zà-ÿ]{1,20}(?: [A-Z][a-zà-ÿ]{1,20})?(?=\s*(?:[.,!;:)]|$|\n| from\b| and\b| here\b| btw\b| by the way\b))|\b(?:[Tt]his is|[Ii]t['’]s) (?!I\b)[A-Z][a-zà-ÿ]{1,20} here\b")
_THEIR_LANGUAGE = re.compile(r"\b(?:main|mera|meri|mere|mujhe|hum|naa|naaku|nenu|maa|yo|soy|mi|me llamo|ich|mein|meine|je|mon|ma|moi)\b|मैं|मेर|मुझे|నేను|నా|నాకు|நான்|என்|আমি|আমার", re.I)
# So only for now, whatever the model thinks of it.
_FOR_NOW = re.compile(r"\b(?:today|tonight|tomorrow|yesterday|right now|at the moment|this (?:week|weekend|month|morning|afternoon|evening)|next (?:week|weekend|month)|is (?:tired|hungry|bored|busy|sick|late|stuck|stressed))\b", re.I)
_BIRTHDAY = re.compile(r"\bbirthday\b|\banniversary\b|\bborn\b", re.I)
_IF = re.compile(r"\b(?:if|wish|imagine|pretend|suppose|dream(?:t|ed)?|used to|kidding|joking|jk)\b", re.I)


class Unanswered(Exception):
    """The model wasn't there. The chat stays unread, and is read when it goes on, or at the next start."""


def _heard(result: object) -> object:
    from . import lately
    why = getattr(result, "unanswered", None)
    if why == "later":
        raise lately._Later
    if why == "error":
        raise Unanswered
    return getattr(result, "data", None)


def off() -> bool:
    from ..settings import tunables
    from . import service
    return service.is_paused() or not tunables.get("memory.notice")


# "Let's play a game: i'm a wizard called Orin and i live in a tower" was called right twice by a 4B model (2026-12-30).
_A_GAME = re.compile(r"\b(?:let['’]?s|can we|could we|shall we|wanna|want to|we can|you and i) (?:\w+ )?play\b(?! (?:football|soccer|cricket|tennis|badminton|chess|cards|golf|hockey|basketball|volleyball|music|some music|songs?)\b)"
                     r"|\b(?:rpg|role[- ]?play\w*|text[- ]adventure|dungeon\w*|d&d|dnd|in character|my character|game master)\b", re.I)


def _own(said: "list[dict]") -> "list[dict]":
    """The chat with only what they wrote themselves: what is pasted below it, or said by another in it, isn't about them,
    nor is who they are in a game, until they are out of it."""
    out, playing = [], False
    for r in said:
        if r["role"] != "user":
            out.append(r)
            continue
        text = whose_words.own_part(r["text"] or "")[0]
        playing = _A_GAME.search(text) is not None or playing and grounded._OUT_OF_IT.search(text) is None
        out.append({**r, "text": "" if playing else text})
    return out


def about_themselves(said: "list[dict]") -> "list[str]":
    """The sentences in which they speak of themselves. The model is pointed to them: asked for the facts of a whole chat, a
    4B model found those of half of twelve, and "most chats have none" was all it needed to look no further (2026-12-30)."""
    found: "list[str]" = []
    for r in _own(said):
        text = re.sub(r"https?://\S+", " ", r["text"] or "")
        if r["role"] != "user" or len(text) > 6_000:
            continue
        theirs = grounded.another_language(text) and _THEIR_LANGUAGE.search(text) is not None
        found += [" ".join(p.split())[:300] for p in re.split(r"(?<=[.!?…।\n])\s+", text) if p.strip() and (theirs or _ABOUT_ME.search(p) or _I_AM_SOMEBODY.search(p))]
    return list(dict.fromkeys(found))[-SENTENCES:]


def worth_it(said: "list[dict]") -> bool:
    return bool(about_themselves(said))


def _holds(text: str, quote: object, said: "list[dict]") -> bool:
    """Do their own words carry it? `said` as `_own` gives it."""
    if not grounded.said_so(quote, said) or _IF.search(str(quote)) or grounded.not_yet(text, str(quote)) and _NAMED.match(text) is None or grounded.in_jest(str(quote), said):
        return False
    if _FOR_NOW.search(text) and not _BIRTHDAY.search(text):
        return False
    if grounded.dead_wrong(text, said) or grounded.nobody_said_so(text, said) or grounded.somebody_elses(text, said):
        return False
    mine = " ".join(r["text"] for r in said if r["role"] == "user")
    have = whose_words._words(mine)
    if not grounded.in_english(mine):
        return True                                 # it is kept in English, and so has none of their words: the second look decides
    if re.search(r"\b(?:i|i['’]?\w{1,2}|im|ive|my|me|mine|myself|we|we['’]\w{2}|our|us)\b", str(quote), re.I) is None:
        return False                                # "a man called Fig" is in their words, and not about them
    # A name or a number nobody said is the model's, or stands in the examples above.
    words = re.findall(r"[^\W_][\w'’-]*", text)
    exact = [w for i, w in enumerate(words) if any(c.isdigit() for c in w) or i and w[0].isupper()]
    if not all(whose_words._said_something_like(re.sub(r"['’]s$", "", w.lower()), have) for w in exact):
        return False
    rest = {w for w in whose_words._words(text) if w not in whose_words._SHAPE and len(w) > 2}
    return not rest or 2 * sum(whose_words._said_something_like(w, have) for w in rest) >= len(rest)


def _known(said: "list[dict]") -> str:
    from . import lately
    return "\n".join(f"- {m['text']}" for m in lately._facts(said).values()) or "(nothing)"


def _sure(facts: "list[dict]", said: "list[dict]", call) -> "list[dict]":
    """Those that are right when they are looked at once more."""
    from ..models import gateway, oneshot
    from . import lately
    with gateway.without_thinking():
        result = call([{"role": "system", "content": CHECK},
                       {"role": "user", "content": f"The chat:\n{lately._script(said)}\n\nWritten down of PERSON:\n" + "\n".join(f"{chr(97 + i)}. {f['text']}" for i, f in enumerate(facts))}],
                      CHECKED, max_tokens=300, timeout_s=60.0, background=True)
    data = _heard(result)
    lines = data.get("lines") if isinstance(data, dict) else None
    right = {str(v.get("line")).strip().lower()[:1]: v.get("right") for v in lines if isinstance(v, dict)} if isinstance(lines, list) else {}
    # A small model on this PC talks itself out of what it saw. What is as good as copied from one sentence stays.
    small = isinstance(lines, list) and oneshot.active_is_local()
    return [f for i, f in enumerate(facts) if right.get(chr(97 + i)) is True or small and grounded.in_their_words(f["text"], said)]


_CALL_ME = re.compile(r"^(?:please )?call (?:me|them|him|her) (?P<name>[^\W\d_][\w'’-]*(?: (?!please|from|instead|not|now|by|when)[^\W\d_][\w'’-]*)?)\b.*$", re.I)


def _put(text: str) -> str:
    """As the others are written: "call me Sam please" is "Prefers to be called Sam."."""
    text = grounded.in_the_third_person(re.sub(r"\b(?:my|our)\b", "their", " ".join(text.split())))
    text = re.sub(r"^(?:their|his|her) (?=(?:" + _KIN + r"|name)\b)", "", text, flags=re.I)
    text = re.sub(r"^from (?=[^\W\d_])", "Is from ", text, flags=re.I)
    if m := _CALL_ME.match(text):
        text = f"Prefers to be called {m['name']}."
    return text[:1].upper() + text[1:]


def look(said: "list[dict]", call) -> "list[dict]":
    """What a chat says of them that lasts: [{"text", "said"}]. `said` is what lately.py reads, without plays and games."""
    from ..settings import tunables
    from . import lately
    said, sensitive = _own(said), bool(tunables.get("memory.sensitive"))
    result = call([{"role": "system", "content": SYSTEM.replace("{never}", _NEVER_AT_ALL if sensitive else _NEVER)},
                   {"role": "user", "content": f"Known already:\n{_known(said)}\n\nThe chat:\n{lately._script(said)}\n\nPERSON speaks of themselves here:\n" + "\n".join(f"- {t}" for t in about_themselves(said))}],
                  SCHEMA, max_tokens=500, timeout_s=120.0, background=True)
    data = _heard(result)
    facts = data.get("facts") if isinstance(data, dict) else None
    found: "list[dict]" = []
    for f in (facts if isinstance(facts, list) else [])[:2 * MOST]:
        if not isinstance(f, dict) or not isinstance(f.get("text"), str):
            continue
        text = _put(f["text"])
        if not 6 <= len(text) <= LONGEST or never_save.reason(text) or directives.is_directive(text) or not _holds(text, f.get("said"), said):
            continue
        if not sensitive and (never_save.sensitive_topic(text) or lately._HEALTH.search(text)) or lately._known_for_good(text):
            continue
        found.append({"text": text, "said": str(f["said"])})
    return _sure(found[:MOST], said, call) if found else []


def keep(facts: "list[dict]", said: "list[dict]", conversation_id: str, names: "set[str]" = frozenset()) -> int:
    """To memory, each with the reply it came from. `names`: of those who are known, which are written with a capital."""
    from . import folders, likes, service
    kept = 0
    for f in facts:
        text = with_capitals(right_year(f["text"]), names)
        words = set(grounded.WORDS.findall(f["said"].lower()))
        row = max((r for r in said if r["role"] == "user"), key=lambda r: len(words & set(grounded.WORDS.findall((r["text"] or "").lower()))), default=None)
        turn = db.connect().execute("SELECT id FROM turns WHERE conversation_id = ? AND seq_in_conversation = ?", (conversation_id, row["seq"])).fetchone() if row and "seq" in row else None
        try:
            got = service.remember(text, provenance=service.INFERRED, conversation_id=conversation_id, turn_id=turn["id"] if turn else None)
        except ValueError:                          # refused: a directive, never kept, paused
            log.info("a fact said in passing was not kept")
            continue
        kept += bool(got["stored"])
        # What it took the place of can be put back, as with every change read out of a chat (lately._change).
        for old in got["superseded"]:
            folders.log("replace", actor="agent", memory_id=old, detail={"new_id": got["id"], "old_text": (service.get(old) or {}).get("text", ""), "said": True})
        likes.notice_fact(text)
        hear_name(text, f["said"])
    return kept


# "Call me Alex": Home greets them by it, and the next chat too (Settings > General, `person.name`).
_NAMED = re.compile(r"^(?:(?P<is>(?:first |full |own )?name is)|(?:wants|likes|prefers|would like|asked) to be called|prefers being called|goes by) (?P<name>[^\W\d_][\w'’.-]*(?: [^\W\d_][\w'’-]*)?)\.?$", re.I)
_SAYS_NAME = re.compile(r"(?-i:\b[Ii](?:['’]?m| am) [A-Z][a-zà-ÿ]+)|\b(?:my (?:first |full |own |nick)?name(?:['’]?s| is)|call me|i['’]?m called|i go by|mera naam|naa peru|me llamo|mi nombre es|ich hei(?:ß|ss)e|je m['’]appelle)\b", re.I)


def hear_name(fact: str, quote: str) -> None:
    """What they are called from now on, where they said it themselves. "My name is" doesn't take the place of a name they chose."""
    from ..settings import service as settings_service
    m = _NAMED.match(fact.strip())
    if m is None or _SAYS_NAME.search(quote) is None or m["is"] and settings_service.get("person.name", ""):
        return
    name = m["name"].rstrip(".")
    settings_service.set_many({"person.name": name.split()[0] if m["is"] else name})


def name_goes(fact: str) -> None:
    """"Prefers to be called Alex" is forgotten: then Home and the next chat don't say it either."""
    from ..settings import service as settings_service
    m, called = _NAMED.match(fact.strip()), str(settings_service.get("person.name", "") or "")
    if m is not None and called and m["name"].rstrip(".").lower().split()[0] == called.lower().split()[0]:
        settings_service.set_many({"person.name": ""})
