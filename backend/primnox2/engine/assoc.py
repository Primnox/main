"""Associative memory — a modern Hopfield layer, written to, never trained.

    write:  X ← X ∪ {x_item}                    one row per memory, one shot
    read:   s = X · q,   a = softmax(β · s)     attention over every memory

That read is the update rule of a modern Hopfield network (Ramsauer et al.,
2020 — the same equation as transformer attention). Storing a memory is
appending its encoded vector as a row; there is no learning step, so a fact is
recallable the moment it is said, and forgetting it is deleting the row.

What it adds over word overlap is association: an item is encoded with its
words, their character trigrams and TOPICS (lexicon.TOPICS), so "what's my
pet called?" reaches "my dog's name is Rex" although the two share no word,
and "the climate thing" reaches a thesis on climate models.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .lexicon import TOPICS
from .text import normalize
from .weights import _SynonymIndex, raw_features

_TOPICS = _SynonymIndex(TOPICS)
W_TOPIC = 2.0
BETA = 12.0          # inverse temperature: how sharply attention picks one memory


def item_features(text: str) -> dict[str, float]:
    """A memory's (or a query's) features: what it is ABOUT, never its shape."""
    t = re.sub(r"'s\b", "", normalize(text))         # "dog's name" is about a dog
    f = {k: v for k, v in raw_features(t) if not k.startswith(("f:", "s:", "y:"))}
    words = t.split()
    for group in _TOPICS.groups(t, words):
        f["t:" + group] = f.get("t:" + group, 0.0) + W_TOPIC
    return f


@dataclass
class Recalled:
    key: str
    payload: object
    similarity: float
    attention: float


class AssociativeMemory:
    """X, kept as a column index so a write touches only its own row.

    IDF is a snapshot, recompiled in full when the memory has grown or shrunk
    by RECOMPILE_DRIFT since the last snapshot; between snapshots a new row is
    weighted with the snapshot's IDF (an unseen feature gets the rarest
    weight). A write therefore costs the same at 20 memories as at 2,000.
    """

    RECOMPILE_DRIFT = 0.1

    def __init__(self, beta: float = BETA) -> None:
        self.beta = beta
        self._raw: dict[str, dict[str, float]] = {}
        self._text: dict[str, str] = {}
        self._payload: dict[str, object] = {}
        self._idf: dict[str, float] = {}
        self._idf_unseen = 1.0
        self._snapshot_n = 0
        self._columns: dict[str, dict[str, float]] = {}

    def __len__(self) -> int:
        return len(self._raw)

    def text_of(self, key: str) -> str | None:
        return self._text.get(key)

    def write(self, key: str, text: str, payload: object = None) -> None:
        if key in self._raw:
            self._drop_row(key)
        self._raw[key] = item_features(text)
        self._text[key] = text
        self._payload[key] = payload
        if self._drifted():
            self._recompile()
        else:
            self._add_row(key)

    def load(self, items: dict[str, tuple[str, object]]) -> None:
        """Fill an empty memory in one compile instead of one per growth step."""
        for key, (text, payload) in items.items():
            self._raw[key] = item_features(text)
            self._text[key] = text
            self._payload[key] = payload
        self._recompile()

    def set_payload(self, key: str, payload: object) -> None:
        if key in self._payload:
            self._payload[key] = payload

    def remove(self, key: str) -> None:
        if key not in self._raw:
            return
        self._drop_row(key)
        for store in (self._raw, self._text, self._payload):
            store.pop(key, None)
        if self._drifted():
            self._recompile()

    def keys(self) -> list[str]:
        return list(self._raw)

    def _drifted(self) -> bool:
        n = len(self._raw)
        return abs(n - self._snapshot_n) > max(4, self.RECOMPILE_DRIFT * self._snapshot_n)

    def _recompile(self) -> None:
        n = len(self._raw)
        df: dict[str, int] = {}
        for feats in self._raw.values():
            for k in feats:
                df[k] = df.get(k, 0) + 1
        self._idf = {k: math.log((n + 1) / (c + 1)) + 1.0 for k, c in df.items()}
        self._idf_unseen = math.log((n + 1) / 2) + 1.0
        self._snapshot_n = n
        self._columns = {}
        for key in self._raw:
            self._add_row(key)

    def _weight(self, feature: str) -> float:
        return self._idf.get(feature, self._idf_unseen)

    def _add_row(self, key: str) -> None:
        vec = {k: v * self._weight(k) for k, v in self._raw[key].items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        for k, v in vec.items():
            self._columns.setdefault(k, {})[key] = v / norm

    def _drop_row(self, key: str) -> None:
        for k in self._raw.get(key, {}):
            col = self._columns.get(k)
            if col is not None:
                col.pop(key, None)
                if not col:
                    del self._columns[k]

    def read(self, query: str, k: int = 3, min_similarity: float = 0.2) -> list[Recalled]:
        if not self._raw:
            return []
        q = {f: v * self._weight(f) for f, v in item_features(query).items() if f in self._columns}
        norm = math.sqrt(sum(v * v for v in q.values())) or 1.0
        sims: dict[str, float] = {}
        for f, v in q.items():
            for key, w in self._columns[f].items():
                sims[key] = sims.get(key, 0.0) + (v / norm) * w
        if not sims:
            return []
        peak = max(sims.values())
        exp = {key: math.exp(self.beta * (s - peak)) for key, s in sims.items()}
        total = sum(exp.values()) + (len(self._raw) - len(sims)) * math.exp(-self.beta * peak)
        ranked = sorted(sims.items(), key=lambda kv: -kv[1])
        return [Recalled(key, self._payload[key], round(s, 4), round(exp[key] / total, 4))
                for key, s in ranked[:k] if s >= min_similarity]
