"""The three small models Primnox fetches from Hugging Face, each at one fixed version.

They were asked for by name alone, which means whatever is there on the day. Whoever
got hold of one of those pages could have changed what the Privacy Mirror hides, on
every computer that hadn't fetched it yet. A version is a commit's hash, so what it
names can't be changed. Safetensors only: the other format can carry code.

To move to a newer one, look at what changed on its page and write its hash here.
"""
from __future__ import annotations

from typing import Any, Callable

VERSIONS = {
    # The Privacy Mirror's name finder (privacy/mirror.py, scripts/pii_model.py).
    "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2": "9814d1113e03f72e8d383423188a51b43d5534c9",
    # Which tools a message needs (tools/retrieval.py).
    "sentence-transformers/all-MiniLM-L6-v2": "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
    # Memory search (memory/embeddings.py).
    "thenlper/gte-small": "17e1f347d17fe144873b1201da91788898c639cd",
}


def load(cls: Any, name: str, **kw) -> Any:
    """`cls.from_pretrained(name)` at its fixed version. A folder on this computer
    (the copy in the installer) has none and is read as it is."""
    read: Callable[..., Any] = cls.from_pretrained
    if "Tokenizer" not in getattr(cls, "__name__", ""):
        kw["use_safetensors"] = True
    version = VERSIONS.get(name)
    if version is None:
        return read(name, **kw)
    try:
        return read(name, revision=version, **kw)
    except OSError:
        # No connection. A computer that fetched it before versions were fixed has a
        # copy under another hash, and that one served it well until now.
        return read(name, local_files_only=True, **kw)


def file(name: str, filename: str) -> str:
    """Where one file of `name` is on this computer, at its fixed version; fetched the first time."""
    from huggingface_hub import hf_hub_download
    try:
        return hf_hub_download(name, filename, revision=VERSIONS.get(name))
    except (OSError, ValueError):
        # As in `load`: no connection, and a copy from before versions were fixed.
        return hf_hub_download(name, filename, local_files_only=True)


def words(path: str, most: "int | None" = None) -> Any:
    """The tokenizer in the file at `path`, at `most` tokens a text, filling nothing up. Said in the file's own terms."""
    import json

    from tokenizers import Tokenizer
    with open(path, encoding="utf-8") as f:
        said = json.load(f)
    said["padding"] = None
    said["truncation"] = {"direction": "Right", "max_length": most, "strategy": "LongestFirst", "stride": 0} if most else None
    return Tokenizer.from_str(json.dumps(said, ensure_ascii=False))
