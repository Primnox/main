"""models/small_deberta.py: the Privacy Mirror's name finder without PyTorch. It has to find what it found before: a name
it misses goes out."""
from __future__ import annotations

import json
import subprocess
import sys

import numpy as np
import pytest

from primnox2.models import small_deberta

WORDS = ["[PAD]", "[CLS]", "[SEP]", "[UNK]", "\u2581Riya", "\u2581lives", "\u2581in", "\u2581Pune", "\u2581and", "\u2581works", "\u2581at", "\u2581", "Z", "o", "h", "."]


@pytest.fixture(scope="module", params=["32-bit", "16-bit"])
def made(request, tmp_path_factory):
    """A model of the same kind, with numbers out of a hat. 16-bit is how the installer has it (fetch_pii_model.py)."""
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    from tokenizers import Tokenizer, models, pre_tokenizers, processors
    torch.manual_seed(5)
    at = tmp_path_factory.mktemp("deberta")
    labels = {0: "O", 1: "B-CITY", 2: "I-CITY", 3: "B-FIRSTNAME", 4: "I-FIRSTNAME"}
    model = transformers.DebertaV2ForTokenClassification(transformers.DebertaV2Config(
        vocab_size=len(WORDS), hidden_size=24, num_hidden_layers=3, num_attention_heads=4, intermediate_size=48, relative_attention=True, position_buckets=8,
        max_position_embeddings=64, share_att_key=True, pos_att_type=["p2c", "c2p"], position_biased_input=False, norm_rel_ebd="layer_norm", type_vocab_size=0,
        id2label=labels, label2id={v: k for k, v in labels.items()})).eval()
    with torch.no_grad():                           # as they are made, all numbers are near 0 and nothing would show
        for p in model.parameters():
            p.add_(torch.randn_like(p) * 0.3)
    if request.param == "16-bit":
        model.half()
    model.save_pretrained(at)
    model.float()
    tok = Tokenizer(models.Unigram([(w, -1.0 * len(w)) for w in WORDS], unk_id=3))
    tok.pre_tokenizer = pre_tokenizers.Metaspace()
    tok.post_processor = processors.TemplateProcessing(single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 1), ("[SEP]", 2)])
    tok.add_special_tokens(["[CLS]", "[SEP]", "[PAD]"])
    tok.save(str(at / "tokenizer.json"))
    return at, model, torch


def test_every_score_is_the_one_pytorch_gives(made):
    at, model, torch = made
    finder = small_deberta.Finder(str(at))
    rng = np.random.default_rng(1)
    ids, mask = rng.integers(3, len(WORDS), (5, 90)), np.ones((5, 90), np.int64)          # further apart than `max_position_embeddings`
    for row, length in enumerate((90, 40, 9, 2, 1)):
        ids[row, length:], mask[row, length:] = 0, 0
    with torch.no_grad():
        theirs = model(input_ids=torch.tensor(ids), attention_mask=torch.tensor(mask)).logits.numpy()
    assert np.abs(finder._model(ids, mask) - theirs)[mask > 0].max() < 2e-3 * np.abs(theirs).max()


def test_what_is_found_reads_as_before(made):
    at, model, torch = made
    transformers = pytest.importorskip("transformers")
    tok = transformers.PreTrainedTokenizerFast(tokenizer_file=str(at / "tokenizer.json"), pad_token="[PAD]", cls_token="[CLS]", sep_token="[SEP]", unk_token="[UNK]")
    before = transformers.pipeline("token-classification", model=model, tokenizer=tok, aggregation_strategy="simple", device=-1)
    finder = small_deberta.Finder(str(at))
    texts = ["Riya lives in Pune.", "Riya and Riya works at Zoho", "Pune", "in Pune at Zoho and Pune Pune lives. " * 6]
    keep = lambda found: [(f["entity_group"], f["start"], f["end"], round(float(f["score"]), 3)) for f in found]      # noqa: E731
    now = finder(texts, batch_size=2)
    assert [keep(f) for f in now] == [keep(before(t)) for t in texts] and any(now)
    assert keep(finder(texts[0])) == keep(now[0]), "one alone is not a list of one"
    assert finder("") == []


def test_another_kind_of_model_is_refused(made, tmp_path):
    """Read as if it were this kind it would say something, and wrongly. Refused, the Mirror says that it has patterns only."""
    at, _, _ = made
    for name in ("tokenizer.json", "model.safetensors"):
        (tmp_path / name).write_bytes((at / name).read_bytes())
    config = json.loads((at / "config.json").read_text())
    (tmp_path / "config.json").write_text(json.dumps({**config, "share_att_key": False}))
    with pytest.raises(ValueError):
        small_deberta.Finder(str(tmp_path))


def test_the_tokenizers_here_can_say_where_a_word_stands(tmp_path):
    """Without PyTorch too, as on a computer that only runs Primnox. tokenizers 1.0 can't, and the Mirror then has no model."""
    from pathlib import Path
    from tokenizers import Tokenizer, models, pre_tokenizers
    from primnox2.models import hub
    tok = Tokenizer(models.WordLevel({"[UNK]": 0, "Riya": 1}, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    tok.enable_padding(length=9)
    tok.save(str(tmp_path / "tokenizer.json"))
    [read] = hub.words(str(tmp_path / "tokenizer.json"), 2).encode_batch(["hi Riya there"])
    assert read.ids == [0, 1] and read.offsets == [(0, 2), (3, 7)] and list(read.special_tokens_mask) == [0, 0]
    assert "tokenizers>=0.22,<1\n" in Path(__file__).parents[1].joinpath("requirements.txt").read_text(encoding="utf-8")


def test_primnox_never_asks_for_pytorch():
    code = "import sys, pathlib, re, primnox2; root = pathlib.Path(primnox2.__file__).parent; print([str(p) for p in root.rglob('*.py') if re.search(r'^\\s*(?:import|from) (?:torch|transformers)\\b', p.read_text(encoding='utf-8'), re.M)])"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60).stdout.strip() == "[]"
