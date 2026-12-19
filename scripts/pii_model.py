"""One place that loads the PII model, with or without the adapter.

The training script, the corpus builder (which uses the base model to label
the replay slice and audit the synthetic labels) and the evaluation all load
the same model the same way, so a difference between them is never a
difference in how they loaded it.

fp32, always, on CPU. The vendored copy in backend/models/pii is stored fp16
(see backend/fetch_pii_model.py), and transformers now loads a checkpoint in
its stored dtype by default. fp16 on CPU is the "70 seconds per step" once
recorded in pii_adapter_train.py (on shelved/repo-comb-2026-12-05): the same step in fp32 is about 2 seconds.
mirror.py already loads fp32 on CPU for its own reason (fp16 matmul raises).
"""
from __future__ import annotations

import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

# The vendored copy when it is there, the hub id when it is not. `backend/models/`
# is gitignored, so a fresh clone has no local weights.
_LOCAL_MODEL = ROOT / "backend" / "models" / "pii"
HUB_MODEL = "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2"
BASE_MODEL = str(_LOCAL_MODEL) if (_LOCAL_MODEL / "config.json").exists() else HUB_MODEL
# PII_MODEL points every script here (red team, eval) at a different whole
# model, such as a trained nym folder, without an adapter. PII_DEVICE=cuda runs
# it on a GPU; the default stays CPU fp32, as the app runs it.
BASE_MODEL = os.environ.get("PII_MODEL") or BASE_MODEL
DEVICE = os.environ.get("PII_DEVICE", "cpu")


def load_model(adapter: str | pathlib.Path | None = None):
    """(model, tokenizer). With `adapter`, the LoRA weights are merged in, so
    the result is an ordinary token-classification model — the same object
    mirror.py's pipeline would hold."""
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)
    model = AutoModelForTokenClassification.from_pretrained(BASE_MODEL, dtype=torch.float32)
    if adapter is not None:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(adapter)).merge_and_unload()
    model.eval()
    if DEVICE != "cpu":
        model.to(DEVICE)
    return model, tokenizer


def load_pipeline(adapter: str | pathlib.Path | None = None):
    """The pipeline exactly as mirror._load_model builds it on CPU. A folder
    holding model_int8.onnx (scripts/pii_onnx.py) loads the way the mirror
    loads it too: through onnx_ner, so a quantized build is scored as shipped.
    PII_ONNX_FILE picks another file in it (model.onnx, the fp32 export)."""
    onnx_file = os.environ.get("PII_ONNX_FILE", "model_int8.onnx")
    if adapter is None and (pathlib.Path(BASE_MODEL) / onnx_file).exists():
        sys.path.insert(0, str(ROOT / "backend"))
        from primnox2.privacy.onnx_ner import OnnxTokenClassifier
        return OnnxTokenClassifier(BASE_MODEL, onnx_file)
    from transformers import pipeline as hf_pipeline

    model, tokenizer = load_model(adapter)
    return hf_pipeline("token-classification", model=model, tokenizer=tokenizer,
                       aggregation_strategy="simple", device=model.device)
