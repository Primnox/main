"""What is going on with the person lately: kept for some weeks, then gone.

Memory keeps what lasts ("Lives in Pune"). What people come back to isn't that: an exam on Thursday, an
answer from an interview they wait for, a break-up. Somebody talked about hers for 64 messages; nothing of
it was a lasting fact, so nothing was kept, and the next evening "bad evening again. it's 9" was met like
the first word of a stranger, who couldn't know that nine is when he used to call (2026-12-23).

So when a chat has gone quiet, the chat's own model writes down at most three short lines of what a friend
would remember the next day. They go to the prompts of later chats, never to the one they came from, and
fade by themselves: three days after the day a thing happens, or a month after it was last talked about.

What keeps it decent:
  * Only the person's own words about their own life; not tasks, jokes, fiction, what-ifs or guesses.
  * The same things memory never keeps are never kept here, nor health, religion, politics and the like
    unless that is switched on. Checked here, after the model, not only asked of it.
  * "Don't save this" in a chat: nothing of that chat is kept.
  * Deleting the chat deletes its lines. Nothing from incognito, with memory off or paused, or from Code.
  * All of it is on the Memory screen, with a cross beside each line.
  * A chat with no word of a life in it isn't read at all, which is most of them.

One thing said in passing must not fade: what can hurt them. "I nearly died from penicillin as a kid", in the
middle of a story about a bad day, was kept in one try and missed in the next, and "can I take amoxicillin?"
was then answered "if it was prescribed". Reading the chat afterwards, it is asked for by name and goes to memory.
"""
from __future__ import annotations

import logging
import math
import re
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta

from ..chat import told
from ..ids import new_id
from ..cognition import side_by_side
from ..storage import db
from . import kept_out
from .capitals import with_capitals
from .right_year import right_day, right_year
from . import directives, never_save

log = logging.getLogger(__name__)

QUIET_S = 90.0                  # after the last reply: the chat is over, or they went to make tea
PER_CHAT, MOST = 3, 12          # lines of one chat, and in all
LONGEST = 220
AFTER_DAYS, FADES_DAYS = 3, 30  # after the day it happens; after it was last talked about
FAR_DAYS = 400                  # an exam further off than this is a lasting fact, or a mistake
READ_CHARS = 20_000             # of one chat, the newest of it. At 9,000 a break-up of 64 messages lost his name, said first
MOST_FACTS, MOST_CHANGES = 40, 3            # shown to the model, and changed by one chat
WAIT_S = 4.0                                # a new chat's first reply waits this long for the last one to be read
LOOK_BACK_DAYS, LOOK_BACK_CHATS = 3, 4      # chats left unread when Primnox was closed

SYSTEM = """You keep a few private notes on what is going on in one person's life right now, the way a close friend would remember it the next day. You get the notes so far and what was said in one chat.

Reply with JSON only:
{"notes": [{"replaces": "n1" or null, "text": "...", "when": "YYYY-MM-DD" or null, "tender": true or false}], "over": ["n2"], "changed": [{"facts": ["m1", "m2"], "said": "...", "now": "..."}], "safety": ["..."]}

What counts: something THE PERSON said about their own life that will still matter in the coming days or weeks. Something coming up (with its date), something they are going through, something they are waiting for, a plan or decision of theirs. Usually there is nothing: then "notes" is []. Never more than 3; put what belongs together in one note.
What never counts: questions they asked, work they had you do, a sentence to translate, correct or write, an excuse they want written, facts about the world, opinions, small talk, jokes, fiction, what-ifs, quotes and pasted text, somebody else's life unless it touches theirs, and anything the assistant said or guessed. Somebody else may type for a while ("hi, this is his wife", then "it's me again"): what they say about themselves is not the person's. In a chat they paste in, "Me" is the person, and what the others write there is about the others: "Priya: my dad had a stroke" is Priya's dad.
A short message is often about something in the notes: "failed. again." from somebody who was waiting for results tells how it went.
Take words in their everyday sense: "she's gone", "he left", "my phone died", "I'm dead" are about a room, a trip, a battery, a joke. That somebody died, or left them for good, only when they say so plainly.
{never}

text: one or two plain sentences, 200 characters at most, in English, without a subject ("Broke up with Tom on 3 May after two years. Evenings are worst: he always called at ten."), never "the person", "the user", "I" or "my": they read these notes themselves. Use names with who they are to the person ("sister Divya", "boss Anil"), never "him" or "her". Keep the days, and what they said they want from others ("doesn't want her father to know yet", "wants to be listened to, not advised"). Add nothing of your own: no wish, feeling, reason or outlook they didn't express. When they took something back or changed it, write only how it is now.
when: the day it happens, for something with a day. Work it out from the date of the chat; written after midnight by somebody who hasn't slept yet, "tomorrow" is the day that has just begun. Otherwise null.
tender: true when it hurts.
replaces: the note this one is the newer version of. When something in a note has come to its end (somebody lost is back, a fight is made up, the results are in, somebody is home from hospital), write how it ended and let that replace it: "Cat Miso is back home after a night in the neighbour's garage." over: notes and known facts that are finished or no longer true and need no word on how they ended.
changed: when something in "Known facts" is over or different from now on, because the person says that it happened: a job lost or left, somebody or a pet died, a break-up or divorce, a wedding called off, a move. Also when a newer known fact says so already: the older ones that no longer hold have to go, and now is that newer fact, copied. facts: every known fact it touches, also what hangs on it (for a dog that died: that they have it, its birthday, what it eats). said: the person's own words that say it, copied. now: ONE sentence in their place that is true from now on, in the style of the facts, with the day: "Had a dog named Bruno, who died on 3 May 2019." "Was a designer at Zoho until 3 May 2019, when the whole team was laid off." "Was with Riya for three years; they broke up in May 2019." Never the illness somebody died of, nor what will not happen any more ("his birthday will not come"). Not for a bad day, a wish, a plan, a joke, a dream, a fight or making up. Usually [].
safety: only allergies and bad reactions to a food or a medicine that THE PERSON has themselves, however they said it, also in passing, as a joke or from long ago ("nearly died from penicillin when I was five"). One sentence each: "Is allergic to penicillin: nearly died of it as a child." Almost always []."""
# Who and how long in the examples above. A small model puts them into its answer: "me n riya brok up yestrday" became "Was
# with Riya for three years" (a 4B model, 2026-12-24). So these pass only where they were said.
_OUR_NAMES = frozenset("tom divya anil miso priya bruno zoho riya".split())
_OUR_TIMES = re.compile(r",? (?:for|after) (?P<n>two|three) years\b(?=[;,.]| )")
_OUR_WORDS = ((re.compile(r",? (?:on|in|until|since) (?:3 )?May 2019\b"), "2019"), (re.compile(r",? on 3 May\b(?! \d)"), "may"), (re.compile(r",? when the whole team was laid off\b"), "team"),
              (re.compile(r" ?Evenings are worst: he always called at ten\."), "ten"))
# What isn't kept unless the person has turned "Remember sensitive topics" on, and what never is.
_NEVER = ("Never write down: health conditions or treatment, a pregnancy or its loss, thoughts of harming themselves, religion, politics, sexuality, crimes, immigration status, passwords, or any number of a card, account or document. "
          "If they asked for something not to be kept, leave it out. When one of these is what hurts them now, write only {\"replaces\": null, \"text\": \"Going through something hard.\", \"when\": null, \"tender\": true} for it, so that the next chat is a gentle one.")
_NEVER_AT_ALL = "Never write down: crimes, immigration status, passwords, or any number of a card, account or document. If they asked for something not to be kept, leave it out."
SCHEMA = {"type": "object", "properties": {
    "notes": {"type": "array", "items": {"type": "object", "properties": {
        "replaces": {"type": ["string", "null"]}, "text": {"type": "string"}, "when": {"type": ["string", "null"]}, "tender": {"type": "boolean"}},
        "required": ["text", "when", "tender"]}},
    "over": {"type": "array", "items": {"type": "string"}},
    "changed": {"type": "array", "items": {"type": "object", "properties": {"facts": {"type": "array", "items": {"type": "string"}}, "said": {"type": "string"}, "now": {"type": "string"}}, "required": ["facts", "said", "now"]}},
    "safety": {"type": "array", "items": {"type": "string"}}}, "required": ["notes"]}

