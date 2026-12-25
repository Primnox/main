"""The Privacy Mirror's name finder (DeBERTa-v3, 12 layers of 768 numbers), run with numpy.

It was the last thing that needed PyTorch and transformers, which cost 500 MB of memory and more than that of the
installer. The same file is read here and says the same of every token (tests/test_small_deberta.py). Half of the
file is the table of its 128,000 words, of which a message has a few: that half stays on the disk and is read as needed.
"""
from __future__ import annotations

import json
import mmap
import os
import struct

from . import hub
from .small_bert import _gelu, _in_blocks, _softmax

_TYPES = {"F32": "<f4", "F16": "<f2"}
_WORDS = "deberta.embeddings.word_embeddings.weight"


def _weights(path: str):
    """The tables of a safetensors file (8 bytes of length, JSON, then the tables): the words as a view of the file
    itself, and `read(name)` for one of the others."""
    import numpy as np
    with open(path, "rb") as f:
        begins = struct.unpack("<Q", f.read(8))[0] + 8
        listed = json.loads(f.read(begins - 8))
        whole = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)

    def read(name: str, copy: bool = True):
        table = listed[name]
        kind, (start, end) = _TYPES[table["dtype"]], table["data_offsets"]
        if copy:                                # not through the view: what was read there would be held twice
            with open(path, "rb") as f:
                f.seek(begins + start)
                return np.frombuffer(f.read(end - start), kind).reshape(table["shape"])
        return np.frombuffer(whole, kind, (end - start) // int(kind[-1]), begins + start).reshape(table["shape"])
    return read(_WORDS, copy=False), read


def _buckets(length: int, near: int, far: int):
    """For words i and j, which row of the table of distances is theirs: exact up to `near` / 2 apart, then coarser."""
    import numpy as np
    apart = np.arange(length)[:, None] - np.arange(length)[None, :]
    half = near // 2
    away = np.abs(apart)
    steps = np.ceil(np.log((np.maximum(away, 1) / half).astype(np.float32)) / np.log(np.float32((far - 1) / half)) * (half - 1)) + half
    return np.clip(np.where(away <= half, apart, steps * np.sign(apart)).astype(np.int64) + near, 0, 2 * near - 1)


class _Deberta:
    def __init__(self, config: dict, words, read):
        import numpy as np
        plain = {"model_type": "deberta-v2", "hidden_act": "gelu", "relative_attention": True, "share_att_key": True, "position_biased_input": False,
                 "norm_rel_ebd": "layer_norm", "type_vocab_size": 0}
        kinds = config.get("pos_att_type")
        if any(config.get(k) != v for k, v in plain.items()) or sorted(kinds.split("|") if isinstance(kinds, str) else kinds) != ["c2p", "p2c"] or config.get("conv_kernel_size", 0):
            raise ValueError("not the kind of DeBERTa this reads")
        self.heads, self.eps = config["num_attention_heads"], config["layer_norm_eps"]
        self.near = config["position_buckets"]
        far = config.get("max_relative_positions", -1)
        self.far = far if far >= 1 else config["max_position_embeddings"]
        self.words = words
        # Turned round, in one piece and 32-bit: numpy multiplies nothing else at full speed.
        pair = lambda name, flip=True: tuple(np.array(t, np.float32, order="C") for t in (  # noqa: E731
            read(name + ".weight").T if flip else read(name + ".weight"), read(name + ".bias")))
        self.first, self.last = pair("deberta.embeddings.LayerNorm", False), pair("classifier")
        distances = self._norm(read("deberta.encoder.rel_embeddings.weight").astype(np.float32), pair("deberta.encoder.LayerNorm", False))[:2 * self.near]
        self.layers = []
        for i in range(config["num_hidden_layers"]):
            at = f"deberta.encoder.layer.{i}."
            query, key = pair(at + "attention.self.query_proj"), pair(at + "attention.self.key_proj")
            # What this layer makes of each distance is the same for every text: made once.
            by_head = [np.ascontiguousarray((distances @ m + b).reshape(len(distances), self.heads, -1).transpose(1, 2, 0)) for m, b in (query, key)]
            self.layers.append((query, key, pair(at + "attention.self.value_proj"), *by_head, pair(at + "attention.output.dense"), pair(at + "attention.output.LayerNorm", False),
                                pair(at + "intermediate.dense"), pair(at + "output.dense"), pair(at + "output.LayerNorm", False)))

    def _norm(self, x, scale):
        import numpy as np
        x = x - x.mean(-1, keepdims=True)
        x /= np.sqrt((x * x).mean(-1, keepdims=True) + self.eps)
        x *= scale[0]
        x += scale[1]
        return x

    def __call__(self, ids, mask):
        """The score of each label for each token. `mask`: 1 for a token, 0 for what only fills the row up."""
        import numpy as np
        rows, length = ids.shape
        x = self._norm(self.words[ids].astype(np.float32), self.first) * mask[:, :, None].astype(np.float32)
        hidden = np.where(mask[:, None, None, :] > 0, np.float32(0), np.float32(-1e9))
        bucket = _buckets(length, self.near, self.far)
        # The same for scores laid end to end, a row of distances for each word: one long list to pick from.
        across = (bucket + np.arange(length)[:, None] * (2 * self.near)).ravel()
        down = (bucket + np.arange(length)[None, :] * (2 * self.near)).ravel()
        split = lambda y: np.ascontiguousarray(y.reshape(rows, length, self.heads, -1).transpose(0, 2, 1, 3))      # noqa: E731
        flat = lambda y, w: (y.reshape(rows * length, -1) @ w[0] + w[1]).reshape(rows, length, -1)                  # noqa: E731
        for query, key, value, far_q, far_k, out, norm, wide, narrow, last in self.layers:
            q, k, v = (split(flat(x, part)) for part in (query, key, value))
            score = q @ np.ascontiguousarray(k.transpose(0, 1, 3, 2))
            # What is said against how far apart, both ways round.
            for said, far, pick in ((q, far_k, across), (k, far_q, down)):
                score += np.take((said @ far).reshape(rows * self.heads, -1), pick, axis=1).reshape(score.shape)
            score /= np.float32(np.sqrt(3 * q.shape[-1]))
            score += hidden
            _in_blocks(_softmax, score)
            x = self._norm(x + flat((score @ v).transpose(0, 2, 1, 3), out), norm)
            y = flat(x, wide)
            _in_blocks(_gelu, y)
            x = self._norm(x + flat(y, narrow), last)
        return flat(x, self.last)


class Finder:
    """`finder(text)`: the private details the model sees, as [{entity_group, score, word, start, end}]; of a list of
    texts, a list of those. As transformers' "token-classification" with aggregation_strategy="simple" says it."""

    def __init__(self, source: str):
        at = (lambda n: os.path.join(source, n)) if os.path.isdir(source) else (lambda n: hub.file(source, n))
        with open(at("config.json"), encoding="utf-8") as f:
            config = json.load(f)
        self._labels = [config["id2label"][str(i)] for i in range(len(config["id2label"]))]
        self._words = hub.words(at("tokenizer.json"))
        self._model = _Deberta(config, *_weights(at("model.safetensors")))

    def tokenizer(self, text: str, **_) -> dict:
        """Where each of its tokens stands in `text`, asked as a tokenizer of transformers is."""
        return {"offset_mapping": self._words.encode(text, add_special_tokens=False).offsets}

    def __call__(self, texts, batch_size: int = 1):
        if isinstance(texts, str):
            return self._read([texts])[0]
        return [found for i in range(0, len(texts), batch_size) for found in self._read(list(texts[i:i + batch_size]))]

    def _read(self, texts: "list[str]") -> "list[list[dict]]":
        import numpy as np
        read = self._words.encode_batch(texts)
        longest = max(len(e.ids) for e in read)
        ids, mask = np.zeros((len(read), longest), np.int64), np.zeros((len(read), longest), np.int64)
        for row, e in enumerate(read):
            ids[row, :len(e.ids)], mask[row, :len(e.ids)] = e.ids, 1
        said = self._model(ids, mask)
        if not np.isfinite(said[mask > 0]).all():
            raise FloatingPointError("the model's numbers ran over")
        _in_blocks(_softmax, said)
        return [self._together(text, e, said[row]) for row, (text, e) in enumerate(zip(texts, read))]

    def _together(self, text: str, e, said) -> "list[dict]":
        groups: "list[tuple[str, list[int]]]" = []
        best = said[:len(e.ids)].argmax(-1)
        for i, label in enumerate(best):
            if e.special_tokens_mask[i]:
                continue
            begins, _, kind = self._labels[label].rpartition("-")
            if groups and groups[-1][0] == kind and begins != "B":
                groups[-1][1].append(i)
            else:
                groups.append((kind, [i]))
        return [{"entity_group": kind, "score": _mean(said[i, best[i]] for i in at), "word": text[e.offsets[at[0]][0]:e.offsets[at[-1]][1]],
                 "start": e.offsets[at[0]][0], "end": e.offsets[at[-1]][1]} for kind, at in groups if kind != "O"]


def _mean(numbers) -> float:
    held = [float(n) for n in numbers]
    return sum(held) / len(held)
