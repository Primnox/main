"""Text primitives — normalising, tokenising and stemming, all by hand.

Nothing here is learned. Every rule is written down, so every decision the
engine makes can be traced back to a line in this package.
"""
from __future__ import annotations

import re
from functools import lru_cache

# Expanded before anything else reads the text, so a rule only has to be
# written once ("i am") instead of three times ("i am", "i'm", "im").
_CONTRACTIONS = [
    (r"\bi'?m\b", "i am"),
    (r"\bim\b", "i am"),
    (r"\bi'?ve\b", "i have"),
    (r"\bi'?ll\b", "i will"),
    (r"\bi'?d\b", "i would"),
    (r"\byou'?re\b", "you are"),
    (r"\bu\b", "you"),
    (r"\bur\b", "your"),
    (r"\br\b", "are"),
    (r"\bwhat'?s\b", "what is"),
    (r"\bwhats\b", "what is"),
    (r"\bwho'?s\b", "who is"),
    (r"\bwhere'?s\b", "where is"),
    (r"\bhow'?s\b", "how is"),
    (r"\bthat'?s\b", "that is"),
    (r"\bit'?s\b", "it is"),
    (r"\blet'?s\b", "let us"),
    (r"\bcan'?t\b", "cannot"),
    (r"\bwon'?t\b", "will not"),
    (r"\bdon'?t\b", "do not"),
    (r"\bdoesn'?t\b", "does not"),
    (r"\bdidn'?t\b", "did not"),
    (r"\bisn'?t\b", "is not"),
    (r"\baren'?t\b", "are not"),
    (r"\bwasn'?t\b", "was not"),
    (r"\bshouldn'?t\b", "should not"),
    (r"\bwouldn'?t\b", "would not"),
    (r"\bcouldn'?t\b", "could not"),
    (r"\bhaven'?t\b", "have not"),
    (r"\bgonna\b", "going to"),
    (r"\bwanna\b", "want to"),
    (r"\bgotta\b", "got to"),
    (r"\bpls\b|\bplz\b", "please"),
    (r"\bthx\b|\bty\b", "thanks"),
    (r"\bidk\b", "i do not know"),
    (r"\bfav\b|\bfave\b", "favourite"),
    (r"\bfavorite\b", "favourite"),
    (r"\borganize\b", "organise"),
    (r"\btmrw\b|\btmr\b|\btomorow\b", "tomorrow"),
    (r"\btonite\b", "tonight"),
    (r"\bgoodnite\b|\bgnite\b|\bnite nite\b", "good night"),
    (r"\bnite\b", "night"),
    (r"\bmins?\b", "minutes"),
    (r"\bhrs?\b", "hours"),
]
_CONTRACTION_RE = [(re.compile(p), r) for p, r in _CONTRACTIONS]
_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})
_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_SPACES = re.compile(r"\s+")

STOPWORDS = frozenset("""
a an the and or but if then so to of in on at for with about from by as into
over after before up down out off is are was were be been being am do does did
doing have has had having i me my mine myself you your yours we our us they
them their it its this that these those there here what which who whom whose
when where why how can could should would will shall may might must just
really very quite pretty kind sort some any all each every no not only own
same too than also again ever even still yet please thanks thank ok okay yeah
yes hey hi hello lol haha hmm um uh like get got go going want need make let
one thing things stuff something anything bit lot lots much many more most
tell know think feel feeling today now right well maybe
""".split())


def normalize(text: str) -> str:
    """Lowercase, straighten quotes, expand contractions, collapse spaces."""
    s = (text or "").translate(_APOSTROPHES).lower()
    for pattern, repl in _CONTRACTION_RE:
        s = pattern.sub(repl, s)
    return _SPACES.sub(" ", s).strip()


def tokens(text: str) -> list[str]:
    """Word tokens of already-normalised text."""
    return _WORD.findall(text)


@lru_cache(maxsize=8192)
def stem(word: str) -> str:
    """A small suffix-stripper. Crude on purpose: it only has to make
    'running', 'runs' and 'run' meet, not be a linguist."""
    w = word
    if len(w) <= 3:
        return w
    for suffix, keep in (("ies", "y"), ("ied", "y"), ("ying", "y"), ("ness", ""),
                         ("ment", ""), ("ing", ""), ("edly", ""), ("ed", ""),
                         ("ly", ""), ("es", ""), ("s", "")):
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            w = w[: -len(suffix)] + keep
            break
    # running -> runn -> run
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "lsz":
        w = w[:-1]
    return w


def content_words(text: str) -> list[str]:
    """Normalised, stopword-free words, in order."""
    return [t for t in tokens(normalize(text)) if t not in STOPWORDS and len(t) > 1]


def keyset(text: str) -> frozenset[str]:
    """Stemmed content words — what two texts are compared on."""
    return frozenset(stem(t) for t in content_words(text))


def overlap(a: frozenset[str] | set[str], b: frozenset[str] | set[str]) -> float:
    """Dice coefficient of two key sets; 0 when either is empty."""
    if not a or not b:
        return 0.0
    return 2 * len(a & b) / (len(a) + len(b))


def clean_phrase(phrase: str, limit: int = 80) -> str:
    """Trim a captured phrase down to something worth storing or echoing."""
    p = re.split(r"[.!?;\n]| but | because | and then ", phrase or "", maxsplit=1)[0]
    p = p.strip(" ,:-\"'")
    return p[:limit].rstrip()


def flip_person(phrase: str) -> str:
    """'my exam' -> 'your exam': for echoing the user's words back."""
    swaps = {"i": "you", "me": "you", "my": "your", "mine": "yours", "myself": "yourself",
             "am": "are", "you": "I", "your": "my", "yours": "mine", "yourself": "myself"}
    out = []
    for word in phrase.split(" "):
        out.append(swaps.get(word, word))
    return " ".join(out)