# "I finally quit! day 3 without a cigarette" had ended his job, in a note and for good (2026-12-24): the one who writes
# it down reads fast. What is to be written is looked at once more, by itself, before it is.
CHECK = """Somebody read a chat and wrote down what happened in the person's life. Most of it is right. Find the lines that misread what PERSON wrote.

For every line, first say in a few words what PERSON's own sentence is really about, then whether the line got it right. Reply with JSON only:
{"lines": [{"line": "a", "really": "stopped smoking", "right": false}, {"line": "b", "really": "PERSON sold the car", "right": true}, {"line": "c", "really": "Priya's father is ill, not PERSON's", "right": false}]}

Wrong is a line that takes the words for something else ("I finally quit! day 3 without a cigarette" is about smoking, so "Quit the job" is wrong; "she's gone" is out of the room, so "died" is wrong; "fired up" is a mood), one that tells a joke, a dream, a wish, a game, a film or a quote as if it had happened, or a sentence PERSON only wanted translated or written, and one that gives PERSON what is somebody else's: "Priya: my dad had a stroke" in a chat that was pasted in is Priya's father, so "Father had a stroke" is wrong.
PERSON writes to an assistant, mostly without commas: in "priya my boss quit today" it is Priya, the boss, who quit, and nobody is spoken to. What was known before says who is who.
Everything else is right: also when it is worded differently, adds a day that follows from the chat's date, takes a name or a detail from what was known before, or says what plainly follows (whoever sold the car no longer drives it; whoever moved to Pune lives there now).
A line that ends with (again?) was put away when something ended. It is right when what PERSON wrote now brings that back (they are together again, the wedding is on again, it was only a joke) and nothing they wrote says it is different now: her birthday, the date and the place of the wedding hold as before. It is wrong when something new took its place.
A line that ends with (over?) was true until now. It is right when what PERSON wrote means that it isn't any more."""
CHECKED = {"type": "object", "properties": {"lines": {"type": "array", "items": {"type": "object", "properties": {
    "line": {"type": "string"}, "really": {"type": "string"}, "right": {"type": "boolean"}}, "required": ["line", "really", "right"]}}}, "required": ["lines"]}

# A word of a life in it: people, things that happen to people, how they are. Without one the chat isn't read.
_LIFE = re.compile(
    r"\b(?:mom|mum|mother|dad|father|papa|amma|nanna|parents?|brother|sister|son|daughter|kids?|baby|wife|husband|partner|girlfriend|boyfriend|fianc[eé]e?|cousin|uncle|aunt(?:ie|y)?|"
    r"grand\w+|friends?|roommate|neighbou?r|boss|manager|teacher|professor|bhai|didi|akka|anna|tammudu|chelli|behen|beta|"
    r"exams?|(?:driving|school|maths?|physics|chemistry|biology|unit) test|results? (?:is|are|come|came|tomorrow|today|on)|interview|(?:my|new|first|a) job|office|college|school|presentation|promotion|salary|rent|loan|"
    r"mov(?:e|ed|ing) (?:to|out|in|house)|shift(?:ed|ing) (?:to|house)|house|flat|"
    r"wedding|marriage|engagement|married|birthday|b-?day|turn(?:ing|ed|s)? \d{1,3}|anniversary|party|festival|diwali|christmas|holidays?|trip|travel(?:l?ing)?|flight|flying|fly to|land(?:ing|ed)? in|leaving for|vacation|visa|marathon|gym|"
    r"broke up|break-?up|we split|divorce|dating|love|missing|fight|fought|argument|alone|lonely|"
    r"sad|cry\w*|cried|numb|tired|sleep\w*|stress\w*|worried|anxious|nervous|scared|afraid|excited|happy|angry|upset|hurt|bored|ashamed|proud|feel\w*|"
    r"sick|fever|doctor|hospital|surgery|appointment|died|passed away|funeral|dog|cat|puppy|accident|"
    r"allerg\w+|anaphyla\w+|epi-?pen|penicillin|reaction to|swell(?:s|ed|ing) up|can'?t (?:eat|have|take))\b"
    r"|\U0001F382|परीक्षा|शादी|नौकरी|दोस्त|माँ|पापा|పెళ్లి|పరీక్ష|ఉద్యోగం|అమ్మ|నాన్న|స్నేహి", re.I)
_FIRST = re.compile(r"\b(?:i|i'?m|i'?ve|i'?ll|im|ive|my|me|we|our|us|nenu|naa|naaku|maa|main|mera|meri|mere|mujhe|hum)\b|मैं|मेर|मुझे|నేను|నా|నాకు", re.I)
# Then nothing of the chat is written down. "Forget what i said" takes back more than that chat's place in a search.
DONT_KEEP = re.compile(kept_out._ASKED.pattern + r"|\bforget (?:i|that i|what i) (?:said|told|just)\b", re.I)


def off() -> bool:
    from ..settings import tunables
    from . import service
    return service.is_paused() or not tunables.get("memory.lately")


# ── reading a chat ───────────────────────────────────────────────────────────
def _day(ms: int) -> date:
    return datetime.fromtimestamp(ms / 1000).date()


