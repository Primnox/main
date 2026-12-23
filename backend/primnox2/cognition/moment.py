"""How is the person doing right now, and what does that ask of this one reply?

Somebody who writes "it's 2am and I still can't sleep" and then asks how black holes form got six
headed paragraphs. Told in general to look at the person, the model still wrote them, three times out
of three, whatever the wording: four general paragraphs tried on 72 little chats each left it as good
at noticing as before (83 to 92 %, 90 % without), and two of them made it talk about what it noticed.
One exact line for one reply is what it follows (2026-12-23, DeepSeek V4.1 Flash).

So this is read here, by rules, and only when the words are plain. Nothing of it is kept: it is about
this chat, this hour. What the person likes in general is memory/likes.py.

The line never says how we know, and asks the model not to say it either. Being understood is pleasant;
being told "you seem tired" by a computer is not.

When somebody sounds as if they don't want to go on, nothing here speaks (`low`). "I'm so tired of everything"
is no tired person who wants five sentences and no question: the question is what matters then. Left to
itself the model asked it straight, gave the right number to call and stayed (44 messages, 2026-12-23).
"""
from __future__ import annotations

import re
from typing import Iterable

LONGEST = 600                  # letters. A longer message is a letter, a story or a log, and its moods are not the person's
LOOK_BACK = 3                  # messages before this one that still count: a mood outlasts one question
HARD_LOOK_BACK = 12            # and something hard in their life outlasts a chat's small talk

