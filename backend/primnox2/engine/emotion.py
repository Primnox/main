"""Emotional awareness — lexicon scoring with negation and intensity.

"not happy" is not happy, "SO tired!!!" is more tired than "tired", and
"kinda bored" is less bored than "bored". That is the whole model, and it is
enough to decide when to joke, when to slow down, and when to check in.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .lexicon import EMOTION_WORDS, INTENSIFIERS, NEGATED, NEGATORS, NEGATIVE, POSITIVE
from .text import normalize, stem, tokens

_PHRASES = [
    (re.compile(r"\bnothing to do\b|\bso boring\b|\bkill(?:ing)? time\b"), "boredom", 1.0),
    (re.compile(r"\bburn(?:ed|t)? out\b|\bcan not keep my eyes open\b|\bno energy\b"), "tired", 1.2),
    (re.compile(r"\btoo much (?:to do|work|going on)\b|\bso much (?:to do|work)\b|\bfalling behind\b"),
     "stress", 1.2),
    (re.compile(r"\bfreaking out\b|\bon edge\b|\bcan not stop thinking\b"), "anxiety", 1.2),
    (re.compile(r"\bfeel(?:ing)? (?:like )?(?:shit|crap|awful|terrible|horrible|empty|worthless)\b|"
                r"\bbad day\b|\brough day\b|\bnot okay\b|\bnot ok\b"), "sadness", 1.2),
    (re.compile(r"\bfed up\b|\bsick of\b|\bpissed off\b"), "anger", 1.1),
    (re.compile(r"\bgood day\b|\bfeel(?:ing)? (?:great|good|amazing)\b|\bnailed it\b|\bgot the job\b|"
                r"\bi passed\b|\bwe won\b"), "joy", 1.2),
    (re.compile(r"\bno one to talk to\b|\bnobody (?:to talk to|cares)\b|\bby myself\b"), "loneliness", 1.2),
]
_STEMMED = {stem(w): v for w, v in EMOTION_WORDS.items()}


@dataclass
class Affect:
    primary: str | None = None
    intensity: float = 0.0
    valence: float = 0.0                   # -1 negative … +1 positive
    scores: dict[str, float] = field(default_factory=dict)

    @property
    def negative(self) -> bool:
        return self.primary in NEGATIVE and self.intensity >= 0.6

    @property
    def strong(self) -> bool:
        return self.intensity >= 1.3


def detect(raw: str) -> Affect:
    text = normalize(raw)
    words = tokens(text)
    scores: dict[str, float] = {}
    for i, w in enumerate(words):
        hit = EMOTION_WORDS.get(w) or _STEMMED.get(stem(w))
        if not hit:
            continue
        emotion, weight = hit
        # "love" in "i would love to" or "like" is not an emotion; skip plain verbs of wanting
        if w in ("love", "loving") and i + 1 < len(words) and words[i + 1] in ("to", "it", "you"):
            continue
        if w == "down" and not (i and words[i - 1] in ("feel", "feeling", "am", "so", "really", "bit")):
            continue
        if w in ("good", "great") and i and words[i - 1] in ("a", "the"):
            continue                      # "a good idea" is not a mood
        window = words[max(0, i - 3): i]
        if any(n in NEGATORS for n in window):
            flipped = NEGATED.get(emotion)
            if flipped is None:
                continue
            emotion, weight = flipped, weight * 0.7
        for prev in window[-2:]:
            weight *= INTENSIFIERS.get(prev, 1.0)
        scores[emotion] = scores.get(emotion, 0.0) + weight
    for rx, emotion, weight in _PHRASES:
        if rx.search(text):
            scores[emotion] = scores.get(emotion, 0.0) + weight
    if not scores:
        return Affect()
    boost = 1.0 + 0.15 * min(3, raw.count("!"))
    letters = [c for c in raw if c.isalpha()]
    if len(letters) >= 6 and sum(c.isupper() for c in letters) / len(letters) > 0.7:
        boost += 0.3
    scores = {k: round(v * boost, 2) for k, v in scores.items()}
    primary = max(scores, key=scores.get)
    pos = sum(v for k, v in scores.items() if k in POSITIVE)
    neg = sum(v for k, v in scores.items() if k in NEGATIVE)
    valence = (pos - neg) / max(1.0, pos + neg)
    return Affect(primary, scores[primary], round(valence, 2), scores)