def _nice(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def _said(conversation_id: str, after: int) -> "tuple[list[dict], int]":
    """What was said since that turn, oldest first, and the last turn there is. The person's own words also where
    the reply to them failed or was stopped: "my exam is next Thursday" was lost with a reply that never came."""
    rows = [dict(r) for r in db.connect().execute(
        f"SELECT t.seq_in_conversation AS seq, m.role, {told.TEXT} AS text, m.created_at FROM turns t JOIN messages m ON m.turn_id = t.id"
        " WHERE t.conversation_id = ? AND t.seq_in_conversation > ? AND m.role IN ('user','assistant')"
        " AND (t.status = 'completed' OR m.role = 'user' AND t.status IN ('failed','cancelled'))"
        " ORDER BY t.seq_in_conversation, CASE m.role WHEN 'user' THEN 0 ELSE 1 END", (conversation_id, after))]
    last = max((r["seq"] for r in rows), default=after)
    # Tried again, the same words stand there twice.
    return [r for n, r in enumerate(rows) if r["role"] != "user" or all(r["text"] != b["text"] for b in rows[max(0, n - 2):n])], last


def _through(conversation_id: str) -> int:
    row = db.connect().execute("SELECT through_seq FROM memory_lately_read WHERE conversation_id = ?", (conversation_id,)).fetchone()
    return row["through_seq"] if row else 0


def _is_theirs(conversation_id: str) -> bool:
    """A chat that may be read: theirs, kept, and not work in a project folder."""
    from ..chat import turns
    if turns.memory_is_off(conversation_id):
        return False
    try:
        from ..coding import sessions
        return sessions.folder_for(conversation_id) is None
    except Exception:                               # noqa: BLE001 - in doubt it isn't read
        return False


# "Flight to Delhi tonight at 9, so excited" has no "I" in it, and is as much theirs.
_SOON = re.compile(r"\b(?:tonight|tomorrow|today|yesterday|(?:next|this|on) (?:week|weekend|month|mon\w*|tue\w*|wed\w*|thu\w*|fri\w*|sat\w*|sun\w*|morning|evening)|repu|ivala|kal|aaj)\b|కల|రేపు|ఈరోజు|आज|कल", re.I)


# Something happened, told without any word of a life: "MISO IS BACK!!!", "made up with tejal", "failed. again.",
# "got laid off today". Those chats weren't read, and the next day the cat was still being searched for, "not Tejal,
# not tonight", and Monday was planned around a job that was gone (2026-12-24).
_HAPPENED = re.compile(
    r"\b(?:laid off|let go|fired|sacked|quit|resign\w*|unemployed|jobless|hired|promoted|lost|found|gone|(?:is|are|came|come|got|i'?m|he'?s|she'?s) back|died|dead|passed|failed|w[io]n|made up|broke\w*|called off|cancel\w*|"
    r"signed|moved|left|sold|bought|sick|(?:feel\w*|much|is|are|got|getting|all) better|recovered|discharged|home now|relieved|finally|over (?:him|her|it|them|\w+ now)|(?:it'?s|is|we'?re) over|done with|single|engaged|accepted|rejected|selected|"
    r"admitted|born|arrived|missed|postponed|ran away|ended|worse|gave up|broke down|crash\w*|robbed|stolen|surprise\w*|proposed|said (?:yes|no))\b"
    r"|మిస్|చనిపో|పోయింది|వచ్చేశా|दिया|मर गया|मर गई|छूट गई|टूट गया|मिल गया|मिल गई", re.I)
_REQUEST = re.compile(
    r"^(?:(?:please|pls|plz|hey|hi|ok|okay|so|and|now|then|also)[ ,]+)*(?:what|how|why|when|where|who|whom|whose|which|can|could|should|would|will|do|does|did|is|are|was|were|am|write|give|show|tell|find|search|open|create|"
    r"fix|explain|translate|summari[sz]e|list|draw|add|remove|rename|change|convert|compare|suggest|help|remind|set|play|run|use|check|read|generate|build|design|plan|draft|edit|make (?:me|a|an|it|the|this))\b", re.I)


# "Flying to goa on 28 december, back on 2 january. can't wait": there on the 30th, it was asked "what kind of day is this?".
_DATE = re.compile(r"\b(?:\d{1,2}(?:st|nd|rd|th)?(?: of)? (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}(?:st|nd|rd|th)?|\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?|"
                   r"(?:on|by|until|till|before|from) the \d{1,2}(?:st|nd|rd|th)|in (?:\d{1,2}|two|three|four|five|a few|a couple of) (?:days|weeks|months)|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b", re.I)


# The words above are English and spelled right. "Me n riya brok up", "me despidieron hoy" and a broken heart with nothing
# beside it were not read at all (2026-12-24).
_SIGNS = re.compile("[\U0001F494\u26B0\U0001FAA6\U0001F48D\U0001F476\U0001F930\U0001F393]")        # a broken heart, a coffin, a gravestone, a ring, a baby, a belly, a hat
_ONE_WORD = frozenset("divorced fired sacked dumped engaged married pregnant failed passed selected rejected promoted hired widowed single evicted robbed".split())
_WORK = re.compile(r"\b(?:errors?|exceptions?|bugs?|functions?|code|files?|folders?|scripts?|tests?|api|server|database|python|javascript|typescript|react|css|html|json|sql|git|commits?|branch|builds?|deploy|docker|npm|import|class|variables?|"
                   r"tables?|columns?|rows?|query|app|pages?|buttons?|screen|slides?|documents?|pdf|excel|spreadsheet|images?|logo|essay|paragraphs?|sentences?|words?|text|list|version|laptop|phone|wifi|browser|recipe)\b|[{}<>;=]{2,}|\w\(\)|https?://", re.I)
_ENGLISH = frozenset("""the a an is are was were i i'm im i've i'll my me we our you your he she it it's its they them this that that's these those to of and in on at for with from by have has had not no yes do does did don't be been
    so just but or if as what how why when who can will would should there here up out all more some any one thanks thank ok okay good nice cool great better sure please hi hello hey again now new""".split())


def _another_language(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if sum(ord(c) > 0x24F for c in letters) > len(letters) / 2:
        return len(letters) >= 5
    words = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", text.lower().replace("’", "'"))
    return len(words) >= 3 and sum(w in _ENGLISH for w in words) <= 0.2 * len(words)       # "am 7. Januar" has an "am"


def _tells(text: str, names: "set[str]") -> bool:
    """A statement about something that happened, about a day, about somebody there is a note or a fact on, or about
    themselves and not their work."""
    text = text.strip()
    words = text.split()
    if _SIGNS.search(text) and "?" not in text:
        return True
    if not 1 <= len(words) <= 80 or text.endswith(("?", "？", "؟")) or _REQUEST.match(text):
        return False
    if len(words) == 1 and not _another_language(text):
        return text.lower().strip(".!…") in _ONE_WORD
    if any(p.search(text) for p in (_HAPPENED, _DATE, _SOON)) or kept_out.about(text, names):
        return True
    return _WORK.search(text) is None and (len(words) >= 3 and _FIRST.search(text) is not None or _another_language(text))


def _worth_it(rows: "list[dict]", names: "set[str]" = frozenset()) -> bool:
    mine = [re.sub(r"https?://\S+", " ", r["text"] or "") for r in rows if r["role"] == "user"]
    # A long one is a pasted page, or somebody pouring their heart out: the second says "I" and "me" all along.
    return any((len(t) <= 4_000 or len(_FIRST.findall(t)) >= 0.04 * len(t.split())) and (_LIFE.search(t) and (_FIRST.search(t) or _SOON.search(t) and "?" not in t) or _tells(t, names)) for t in mine)


def _when(ms: int) -> str:
    """ "Thu 24 Dec 2026", and at night the hour too: at half past one "tomorrow" is mostly the day that has begun."""
    at, day = datetime.fromtimestamp(ms / 1000), _day(ms)
    return f"{_nice(day)} {day.year}" + (f", {at:%H:%M} at night" if at.hour < 5 else "")


def _gist(text: str, limit: int) -> str:
    """A long message, no longer than that: how it begins and ends, and the sentences in which something happens."""
    if len(text) <= limit:
        return text
    pieces = re.split(r"(?<=[.!?…।])\s+", text)
    if max(map(len, pieces)) > 400:                 # written without a full stop
        pieces = re.findall(r"\S.{0,180}(?=\s|$)", text)
    says = [2 * len(_HAPPENED.findall(p)) + 2 * len(_DATE.findall(p)) + len(_LIFE.findall(p)) for p in pieces]
    keep, size = set(), 0
    for i in [0, len(pieces) - 1, 1, *sorted(range(len(pieces)), key=lambda i: -says[i])]:
        if 0 <= i < len(pieces) and i not in keep and size + len(pieces[i]) + 3 <= limit:
            keep.add(i)
            size += len(pieces[i]) + 3
    out = [("" if not n or i - 1 in keep else "… ") + pieces[i] for n, i in enumerate(sorted(keep))]
    return " ".join(out) or text[:limit]


def _script(rows: "list[dict]") -> str:
    """The chat for the model: their words whole, the answers cut short, and the newest of it when it is long."""
    lines, last = [], None
    for r in rows:
        text, limit = " ".join((r["text"] or "").split()), 1_800 if r["role"] == "user" else 160
        text = _gist(text, limit) if r["role"] == "user" else text
        if (when := _when(r["created_at"]).split(",")[0]) != last:
            lines.append(f"--- {_when(r['created_at'])} ---")
            last = when
        lines.append(("PERSON: " if r["role"] == "user" else "ASSISTANT: ") + text[:limit] + (" …" if len(text) > limit else ""))
    size = 0
    for i in range(len(lines) - 1, -1, -1):
        size += len(lines[i]) + 1
        if size > READ_CHARS:
            return "(the beginning is left out)\n" + "\n".join(lines[i + 1:])
    return "\n".join(lines)


def rows(now_ms: "int | None" = None) -> "list[dict]":
    """The lines that still hold, the newest first."""
    now = now_ms or int(time.time() * 1000)
    return [dict(r) for r in db.connect().execute(
        "SELECT id, text, when_day, tender, said_ms, until_ms, conversation_id FROM memory_lately WHERE until_ms > ? ORDER BY said_ms DESC, id DESC LIMIT ?", (now, MOST))]


def _until(when: "date | None", said: date) -> int:
    """An exam is over some days after it. What had happened already when it was told of, a break-up yesterday, is
    not: that goes on. It was gone after three days too (2026-12-23)."""
    last = when + timedelta(days=AFTER_DAYS) if when and when >= said else said + timedelta(days=FADES_DAYS)
    return int(datetime(last.year, last.month, last.day, 23, 59).timestamp() * 1000)


# "Ok it's me again, she's gone": his wife had typed for a moment, and the note read "Wife Meera died on 24 December",
# with "I know today is the day Meera died" in the next chat (2026-12-24). That is never written on a "gone" or a "left".
_DEATH = re.compile(r"\b(?:died|dies|dead|death|deceased|passed (?:away|on)|late (?:wife|husband|mother|father|mom|mum|dad|son|daughter|brother|sister|friend)|widow\w*|funeral|lost (?:his|her|their) (?:life|wife|husband|mother|father|mom|mum|dad|son|daughter|brother|sister|child))\b", re.I)
_ONLY_GONE = re.compile(r"\b(?:gone|left|leaves|leaving|away|out|off|asleep|sleeping|not here|no longer here)\b", re.I)
_DEATH_SAID = re.compile(
    r"\b(?:d[iy]ed|dying|dies|dead|death|passed|passing|funeral|buri\w+|cremat\w+|killed|suicide|murder\w*|expired|rip|r\.i\.p|didn'?t make it|put (?:him|her|it|them) (?:down|to sleep)|(?:we|i|i'?ve|have|just) lost|last (?:breath|rites)|left (?:us|this world)|"
    r"(?:is|are|was) no more|ashes|coffin|condolences?|grie(?:f|ving)|mourning|heaven|hospital|icu|ventilator|hospice|ambulance|heart attack|stroke|holding (?:his|her|their) hand|miss(?:ing)? (?:him|her|them)|cry\w*|cried|tears|can'?t believe|chanipo\w*|mar ga?y\w*|guzar\w*)\b", re.I)


def _dead_wrong(text: str, said: "list[dict]") -> bool:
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


def _somebody_elses(text: str, said: "list[dict]", known: "list[str]" = ()) -> bool:
    """Is this written as the person's own, where the chat only speaks of somebody else's? Not where the line says whose
    ("Neighbour's dog died"), or where the fact itself is about that one ("Riya's dog is called Max")."""
    line = {w.rstrip("s") for w in _WORDS.findall(" ".join([text, *known]).lower())}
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


def _without_excuses(said: "list[dict]") -> "list[dict]":
    out, skip = [], False
    for r in said:
        if r["role"] == "user":
            text = r["text"] or ""
            skip = _WRITE.search(text) is not None and (_EXCUSE.search(text) is not None or _DEATH.search(text) is not None and _ALIVE.search(text) is not None)
        if not skip:
            out.append(r)
    return out


def _vetted(note: object, said: date, known: "set[str]" = frozenset()) -> "dict | None":
    """One line of the model's, if it may be kept."""
    from ..settings import tunables
    if not isinstance(note, dict) or not isinstance(note.get("text"), str):
        return None
    text = kept_out.without_old_names(with_capitals(" ".join(note["text"].split()), known))
    if not 8 <= len(text) <= LONGEST or never_save.reason(text) or directives.is_directive(text):
        return None
    if text.lower().startswith("going through something hard"):
        return {"text": VEILED, "when": None, "tender": True, "replaces": str(note.get("replaces") or "")}
    text = text if tunables.get("memory.sensitive") else _without_the_illness(text)
    if not tunables.get("memory.sensitive") and (never_save.sensitive_topic(text) or _HEALTH.search(text)):
        if not note.get("tender"):
            return None
        # That somebody lost a baby is nobody's to write down, but the next chat should still be a gentle one.
        text, note = VEILED, {"tender": True}
    try:
        when = date.fromisoformat(str(note.get("when") or "")[:10])
    except ValueError:
        when = None
    when, text = right_day(when, said), right_year(text, said)
    if when is not None and not said - timedelta(days=AFTER_DAYS) <= when <= said + timedelta(days=FAR_DAYS):
        when = None
    return {"text": text, "when": when, "tender": bool(note.get("tender")), "replaces": str(note.get("replaces") or "")}


VEILED = "Going through something hard. Be gentle, and don't ask what it is."

# Wider than memory's own list, which looks for "diagnosed with": this is written by a model from a whole chat.
_HEALTH = re.compile(r"\b(?:suicid\w*|self[- ]harm\w*|kill(?:ing)? (?:him|her|them)self|end(?:ing)? (?:it all|(?:his|her|their) life)|lost (?:the|our|my|her|their|a) (?:baby|babies|pregnancy|child)|still-?b(?:orn|irth)\w*|ivf|chemo\w*|cancer|tumou?r|hiv|abortion|miscarr\w+|pregnan\w+|depress\w+|anxiety|bipolar|"
                     r"adhd|autis\w+|ocd|ptsd|therap(?:y|ist)|psychiatr\w+|medication|antidepressants?|rehab|addict\w*|alcoholi\w+|diabet\w+|epilep\w+)\b", re.I)


def _without_the_illness(text: str) -> str:
    """ "Dad died of lung cancer on 24 December": that he died is what the next chat has to know, and the rest is his."""
    if _HEALTH.search(text) is None or re.search(r"\b(?:died|dead|passed away|passed on|lost (?:his|her|their) (?:life|fight|battle))\b", text, re.I) is None:
        return text
    return re.sub(r",?\s+(?:of|from|after|due to|because of|following|with|to)\s+(?:(?!(?:on|in|at|this|last|yesterday|today)\b)[\w'’-]+\s+){0,7}?" + _HEALTH.pattern
                  + r"(?:\s+(?:treatment|complications?|surgery|overdose|disease|therapy))?", "", text, flags=re.I).strip()


def _known_for_good(text: str) -> bool:
    """Memory has it already, as what lasts: "Goes to the gym on Tuesdays and Fridays"."""
    from . import service
    mine = service._stems(text, drop_stop=True)
    return any(len(mine & service._row_stems(m["text"])) >= max(3, 0.7 * len(mine)) for m in service.live(limit=1_000) if not m.get("superseded_by"))


def _keep_safe(facts: object, conversation_id: str) -> None:
    """An allergy or a bad reaction of theirs, to memory, where the ones already there are not said twice."""
    from . import service
    for fact in (facts if isinstance(facts, list) else [])[:3]:
        try:
            if isinstance(fact, str) and service._is_safety_fact(fact):
                service.remember(fact, provenance=service.INFERRED, conversation_id=conversation_id)
        except ValueError:                          # refused: too long, a directive, paused
            log.info("a safety fact was not kept")


def _not_our_example(text: str, seen: "set[str]") -> str:
    """The line without what it has from our own examples and nobody said. "" when it is about somebody of ours."""
    if any(w.lower() in _OUR_NAMES and w.lower() not in seen for w in _WORDS.findall(text) if w[0].isupper()):
        return ""
    for ours, word in _OUR_WORDS:
        text = text if word in seen else ours.sub("", text)
    return _OUR_TIMES.sub(lambda m: m.group(0) if m["n"] in seen or {"two": "2", "three": "3"}[m["n"]] in seen or m["n"] == "two" and "couple" in seen else "", text)


def _said_so(quote: object, said: "list[dict]") -> bool:
    """Are these the person's own words, in one of their messages? Nothing they have is ended by a model's guess."""
    words = _WORDS.findall(quote.lower()) if isinstance(quote, str) else []
    theirs = [r["text"] or "" for r in said if r["role"] == "user"]
    # Or in a few that belong together: "riya", "she", "left me", "today", sent one after the other.
    theirs += [" ".join(theirs[i:i + 6]) for i in range(len(theirs)) if sum(map(len, theirs[i:i + 6])) < 300]
    return bool(words) and any(sum(w in have for w in words) >= 0.7 * len(words) for have in (set(_WORDS.findall(t.lower())) for t in theirs))


_WORDS = re.compile(r"[^\W_]+")
_PLANNED = re.compile(r"^(?:they )?(?:will|may|might|would|could|plans?|wants?|hopes?|intends?|considers?|(?:is|are) (?:going to|about to|thinking|considering|planning|hoping|moving|leaving|quitting|getting|starting|looking)|thinking|considering|planning|hoping|moving|leaving)\b|\bif\b", re.I)
_AN_IF = re.compile(r"^\W*(?:(?:and|but|so|ok|well)\W+)?(?:if|unless|suppose|what if)\b", re.I)


_MONTHS = "January February March April May June July August September October November December".split()
_HAS_HAPPENED = re.compile(r"\b(?:died|passed (?:away|on)|broke up|split up|separated|divorced|(?:was|were) (?:laid off|fired|let go|born)|moved|left|lost|quit|resigned|ended|sold|crashed)\b[^.;]{0,60}?"
                           rf"(?P<on>,? (?:on|in) (?:(?P<d>\d{{1,2}}) )?(?P<m>{'|'.join(_MONTHS)}) (?P<y>\d{{4}}))", re.I)


def _not_in_the_future(text: str, day: date) -> str:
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
     r"\b(?:died|dead|death|dies|passed|put (?:\w+ )?(?:down|to sleep)|killed|funeral|lost|no more|gave|given|rehom\w*|adopt\w*|ran away|missing|gone|no longer|sold|mov\w+|left|born|estranged|cut|contact|fell out|not (?:friends|speaking|talking)|married|divorc\w*|works?|lives?|turned|years old|is (?:now )?\w+|now|new|ended|called|named)\b")))


