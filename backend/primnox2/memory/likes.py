"""How this person likes to be answered: learned from how they talk, and then left alone.

Primnox answered everybody the same way. Somebody who had asked for "shorter" twenty times asked again in
the next chat. Memory didn't cover it: it holds facts, and refuses orders (directives.py) for good reason.
So this keeps seven small choices, each one of two sides or nothing, and nothing else. Whatever anybody
writes, the worst it can do is make an answer shorter or plainer, so a pasted text can't plant an order.

Three things say what somebody likes, from strong to weak:

  a wish   "from now on keep it short", "I hate bullet points", a memory the model wrote down ("Prefers
           short replies", from any language), or a choice on the Memory screen. Counts at once, for good.
  an ask   "shorter", "too long", "simpler please", the buttons under a reply. It is about that one
           answer, but the same ask again and again is a like: ADOPT of them, clearly more than the other way.
  a habit  how they write themselves: lower case and "lol", or whole polite sentences; emoji or none.

And then it settles. After SETTLE asks, or SETTLE_HABIT messages, a choice is fixed: no habit moves it any
more, and only a wish, a click, or CHANGE asks in a row for the other side do. Somebody who stays the same
gets the same Primnox every day, to the letter: the lines in the prompt don't change by a single character,
which is also what a provider's prompt cache wants. One strange evening changes nothing: a single chat counts for at
most ASKS_A_CHAT asks and HABIT_A_CHAT messages, so nothing is fixed, or turned over, by one.

It is all on this PC, on the Memory screen with the reason for each, and gone with "delete everything".
Nothing is read from an incognito chat, with memory off or paused, or from pasted text.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time

from ..storage import db

log = logging.getLogger(__name__)

ADOPT, SETTLE = 3, 6                    # asks for one side, before it is followed and before it is fixed
CLEARLY = 3                             # and this many times as many as for the other side
CHANGE = 10                             # in a row for the other side, before what is fixed changes. At 6 somebody who asks for
                                        # both now and then was turned over every few months
ADOPT_HABIT, SETTLE_HABIT = 15, 60      # messages of their own that show it
MOSTLY = 0.7                            # of them written that way
ASKS_A_CHAT, HABIT_A_CHAT = 3, 12       # somebody saying goodbye with 35 waving hands was put down as fond of emoji, for good
LONGEST = 400                           # letters: beyond it a message is mostly something pasted, or a letter to somebody

# trait: {side: (what the model is told, what the person reads)}
TRAITS: "dict[str, dict[str, tuple[str, str]]]" = {
    "length": {"short": ("Short: the answer first, then stop. A few lines at most unless they ask for more.", "Short answers"),
               "long": ("Thorough: the reasons, the steps and an example, not only the answer.", "Detailed answers")},
    "words": {"simple": ("Everyday words. No jargon, or say in a few words what it means.", "Simple words"),
              "expert": ("They know the subject: skip the basics and use the proper terms.", "Straight to the expert part")},
    "tone": {"casual": ("Relaxed and casual, the way a friend texts, without overdoing it.", "A casual tone"),
             "formal": ("Polite, in full sentences, no slang.", "A polite, formal tone")},
    "lists": {"no": ("Running text: no bullet points, headings or cards unless they ask for them.", "No bullet points"),
              "yes": ("Lists and headings where they help: they like to scan.", "Lists they can scan")},
    "emoji": {"no": ("No emoji.", "No emoji"), "yes": ("An emoji now and then is welcome.", "An emoji now and then")},
    "asking": {"do": ("Don't ask before starting: make the sensible choice, do it, and say in a word what you chose.", "Gets on with it, asks little"),
               "ask": ("Check with them before anything that could go two ways.", "Asks before it decides")},
    "jokes": {"yes": ("A dry joke now and then is welcome.", "A joke now and then"), "no": ("No jokes.", "No jokes")},
}

# ── what they say ────────────────────────────────────────────────────────────
_ANSWERS = r"(?:answers?|repl(?:y|ies)|responses?|messages?|explanations?|texts?|paragraphs?)"
_SHORT = r"(?:short(?:er)?|brief(?:er)?|concise|to the point|crisp|small(?:er)?|quick)"
_LONG = r"(?:long(?:er)?|detailed|in[- ]depth|thorough|complete|full)"
_MORE_OF_IT = r"(?:,? (?:and )?[\w-]+){0,4}"          # "short, crisp and simple answers", "thorough, step by step explanations"
_FEW = (r"(?:(?:in |with |under |below |within |max(?:imum)?(?: of)? |at most |no more than |less than |only |just )*"
        r"(?:(?:one|two|three|1|2|3|a (?:single|couple of|few))(?:(?: or | to | ?- ?)(?:two|three|four|2|3|4))? (?:short )?(?:lines?|sentences?)|(?:\d{1,2}|1[0-4]\d) words))")
# The whole message, or a clause of it, is about the answer. "Make the email shorter" is about the email.
_ASKS: "dict[tuple[str, str], str]" = {
    ("length", "short"): r"(?:(?:way |that'?s |thats |it'?s |its )?too (?:long|much text|much)|(?:a bit |much |even )?shorter|short please|make it short|(?:in|keep it) short|(?:be|keep it) brief|briefly|tl;?dr|"
                         rf"{_FEW}|{_SHORT} {_ANSWERS} (?:only|please)|(?:only|just) {_SHORT} {_ANSWERS}|{_SHORT}{_MORE_OF_IT} {_ANSWERS} only|"
                         r"(?:in |just )?(?:one|1|a single) (?:line|sentence|word)|in a nutshell|(?:just|only) the answer|(?:no|without|skip the|drop the) explanations?|(?:code|answer) only|(?:just|only) (?:the )?code|(?:just|only) (?:tell|give) me the (?:answer|main (?:thing|point))|get to the point|"
                         r"(?:i'?m |im |i am )?not (?:gonna |going to )?read(?:ing)? (?:all )?(?:that|this)|too many words|cut (?:it|to the chase)|shorten (?:it|this)|"
                         r"(?:konchem |thoda |kaafi )?(?:short|chinna|chinnaga|chhota|chota) (?:ga|mein|me)(?: cheppu| batao| bolo)?|(?:chhota|chota|sankshep) (?:mein|me)? ?(?:batao|bolo)|antha (?:long|pedda) (?:vaddu|oddu)|itna lamba (?:nahi|mat)|छोटा|संक्षेप में|చిన్నగా చెప్పు|క్లుప్తంగా)",
    ("length", "long"): r"(?:more detail(?:s|ed)?|(?:in|with) (?:more |some )?detail|(?:explain|tell me|say) more|elaborate|go deep(?:er)?|go into detail|in depth|(?:explain|tell me) everything(?: in (?:full |more |great )?detail)?|too short|longer(?: please)?|expand(?: on (?:this|that|it))?|give me everything|"
                        r"(?:thoda |konchem )?detail(?:s)? (?:mein|me|ga)(?: batao| cheppu)?|inka cheppu|vivaranga|विस्तार से|వివరంగా(?: చెప్పు)?)",
    ("words", "simple"): r"(?:simpler|(?:in |use )?(?:simple|simpler|plain|easy|easier|normal) (?:words|terms|english|language)|(?:explain|tell me|say it|talk)(?: (?:it|this|that|things|everything|stuff|to me|me)){0,3} (?:simply|like i'?m (?:five|5|a (?:kid|child))|(?:like )?to a (?:kid|child))|eli5|"
                         r"too (?:technical|complicated|complex)|what does (?:that|this|it) even mean|i (?:don'?t|didn'?t|dont|didnt) (?:get|understand) (?:it|this|that|a word)|(?:aasaan|simple) (?:shabdon|bhasha) (?:mein|me)|artham kaledu|samajh nahi aaya|समझ नहीं आया|అర్థం కాలేదు)",
    ("words", "expert"): r"(?:skip the (?:basics|intro|theory)|i know (?:the basics|what (?:that|it) is|this (?:already|part))|(?:don'?t|dont|no need to) explain the basics|more technical|go technical)",
    ("lists", "no"): r"(?:(?:no|without|stop (?:with )?(?:the )?|enough (?:with )?(?:the )?|drop the|not (?:in )?) ?(?:bullet ?points?|bullets|lists?|headings?|markdown|formatting|cards?)|(?:don'?t|dont) (?:use|give me|write|make) (?:bullet ?points?|bullets|lists?|headings?|cards?))",
    ("lists", "yes"): r"(?:(?:in|as|use|with|give me) (?:bullet ?points?|bullets|a list)|bullet ?points? please|list (?:it|them) (?:out|down))",
    ("emoji", "no"): r"(?:no|without|stop (?:using |with )?(?:the )?|(?:don'?t|dont) use|less|enough) ?emojis?",
    ("emoji", "yes"): r"(?:use|add|with|more) (?:some )?emojis?",
    ("asking", "do"): r"(?:just do it|(?:don'?t|dont|stop|quit) ask(?:ing)?(?: me)?(?: (?:so many |all these )?questions)?|(?:you|u) (?:decide|choose|pick)|(?:just |you |u )(?:decide|choose|pick) (?:for me|it yourself|yourself)|your call|up to you|whatever you think(?: is best)?|surprise me|do whatever)",
    ("asking", "ask"): r"(?:ask me (?:first|before(?: (?:you|u) (?:do|start|change|make|decide|send|write)(?: \w+)?| doing \w+| (?:any|every)thing)?)|check with me(?: first)?|(?:don'?t|dont) (?:assume|decide for me|just do (?:it|things)))",
    ("jokes", "no"): r"(?:(?:no|stop (?:with )?(?:the )?|enough) jok(?:es|ing)|be serious|not funny|this is(?:n'?t| not) (?:a joke|funny))",
    ("jokes", "yes"): r"(?:(?:that|this|you)(?:'?s| was|'?re| are)? (?:so |really |actually )?(?:funny|hilarious)|good one|(?:tell|make) (?:me )?(?:more )?jokes)",
}
_ALWAYS = (r"(?:from now on|from today|always|in general|generally|every ?time|going forward|by default|ever again|all (?:the time|your|of your)|whenever you|when(?:ever)? (?:you|u) (?:answer|reply|write|explain)|"
           r"hereafter|permanently|for (?:ever|good)|ever(?=[ .!]*$)|never|hamesha|eppudu|ippati ?nunchi|ab se|हमेशा|अब से|ఇప్పటి నుంచి|ఎప్పుడూ)")
_I_LIKE = r"(?:i(?:'?d)? (?:really |just |much |would )?(?:like|love|prefer|want|need|enjoy)|(?:prefers?|likes?|wants?|enjoys?|loves?|asks? for|appreciates?))"
_I_HATE = r"(?:i (?:really |just )?(?:hate|dislike|(?:don'?t|dont|can'?t|do not) (?:like|want|need|stand))|(?:dislikes?|hates?|does(?:n'?t| not) (?:like|want|need|enjoy)|(?:prefers?|wants?) no))"
_WISHES: "dict[tuple[str, str], str]" = {
    ("length", "short"): rf"{_I_LIKE} (?:it |things |your |the |them |to (?:get|have|see) |(?:to be )?given )?(?:only |very |really |just )?(?:{_SHORT}|one[- ]line){_MORE_OF_IT} {_ANSWERS}|{_I_LIKE} (?:it |things |them )(?:kept )?(?:very |really )?{_SHORT}|{_I_HATE} (?:it when you write )?(?:such |so |the |your )?(?:{_LONG}|walls? of|essays?)(?: \w+)? ?{_ANSWERS}?|"
                         rf"(?:keep|make) (?:your |the |all |all your |every )?(?:{_ANSWERS}|everything|things) (?:very |really )?(?:{_SHORT}|{_FEW})|(?:stop|quit) (?:writing|giving me|sending|with the) (?:such |so )?(?:long|much|essays|walls)|"
                         rf"(?:give|send|write)(?: me)? (?:only |just |your |all )*{_SHORT}{_MORE_OF_IT} (?:answers|replies|responses|messages)|(?:answer|reply|respond)(?: to me| me)? (?:only |just )?{_FEW}|"
                         r"(?:never|don'?t|dont) (?:write|say|send|give me|answer with|reply with) more than (?:one|two|three|four|five|a few|\d|\d0) (?:lines?|sentences?|words)|"
                         r"why (?:do|are|must) (?:you|u) (?:always |keep |even )*(?:writ|answer|reply|talk)\w* (?:so|this|that) (?:much|long)|(?:don'?t|dont) write (?:so much|essays|so long)|no (?:more )?essays",
    ("length", "long"): rf"{_I_LIKE} (?:your |the |more |to (?:get|have|see) )?(?:\w+ )?{_LONG}{_MORE_OF_IT} {_ANSWERS}|{_I_LIKE} (?:you|u|it when (?:you|u)) (?:to )?(?:go (?:deep|into detail)|explain (?:everything|things) in detail)|{_I_HATE} (?:such |so |the |your )?{_SHORT} {_ANSWERS}|(?:give|send|write|make) (?:me )?(?:your |all )*{_LONG}{_MORE_OF_IT} (?:answers|replies|responses|explanations)|prefers? (?:more )?detail",
    ("words", "simple"): rf"{_I_LIKE} (?:it in |things in |your )?(?:simple|plain|easy|everyday)(?: \w+)? (?:words|language|english|terms|{_ANSWERS})|{_I_HATE} (?:the |all the |technical )?jargon|english is(?:n'?t| not) my (?:first|native|mother|main) (?:language|tongue)",
    ("words", "expert"): rf"{_I_LIKE} (?:expert|technical|advanced)(?:[- ]level)? {_ANSWERS}|{_I_HATE} (?:the )?basics(?: explained)?|(?:be|get|go) (?:more |as |fully )?technical(?: as (?:you|u) (?:want|like))? with me",
    ("tone", "casual"): rf"{_I_LIKE} (?:a |your |to be )?(?:casual|relaxed|informal|friendly) (?:tone|style|way|talk|chats?|language|{_ANSWERS})|{_I_LIKE} it (?:casual|relaxed|informal)|(?:be|talk|speak|chat|write)(?: to| with)?(?: me)? (?:more )?(?:casual|casually|informal|normally|like (?:a|my|we'?re) (?:best )?(?:friends?|buddy|(?:normal )?(?:human|person)))|(?:no need to|(?:you|u) (?:don'?t|dont) (?:have|need) to) be (?:so |that |all )?(?:formal|polite)|(?:don'?t|dont|stop) (?:be|being) so formal|too formal",
    ("tone", "formal"): rf"{_I_LIKE} (?:a |your )?(?:formal|polite|professional) (?:tone|style|way|language|{_ANSWERS})|{_I_LIKE} it (?:formal|professional)|(?:be|talk|speak|write) (?:more )?(?:formal|formally|professional|professionally)|(?:don'?t|dont|stop) call(?:ing)? me (?:bro|dude|man|buddy)|too casual",
    ("lists", "no"): rf"{_I_HATE} (?:the |all the |all those )?(?:bullet ?points?|bullets|lists|headings|cards)|{_I_LIKE} (?:plain|running|flowing|normal) (?:text|prose|paragraphs)|prefers? prose",
    ("lists", "yes"): rf"{_I_LIKE} (?:your |the )?(?:bullet ?points?|bullets|lists|tables)",
    ("emoji", "no"): rf"{_I_HATE} (?:the |any )?emojis?",
    ("emoji", "yes"): rf"{_I_LIKE} (?:the |your )?emojis?",
    ("asking", "do"): rf"{_I_HATE} (?:being asked|(?:so many |all these |clarifying |the )*questions)|{_I_LIKE} (?:it |you |primnox )?(?:to )?(?:just )?(?:do(?:ing)? (?:it|things)|get on with it|action)(?: without asking)?",
    ("asking", "ask"): rf"{_I_LIKE} (?:to be |being |you to )?ask(?:ed)? (?:me )?(?:first|before)",
    ("jokes", "no"): rf"{_I_HATE} (?:the |your |any )?jokes",
    ("jokes", "yes"): rf"{_I_LIKE} (?:the |your )?(?:jokes|(?:dry |a bit of )?humou?r)|{_I_LIKE} (?:it )?when (?:you|u) (?:joke|(?:make|crack|tell) jokes|are funny)(?: around)?|(?:you|u) (?:can|may|should) (?:be funny|joke(?: around)?|(?:make|crack|tell) jokes)",
}
_LEAD = r"(?:(?:please|pls|plz|ok(?:ay)?|hey|no|nah|yeah|yes|and|but|so|also|can (?:you|u)|could you|will you|bro|man|dude|da|ra|yaar|primnox|hmm+|ugh|lol|kindly|try|make it|answer|reply|explain|say it|tell me|write|put it|give it)[,.!:; ]+)*"
_TAIL = r"(?:[ ,]+(?:please|pls|plz|bro|man|dude|da|ra|yaar|now|this time|next time|thanks|thx|ok|okay|again|ever|a bit|though|tho|lol|for me|with me|in your (?:answers|replies|responses)|when you (?:answer|reply)))*"
_CLAUSE = re.compile(r"(?<=[.!?;,\n])\s+|\s+(?:and|but|also)\s+|\n+|[;,]\s*", re.I)
_ASKS = {k: re.compile(rf"^{_LEAD}{v}{_TAIL}$", re.I) for k, v in _ASKS.items()}
_ASKED = {k: re.compile(rf"(?<!\w){v.pattern[len('^' + _LEAD):-len(_TAIL + '$')]}(?!\w)", re.I) for k, v in _ASKS.items()}      # the same words, somewhere in a wish
_WISHES = {k: re.compile(rf"(?<!\w)(?:{v})(?!\w)", re.I) for k, v in _WISHES.items()}
_ALWAYS_RE = re.compile(rf"(?<!\w){_ALWAYS}(?!\w)", re.I)
_NOT = re.compile(r"(?:\bnot\b|n'?t\b|\bno need\b|\bnever\b|\bwithout\b|\bstop\b)[^.!?]{0,14}$", re.I)
_OTHER_SIDE = {("emoji", "yes"): "no", ("lists", "yes"): "no", ("jokes", "yes"): "no"}      # "never use emojis"
# What may follow a wish that doesn't name the answers: nothing, or more of the wish. "I hate the jokes in that film" goes on.
_ENDS = re.compile(r"^\s*(?:$|[.,;:!?)]|(?:and|but|please|pls|thanks|always|instead|by default|from (?:you|now on|primnox)|when (?:you|u|i)|(?:with|for|to|around) me|more\b|all the time|every ?time|just do|in (?:all )?(?:(?:your|my|the|his|her|their) )?(?:chats?|answers?|repl\w+|responses?|messages?)|at all|ever|again|any ?more|bro|man|ok|okay|or|because|so)\b)", re.I)
# A thing being made: then "shorter" is about the thing. And somebody else's likes are not theirs.
_MAKING = re.compile(r"\b(?:write|draft|caption|email|mail|message (?:to|for)|letter|essay|poem|story|bio|post|tweet|speech|script|cover|resume|cv|report|summary|summari[sz]e|headline|title|slogan|invitation|code|function|page|slide|deck|song|lyrics|names?|names)\b", re.I)
_SOMEBODY_ELSE = re.compile(r"\b(?:he|she|they|my (?:\w+ )?(?:boss|friend|manager|teacher|mom|mum|dad|wife|husband|sister|brother|client|professor|colleague|son|daughter|kid)s?|people|customers?|readers?|users?|everyone)\b[^.!?]{0,30}$", re.I)
_QUOTED = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`|^\s*>.*$|\"[^\"\n]*\"|“[^”\n]*”", re.S | re.M)


def _clean(text: str) -> str:
    return re.sub(r"[ \t]+", " ", _QUOTED.sub(" ", (text or "").replace("’", "'"))).strip()


def wishes(text: str, *, fact: bool = False) -> "dict[str, str]":
    """What they wish for every answer: {"length": "short"}. `fact`: a memory about them, written by the model."""
    text, out = _clean(text), {}
    if not text or len(text) > LONGEST:
        return out
    for sentence in re.split(r"(?<=[.!?\n])\s+", text):
        always = bool(_ALWAYS_RE.search(sentence)) or fact
        for table, needs_always in ((_WISHES, False), (_ASKED, True)):
            if needs_always and not always:
                continue
            for (trait, side), pattern in table.items():
                if trait in out or (m := pattern.search(sentence)) is None:
                    continue
                before, about = sentence[:m.start()], re.search(rf"\b{_ANSWERS}\b", m.group(0), re.I)
                # "Is it always too long, the queue at the bank": too long is about the answers when they, or it, are named.
                if m.group(0).lower().startswith("too ") and not fact and not re.search(rf"\b(?:you|your|u|ur|{_ANSWERS})\b", sentence, re.I):
                    continue
                if _SOMEBODY_ELSE.search(before) and not fact or not about and (_MAKING.search(sentence[:m.start()] + " " + sentence[m.end():]) or not _ENDS.match(sentence[m.end():])):
                    continue
                if _NOT.search(before):
                    if (side := _OTHER_SIDE.get((trait, side), "")) == "":
                        continue
                out[trait] = side
    return out


def asks(text: str, before: str = "") -> "dict[str, str]":
    """What they ask of this one answer. `before`: their message before it; when that was about making
    something, "shorter" is about the thing made."""
    text, out = _clean(text), {}
    if not text or len(text) > LONGEST or "?" in text and len(text) > 120 or _MAKING.search(_clean(before)[:LONGEST]):
        return out
    for clause in filter(None, (c.strip(" .!?,;:…") for c in _CLAUSE.split(text))):
        found = {trait: side for (trait, side), pattern in _ASKS.items() if pattern.match(clause)}
        if not found and _MAKING.search(clause):
            return {}                                # "write a caption, shorter": about the caption
        out = {**found, **out}
    return out


# ── how they write ───────────────────────────────────────────────────────────
_SLANG = re.compile(r"\b(?:lol|lmao|bro+|dude|gonna|wanna|gotta|kinda|idk|idc|tbh|ngl|btw|omg|wtf|u|ur|r|pls|plz|thx|ty|nah|yep|yup|ya+|yeah|cuz|coz|bc|rn|af|fr|sus|haha\w*|hehe\w*|man|da|ra|yaar|bhai|macha|dawg|sup|yo|ain'?t|y'?all|nvm|smh|ikr|k)\b", re.I)
_POLITE = re.compile(r"\b(?:please|kindly|would you|could you|thank you|dear|regards|i would (?:like|appreciate)|may i|sir|madam|grateful|i am writing)\b", re.I)
_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2764]")


def habits(text: str) -> "dict[str, str]":
    """What one message of theirs shows of how they talk: {"tone": "casual"|"formal"|"", "emoji": "yes"|""}."""
    text = _clean(text)
    if not 2 <= len(text) <= LONGEST or not re.search(r"[A-Za-z]", text):
        return {"emoji": "yes"} if _EMOJI.search(text) and len(text) <= LONGEST else {}
    words = len(text.split())
    casual = bool(_SLANG.search(text)) + (text[0].islower()) + (words > 3 and text[-1] not in ".!?…:)") + bool(re.search(r"([!?])\1|\b(?:dont|cant|im|ive|whats|isnt|didnt|doesnt|wont|thats)\b", text))
    formal = 2 * bool(_POLITE.search(text)) + (text[0].isupper() and text[-1] in ".?!" and words > 6) if not _SLANG.search(text) else 0
    tone = "casual" if casual >= 2 and casual > formal else "formal" if formal >= 2 and formal > casual else ""
    return {"tone": tone, "emoji": "yes" if _EMOJI.search(text) else ""}


# ── keeping it ───────────────────────────────────────────────────────────────
_lock = threading.RLock()
BY_HAND, SAID, ASKED, HABIT = "chosen", "said", "asked", "habit"


def _rows(c) -> "dict[str, dict]":
    out = {}
    for r in c.execute("SELECT trait, side, settled, why, counts, changed_ms FROM memory_likes").fetchall():
        if r["trait"] in TRAITS and (r["side"] is None or r["side"] in TRAITS[r["trait"]]):
            try:
                counts = json.loads(r["counts"])
            except ValueError:
                counts = {}
            out[r["trait"]] = {"side": r["side"], "settled": bool(r["settled"]), "why": r["why"], "counts": counts if isinstance(counts, dict) else {}, "changed": r["changed_ms"]}
    return out


def _put(c, trait: str, row: dict) -> None:
    c.execute("INSERT INTO memory_likes (trait, side, settled, why, counts, changed_ms) VALUES (?,?,?,?,?,?) ON CONFLICT(trait) DO UPDATE SET"
              " side = excluded.side, settled = excluded.settled, why = excluded.why, counts = excluded.counts, changed_ms = excluded.changed_ms",
              (trait, row["side"], int(row["settled"]), row["why"], json.dumps(row["counts"]), row["changed"]))


def _new() -> dict:
    return {"side": None, "settled": False, "why": "", "counts": {}, "changed": 0}


def _set(row: dict, side: "str | None", settled: bool, why: str) -> None:
    if (row["side"], row["settled"], row["why"]) != (side, settled, why):
        row.update(side=side, settled=settled, why=why, changed=int(time.time() * 1000))


def _enough(n: dict, what: str, chat: str, most: int) -> bool:
    """Has this chat had its say already? Counts this one if not."""
    if not chat:
        return False
    last, times = n.get(what) or ["", 0]
    times = times if last == chat[-12:] else 0
    if times >= most:
        return True
    n[what] = [chat[-12:], times + 1]
    return False


def _asked(row: dict, side: str, sides: "list[str]") -> None:
    """One more ask for this side. `run`: how many in a row, for changing what is fixed already."""
    n = row["counts"]
    n[side] = min(999, n.get(side, 0) + 1)
    n["run"] = n.get("run", 0) + 1 if n.get("last") == side else 1
    n["last"] = side
    other = max((n.get(s, 0) for s in sides if s != side), default=0)
    if row["settled"]:
        if side != row["side"] and n["run"] >= CHANGE:
            n.update({s: 0 for s in sides if s != side})
            _set(row, side, True, ASKED)
        return
    if n[side] >= ADOPT and n[side] >= CLEARLY * other:
        _set(row, side, n[side] >= SETTLE, ASKED)
    elif row["side"] is not None and row["side"] != side and n[side] * CLEARLY > n.get(row["side"], 0):
        _set(row, None, False, "")              # no longer clear which


def _habit(row: dict, shown: str, sides: "list[str]") -> None:
    if row["settled"] or row["why"] in (ASKED, SAID, BY_HAND):
        return
    n = row["counts"]
    n["seen"] = n.get("seen", 0) + 1
    if shown:
        n["h_" + shown] = n.get("h_" + shown, 0) + 1
    if n["seen"] < ADOPT_HABIT:
        return
    side = next((s for s in sides if n.get("h_" + s, 0) >= MOSTLY * n["seen"]), None)
    _set(row, side, n["seen"] >= SETTLE_HABIT, HABIT if side or n["seen"] >= SETTLE_HABIT else "")


# An emoji in every third message is somebody who likes them, so it needs a line of its own.
_EMOJI_SHARE = 0.25


def _emoji_habit(row: dict, shown: str) -> None:
    if row["settled"] or row["why"] in (ASKED, SAID, BY_HAND):
        return
    n = row["counts"]
    n["seen"], n["h_yes"] = n.get("seen", 0) + 1, n.get("h_yes", 0) + bool(shown)
    if n["seen"] >= ADOPT_HABIT:
        side = "yes" if n["h_yes"] >= _EMOJI_SHARE * n["seen"] else None
        _set(row, side, n["seen"] >= SETTLE_HABIT, HABIT if side or n["seen"] >= SETTLE_HABIT else "")


BUTTONS = {"shorter": ("length", "short"), "longer": ("length", "long"), "simpler": ("words", "simple")}


def off() -> bool:
    from ..settings import tunables
    from . import service
    return service.is_paused() or not tunables.get("memory.likes")


def notice(text: str, before: str = "", button: "str | None" = None, chat: str = "") -> None:
    """One message of theirs in `chat`, or a button under a reply. Never raises: it is on the way of every reply."""
    try:
        if off():
            return
        wished, asked, shown = ({}, dict([BUTTONS[button]]), {}) if button in BUTTONS else (wishes(text), asks(text, before), habits(text))
        if not (wished or asked or shown):
            return
        with _lock, db.tx() as c:
            rows = _rows(c)
            for trait in TRAITS:
                row, sides = rows.get(trait) or _new(), list(TRAITS[trait])
                was = json.dumps(row, sort_keys=True)
                if trait in wished:
                    _set(row, wished[trait], True, SAID)
                    row["counts"] = {}
                elif trait in asked:
                    if not _enough(row["counts"], "asks_in", chat, ASKS_A_CHAT):
                        _asked(row, asked[trait], sides)
                elif trait in ("emoji", "tone") and shown and (row["settled"] or _enough(row["counts"], "habit_in", chat, HABIT_A_CHAT)):
                    pass
                elif trait == "emoji" and shown:
                    _emoji_habit(row, shown.get("emoji", ""))
                elif trait == "tone" and "tone" in shown:
                    _habit(row, shown["tone"], sides)
                if json.dumps(row, sort_keys=True) != was:
                    _put(c, trait, row)
    except Exception:                               # noqa: BLE001
        log.exception("noticing how they like to be answered")


def notice_fact(text: str) -> bool:
    """A memory about how they like to be answered ("Prefers short replies"), written down by the model
    from whatever language they said it in. Is it one? Then it is a wish."""
    try:
        found = wishes(text, fact=True)
        if not found or off():
            return False
        with _lock, db.tx() as c:
            rows = _rows(c)
            for trait, side in found.items():
                row = rows.get(trait) or _new()
                _set(row, side, True, SAID)
                row["counts"] = {}
                _put(c, trait, row)
        return True
    except Exception:                               # noqa: BLE001
        log.exception("a memory about how they like to be answered")
        return False


def outdated(memory: str) -> bool:
    """Does this memory ("Prefers short replies", of last year) say the opposite of what holds now?"""
    if len(memory) > LONGEST or not re.search(rf"\b(?:{_ANSWERS}|emojis?|bullets?|jokes?|tone|jargon|questions)\b", memory, re.I):
        return False
    said = wishes(memory, fact=True)
    if not said or off():
        return False
    rows = _rows(db.connect())
    return any(t in rows and rows[t]["side"] not in (None, side) for t, side in said.items())


# ── what comes of it ─────────────────────────────────────────────────────────
HEAD = ("How this person likes to be answered. Simply answer that way and never mention it, or that you know it. "
        "If they ask how you know, say it is on their Memory screen, learned from what they asked for before. "
        "What they ask for in this chat comes first, and so do their own instructions:")


def prompt() -> str:
    """The lines for the model, or nothing. The same lines, to the letter, until a choice changes."""
    try:
        if off():
            return ""
        rows = _rows(db.connect())
        lines = [f"- {TRAITS[t][rows[t]['side']][0]}" for t in TRAITS if t in rows and rows[t]["side"]]
        return HEAD + "\n" + "\n".join(lines) if lines else ""
    except Exception:                               # noqa: BLE001 - then it answers as it does everybody
        log.exception("reading how they like to be answered")
        return ""


_WHY = {BY_HAND: "You chose this.", SAID: "You said so.", ASKED: "You asked for it again and again.", HABIT: "It is how you write yourself."}


def view() -> "list[dict]":
    """For the Memory screen: every choice, what it is now and why."""
    rows, out = _rows(db.connect()), []
    for trait, sides in TRAITS.items():
        row = rows.get(trait) or _new()
        out.append({"trait": trait, "side": row["side"], "settled": row["settled"], "why": _WHY.get(row["why"], "") if row["side"] else "",
                    "words": sides[row["side"]][1] if row["side"] else "", "choices": [{"side": s, "words": w[1]} for s, w in sides.items()], "changed": row["changed"] or None})
    return out


def choose(trait: str, side: "str | None") -> None:
    """By hand. None: no wish either way, and it stays that way too. Raises KeyError for one there isn't."""
    if trait not in TRAITS or side is not None and side not in TRAITS[trait]:
        raise KeyError(trait)
    with _lock, db.tx() as c:
        row = _rows(c).get(trait) or _new()
        _set(row, side, True, BY_HAND)
        row["counts"] = {}
        _put(c, trait, row)


def forget(trait: "str | None" = None) -> None:
    """Start learning again, one of them or all."""
    with _lock, db.tx() as c:
        if trait is None:
            c.execute("DELETE FROM memory_likes")
        else:
            c.execute("DELETE FROM memory_likes WHERE trait = ?", (trait,))
