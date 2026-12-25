"""The two small encoders, MiniLM and gte-small, run with numpy.

They ran in PyTorch, which costs 470 MB of memory before it has done anything: more than three times the rest of
Primnox, and it was loaded as the app starts, for everybody (measured 2026-12-25). Both are the plainest kind of
model there is (BERT: 6 and 12 layers of 384 numbers), so the same files are read here and give the same vectors.
PyTorch now comes only with what needs it, the Privacy Mirror's model.
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

MAX_TOKENS = 256
# This many padded tokens at a time: with 32 long texts at once the scores between their words alone took 100 MB.
_AT_ONCE = 2_048


# One number at a time is what numpy does on one core, and out of the processor's own memory slowly: four fifths of the
# time went there. In blocks that fit it, a few at once (numpy lets go of the lock), it is a quarter of that.
_BLOCK = 32_768
_hands = ThreadPoolExecutor(max_workers=max(1, min(4, (os.cpu_count() or 2) - 1)), thread_name_prefix="small-bert")


def _in_blocks(work, x) -> None:
    """`work` on each block of `x`, which it changes in place. Blocks are whole rows of the last axis."""
    rows = x.reshape(-1, x.shape[-1])
    step = max(1, _BLOCK // x.shape[-1])
    blocks = [rows[i:i + step] for i in range(0, len(rows), step)]
    if len(blocks) < 3:
        for b in blocks:
            work(b)
    else:
        list(_hands.map(work, blocks))


def _gelu(y) -> None:
    """x/2 (1 + erf(x/sqrt 2)). erf is Abramowitz and Stegun 7.1.26, within 1.5e-7: numpy has none."""
    import numpy as np
    x = y * np.float32(0.5 ** 0.5)
    t = np.abs(x)
    t *= np.float32(0.3275911)
    t += 1
    np.reciprocal(t, out=t)
    tail = t * np.float32(1.061405429)
    for c in (-1.453152027, 1.421413741, -0.284496736, 0.254829592):
        tail += np.float32(c)
        tail *= t
    tail *= np.exp(-x * x)                      # 1 - |erf|
    np.subtract(1, tail, out=tail)
    np.copysign(tail, x, out=tail)
    tail += 1
    tail *= np.float32(0.5)
    y *= tail


def _softmax(x) -> None:
    import numpy as np
    x -= x.max(-1, keepdims=True)
    np.exp(x, out=x)
    x /= x.sum(-1, keepdims=True)


class _Bert:
    def __init__(self, config: dict, weights: dict):
        import numpy as np
        if config.get("model_type") != "bert" or config.get("hidden_act") != "gelu" or config.get("position_embedding_type", "absolute") != "absolute":
            raise ValueError("not a plain BERT")
        self.heads, self.eps = config["num_attention_heads"], config["layer_norm_eps"]
        # gte-small's file holds 16-bit numbers, which a processor is slow with.
        w = {k.removeprefix("bert."): v.astype(np.float32, copy=False) for k, v in weights.items() if v.dtype.kind == "f"}
        self.words, self.places = w["embeddings.word_embeddings.weight"], w["embeddings.position_embeddings.weight"]
        self.kind = w["embeddings.token_type_embeddings.weight"][0]
        self.first = (w["embeddings.LayerNorm.weight"], w["embeddings.LayerNorm.bias"])
        parts = ("attention.self.query", "attention.self.key", "attention.self.value", "attention.output.dense",
                 "attention.output.LayerNorm", "intermediate.dense", "output.dense", "output.LayerNorm")
        self.layers = [[(w[f"encoder.layer.{i}.{p}.weight"] if "LayerNorm" in p else w[f"encoder.layer.{i}.{p}.weight"].T,
                         w[f"encoder.layer.{i}.{p}.bias"]) for p in parts] for i in range(config["num_hidden_layers"])]

    def _norm(self, x, scale):
        import numpy as np
        x = x - x.mean(-1, keepdims=True)
        return x / np.sqrt((x * x).mean(-1, keepdims=True) + self.eps) * scale[0] + scale[1]

    def __call__(self, ids, mask):
        """The last layer's numbers for each token. `mask`: 1 for a token, 0 for what only fills the row up."""
        import numpy as np
        rows, length = ids.shape
        x = self._norm(self.words[ids] + self.places[:length] + self.kind, self.first)
        hidden = np.where(mask[:, None, None, :] > 0, np.float32(0), np.float32(-1e9))
        # In one piece each: numpy multiplies what it finds scattered at half the speed.
        split = lambda y: np.ascontiguousarray(y.reshape(rows, length, self.heads, -1).transpose(0, 2, 1, 3))      # noqa: E731
        flat = lambda y, w: (y.reshape(rows * length, -1) @ w[0] + w[1]).reshape(rows, length, -1)                  # noqa: E731
        for query, key, value, out, norm, wide, narrow, last in self.layers:
            q, k, v = (split(flat(x, part)) for part in (query, key, value))
            score = q @ np.ascontiguousarray(k.transpose(0, 1, 3, 2))
            score /= np.float32(np.sqrt(q.shape[-1]))
            score += hidden
            _in_blocks(_softmax, score)
            x = self._norm(x + flat((score @ v).transpose(0, 2, 1, 3), out), norm)
            y = flat(x, wide)
            _in_blocks(_gelu, y)
            x = self._norm(x + flat(y, narrow), last)
        return x


def load(name: str) -> "Callable[[list[str]], object]":
    """`name`'s embed callable: texts in, a row of 384 numbers each out (mean over the tokens, unit length)."""
    import numpy as np
    from safetensors.numpy import load_file
    from tokenizers import Tokenizer

    from . import hub

    with open(hub.file(name, "config.json"), encoding="utf-8") as f:
        config = json.load(f)
    tokenizer = Tokenizer.from_file(hub.file(name, "tokenizer.json"))
    tokenizer.enable_truncation(MAX_TOKENS)
    tokenizer.no_padding()                      # one of the files pads everything to 128
    model = _Bert(config, load_file(hub.file(name, "model.safetensors")))

    def embed(texts: "list[str]"):
        found = [e.ids for e in tokenizer.encode_batch([str(t) for t in texts])]
        out = np.zeros((len(found), config["hidden_size"]), np.float32)
        order = sorted(range(len(found)), key=lambda i: len(found[i]))          # alike in length go together
        while order:
            take = 1
            while take < len(order) and (take + 1) * len(found[order[take]]) <= _AT_ONCE:
                take += 1
            now, order = order[:take], order[take:]
            longest = len(found[now[-1]])
            ids = np.zeros((take, longest), np.int64)
            mask = np.zeros((take, longest), np.float32)
            for row, i in enumerate(now):
                ids[row, :len(found[i])], mask[row, :len(found[i])] = found[i], 1
            # The mean over the real tokens only: the filling would draw every text towards the same point.
            pooled = (model(ids, mask) * mask[:, :, None]).sum(1) / mask.sum(1, keepdims=True)
            out[now] = pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
        return out

    return embed