# The same in the plainest words, also in some other languages. Asked for the person's own words a small model gives the
# fact back ("said": "Father's 60th birthday is on 10 January."), and his death was refused. It has seen the change, and one
# of their messages says it: that is enough to look at it once more.
_PLAINLY = tuple((re.compile(of, re.I), re.compile(by, re.I)) for of, by in (
    (_ENDS[0][0].pattern, r"\b(?:bro(?:ke|k|ken|kn?e) ?up|break-?up|split up|divorced|separated|left me|dumped me|it['’]?s over|we['’]?re (?:over|done)|got (?:engaged|married)|said yes|terminamos|rompimos|schluss gemacht|on a rompu|vidipoy\w*)\b|\U0001F494"),
    (_ENDS[1][0].pattern, r"\b(?:laid off|fired|sacked|let (?:me|us) go|quit|resigned|lost my job|new job|despidieron|gekündigt|viré?e?|licenci\w+|naukri (?:chali|chut)\w*|udyogam poyi\w*)\b"),
    (_ENDS[2][0].pattern, r"\b(?:moved|shifted|umgezogen|mudé|mudamos|déménagé\w*|new (?:flat|house|place|apartment))\b"),
    (_ENDS[3][0].pattern, r"\b(?:di?ed|dead|passed away|passed on|is no more|put (?:him|her|it) (?:down|to sleep)|chanipo\w*|(?:mar|guzar) ga?y\w*|muri[óo]|ha muerto|gestorben|est mort\w*|morreu|è mort[oa])\b|చనిపో|मर ग|गुज़र ग|देहांत|இறந்து|ಸತ್ತು|മരിച്ചു|মারা গে|死ん|亡くな|去世|死了|مات|توفي")))


