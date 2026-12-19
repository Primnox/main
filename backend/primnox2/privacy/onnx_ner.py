"""The PII model run through ONNX Runtime, in the shape mirror.py expects.

mirror.py uses three things from its model: call it on a string, call it on
a list of strings (with batch_size=), and read `.tokenizer`. This gives those
three with onnxruntime and the tokenizer only, no torch, and reproduces the
transformers token-classification pipeline's aggregation_strategy="simple"
exactly, because the mirror's per-label score gates were measured on that:

  - each token's label is its argmax, its score that label's softmax
  - special tokens are dropped
  - consecutive tokens join when they share a tag and the later one is not B-
    (so the base model's B-B-B pieces stay separate entities, as before;
    mirror.py merges them)
  - an entity's score is the mean of its tokens' scores; "O" groups are dropped
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np


class OnnxTokenClassifier:
    def __init__(self, folder: str | Path, file: str = "model_int8.onnx", threads: int | None = None):
        import onnxruntime as ort
        from transformers import AutoTokenizer

        folder = Path(folder)
        self.tokenizer = AutoTokenizer.from_pretrained(str(folder))
        config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        self.id2label = {int(k): v for k, v in config["id2label"].items()}
        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
        # Memory-map the weights instead of copying them into the heap: most of
        # the file is the embedding table, and only the rows a text uses are read.
        opts.add_session_config_entry("session.use_ort_model_bytes_directly", "1")
        self.session = ort.InferenceSession(str(folder / file), sess_options=opts,
                                            providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self.session.get_inputs()}

    def __call__(self, inputs, batch_size: int = 1, **_):
        if isinstance(inputs, str):
            return self._batch([inputs])[0]
        out: list[list[dict]] = []
        for i in range(0, len(inputs), max(1, batch_size)):
            out.extend(self._batch(list(inputs[i:i + batch_size])))
        return out

    def _batch(self, texts: list[str]) -> list[list[dict]]:
        enc = self.tokenizer(texts, padding=True, truncation=False, return_offsets_mapping=True,
                             return_special_tokens_mask=True, return_tensors="np")
        feed = {k: enc[k].astype(np.int64) for k in ("input_ids", "attention_mask") if k in self._inputs}
        logits = self.session.run(["logits"], feed)[0]
        shifted = np.exp(logits - logits.max(-1, keepdims=True))
        probs = shifted / shifted.sum(-1, keepdims=True)
        results = []
        for b, text in enumerate(texts):
            tokens = []
            for t in range(logits.shape[1]):
                if not enc["attention_mask"][b, t] or enc["special_tokens_mask"][b, t]:
                    continue
                s, e = (int(x) for x in enc["offset_mapping"][b, t])
                k = int(probs[b, t].argmax())
                tokens.append((self.id2label[k], float(probs[b, t, k]), s, e))
            results.append(self._group(text, tokens))
        return results

    @staticmethod
    def _tag(name: str) -> tuple[str, str]:
        if name.startswith("B-") or name.startswith("I-"):
            return name[0], name[2:]
        return "I", name

    def _group(self, text: str, tokens) -> list[dict]:
        groups, cur = [], []
        for tok in tokens:
            if cur:
                bi, tag = self._tag(tok[0])
                _, last_tag = self._tag(cur[-1][0])
                if tag == last_tag and bi != "B":
                    cur.append(tok)
                    continue
                groups.append(cur)
            cur = [tok]
        if cur:
            groups.append(cur)
        out = []
        for g in groups:
            _, tag = self._tag(g[0][0])
            if tag == "O":
                continue
            start, end = g[0][2], g[-1][3]
            out.append({"entity_group": tag, "score": float(np.mean([t[1] for t in g])),
                        "word": text[start:end].strip(), "start": start, "end": end})
        return out
