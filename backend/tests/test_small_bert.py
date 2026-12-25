"""models/small_bert.py: the two small encoders without PyTorch, which cost 470 MB for them. The vectors have to be the same:
what counts as near is set on their scale, and those kept in the database came from the old way."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import numpy as np
import pytest

from primnox2.models import hub, small_bert

WORDS = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "riya", "works", "at", "zoho", "tea", "and", "##s", "likes", "dog", "bruno", "."]


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """A model of the same kind, with numbers out of a hat: nothing to download."""
    torch = pytest.importorskip("torch")
    from tokenizers import Tokenizer, models, normalizers, pre_tokenizers, processors
    from transformers import BertConfig, BertModel
    torch.manual_seed(4)
    at = tmp_path_factory.mktemp("bert")
    config = BertConfig(vocab_size=len(WORDS), hidden_size=24, num_hidden_layers=3, num_attention_heads=4, intermediate_size=48)
    model = BertModel(config).eval()
    model.save_pretrained(at)
    tok = Tokenizer(models.WordPiece({w: i for i, w in enumerate(WORDS)}, unk_token="[UNK]"))
    tok.normalizer, tok.pre_tokenizer = normalizers.BertNormalizer(), pre_tokenizers.BertPreTokenizer()
    tok.post_processor = processors.TemplateProcessing(single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 2), ("[SEP]", 3)])
    tok.enable_padding(length=40)           # as MiniLM's own file has it
    tok.save(str(at / "tokenizer.json"))
    tok.no_padding()
    tok.enable_truncation(small_bert.MAX_TOKENS)

    def with_torch(text):
        ids = torch.tensor([tok.encode(text).ids])
        with torch.no_grad():
            row = model(ids).last_hidden_state[0].mean(0)
        return (row / row.norm()).numpy()
    return at, with_torch


def test_the_vectors_are_the_ones_pytorch_gives(made, monkeypatch):
    at, with_torch = made
    monkeypatch.setattr(hub, "file", lambda name, filename: str(at / filename))
    texts = ["Riya works at Zoho.", "", "tea", "likes tea and dogs " * 90, "नमस्ते 🙂", "Bruno"] * 9
    got = small_bert.load("any")(texts)
    assert got.dtype == np.float32 and np.abs(got - np.stack([with_torch(t) for t in texts])).max() < 2e-6


def test_none_and_another_kind_of_model(made, monkeypatch, tmp_path):
    at, _ = made
    monkeypatch.setattr(hub, "file", lambda name, filename: str(at / filename))
    assert small_bert.load("any")([]).shape == (0, 24)
    config = json.loads((at / "config.json").read_text())
    with pytest.raises(ValueError):
        small_bert._Bert({**config, "model_type": "roberta"}, {})


def test_the_app_starts_and_searches_memory_without_pytorch(tmp_path):
    code = ("import sys, primnox2.app; from primnox2.tools import retrieval; from primnox2.memory import embeddings; from primnox2.models import small_bert\n"
            "try: retrieval._build_encoder()\nexcept Exception: pass\n"
            "print([m for m in ('torch', 'transformers') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=90, cwd=os.path.dirname(os.path.dirname(__file__)),
                         env={**os.environ, "PRIMNOX2_HOME": str(tmp_path), "HF_HUB_OFFLINE": "1"})
    assert out.stdout.strip().endswith("[]"), out.stdout[-300:] + out.stderr[-600:]


def test_what_is_remembered_is_read_before_the_first_search(monkeypatch):
    from primnox2.memory import embeddings, service as memory
    asked: list[str] = []

    def embed(texts):
        asked.extend(texts)
        return np.ones((len(texts), 4), np.float32) / 2
    memory.remember("Has a dog named Bruno.")
    monkeypatch.setattr(small_bert, "load", lambda name: embed)
    monkeypatch.setattr(embeddings, "_search_fn", None)
    monkeypatch.setattr(embeddings, "_search_vectors", {})
    monkeypatch.setitem(embeddings._search_state, "loading", False)
    monkeypatch.setitem(embeddings._search_state, "failed", False)
    monkeypatch.setattr(embeddings, "_search_done", __import__("threading").Event())
    assert embeddings.search_encoder(10) is embed and "Has a dog named Bruno." in embeddings._search_vectors and asked
