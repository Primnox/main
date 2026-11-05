"""Weight-space programming — an intent network whose weights are written by
formula from a hand-made specification, never trained.

The network is two layers:

    x  = encode(message)                  sparse feature vector
    h  = W1 · x                           one unit per prototype phrase (cosine similarity)
    y  = maxpool(W2, h)                   one unit per intent: its best prototype

W1 is COMPILED from intent_spec.PROTOTYPES in a single pass: each row is a
prototype's feature vector, weighted by inverse document frequency over the
prototypes and L2-normalised. W2 is a fixed 0/1 membership matrix. There is no
loss, no gradient and no iteration — every weight is the value of a formula
over text written in intent_spec.py, so changing a phrase there and
recompiling is the only way any weight ever changes.

Features are what give the network reach the regex rules lack:
  w:  stemmed content words
  s:  function words ("what", "how", "you"), lightly weighted
  c:  character trigrams of each word — "orgnise" still shares most of its
      trigrams with "organise"
  b:  adjacent content-word pairs, for a little word order
  y:  synonym groups — "arrange my agenda" lights the same `organise` and
      `day` units as "plan my day"
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache

from . import intent_spec
from .text import STOPWORDS, normalize, stem, tokens

# Feature weights before IDF. Synonym groups count most: they are the
# hand-written statement that two words mean the same thing here.
W_WORD, W_STOP, W_CHAR, W_PAIR, W_SYN, W_FORM = 1.0, 0.35, 0.45, 0.6, 1.4, 1.1

# Sentence form. Without it the network matched "I'm working on my thesis"
# to "what am I working on" — same words, opposite act: one tells, one asks.
_QUESTION = re.compile(r"^(?:what|who|where|when|why|how|which|any)\b|\?\s*$|"
                       r"^(?:is|are|am|can|could|should|would|will|do|does|did|have|has) "
                       r"(?:i|you|we|they|he|she|there|my|your|this|that|anyone|anything)\b")
_NEGATED = re.compile(r"\b(?:no|not|never|nope|nah|nothing)\b")
_REQUEST = re.compile(r"^(?:please |can you |could you |pls )?(?:tell|give|show|make|write|remind|add|put|set|"
                      r"help|find|search|look|recommend|suggest|plan|organise|organize|schedule|list|read|"
                      r"create|forget|remember|note|keep|let|play|say|compose|brainstorm|ping|alert|map|lay|"
                      r"sort|arrange|pick|continue|resume|go|get|mark|tick|cross|jot|scrap|erase|delete|"
                      r"google|entertain|kill|break|name|draft|nudge|notify|wake)\b")
_STATEMENT = re.compile(r"^(?:i|my|we|our|the|it|this|that|he|she|they|today|yesterday|work|me)\b")


def sentence_form(text: str) -> str:
    if _QUESTION.search(text):
        return "question"
    if _REQUEST.search(text):
        return "request"
    if _STATEMENT.search(text):
        return "statement"
    return "other"


def _char_grams(word: str) -> list[str]:
    padded = f"#{word}#"
    return [padded[i:i + 3] for i in range(len(padded) - 2)]


class _SynonymIndex:
    def __init__(self, groups: dict[str, list[str]]) -> None:
        self.single: dict[str, set[str]] = {}
        self.phrases: list[tuple[re.Pattern, str]] = []
        for group, members in groups.items():
            for m in members:
                m = normalize(m)
                if " " in m:
                    self.phrases.append((re.compile(rf"\b{re.escape(m)}\b"), group))
                else:
                    self.single.setdefault(stem(m), set()).add(group)
                    self.single.setdefault(m, set()).add(group)

    def groups(self, text: str, words: list[str]) -> set[str]:
        """An idiom outranks its words: "kill some time" is boredom, and the
        `time` inside it must not also light up "what time is it"."""
        hit: set[str] = set()
        covered: set[str] = set()
        for rx, group in self.phrases:
            m = rx.search(text)
            if m:
                hit.add(group)
                covered.update(m.group(0).split())
        for w in words:
            if w in covered:
                continue
            hit |= self.single.get(w, set()) | self.single.get(stem(w), set())
        return hit


SYNONYMS = _SynonymIndex(intent_spec.SYNONYMS)


@lru_cache(maxsize=8192)
def raw_features(text: str) -> tuple[tuple[str, float], ...]:
    """The un-weighted feature vector of normalised text, as sorted pairs."""
    words = tokens(text)
    f: dict[str, float] = {}

    def add(key: str, value: float) -> None:
        f[key] = f.get(key, 0.0) + value

    content = []
    for w in words:
        if w in STOPWORDS:
            add("s:" + w, W_STOP)
            continue
        s = stem(w)
        content.append(s)
        add("w:" + s, W_WORD)
        grams = _char_grams(w)
        share = W_CHAR / math.sqrt(len(grams))
        for g in grams:
            add("c:" + g, share)
    for a, b in zip(content, content[1:]):
        add(f"b:{a}_{b}", W_PAIR)
    for group in SYNONYMS.groups(text, words):
        add("y:" + group, W_SYN)
    add("f:" + sentence_form(text), W_FORM)
    if _NEGATED.search(text):
        add("f:negated", W_FORM)              # "no thanks" is not "thanks"
    return tuple(sorted(f.items()))


def _is_content(feature: str) -> bool:
    """Evidence about what the message is ABOUT — not its shape or filler."""
    return not feature.startswith(("f:", "s:"))


def _normalise(vec: dict[str, float]) -> dict[str, float]:
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {k: v / norm for k, v in vec.items()}


@dataclass
class Compiled:
    """The network: W1 as a sparse column index, W2 as row labels, plus IDF."""
    labels: list[str]                              # intent of each W1 row (W2, in compact form)
    phrases: list[str]                             # the prototype each W1 row was compiled from
    idf: dict[str, float]
    columns: dict[str, list[tuple[int, float]]]    # feature -> [(row, weight)] — W1 by column
    intents: list[str]

    def encode(self, text: str) -> dict[str, float]:
        """x: the IDF-weighted, normalised input vector. Unknown features carry
        no weight — nothing in W1 could respond to them."""
        vec = {k: v * self.idf[k] for k, v in raw_features(normalize(text)) if k in self.idf}
        return _normalise(vec)

    def hidden(self, text: str) -> tuple[dict[int, float], dict[int, float]]:
        """h = W1 · x, computed column by column over x's non-zeros — and the
        part of each unit's activation that came from content features."""
        h: dict[int, float] = {}
        content: dict[int, float] = {}
        for feature, value in self.encode(text).items():
            about = _is_content(feature)
            for row, weight in self.columns.get(feature, ()):
                h[row] = h.get(row, 0.0) + value * weight
                if about:
                    content[row] = content.get(row, 0.0) + value * weight
        return h, content

    def classify(self, text: str, min_content: float = 0.0) -> list[tuple[str, float, str]]:
        """y: (intent, score, best prototype), best first. A unit whose
        activation is mostly sentence shape — "why is the sky blue" against
        "do it" — is not evidence, and is dropped below `min_content`."""
        h, content = self.hidden(text)
        best: dict[str, tuple[float, str]] = {}
        for row, sim in h.items():
            if content.get(row, 0.0) < min_content:
                continue
            label = self.labels[row]
            if sim > best.get(label, (0.0, ""))[0]:
                best[label] = (sim, self.phrases[row])
        return sorted(((i, round(s, 4), p) for i, (s, p) in best.items()), key=lambda t: -t[1])

    @property
    def shape(self) -> tuple[int, int]:
        return len(self.labels), len(self.idf)

    def as_dense(self):
        """(W1, W2, feature names) as numpy arrays — for inspection, or to run
        the same network on a GPU. numpy is only needed for this."""
        import numpy as np

        features = sorted(self.idf)
        col = {f: j for j, f in enumerate(features)}
        w1 = np.zeros((len(self.labels), len(features)), dtype=np.float32)
        for f, entries in self.columns.items():
            for row, weight in entries:
                w1[row, col[f]] = weight
        w2 = np.zeros((len(self.intents), len(self.labels)), dtype=np.float32)
        for row, label in enumerate(self.labels):
            w2[self.intents.index(label), row] = 1.0
        return w1, w2, features