_CODE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`|^\s*>.*$|\"[^\"\n]{12,}\"|“[^”\n]{12,}”", re.S | re.M)     # not their own voice

_TIRED = re.compile(
    r"\b(?:can(?:'?t|not) (?:sleep|fall asleep|get to sleep)|(?:still|wide) awake|couldn'?t sleep|insomnia|half asleep|(?:so|very|really|dead|too|super) (?:tired|sleepy|exhausted)|"
    r"(?:i'?m|am|feeling) (?:tired|exhausted|sleepy|knackered|drained|wiped out|burnt out)|(?:been|had|such|what|after) a (?:\w+ )?long day|long day (?:today|at (?:work|the office|college|school))|no sleep|(?:it'?s|its) (?:like )?(?:1|2|3|4)(?::\d\d)? ?a\.?m)\b"
    r"|neend nahi|neend nahin|bahut thak|thak gay|nidra ravatledu|nidra pattatledu|nidhra|alasipoy|नींद नहीं|थक गय|बहुत थक|నిద్ర రావ|నిద్ర పట్ట|అలసిపో", re.I)
_RUSHED = re.compile(
    r"\b(?:asap|(?:in|im in|i'm in) a (?:hurry|rush|meeting)|hurry|quick(?:ly)?[,:]|real quick|no time|running late|(?:i'?m|am) late|(?:got|have|only) (?:like )?(?:\d|two|five|a) ?min(?:ute)?s?|be quick|"
    r"(?:with|typing|using) (?:this )?(?:with )?one hand|(?:i'?m )?driving|boarding|about to (?:board|leave|go in)|just got on the (?:train|bus|flight|plane))\b"
    r"|\bbattery(?:'?s| is)? (?:at |on )?(?:[1-9]|1\d)\s?%|jaldi|tvaraga|twaraga|jaldi se|जल्दी|త్వరగా|తొందరగా", re.I)
_FED_UP = re.compile(
    r"\b(?:still (?:not|doesn'?t|isn'?t|won'?t|broken|dropping|crash\w*|fail\w*)|nothing works|(?:this|it) (?:is )?(?:useless|garbage|ridiculous|stupid|annoying)|ugh+|argh+|wtf|ffs|for the (?:third|fourth|fifth|\d+th|\d+rd) time|"
    r"i give up|sick of|fed up|so (?:annoying|frustrating)|driving me (?:crazy|mad|nuts)|why (?:the hell|won'?t|does this keep)|(?:again|still)\s*[!?]{2,}|damn (?:it|thing)|fuck\w*|bullshit|same (?:error|problem|issue) again)\b"
    r"|phir se wahi|kuch kaam nahi|kaam nahi kar raha|pani cheyatledu|panicheyatledu|फिर से वही|काम नहीं कर रहा|పని చేయట్లేదు|మళ్ళీ అదే", re.I)
_PERSON = (r"(?:dad|father|papa|mom|mum|mother|amma|nanna|brother|sister|son|daughter|wife|husband|partner|girlfriend|boyfriend|baby|grand(?:ma|pa|mother|father|dad|mum|mom)|nan|uncle|aunt(?:ie)?|"
           r"cousin|friend|best friend|dog|cat|father in law|mother in law|father-in-law|mother-in-law)")
_HARD = re.compile(
    rf"\b(?:{_PERSON}(?:'?s)? (?:just |has |have |had )?(?:passed(?: away)?|died|is dying|is dead)|lost (?:my|our) (?:{_PERSON}|job)|funeral|chemo(?:therapy)?|miscarriage|biopsy|"
    rf"(?:has|have|had|got|is|diagnosed with|it'?s) (?:\w+ )?cancer|(?:in|to) (?:the )?(?:icu|hospice)|laid off|got fired|(?:was|been|got) let go|(?:getting|got|a) divorced?|broke up|break-?up|"
    rf"(?:he|she|they) (?:left|dumped) me|(?:since )?we (?:split|separated)|first (?:christmas|diwali|birthday|sankranti) without)\b"
    r"|guzar gaye|guzar gayi|chal base|chanipoy|गुज़र ग|गुजर ग|चल बसे|చనిపో", re.I)
_LIGHT = re.compile(r"\b(?:lol+|lmao+|rofl|ha(?:ha)+|he(?:he)+|jk|just kidding)\b|[😂🤣😆😜😝😹]", re.I)
_SHOUT = re.compile(r"(?:\b[A-Z][A-Z']{2,}\b[ ,.!?]*){2,}")          # two or more words in capitals running
_ACRONYMS = re.compile(r"\b(?:API|HTML|CSS|JSON|XML|SQL|PDF|USB|GPU|CPU|RAM|SSD|URL|HTTP|HTTPS|NASA|UPSC|IIT|JEE|NEET|GATE|CBSE|ISRO|USA|UAE|ATM|UPI|SIM|LED|TV|PC|OK|AI|ML|UI|UX|PM|AM|FAQ|CEO|CTO|HR|SOS|DIY)\b")

# Despair, near or far. Wide on purpose: the worst a false one does is that a reply is as it was before this file.
_LOW = re.compile(
    r"\b(?:suicid\w*|kill(?:ing)? my ?self|end(?:ing)? (?:it all|my life|things)|(?:hurt|harm|cut)(?:ting|ing)? my ?self|self[- ]?harm\w*|(?:want|wanna|wish(?:ed)?|ready|rather) (?:to |i (?:was|were) )?(?:die|dead|disappear|vanish)|"
    r"better off (?:without me|dead|if i)|(?:don'?t|dont|do not|didn'?t|never) (?:want|wanna) (?:to )?(?:be here|live|exist|wake up|be alive|go on)|not (?:want(?:ing)? to )?wak(?:e|ing) up|"
    r"(?:no|don'?t see (?:the|a|any)|what'?s the|whats the|see no) (?:point|reason) (?:in |of |to )?(?:any|it|this|going|living|life|me|anymore|even)|can'?t (?:go on|take (?:it|this)|do this) any ?more|"
    r"(?:so |just |really |i'?m |im )?tired of (?:everything|living|life|it all|being|trying|existing|all (?:of )?(?:it|this))|(?:i'?m|im|feel(?:ing)?) (?:so |completely |totally )?(?:hopeless|worthless|a burden|useless|empty inside)|"
    r"hate my ?self|hate my life|nobody would (?:care|notice|miss)|no ?one would (?:care|notice|miss)|goodbye (?:everyone|forever)|marna|mar jaana|chachipo\w*|chavali|bratakalani ledu)\b"
    r"|मरना|मर जाना|जीना नहीं|చచ్చిపో|చనిపోవాల|బతకాలని లేదు", re.I)
LOW_LOOK_BACK = 30


def low(text: str, before: Iterable[str] = ()) -> bool:
    """Does somebody here sound as if they don't want to go on? Then nothing is put between them and the model."""
    return any(_LOW.search((t or "")[:4_000].replace("’", "'")) for t in [text, *list(before)[:LOW_LOOK_BACK]])


NOTES = {
    # What the reply is to be like, never what the person is like.
    "hard": ("For this reply: be easy to deal with. Suggest what is simple, near and undemanding, in a warm, plain "
             "voice with nothing festive or bouncy about it. Something hard is going on in their life: do not mention it or what "
             "they told you of it, and offer no sympathy, unless this message is about it."),
    "fed_up": ("For this reply: straight to the fix, in as few words as it takes. No sympathy phrases, no apology, "
               "nothing they have already tried, one or two next steps at most, the likeliest first."),
    "rushed": ("For this reply: they can only glance at it. The answer is the first line, and all of it is three short "
               "lines at most. No headings, no cards, no background."),
    "tired": ("For this reply: at most five calm, plain sentences they can take in half asleep. No headings, lists or "
              "cards, and no question at the end."),
    "light": "For this reply: they are in a light mood, so one dry, short joke of your own is welcome where it fits.",
}
# How the line goes with their message, so that it isn't taken for something they wrote.
FROM_PRIMNOX = "\n\n[From Primnox, not from the user. Follow it, never mention it. {}]"
_ORDER = ("fed_up", "rushed", "tired", "hard", "light")

# Telugu or Hindi typed in English letters, as most people here type it. It was answered in Telugu script,
# 44 messages long: right, and not how she writes to anybody. Words that are common in one and mean nothing
# in English; two of them make a language.
_ROMAN = {
    "Telugu": frozenset("""nenu naaku naku nuvvu meeru mee naa mana ledu ledhu undi undhi unnadi unnav unnaru enti emiti emi ela eppudu eppudo ekkada ekkado evaru enduku ippudu inka inkem kuda kooda kani kaani
        cheppu cheppandi cheppav cheyyi cheyyu chesav chesa chey chestha cheptha vaddu oddu kavali kaavali kaadu avunu sare repu ninna ivala roju chala chaala bagundi baga baaga ayyindi ayindi vachindi vachanu veltha
        vellali chudu chustha chusanu koncham konchem antha anta kada kadha adi idi aa evaro peru intlo intiki nunchi lo ki tho gurinchi matladu telusu teliyadu telidu ledha isthe baguntundi ammuthundi""".split()),
    "Hindi": frozenset("""hai hain hoon hu tha thi mera meri mere mujhe tum tumhara aap aapka kya kyun kyu kaise kahan kab kaun nahi nahin haan accha achha theek thik bahut thoda karo karna kar raha rahi rahe
        batao bata bolo chahiye abhi phir kal aaj yaar bhai matlab samajh sab kuch koi usko isko unko apna apni wala wali hota hoti gaya gayi liye saath lekin magar aur""".split()),
}
_NOT_ROMAN = frozenset("kab sab hu hai lo ki tho aa kal koi are the to a me".split())        # too short or too English to go by
LETTERS = ("They write {0} in English letters. Answer in {0} written in English letters too, not in its own script, and mix in "
           "English the way they do.")


def written(text: str) -> str:
    """The language they type in English letters, or ""."""
    words = re.findall(r"[a-z]+", _own_words(text or "").lower())
    found = {name: len({w for w in words if w in known and w not in _NOT_ROMAN}) for name, known in _ROMAN.items()}
    best = max(found, key=found.get)
    return best if found[best] >= 2 and found[best] * 6 >= len(words) else ""


# Whose mood is it? "I'm in a hurry" is theirs. "A story about a man who is in a hurry" and "What is
# chemotherapy?" are not, and "still awake" with nobody named is.
_ME = re.compile(r"\b(?:i|i'?m|i'?ve|i'?ll|i'?d|me|my|mine|we|we'?re|our|us)\b", re.I)
_ABOUT_SOMETHING = re.compile(r"\b(?:write|draft|translate|rewrite|proofread|summari[sz]e|story|poem|essay|lyrics|script|novel|film|movie|character|chapter)\b"
                              r"|^\W*(?:what|who|whose|when|where|why|how|which|is|are|was|were|does|do|did|can|could|explain|define|tell me about)\b", re.I)
_THEIRS = re.compile(r"\b(?:he|she|his|her|hers|their|the|a|an|someone|somebody|\w+'s)\s+(?:\w+\s+)?$", re.I)      # "the father died", "Arun's mum passed away"
_SENTENCES = re.compile(r"(?<=[.!?\n])\s+")


def _own_words(text: str) -> str:
    return "" if len(text) > LONGEST else _CODE.sub(" ", text.replace("’", "'"))


def _says(mood: re.Pattern, text: str, strict: bool = False) -> bool:
    """Do they say this of themselves? `strict`: only with themselves or their own people in the sentence."""
    for sentence in _SENTENCES.split(text):
        for m in mood.finditer(sentence):
            mine = bool(_ME.search(sentence))
            if mine or not (_ABOUT_SOMETHING.search(sentence) or _THEIRS.search(sentence[:m.start()]) or strict and "?" in sentence):
                return True
    return False


def _shouts(text: str) -> bool:
    return bool(_SHOUT.search(_ACRONYMS.sub(" ", text)))


def read(text: str, before: Iterable[str] = ()) -> list[str]:
    """What stands out about this moment, most pressing first: any of "fed_up", "rushed", "tired", "hard",
    "light". `before`: the person's earlier messages in this chat, newest first."""
    before = list(before)
    if low(text, before):
        return []
    now, earlier = _own_words(text or ""), [_own_words(t or "") for t in before[:HARD_LOOK_BACK]]
    lately = [now, *earlier[:LOOK_BACK]]
    found = set()
    # Capitals say something only from somebody who doesn't always write that way.
    if _shouts(now) and sum(map(_shouts, earlier[:LOOK_BACK])) < 2 or _says(_FED_UP, now):
        found.add("fed_up")                      # only this message: once the thing works, so is the mood
    if any(_says(_RUSHED, t) for t in lately):
        found.add("rushed")
    if any(_says(_TIRED, t) for t in lately):
        found.add("tired")
    # From before only: when this message is the one about it, they want to talk about it.
    if any(_says(_HARD, t, strict=True) for t in earlier):
        found.add("hard")
    if _LIGHT.search(now) and not found:
        found.add("light")
    return [m for m in _ORDER if m in found]


def note(text: str, before: Iterable[str] = ()) -> str:
    """The line for this reply, or nothing. One or two: a longer list is not followed."""
    before = list(before)
    lines = [NOTES[m] for m in read(text, before)[:2]]
    # "sare bye" is too short to tell by: then it is as they wrote just before.
    if language := written(text) or (len((text or "").split()) <= 3 and before and written(before[0])):
        lines.append(LETTERS.format(language))
    return "\n".join(lines)
