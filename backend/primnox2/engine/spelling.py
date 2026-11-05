"""Typo repair — a classic edit-distance corrector, not a learned one.

It proposes corrections; it does not impose them. nlu.parse() accepts a
correction only when it makes the message understandable (a confident intent,
or a fact that was not readable before), so "I'm taking a plane" is never
turned into a plan.

Guards, each against a specific way spelling correction goes wrong:
  · only words the engine does not already know are touched
  · the first letter must match (typos rarely hit the first key)
  · a short word may only be fixed by a transposition ("yuo", "dya")
  · a known word that is a prefix of the unknown one is a different word, not
    a typo ("plane"/"plan", "joker"/"joke") — unless one letter is missing
    from a long word ("continu")
  · a function word is only a target for a transposition ("waht" → "what",
    but "world" is never "would")
  · names are left alone: a capitalised word that does not start the message
  · a one-letter substitution only in words of six letters or more — short
    real words sit one substitution apart ("layer"/"later")
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import intent_spec
from .lexicon import EMOTION_WORDS, INTERESTS
from .text import STOPWORDS, normalize, tokens

_RUN = re.compile(r"(.)\1+")
_RAW_WORD = re.compile(r"[A-Za-z][A-Za-z']*")


def _build_vocab() -> tuple[frozenset[str], dict[str, int]]:
    from . import nlu      # late: nlu imports this module

    freq: dict[str, int] = {}

    def take(text: str, weight: int = 1) -> None:
        for w in tokens(normalize(text)):
            freq[w] = freq.get(w, 0) + weight

    for phrases in intent_spec.PROTOTYPES.values():
        for p in phrases:
            take(p, 2)
    for members in intent_spec.SYNONYMS.values():
        for m in members:
            take(m, 2)
            # As typed, too: normalising turns "organize" into "organise",
            # and a typo of the spelling people use must still find it.
            for w in re.findall(r"[a-z]+", m.lower()):
                freq[w] = freq.get(w, 0) + 2
    for _, _, patterns in nlu.RULES:
        for p in patterns:
            take(" ".join(re.findall(r"[a-z]{3,}", p.pattern)))
    for w in EMOTION_WORDS:
        take(w)
    for spec in INTERESTS.values():
        take(spec["keys"])
    for w in STOPWORDS:
        freq[w] = freq.get(w, 0) + 1
    return frozenset(freq), freq


@lru_cache(maxsize=1)
def vocabulary() -> tuple[frozenset[str], dict[str, int], dict[str, list[str]]]:
    vocab, freq = _build_vocab()
    by_letter: dict[str, list[str]] = {}
    for w in vocab:
        by_letter.setdefault(w[0], []).append(w)
    return vocab, freq, by_letter


def _osa(a: str, b: str, limit: int) -> int:
    """Optimal-string-alignment distance (edits incl. adjacent swaps), capped."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


def _subsequence(short: str, long: str) -> bool:
    it = iter(long)
    return len(short) < len(long) and all(c in it for c in short)


def _is_swap(a: str, b: str) -> bool:
    if len(a) != len(b):
        return False
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]


def _squeezed(word: str, vocab: frozenset[str]) -> str | None:
    """'soo' → 'so', 'hellooo' → 'hello', 'boored' → 'bored'."""
    runs = [(m.start(), m.end()) for m in _RUN.finditer(word)]
    if not runs:
        return None
    candidates = {word}
    for start, end in runs:
        nxt = set()
        for c in candidates:
            offset = len(word) - len(c)
            s, e = start - offset, end - offset
            letter = word[start]
            for keep in (1, 2):
                nxt.add(c[:s] + letter * keep + c[e:])
        candidates = nxt
    hits = sorted((c for c in candidates if c in vocab and c != word), key=lambda c: (-len(c), c))
    return hits[0] if hits else None


def _split(word: str, vocab: frozenset[str]) -> str | None:
    """'remindme' → 'remind me': a missed space between two known words."""
    for i in range(3, len(word) - 1):
        left, right = word[:i], word[i:]
        if left in vocab and right in vocab and len(right) >= 2:
            return f"{left} {right}"
    return None


@lru_cache(maxsize=16384)
def correct_word(word: str) -> str | None:
    """A known word (or two) this unknown one is a typo of, or None."""
    vocab, freq, by_letter = vocabulary()
    if word in vocab or len(word) < 3 or not word.isalpha():
        return None
    squeezed = _squeezed(word, vocab)
    if squeezed:
        return squeezed
    joined = _split(word, vocab) if len(word) >= 6 else None
    if joined:
        return joined
    limit = 1 if len(word) <= 5 else 2
    best: list[tuple[int, int, int, str]] = []
    for cand in by_letter.get(word[0], ()):
        if abs(len(cand) - len(word)) > limit:
            continue
        swap = _is_swap(word, cand)
        if len(word) == 3 and not swap:
            continue
        shaped = swap or _RUN.sub(r"\1", cand) == _RUN.sub(r"\1", word)
        if cand in STOPWORDS and not shaped:
            continue
        if cand.startswith(word) or word.startswith(cand):
            if not (len(cand) >= 6 and abs(len(cand) - len(word)) == 1):
                continue
        d = _osa(word, cand, limit)
        # Two edits is a lot of freedom — enough to make "racing" into
        # "reading". Allowed only when the edits are typo-shaped, or are
        # letters simply left out ("rember" → "remember").
        dropped = _subsequence(word, cand)          # the typist left letters out
        added = _subsequence(cand, word)            # …or hit one key too many
        # Two edits only for letters left out: "rember" → "remember". Two extra
        # letters is a different word — "racing" is not "rain".
        if d == 2 and not (shaped or dropped):
            continue
        # A plain letter swap-for-another in a short word is how real words
        # collide: "layer"/"later", "lime"/"time". Only long words get it.
        if d == 1 and not (shaped or dropped or added) and len(word) < 6:
            continue
        if d <= limit:
            # Prefer: fewer edits, then the most typo-shaped ones — a swap or a
            # missed double letter ("helo" is "hello" before it is "help") —
            # then same length, then the more common word.
            best.append((d, 0 if shaped else 1, abs(len(cand) - len(word)), -freq.get(cand, 0), cand))
    if not best:
        return None
    best.sort()
    if len(best) > 1 and best[0][:4] == best[1][:4]:
        return None                                  # a genuine tie: don't guess
    return best[0][-1]


def propose(raw: str) -> list[tuple[str, str]]:
    """(typo, fix) pairs for the raw message — proposals, not decisions."""
    fixes: list[tuple[str, str]] = []
    for i, m in enumerate(_RAW_WORD.finditer(raw or "")):
        word = m.group(0)
        if word[0].isupper() and m.start() > 0 and not word.isupper():
            continue                                 # a name, most likely
        fix = correct_word(word.lower())
        if fix:
            fixes.append((word, fix))
    return fixes


def apply(raw: str, fixes: list[tuple[str, str]]) -> str:
    out = raw
    for typo, fix in fixes:
        out = re.sub(rf"\b{re.escape(typo)}\b", fix, out, count=1)
    return out