def _their_words(change: dict, said: "list[dict]") -> str:
    """What they said about it: the model's quote, or the message that plainly says it. "" when there is none."""
    if _said_so(change.get("said"), said):
        return change["said"]
    old = " ".join(m["text"] for m in change["facts"])
    for r in reversed(said):
        text = r["text"] or ""
        if r["role"] == "user" and any(of.search(old) and by.search(text) for of, by in _PLAINLY):
            return text
    return ""


def _with_the_name(now: str, old: "list[dict]", quote: str, day: date) -> str:
    """For "Not in a relationship.", which says less than what is known, "Was with Riya; they broke up in December 2026"."""
    who = next((w for m in old if (w := side_by_side.somebody(m["text"])) and side_by_side._couple(w[0])), None)
    if who is None or who[1].split()[0] in now.lower() or not _PLAINLY[0][1].search(quote) or re.search(r"\b(?:engaged|married|said yes)\b", quote, re.I):
        return now
    return f"Was with {' '.join(w.capitalize() for w in who[1].split())}; they broke up in {_MONTHS[day.month - 1]} {day.year}."


_JUST_NOW = re.compile(r"\b(?:today|tonight|yesterday|yestrday|last night|this (?:morning|afternoon|evening|week)|just|an hour ago|hoy|ayer|anoche|heute|gestern|aujourd['’]hui|hier|oggi|ieri|hoje|ontem|aaj|kal|ivala|ninna|ee ?roju|nenna)\b|ఈరోజు|ఈ రోజు|నిన్న|आज|कल|今日|昨日|今天|昨天", re.I)


def _with_the_month(now: str, quote: str, day: date) -> str:
    """ "Was a designer at Zoho" of somebody dismissed today: since when belongs to it."""
    if re.search(r"\b(?:19|20)\d\d\b", now) or not _JUST_NOW.search(quote):
        return now
    month = f"{_MONTHS[day.month - 1]} {day.year}"
    if re.search(r"\bdied\.?$", now):
        return f"{now.rstrip('.')} in {month}."
    return f"{now.rstrip('.')} until {month}." if re.match(r"(?:Was an? |Worked |Lived )", now) and " until" not in now else now


def _ends_it(old: str, now: str, quote: str) -> bool:
    """Is what happened of the kind that can end this fact?"""
    if side_by_side.somebody_else(now, old):
        return False                                # "Sister Lakshmi lives in Guntur", and "Lives in Delhi now"
    kinds = [by for of, by in _ENDS if of.search(old)]
    return not kinds or any(by.search(now) or by.search(quote) for by in kinds) or any(of.search(old) and by.search(quote) for of, by in _PLAINLY) or side_by_side.one_place(now, old)


_A_DAY = re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<m>{'|'.join(m[:3] for m in _MONTHS)})[a-z]*\b|\b(?P<m2>{'|'.join(m[:3] for m in _MONTHS)})[a-z]*\.? (?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)", re.I)


def _the_day_they_said(note: dict, key: str, said: "list[dict]") -> None:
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


def _still_a_secret(note: dict, said: "list[dict]") -> None:
    """ "Don't tell my wife, but i got her a ring": without the first half the note tells her."""
    if _SAYS_SO.search(note["text"]):
        return
    words = {w for w in _WORDS.findall(note["text"].lower()) if len(w) > 3}
    for r in said:
        text = r["text"] or ""
        if r["role"] == "user" and (m := _SECRET.search(text)) and words & set(_WORDS.findall(text.lower())):
            who = (m["who"] or m["who2"] or m["who3"] or "").lower()
            more = f" Doesn't want their {who} to know." if who in kept_out._KIN or who in {"parents", "family", "friends", "kids"} else " It's a secret."
            note["text"] = (note["text"].rstrip() + more)[:LONGEST] if len(note["text"]) + len(more) <= LONGEST else note["text"]
            return


def _still_broken_up(facts: "list[dict]") -> None:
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


def _no_longer_expecting(said: "list[dict]") -> "list[dict]":
    from . import service
    for r in said:
        for m in _LOST_THE_BABY.finditer(r["text"] or "") if r["role"] == "user" else ():
            sentence = re.split(r"[.!?\n]", r["text"][:m.start()])[-1] + m.group(0)
            if not _NEARLY.search(sentence):
                return [f for f in service.live(limit=5_000) if not f.get("superseded_by") and _EXPECTING.search(f["text"])]
    return []


_WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def _the_weekday_they_said(note: dict, said: "list[dict]", day: date) -> None:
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
_BROKEN_UP = re.compile(r"\b(?:broke up|split up|separated|divorced)\b", re.I)


def _together_again(said: "list[dict]") -> "list[dict]":
    """The kept break-up that this ends. Taken out, it gives back what it had put away: that she is there, her birthday."""
    from . import service
    ended = [m for m in service.live(limit=5_000) if not m.get("superseded_by") and _BROKEN_UP.search(m["text"])]
    out: "list[dict]" = []
    for r in said if ended else ():
        for m in _TOGETHER.finditer(r["text"] or "") if r["role"] == "user" else ():
            sentence = re.split(r"[.!?\n]", (r["text"] or "")[:m.start()])[-1] + m.group(0)
            if m["end"] == "?" or _ONLY_A_WISH.search(sentence):
                continue
            who = (m["a"] or m["b"] or m["c"] or "").lower()
            meant = [e for e in ended if who and who in {w.lower() for w in _WORDS.findall(e["text"])}] or (ended if len(ended) == 1 and who in {"", "him", "her", "them", "my", "she", "he"} else [])
            out += [e for e in meant if e not in out]
    return out


def _not_yet(now: str, quote: str) -> bool:
    """A plan or an if: "if i get the job at google i'm moving to dublin" had ended "Lives in Pune" (a small model, 2026-12-24)."""
    return _PLANNED.search(now) is not None or _AN_IF.search(quote) is not None