def compile_network(prototypes: dict[str, list[str]] | None = None) -> Compiled:
    """Turn the specification into weights. One pass, closed form:

        idf(f)   = ln((P + 1) / (df(f) + 1)) + 1      over the P prototypes
        W1[p, f] = raw(p, f) · idf(f) / ‖raw(p) · idf‖
    """
    prototypes = prototypes or intent_spec.PROTOTYPES
    labels, phrases, raws = [], [], []
    for intent, examples in prototypes.items():
        for phrase in examples:
            labels.append(intent)
            phrases.append(phrase)
            raws.append(dict(raw_features(normalize(phrase))))
    df: dict[str, int] = {}
    for r in raws:
        for k in r:
            df[k] = df.get(k, 0) + 1
    p = len(raws)
    idf = {k: math.log((p + 1) / (n + 1)) + 1.0 for k, n in df.items()}
    columns: dict[str, list[tuple[int, float]]] = {}
    for row, r in enumerate(raws):
        for k, v in _normalise({k: v * idf[k] for k, v in r.items()}).items():
            columns.setdefault(k, []).append((row, v))
    return Compiled(labels=labels, phrases=phrases, idf=idf, columns=columns,
                    intents=list(prototypes))


@lru_cache(maxsize=1)
def network() -> Compiled:
    return compile_network()