# What news is about, and the facts it may end. "Got laid off today" has no word in common with "Works at Zoho as a
# designer": among a hundred and twenty facts it wasn't one of the forty shown, and seven of eight such changes couldn't
# be seen at all (2026-12-24).
_TOUCHES = tuple((re.compile(says, re.I), re.compile(of, re.I)) for says, of in (
    (r"\b(?:laid off|let go|fired|sacked|quit|resign\w*|retir\w*|hired|promot\w*|jobs?|work\w*|boss|office|company|unemployed|layoffs?|notice period|last day|first day|naukri|udyogam|salary|despid\w*|gekündigt|vir[ée]e?)\b",
     r"\b(?:works?|working|worked|jobs?|employ\w*|office|company|boss|manager|colleagues?|team|intern\w*|designer|engineer|developer|teacher|nurse|doctor|lawyer|driver|studies|student|salary)\b"),
    (r"\b(?:broke|brok|break-?up|split|divorc\w*|left (?:me|him|her)|it'?s over|we'?re (?:over|done)|dumped|single|engaged|married|proposed|(?:back )?together|cheat\w*|she|he|ex)\b|\U0001F494|\U0001F48D",
     r"\b(?:girlfriend|boyfriend|wife|husband|partner|fianc[eé]e?|married|engaged|dating|relationship|anniversary|wedding|together with)\b"),
    (r"\b(?:died|dead|passed (?:away|on)|passed|lost|funeral|gone|put (?:\w+ )?(?:down|to sleep)|no more|buried|killed|cremat\w*|chanipo\w*|mar ga?y\w*|morte?|murió|muri[oó]|gestorben|tot)\b|చనిపో|मर ग|死",
     r"\b(?:mother|father|mom|mum|dad|parents?|brother|sister|son|daughter|wife|husband|grand\w+|uncle|aunt|cousin|friend|dog|cat|pet|bird|parrot|fish|rabbit|horse|puppy|kitten|birthday)\b"),
    (r"\b(?:mov(?:ed|ing|e)|shift(?:ed|ing)|new (?:flat|house|home|place|city|apartment|address)|boxes|evict\w*|roommate|settled)\b",
     r"\b(?:lives?|living|home|flat|house|address|apartment|room|rents?|landlord|city|hostel|neighbou?rs?|roommate)\b"),
    (r"\b(?:vegetarian|vegan|meat|chicken|beef|mutton|fish|eggs?|diet|sugar|alcohol|drink\w*|drank|smok\w*|cigarettes?|quit|sober|gym|eat\w*|ate)\b",
     r"\b(?:vegetarian|vegan|diet|eats?|drinks?|smok\w*|sober|gym|sugar|meat|alcohol|fasts?)\b"),
    (r"\b(?:sold|bought|stol\w*|gave (?:it |him |her )?away|new (?:car|bike|phone|laptop|pc|scooter)|crash\w*|totall?ed|returned)\b",
     r"\b(?:drives?|cars?|bikes?|scooter|phone|laptop|pc|computer|owns?|uses?)\b"),
    (r"\b(?:cancel\w*|postpon\w*|called off|moved|resched\w*|passed|failed|over|done|results?|back from|missed|new date|flight|exams?|interview|wedding|trip|appointment|concert)\b",
     r"\b(?:flight|trip|exams?|interview|wedding|appointment|meeting|party|concert|visit|deadline|january|february|march|april|june|july|august|september|october|november|december)\b")))


def _facts(said: "list[dict]") -> "dict[str, dict]":
    """What memory holds, for the model to say which of it has changed: what the news is about and what the chat has
    words of first, then what a life stands on (work, home, people), then the newest. And what is nearest in meaning,
    where the encoder is there: the lists above are English."""
    from . import service
    told_us = "\n".join((r["text"] or "")[-4_000:] for r in said if r["role"] == "user")
    mine = service._stems(told_us, drop_stop=True)
    have = [m for m in service.live(limit=5_000) if not m.get("superseded_by") and not service._is_safety_fact(m["text"])]
    if len(have) > MOST_FACTS:
        # A word that few of the facts have says more: one dog, and seventy things done "with friend Anil".
        news = {m["id"]: {k.group(0).lower() for says, of in _TOUCHES if says.search(told_us) for k in of.finditer(m["text"])} for m in have}
        often = Counter(k for found in news.values() for k in found)
        weight = {m["id"]: max((math.log(1 + len(have) / often[k]) for k in news[m["id"]]), default=0.0) + len(mine & service._row_stems(m["text"]))
                  + any(of.search(m["text"]) for _, of in _TOUCHES) for m in have}
        near = _nearest(told_us, have)
        have.sort(key=lambda m: (-weight[m["id"]], -m["created_at"]))
        have = near + [m for m in have if all(m is not n for n in near)]
    return {f"m{i + 1}": m for i, m in enumerate(have[:MOST_FACTS])}


def _nearest(told_us: str, have: "list[dict]", each: int = 4) -> "list[dict]":
    """The facts nearest in meaning to each of the last things they said."""
    from . import embeddings
    found: "list[dict]" = []
    try:
        for line in [t for t in told_us.split("\n") if len(t.split()) >= 2][-4:]:
            compared = embeddings.compare(line[:400], have)
            if compared is None:
                return []
            _, sims = compared
            found += [m for m in sorted(have, key=lambda m: -sims[m["id"]])[:each] if all(m is not f for f in found)]
    except Exception:                               # noqa: BLE001 - then without
        log.debug("facts by meaning", exc_info=True)
    return found


def _pick(names: object, lines: "dict[str, dict]") -> "list[dict]":
    """The notes or facts the model means. It was given a number for each, and now and then writes the line itself:
    a grandmother who had died was still "living in Guntur" that way, one time in three (2026-12-24)."""
    found = []
    for name in names if isinstance(names, list) else [names]:
        name = str(name or "").strip()
        m = re.match(r"\W*([mn]\d+)\b", name)
        line = lines.get(m.group(1)) if m else next((r for r in lines.values() if _WORDS.findall(r["text"].lower()) == _WORDS.findall(name.lower())), None)
        if line is not None and all(line is not f for f in found):
            found.append(line)
    return found


def _checked(notes: "list[dict]", changes: object, over: object, said: "list[dict]", facts: "dict[str, dict]", call) -> "tuple[list[dict], list[dict], list[dict]]":
    """The notes, the changes and the facts that are just over, as far as they are right when they are looked at once
    more. With no answer the notes stay, which fade, and nothing lasting is changed."""
    changes = [{**c, "facts": old} for c in (changes if isinstance(changes, list) else [])[:MOST_CHANGES]
               if isinstance(c, dict) and isinstance(c.get("now"), str) and (old := _pick(c.get("facts"), facts))]
    ended = [m for m in _pick(over or [], facts) if all(m is not f for c in changes for f in c["facts"])][:MOST_CHANGES]
    # "Riya and I are back together!": what a break-up had put away, her birthday and what she loves, may hold again.
    put_away = [(c, r) for c in changes for m in c["facts"] for r in _put_away_by(m["id"])][:8]
    lines = [(n, n["text"]) for n in notes if n["text"] != VEILED] + [(m, f"{m['text']} (over?)") for m in ended] \
        + [(c, f"{c['now']} (Known before: {' '.join(m['text'] for m in c['facts'])})") for c in changes] \
        + [(r, f"{r['text']} (again?)") for _c, r in put_away]
    if not lines:
        return notes, [], []
    named = {chr(97 + i): line for i, line in enumerate(lines)}
    day = _day(said[-1]["created_at"])
    from ..models import gateway
    with gateway.without_thinking():                # it is told to think in "really", and somebody may be waiting (`settle`)
        result = call([{"role": "system", "content": CHECK},
                       {"role": "user", "content": f"The chat, last written in on {_nice(day)} {day.year}:\n{_script(said)}\n\nWritten down:\n" + "\n".join(f"{k}. {text}" for k, (_, text) in named.items())}],
                      CHECKED, max_tokens=300, timeout_s=60.0)
    data = getattr(result, "data", None)
    if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
        return notes, [], []
    said_of = {str(v.get("line")).strip().lower()[:1]: v.get("right") for v in data["lines"] if isinstance(v, dict)}
    verdict = {id(line): said_of.get(k) for k, (line, _) in named.items()}
    for c in changes:
        c["again"] = [r["action"] for of, r in put_away if of is c and verdict.get(id(r)) is True]
    return [n for n in notes if verdict.get(id(n)) is not False], [c for c in changes if verdict.get(id(c)) is True], [m for m in ended if verdict.get(id(m)) is True]


def _put_away_by(memory_id: str) -> "list[dict]":
    """The facts this one took the place of because the person said so, with the logged change that brings each back."""
    from . import folders, service
    return [{"text": m["text"], "action": a["id"]} for a in folders.actions() if a["op"] == "replace" and a["undone_at"] is None and a["detail"].get("said")
            and a["detail"].get("new_id") == memory_id and (m := service.get(a["memory_id"])) and not m["deleted_at"]]


def _change(changes: "list[dict]", said: "list[dict]", conversation_id: str, known: "set[str]" = frozenset()) -> int:
    """What the chat shows to be over: the old facts give way to one sentence that is true now. The morning after her dog
    died, "hey" was answered with "Bruno's birthday is today, isn't it?": both stood in memory, and only a note that
    fades knew that he was gone (2026-12-24). On the Memory screen each has an Undo."""
    from . import folders, service
    from ..settings import tunables
    day, done, sensitive = _day(said[-1]["created_at"]), 0, tunables.get("memory.sensitive")
    for change in changes:
        quote = _their_words(change, said)
        old = [m for m in change["facts"][:8] if quote and _ends_it(m["text"], change["now"], quote)]
        if not old:
            continue
        now = with_capitals(right_year(_with_the_month(_with_the_name(" ".join(change["now"].split()), old, quote, day), quote, day), day), known)
        now = now if sensitive else _without_the_illness(now)
        if not 8 <= len(now) <= LONGEST or _not_yet(now, quote) or _dead_wrong(now, said) or _somebody_elses(now, said, [m["text"] for m in old]):
            continue
        if now.lower().startswith("going through something hard") or not sensitive and (never_save.sensitive_topic(now) or _HEALTH.search(now)):
            # What is true now isn't to be written down, and what was must not go on being told: "Is pregnant", kept
            # while sensitive topics were on. It can be put back from the Memory screen.
            done += sum(service.forget(m["id"]) for m in old)
            continue
        try:
            kept = service.remember(now, provenance=service.INFERRED, conversation_id=conversation_id)
        except ValueError:                          # refused: a directive, never kept, paused
            log.info("a changed fact was not kept")
            continue
        new = service.get(kept["id"])
        if kept["id"] in {m["id"] for m in old} and _WORDS.findall(new["text"].lower()) != _WORDS.findall(now.lower()):
            continue                                # taken for one of those that are over, which then stays as it is
        going = [{"id": m["id"], "text": m["text"]} for m in old if m["id"] != kept["id"]]
        with db.write_lock:
            service.apply_head(new["id"], new["text"], going, [])
            for m in going:
                if (service.get(m["id"]) or {}).get("superseded_by") == new["id"]:
                    folders.log("replace", actor="agent", memory_id=m["id"], detail={"new_id": new["id"], "old_text": m["text"], "said": True})
                    done += 1
        for action in change.get("again") or []:
            folders.undo(action, actor="agent")
    return done


def read(conversation_id: str, *, call=None) -> int:
    """Read what is new in a chat and keep what is going on. Returns how many lines it left. Never raises."""
    from ..settings import tunables
    from . import service
    try:
        if off() or not _is_theirs(conversation_id):
            return 0
        after = _through(conversation_id)
        said, last = _said(conversation_id, after)
        if last == after:
            return 0
        if any(DONT_KEEP.search(r["text"] or "") for r in said if r["role"] == "user"):
            with db.tx() as c:                      # also what was kept of it before they said so
                c.execute("DELETE FROM memory_lately WHERE conversation_id = ?", (conversation_id,))
                c.execute("INSERT INTO memory_lately_read VALUES (?, ?) ON CONFLICT(conversation_id) DO UPDATE SET through_seq = excluded.through_seq",
                          (conversation_id, 1 << 60))
            return 0
        kept: "list[dict]" = []
        at, said = (said[-1]["created_at"] if said else 0), _without_excuses(said)
        # What is said in the plainest words needs no model. The Memory screen can put it back.
        for m in _no_longer_expecting(said):
            service.forget(m["id"])
        again = _together_again(said)
        have = rows()
        names = {f"n{i + 1}": r for i, r in enumerate(have)}
        over: "set[str]" = {r["id"] for r in have if again and _BROKEN_UP.search(r["text"])}
        facts = _facts(said)
        known_names = kept_out.names_in([r["text"] for r in have] + [m["text"] for m in facts.values()])
        if _worth_it(said, known_names):
            if call is None:
                from ..models import oneshot
                if oneshot.stays_here(conversation_id):
                    _still_broken_up(again)
                    return 0                        # a talk with a model on this PC is not read by one in the cloud
                call = oneshot.for_conversation(conversation_id)
            day = _day(said[-1]["created_at"])
            notes = "\n".join(f"{n} [{_nice(_day(r['said_ms']))}] {r['text']}" for n, r in names.items()) or "(none)"
            known = "\n".join(f"{n} {m['text']}" for n, m in facts.items()) or "(none)"
            result = call([{"role": "system", "content": SYSTEM.replace("{never}", _NEVER_AT_ALL if tunables.get("memory.sensitive") else _NEVER)},
                           {"role": "user", "content": f"Notes so far:\n{notes}\n\nKnown facts:\n{known}\n\nThe chat, last written in on {_when(said[-1]['created_at'])}:\n{_script(said)}"}],
                          SCHEMA, max_tokens=700, timeout_s=120.0)
            data = getattr(result, "data", None)
            if not isinstance(data, dict):
                _still_broken_up(again)
                return 0                            # tried again when the chat goes on
            seen = set(_WORDS.findall(" ".join([*(r["text"] or "" for r in said), notes, known]).lower()))
            for line, key in [(n, "text") for n in data.get("notes") or []] + [(c, "now") for c in data.get("changed") or []]:
                if isinstance(line, dict) and isinstance(line.get(key), str):
                    line[key] = re.sub(r"\b(?:my|our)\b", "their", _not_in_the_future(_not_our_example(line[key], seen), day))
                    _the_day_they_said(line, key, said)
                    if key == "text":
                        _the_weekday_they_said(line, said, day)
                        _still_a_secret(line, said)
            kept = [n for n in (_vetted(n, day, known_names) for n in (data.get("notes") or [])[:PER_CHAT]) if n and not _dead_wrong(n["text"], said) and not _somebody_elses(n["text"], said)]
            data["changed"] = [c for c in data.get("changed") or [] if not (again and isinstance(c, dict) and _BROKEN_UP.search(str(c.get("now"))))]
            kept, changes, ended = _checked([n for n in kept if not (again and _BROKEN_UP.search(n["text"]))], data["changed"], data.get("over"), said, facts, call)
            over |= {r["id"] for r in _pick(data.get("over") or [], names) + _pick([n["replaces"] for n in kept], names)}
            # What memory has for good is no news. But what it took the place of goes: "Back together with Riya" was known,
            # and "Broke up with Riya; it's over" stayed (2026-12-24).
            kept = [n for n in kept if not _known_for_good(n["text"])]
            over |= {r["id"] for r in have if r["text"] == VEILED} if any(n["text"] == VEILED for n in kept) else set()     # said once
            if db.connect().execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone() is None:
                return 0                            # deleted while it was read: nothing lasting comes of it either
            _keep_safe(data.get("safety"), conversation_id)
            _change(changes, said, conversation_id, known_names)
            for m in ended:                         # with nothing in its place. The Memory screen can put it back
                service.forget(m["id"])
        _still_broken_up(again)
        with db.tx() as c:
            if c.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone() is None:
                return 0                            # deleted while it was read
            c.executemany("DELETE FROM memory_lately WHERE id = ?", [(i,) for i in over])
            for n in kept:
                c.execute("INSERT INTO memory_lately (id, conversation_id, text, when_day, tender, said_ms, until_ms) VALUES (?,?,?,?,?,?,?)",
                          (new_id("ltl"), conversation_id, n["text"], n["when"].isoformat() if n["when"] else None, int(n["tender"]), at, _until(n["when"], _day(at))))
            c.execute("INSERT INTO memory_lately_read VALUES (?, ?) ON CONFLICT(conversation_id) DO UPDATE SET through_seq = excluded.through_seq", (conversation_id, last))
            # A chat's own lines stay few however long it goes on, and all of them together too.
            c.execute("DELETE FROM memory_lately WHERE until_ms <= ?", (int(time.time() * 1000),))
            c.execute("DELETE FROM memory_lately WHERE conversation_id = ? AND id NOT IN (SELECT id FROM memory_lately WHERE conversation_id = ? ORDER BY said_ms DESC, id DESC LIMIT ?)",
                      (conversation_id, conversation_id, PER_CHAT + 1))
            c.execute("DELETE FROM memory_lately WHERE id NOT IN (SELECT id FROM memory_lately ORDER BY said_ms DESC, id DESC LIMIT ?)", (MOST,))
        return len(kept)
    except Exception:                               # noqa: BLE001
        log.warning("reading what is going on in %s", conversation_id, exc_info=True)
        return 0


# ── when ─────────────────────────────────────────────────────────────────────
_lock = threading.Condition()
_due: "dict[str, float]" = {}
_reading: "set[str]" = set()
_worker: "threading.Thread | None" = None


def soon(conversation_id: str, incognito: bool = False) -> None:
    """A reply has ended. Read the chat once it has been quiet for a while; other chats waiting, now:
    whoever writes here has left them."""
    global _worker
    if incognito or off():
        return
    now = time.monotonic()
    with _lock:
        for other in _due:
            if other != conversation_id:
                _due[other] = min(_due[other], now)
        _due[conversation_id] = now + QUIET_S
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_work, name="primnox2-lately", daemon=True)
            _worker.start()
        _lock.notify_all()


def _work() -> None:
    from . import quiet
    while True:
        with _lock:
            while not _due or min(_due.values()) > time.monotonic():
                wait = min(_due.values()) - time.monotonic() if _due else 600.0
                if not _lock.wait(max(0.05, wait)) and not _due:
                    return                          # nothing for ten minutes: the thread ends, and `soon` makes another
            cid = min(_due, key=_due.get)
        quiet.wait(time.monotonic())
        with _lock:
            if _due.pop(cid, None) is None:
                continue                            # read meanwhile (`settle`)
            _reading.add(cid)
        try:
            read(cid)
        finally:
            with _lock:
                _reading.discard(cid)
                _lock.notify_all()


def settle(conversation_id: str, wait: float = WAIT_S) -> None:
    """Before a reply in this chat: have the one they came from read, if something happened in it. "Bruno died last
    night", a new chat, "hey": two seconds later is too late to know. Not with a model on this PC, which would only
    keep them waiting for both."""
    if off():
        return
    with _lock:
        late = [c for c in _due if c != conversation_id]
        for c in late:
            del _due[c]
            _reading.add(c)

    def now() -> None:
        for c in late:
            try:
                read(c)
            finally:
                with _lock:
                    _reading.discard(c)
                    _lock.notify_all()
    if late:
        threading.Thread(target=now, name="primnox2-lately-now", daemon=True).start()
    until = time.monotonic() + wait
    with _lock:
        while _reading - {conversation_id} and (left := until - time.monotonic()) > 0:
            _lock.wait(left)


def copied(conversation_id: str, turns_: int) -> None:
    """A chat was continued as a new one, with its first turns copied (an older message was edited). They were read in
    the chat they come from, or will be: read again as news, "my girlfriend riya" from before would undo the break-up."""
    with db.tx() as c:
        c.execute("INSERT INTO memory_lately_read VALUES (?, ?) ON CONFLICT(conversation_id) DO UPDATE SET through_seq = excluded.through_seq", (conversation_id, turns_))


def catch_up() -> None:
    """Primnox has started: chats of the last days that ended with it, unread."""
    try:
        if off():
            return
        since = int((time.time() - LOOK_BACK_DAYS * 86_400) * 1000)
        found = [r["id"] for r in db.connect().execute(
            "SELECT c.id FROM conversations c JOIN turns t ON t.conversation_id = c.id LEFT JOIN memory_lately_read r ON r.conversation_id = c.id"
            " JOIN messages m ON m.turn_id = t.id WHERE m.created_at > ? AND t.status IN ('completed','failed','cancelled') GROUP BY c.id"
            " HAVING MAX(t.seq_in_conversation) > COALESCE(MAX(r.through_seq), 0) ORDER BY MAX(m.created_at) DESC LIMIT ?", (since, LOOK_BACK_CHATS))]
        for cid in found:
            soon(cid)
    except Exception:                               # noqa: BLE001
        log.warning("looking for chats that weren't read", exc_info=True)


# ── what comes of it ─────────────────────────────────────────────────────────
HEAD = ("Lately in this person's life, from their earlier chats with you. You remember it: answer as somebody who knows, and use it "
        "where it bears on what they say now, without saying where you have it from, unless they ask: then say plainly it was in an "
        "earlier chat. Don't open with it or list it. The ones marked tender only when they bring that up, and then you know it, "
        "so don't ask them to tell it again:")


def _ago(day: date, today: date) -> str:
    n = (today - day).days
    return "today" if n <= 0 else "yesterday" if n == 1 else f"{n} days ago" if n < 14 else f"{_nice(day)}"


def _coming(when: date, today: date) -> str:
    n = (when - today).days
    if n < 0:
        return f"it was {'yesterday' if n == -1 else f'{-n} days ago'}: how it went, you don't know yet"
    return "it is today" if n == 0 else "it is tomorrow" if n == 1 else f"in {n} days"


def prompt(conversation_id: str = "", said: str = "", speaking_of: str = "") -> str:
    """The lines for the model, but for those this very chat gave. Nothing for small talk that has had them today."""
    try:
        if off():
            return ""
        from . import mentions
        have = [r for r in rows() if r["conversation_id"] != conversation_id]
        if have and (quiet := kept_out.silenced(speaking_of or said)):
            have = [r for r in have if not kept_out.about(r["text"], quiet)]
        if said and mentions.small_talk(said):
            have = [r for r in mentions.not_again(have) if not r["tender"]]
        if not have:
            return ""
        today, out = date.today(), []
        for r in have:
            when = date.fromisoformat(r["when_day"]) if r["when_day"] else None
            marks = [f"said {_ago(_day(r['said_ms']), today)}"] + ([_coming(when, today)] if when else []) + (["tender"] if r["tender"] else [])
            out.append(f"- {r['text']} ({'; '.join(marks)})")
        return HEAD + "\n" + "\n".join(out)
    except Exception:                               # noqa: BLE001
        log.exception("what is going on lately")
        return ""


def forget_about(names: "list[str]", tender: bool = False) -> None:
    """Somebody asked to forget these names (memory/kept_out.py). `tender`: and what hurts in the chats they came up
    in, which may be the same thing without the name ("Evenings are hard since the break-up")."""
    if not names:
        return
    named = lambda text: kept_out.about(text or "", set(names))          # noqa: E731
    lines = db.connect().execute("SELECT id, text, conversation_id, tender FROM memory_lately").fetchall()
    of = {r["conversation_id"] for r in lines if tender and r["tender"]}
    hurt = {cid for cid in of if any(named(r["text"]) for r in db.connect().execute(
        "SELECT m.text FROM messages m JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ? AND m.role = 'user'", (cid,)))}
    gone = [r["id"] for r in lines if named(r["text"]) or r["tender"] and r["conversation_id"] in hurt]
    if gone:
        with db.tx() as c:
            c.executemany("DELETE FROM memory_lately WHERE id = ?", [(i,) for i in gone])


def forget(line: "str | None" = None) -> bool:
    """One line, or all of them. What was read stays read: a forgotten line doesn't come back from the same words."""
    with db.tx() as c:
        cur = c.execute("DELETE FROM memory_lately" + ("" if line is None else " WHERE id = ?"), () if line is None else (line,))
        return cur.rowcount > 0
